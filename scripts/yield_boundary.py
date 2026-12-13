"""Find the last model yield that still pays a specified liability on time."""
import argparse
from copy import deepcopy
from decimal import Decimal, DecimalException
import json
from pathlib import Path

from order_review import analyze as review_order
from week5_stress import buyer_flows, checked, number, priced_ledger, pv_rows

# One tick is 0.000001 percentage points (0.0001 basis points).
TICK = Decimal('0.000001')
ZERO = Decimal(0)


def yield_ticks(value):
    pct = number(value)
    ticks = pct / TICK
    if pct <= -100 or ticks != ticks.to_integral_value():
        raise ValueError('年收益率须大于−100%，百分数最多保留六位小数')
    return int(ticks)


def due_cash(result, due):
    row = next((r for r in result['rows'] if r['date'] == due and number(r['requirement']) > 0), None)
    if row is None:
        raise ValueError('付款清单缺少选定日期的支出')
    sale, = result['sale_details']
    available = sale['customer_available_date']['date']
    timely = available < due or (available == due and result['same_day_order'] == 'receipts_first')
    return dict(gross=sale['gross_proceeds'], net=sale['net_proceeds'],
                sale_available_by_due=sale['net_proceeds'] if timely else '0.00',
                due_amount=row['requirement'], paid_on_time=row['paid_on_time'],
                due_gap=row['uncovered_requirement'], day_end_cash=row['closing_cash'])


def solve(config):
    order = config['order_input']
    model = config['boundary']
    low, high = (yield_ticks(model[k]) for k in ('lower_yield_pct', 'upper_yield_pct'))
    if low >= high:
        raise ValueError('收益率区间的下限须小于上限')
    haircut = number(model['haircut_pct']) / 100
    base = number(model['benchmark_pct']) / 100 + number(model['spread_bp']) / 10000
    if not ZERO <= haircut < 1 or base <= -1:
        raise ValueError('核对固定折价（0%至不足100%）与起始年收益率（大于−100%）')
    payload = order['review_input']
    data = payload['ledger_input']
    sale, = data['sales']
    evidence = payload['information']['sale_evidence'][sale['id']]
    due = order['payment_date']
    assumptions = dict(payment_date=due, bond_id=sale['bond_id'], requested_face=order['order']['requested_face'],
                       modeled_fill_face=sale['face'], available_date=sale['customer_available_date'],
                       same_day_order=data['same_day_order'], fee=sale.get('fee'), anchor_dirty=sale.get('dirty_price_per_100'),
                       base_yield_pct=str(base * 100), haircut_pct=str(haircut * 100),
                       lower_yield_pct=str(low*TICK), upper_yield_pct=str(high*TICK),
                       quote_basis='模拟全价，元/百元面值', yield_basis='模型年收益率，年复利，ACT/365F')
    def outcome(state, **details):
        return dict(status=state, assumptions=assumptions, **details)

    if data['same_day_order'] == 'unknown':
        branches = {}
        for sequence in ('receipts_first', 'requirements_first'):
            branch = deepcopy(config)
            branch['order_input']['review_input']['ledger_input']['same_day_order'] = sequence
            branches[sequence] = analyze(branch)
        first, second = branches.values()
        if first['status'] == second['status'] and first['status'] in ('始终足够', '始终不足'):
            return outcome(first['status'], reason='两种收付顺序在全区间的付款判断相同', branches=branches)
        if first['status'] == second['status'] == '存在边界' and all(
                first[key]['yield_pct'] == second[key]['yield_pct'] for key in ('last_covered','first_short')):
            return outcome('存在边界', reason='两种收付顺序给出相同的收益率边界',
                           covered_yield_pct=first['last_covered']['yield_pct'],
                           short_yield_pct=first['first_short']['yield_pct'], branches=branches)
        return outcome('输入不足', reason='同日收付顺序待核，分列两种顺序', branches=branches)
    if (order['order']['execution'] != 'scenario' or evidence.get('kind') != 'scenario'
            or evidence.get('use') != 'scenario_input' or evidence.get('basis') != 'dirty_per_100'):
        return outcome('输入不足', reason='请单列一笔以模拟全价定价的假设成交，并保留原始行情或回报')
    if (order['order'].get('fees') or {}).get('mode') != 'total':
        return outcome('输入不足', reason='本次反推需给出每笔固定总费用')
    if sale.get('fee') is None:
        return outcome('输入不足', reason='现金账缺少固定卖券费用')
    if not sale['customer_available_date'].get('date'):
        return outcome('输入不足', reason='缺少客户资金可用日')
    reviewed = review_order(order)
    if reviewed['blocking'] or reviewed['pending_checks'] or reviewed['result_basis'] != '按给定条件测算':
        hold = reviewed['without_this_sale'] or {}
        return outcome('输入不足', order_check=reviewed['order_check'],
                       reason='；'.join(reviewed['blocking'] + reviewed['pending_checks']) or '出售条件待核',
                       without_sale_due_gap=hold.get('due_gap'))
    anchor = number(sale['dirty_price_per_100'])
    if anchor <= 0:
        raise ValueError('模拟全价锚点须为正数')
    flows = buyer_flows(data, checked(payload))
    if any(days < 0 or amount < 0 for _, _, days, amount, _ in flows) or not any(
            days > 0 and amount > 0 for _, _, days, amount, _ in flows):
        raise ValueError('反推需要正的未来本息，且转让现金流均非负')
    base_pv = sum(pv_rows(flows, base))

    def at_price(price, label):
        result = priced_ledger(payload, price, label)
        return dict(dirty_price_per_100=format(price, 'f'), **due_cash(result, due))

    def at_yield(ticks):
        pct = ticks * TICK
        price = anchor * sum(pv_rows(flows, pct / 100)) / base_pv * (1 - haircut)
        return dict(yield_pct=format(pct, 'f'), **at_price(price, f'第七周模型收益率{pct}%，折价{haircut*100}%'))

    lower, upper = at_yield(low), at_yield(high)
    proof = dict(lower=lower, upper=upper, resolution_pct=str(TICK),
                 buyer_flows=[{'id':i, 'date':d, 'days':n, 'amount_per_100':str(a)} for i,d,n,a,_ in flows])
    proof['price_checks'] = [at_price(number(p), '第七周指定全价复核') for p in model.get('check_prices', [])]
    if number(upper['due_gap']) == 0:
        return outcome('始终足够', **proof)
    if number(lower['due_gap']) > 0:
        return outcome('始终不足', **proof)
    while high - low > 1:
        mid = (low + high) // 2
        point = at_yield(mid)
        if number(point['due_gap']) == 0:
            low, lower = mid, point
        else:
            high, upper = mid, point
    return outcome('存在边界', last_covered=lower, first_short=upper, **proof)


def analyze(config):
    try:
        return solve(config)
    except KeyError as exc:
        return dict(status='输入不足', reason=f'缺少字段 {exc.args[0]}')
    except (ValueError, TypeError, AttributeError, DecimalException) as exc:
        return dict(status='输入不足', reason=str(exc) or '检查输入值、单位和日期')


def main():
    parser = argparse.ArgumentParser(description='在给定收益率区间内核对付款日的覆盖边界')
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    try:
        config = json.loads(args.input.read_text(encoding='utf-8-sig'))
    except (ValueError, OSError) as exc:
        parser.exit(2, f'无法读取输入文件：{exc}\n')
    print(json.dumps(analyze(config), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
