"""成交、日期和证据核对。所有金额按人民币元填报。"""
from decimal import Decimal as D
from datetime import datetime
from entitlement_ledger import cash_input, iso, number
import argparse,csv,json,math
from pathlib import Path

def require(flag,msg):
    if not flag:
        raise ValueError(msg)

def move(item,target,later):
    cur=item.get('date')
    require(cur,'原可用日期待核，先补原日期')
    delta=(iso(target,'调整日')-iso(cur,'原日期')).days
    require(delta>=0 if later else delta<0,'请核对方向。延迟日应不早于原日期，提前日应早于原日期')
    return target

def fill(spec,case):
    keys=set(case)&{'filled_face','fill_total','fill_ratio','fill_by_plan'}
    require(len(keys)<=1,'成交量只选一种口径')
    req={k:cash_input(v,k) for k,v in spec['sell_face'].items()}
    if not keys:
        return req
    k=next(iter(keys))
    value=case[k]
    if k=='filled_face':
        require(len(req)==1,'拆单请用 fill_total、fill_ratio 或 fill_by_plan')
        return {bid:cash_input(value,k) for bid in req}
    if k=='fill_by_plan':
        m=value.get(spec['name']) if isinstance(value,dict) else None
        require(isinstance(m,dict) and set(m)==set(req),'逐笔成交须逐方案列出全部委托，未成交填0')
        result={bid:cash_input(v,bid) for bid,v in m.items()}
    elif k=='fill_ratio':
        r=number(value,k)
        require(r<=1,'成交比例应在0至1之间')
        result={bid:q*r for bid,q in req.items()}
    else:
        total=cash_input(value,k)
        size=sum(req.values())
        require(total<=size and total%1000==0,'合计面额须在委托内且为千元整数倍')
        # 按申报面额比例分配整手，余数相同按券码排序。
        lots=int(total/1000)
        result={bid:(q*lots//size)*1000 for bid,q in req.items()}
        remaining=lots-int(sum(result.values())/1000)
        for bid in sorted(req,key=lambda b:(-(req[b]*lots%size),b))[:remaining]:
            result[bid]+=1000
        require(sum(result.values())==total,'成交总量不等')
    require(all(0<=x<=req[b] and x%1000==0 for b,x in result.items()),'逐券成交须在申报面额内且为千元整数倍')
    return result

def grade(offer):
    sale=offer['sale']
    src=sale['price_source']
    e=offer.get('evidence',{})
    require(isinstance(e,dict),'请按字段填写报价依据')
    kind=e.get('type')
    def ok(name):
        return isinstance(e.get(name),str) and bool(e[name].strip())
    if '零成交' in src or '估值' in src or kind=='valuation':
        return 'D'
    if kind=='history' or '历史' in src:
        return 'C'
    if kind in ('execution','bid'):
        if not all(ok(x) for x in ('ref','bond','account','date','basis')):return 'U'
        if (e['bond'],e['account'],e['date'],e['basis'])!=(sale['bond_id'],sale['account_id'],sale['trade_date']['date'],'dirty'):return 'U'
        if number(e.get('price',0),'price')!=number(sale['dirty_price_per_100'],'全价') or not cash_input(e.get('face',0),'face'):return 'U'
        if kind=='execution':
            return 'A' if ok('statement') and ok('available') and e['available']==sale['customer_available_date']['date'] and sale['customer_available_date']['status']=='verified' else 'U'
        if not all(ok(x) for x in ('valid_until','at','checked_at')):return 'U'
        timestamps=[datetime.fromisoformat(e[x]) for x in ('at','checked_at','valid_until')]
        return 'B' if (timestamps[0]<=timestamps[1]<=timestamps[2] and timestamps[1].date().isoformat()==e['date'] and e.get('side')=='bid') else 'U'
    if kind=='scenario' or (kind is None and any(s in src for s in ('模拟','假设','示例','情景'))):return 'E'
    return 'U'

def evidence(fx):
    labels={'A':'回报与流水字段齐备，待人工核原件','B':'有效买价，待成交','C':'历史行情','D':'估值或零成交记录','E':'模拟价格','U':'来源或字段待核'}
    return {b:{'grade':g,'basis':labels[g],'source':o['sale']['price_source']} for b,o in fx['offers'].items() for g in [grade(o)]}

def check_plan(data,spec):
    for bid,qty in spec['sell_face'].items():
        if bid not in data['offers']:continue
        o=data['offers'][bid]
        g=grade(o)
        require(g!='U','请说明报价来源。模拟值请明确标记，成交和买价请补证据字段')
        if 'evidence' in o:
            if g in ('A','B'):
                face=cash_input(o['evidence']['face'],'证据面额')
                amount=cash_input(qty,'申报面额')
                require((amount==face if g=='A' else amount<=face),'证据面额与方案不匹配')
        if g in ('C','D'):
            require(o.get('evidence',{}).get('use_as_scenario') is True,'历史行情、估值或零成交字段仅供参考。若用于压力假设，请明确 use_as_scenario')

def calibrate(path,cutoff):
    """按给定次序求相邻变动。缺失交易日须留空行，不填补缺失收益率。"""
    end=iso(cutoff,'截止日')
    with Path(path).open('r',encoding='utf-8-sig',newline='') as h:
        rows=list(csv.DictReader(h))
    series=set()
    values=[]
    last=None
    for row in rows:
        dt=iso(row['date'],'日期')
        if dt>end:continue
        require(last is None or dt>last,'同一条序列须按日期升序且每天仅一行')
        last=dt
        series.add(row['series'].strip())
        y=D(row['yield_pct']) if row['yield_pct'].strip() else None
        require(y is None or y.is_finite(),'请填写百分数')
        values.append(y)
    require(len(series)==1 and '' not in series,'每次导入一条有名称的序列')
    diffs=sorted((b-a)*100 for a,b in zip(values,values[1:]) if None not in (a,b))
    require(len(diffs)>=20,'有效相邻变动少于20个，补足数据再算分位数')
    return dict(series=series.pop(),cutoff=cutoff,last=str(last),n=len(diffs),
                change_bp={str(k):str(diffs[math.ceil(len(diffs)*k/100)-1]) for k in [5,50,95,99]})

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('file',type=Path)
    cli.add_argument('--cutoff')
    args=cli.parse_args()
    answer=calibrate(args.file,args.cutoff) if args.cutoff else evidence(json.loads(args.file.read_text('utf-8-sig')))
    print(json.dumps(answer,ensure_ascii=False,indent=2))

