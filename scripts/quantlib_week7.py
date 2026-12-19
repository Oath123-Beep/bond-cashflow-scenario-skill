"""Compare three published scenarios against an independently discounted QuantLib leg."""
from decimal import Decimal as D, ROUND_HALF_UP
import json

from verify_week7 import EXAMPLES, evaluate, read


def benchmark():
    try:
        import QuantLib as ql
    except ImportError:
        raise SystemExit('对照需要 QuantLib，请安装 requirements-quantlib.txt 中的版本')
    base = read(EXAMPLES/'week7-boundary.json')
    settlement = ql.Date(26,2,2027)
    leg = ql.Leg([ql.SimpleCashFlow(1.85,ql.Date(13,12,2027)),
                  ql.SimpleCashFlow(101.85,ql.Date(11,12,2028))])

    def pv(rate):
        return ql.CashFlows.npv(leg,rate,ql.Actual365Fixed(),ql.Compounded,
                                ql.Annual,False,settlement,settlement)

    reference = pv(0.02)
    comparisons = []
    for name, discount, fee in [('四千元基准',0,20),('四千元另折价5%',0.05,20),('费额提高',0,40)]:
        def at(tick):
            full = 98 * pv(tick/100_000_000) / reference * (1-discount)
            gross = (D(str(full))*40).quantize(D('0.01'),rounding=ROUND_HALF_UP)
            net = gross - fee
            return dict(yield_pct=format(D(tick)/1_000_000,'.6f'), dirty_price_per_100=format(full,'.10f'),
                        net=format(net,'.2f'), due_gap=format(max(D(0),D(3650)-net),'.2f'))
        low, high = 0, 8_000_000
        if D(at(low)['due_gap']) or not D(at(high)['due_gap']):
            raise ValueError(f'{name}：两端未夹住预期的覆盖边界')
        while high-low > 1:
            mid=(low+high)//2
            if D(at(mid)['due_gap']) == 0:
                low=mid
            else:
                high=mid
        skill = evaluate(base,name)
        pair = {}
        for k,tick in [('last_covered',low),('first_short',high)]:
            ref=at(tick)
            got={field:skill[k][field] for field in ref}
            if any(ref[field] != got[field] for field in ('yield_pct','net','due_gap')) or abs(
                    D(ref['dirty_price_per_100'])-D(got['dirty_price_per_100']))>D('0.0000000001'):
                raise AssertionError((name,ref,got))
            pair[k] = dict(quantlib=ref,skill=got)
        comparisons.append(dict(case=name,fee=fee,haircut_pct=round(discount*100),**pair))
    return dict(quantlib_version=ql.__version__,settlement='2027-02-26',convention='ACT/365F，年复利',
                anchor_price_per_100=98,base_yield_pct=2,face=4000,needed_net=3650,
                buyer_cashflows=[['2027-12-13','1.85'],['2028-12-11','101.85']],
                base_pv_per_100=format(reference,'.10f'),results=comparisons)


if __name__ == '__main__':
    print(json.dumps(benchmark(),ensure_ascii=False,indent=2))
