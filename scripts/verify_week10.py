"""Replay both weeks and try invalid schedules."""
import json
from decimal import Decimal as D
from week10 import valuations,decision,price,EX,check,read
from verify_week9 import verify

def verify10():
    w9=verify()
    prices=valuations()
    check(prices==read(EX/'results/week10-pricing.json'),'定价结果有变化')
    samples=prices['samples']
    for i,j in [(0,6),(7,8)]:
        a,b=samples[i],samples[j]
        check(a['code']==b['code'] and a['discount']=='ACT/365F' and b['discount']=='NoLeap','对照券码与口径')
        check([x[:2] for x in a['cashflows']]==[x[:2] for x in b['cashflows']],'改变贴现口径不应改写票息')
        check(D(a['metrics']['dirty']['decimal'])<D(b['metrics']['dirty']['decimal']),'闰日方向')
    bond=read(EX/'week10-terms.json')['bonds'][0]
    bad=[dict(record='2027-07-28'),dict(target='2027-07-31'),dict(nominal=bond['nominal'][:-1]),dict(payments=bond['nominal'])]
    for fields in bad:
        try:price({**bond,**fields},'2026-10-27')
        except ValueError:continue
        raise ValueError('应拦截 '+str(fields))
    out=decision()
    check(out==read(EX/'results/week10-decision.json'),'付款结果有变化')
    for r in out['grid']:
        x,y=map(D,(r['august'],r['december']))
        expected=['2027-08-02' if x>a else ('2027-12-15' if x+y>b else None) for a,b in [(D(1190),D(2966)),(D('1134.8'),D('2984.8'))]]
        check(expected==r['first_gap'],'首缺日')
    return dict(week9=w9,valuations=len(samples),metric_pairs=len(samples)*5,invalid_schedules=len(bad),
                payment_pairs=len(out['grid']),stress_pairs=len(out['stress']))
if __name__=='__main__':
    print(json.dumps(verify10(),ensure_ascii=False))

