import argparse, csv
if not __debug__:
    raise SystemExit("Run Python without -O to enable the numeric checks.")
parser = argparse.ArgumentParser(description="Recalculate the published scenario results.")
parser.add_argument("--require-stata", action="store_true", help="Also require the completion flag from a local do run.do")
args = parser.parse_args()
from pathlib import Path
from datetime import date
from decimal import Decimal as D, ROUND_HALF_UP
from itertools import product
s=Path(__file__).resolve().parent/'results'
def read(name):
    with (s/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def day(t):return date.fromisoformat(t)
def round2(x):return D(x).quantize(D('0.01'),rounding=ROUND_HALF_UP)
def val(plan,b):
    # Reprice each sold cash flow independently in Decimal.
    annual=D('1.02')+D(b)/10000
    c,pays,price=(('1.88',['2027-07-30','2028-07-31'],'98.50') if plan else ('1.85',['2027-12-13','2028-12-11'],'98'))
    def pv(rate):return sum((D(c)+100*i)/rate**(D((day(t)-day('2027-02-26')).days)/365) for i,t in enumerate(pays))
    return round2(40*D(price)*pv(annual)/pv(D('1.02')))
def coverage(name, keys, expected):
    rows = read(name)
    actual = {tuple(D(row[key]) for key in keys) for row in rows}
    assert len(rows) == len(actual) and actual == set(expected), name + ": missing, duplicate or unexpected case"

coverage("grid_summary", ("tier","shock","fee"), product(range(2), range(-100,101,50), (0,10,D("15.20"),20,30,40,50)))
coverage("execution", ("plan","tier","filled","when"), product(range(2),range(2),range(0,4001,1000),range(7)))
coverage("carry", ("plan","pair","k"), product(range(2),range(1,5),range(6)))
coverage("resolution", ("tier","step"), product(range(2),(1,5,25)))
n=0
for r in read('grid_summary'):
    a,b=[int(100*(val(i,r['shock'])-D(r['fee'])-4*int(r['tier']))) for i in (0,1)]
    buckets=[0]*4
    for x,y in product(range(80000,150001,2500),range(150000,220001,2500)):
        aa=min(a-365000,a-365000+94000-x,a-365000+94000-x+177600-y)>=0
        bb=min(b-365000,b-365000+86480-x,b-365000+86480-x+185000-y)>=0
        buckets[int(not bb)+2*int(not aa)]+=1
        n+=1
    assert buckets==[int(r[k]) for k in ('both','onlya','onlyb','neither')],r
assert n==58870
print('Paired price/fee/payment grid matched (Decimal)',n)
for r in read('execution'):
    plan,tier,q,w=[int(r[k]) for k in ['plan','tier','filled','when']]
    rec=D(q)*(D(98)+D('.5')*plan)/100-20*(q>0)-(D('.05')*min(q,2000)+D('.15')*max(q-2000,0))*tier/100
    bal=D(1350); lo=0;area=0;last=day('2027-02-26')
    events=[(last,1,-5000),(day(['2027-02-26','2027-02-26','2027-03-01','2027-03-02','2027-03-03','2027-03-04','2027-03-05'][w]),2 if w else 0,rec),
            (day('2027-07-30'),0,(50000-q*plan)*D('.0188')),(day('2027-08-02'),0,-1150),
            (day('2027-12-13'),0,(100000-q*(1-plan))*D('.0185')),(day('2027-12-15'),0,-1800)]
    for t,z,v in sorted(events):
        area+=max(0,-bal)*(t-last).days;bal+=v;lo=min(lo,bal);last=t
    assert area==D(r['exposure']) and -lo==D(r['peak']) and bal==D(r['terminal'])
print('Daily exposures and peak shortfalls matched',len(read('execution')))
for r in read('carry'):
    plan=int(r['plan']);x,y,rate=[D(r[k]) for k in ['x','y','rate']]
    last=day('2026-10-27'); bal=D(2500)
    for t,flow in [('2026-12-11',1850),('2026-12-15',-3000),('2027-02-26',-1100+20*plan),('2027-07-30',D(940)-D('75.2')*plan),('2027-08-02',-x),('2027-12-13',1776+74*plan),('2027-12-15',-y)]:
        t=day(t);bal=min(bal,0)+max(bal,0)*(1+rate)**(D((t-last).days)/365)+flow;last=t
        if t.month==8:assert abs(bal-D(r['aug']))<D('1e-7')
    assert abs(bal-D(r['dec']))<D('1e-7')
print('Cash return paths matched',len(read('carry')))
for r in read('resolution'):
    # For each X count admissible Y on a closed integer grid using the two inequalities.
    j=int(r['tier']);h=int(r['step']);both=na=nb=0
    for x in range(800,1501,h):
        def count(cap,total):return max(0,min((total-x-1500)//h+1,700//h+1)) if x<=cap else 0
        a=count(1190-4*j,2966-4*j);b=count(1134-4*j,2984-4*j)
        both+=min(a,b);na+=a;nb+=b
    assert [both,na-both,nb-both]==[int(r[k]) for k in ('both','onlya','onlyb')]
print('Grid resolution checks matched',len(read('resolution')))
print("Published CSV checks passed.")
if args.require_stata:
    flag = s / "PASS.txt"
    if not flag.exists() or not flag.read_text(encoding="utf-8-sig").startswith("PASS."):
        raise SystemExit("Local Stata marker missing or invalid. Run do run.do in stata/ first.")
    print("Local Stata completion marker found.")
