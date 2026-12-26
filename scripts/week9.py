"""Public reproduction with optional, local-only historical data check."""
import json,sys,hashlib,argparse
from pathlib import Path
from decimal import Decimal as D, ROUND_HALF_UP
from datetime import date
from market_calendar import TradingCalendar
from quantlib_real_bond import verify
EX=Path(__file__).resolve().parents[1]/"examples"
def read(p):return json.loads(p.read_text(encoding="utf-8-sig"))
def f(x):return format(x,'.12f')
def check(ok,msg):
    if not ok:raise ValueError(msg)
def run(book=None):
    fx=read(EX/'week9-gk25ddh2.json')
    check(fx['terms']['code']=='244356.SH' and fx['terms']['coupon_per_100']=='1.85','核对券码与票面利率')
    old=verify(fx)
    check(old==read(EX/'results/week9-gk25ddh2-quantlib.json'),'原六组对照结果有变')
    data=read(EX/'week9-gk25ddh2.json')
    data['samples']=[{'id':d,'label':'日期端点比较','settlement':d,'after_record_close':False} for d in ['2026-10-23','2026-10-27','2026-10-30']]+data['samples']
    calc=verify(data)
    cal=TradingCalendar()
    rows=[]
    for row in calc['samples'][:3]:
        dt=date.fromisoformat(row['settlement'])
        nxt=date.fromisoformat(cal.shift(dt,1)['date'])
        start=date.fromisoformat(row['accrual_start'])
        unit=D('1.85')/365
        a=(dt-start).days+1
        b=(nxt-start).days
        check(start==date(2025,12,11) and row['accrual_days']==a-1,'名义计息天数')
        for side in ('decimal','quantlib'):
            check(abs(D(row['metrics']['accrued'][side])-unit*(a-1)) <= D('0.000000000051'),'独立应计复核')
        rows.append(dict(date=str(dt),following=str(nxt),model_days=a-1,A_days=a,B_days=b,
                         A=f(a*unit),B=f(b*unit),discriminates=a!=b,model=row['metrics']))
    check([r['A_days'] for r in rows]==[317,321,324] and [r['B_days'] for r in rows]==[319,321,326],'日历')
    check(rows[1]['model']==old['samples'][0]['metrics'],'共同观察日')
    report=dict(code='244356.SH',release='0.9.4',module_version='0.9.0',old_cases=6,distinct_cases=8,
                basis='每百元，2% 年复利，NoLeap。A 含观察日，B 截至下一交易日前一日。',dates=rows)
    if book:
        from wind_review import audit
        report['market']=audit(book)['bonds']['244356.SH']
    return report
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--wind',type=Path)
    opt=cli.parse_args()
    print(json.dumps(run(opt.wind),ensure_ascii=False,indent=2))
