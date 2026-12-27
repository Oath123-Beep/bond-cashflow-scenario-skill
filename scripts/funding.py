"""逐笔核算至最后一个付款日。输入为组合清单与可选的分析参数。"""
import argparse,json,re
from datetime import date,time,timedelta
from decimal import Decimal as D
from copy import deepcopy
from pathlib import Path
from controls import require, evidence, fill, grade, move
from entitlement_ledger import ledger_v3,number,money,cash_input,out,iso
from portfolio_compare import make_scenario,check_offers
from portfolio_alm import stressed
EX=Path(__file__).resolve().parents[1]/'examples'
ZERO=D(0)
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))

def fee_rule(gross,face,rule):
    require(isinstance(rule,dict) and set(rule)<={'fixed','gross_bp','face_bp','min','max'} and rule,'请核对费用字段')
    v={k:number(z,k) for k,z in rule.items()}
    charge=v.get('fixed',ZERO)+(gross*v.get('gross_bp',ZERO)+face*v.get('face_bp',ZERO))/10000
    charge=max(v.get('min',ZERO),charge)
    if 'max' in v:
        require(v['max']>=v.get('min',ZERO),'费用上限低于下限')
        charge=min(charge,v['max'])
    return money(charge) if face else ZERO

def choices(fx,total,limit=2000):
    """按千元枚举，单券单笔。"""
    check_offers(fx)
    size=cash_input(total,'卖出总额')
    require(size>0 and size%1000==0,'卖出总额须为正千元整数倍')
    keys=sorted(fx['offers'])
    cap=[int(D(str(fx['offers'][k]['available_face']))//1000) for k in keys]
    results=[]
    def visit(i,left,sales):
        if i==len(keys):
            if not left:
                require(len(results)<limit,'组合超过上限，请缩小面额范围')
                results.append({'name':'组合'+str(len(results)+1),'sell_face':sales})
            return
        for amt in range(max(0,left-sum(cap[i+1:])),min(left,cap[i])+1):
            visit(i+1,left-amt,{**sales,**({keys[i]:str(amt*1000)} if amt else {})})
    visit(0,int(size/1000),{})
    require(results,'总面额超过可售上限')
    return results

def cash_events(book,ledger,times,rate):
    """同一时刻按原收付约定，旧欠优先。未付余额按日终余额计至下一事件日。"""
    receipts_first=book['same_day_order']=='receipts_first'
    require(book['same_day_order'] in ('receipts_first','requirements_first') and book['arrears_policy']=='oldest_first','请选择收付顺序并按最早到期补付')
    require(isinstance(times,dict),'时刻表按事件名填写 HH:MM')
    events=[]
    def add(day,key,amount,due,priority):
        require(key not in seen,'事件编号重复')
        seen.add(key)
        at=times.get(key)
        if at is not None:
            require(isinstance(at,str) and re.fullmatch(r'[0-2]\d:[0-5]\d',at),'请填写 HH:MM')
            time.fromisoformat(at)
        events.append((day,at or '12:00',int(due==receipts_first),priority,key,due,amount))
    seen=set()
    for row in ledger['rows']:
        for r in row['receipt_details']:
            add(row['date'],r['bond_id']+'/'+r['id'],D(r['amount']),False,0)
    for r in book['requirements']:
        add(r['date'],'due/'+r['id'],D(str(r['amount'])),True,r.get('priority',0))
    require(set(times)<=seen,'时刻表中存在未入账的事件')
    for dt in {r[0] for r in events}:
        daily=[e[4] for e in events if e[0]==dt]
        if set(daily)&times.keys():
            require(all(times.get(k) for k in daily),'同一日的每笔收支都要给出时刻')
    cash=D(str(book['initial_cash']))
    prev=date.fromisoformat(book['as_of'])
    arrears=peak=area=ZERO
    first=bind=None
    log=[]
    for dt,at,_,__,key,due,amount in sorted(events):
        today=date.fromisoformat(dt)
        area+=arrears*(today-prev).days
        prev=today
        if due:
            short=max(ZERO,amount-cash)
            cash=max(ZERO,cash-amount)
            arrears+=short
            if short and not first:first=dt
        else:
            short=ZERO
            cash+=max(ZERO,amount-arrears)
            arrears=max(ZERO,arrears-amount)
        if arrears>peak:peak,bind=arrears,dt
        log.append(dict(date=dt,time=times.get(key),key=key,change=out(-amount if due else amount),
                        gap=out(short),cash=out(cash),unpaid=out(arrears)))
    area+=arrears*(date.fromisoformat(book['analysis_through'])-prev).days
    require((cash,arrears)==(D(ledger['closing_cash']),D(ledger['outstanding_arrears'])),'日终余额与现金账不一致')
    return dict(first_gap=first,peak_date=bind,buffer=out(peak),area_yuan_days=out(area),
                financing_proxy=out(area*number(rate,'资金年利率')/36500),
                closing_cash=out(cash),outstanding=out(arrears),events=log)

def value(ledger,book,yield_pct):
    end=date.fromisoformat(book['analysis_through'])
    y=number(yield_pct,'期末估值收益率')/100
    if ledger.get('pending_receipts') or any(x['amount'] is None for x in ledger['entitlements']):
        return {'status':'有待收款或待核权益，暂缓估值'}
    flows=[(r['bond_id'],D(r['amount']),D((date.fromisoformat(r['payment_date'])-end).days)/365)
           for r in ledger['entitlements'] if r['payment_date']>book['analysis_through']]
    def pv(r):return sum((a/(1+r)**t for b,a,t in flows),ZERO)
    total=pv(y)
    dur=sum((a*t/(1+y)**(1+t) for b,a,t in flows),ZERO)/total if total else None
    by_bond={b:out(sum(a/(1+y)**t for k,a,t in flows if k==b)) for b in sorted({k for k,a,t in flows})}
    return {'status':'按剩余权益估值','pv_by_bond':by_bond,'pv':out(total),'modified_duration':format(dur,'.6f') if dur is not None else None,
            'dv01':format((pv(y-D('.0001'))-pv(y+D('.0001')))/2,'.6f'),
            'net_assets':out(total+D(ledger['closing_cash'])-D(ledger['outstanding_arrears']))}

def evaluate(fx,spec,*,fee=None,shock_bp=0,haircut=0,funding_pct='3',mark_pct='2',times=None,execution=None):
    held=check_offers(fx)
    require(set(spec)=={'sell_face','name'},'请填写方案名及面额')
    sales=make_scenario(spec,fx,held)['sales'] if spec['sell_face'] else []
    book=deepcopy(fx['base'])
    require(not book.get('sales'),'请把出售安排写入 plans，避免重复')
    by_id={b['id']:b for b in book['bonds']}
    require(not execution or (set(execution)<={'fill_total','fill_ratio','filled_face','fill_by_plan'} and sales),'请核对成交字段')
    amounts=fill(spec,execution or {})
    book['sales']=[]
    for sale in sales:
        bid=sale['bond_id']
        face=amounts[bid]
        require(0<=face<=cash_input(sale['face'],'申报量') and face%1000==0,'成交量超出申报或步长不符')
        if not face:continue
        sale['face']=out(face)
        if D(str(shock_bp)) or number(haircut,'全价折让'):
            sale['dirty_price_per_100']=format(stressed(sale,by_id[bid],D(str(shock_bp)),D(str(haircut))),'.12f')
        gross=money(face*D(str(sale['dirty_price_per_100']))/100)
        if fee is not None:sale['fee']=out(fee_rule(gross,face,fee))
        book['sales'].append(sale)
    ledger=ledger_v3(book)
    if ledger['unknowns']:return dict(name=spec['name'],status='待补资料',missing=ledger['unknowns'],buffer=None)
    ans=cash_events(book,ledger,times or {},funding_pct)
    return dict(name=spec['name'],status='情景',sell=spec['sell_face'],filled={k:out(v) for k,v in amounts.items()},
                fees=out(sum((D(str(a['fee'])) for a in book['sales']),ZERO)),
                net=out(sum((D(a['net_proceeds']) for a in ledger['sale_details']),ZERO)),
                remaining=out(sum(held.values())-sum(amounts.values())),calendar_unverified=bool(ledger['calendar_gaps']),
                settlement_review=ledger.get("settlement_review",[]),calendar_version=ledger.get("calendar_version"),
                unchecked_dates=sorted({item['date'] for item in ledger['calendar_gaps']}),
                **ans,valuation=value(ledger,book,mark_pct))

def edge(fx,spec,low=-200,high=500,**opts):
    """以0.01bp为步长。全价按本息现值比调整，费用斜率小于1，净回款随冲击单调不增。"""
    a,b=[D(str(x))*100 for x in (low,high)]
    require(a<b and a>-1020000 and a==int(a) and b==int(b),'区间端点按0.01bp输入')
    require('shock_bp' not in opts,'搜索区间内逐点重算冲击')
    fee=opts.get('fee') or {}
    require(number(fee.get('gross_bp',0),'费率')<10000,'成交额费率须小于100%')
    def calc(x):return evaluate(fx,spec,shock_bp=D(x)/100,**opts)
    a,b=int(a),int(b)
    left,right=calc(a),calc(b)
    if left['buffer'] is None or right['buffer'] is None:return {'status':'待补资料'}
    if D(left['buffer']):return {'status':'区间内均有缺口','date':left['first_gap']}
    if not D(right['buffer']):return {'status':'区间内均可付'}
    while b-a>1:
        mid=(a+b)//2
        if D(calc(mid)['buffer']):b=mid
        else:a=mid
    r=calc(b)
    require(D(calc(a)['buffer'])==0 and D(r['buffer'])>0,'边界两侧不一致')
    return dict(status='存在边界',last_ok_bp=str(D(a)/100),first_miss_bp=str(D(b)/100),
                model_yield_pct=str(D('2')+D(a)/10000),date=r['first_gap'],short=r['buffer'])

def issuer_stress(fx,issuer_by_bond,issuer,days=0):
    require(isinstance(days,int) and days>=0 and set(issuer_by_bond)=={x['id'] for x in fx['base']['bonds']},'发行人或延迟天数缺失')
    o=deepcopy(fx)
    ids=[b for b,g in issuer_by_bond.items() if g==issuer]
    require(set(ids)==set(issuer_by_bond),'共同冲击仅适用于全部持仓同一发行人的案例')
    for b in o['base']['bonds']:
        for r in b['cashflows']:
            if r['kind']=='coupon':
                d=r['customer_available_date']
                d.update(date=str(iso(d['date'],'票息可用日')+timedelta(days=days)),status='scenario',source='共同延迟假设')
    return o

def fee_cap(fx,spec,**opts):
    """反推每笔固定费用，最高不超过最小一笔成交毛款。"""
    require('fee' not in opts,'按每笔相同固定费用反推')
    first=evaluate(fx,spec,fee={'fixed':0},**opts)
    if first['buffer'] is None:return {'status':'待补资料'}
    if D(first['buffer']):return {'status':'零费用也会迟付','date':first['first_gap']}
    receipts=[D(r['change']) for r in first['events'] if '/sale-' in r['key']]
    if len(receipts)!=sum(D(q)>0 for q in first['filled'].values()) or not receipts:
        return {'status':'无可比较的期内卖券收入'}
    low,high=0,int(min(receipts)*100)
    def probe(cents):
        return evaluate(fx,spec,fee={'fixed':D(cents)/100},**opts)
    if D(probe(high)['buffer'])==0:return {'status':'上限由成交毛款决定','cap':out(D(high)/100)}
    while high-low>1:
        mid=(low+high)//2
        if D(probe(mid)['buffer']):high=mid
        else:low=mid
    miss=probe(high)
    return {'status':'存在边界','cap':out(D(low)/100),'next':out(D(high)/100),'date':miss['first_gap'],'buffer':miss['buffer']}

def draft(text):
    from request_cash import parse
    return parse(text)

def run(fx,params):
    opts=dict(params)
    total=opts.pop('total',None)
    bounds=opts.pop('bounds',[-200,500])
    require(set(opts)<={'times','funding_pct','mark_pct','fee','execution','haircut'},'请核对分析参数')
    require(fx['portfolio_version']==1,'请使用组合格式1')
    plans=choices(fx,total) if total is not None else fx['plans']
    require(plans and len({s['name'] for s in plans})==len(plans),'请输入不同的方案名')
    result={'source':evidence(fx),'params':params,'plans':[]}
    from conditions import reasons
    result['excluded']=[]
    for s in plans:
        problems=reasons(fx,s,params=opts)
        if problems:
            result['excluded'].append(dict(s,reasons=problems))
            continue
        v=evaluate(fx,s,**opts)
        if bounds is not None and v['buffer'] is not None:
            v['boundary']=edge(fx,s,*bounds,**opts)
            if 'fee' not in opts:v['fee_limit']=fee_cap(fx,s,**opts)
        result['plans'].append(v)
    return result

if __name__=='__main__':
    from market_calendar import use_current
    use_current()
    cli=argparse.ArgumentParser()
    cli.add_argument('input',nargs='?',type=Path)
    cli.add_argument('--params',type=Path)
    cli.add_argument('--text')
    args=cli.parse_args()
    if args.text is None and not args.input:cli.error('请输入组合文件或 --text')
    try:result=draft(args.text) if args.text is not None else run(read(args.input),read(args.params) if args.params else {})
    except (ValueError,ArithmeticError,TypeError,KeyError) as err:cli.error(str(err))
    print(json.dumps(result,ensure_ascii=False,indent=2))
