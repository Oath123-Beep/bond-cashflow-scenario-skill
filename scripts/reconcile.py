"""两套成交口径的条件、边界、反例与控制组。单位为元。"""
from decision import book, EX, screen, read, D, deepcopy, current_calendar, out, require
from liquidity import compare
from funding import evaluate, edge
import json

def summarize(r):
    return {k:r[k] for k in ('net','first_gap','buffer','closing_cash','outstanding')}

def recheck():
    fx=book()
    orderbook=read(EX/'market-cost.json')
    mid={k:v for k,v in orderbook.items() if k!='books'}
    thin=deepcopy(orderbook)
    thin['books']['GK25DDH2-244356.SH']['bids'].pop()
    with current_calendar():
        rows={}
        for key,pol in [('原全价',mid),('两档买价',orderbook)]:
            report={}
            plans=compare(fx,pol)['plans']
            for spec,r in zip(fx['plans'],plans):
                # 以2月付款后结余及两笔持仓票息独立推导，以分为边界。
                a=spec['name'].startswith('甲')
                aug=D(r['net'])-3650+D('940' if a else '864.80')
                both=aug+D('1776' if a else '1850')
                cap=min(aug-1150,both-2950)+20
                one=dict(fx,plans=[spec])
                for plus in [D(0),D('.01')]:
                    bound=compare(one,pol,{'fee':{'fixed':cap+plus}})['plans'][0]
                    require(D(bound['buffer'])==plus,'手续费边界核对失败')
                count=0
                for x in map(D,['1100','1130.80','1130.81','1134.80','1134.81','1150','1162','1162.01','1166','1166.01','1190']):
                    for y in map(D,['1780','1800','1820','1870']):
                        other=deepcopy(one)
                        req=other['base']['requirements']
                        req[2]['amount'],req[3]['amount']=out(x),out(y)
                        trial=compare(other,pol)['plans'][0]
                        require(D(trial['buffer'])==max(0,x-aug,x+y-both),'付款边界与账本不符')
                        count+=1
                        if x==1100 and y==1870:rev=summarize(trial)
                report[spec['name']]=dict(base=summarize(r),august_cap=out(aug),joint_cap=out(both),
                    august_with_december_1800=out(min(aug,both-1800)),fixed_fee_cap=out(cap),
                    reversed_1100_1870=rev,grid_checks=count)
            rows[key]=report
        dry=screen(fx,thin,4000)
        delayed=deepcopy(fx)
        delayed['base']['same_day_order']='requirements_first'
        later=compare(delayed,orderbook)['plans']
        raw=read(EX/'week8-portfolio.json')
        same=[(x['net'],x['buffer'],x['first_gap']) for x in compare(raw,orderbook)['plans']]==[
              (x['net'],x['buffer'],x['first_gap']) for x in plans]
        require(same,'事后日期核对改变了原情景')
        held=evaluate(fx,{'name':'全部持有','sell_face':{}})
        return {'units':'元；固定出售4000元面额，按每只实际卖出的券收20元；对照组全部持有',
          'comparison':rows,'unchanged_after_date_review':same,
          'thin_book':{'sold_by_rank':[dict(r['sell'],buffer=r['buffer']) for r in dry['plans']],
                       'excluded':dry['excluded']},
          'no_sale':summarize(held),'requirements_first':[summarize(x) for x in later],
          'relative_shock_from_2pct_mid_only':[edge(fx,s) for s in fx['plans']]}
if __name__=='__main__':
    print(json.dumps(recheck(),ensure_ascii=False,indent=2))

