"""Find the last model yield that still pays a specified liability on time."""
import argparse
from copy import deepcopy
from decimal import Decimal, DecimalException, ROUND_CEILING
import json
from pathlib import Path

from order_review import analyze as review_order
from entitlement_ledger import ledger_v3, money, out
from input_review import review
from week5_stress import buyer_flows, checked, number, priced_ledger, pv_rows

# One tick is 0.000001 percentage points (0.0001 basis points).
TICK = Decimal('0.000001')
ZERO = Decimal(0)


class BelowFee(ValueError):
    pass


def yield_ticks(value):
    pct = number(value)
    # Compare the original Decimal, not an already-rounded quotient.
    if pct <= -100 or pct != pct.quantize(TICK):
        raise ValueError('年收益率须大于−100%，百分数最多保留六位小数')
    return int(pct / TICK)


def due_cash(result, due):
    row = next((r for r in result['rows'] if r['date'] == due and number(r['requirement']) > 0), None)
    if row is None:
        raise ValueError('付款清单缺少选定日期的支出')
    sale, = result['sale_details']
    available = sale['customer_available_date']['date']
    timely = available < due or (available == due and result['same_day_order'] == 'receipts_first')
    cash = dict(gross=sale['gross_proceeds'], net=sale['net_proceeds'],
                sale_available_by_due=sale['net_proceeds'] if timely else '0.00',
                due_amount=row['requirement'], paid_on_time=row['paid_on_time'],
                due_gap=row['uncovered_requirement'], day_end_cash=row['closing_cash'])
    obligations = [r for r in result['obligations'] if r['due_date'] == due]
    if len(obligations) > 1:
        cash['obligations_due'] = [{k:r[k] for k in ('id','priority','amount','paid_on_time','shortfall_when_due') if k in r}
                                   for r in obligations]
        if 'allocation_basis' in row:
            cash['allocation_basis'] = row['allocation_basis']
    return cash


def payment_floor(payload, due):
    """Retain transferred rights while excluding only the sale receipt."""
    report = review(payload)
    for issue in report['issues']:
        if issue['blocks_calculation'] and issue['path'] not in (
                '/ledger_input/sales/0/fee', '/ledger_input/sales/0/dirty_price_per_100'):
            return None
    data = payload['ledger_input']
    ledger = ledger_v3(data, include_sale_proceeds=False)
    row = next((r for r in ledger['rows'] if r['date'] == due and number(r['requirement']) > 0), None)
    if row is None:
        raise ValueError('付款清单缺少选定日期的支出')
    resources = number(row['opening_cash'])
    if data['same_day_order'] == 'receipts_first':
        resources += number(row['contractual_cashflow'])
    if data['arrears_policy'] == 'oldest_first':
        prior = [r for r in ledger['rows'] if r['date'] < due]
        if prior:
            resources = max(ZERO, resources - number(prior[-1]['outstanding_arrears']))
    uncertain = [f['cashflow_id'] for f in ledger['entitlements'] if f['payment_date'] <= due
                 and (f['customer_available_date']['date'] or due) <= due
                 and (f['status'] == 'unknown' or not f['customer_available_date']['date'])]
    return dict(payment_date=due, due_amount=row['requirement'], cash_before_sale=out(resources),
                gap_before_sale=row['uncovered_requirement'], unresolved_cashflows=uncertain)


