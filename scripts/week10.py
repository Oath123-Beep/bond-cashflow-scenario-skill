"""Fixed coupon amounts, separate accrual and discount clocks; matched payment tests."""
import argparse,json
from datetime import date,timedelta
from decimal import Decimal as D,localcontext
from copy import deepcopy
from pathlib import Path
from portfolio_compare import analyze
from portfolio_alm import simulate
from week9 import read,check,EX
day=date.fromisoformat

def fmt(n):return format(n,'.10f')
def price(terms,asof,passed=False,skip_leap=False):
    import QuantLib as q
    check(q.__version__=='1.44','本对照使用 QuantLib 1.44')
    start=day(terms['issue'])
    nominal=[start]+list(map(day,terms['nominal']))
    pay=list(map(day,terms['payments']))
    c=D(terms['coupon'])
    check(len(nominal)==4 and len(pay)==3 and all(d==date(start.year+i,start.month,start.day) for i,d in enumerate(nominal)),'名义日期')
    when=day(asof)
    check(start<=when<nominal[-1],'结算日超出范围')
    rate=D('0.02')
    cutoff=day(terms['record'])
    target=day(terms['target'])
    check(target in pay,'目标付息日')
    prev=target-timedelta(days=1)
    while prev.weekday()>=5:
        prev-=timedelta(days=1)
    check(cutoff==prev,'登记日与周末顺延假设不符')
    check(when.weekday()<5 and not any(b<=when<d for b,d in zip(nominal[1:],pay)),'顺延期间另核')
    check(not passed or when==cutoff,'只比较指定登记日的两个过户顺序')
    check(when==cutoff or not any(cutoff<when<d and d==day(terms['target']) for d in pay),'登记后付息前另核')
    def qd(d):return q.Date(d.day,d.month,d.year)
    cal=q.WeekendsOnly()
    clock=q.Actual365Fixed(q.Actual365Fixed.NoLeap)
    disc=clock if skip_leap else q.Actual365Fixed()
    def days(a,b,nl):
        n=(b-a).days
        if nl:
            n-=sum(a<date(y,2,29)<=b for y in range(a.year,b.year+1) if y%4==0)
        return n
    flows=[]
    leg=[]
    for i,d in enumerate(pay):
        a,b=nominal[i:i+2]
        check(d==b+timedelta(days=max(0,7-b.weekday()) if b.weekday()>=5 else 0),'支付日不符')
        check(qd(d)==cal.adjust(qd(b),q.Following),'QuantLib 顺延')
        # The coupon clock runs between nominal dates. Cash is paid on d.
        ex=q.Date() if not passed or d!=day(terms['target']) else qd(cutoff)
        cp=q.FixedRateCoupon(qd(d),100,float(c/100),clock,qd(a),qd(b),qd(a),qd(b),ex)
        check(abs(D(str(cp.amount()))-c)<D('1e-10'),'顺延日或闰日改变了票息')
        if a<=when<b:
            interest=c*D(days(a,when,True))/365-(c if passed else 0)
            qinterest=D(str(cp.accruedAmount(qd(when))))
            accrued_days=days(a,when,True)
        if d>when and not (passed and d==day(terms['target'])):
            flows.append((d,c))
        if cp.date()>qd(when) and not(cp.exCouponDate()!=q.Date() and cp.exCouponDate()<=qd(when)):
            leg.append(q.SimpleCashFlow(cp.amount(),cp.date()))
    flows.append((pay[-1],D(100)))
    leg.append(q.SimpleCashFlow(100,cal.adjust(qd(nominal[-1]),q.Following)))
    check(len(leg)==len(flows) and all(qd(d)==x.date() and abs(D(str(x.amount()))-v)<D('1e-9') for (d,v),x in zip(flows,leg)),'逐项现金流')
    terms_t=[(D(days(when,d,skip_leap))/365,v) for d,v in flows]
    def pv(y):return sum(v/(1+y)**t for t,v in terms_t)
    dirty=pv(rate)
    duration=sum(t*v/(1+rate)**(t+1) for t,v in terms_t)/dirty
    qrate=q.InterestRate(.02,disc,q.Compounded,q.Annual)
    qdirty=D(str(q.CashFlows.npv(leg,qrate,False,qd(when),qd(when))))
    qduration=D(str(q.CashFlows.duration(leg,qrate,q.Duration.Modified,False,qd(when))))
    qy=D(str(q.CashFlows.yieldRate(leg,float(dirty),disc,q.Compounded,q.Annual,False,qd(when),qd(when),1e-12,300,0.03)))
    lo,hi=D('-.3'),D('1')
    for _ in range(92):
        mid=(hi+lo)/2
        if pv(mid)>qdirty:lo=mid
        else:hi=mid
    y=(hi+lo)/2
    check(max(abs(qy-rate),abs(y-rate))*10000 < D('.01'),'反算利率')
    metrics={}
    for key,a,b in [('dirty',dirty,qdirty),('accrued',interest,qinterest),('clean',dirty-interest,qdirty-qinterest),
                    ('duration_years',duration,qduration),('yield_bp',y*10000,qy*10000)]:
        tol=D('.01') if key=='yield_bp' else D('.0001')
        check(abs(a-b)<=tol,(terms['code'],when,key,a,b))
        metrics[key]=dict(decimal=fmt(a),quantlib=fmt(b),abs_diff=format(abs(a-b),'.12f'),limit=str(tol))
    return dict(code=terms['code'],settlement=asof,after_record_close=passed,accrued_days=accrued_days,
                discount='NoLeap' if skip_leap else 'ACT/365F',cashflows=[[d.isoformat(),str(v),days(when,d,skip_leap)] for d,v in flows],metrics=metrics)

