"""Reprice a single sale with fixed buyer cash flows, then run the evidence-reviewed ledger."""
import argparse
from copy import deepcopy
from datetime import date
from decimal import Decimal as D, DecimalException, ROUND_HALF_UP
import json
from pathlib import Path

from input_review import review


def number(value):
    n = D(str(value))
    if not n.is_finite():
        raise ValueError("金额和利率必须是有限数值")
    return n


def fmt(value, places=6):
    return format(value.quantize(D(1).scaleb(-places), rounding=ROUND_HALF_UP), 'f')


def checked(payload):
    report = review(payload)
    result = report['ledger_result']
    if not result or result.get('status') != 'conditional_calculation':
        issues = [i['message'] for i in report['issues'] if i['blocks_calculation']]
        raise ValueError('请核对出售资料或日期顺序：' + '、'.join(issues))
    return result


def buyer_flows(ledger, result):
    bond, = ledger['bonds']
    sale, = ledger['sales']
    settlement = date.fromisoformat(sale['settlement_date']['date'])
    held, sold = number(bond['face_held']), number(sale['face'])
    if sold <= 0:
        raise ValueError('出售面值应为正数')
    terms = {f['id']: f for f in bond['cashflows']}
    flows = []
    for right in result['entitlements']:
        pay = date.fromisoformat(right['payment_date'])
        if pay < settlement:
            continue
        if right['eligible_face'] is None:
            raise ValueError('登记权益待确认：' + right['cashflow_id'])
        transferred = held - number(right['eligible_face'])
        if transferred == 0:
            continue
        if transferred != sold:
            raise ValueError('请核对已转让面值与登记持仓')
        term = terms[right['cashflow_id']]
        flows.append((term['id'], pay.isoformat(), (pay-settlement).days, number(term['amount_per_100']), term['kind']))
    if sum(f[4]=='principal' for f in flows) != 1:
        raise ValueError('需要一笔随出售面值转移的到期本金')
    return flows


def pv_rows(flows, yield_rate):
    if yield_rate <= -1:
        raise ValueError('年复利折现因子须大于零')
    return [amount / (1+yield_rate)**(D(days)/365) for _, _, days, amount, _ in flows]


def priced_ledger(original, price, note, available=None):
    payload = deepcopy(original)
    sale, = payload['ledger_input']['sales']
    e = payload['information']['sale_evidence'][sale['id']]
    records = payload['information']['evidence_registry']
    index = next(i for i,r in enumerate(records) if r['id']==e['source_ref'])
    raw = format(price,'f')
    # The original (audited) anchor stays in the input. Each scenario gets its own derived source.
    target = '/ledger_input/sales/0/dirty_price_per_100'
    if any(r['id']=='week5-model-price' for r in records):
        raise ValueError('来源编号week5-model-price已占用')
    records[index]['bindings'] = [b for b in records[index]['bindings'] if b['path'] != target]
    records.append({'id':'week5-model-price','publisher':'第五周情景计算','locator':note,
        'type':'scenario','field':'每百元模拟全价','unit':'CNY/100_face','raw_value':raw,
        'bindings':[{'path':target,'method':'identity'}]})
    e.update(source_ref='week5-model-price', source=note, assumption=note)
    sale.update(dirty_price_per_100=raw, price_source=note)
    if available is not None:
        sale['customer_available_date'] = {'date':available,'status':'scenario','source':'延迟到账对照'}
    return checked(payload)


def cash_summary(result, target, sale_id):
    row = next((r for r in result['rows'] if r['date']==target and number(r['requirement'])>0), None)
    if row is None:
        raise ValueError('选定付款日缺少到期支出')
    receipts = [v['amount'] for r in result['rows'] for v in r['receipt_details']
                if v['id']==sale_id and v['kind']=='sale']
    if len(receipts)!=1:
        raise ValueError('分析期限须覆盖唯一的出售回款')
    return {'net_sale':receipts[0], 'sale_cash_on_due_date':row['sale_proceeds'],
            'due_cash':row['closing_cash'], 'due_gap':row['uncovered_requirement'],
            'closing_cash':result['closing_cash'], 'arrears':result['outstanding_arrears']}


