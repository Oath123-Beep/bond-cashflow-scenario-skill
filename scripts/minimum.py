"""在给定买量和可售持仓内，先求按时付款的最小面额，再比较同面额的剩余资产。"""
import argparse,json
from itertools import product
from math import prod
from decision import book,read,EX,D,current_calendar,require,deepcopy
from funding import check_offers,evaluate,out
from liquidity import compare
from conditions import check_books
from order_review import RULES

def optimize(fx,policy,*,fee=None,mark_pct='2',limit=2000):
    with current_calendar():
        return _solve(fx,policy,fee,mark_pct,limit)

def _solve(fx,policy,fee,mark_pct,limit):
    check_offers(fx)
    check_books(fx,policy)
    require(policy.get('books'),'搜索出售量前请提供各券买价和承接量')
    require(isinstance(limit,int) and 0<limit<=2000,'组合上限须在1至2000之间')
    keys=sorted(fx['offers'])
    options=[]
    bounds={}
    for k in keys:
        offer=fx['offers'][k]
        route=offer.get('route','协商')
        require(route in RULES,'请核对申报方式')
        minimum,step=RULES[route]
        bids=policy['books'].get(k,{}).get('bids',[])
        depth=sum(int(D(str(t[1]))) for t in bids)
        cap=min(int(D(str(offer['available_face']))),depth)
        bounds[k]=dict(route=route,depth=depth,ceiling=cap,minimum=minimum,step=step)
        if not bids:
            bounds[k]['note']='缺少买方报价，仅计算保留该券的方案' if k not in policy['books'] else '买盘为空，本次保留该券'
        elif cap<minimum:
            bounds[k]['note']='可卖面额低于常规申报起点，本次保留该券'
        count=max(0,1+(cap-minimum)//step)
        require(count<limit,'单券档位过多，请缩小可售上限')
        options.append([0,*range(minimum,cap+1,step)])
    require(prod(map(len,options))<=limit,'超过组合上限，请缩小搜索范围')
    base=evaluate(fx,{'name':'持有','sell_face':{}},mark_pct=mark_pct)
    require(base['buffer'] is not None,'先核对持有时各笔收入和付款时间')
    require('net_assets' in base['valuation'],'请核对期末权益和待收款')
    # 持有不发生交易费用，期末仍有未付款时只比较缺口，不进入按期组。
    rows=[dict(sell={},face=0,net='0.00',fees='0.00',buffer=base['buffer'],
               first_gap=base['first_gap'],net_assets=base['valuation']['net_assets'])]
    excluded=[]
    for idx,vec in enumerate(product(*options)):
        if not sum(vec):continue
        sales={k:str(v) for k,v in zip(keys,vec) if v}
        request=dict(fx,plans=[dict(name='候选'+str(idx),sell_face=sales)])
        params={'mark_pct':mark_pct}
        if fee is not None:params['fee']={'fixed':fee}
        res=compare(request,policy,params)
        if res['excluded']:
            excluded.extend(res['excluded'])
            continue
        x=res['plans'][0]
        require(x['net_assets'] is not None,'有待收款，先核对分析截止日')
        rows.append(dict(sell=sales,face=sum(vec),**{k:x[k] for k in ('net','fees','buffer','first_gap','net_assets')}))
    good=sorted((r for r in rows if D(r['buffer'])==0),
        key=lambda r:(r['face'],-D(r['net_assets']),D(r['fees']),tuple(r['sell'].items())))
    closest=min(rows,key=lambda r:(D(r['buffer']),r['face'],-D(r['net_assets'])))
    return {'scope':'按所列报价量、可售面额和常规申报步长搜索，每券最多一笔。持有也参与比较。',
            'bounds':bounds,'mark_pct':str(mark_pct),'excluded':excluded,'checked':len(rows),
            'on_time':len(good),'minimum':good[0] if good else None,
            'tied_minimum':[r for r in good if r['face']==good[0]['face']],
            'lowest_gap':closest,'all':rows}

def audit():
    fx=book()
    pol=read(EX/'market-cost.json')
    thin=deepcopy(pol)
    thin['books']['GK25DDH2-244356.SH']['bids'].pop()
    reverse=deepcopy(fx)
    reverse['base']['requirements'][2]['amount']='1100'
    reverse['base']['requirements'][3]['amount']='1870'
    late=deepcopy(fx)
    late['base']['same_day_order']='requirements_first'
    scenarios={}
    for label,source,cost in [('基准',fx,pol),('二期买量减半',fx,thin),('支出移至年底',reverse,pol),('先付后收',late,pol)]:
        scenarios[label]=optimize(source,cost)
    for mark in ['1','3']:
        scenarios['估值利率'+mark+'%']=optimize(fx,pol,mark_pct=mark)
    funding=[]
    for rate in ['1.3886','3','5']:
        with current_calendar():
            v=compare(fx,dict(pol,annual_pct=rate,rate_source='固定年利率情景'))['plans'][1]
        funding.append({'annual_pct':rate,'gap':v['buffer'],'yuan_days':v['funding']['area'],
                        'interest':v['funding']['interest'],'after_financing':v['after_financing']})
    return {'cases':scenarios,'financing_B':funding}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--portfolio')
    parser.add_argument('--policy')
    parser.add_argument('--fee')
    parser.add_argument('--mark-pct',default='2')
    parser.add_argument('--audit',action='store_true')
    x=parser.parse_args()
    if x.audit:
        if x.portfolio or x.policy or x.fee is not None or x.mark_pct!='2':parser.error('--audit 只复算随包示例')
        result=audit()
    else:
        if not x.portfolio or not x.policy:parser.error('请同时指定 --portfolio 和 --policy')
        result=optimize(read(x.portfolio),read(x.policy),fee=x.fee,mark_pct=x.mark_pct)
    print(json.dumps(result,ensure_ascii=False,indent=2))

