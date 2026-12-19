"""Replicate 244356.SH under a frozen explicitly modeled price convention."""
import argparse
from datetime import date, timedelta
from decimal import Decimal as D, localcontext
import json
from pathlib import Path

from market_calendar import TradingCalendar

EX = Path(__file__).resolve().parents[1] / "examples"


def clock(s):
    return date.fromisoformat(s)


def no_leap(start, end):
    # Count serial days on a 365-day calendar. A leap day shares Feb 28's index.
    def idx(d):
        return d.year * 365 + (date(2001,d.month,28 if (d.month,d.day)==(2,29) else d.day)-date(2001,1,1)).days
    return D(idx(end)-idx(start))/D(365)


def pv(flows, when, y):
    valued = [(no_leap(when, d), amount) for d, _, amount in flows]
    discounted = [(t, amount/(1+y)**t) for t, amount in valued]
    dirty = sum(price for _, price in discounted)
    return dirty, sum(t*price for t, price in discounted)/dirty/(1+y)


def inverse(target, flows, when):
    lo, hi = D("-.3"), D("1.0")
    assert pv(flows,when,lo)[0] > target > pv(flows,when,hi)[0]
    for _ in range(115):
        mid = (lo+hi)/2
        if pv(flows,when,mid)[0] > target:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def fmt(v, n=10):
    return format(v, f".{n}f")


