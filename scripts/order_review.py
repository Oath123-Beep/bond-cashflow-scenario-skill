"""Check one proposed GK25DDH2 sale and replay its cash and registered rights."""
import argparse
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal, DecimalException
import json
from pathlib import Path

from entitlement_ledger import cash_input, ledger_v3, money, number, out
from input_review import review

RULES = {
    '协商': (1000, 1000), '匹配': (100000, 100000), '点击': (100000, 100000),
    '询价': (100000, 1000), '竞买': (100000, 1000),
}
BOND = 'GK25DDH2-244356.SH'
GUIDE = 'https://www.sse.com.cn/lawandrules/guide2025/zqznlc/c/c_20260821_10829597.shtml'
FEES = 'https://www.sse.com.cn/lawandrules/sselawsrules2025/charge/c/c_20261122_10838643.shtml'


def stamp(value):
    t = datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError('时间须含时区')
    return t


def quantity_rule(route, face, held):
    if route not in RULES:
        return '待核'
    if face % 100:
        return '不符合'
    minimum, step = RULES[route]
    if face >= minimum and face % step == 0:
        return '符合'
    # The tail of the holding must be sold in full, not split into smaller orders.
    if route == '匹配' and face % step != 0 and face % step == held % step and face <= held:
        return '符合尾数一次卖出条件'
    return '不符合'


def balance(order, sale, held, at):
    snap = order.get('inventory')
    if snap is None:
        return None, '缺少可售余额快照'
    when = stamp(snap['at'])
    if (snap['account'] != order['account'] or snap['bond_id'] != sale['bond_id']
            or when > at or when.astimezone(at.tzinfo).date() != at.date()
            or not snap.get('source') or snap.get('kind') not in ('scenario','account_record')):
        return None, '核对快照的账户、券码、时间和来源'
    available = cash_input(snap['available_face'],'可售面值')
    if available > held:
        raise ValueError('可售面值超过持仓')
    # The snapshot is already net of reservations at its own timestamp.
    if when != at and 'new_reservations' not in snap:
        return None, '快照至申报之间的新增占用待核'
    reserved = cash_input(snap.get('new_reservations',0),'快照后的新增挂单占用')
    if reserved > available:
        raise ValueError('新增占用超过快照可售余额')
    return available-reserved, snap['source']


def fee_amount(spec, gross, face):
    if not spec or spec.get('mode') == 'unknown':
        return None
    if not spec.get('source') or spec.get('kind') not in ('scenario','account_record'):
        raise ValueError('费用须注明来源和类型')
    if spec['mode'] == 'total':
        if set(spec) & {'rate_bp','fixed','minimum','base'}:
            raise ValueError('总费用与分项费用只能采用一种口径')
        return cash_input(spec['total'],'每笔总费用')
    if spec['mode'] != 'components' or 'total' in spec or spec.get('base') not in ('gross','face'):
        raise ValueError('核对费用模式与计费基数')
    basis = gross if spec['base']=='gross' else face
    commission = max(cash_input(spec['minimum'],'最低佣金'),
                     money(basis*number(spec['rate_bp'],'佣金基点')/10000))
    return cash_input(spec['fixed'],'每笔其他固定费用')+commission


def summary(result, due):
    if 'branches' in result:
        return {k:summary(v,due) for k,v in result['branches'].items()}
    row = next((r for r in result['rows'] if r['date']==due and Decimal(r['requirement'])>0),None)
    if row is None:
        raise ValueError('目标付款日缺少支出')
    credited=sum((Decimal(r['sale_proceeds']) for r in result['rows']
                  if r['date']<due or (r['date']==due and result['same_day_order']=='receipts_first')),Decimal(0))
    return dict(coverage=result['coverage_status'],due_paid=row['paid_on_time'],
                due_gap=row['uncovered_requirement'],due_closing_cash=row['closing_cash'],
                sale_credited_by_deadline=out(credited),
                sale_cash_on_day=row['sale_proceeds'],closing_cash=result['closing_cash'],
                outstanding=result['outstanding_arrears'],holdings=result['holdings'],
                payment_history=[{key:r[key] for key in ('date','requirement','uncovered_requirement',
                                 'outstanding_arrears','closing_cash')} for r in result['rows']],
                entitlements=result['entitlements'],sales=result['sale_details'],pending=result['pending_receipts'])