def analyze(config):
    payload, model = config['review_input'], config['model']
    data = payload['ledger_input']
    if len(data['bonds']) != 1 or len(data['sales']) != 1:
        raise ValueError('本周入口需要一只债券和一笔模拟出售')
    bond, = data['bonds']
    sale, = data['sales']
    ev = payload['information']['sale_evidence'][sale['id']]
    if ev['kind']!='scenario' or ev['use']!='scenario_input':
        raise ValueError('请提供独立的模拟全价基准')
    initial = checked(payload)
    flows = buyer_flows(data, initial)
    target = model['payment_date']
    if not sale['customer_available_date'].get('date') or sale['customer_available_date']['date'] > target:
        raise ValueError('基准情景须提供需求日或此前的客户资金可用日')
    if date.fromisoformat(model['late_date']) <= date.fromisoformat(target):
        raise ValueError('延迟对照的客户资金可用日须晚于需求日')
    for key in ('shocks_bp','haircuts_pct'):
        values = [number(v) for v in model[key]]
        if not values or len(set(values)) != len(values) or 0 not in values:
            raise ValueError('每个情景轴须包含零基准，且不得有重复值')
    base_cash = cash_summary(initial,target,sale['id'])
    anchor = number(sale['dirty_price_per_100'])
    if anchor <= 0:
        raise ValueError('基准全价须为正数')
    spread = number(model['spread_bp'])/10000
    base_y = number(model['benchmark_pct'])/100 + spread
    def scenario(rate, shock, haircut, group, available=None):
        h = number(haircut)/100
        if not 0 <= h < 1:
            raise ValueError('折价率应在0%至100%之间，且小于100%')
        ref = sum(pv_rows(flows,rate))
        vals = pv_rows(flows,rate+number(shock)/10000)
        rate_price = anchor*sum(vals)/ref
        price = rate_price*(1-h)
        note = f'{group}，基准年收益率{fmt(rate*100)}%，平移{shock}bp，额外折价{haircut}%'
        result = priced_ledger(payload,price,note,available)
        summary = cash_summary(result,target,sale['id'])
        return dict(group=group, shock_bp=str(shock), haircut_pct=str(haircut),
                    base_yield_pct=fmt(rate*100), adjusted_yield_pct=fmt(rate*100+number(shock)/100),
                    base_pv=fmt(ref,9), shocked_pv=fmt(sum(vals),9), pv_by_flow=[fmt(v,9) for v in vals],
                    rate_price=fmt(rate_price,9), sale_price=fmt(price,9), **summary,
                    net_change=fmt(number(summary['net_sale'])-number(base_cash['net_sale']),2))
    grid = [scenario(base_y,b,h,'原案例') for b in model['shocks_bp'] for h in model['haircuts_pct']]
    late = scenario(base_y,0,0,'延迟到账',model['late_date'])
    stress_price = number(model['historical_stress_price'])
    old_stress = cash_summary(priced_ledger(payload,stress_price,'原全价压力例'),target,sale['id'])
    output = dict(version='0.4.0',scope='单券、单笔模拟出售、年复利、ACT/365F',
                payment_date=target,settlement=sale['settlement_date']['date'], information_cutoff=payload['information']['information_cutoff'],
                base_yield_pct=fmt(base_y*100), execution_permission=ev['sale_permission']['status'],
                assumptions=dict(bond_id=bond['id'],face=sale['face'],fee=sale['fee'],anchor_price=format(anchor,'f'),
                    price_source=ev['source_ref'],price_origin=ev['source'],benchmark_pct=str(model['benchmark_pct']),
                    fixed_spread_bp=str(model['spread_bp']),yield_source='模拟设定',
                    base_availability=sale['customer_available_date'],late_availability=model['late_date'],
                    same_day_order=data['same_day_order'],arrears_policy=data['arrears_policy']),
                flows=[dict(id=i,date=p,days=n,amount=str(a),kind=k) for i,p,n,a,k in flows],
                grid=grid,late=late,historical_stress=dict(sale_price=str(stress_price),**old_stress))
    market = config.get('retrospective_curve')
    if not market:
        return dict(output,retrospective={'status':'待补充历史曲线'})
    if market.get('unit')!='%':
        raise ValueError('曲线节点请按百分数输入')
    for field in ('name','url','observation_date','retrieved_date'):
        if not market.get(field):
            raise ValueError('公开曲线缺少来源字段：'+field)
    if date.fromisoformat(market['observation_date']) > date.fromisoformat(market['retrieved_date']):
        raise ValueError('曲线观察日期晚于取得日期')
    settlement = date.fromisoformat(sale['settlement_date']['date'])
    last = max(date.fromisoformat(f[1]) for f in flows)
    term = D((last-settlement).days)/365
    if not 1 <= term <= 3:
        return dict(output,retrospective={'status':'现有节点未覆盖剩余期限','source':market})
    lo,hi = number(market['one_year_pct']),number(market['three_year_pct'])
    benchmark = lo+(hi-lo)*(term-1)/2
    historical = scenario(benchmark/100+spread,25,0,'事后公开曲线对照')
    return dict(output,retrospective=dict(source=market,term=fmt(term),benchmark_pct=fmt(benchmark),result=historical))


def main():
    parser = argparse.ArgumentParser(description='计算固定利率债券出售所得与付款日缺口')
    parser.add_argument('input',type=Path)
    args=parser.parse_args()
    try:
        result=analyze(json.loads(args.input.read_text(encoding='utf-8-sig')))
    except (KeyError, TypeError, ValueError, DecimalException, OSError, StopIteration) as e:
        parser.exit(2,f'请核对输入：{e}\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()

