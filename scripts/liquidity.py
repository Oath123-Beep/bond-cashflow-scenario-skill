"""逐笔分解成交折让与融资成本。盘口按每百元全价、逐档可售面额输入。"""
from funding import D, ZERO, read, money, out, require, number, cash_input, evaluate, run, grade, deepcopy, fill, argparse, json, Path
from datetime import date
import csv

def rate_from(path,asof,field):
    require(field in ('DR007','R007'),'选择 DR007 或 R007')
    with Path(path).open(encoding='utf-8-sig',newline='') as h:
        rows=[r for r in csv.DictReader(h) if r['date']==asof]
    require(len(rows)==1 and rows[0].get(field),'观察日缺少该利率或日期重复，请指定有依据的利率')
    return str(number(rows[0][field],field))

def book_cost(book,face,ref):
    require(set(book)=={'ask','bids','source'} and str(book['source'] or '').strip(),'请注明买卖报价的来源或模拟条件')
    ask=number(book['ask'],'卖一')
    require(book['bids'] and face>0,'须提供买方报价和成交面额')
    last=ask
    gross=ZERO
    left=face
    for row in book['bids']:
        require(len(row)==2,'每档填全价和该档面额')
        price=number(row[0],'买价')
        size=cash_input(row[1],'买量')
        require(ZERO<price<=last and size>0 and size%1000==0,'请核对买价次序、卖一和各档千元面额')
        took=min(left,size)
        gross+=took*price/100
        last=price
        left-=took
    require(not left,'报价深度不足，请降低成交量或补充报价')
    bid=D(str(book['bids'][0][0]))
    mid=(ask+bid)/2
    require(ref==mid,'请用同一时点买一与卖一的中价做基准，避免重复扣价差')
    start=money(mid*face/100)
    best=money(bid*face/100)
    gross=money(gross)
    return dict(source=book['source'],mid=str(mid),bid=str(bid),face=out(face),
                vwap=str(gross*100/face),gross=out(gross),reference=out(start),
                spread=out(start-best),depth=out(best-gross))

def finance(events,through,rate,days,min_days,base_fee):
    require(days in (360,365) and min_days in (0,1),'计息基数选360或365，日内最低计息选0或1天')
    daily={}
    for e in events:
        peak,_=daily.get(e['date'],(ZERO,ZERO))
        daily[e['date']]=max(peak,D(e['unpaid'])),D(e['unpaid'])
    points=list(daily)
    area=extra=ZERO
    count=0
    for k,day in enumerate(points):
        end=points[k+1] if k+1<len(points) else through
        span=(date.fromisoformat(end)-date.fromisoformat(day)).days
        require(span>=0,'付款日在分析期外')
        peak,balance=daily[day]
        area+=balance*span
        if peak>0 and not balance:
            extra+=peak*min_days
            count+=1
    interest=money((area+extra)*rate/100/days)
    return dict(interest=out(interest),intraday_fee=out(count*base_fee),intraday_days=count,
                additional_yuan_days=out(extra),area=out(area),annual_pct=str(rate),day_basis=days)

def compare(fx,policy,params=None):
    from conditions import reasons,check_books
    from funding import check_offers
    check_offers(fx)
    check_books(fx,policy)
    require(fx['plans'] and len({s['name'] for s in fx['plans']})==len(fx['plans']),'请给各方案分别命名')
    plans,excluded=[],[]
    for spec in fx['plans']:
        issues=reasons(fx,spec,policy,params)
        if issues:
            excluded.append(dict(spec,reasons=issues))
            continue
        one=_calculate(dict(fx,plans=[spec]),policy,params)['plans'][0]
        plans.append(dict(one,sell=spec['sell_face']))
    return dict(plans=plans,excluded=excluded,candidates=len(fx['plans']),
                rate_source=policy['rate_source'],status='有可比较方案' if plans else '没有符合条件的方案')

