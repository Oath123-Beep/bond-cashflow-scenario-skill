"""Read-only audit of the 2026 dirty-price export. Raw market data stay local."""
from pathlib import Path
import argparse,hashlib,csv,json
from decimal import Decimal as D, ROUND_HALF_UP
from datetime import date,datetime,timedelta
from market_calendar import TradingCalendar

CUTOFF=date(2026,10,27)
LAST=date(2026,12,18)
START=date(2026,1,5)
CODES={'244356.SH':('GK25DDH2','1.85',12,11)}
if (Path(__file__).parent/'week10.py').exists():
    CODES['243450.SH']=('GK25DDH1','1.88',7,30)

def need(test,note):
    if not test:raise ValueError(note)

def val(x):
    if x is None or (isinstance(x,str) and x.strip() in ('','--','NA','N/A','########')):return None
    try:y=D(str(x))
    except ArithmeticError:raise ValueError('无法识别数值')
    need(y.is_finite() and y>=0,'数值须非负且有限')
    return y

def state(vol,amt):
    if vol is None or amt is None:return '缺报'
    need(bool(vol)==bool(amt),'成交量与成交额的零值不一致')
    return '量额为正' if vol else '量额为零'

def period(start,cutoff,end):
    need(all(type(x) is date and x.year==2026 for x in (start,cutoff,end)) and start<=cutoff<=end,
         '请按时间顺序填写2026年的起点、观察日和终点')
    cal=TradingCalendar()
    need(all(cal.check(x)['state']=='scheduled_open' for x in (start,cutoff,end)),
         '起点、观察日和终点须为计划开市日')
    return start,cutoff,end

def unit_scale(header,title,dirty=False):
    labels=[x.strip() for x in str(header).splitlines() if x.strip()]
    prefix=[title]+(['[债券价格类型]全价'] if dirty else [])
    need(labels[:-1]==prefix and labels[-1] in ('[单位]元','[单位]万元'),
         title+'须明确标注元或万元，请核对列名、全价标识及单位')
    return 10000 if labels[-1]=='[单位]万元' else 1

def normalize(raw,factor):
    x=val(raw)
    return None if x is None else (x*factor if factor!=1 else x)

def split(day,window=(START,CUTOFF,LAST)):
    start,cutoff,end=window
    if day<start or day>end:return '表尾或区间外'
    return '观察期' if day<=cutoff else '事后'

def accrue(code,dt):
    import QuantLib as q
    need(q.__version__=='1.44','需要 QuantLib 1.44')
    _,coupon,m,d=CODES[code]
    start=date(dt.year,m,d)
    if dt<start:start=start.replace(year=dt.year-1)
    end=start.replace(year=start.year+1)
    qd=lambda v:q.Date(v.day,v.month,v.year)
    clock=q.Actual365Fixed(q.Actual365Fixed.NoLeap)
    bond=q.FixedRateCoupon(qd(end),100,float(D(coupon)/100),clock,qd(start),qd(end))
    exact=D(coupon)*(dt-start).days/365
    other=D(str(bond.accruedAmount(qd(dt))))
    need(abs(exact-other)<D('1e-9'),'应计差异过大')
    return exact,other,D(coupon)/365

def row_result(code,dt,dirty,vol,amt,window=(START,CUTOFF,LAST)):
    need(dt.year==2026,'导入仅限2026年度')
    need(dirty is not None and dirty>0,'缺少有效全价')
    status=state(vol,amt)
    a,b,unit=accrue(code,dt)
    q=lambda x:str(x.quantize(D('0.0000000001'),rounding=ROUND_HALF_UP))
    return [split(dt,window),status,q(a),q(b),q(abs(a-b)),q(dirty-a),q(a+unit),q(dirty-a-unit),
            q(amt*100/vol) if status=='量额为正' else '']

def summary(rows):
    complete=[r for r in rows if r[2] is not None and r[3] is not None]
    active=[r for r in complete if r[2]>0]
    streak=longest=0
    for dt,price,v,a in rows:
        streak=streak+1 if state(v,a)=='量额为零' else 0
        longest=max(longest,streak)
    return dict(dates=len(rows),complete=len(complete),positive=len(active),zero=len(complete)-len(active),
        missing=len(rows)-len(complete),last_positive=str(active[-1][0]) if active else None,
        face=str(sum((r[2] for r in active),D(0))),amount=str(sum((r[3] for r in active),D(0))),
        longest_zero=longest,trailing_zero=streak,positive_pct=round(len(active)*100/len(complete),4) if complete else None)

