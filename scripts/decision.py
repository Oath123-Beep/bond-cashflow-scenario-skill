"""比较同一出售总量下的付款能力，订单簿与成本假设从外部输入。"""
import json,argparse
from decimal import Decimal as D
from copy import deepcopy
from latest import book,review,EX
from market_calendar import current_calendar
from funding import choices,read,evaluate,issuer_stress,require,out
from liquidity import compare

def screen(fx,policy,total,params=None):
    data=dict(fx,plans=choices(fx,total))
    with current_calendar():
        report=compare(data,policy,params)
    require(all(r['after_financing'] is not None for r in report['plans']),'请先核对待收款和期末权益')
    report['plans'].sort(key=lambda r:(D(r['buffer']),-D(r['after_financing']),D(r['cost']),r['name']))
    return report

def rank(fx,policy,total):
    return screen(fx,policy,total)['plans']

def demo():
    fx=book()
    policy=read(EX/'market-cost.json')
    with current_calendar():
        ranked=rank(fx,policy,4000)
        late=issuer_stress(fx,{b['id']:'国能大渡河' for b in fx['base']['bonds']},'国能大渡河',7)
        paths={}
        for key,cfg in [('原全价',{}),('两档报价',policy),('费用4.80元',{'fee':{'fixed':'4.80'}})]:
            values=compare(fx,cfg)['plans'] if cfg is policy else [evaluate(fx,p,**cfg) for p in fx['plans']]
            paths[key]=[{k:r[k] for k in ('name','first_gap','buffer','net')} for r in values]
        shocks=[]
        for short,long in [(0,0),(50,0),(0,50),(50,50),(-50,50)]:
            for spec in fx['plans']:
                keys=list(spec['sell_face'])
                bp=short if keys[0].endswith('243450.SH') else long
                res=evaluate(fx,spec,shock_bp=bp)
                shocks.append([short,long,spec['name'],res['net'],res['buffer'],res['first_gap']])
        return {'notice':review(),'inputs':'模拟持仓与两档买价，R007按观察日固定，2027交易日按公告复核',
                'rule':'最低增补升序，同额按扣资金成本后净资产降序、合计成本升序','plans':ranked,
                'paths':paths,'shocks_by_bond_1_and_2_bp':shocks,
                'same_issuer_late_7_days':[evaluate(late,p)['buffer'] for p in fx['plans']]}
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('--portfolio')
    a.add_argument('--policy')
    a.add_argument('--total',type=int)
    v=a.parse_args()
    if any(x is not None for x in vars(v).values()):
        if not all(vars(v).values()):a.error('自定义输入须提供 --portfolio、--policy 和 --total')
        result=screen(read(v.portfolio),read(v.policy),v.total)
    else:result=demo()
    print(json.dumps(result,ensure_ascii=False,indent=2))
