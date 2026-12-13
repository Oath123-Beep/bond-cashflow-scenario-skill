"""Replay the named boundary cases, including an independent check of the cash arithmetic."""
import argparse
from copy import deepcopy
from decimal import Decimal as D, ROUND_HALF_UP
import json
from pathlib import Path

from verify_week6 import amended, read
from yield_boundary import analyze

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
ORDER = 'order_input/order/'
LEDGER = 'order_input/review_input/ledger_input/'
SALE = LEDGER + 'sales/0/'
DECISION = '存在边界'


def face(n):
    return {ORDER+'requested_face':str(n), SALE+'face':str(n)}


CASES = {
    '四千元基准': ({}, DECISION),
    '五千元面值': (face(5000), '始终足够'),
    '三千元面值': (face(3000), '始终不足'),
    '仅成交三千元': ({SALE+'face':'3000'}, '始终不足'),
    '四千元另折价5%': ({'boundary/haircut_pct':'5'}, DECISION),
    '三月到账': ({SALE+'customer_available_date/date':'2027-03-01'}, '始终不足'),
    '同日先付': ({LEDGER+'same_day_order':'requirements_first'}, '始终不足'),
    '同日顺序待核': ({LEDGER+'same_day_order':'unknown'}, '输入不足'),
    '迟到且顺序未知': ({LEDGER+'same_day_order':'unknown',
                    SALE+'customer_available_date/date':'2027-03-01'}, '始终不足'),
    '可用日待核': ({SALE+'customer_available_date':{'date':None,'status':'unknown','source':'待查客户流水'}}, '输入不足'),
    '费用待核': ({ORDER+'fees':{'mode':'unknown'}}, '输入不足'),
    '缺可售快照': ({ORDER+'inventory':None}, '输入不足'),
    '申报步长不符': (face(4500), '输入不足'),
    '仅比较0至2%': ({'boundary/upper_yield_pct':'2'}, '始终足够'),
    '仅比较6至8%': ({'boundary/lower_yield_pct':'6'}, '始终不足'),
    '负收益率区间': ({'boundary/lower_yield_pct':'-1','boundary/upper_yield_pct':'0'}, '始终足够'),
    '相邻收益率': ({'boundary/lower_yield_pct':'5.861938','boundary/upper_yield_pct':'5.861939'}, DECISION),
    '费额提高': ({ORDER+'fees/total':'40', SALE+'fee':'40'}, DECISION),
    '倒置区间': ({'boundary/lower_yield_pct':'9'}, '输入不足'),
    '折价超限': ({'boundary/haircut_pct':'100'}, '输入不足'),
    '折现因子为零': ({'boundary/lower_yield_pct':'-100'}, '输入不足'),
    '超出求解精度': ({'boundary/lower_yield_pct':'0.0000001'}, '输入不足'),
    '锚价来源冲突': ({SALE+'dirty_price_per_100':'97'}, '输入不足'),
}


def evaluate(base, name):
    change, expected = CASES[name]
    result = analyze(amended(base, change))
    if result['status'] != expected:
        raise AssertionError((name, expected, result))
    return result


def verify(base):
    results = {name:evaluate(base, name) for name in CASES}
    main = results['四千元基准']
    left, right = main['last_covered'], main['first_short']
    assert (left['yield_pct'], right['yield_pct']) == ('5.861938','5.861939')
    assert (left['due_gap'], right['due_gap']) == ('0.00', '0.01')
    assert [p['due_gap'] for p in main['price_checks']] == ['0.40','0.00']
    assert results['三月到账']['upper']['sale_available_by_due'] == '0.00'
    assert results['三月到账']['lower']['due_gap'] == '3650.00'
    assert results['同日先付']['lower']['due_gap'] == '3650.00'
    assert results['同日先付']['lower']['day_end_cash'] == main['lower']['net']
    branches = results['同日顺序待核']['branches']
    assert branches['receipts_first'] == main and branches['requirements_first']['status'] == '始终不足'
    assert results['申报步长不符']['order_check'] == '拒绝'
    assert results['申报步长不符']['without_sale_due_gap'] == '3650.00'
    assert D(results['四千元另折价5%']['last_covered']['yield_pct']) < D(left['yield_pct'])
    assert D(results['费额提高']['last_covered']['yield_pct']) < D(left['yield_pct'])
    assert analyze({})['status'] == '输入不足'
    # Independent valuation from the dated amounts, using binary float rather than the production PV routine.
    def pv(y):
        return 1.85/(1+y)**(290/365) + 101.85/(1+y)**(654/365)
    checked_points = 0
    for result in results.values():
        for key in ('lower','upper','last_covered','first_short'):
            if key not in result:
                continue
            row, terms = result[key], result['assumptions']
            price = 98 * pv(float(row['yield_pct'])/100) / pv(.02) * (1-float(terms['haircut_pct'])/100)
            assert abs(float(row['dirty_price_per_100'])-price) < 1e-10
            gross = (D(str(price))*D(terms['modeled_fill_face'])/100).quantize(D('.01'), rounding=ROUND_HALF_UP)
            assert D(row['net']) == gross - D(terms['fee'])
            assert D(row['due_gap']) == max(D(0), D('3650')-D(row['sale_available_by_due']))
            checked_points += 1
    # The gross amount is rounded once, after scaling by face. At the exact half-cent the sale still covers.
    edge = deepcopy(base)
    edge['boundary']['check_prices'] = ['91.749875','91.749874999']
    assert [r['due_gap'] for r in analyze(edge)['price_checks']] == ['0.00','0.01']
    return dict(version='0.6.0', cases=len(results), independently_priced_points=checked_points,
                state_by_case={name:r['status'] for name,r in results.items()})


def main():
    parser = argparse.ArgumentParser(description='复核第七周现金和收益率边界')
    parser.add_argument('--case', choices=CASES)
    args = parser.parse_args()
    base = read(EXAMPLES / 'week7-boundary.json')
    if args.case:
        result = evaluate(base,args.case)
    else:
        result = verify(base)
        if evaluate(base,'四千元基准') != read(EXAMPLES/'results/week7-boundary-result.json'):
            raise ValueError('基准结果与交付记录不同')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
