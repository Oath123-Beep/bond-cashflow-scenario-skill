"""Reproduce the two portfolio examples and check changes at payment cutoffs."""
from copy import deepcopy
from decimal import Decimal as D
import json
from pathlib import Path

from portfolio_compare import analyze, VERSION

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
JULY = "GK25DDH1-243450.SH"
DECEMBER = "GK25DDH2-244356.SH"


def read(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def run(data, order="receipts_first"):
    case = analyze(data)["timing"][order]
    return list(case["plans"].values())


def verify():
    source = read("week8-portfolio.json")
    passed = []

    def check(label, condition):
        if not condition:
            raise AssertionError(label)
        passed.append(label)

    def reject(label, data):
        try:
            analyze(data)
        except (ValueError, KeyError, TypeError):
            passed.append(label)
        else:
            raise AssertionError(label)

    a, b = run(source)
    # Independent calculation in integer cents for the four deadlines.
    opening = 250000 + 185000 - 300000
    feb_a = opening + 40 * 9800 - 2000 - 500000
    feb_b = opening + 40 * 9850 - 2000 - 500000
    aug_a = feb_a + 500 * 188 - 115000
    aug_b = feb_b + 460 * 188 - 115000
    dec_a = aug_a + 960 * 185 - 180000
    dec_b = aug_b + 1000 * 185 - 180000
    for label, result, balances in [("甲", a, [opening, feb_a, aug_a, dec_a]),
                                    ("乙", b, [opening, feb_b, aug_b, dec_b])]:
        actual = [100 * (D(row["closing_cash"]) - D(row["outstanding_arrears"]))
                  for row in result["payment_days"]]
        check(label + "四个付款日的净现金", actual == balances)
        check(label + "本金合计", sum(D(pos["principal_entitlement"])
              for pos in result["positions"]) == 146000)
    check("到期缺口与期末未付分列", (a["total_gap_when_due"], b["total_gap_when_due"],
          b["outstanding_at_end"]) == ("0.00", "15.20", "0.00"))
    check("补付日期和逾期天数", b["obligations"][2]["fully_paid_date"] == "2027-12-13"
          and b["obligations"][2]["shortfall_duration_calendar_days"] == 133)
    check("按期所需的最小期初补充现金", [r["minimum_extra_opening_cash"] for r in [a,b]] == ["0.00","15.20"])
    check("按券码核对本金归属", {r["bond_id"]: r["principal_entitlement"] for r in
          b["positions"]} == {JULY: "46000.00", DECEMBER: "100000.00"})
    check("不修改原输入", source == read("week8-portfolio.json"))
    for quote, gap in [("98.00","35.20"), ("98.87","0.40"), ("98.88","0.00")]:
        case = deepcopy(source)
        case["offers"][JULY]["sale"]["dirty_price_per_100"] = quote
        left, right = run(case)
        check("一期全价" + quote, left == a and right["total_gap_when_due"] == gap)
    for initial, gap in [("2515.19","0.01"), ("2515.20","0.00")]:
        case = deepcopy(source)
        case["base"]["initial_cash"] = initial
        check("期初现金" + initial, run(case)[1]["total_gap_when_due"] == gap)
    case = deepcopy(source)
    case["base"]["same_day_order"] = "unknown"
    check("先收后付分支", run(case) == [a, b])
    late = run(case, "requirements_first")
    check("先付后收与同日补付", all(r["obligations"][1]["same_day_late_payment"] and
          r["minimum_extra_opening_cash"] == "3650.00" for r in late))
    case = deepcopy(source)
    case["base"]["arrears_policy"] = "none"
    right = run(case)[1]
    check("关闭补付后保留现金与欠款", (right["closing_cash"], right["outstanding_at_end"]) == ("50.00","15.20"))
    case = deepcopy(source)
    case["offers"][DECEMBER]["sale"]["customer_available_date"]["date"] = "2027-03-01"
    left, right = run(case)
    check("回款迟到只影响对应方案", right == b and left["total_gap_when_due"] == "3650.00"
          and left["obligations"][1]["fully_paid_date"] == "2027-03-01")
    case = deepcopy(source)
    case["offers"][JULY]["sale"]["customer_available_date"] = dict(date=None, status="unknown", source="待查")
    result = analyze(case)["timing"]["receipts_first"]
    check("未知到账时暂停方案差额", result["all_paid_on_time"] is None and not result["second_minus_first"]
          and run(case)[1]["minimum_extra_opening_cash"] is None)
    check("待收卖券款保留券码", run(case)[1]["pending"][0]["bond_id"] == JULY)
    case = deepcopy(source)
    for bond in case["base"]["bonds"]:
        flow = next(f for f in bond["cashflows"] if f["id"] == "coupon-2027")
        flow["customer_available_date"]["date"] = "2028-01-04"
    check("两券同名跨期待收票息", {r["bond_id"]: r["amount"] for r in run(case)[0]["pending"]}
          == {JULY: "940.00", DECEMBER: "1776.00"})
    flow["customer_available_date"] = dict(date=None, status="unknown", source="待核对")
    check("两券同名未知到账与跨期分列", {r["bond_id"]: r["reason"] for r in run(case)[1]["pending"]}
          == {JULY: "rights_or_availability_unknown", DECEMBER: "outside_horizon"})
    case = deepcopy(source)
    july_sale = case["offers"][JULY]["sale"]
    for key in ("settlement_date", "ownership_transfer_date", "customer_available_date"):
        july_sale[key]["date"] = "2027-07-29"
    july_sale["trade_date"]["date"] = "2027-07-28"
    for timing, value in [("before_close","864.80"), ("after_close","940.00"), ("unknown",None)]:
        july_sale["transfer_timing"] = timing
        right = run(case)[1]
        coupon = next(r for r in right["entitlements"] if r["bond_id"] == JULY and r["cashflow_id"] == "coupon-2027")
        check("登记日过户 " + timing, coupon["amount"] == value and
              (value is not None or (coupon["amount_min"],coupon["amount_max"]) == ("864.80","940.00")))
    case = deepcopy(source)
    case["plans"].reverse()
    check("两方案互换顺序", run(case) == [b, a])
    case = deepcopy(source)
    case["base"]["analysis_through"] = "2028-12-11"
    matured = run(case)
    check("本金兑付后余额与未到期面值", [r["closing_cash"] for r in matured] == ["148732.00","148749.60"]
          and all(pos["unmatured_face_at_end"] == "0.00" for r in matured for pos in r["positions"]))
    three = read("week8-three-bonds.json")
    left, right = run(three)
    check("三券分笔扣费", sum(D(o["fee"]) for o in left["orders"]) == 40 and
          sum(D(o["net_proceeds"]) for o in left["orders"]) == 3920)
    check("三券期末现金", [left["closing_cash"], right["closing_cash"]] == ["233.00","234.80"])
    check("第三券权益独立计算", [next(r["principal_entitlement"] for r in x["positions"]
          if r["bond_id"] == "SIM-3") for x in (left, right)] == ["8000.00","10000.00"])
    case = deepcopy(source)
    case["base"]["bonds"].reverse()
    check("持仓排列不影响付款", [r["payment_days"] for r in run(case)] == [a["payment_days"], b["payment_days"]])
    for key, value in [("account_id","其他账户"), ("bond_id",DECEMBER), ("fee","-1"),
                       ("dirty_price_per_100",None), ("clean_price_per_100","97.50")]:
        case = deepcopy(source)
        case["offers"][JULY]["sale"][key] = value
        reject("拒绝不一致的 " + key, case)
    for qty in ("4500", "51000", "0"):
        case = deepcopy(source)
        case["plans"][1]["sell_face"][JULY] = qty
        reject("无效卖券面值 " + qty, case)
    case = deepcopy(source)
    case["offers"][JULY]["available_face"] = "3000"
    reject("可售额不足", case)
    case = deepcopy(source)
    case["plans"][0]["settings"] = {"arrears_policy": "none"}
    reject("单方覆盖共同假设", case)
    case = deepcopy(source)
    case["plans"][1]["name"] = case["plans"][0]["name"]
    reject("方案同名", case)
    case = deepcopy(source)
    case["base"]["bonds"][1]["id"] = DECEMBER
    reject("持仓券码重复", case)
    # Vary only the August obligation; verify the limiting date, not just year-end cash.
    aug = [s["payment_limits"][2] for s in (a, b)]
    check("甲：8月当日上限与全程上限", (aug[0]["through_date_limit"], aug[0]["all_deadlines_limit"],
          aug[0]["binding_date"]) == ("1190.00", "1166.00", "2027-12-15"))
    check("乙：8月即约束日", (aug[1]["through_date_limit"], aug[1]["all_deadlines_limit"],
          aug[1]["binding_date"]) == ("1134.80", "1134.80", "2027-08-02"))
    check("乙：此前已逾期不能靠改12月补救", b["payment_limits"][3]["status"] == "prior_shortfall"
          and b["payment_limits"][3]["all_deadlines_limit"] is None)
    for idx, amount, august_gap, december_gap in (
            (0, "1166.00", "0.00", "0.00"), (0, "1166.01", "0.00", "0.01"),
            (0, "1190.00", "0.00", "24.00"), (0, "1190.01", "0.01", "24.01"),
            (1, "1134.80", "0.00", "0.00"), (1, "1134.81", "0.01", "0.00")):
        case = deepcopy(source)
        case["base"]["requirements"][2]["amount"] = amount
        trial = run(case)[idx]["payment_days"]
        check(("甲" if idx == 0 else "乙") + "改8月应付为" + amount,
              [r["uncovered_requirement"] for r in trial[2:]] == [august_gap, december_gap])
    case = deepcopy(source)
    case["base"]["requirements"][3]["amount"] = "4000"
    lim = run(case)[0]["payment_limits"][2]
    check("取消8月支出也不足", lim["status"] == "other_payments_insufficient"
          and lim["all_deadlines_limit"] is None and lim["through_date_limit"] == "1190.00")
    case["base"]["requirements"][3]["amount"] = "2966"
    lim = run(case)[0]["payment_limits"][2]
    check("可行上限恰为零", lim["all_deadlines_limit"] == "0.00" and lim["status"] == "zero_only")
    case = deepcopy(source)
    case["base"]["requirements"][2]["amount"] = "1000.00"
    case["base"]["requirements"].append({"id":"extra", "date":"2027-08-02", "amount":"150"})
    check("同日多笔按当日合计给上限", run(case)[0]["payment_limits"][2] == aug[0])
    case = deepcopy(source)
    case["base"]["same_day_order"] = "unknown"
    check("先付后收不提前计入当日回款", run(case,"requirements_first")[0]["payment_limits"][1]
          ["through_date_limit"] == "1350.00")
    case = deepcopy(source)
    case["offers"][JULY]["sale"]["customer_available_date"] = dict(date=None,status="unknown",source="待核")
    check("到账日未知不报上限", run(case)[1]["payment_limits"] is None)
    case = deepcopy(source)
    case["base"]["arrears_policy"] = "none"
    check("是否补付不改变全部准时的约束", run(case)[1]["payment_limits"] == b["payment_limits"])
    for label, price, gap in (("甲", "97.599", "0.04"), ("甲", "97.600", "0.00"),
                              ("乙", "98.879", "0.04"), ("乙", "98.880", "0.00")):
        case = deepcopy(source)
        bid = DECEMBER if label == "甲" else JULY
        case["offers"][bid]["sale"]["dirty_price_per_100"] = price
        check(label + "模拟全价" + price + "检验到期缺口",
              run(case)[int(label == "乙")]["total_gap_when_due"] == gap)
    # Reconcile every positive cap to its adjacent cent with the original ledger.
    for sample in (source, three):
        for idx, plan in enumerate(run(sample)):
            for lim in plan["payment_limits"]:
                if lim["status"] != "feasible":
                    continue
                trial = deepcopy(sample)
                row = next(r for r in trial["base"]["requirements"] if r["date"] == lim["date"])
                row["amount"] = lim["all_deadlines_limit"]
                exact = run(trial)[idx]
                row["amount"] = str(D(row["amount"]) + D("0.01"))
                extra = run(trial)[idx]
                check(str(len(sample["base"]["bonds"])) + "券" + str(idx + 1) + "方案" + lim["date"]
                      + "上限及多一分", exact["total_gap_when_due"] == "0.00"
                      and extra["first_gap_on_booked_cash"] == lim["binding_date"]
                      and extra["minimum_extra_opening_cash"] == "0.01")
    from yield_boundary import analyze as boundary
    for file in ("week6-quote.json", "week6-order.json"):
        for order in ("receipts_first","unknown"):
            cfg = read("week7-boundary.json")
            cfg["order_input"] = read(file)
            cfg["order_input"]["order"]["execution"] = "unfilled"
            ledger = cfg["order_input"]["review_input"]["ledger_input"]
            ledger["sales"][0]["face"] = "0"
            ledger["same_day_order"] = order
            res = boundary(cfg)
            check("无成交：" + file + " " + order, res["boundary_applicable"] is False
                  and res["payment_basis"] == "无出售账本" and res["without_sale_due_gap"] == "3650.00"
                  and res["order_check"] == "未成交" and res["assumptions"]["fee"] == "0.00")
    cfg = read("week7-boundary.json")
    cfg["boundary"]["lower_yield_pct"] = "0.00000100000000000000000000000000001"
    check("长尾非零收益率超限", boundary(cfg)["status"] == "输入不足")
    for key, value in (("upper_yield_pct","5000"), ("haircut_pct","99.99")):
        cfg = read("week7-boundary.json")
        cfg["boundary"][key]=value
        check("负净款明确标记：" + key, boundary(cfg)["reason_code"] == "gross_below_fee")
    return {"version": VERSION, "checks_passed": len(passed), "checks": passed,
            "net_cash_cents_by_deadline": {"甲": [opening, feb_a, aug_a, dec_a],
                                           "乙": [opening, feb_b, aug_b, dec_b]}}


if __name__ == "__main__":
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