def minimum_cash_and_quote(data, floor, fee):
    # Early cash may pay intervening liabilities. Replay those dates before reporting the minimum.
    trial = deepcopy(data)
    sale, = trial['sales']
    face = number(sale['face'])
    due = floor['payment_date']
    available = sale['customer_available_date']['date']
    net = number(floor['gap_before_sale'])
    if net > 0 and (available < due or data['arrears_policy'] == 'oldest_first'):
        low = 0
        high = int(100 * sum(number(r['amount']) for r in data['requirements'] if r['date'] <= due))
        sale['fee'] = '0.00'
        while low < high:
            mid = (low+high)//2
            sale['dirty_price_per_100'] = str(Decimal(mid)/face)
            rows = ledger_v3(trial)['rows']
            gap = next(r['uncovered_requirement'] for r in rows if r['date'] == due)
            if number(gap) == 0:
                high = mid
            else:
                low = mid+1
        net = Decimal(low)/100
    if net == 0:
        return dict(required_net='0.00', minimum_dirty_quote_per_100=None)
    quote_cents = ((net+fee-Decimal('0.005'))*10000/face).to_integral_value(rounding=ROUND_CEILING)
    return dict(required_net=out(net), minimum_dirty_quote_per_100=out(quote_cents/100))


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
                       modeled_fill_face=sale['face'], available_date=sale.get('customer_available_date'),
                       same_day_order=data['same_day_order'], fee=sale.get('fee'), anchor_dirty=sale.get('dirty_price_per_100'),
                       base_yield_pct=str(base * 100), haircut_pct=str(haircut * 100),
                       lower_yield_pct=str(low*TICK), upper_yield_pct=str(high*TICK),
                       quote_basis='模拟全价，元/百元面值', yield_basis='模型年收益率，年复利，ACT/365F')
    def outcome(state, **details):
        order_check = details.pop('order_check',None)
        return dict(order_check=order_check,status=state,**details,assumptions=assumptions) if order_check else dict(
            status=state,**details,assumptions=assumptions)

    if order['order']['execution'] == 'unfilled':
        # A retained quote is not a fill; its origin need not be a model.
        assumptions.update(modeled_fill_face='0.00', fee='0.00', available_date=None,
                           anchor_dirty=None, quote_basis='未成交，不按报价计算回款')
    if data['same_day_order'] == 'unknown':
        branches = {}
        for sequence in ('receipts_first', 'requirements_first'):
            branch = deepcopy(config)
            branch['order_input']['review_input']['ledger_input']['same_day_order'] = sequence
            branches[sequence] = analyze(branch)
        first, second = branches.values()
        if first.get('reason_code') == second.get('reason_code') == 'gross_below_fee':
            return outcome('输入不足', boundary_applicable=False, reason_code='gross_below_fee',
                           reason=first['reason'], branches=branches)
        if first.get('payment_basis') == second.get('payment_basis') == '无出售账本':
            same_gap = first['without_sale_due_gap'] == second['without_sale_due_gap']
            state = first['status'] if first['status'] == second['status'] else '输入不足'
            return outcome(state, order_check=first['order_check'], boundary_applicable=False,
                           payment_basis='无出售账本', branches=branches,
                           without_sale_due_gap=first['without_sale_due_gap'] if same_gap else None,
                           pending_fields=sorted(set(first['pending_fields'] + second['pending_fields'])),
                           reason=first['reason'] if same_gap else '无出售时的到期缺口也取决于收付顺序')
        if first['status'] == second['status'] and first['status'] in ('始终足够', '始终不足'):
            return outcome(first['status'], reason='两种收付顺序在全区间的付款判断相同', branches=branches)
        if first['status'] == second['status'] == '存在边界' and all(
                first[key]['yield_pct'] == second[key]['yield_pct'] for key in ('last_covered','first_short')):
            return outcome('存在边界', reason='两种收付顺序给出相同的收益率边界',
                           covered_yield_pct=first['last_covered']['yield_pct'],
                           short_yield_pct=first['first_short']['yield_pct'], branches=branches)
        return outcome('输入不足', reason='同日收付顺序待核，分列两种顺序', branches=branches)
    if (order['order']['execution'] != 'unfilled' and
            (order['order']['execution'] != 'scenario' or evidence.get('kind') != 'scenario'
            or evidence.get('use') != 'scenario_input' or evidence.get('basis') != 'dirty_per_100')):
        return outcome('输入不足', reason='请单列一笔以模拟全价定价的假设成交，并保留原始行情或回报')
    if not isinstance(sale.get('customer_available_date'), dict):
        order = deepcopy(order)
        payload = order['review_input']
        data = payload['ledger_input']
        sale, = data['sales']
        sale['customer_available_date'] = dict(date=None,status='unknown',source='未提供付款账户可用日')
    reviewed = review_order(order)
    checks = list(reviewed['pending_checks'])
    hold = reviewed['without_this_sale'] or {}
    if reviewed['blocking'] or order['order']['execution'] == 'unfilled':
        known = hold.get('due_gap') is not None and hold.get('coverage') != 'indeterminate'
        state = ('始终足够' if number(hold['due_gap']) == 0 else '始终不足') if known else '输入不足'
        return outcome(state, order_check='原指令被拒' if reviewed['blocking'] else '未成交',
                       payment_basis='无出售账本', without_sale_due_gap=hold.get('due_gap') if known else None,
                       boundary_applicable=False, reason='；'.join(reviewed['blocking']) or '本单未成交',
                       pending_fields=checks)
    available = sale['customer_available_date'].get('date')
    if not available:
        checks.append('付款账户的卖券资金可用日')
    fee_mode = (order['order'].get('fees') or {}).get('mode')
    if fee_mode != 'total' or sale.get('fee') is None:
        checks.append('固定总费用及现金账费用')
    floor = payment_floor(payload,due)
    timely = available is not None and (available < due or
             (available == due and data['same_day_order'] == 'receipts_first'))
    if checks:
        state = '输入不足'
        if floor and number(floor['gap_before_sale']) == 0:
            state = '始终足够'
        elif floor and available and not timely and not floor['unresolved_cashflows']:
            # If execution itself is uncertain, the hold and transfer branches must agree.
            if hold.get('coverage') != 'indeterminate' and hold.get('due_gap') == floor['gap_before_sale']:
                state = '始终不足'
        return outcome(state, payment=floor, order_check=reviewed['order_check'], pending_fields=checks,
                       reason={'始终足够':'付款前已有现金和本息足够支付',
                               '始终不足':'卖券款赶不上付款，两种持仓路径的到期缺口相同',
                               '输入不足':'请核对影响付款判断的资料'}[state])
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
        gross = money(number(sale['face']) * price / 100)
        if gross < number(reviewed['fee']):
            raise BelowFee(f'模型收益率 {pct}% 时毛款 {out(gross)} 元低于费用 {reviewed["fee"]} 元；'
                           '现金账不支持负净款，请缩小区间或检查折价与费用。')
        return dict(yield_pct=format(pct, 'f'), **at_price(price, f'第七周模型收益率{pct}%，折价{haircut*100}%'))

    lower, upper = at_yield(low), at_yield(high)
    if floor and timely and not floor['unresolved_cashflows']:
        floor.update(minimum_cash_and_quote(data, floor, number(reviewed['fee'])))
    proof = dict(payment=floor, order_check=reviewed['order_check'], pending_fields=[], lower=lower, upper=upper, resolution_pct=str(TICK),
                 buyer_flows=[{'id':i, 'date':d, 'days':n, 'amount_per_100':str(a)} for i,d,n,a,_ in flows])
    proof['price_checks'] = []
    prices = model.get('check_prices', [])
    if not isinstance(prices, list):
        proof['price_check_notes'] = ['附加核对价格应逐项填写，本次只计算主情景']
    else:
        for i, p in enumerate(prices,1):
            try:
                proof['price_checks'].append(at_price(number(p), '第七周指定全价复核'))
            except (ValueError,TypeError,DecimalException):
                proof.setdefault('price_check_notes',[]).append(f'第{i}个附加价格无法换算为有效卖券净款，待核对')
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
    return outcome('存在边界', payment=proof.pop('payment'),
                   rise_from_base_bp=format((number(lower['yield_pct'])-base*100)*100,'f'),
                   last_covered=lower, first_short=upper, **proof)


def analyze(config):
    try:
        return solve(config)
    except BelowFee as exc:
        return dict(status='输入不足', reason_code='gross_below_fee',
                    boundary_applicable=False, reason=str(exc))
    except KeyError as exc:
        return dict(status='输入不足', reason=f'缺少字段 {exc.args[0]}')
    except (ValueError, TypeError, AttributeError, DecimalException) as exc:
        return dict(status='输入不足', reason=str(exc) or '检查输入值、单位和日期')


def main():
    parser = argparse.ArgumentParser(description='在给定收益率区间内核对付款日的覆盖边界')
    parser.add_argument('input', type=Path)
    args = parser.parse_args()
    try:
        config = json.loads(args.input.read_text(encoding='utf-8-sig'), parse_float=str)
    except (ValueError, OSError) as exc:
        parser.exit(2, f'无法读取输入文件：{exc}\n')
    print(json.dumps(analyze(config), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
