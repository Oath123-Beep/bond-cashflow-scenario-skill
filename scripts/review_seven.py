"""Independent course recheck: seven questions, one traceable output per question."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal as D, ROUND_HALF_UP
import json
from pathlib import Path

from compare_scenarios import compare
from entitlement_ledger import ledger_v3
from input_review import review
from market_calendar import TradingCalendar
from order_review import analyze as order
from verify_week6 import amended
from week5_stress import analyze as stress
from yield_boundary import analyze as solve

EX = Path(__file__).resolve().parents[1] / "examples"


def load(name):
    return json.loads((EX / name).read_text(encoding="utf-8-sig"))


def accrual_days(start, stop):
    """Illustration: [start, stop), exclude 29 February, use agreed cutoffs."""
    start, stop = map(date.fromisoformat, [start, stop])
    if stop < start or (stop - start).days > 366:
        raise ValueError("只支持一年内的顺序日期")
    return sum((day.month, day.day) != (2, 29)
               for day in (start + timedelta(days=i) for i in range((stop-start).days)))


def money(x):
    return format(x.quantize(D("0.01"), rounding=ROUND_HALF_UP), ".2f")


from market_calendar import historical_calendar
@historical_calendar()
def verify():
    tested = []
    sections = {}

    def check(name, ok):
        if not ok:
            raise AssertionError(name)
        tested.append(name)

    source = load("review-seven-inputs.json")
    # Not a trade confirmation or a market convention selection.
    dates = source["accrual_sensitivity"]
    price_paths = []
    rate = D(dates["annual_coupon_pct"])
    for cutoff in dates["cutoffs"]:
        n = accrual_days(dates["start"], cutoff)
        ai = rate * n / 365
        dirty = D(dates["clean_per_100"]) + ai
        net = money(dirty * D(dates["face"]) / 100 - D(dates["total_fee"]))
        price_paths.append({"cutoff":cutoff,"days":n,"accrued_per_100":format(ai,".8f"),
                            "dirty_per_100":format(dirty,".8f"),"sale_net":net})
    check("1. 只变截止日，分笔毛款最终到分", [(r["days"],r["sale_net"]) for r in price_paths]
          == [(76,"3891.41"),(77,"3891.61")])
    check("1. 闰年跳过2月29日", accrual_days("2028-02-28","2028-03-01")==1)
    check("1. 已含息全价不再补加应计", money(D("98") * 40 - 20) == "3900.00")
    sections["w1"] = {"basis":"示例起日含、截止日不含，非成交对账", "price_paths":price_paths,
                      "leap_window_accrual_days":accrual_days("2028-02-28","2028-03-01")}

    early, late = [ledger_v3(load("week7-coupon-"+tag+".json")) for tag in ["early","late"]]
    cal = TradingCalendar()
    check("2. 同一票息仅改变可用日", [r["total_uncovered_when_due"] for r in (early,late)]==["0.00","500.00"])
    check("2. 2027日期保留情景", all(cal.check(d)["state"]=="unknown" for d in ("2027-02-26","2027-03-01")))
    both = load("week7-coupon-early.json")
    both["same_day_order"]="unknown"
    both["bonds"][0]["cashflows"][0]["customer_available_date"]["date"]="2026-12-15"
    paths = ledger_v3(both)["branches"]
    gaps={k:v["total_uncovered_when_due"] for k,v in paths.items()}
    check("2. 到账日相同仍需截止时间", gaps=={"receipts_first":"0.00","requirements_first":"500.00"})
    sections["w2"]={"early_gap":early["total_uncovered_when_due"],"late_gap":late["total_uncovered_when_due"],
                    "same_day_gaps":gaps,"customer_evidence":source["real_receipt"]["status"]}

    cases=compare(load("week3-entitlement-comparison.json"))["scenarios"]
    rows={r["name"]:r["result"]["entitlements"][0] for r in cases}
    a,b,u=[rows["on-record-"+o] for o in ("before-close","after-close","order-unknown")]
    check("3. 登记日过户先后相差92.50", (a["amount"],b["amount"])==("1757.50","1850.00"))
    check("3. 过户待核，不单报一个数", (u["amount"],u["amount_min"],u["amount_max"])==(None,"1757.50","1850.00"))
    check("3. 到期本金只记一次", all(r["result"]["entitlements"][-1]["amount"]=="95000.00" for r in cases))
    sections["w3"]={"derived_record":a["record_date"]["date"],"before_coupon":a["amount"],
                    "after_coupon":b["amount"],"unknown_range":[u["amount_min"],u["amount_max"]],
                    "principal":cases[0]["result"]["entitlements"][-1]["amount"]}

    inputs=load("week4-reviewed-input.json")
    inputs["ledger_input"]["sales"][0]["dirty_price_per_100"]=None
    incomplete=review(inputs)
    gap=incomplete["partial_result"]["funding_by_due_date"][0]["resource_difference"]
    check("4. 缺价保留已知资源，暂停完整结论", gap=="-650.00" and incomplete["ledger_result"] is None)
    def order_case(label):
        case=next(x for x in load("week6-cases.json") if x["label"]==label)
        return order(amended(load(case["input"]), case["changes"]))
    stale=order_case("申报前报价已过期")
    check("4. 过期报价不作已成交回款", stale["cash"] is None and stale["price_evidence"][0]["quote_check"]=="expired_at_submission")
    sections["w4"]={"known_resource_difference":gap,"full_report":incomplete["calculation_status"],
                    "stale_quote":stale["price_evidence"][0]["quote_check"],"cash_if_expired":stale["cash"]}

    c=source["curve_comparison"]
    bp=[(D(y)-D(x))*100 for x,y in zip(c["oct26_gov_pct"],c["dec15_gov_pct"])]
    check("5. 两期限变化不是同一平移", bp==[D("-10.00"),D("-17.05")])
    scenario=load("week5-input.json")
    scenario.pop("retrospective_curve",None)
    scenario["model"].update(shocks_bp=[0,*[format(v,".2f") for v in bp]],haircuts_pct=[0,5])
    grid=stress(scenario)
    values=[{k:r[k] for k in ("shock_bp","haircut_pct","net_sale","due_cash","due_gap")} for r in grid["grid"]]
    check("5. 六组事后敏感性，固定5000元出售面值", [v["due_cash"] for v in values]==
          ["1230.00","985.00","1238.53","993.11","1244.56","998.83"])
    check("5. 迟到时价格改善不能补账", grid["late"]["due_gap"]=="3650.00")
    sections["w5"]={"retrospective_only":True,"model_parallel_shocks_bp":[format(x,".2f") for x in bp],
                    "grid":values,"late_gap":grid["late"]["due_gap"]}

    invalid=order_case("协商出售4500元")
    zero=order_case("零成交原单4000")
    check("6. 4500元协商被拒", invalid["quantity_check"]=="不符合" and invalid["cash"]["due_gap"]=="3650.00")
    check("6. 零成交零费用，保持10万元持仓",zero["fee"]=="0.00" and zero["cash"]["holdings"][0]["registered_face_at_horizon_close"]=="100000.00")
    costs=[]
    rule=source["fee_rule"]
    for fee in rule["account_total_scenario_cny"]:
        cfg=load("week7-boundary.json")
        cfg["order_input"]["order"]["fees"]["total"]=fee
        cfg["order_input"]["review_input"]["ledger_input"]["sales"][0]["fee"]=fee
        costs.append(solve(cfg)["payment"]["minimum_dirty_quote_per_100"])
    check("6. 账户总费用0、20、40元的两位小数全价底线",costs==["91.25","91.75","92.25"])
    sections["w6"]={"notice":rule["notice"],"article":rule["article"],"years":rule["years"],
                    "exchange_fee":rule["exchange_handling_fee_cny_for_case"],
                    "actual_account_fee":rule["broker_actual_total_cny"],
                    "negotiated_4500":invalid["quantity_check"],"zero_fill_gap":zero["cash"]["due_gap"],
                    "minimum_dirty_by_scenario_fee":dict(zip(rule["account_total_scenario_cny"],costs))}

    refs=[]
    for fee,haircut in [("20","0"),("20","5"),("40","0")]:
        cfg=load("week7-boundary.json")
        cfg["boundary"]["haircut_pct"]=haircut
        cfg["order_input"]["order"]["fees"]["total"]=fee
        cfg["order_input"]["review_input"]["ledger_input"]["sales"][0]["fee"]=fee
        ans=solve(cfg)
        refs.append([ans[k]["yield_pct"] for k in ("last_covered","first_short")])
        check("7. 边界两侧差一分：费用"+fee+"、折价"+haircut,
              [ans[k]["due_gap"] for k in ("last_covered","first_short")]==["0.00","0.01"])
    check("7. 与存档的三组对标一致",refs==[[r[k]["quantlib"]["yield_pct"] for k in ("last_covered","first_short")]
                                     for r in load("results/week7-quantlib.json")["results"]])
    cfg=load("week7-boundary.json")
    cfg["order_input"]=load("week6-quote.json")
    cfg["order_input"]["order"]["execution"]="unfilled"
    ledger=cfg["order_input"]["review_input"]["ledger_input"]
    ledger["sales"][0]["face"]="0"
    for timing in ("receipts_first","unknown"):
        ledger["same_day_order"]=timing
        res=solve(cfg)
        check("7. 保留原报价，未成交不求收益率："+timing,
              res["order_check"]=="未成交" and res["payment_basis"]=="无出售账本" and
              res["boundary_applicable"] is False and res["without_sale_due_gap"]=="3650.00")
    cfg=load("week7-boundary.json")
    cfg["boundary"]["lower_yield_pct"]="0.00000100000000000000000000000000001"
    check("7. 拒绝超精度非零尾数",solve(cfg)["status"]=="输入不足")
    for key,value in [("upper_yield_pct","5000"),("haircut_pct","99.99")]:
        cfg=load("week7-boundary.json")
        cfg["boundary"][key]=value
        check("7. 负净款超模型范围："+key,solve(cfg)["reason_code"]=="gross_below_fee")
    sections["w7"]={"boundary_pairs_pct":refs,"without_sale_due_gap":res["without_sale_due_gap"],
                    "boundary_applicable_if_unfilled":res["boundary_applicable"]}
    return {"version":"0.6.2","reviewed":"2026-12-16","unit":"CNY","checks":len(tested),
            "passed":tested,"results":sections}


if __name__ == "__main__":
    print(json.dumps(verify(),ensure_ascii=False,indent=2))
