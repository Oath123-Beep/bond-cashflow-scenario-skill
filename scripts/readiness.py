"""核对委托启动日期、补款成本与观察期成交记录。"""
from datetime import date
from decimal import Decimal as D,ROUND_HALF_UP
from pathlib import Path
import csv,argparse,json
from market_calendar import TradingCalendar
from decision import book,read,EX,deepcopy,require
from liquidity import compare

def money(x):
    return format(D(x).quantize(D('.01'),rounding=ROUND_HALF_UP),'f')

def latest_start(due,wait,lag=1,before=True):
    """每个开市日尝试一次。wait 是首次足额成交前的失败次数，lag 按开市日计。"""
    cal=TradingCalendar()
    require(cal.check(due)['state']=='scheduled_open','本例要求付款日为已核对的开市日')
    require(all(type(k)==int and 0<=k<=370 for k in (wait,lag)) and type(before)==bool,'请核对等待天数和同日先后')
    def prev(x,n):
        for _ in range(n):
            x=cal.shift(x,-1)['date']
            require(x,'日期超出已核对的开市安排')
        return x
    available=prev(due,int(not before))
    trade=prev(available,lag)
    return dict(due=due,failed=wait,lag=lag,before_cutoff=before,start=prev(trade,wait),trade=trade,available=available)

def windows(obs,face=4000):
    """按交易日连续取窗。成交面额为全市场日汇总。"""
    require(face>0,'请输入正面额')
    days=sorted(obs)
    cal=TradingCalendar()
    require(all(cal.check(d)['state']=='scheduled_open' for d in days) and all(cal.shift(u,1)['date']==v for u,v in zip(days,days[1:])),'请提供连续交易日')
    counts=[]
    for n in (1,3,5,10):
        result=dict(days=n,complete=0,missing=0,zero=0,partial=0,enough=0)
        for start in range(len(days)-n+1):
            block=[obs[x] for x in days[start:start+n]]
            if None in block:
                result['missing']+=1
                continue
            result['complete']+=1
            total=sum(x[0] for x in block)
            result['zero' if total==0 else 'partial' if total<face else 'enough']+=1
        counts.append(result)
    positive=[v for v in obs.values() if v and v[0]>0]
    return dict(windows=counts,aggregate_per100=money(100*sum(v[1] for v in positive)/sum(v[0] for v in positive)) if positive else None)

def history(path):
    from wind_review import audit
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        stats=audit(path,d)
        with (Path(d)/'逐日核验.csv').open(encoding='utf-8-sig') as f:
            rows=[r for r in csv.reader(f) if r[6]=='观察期']
    out={}
    for code in stats['bonds']:
        samples={r[1]:None if r[7]=='缺报' else (D(r[4]),D(r[5])) for r in rows if r[0]==code}
        out[code]=windows(samples)
    return out

def study():
    fx=book()
    fee=read(EX/'market-cost.json')
    keys=sorted(fx['offers'])
    fee['books'][keys[1]]['bids']=fee['books'][keys[1]]['bids'][:1]
    def case(first,extra='0'):
        inp=deepcopy(fx)
        inp['base']['initial_cash']=money(D(inp['base']['initial_cash'])+D(extra))
        inp['plans']=[dict(name='两券分售',sell_face={keys[0]:str(first),keys[1]:'2000'})]
        return compare(inp,fee)['plans'][0]
    base=case(2000)
    deficit=D(base['buffer'])
    prefund=case(2000,deficit)
    more=case(3000)
    require(prefund['buffer']==more['buffer']=='0.00','请重算资金需求')
    days=(date.fromisoformat(base['first_gap'])-date.fromisoformat(fx['base']['as_of'])).days
    rates=[]
    for rate in ['1.3886','3','5']:
        rate_day=D(rate)/36500
        rates.append(dict(rate=rate,reserve_cost=money(deficit*days*rate_day),credit_cost=money(D(base['funding']['area'])*rate_day)))
    def entry(r):
        return {k:r[k] for k in ['net','fees','depth','first_gap','buffer','net_assets']}
    due=fx['base']['requirements'][1]['date']
    fills=[]
    for spec in fx['plans']:
        for amount in (0,2000,4000):
            row=compare(dict(fx,plans=[spec]),read(EX/'market-cost.json'),{'execution':{'filled_face':str(amount)}})['plans'][0]
            fills.append(dict(plan=spec['name'],face=amount,**entry(row)))
    return dict(fills=fills,dates=[latest_start(due,w,1,b) for b in (True,False) for w in (0,1,3,5,10)],
        split=entry(base),reserve=entry(prefund),sell_more=entry(more),reserve_days=days,
        reserve_adjusted=money(D(prefund['net_assets'])-deficit),interest=rates,
        incremental_net=money(D(more['net'])-D(base['net'])),
        asset_difference=money(D(base['net_assets'])-D(more['net_assets'])),
        assumptions='每券一次协商出售，二期买量2000元。预留现金从观察日算到8月付款日，借款按未付积数计单利。期末净资产差额另列。')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--wind',help='本地学校全价导出表')
    a=cli.parse_args()
    report=study()
    if a.wind:report['history']=history(a.wind)
    print(json.dumps(report,ensure_ascii=False,indent=2))