def _calculate(fx,policy,params=None):
    require(set(policy)<={'books','annual_pct','funding_bp','rate_source','day_basis','intraday_min_days','intraday_fee'},'未知成本字段')
    opts=dict(params or {})
    require(set(opts)<={'fee','execution','times','mark_pct'},'深度报价已含成交折让，请核对参数')
    require(isinstance(policy.get('rate_source'),str) and policy['rate_source'].strip(),'请给出资金利率依据')
    rate=number(policy['annual_pct'],'资金利率')+number(policy.get('funding_bp',0),'加点')/100
    books=policy.get('books',{})
    require(isinstance(books,dict) and set(books)<=set(fx['offers']),'盘口券码与组合不匹配')
    results=[]
    require(fx.get('portfolio_version')==1,'请使用组合格式1')
    require(fx['plans'] and len({s['name'] for s in fx['plans']})==len(fx['plans']),'方案为空或名称重复')
    for spec in fx['plans']:
        original=evaluate(fx,spec,funding_pct=rate,**opts)
        require(original['buffer'] is not None,'可用日期或权益尚未核实')
        new=deepcopy(fx)
        parts={}
        for key,qty in original['filled'].items():
            if not D(qty) or not books:continue
            require(key in books,'缺少成交券盘口')
            offer=new['offers'][key]
            require(grade(offer)=='E','重定价请用模拟中价副本，保留原成交和报价凭证')
            f=offer['sale']
            b=book_cost(books[key],D(qty),D(str(f['dirty_price_per_100'])))
            parts[key]=b
            f.update(dirty_price_per_100=b['vwap'],price_source='模拟逐档成交，依据'+str(b['source']))
        net=evaluate(new,spec,funding_pct=rate,**opts)
        calc=finance(net['events'],fx['base']['analysis_through'],rate,policy.get('day_basis',365),
                     policy.get('intraday_min_days',0),cash_input(policy.get('intraday_fee',0),'日内固定费'))
        require(calc['area']==net['area_yuan_days'],'欠款积数不符')
        spread=sum((D(k['spread']) for k in parts.values()),ZERO)
        depth=sum((D(k['depth']) for k in parts.values()),ZERO)
        explicit=D(net['fees'])
        reference=D(original['net'])+D(original['fees'])
        require(reference-spread-depth-explicit==D(net['net']),'交易费用与净款没有对齐')
        credit=D(calc['interest'])+D(calc['intraday_fee'])
        assets=net['valuation'].get('net_assets')
        results.append(dict(name=spec['name'],trades=parts,spread=out(spread) if books else None,
          depth=out(depth) if books else None,fees=out(explicit),net=net['net'],reference_gross=out(reference),
          cost=out(explicit+spread+depth+credit),scope='含买卖价差和逐档折让' if books else '按输入全价，仅计费用和资金成本',
          first_gap=net['first_gap'],buffer=net['buffer'],prior_buffer=original['buffer'],funding=calc,
          net_assets=assets,after_financing=out(D(assets)-credit) if assets is not None else None,
          events=net['events'],calendar_unverified=net['calendar_unverified'],unchecked_dates=net['unchecked_dates'],
          settlement_review=net["settlement_review"],calendar_version=net["calendar_version"],
          closing_cash=net['closing_cash'],outstanding=net['outstanding'],valuation=net['valuation']))
    return dict(rate_source=policy['rate_source'],plans=results)

if __name__=='__main__':
    from market_calendar import use_current
    use_current()
    c=argparse.ArgumentParser()
    c.add_argument('portfolio')
    c.add_argument('policy')
    c.add_argument('--rates')
    c.add_argument('--field',choices=['DR007','R007'],default='R007')
    c.add_argument('--params')
    a=c.parse_args()
    try:
        fx,pol=read(a.portfolio),read(a.policy)
        if a.rates:
            day=fx['base']['as_of']
            pol.update(annual_pct=rate_from(a.rates,day,a.field),rate_source=day+' '+a.field+' 固定年化情景')
        print(json.dumps(compare(fx,pol,read(a.params) if a.params else {}),ensure_ascii=False,indent=2))
    except (KeyError,ValueError,ArithmeticError,TypeError,OSError) as err:c.error(str(err))