def valuations():
    t=read(EX/'week10-terms.json')
    with localcontext() as ctx:
        ctx.prec=40
        a,b=t['bonds']
        rows=[price(a,x,flag) for x,flag in [('2026-10-27',False),('2027-07-28',False),('2027-07-29',False),('2027-07-29',True),('2027-07-30',False),('2028-03-01',False)]]
        rows.extend([price(a,'2026-10-27',skip_leap=True),price(b,'2026-10-27'),price(b,'2026-10-27',skip_leap=True)])
        old=read(EX/'results/week9-dates.json')['dates'][1]['model']
        for key in ('clean','dirty','accrued'):
            check(old[key]['decimal']==rows[-1]['metrics'][key]['decimal'],'二期跨周不一致')
        for key,expected in zip(('dirty','accrued','clean','duration_years'),('100.2392348614','0.4584109589','99.7808239025','1.7088884430')):
            check(rows[0]['metrics'][key]['decimal']==expected,'普通日锚点 '+key)
        diff=D(rows[2]['metrics']['dirty']['decimal'])-D(rows[3]['metrics']['dirty']['decimal'])
        check(abs(diff-D('1.88')/D('1.02')**(D(1)/365))<D('1e-9'),'转移票息')
        return {'quantlib':'1.44','yield_pct':2,'nominal_coupon_basis':'NoLeap','samples':rows,'registration_delta':fmt(diff)}

def decision():
    fx=read(EX/'week8-portfolio.json')
    cfg=read(EX/'week8-alm-config.json')
    original=read(EX/'results/week8-alm.json')
    from market_calendar import historical_calendar
    with historical_calendar():
        check(simulate(fx,cfg)==original,'历史八情景')
    for b in read(EX/'week10-terms.json')['bonds']:
        asset=next(x for x in fx['base']['bonds'] if x['id'].endswith(b['code']))
        flows=[(x['date'],D(x['amount_per_100'])) for x in asset['cashflows']]
        check(flows==[(d,D(b['coupon'])) for d in b['payments'] if d>fx['base']['as_of']]+[(b['payments'][-1],D(100))],'定价与组合现金流不同')
    grid={}
    for a in (108000,110000,113480,113481,115000,116600,116601,119000,119001,120000):
        for d in (175000,177600,180000,182000,185000,187000,188000,296600-a,296601-a,298480-a,298481-a):
            if (a,d) in grid: continue
            so=deepcopy(fx)
            for i,v in enumerate((a,d)):
                so['base']['requirements'][2+i]['amount']=str(D(v)/100)
            plans=analyze(so)['timing']['receipts_first']['plans']
            observed=[int(D(p['minimum_extra_opening_cash'])*100) for p in plans.values()]
            check(observed==[max(0,a-119000,a+d-296600),max(0,a-113480,a+d-298480)],(a,d))
            grid[a,d]=dict(august=str(D(a)/100),december=str(D(d)/100),buffer=[format(D(o)/100,'.2f') for o in observed],
                        first_gap=[p['first_gap_on_booked_cash'] for p in plans.values()])
    check(len(grid)==104,'网格')
    cases=[dict(id=k,label=k,shock_bp=h,haircut_pct=r) for k,h,r in [('base-price',0,0),('rate',50,0),('slip',0,5),('both',50,5)]]
    paths=simulate(fx,{**cfg,'cases':cases})['scenarios']
    stress={s['id']:[p['opening_buffer'] for p in s['plans']] for s in paths}
    check(list(stress.values())==[['0.00','15.20'],['17.85','42.25'],['180.00','212.20'],['212.16','237.90']],'单因素与组合')
    return dict(units='元，顺序为甲、乙',distinct_pairs=len(grid),stress=stress,
                demonstration=[grid[k] for k in [(115000,180000),(110000,185000),(115000,182000),(110000,187000)]],grid=list(grid.values()))

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--pricing',action='store_true')
    print(json.dumps(valuations() if cli.parse_args().pricing else decision(),ensure_ascii=False,indent=2))