def increments(code,rows,trace=None,window=(START,CUTOFF,LAST)):
    """Two successive zero-volume days, away from a coupon reset. Prices have four decimals."""
    cal=TradingCalendar()
    _,coupon,m,d=CODES[code]
    reset=date(2026,m,d)
    unit=D(coupon)/365
    pairs=[]
    for (u,p,v,a),(t,q,w,b) in zip(rows,rows[1:]):
        if (v,a,w,b)!=(0,0,0,0) or u<reset<=t:continue
        x,y=[date.fromisoformat(cal.shift(k,1)['date']) for k in (u,t)]
        if u<reset<=y:continue
        h=unit*(t-u).days
        g=unit*(y-x).days
        if trace is not None:
            money=lambda z:format(z,'.10f')
            trace.append([code,u,t,split(t,window),x,y,money(q-p),money(h),money(q-p-h),
                          money(g),money(q-p-g),'是' if h!=g else '否'])
        pairs.append((abs(q-p-h)<=D('.0001'),abs(q-p-g)<=D('.0001'),h!=g))
    return dict(pairs=len(pairs),distinguishing=sum(z for _,_,z in pairs),
                observed_day=sum(i and z for i,j,z in pairs),following_day=sum(j and z for i,j,z in pairs))

def inspect_sheet(ws,code,intervals=None,window=(START,CUTOFF,LAST)):
    start,cutoff,end=period(*window)
    need(ws['B3'].value==code and ws['B4'].value==CODES[code][0],'代码或简称冲突')
    need([x.value for x in ws[6][:7]]==['Date','open_b','high_b','low_b','originclose_b','volume_b','amount_b'],'核对第6行字段。仅用未复权全价')
    need(str(ws['E5'].value).splitlines()==['收盘价','[债券价格类型]全价'],'E列应为未复权收盘全价')
    fv=unit_scale(ws['F5'].value,'成交量')
    fa=unit_scale(ws['G5'].value,'成交额',True)
    records={}
    trace=[]
    for n,row in enumerate(ws.iter_rows(min_row=7,max_col=7,values_only=True),7):
        if not any(x is not None for x in row):continue
        dt=row[0]
        if isinstance(dt,datetime):dt=dt.date()
        if isinstance(dt,str):dt=date.fromisoformat(dt)
        need(isinstance(dt,date) and dt not in records,'缺少日期或日期重复')
        p,v,a=val(row[4]),normalize(row[5],fv),normalize(row[6],fa)
        detail=row_result(code,dt,p,v,a,window)
        records[dt]=(dt,p,v,a)
        trace.append([code,dt,ws.title+'!E'+str(n)+':G'+str(n),p,v,a,*detail])
    calendar=TradingCalendar()
    expected={start+timedelta(days=i) for i in range((end-start).days+1)
              if calendar.check(start+timedelta(days=i))['state']=='scheduled_open'}
    need({k for k in records if start<=k<=end}==expected,'缺少交易日期或混入非交易日，请核对原表')
    rows=[records[d] for d in sorted(expected)]
    result={k:summary([r for r in rows if split(r[0],window)==k]) for k in ('观察期','事后')}
    result['全区间']=summary(rows)
    for key,part in [('观察期',[r for r in rows if r[0]<=cutoff]),('全区间',rows)]:
        result[key]['changes']=increments(code,part,intervals if key=='全区间' else None,window)
    result['区间外']=[str(d) for d in sorted(set(records)-expected)]
    result['观察日全价']=str(records[cutoff][1])
    result['换算至元的乘数']={'F':fv,'G':fa}
    return result,sorted(trace,key=lambda x:x[1])

def audit(path,folder=None,*,start=START,cutoff=CUTOFF,end=LAST):
    window=period(start,cutoff,end)
    import openpyxl
    path=Path(path)
    wb=openpyxl.load_workbook(path,data_only=True,read_only=True)
    data={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'source':'E原始全价 F成交量元 G成交额元','start':str(start),'cutoff':str(cutoff),'end':str(end),'bonds':{}}
    details=[['代码','日期','原始位置','收盘全价','成交量元','成交额元','区间','状态','模型应计不含当日','QuantLib应计','应计绝对差','模型倒算净价','含当日应计候选','含当日倒算净价','成交额与量折百元比值']]
    intervals=[['代码','前观察日','后观察日','后观察日所属区间','前日下一交易日','后日下一交易日','全价变化','A日息增量','实际变化减A','B日息增量','实际变化减B','可区分']]
    try:
        for code in CODES:
            matches=[s for s in wb if s['B3'].value==code]
            need(len(matches)==1,'券码缺失或重复 '+code)
            data['bonds'][code],trace=inspect_sheet(matches[0],code,intervals,window)
            details+=trace
    finally:wb.close()
    if folder:
        out=Path(folder)
        out.mkdir(exist_ok=True,parents=True)
        for fn in ('逐日核验.csv','样本统计.json','相邻日残差.csv'):
            need(not (out/fn).exists(),'请使用新的输出目录，避免覆盖核验记录')
        with (out/'逐日核验.csv').open('w',newline='',encoding='utf-8-sig') as fp:csv.writer(fp).writerows(details)
        with (out/'相邻日残差.csv').open('w',newline='',encoding='utf-8-sig') as fp:csv.writer(fp).writerows(intervals)
        (out/'样本统计.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    return data
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('file')
    a.add_argument('--out')
    for name,default in [('start',START),('cutoff',CUTOFF),('end',LAST)]:
        a.add_argument('--'+name,type=date.fromisoformat,default=default)
    args=a.parse_args()
    print(json.dumps(audit(args.file,args.out,start=args.start,cutoff=args.cutoff,end=args.end),ensure_ascii=False,indent=2))