def verify(fx):
    try:
        import QuantLib as ql
    except ImportError as e:
        raise SystemExit("请使用安装了 QuantLib==1.44 的环境；无依赖的多期 ALM 可单独运行。") from e
    if ql.__version__ != "1.44":
        raise ValueError("固定对照版本 QuantLib 1.44；请核对 requirements-quantlib.txt")
    cfg = fx["convention"]
    if (cfg["annual_compounding"], cfg["no_leap_day_count"], cfg["include_settlement_day_cashflows"]) != (True,True,False):
        raise ValueError("本对照固定为年复利、365不计闰日、不含交收日现金流")
    issue = clock(fx["terms"]["issue_date"])
    dates = [clock(x) for x in fx["terms"]["nominal_coupon_dates"]]
    nominal = [issue]+dates
    coupon = D(fx["terms"]["coupon_per_100"])
    principal = D(fx["terms"]["principal_per_100"])
    yy = D(cfg["anchor_ytm_pct"])/100
    calendar=TradingCalendar()
    if calendar.check(dates[0])["state"]!="scheduled_open":
        raise ValueError("首期合同日期须核对官方日历并重算此对照")
    ref = calendar.shift(dates[0],-1)
    assert ref["date"] == fx["coupon_boundary"]["record_date"] and ref["status"] == "derived"
    record = clock(ref["date"])
    # 2026 validated against SSE; 2027/2028 weekends are not a verified annual calendar.
    adjusted = []
    for day in dates:
        roll = day
        while roll.weekday() >= 5:
            roll += timedelta(days=1)
        adjusted.append(roll)
    assert [x.isoformat() for x in adjusted] == fx["terms"]["comparison_coupon_dates"]
    contractual = sorted([(d,"coupon",coupon) for d in adjusted]+[(adjusted[-1],"principal",principal)])
    daycount = ql.Actual365Fixed(ql.Actual365Fixed.NoLeap)
    def qdate(d):
        return ql.Date(d.day,d.month,d.year)
    def pydate(d):
        return clock(d.ISO())
    cal = ql.WeekendsOnly()
    nil = ql.NullCalendar()
    sched = ql.Schedule(qdate(issue),qdate(dates[-1]),ql.Period(ql.Annual),nil,ql.Unadjusted,
                        ql.Unadjusted,ql.DateGeneration.Backward,False)
    debt = ql.BondFunctions
    tolerances = {"dirty":D(".0001"),"clean":D(".0001"),"accrued":D(".0001"),
                  "modified_duration":D(".0001"),"cross_yield_bp":D(".01")}
    rows=[]
    with localcontext() as ctx:
        ctx.prec=45
        for case in fx["samples"]:
            settle = clock(case["settlement"])
            when = qdate(settle)
            # A date-only ex-coupon flag can be used only AFTER the modeled same-day cutoff.
            # Never apply this illustrative one-day flag to future venue rules.
            passed = case["after_record_close"]
            if passed and settle != record:
                raise ValueError("唯一登记日截点须按个券约定另核")
            ex = ql.Period(1,ql.Days) if passed else ql.Period(0,ql.Days)
            bond = ql.FixedRateBond(0,100,sched,[float(coupon/100)],daycount,ql.Following,
                                     float(principal),qdate(issue),cal,ex,nil,ql.Unadjusted,False)
            actual=[]
            future=[]
            for c in bond.cashflows():
                cp=ql.as_coupon(c)
                row=(pydate(c.date()),"coupon" if cp else "principal",D(str(c.amount())))
                actual.append(row)
                if c.date()>when and not (cp and cp.exCouponDate() != ql.Date() and cp.exCouponDate() <= when):
                    future.append(row)
            expect=[flow for flow in contractual if flow[0]>settle and not (passed and flow[0]==adjusted[0])]
            for manual,library in ((contractual,sorted(actual)),(expect,sorted(future))):
                assert [(d,k) for d,k,a in manual]==[(d,k) for d,k,a in library]
                assert all(abs(x[2]-z[2]) <= D(".00000001") for x,z in zip(manual,library))
            start=max(d for d in nominal if d<=settle)
            end=min(d for d in nominal if d>settle)
            accrued=coupon*(no_leap(start,settle) - (no_leap(start,end) if passed else 0))
            dirty,duration=pv(expect,settle,yy)
            clean=dirty-accrued
            qrate=ql.InterestRate(float(yy),daycount,ql.Compounded,ql.Annual)
            qaccr=D(str(bond.accruedAmount(when)))
            qclean=D(str(debt.cleanPrice(bond,qrate,when)))
            qdirty=D(str(ql.CashFlows.npv(bond.cashflows(),qrate,False,when,when)))
            qduration=D(str(debt.duration(bond,qrate,ql.Duration.Modified,when)))
            qround=D(str(debt.bondYield(bond,ql.BondPrice(float(clean),ql.BondPrice.Clean),daycount,
                                          ql.Compounded,ql.Annual,when,1e-12,500,float(yy))))
            iround=inverse(qdirty,expect,settle)
            comp={}
            for name,indep,qlval in [('accrued',accrued,qaccr),('clean',clean,qclean),('dirty',dirty,qdirty),
                                   ('modified_duration',duration,qduration),('cross_yield_bp',iround*10000,qround*10000)]:
                diff=abs(indep-qlval)
                assert diff <= tolerances[name],(case["id"],name,indep,qlval,diff)
                comp[name]={"decimal":fmt(indep),"quantlib":fmt(qlval),"abs_diff":fmt(diff,12),
                            "tolerance":str(tolerances[name])}
            assert abs(qdirty-qclean-qaccr)<D(".000000001")
            assert max(abs(iround-yy),abs(qround-yy))*10000 <= tolerances["cross_yield_bp"]
            rows.append({**case,"accrual_start":start.isoformat(),"next_nominal_coupon":end.isoformat(),
                         "accrual_days":int((no_leap(start,settle)*365).to_integral_value()),
                         "buyer_flows":[[d.isoformat(),kind,fmt(a,2)] for d,kind,a in expect],
                         "buyer_2026_coupon":any(d==adjusted[0] for d,k,a in expect),
                         "metrics":comp,
                         "yield_pct":{"decimal_from_quantlib_dirty":fmt(iround*100),
                                      "quantlib_from_decimal_clean":fmt(qround*100)},"status":"PASS"})
        after=next(x for x in rows if x["id"]=="record-after")
        before=next(x for x in rows if x["id"]=="record-before")
        entitlement_delta=D(before["metrics"]["dirty"]["decimal"])-D(after["metrics"]["dirty"]["decimal"])
        assert abs(entitlement_delta-coupon/(1+yy)**no_leap(record,dates[0])) < D(".000000001")
        assert abs(D(before["metrics"]["accrued"]["decimal"])-D(after["metrics"]["accrued"]["decimal"])-coupon)<D(".000000001")
        assert no_leap(clock("2028-02-28"),clock("2028-03-01"))==D(1)/365
    return {"version":"0.8.0","mode":"cashflow_quantlib_comparison","quantlib_version":ql.__version__,
            "source":fx["source"],"terms":fx["terms"],"convention":cfg,"record_basis":ref,
            "contractual_cashflows":[[d.isoformat(),k,fmt(a,2)] for d,k,a in contractual],
            "samples":rows,"record_delta_dirty_per_100":fmt(entitlement_delta),
            "limitations":fx["limitations"]}


def main():
    parser=argparse.ArgumentParser(description="244356.SH 非付息日与登记截止前后的双轨对照")
    parser.add_argument("input",nargs="?",type=Path,default=EX/"week9-gk25ddh2.json")
    args=parser.parse_args()
    result=verify(json.loads(args.input.read_text(encoding="utf-8-sig")))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
