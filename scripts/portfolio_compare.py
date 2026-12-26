"""Compare two specified sale plans against the same holdings and dated payments."""
import argparse
from copy import deepcopy
from decimal import Decimal, DecimalException
import json
from pathlib import Path

from compare_scenarios import compare
from entitlement_ledger import cash_input, iso, number, out
from order_review import quantity_rule
from controls import check_plan, evidence

ZERO = Decimal("0")
VERSION = "0.7.1"


def require_keys(obj, fields, label):
    if not isinstance(obj, dict):
        raise ValueError(f"{label} 须为对象")
    missing, extra = fields - obj.keys(), obj.keys() - fields
    if missing or extra:
        raise ValueError(f"{label} 缺少字段 {sorted(missing)}，多出字段 {sorted(extra)}")


def check_offers(data):
    base = data["base"]
    bonds = base["bonds"]
    if base.get("schema_version") != 3 or not 2 <= len(bonds) <= 3:
        raise ValueError("组合比较使用第3版现金账和两至三只债券")
    if len({r["date"] for r in base["requirements"]}) < 2:
        raise ValueError("至少需要两个不同的支出日")
    if any(cash_input(r["amount"], "支出") <= 0 for r in base["requirements"]):
        raise ValueError("支出金额须为正数")
    if not isinstance(data["account"], str) or not data["account"].strip():
        raise ValueError("请给出同一付款账户")
    held = {b["id"]: cash_input(b["face_held"], b["id"]) for b in bonds}
    if len(held) != len(bonds) or set(data["offers"]) - held.keys():
        raise ValueError("债券编号重复或卖券条件与持仓不一致")
    for bid, offer in data["offers"].items():
        require_keys({k:v for k,v in offer.items() if k not in ("evidence","route")}, {"available_face", "inventory_source", "fee_source", "sale"}, bid)
        sale = offer["sale"]
        require_keys(sale, {"bond_id", "account_id", "market", "trade_date", "settlement_date",
                            "customer_available_date", "ownership_transfer_date", "transfer_timing",
                            "dirty_price_per_100", "price_source", "fee"}, bid + ".sale")
        if (sale["bond_id"] != bid or sale["market"] != "SSE"
                or sale["account_id"] != data["account"]):
            raise ValueError(f"{bid} 的券码、市场或账户不一致")
        if not all(isinstance(v, str) and v.strip() for v in
                   (offer["inventory_source"], offer["fee_source"], sale["price_source"])):
            raise ValueError(f"{bid} 缺少可售面额、费用或全价依据")
        if cash_input(offer["available_face"], "可售面值") > held[bid]:
            raise ValueError(f"{bid} 可售面值超过持仓")
        if number(sale["dirty_price_per_100"], "模拟全价") <= 0:
            raise ValueError(f"{bid} 模拟全价须为正数")
        cash_input(sale["fee"], "单笔费用")
        if iso(sale["trade_date"]["date"], "交易日") < iso("2026-08-21", "规则版本日期"):
            raise ValueError("请核对交易日适用的申报规则")
    return held


def make_scenario(plan, data, held):
    require_keys(plan, {"name", "sell_face"}, "方案")
    quantities = plan["sell_face"]
    if not isinstance(quantities, dict) or not quantities:
        raise ValueError("每个方案至少指定一只出售债券及其面值")
    check_plan(data,plan)
    sales = []
    for bid, amount in quantities.items():
        if bid not in data["offers"]:
            raise ValueError(f"{bid} 缺少对应的出售条件")
        offer = data["offers"][bid]
        face = cash_input(amount, "出售面值")
        if face > Decimal(str(offer["available_face"])):
            raise ValueError(f"{bid} 超出可售面值")
        route=offer.get('route','协商')
        if face<=0 or quantity_rule(route,face,held[bid])!='符合':
            raise ValueError(f'{bid} 不符合{route}常规申报面额，零券尾数另行核对')
        sales.append(dict(offer["sale"], id="sale-" + bid, face=out(face)))
    return {"name": plan["name"], "sales": sales}


def payment_limits(cutoffs):
    """Vary one day's total at a time, holding every other obligation fixed.

    Each cutoff stores the balance after paying *all* scheduled amounts in
    full on time. A change at t affects exactly that suffix of balances.
    """
    if not cutoffs:
        return []
    suffix = [None] * len(cutoffs)
    lowest = None
    for i in range(len(cutoffs) - 1, -1, -1):
        day, _, balance = cutoffs[i]
        if lowest is None or balance <= lowest[0]:
            lowest = balance, day
        suffix[i] = lowest

    rows, first_miss = [], None
    for (day, amount, balance), (minimum, binding) in zip(cutoffs, suffix):
        cap = amount + minimum
        reason = ("prior_shortfall" if first_miss else
                  "other_payments_insufficient" if cap < 0 else
                  "zero_only" if cap == 0 else "feasible")
        rows.append({
            "date": day,
            "scheduled_total": out(amount),
            "through_date_limit": None if first_miss else out(amount + balance),
            "all_deadlines_limit": None if first_miss or cap < 0 else out(cap),
            "binding_date": first_miss or binding,
            "status": reason,
        })
        if balance < 0 and not first_miss:
            first_miss = day
    return rows


