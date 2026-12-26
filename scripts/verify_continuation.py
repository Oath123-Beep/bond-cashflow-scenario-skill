"""Verify saved A/B ALM tables and optionally the QuantLib fixture."""
import argparse
import csv
from decimal import Decimal as D
import io
import json
from pathlib import Path

from portfolio_alm import simulate
from portfolio_compare import analyze
from quantlib_real_bond import verify as validate_bond

EX = Path(__file__).resolve().parents[1] / "examples"
SAVED = EX / "results"


def load(f):
    return json.loads(f.read_text(encoding="utf-8-sig"))


def csv_text(columns, rows):
    s=io.StringIO(newline='')
    out=csv.writer(s,lineterminator="\r\n")
    out.writerow(columns)
    out.writerows(rows)
    return s.getvalue()


def tables(a,q):
    overview=[]; deadlines=[]; rights=[]; market=[]
    for c in a["scenarios"]:
        for plan in c["plans"]:
            name=[c["label"],plan["name"]]
            orders=plan["orders"]
            totals=[format(sum(D(o[k]) for o in orders),".2f") for k in ("requested_face","scenario_filled_face","net")]
            dates=sorted({o["cash_available"]["date"] for o in orders if o["cash_available"]})
            overview.append(name+totals+[" / ".join(dates),plan["first_gap"],plan["sum_due_gaps"],
                                  plan["peak_unpaid"],plan["unpaid_at_end"],plan["cash_at_end"],plan["opening_buffer"]])
            for r in plan["cash_path"]:
                if D(r["due"]) or D(r["all_late_paid_today"]):
                    deadlines.append(name+["付款日" if D(r["due"]) else "仅补付/现金回补日"]+
                                     [r[key] for key in ("date","opening","contract_by_deadline","sale_by_deadline",
                                      "prior_unpaid","prior_paid_before","available_at_cutoff_after_prior",
                                      "due","paid_on_time","due_gap","unpaid_at_cutoff","after_deadline_receipts",
                                      "paid_after","all_late_paid_today","closing","unpaid_at_end_of_day","sum_due_gaps")])
            for r in plan["rights"]:
                rights.append(name+[r["bond_id"],"票息" if r["kind"]=="coupon" else "本金",r["record_date"]["date"],
                                    r["record_date"]["status"],r["payment_date"],r["customer_available_date"]["date"],
                                    r["eligible_face"],r["amount"],"是" if r["within_payment_horizon"] else "否"])
    for x in q["samples"]:
        for metric,v in x["metrics"].items():
            market.append([x["settlement"],x["label"],"有" if x["buyer_2026_coupon"] else "无",
                           {"accrued":"应计 元/百元","clean":"净价 元/百元","dirty":"全价 元/百元",
                            "cross_yield_bp":"相互反算收益率 bp","modified_duration":"修正久期 年"}[metric],
                           v["decimal"],v["quantlib"],v["abs_diff"],v["tolerance"],x["status"]])
    headers=[
      ('alm-overview.csv',['模拟情景','方案','申报面额','假设成交面额','卖券净款','卖券款模拟可用日','首次逾期',
       '各笔到期缺口累计','最高未付(含截止时点)','期末未付','期末现金','全程准时最低增补期初现金'],overview),
      ('alm-deadlines.csv',['模拟情景','方案','行类型','日期','期初现金','截止前新增本息','截止前新增卖券款',
       '期初历史未付','当期扣款前先补历史','扣款时可用现金(扣除先补历史)','应付','准时实付','到期缺口',
       '扣款时未付','扣款后新增款','扣款后补付','当日补历史或超时实付','日终余额','日终未付','累计到期缺口'],deadlines),
      ('alm-rights.csv',['模拟情景','方案','债券','权益类别','登记日','登记日证据状态','本息支付日',
       '客户可用日(模拟)','登记权益面值','本息权益金额','支付日在分析期间'],rights),
      ('quantlib-compare.csv',['估值及交收日','模拟情景','买方有无2026票息','指标','Decimal复算','QuantLib1.44',
       '绝对差','验收上限','结果'],market)]
    return {name:csv_text(cols,rows) for name,cols,rows in headers}


from market_calendar import historical_calendar
@historical_calendar()
def verify(include_quantlib):
    base=load(EX/"week8-portfolio.json"); fx=load(EX/"week8-alm-config.json")
    checked=simulate(base,fx)
    assert checked==load(SAVED/"week8-alm.json")
    fixed=load(SAVED/"week9-gk25ddh2-quantlib.json")
    if include_quantlib:
        actual=validate_bond(load(EX/"week9-gk25ddh2.json"))
        assert actual==fixed,"QuantLib 1.44 逻辑通过但保存的数字不同；复核平台差异后再重建"
    for name,table in tables(checked,fixed).items():
        assert (SAVED/name).read_bytes().decode('utf-8-sig')==table,name
    # Protect the original baseline separately from the new comparison.
    assert analyze(base)==load(SAVED/"week8-portfolio-result.json")
    p={s["id"]:s["plans"] for s in checked["scenarios"]}
    assert checked["checks"]["plan_runs"]==16 and checked["checks"]["verified_deadlines"]==64
    assert p["base"][0]["first_gap"] is None and p["base"][1]["first_gap"]=="2027-08-02"
    assert p["base"][1]["sum_due_gaps"]=="15.20"
    assert p["same-day-after"][0]["first_gap"]=="2027-02-26"
    assert p["same-day-after"][0]["obligations"][1]["same_day_late_payment"]
    assert p["sale-late"][0]["obligations"][1]["fully_paid_date"]=="2027-03-01"
    assert [x["unpaid_at_end"] for x in p["no-fill"]]==["3810.00","3810.00"]
    assert p["partial"][0]["unpaid_at_end"]=="945.50"
    assert p["coupon-late"][0]["obligations"][2]["fully_paid_date"]=="2027-08-03"
    assert all(plan["reconciled"] for pair in p.values() for plan in pair)
    return {"plan_runs":16,"verified_payment_nodes":64,"legacy_base_intact":True,
            "quantlib_cases_executed":len(fixed["samples"]) if include_quantlib else 0,
            "quantlib_status":"PASS" if include_quantlib else "NOT_RUN",
            "csv_files_reproduced":4,"regression_cases":"PASS"}


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="复现接续验证；不改文件")
    cli.add_argument("--with-quantlib",action="store_true")
    args=cli.parse_args()
    print(json.dumps(verify(args.with_quantlib),ensure_ascii=False,indent=2))