def hold_result(payload, due):
    """Review the same opening position and liabilities with this sale removed."""
    hold=deepcopy(payload)
    hold['ledger_input']['sales']=[]
    info=hold['information']
    info['sale_evidence']={}
    for source in info.get('evidence_registry') or []:
        if isinstance(source,dict) and isinstance(source.get('bindings'),list):
            source['bindings']=[b for b in source['bindings'] if not (
                isinstance(b,dict) and str(b.get('path','')).startswith('/ledger_input/sales/'))]
    ledger=review(hold)['ledger_result']
    return summary(ledger,due) if ledger is not None else None


def analyze(config):
    if config.get('order_version')!=1:
        raise ValueError('需要 order_version=1')
    p = deepcopy(config['review_input'])
    data = p['ledger_input']
    order = config['order']
    bond, = data['bonds']
    sale, = data['sales']
    due = config['payment_date']
    if (bond['id'] != BOND or sale['bond_id'] != BOND or sale.get('market')!='SSE'
            or not order.get('account') or sale.get('account_id')!=order['account']):
        raise ValueError('本规则表适用上交所244356，申报与现金账须属同一账户')
    at = stamp(order['submitted_at'])
    if at.utcoffset().total_seconds()!=28800 or at.date().isoformat()!=sale['trade_date']['date']:
        raise ValueError('申报时间使用上海时区并对应交易日')
    if at.date() < date(2026,8,21):
        raise ValueError('申报日早于本版规则生效日期')
    held = cash_input(bond['face_held'],'持仓')
    face = cash_input(order['requested_face'],'申报面值')
    fill = cash_input(sale['face'],'成交或假设成交面值')
    stage = order['execution']
    if face<=0 or (fill==0 and stage!='unfilled'):
        raise ValueError('申报面值须为正数；成交量为零时填unfilled')
    route = order.get('route')
    qty = quantity_rule(route,face,held)
    available, source = balance(order,sale,held,at)
    snapshot=order.get('inventory') or {}
    if snapshot.get('kind')=='account_record' and stamp(snapshot['at'])>stamp(p['information']['information_cutoff']):
        available,source=None,'账户快照晚于资料截止时点'
    e = p['information']['sale_evidence'][sale['id']]
    kind = e['kind']
    permission = e.get('sale_permission',{}).get('status','unknown')
    if stage not in ('scenario','unfilled','record'):
        raise ValueError('核对成交状态')
    if (stage=='record') != (kind=='executed_trade'):
        raise ValueError('回报复盘须关联同笔executed_trade资料')
    if stage=='record' and e.get('use')!='record_input':
        raise ValueError('回报复盘须采用record_input')
    blockers, missing = [], []
    if qty=='不符合':
        blockers.append('申报面额不符合该交易方式的起点或步长')
    if qty=='待核':
        missing.append('该交易方式的数量规则待核')
    if face>held or available is not None and face>available:
        blockers.append('原指令超过持仓或可售面值')
    if available is None:
        missing.append(source)
    if permission=='unknown':
        missing.append('账户资格与交易权限待核')
    if permission=='prohibited':
        blockers.append('账户资料列明禁止出售')
    if fill>face:
        blockers.append('拟入账成交面值超过原指令')
    if stage=='record' and (e.get('route')!=route or e.get('account_id')!=order['account']):
        missing.append('成交回报的账户或交易方式待核')
    if route=='协商' and fill!=face and fill%1000!=0 and stage!='unfilled':
        blockers.append('协商成交面额与本次数量步长不符')
    baseline=hold_result(p,due)
    timed=sale['customer_available_date']
    if stage=='unfilled':
        # Older files kept the proposed face in the sales row even for an unfilled order.
        return dict(version='0.5.1', rule_checked_on='2026-12-01', rule_url=GUIDE, fee_rule_url=FEES,
                    rule_use='按已查规则推演' if at.date()>date(2026,12,1) else '按交易日适用版本核查',
                    input_cutoff=p['information']['information_cutoff'],order=order,sale_id=sale['id'],
                    requested_face=out(face),input_fill_face=out(fill),filled_face='0.00',
                    available_face=out(available) if available is not None else None,inventory_source=source,
                    quantity_check=qty,order_check='拒绝' if blockers else ('待核' if missing else '数量及账户条件通过'),
                    blocking=blockers,pending_checks=missing,fee='0.00',gross_if_filled='0.00',
                    max_fee_for_same_day_coverage=None,available_date=None,result_basis='本单无回款',
                    cash=baseline,without_this_sale=baseline,rights_without_sale_proceeds=None,
                    scenario_cash_at_input_price=None,price_evidence=[],record_input=None)
    conversion=order.get('clean_quote')
    dirty=number(sale['dirty_price_per_100'],'每百元全价') if sale.get('dirty_price_per_100') is not None else None
    if conversion:
        if (conversion['settlement_date']!=sale['settlement_date']['date'] or not conversion.get('source')
                or conversion.get('bond_id')!=sale['bond_id']):
            raise ValueError('净价与应计需注明同券、同交收日的来源')
        converted=number(conversion['clean'],'净价')+number(conversion['accrued'],'应计利息')
        if dirty is not None and dirty!=converted:
            raise ValueError('净价加同日应计与所列全价不一致')
        dirty=converted
        sale['dirty_price_per_100']=str(converted)
    gross = None if dirty is None else money(fill*dirty/100)
    fee = None if gross is None else fee_amount(order.get('fees'),gross,fill)
    if fee is None:
        missing.append('卖券净款待核：补全全价与费用')
    else:
        if sale.get('fee') is not None and cash_input(sale['fee'],'原费用')!=fee:
            raise ValueError('费用计算与现金账原费用冲突')
        sale['fee']=out(fee)
    report=review(p,order_time=at)
    quote_issue=None
    for item in report['price_evidence']:
        if item['kind']=='executable_quote' and item['quote_check']!='terms_consistent':
            quote_issue=('申报时报价已过期，请重新询价' if item['quote_check']=='expired_at_submission'
                         else '申报时的报价条件待核，请重新询价')
            missing.append(quote_issue)
    blocked_fields=[i for i in report['issues'] if i['blocks_calculation']]
    if blocked_fields:
        missing.extend(i['message'] for i in blocked_fields)
    status='拒绝' if blockers else ('待核' if missing else '数量及账户条件通过')
    fee_limit=None
    if (not blockers and not quote_issue and gross is not None
            and timed.get('date')==due and data['same_day_order']=='receipts_first'
            and all(i['path']=='/ledger_input/sales/0/fee' for i in blocked_fields)):
        trial=deepcopy(data)
        trial['sales'][0]['fee']='0.00'
        rows=ledger_v3(trial)['rows']
        payment=next(row for row in rows if row['date']==due)
        if (Decimal(payment['uncovered_requirement'])==0 and
                all(Decimal(row['outstanding_arrears'])==0 for row in rows if row['date']<due)):
            fee_limit=out(min(gross,Decimal(payment['closing_cash'])))
    cash=None
    if blockers:
        if stage!='record':
            cash=baseline
    elif fee is not None and report['ledger_result'] is not None and not (stage=='record' and missing):
        cash=summary(report['ledger_result'],due)
    scenario_cash=None
    if quote_issue and cash is not None and not blockers:
        scenario_cash,cash=cash,None
    if stage=='record' and (blockers or missing):
        conclusion='回报待对账'
    elif blockers:
        conclusion='本单无回款'
    elif cash is None or missing or timed.get('date') is None or data['same_day_order']=='unknown':
        conclusion='条件待核'
    else:
        conclusion='按给定条件测算' if stage=='scenario' else '按回报与给定资金日期复算'
    rights_only=None
    if not blockers and not blocked_fields and fee is None:
        rights_only=summary(ledger_v3(data,include_sale_proceeds=False),due)
    elif not blockers and fee is None and report.get('partial_result'):
        rights_only=report['partial_result']
    return dict(version='0.5.1', rule_checked_on='2026-12-01',rule_url=GUIDE,fee_rule_url=FEES,
                rule_use='按已查规则推演' if at.date()>date(2026,12,1) else '按交易日适用版本核查',
                input_cutoff=p['information']['information_cutoff'],order=order, sale_id=sale['id'],
                requested_face=out(face),input_fill_face=out(fill),available_face=None if available is None else out(available),
                filled_face=out(fill) if stage=='record' and not (blockers or missing) else None,
                inventory_source=source,quantity_check=qty,order_check=status,blocking=blockers,pending_checks=missing,
                fee=None if fee is None else out(fee),gross_if_filled=None if gross is None else out(gross),
                max_fee_for_same_day_coverage=fee_limit,
                available_date=timed, result_basis=conclusion,cash=cash,without_this_sale=baseline,
                scenario_cash_at_input_price=scenario_cash,
                rights_without_sale_proceeds=rights_only,
                price_evidence=report['price_evidence'],record_input=e if stage=='record' else None)


def main():
    parser=argparse.ArgumentParser(description='核对一笔卖券指令的面额、可售量、费用和付款日缺口')
    parser.add_argument('input',type=Path)
    args=parser.parse_args()
    try:
        result=analyze(json.loads(args.input.read_text('utf-8-sig')))
    except (OSError,TypeError,KeyError,ValueError,DecimalException) as exc:
        parser.exit(2,f'请核对输入：{exc}\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