def cash_path(result, opening):
    # Replay all obligations in full to find the smallest opening cash buffer.
    # A later receipt can settle arrears, but cannot repair a past deadline.
    balance = Decimal(str(opening))
    buffer = ZERO
    payments, cutoffs = [], []
    first = result["same_day_order"] == "receipts_first"
    for row in result["rows"]:
        inflow = Decimal(row["contractual_cashflow"]) + Decimal(row["sale_proceeds"])
        due = Decimal(row["requirement"])
        if first:
            balance += inflow
        balance -= due
        buffer = max(buffer, -balance)
        if due:
            cutoffs.append((row["date"], due, balance))
            payments.append({key: row[key] for key in (
                "date", "requirement", "paid_on_time", "uncovered_requirement",
                "closing_cash", "outstanding_arrears")})
        if not first:
            balance += inflow
    if balance != Decimal(result["closing_cash"]) - Decimal(result["outstanding_arrears"]):
        raise ArithmeticError("逐日收支与期末净现金不符")
    return payments, out(buffer), (None if result["unknowns"] else payment_limits(cutoffs))


def summary(result, base):
    payments, buffer, limits = cash_path(result, base["initial_cash"])
    rights = result["entitlements"]
    principal = {r["bond_id"]: r for r in rights if r["kind"] == "principal"}
    positions = []
    for h in result["holdings"]:
        flow = principal[h["bond_id"]]
        face = h["remaining_committed_face"]
        if flow["amount"] is not None and flow["amount"] != face:
            raise ArithmeticError("剩余面值与本金权益不符")
        positions.append({
            "bond_id": h["bond_id"], "sold_face": h["sold_face"],
            "face_after_sales_before_redemption": face,
            "principal_date": flow["payment_date"], "principal_entitlement": flow["amount"],
            "unmatured_face_at_end": face if flow["payment_date"] > base["analysis_through"] else "0.00",
        })
    unknown = result["unknowns"]
    return {
        **({"settlement_review":result["settlement_review"],"calendar_version":result["calendar_version"]} if "settlement_review" in result else {}),
        "coverage": result["coverage_status"], "payment_days": payments,
        "minimum_extra_opening_cash": None if unknown else buffer,
        "payment_limits": limits,
        "first_gap_on_booked_cash": result["first_uncovered_date"],
        "total_gap_when_due": result["total_uncovered_when_due"],
        "outstanding_at_end": result["outstanding_arrears"], "closing_cash": result["closing_cash"],
        "positions": positions, "entitlements": rights, "orders": result["sale_details"],
        "obligations": result["obligations"], "cash_ledger": result["rows"],
        "unresolved": unknown, "pending": result["pending_receipts"],
        "calendar_unverified": sorted({item["date"] for item in result["calendar_gaps"]}),
    }


def compare_order(results, base, order):
    plans = {}
    for row in results:
        result = row["result"]
        if "branches" in result:
            result = result["branches"][order]
        plans[row["name"]] = summary(result, base)
    left, right = plans.values()
    complete = not (left["unresolved"] or right["unresolved"])
    differences = []
    if complete:
        if len(left["payment_days"]) != len(right["payment_days"]):
            raise ArithmeticError("两方案的付款日数不一致")
        for a, b in zip(left["payment_days"], right["payment_days"]):
            if (a["date"], a["requirement"]) != (b["date"], b["requirement"]):
                raise ArithmeticError("两方案的付款清单不一致")
            differences.append({
                "date": a["date"],
                "due_gap_difference": out(Decimal(b["uncovered_requirement"]) - Decimal(a["uncovered_requirement"])),
                "closing_cash_difference": out(Decimal(b["closing_cash"]) - Decimal(a["closing_cash"])),
            })
    return {"status": "scenario" if complete else "incomplete", "plans": plans,
            "second_minus_first": differences,
            "all_paid_on_time": [k for k, v in plans.items() if v["coverage"] == "covered_in_scenario"]
            if complete else None}


def analyze(data):
    require_keys(data, {"portfolio_version", "account", "base", "offers", "plans"}, "组合输入")
    if data["portfolio_version"] != 1 or not isinstance(data["plans"], list) or len(data["plans"]) != 2:
        raise ValueError("使用 portfolio_version=1 和两种指定方案")
    held = check_offers(data)
    base = deepcopy(data["base"])
    plans = [make_scenario(plan, data, held) for plan in data["plans"]]
    result = compare({"base": base, "scenarios": plans})
    order = base["same_day_order"]
    orders = ["receipts_first", "requirements_first"] if order == "unknown" else [order]
    return {
        **({"evidence":evidence(data)} if any("evidence" in o for o in data["offers"].values()) else {}),
        "version": VERSION, "mode": "portfolio_comparison", "as_of": base["as_of"],
        "analysis_through": base["analysis_through"], "account": data["account"],
        "currency": base["currency"], "arrears_policy": base["arrears_policy"],
        "assumption": "同一账户，两种协商出售方案均假设足额成交。各券只卖一笔，费用逐笔扣除。",
        "plan_order": [p["name"] for p in plans],
        "order_basis": {bid: {k: offer[k] for k in ("available_face", "inventory_source", "fee_source")}
                        for bid, offer in data["offers"].items()},
        "timing": {key: compare_order(result["scenarios"], base, key) for key in orders},
    }


def main():
    parser = argparse.ArgumentParser(description="逐期比较两种指定的债券出售方案")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"))
        result = analyze(data)
    except (ValueError, KeyError, TypeError, AttributeError, DecimalException, OSError) as exc:
        parser.error(f"请检查组合输入 {exc}")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
