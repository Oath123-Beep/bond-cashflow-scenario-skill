"""Week 3 event ledger: explicit registered rights and independently available cash.

Amounts and dates retain their input evidence or scenario status.
See references/week3-method.md for schema, timing convention and scope.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from market_calendar import TradingCalendar, UPDATED

ZERO, CENT, HUNDRED = Decimal('0'), Decimal('0.01'), Decimal('100')


class RedemptionBoundaryError(ValueError):
    """A trading-window rejection or a transfer requiring separate review."""
    def __init__(self, code, sale_id, message, evidence=None):
        super().__init__(message)
        self.code, self.sale_id, self.evidence = code, sale_id, evidence


def number(value, name):
    try:
        x = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f'{name}: expected a number') from exc
    if not x.is_finite() or x < 0:
        raise ValueError(f'{name}: expected finite nonnegative value')
    return x


def money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def cash_input(value, name):
    x = number(value, name)
    if x != money(x):
        raise ValueError(f'{name}: cash/face inputs must be exact cents; no silent rounding')
    return x


def out(x):
    return format(money(x), '.2f')


def iso(value, name):
    try:
        d = date.fromisoformat(value)
        if d.isoformat() != value:
            raise ValueError()
        return d
    except (ValueError, TypeError) as exc:
        raise ValueError(f'{name}: expected YYYY-MM-DD') from exc


def dated(value, name):
    if not isinstance(value, dict):
        raise ValueError(f'{name}: expected date/status/source object')
    status = value.get('status')
    if status not in ('verified', 'scenario', 'derived', 'unknown'):
        raise ValueError(f'{name}: invalid evidence status')
    if not isinstance(value.get('source'), str) or not value['source'].strip():
        raise ValueError(f'{name}: source or assumption is required')
    if status == 'unknown':
        if value.get('date') is not None:
            raise ValueError(f'{name}: unknown dates must be null; use scenario for assumptions')
        return None
    return iso(value['date'], name)


def unique(value, ids, name):
    if not isinstance(value, str) or not value.strip() or value in ids:
        raise ValueError(f'{name}: IDs must be nonempty and unique')
    ids.add(value)
    return value


class SettlementReview(ValueError):
    """交收路径需要核对。"""

def ledger_v3(data, *, include_sale_proceeds=True):
    if data.get('schema_version') != 3:
        raise ValueError('new ledger requires schema_version=3')
    order = data.get('same_day_order')
    if order == 'unknown':
        branches = {}
        for branch in ('receipts_first', 'requirements_first'):
            sub = deepcopy(data)
            sub['same_day_order'] = branch
            branches[branch] = ledger_v3(sub, include_sale_proceeds=include_sale_proceeds)
        return {'mode': 'ledger_v3_conditional', 'status': 'conditional_branches',
                'reason': 'same-day ordering unknown; two consistent daily scenarios, not probabilities',
                'branches': branches}
    if order not in ('receipts_first', 'requirements_first'):
        raise ValueError('same_day_order must be receipts_first, requirements_first or unknown')
    arrears_mode = data.get('arrears_policy')
    if arrears_mode not in ('none', 'oldest_first'):
        raise ValueError('arrears_policy must be none or oldest_first')
    if data.get('currency') != 'CNY':
        raise ValueError('this version supports CNY only')
    if data.get('initial_cash_basis') != 'includes_cashflows_on_or_before_as_of':
        raise ValueError('initial cash basis must be explicitly confirmed')
    start, end = iso(data['as_of'], 'as_of'), iso(data['analysis_through'], 'analysis_through')
    if end < start:
        raise ValueError('analysis horizon inverted')
    cash = initial = cash_input(data['initial_cash'], 'initial_cash')
    calendar = TradingCalendar()
    latest = calendar.data['coverage_end'] >= '2027-12-31'
    paths=[]
    audit, unknowns, pending, rights, inventory, sales_audit = [], [], [], [], [], []
    events, bonds, redemption_windows = {}, {}, []

    def event(d):
        return events.setdefault(d, {'receipts': [], 'needs': []})

    def market_check(d, field, evidence_status):
        if d is None:
            return
        result = calendar.check(d)
        audit.append({'field': field, 'input_status': evidence_status, **result})
        if result['state'] == 'closed':
            raise ValueError(f'{field}: falls on a published closed trading day')

    raw_bonds = data['bonds']
    if not isinstance(raw_bonds, list) or not raw_bonds:
        raise ValueError('bonds must be a nonempty list')

    def record_pending(bond_id, item):
        # Cashflow IDs are unique only within a bond. Preserve legacy single-bond output.
        if len(raw_bonds) > 1:
            item['bond_id'] = bond_id
        pending.append(item)

    for b in raw_bonds:
        bid = b['id']
        unique(bid, set(bonds), 'bond')
        face = cash_input(b['face_held'], f'{bid}.face_held')
        fs = b['cashflows']
        if not isinstance(fs, list) or not fs:
            raise ValueError('cashflows must be nonempty')
        ids, pairs, prepared = set(), set(), []
        for f in fs:
            fid = unique(f['id'], ids, 'cashflow')
            pay = iso(f['date'], f'{fid}.date')
            kind = f['kind']
            if kind not in ('coupon', 'principal') or (pay, kind) in pairs:
                raise ValueError('unsupported or duplicate same-kind payment')
            pairs.add((pay, kind))
            rate = number(f['amount_per_100'], f'{fid}.amount_per_100')
            if f.get('record_rule'):
                if 'record_date' in f or f['record_rule'] != 'previous_trading_day':
                    raise ValueError('record_rule conflicts with record_date or unsupported rule')
                if not f.get('record_rule_source'):
                    raise ValueError('record_rule_source is required')
                rec_obj = calendar.shift(pay, -1)
            else:
                rec_obj = f['record_date']
            rec = dated(rec_obj, f'{fid}.record_date')
            if rec and rec > pay:
                raise ValueError('record date cannot be later than payment date')
            market_check(rec, f'{bid}/{fid}.record_date', rec_obj['status'])
            avail_obj = f['customer_available_date']
            avail = dated(avail_obj, f'{fid}.customer_available_date')
            if avail and avail < pay:
                raise ValueError('cashflow availability before contractual payment unsupported')
            snapshot = f.get('registered_face_snapshot')
            if snapshot is not None:
                if not rec or rec >= start or not f.get('snapshot_source'):
                    raise ValueError('historical snapshot requires past record date and evidence')
                snapshot = cash_input(snapshot, f'{fid}.snapshot')
            if rec and rec < start and pay > start and snapshot is None:
                raise ValueError('record date before as_of requires registered_face_snapshot')
            if pay <= start and (avail is None or avail > start):
                raise ValueError('past unpaid cashflows unsupported; explicit opening receivable migration needed')
            prepared.append({'raw': f, 'id': fid, 'pay': pay, 'kind': kind, 'rate': rate,
                             'record': rec, 'record_evidence': rec_obj, 'avail': avail,
                             'snapshot': snapshot})
        principals = [f for f in prepared if f['kind'] == 'principal']
        if len(principals) != 1 or principals[0]['rate'] != HUNDRED:
            raise ValueError('exactly one bullet principal of 100 per 100 face is required')
        maturity = principals[0]['pay']
        if maturity <= start or any(f['pay'] > maturity for f in prepared):
            raise ValueError('maturity must follow as_of and all cashflows')
        rule = b.get('redemption_trading_rule')
        window = None
        if rule is not None:
            if not isinstance(rule, dict) or rule.get('kind') != 'sse_bullet_last_trade_on_record':
                raise ValueError('unsupported redemption_trading_rule')
            if not isinstance(rule.get('source'), str) or not rule['source'].strip():
                raise ValueError('redemption_trading_rule.source is required')
            record_evidence = deepcopy(principals[0]['record_evidence'])
            window = {'bond_id': bid, 'rule': rule['kind'], 'source': rule['source'],
                      'last_trading_date': record_evidence,
                      'redemption_date': maturity.isoformat()}
            redemption_windows.append(window)
        bonds[bid] = {'face': face, 'flows': prepared, 'maturity': maturity, 'sales': [],
                      'principal_record': principals[0]['record'], 'redemption_window': window}

    sale_ids = set()
    for s in data.get('sales', []):
        sid = unique(s['id'], sale_ids, 'sale')
        b = bonds[s['bond_id']]
        sold = cash_input(s['face'], f'{sid}.face')
        if sold <= ZERO:
            raise ValueError('sale face must be positive')
        trade = dated(s['trade_date'], f'{sid}.trade_date')
        settle = dated(s['settlement_date'], f'{sid}.settlement_date')
        available = dated(s['customer_available_date'], f'{sid}.customer_available_date')
        transfer = dated(s['ownership_transfer_date'], f'{sid}.ownership_transfer_date')
        timing = s['transfer_timing']
        if timing not in ('before_close', 'after_close', 'unknown'):
            raise ValueError('invalid transfer_timing')
        if trade is None or not start <= trade <= end:
            raise ValueError('trade must be a known scenario date within horizon')
        principal_record = b['principal_record']
        window = b['redemption_window']
        if window and principal_record and trade > principal_record:
            raise RedemptionBoundaryError('after_last_trading_date', sid,
                f'{sid}: trade is after the last trading date {principal_record}; '
                'use the registered principal and final coupon cashflows', deepcopy(window))
        if trade >= b['maturity']:
            raise ValueError('trade must precede maturity')
        for d in (settle, transfer):
            if d and (d < trade or d >= b['maturity']):
                raise ValueError('settlement and transfer must follow trade and precede maturity')
        if available and (available < trade or (settle and available < settle)):
            raise ValueError('client funds cannot precede trade/settlement in this no-credit model')
        if principal_record and (trade > principal_record or (transfer and (
                transfer > principal_record or (transfer == principal_record and timing == 'after_close')))):
            raise RedemptionBoundaryError('principal_transfer_review_required', sid,
                f'{sid}: transfer crosses the principal registration cutoff; '
                'supply the applicable settlement and entitlement-transfer arrangement', deepcopy(window))
        if window and principal_record is None:
            unknowns.append(f'{sid}: last trading date awaits principal registration date')
        market_check(trade, f'{sid}.trade_date', s['trade_date']['status'])
        market_check(transfer, f'{sid}.ownership_transfer_date', s['ownership_transfer_date']['status'])
        if latest:
            state = calendar.check(settle)['state'] if settle else 'unknown'
            if state == 'closed':
                raise SettlementReview(f'{sid} 交收日 {settle or "未填"} 超出开市日范围，需核对结算路径和交收凭证')
            observed=all(s[k]['status']=='verified' for k in ('trade_date','settlement_date','customer_available_date','ownership_transfer_date'))
            paths.append({'sale':sid,'status':'交收日期待核' if state=='unknown' else '日期有来源，待核账户凭证' if observed else '模拟交收',
                          'session':state,
                          'calendar':calendar.data['version'],'settlement_date':str(settle) if settle else None,
                          'available_date':str(available) if available else None})
        if not include_sale_proceeds:
            b['sales'].append({'id': sid, 'face': sold, 'trade': trade,
                               'transfer': transfer, 'timing': timing})
            sales_audit.append({'id': sid, 'bond_id': s['bond_id'], 'face': out(sold),
                                'net_proceeds': None, 'pricing_status': 'not_in_this_view'})
            record_pending(s['bond_id'], {'id': sid, 'kind': 'sale', 'amount': None,
                            'reason': 'sale_proceeds_excluded_from_contractual_view'})
            unknowns.append(f'{sid}: sale proceeds are outside this contractual cash view')
            continue
        if 'clean_price_per_100' in s or 'accrued_interest_per_100' in s:
            raise ValueError('provide dirty_price_per_100 only; do not add accrued interest twice')
        dirty = number(s['dirty_price_per_100'], f'{sid}.dirty_price')
        if not isinstance(s.get('price_source'), str) or not s['price_source'].strip():
            raise ValueError('price_source must identify quote evidence or scenario assumption')
        fee = cash_input(s['fee'], f'{sid}.fee')
        gross = money(sold * dirty / HUNDRED)
        net = gross - fee
        if net < 0:
            raise ValueError('sale fee exceeds rounded proceeds')
        item = {'id': sid, 'face': sold, 'trade': trade, 'transfer': transfer, 'timing': timing}
        b['sales'].append(item)
        sales_audit.append({'id': sid, 'bond_id': s['bond_id'], 'face': out(sold),
                            'gross_proceeds': out(gross), 'fee': out(fee), 'net_proceeds': out(net),
                            'dirty_price_per_100': str(dirty), 'price_source': s['price_source'],
                            'trade_date': deepcopy(s['trade_date']),
                            'settlement_date': deepcopy(s['settlement_date']),
                            'customer_available_date': deepcopy(s['customer_available_date']),
                            'ownership_transfer_date': deepcopy(s['ownership_transfer_date']),
                            'transfer_timing': timing})
        if settle is None:
            unknowns.append(f'{sid}: settlement date unknown; any available date remains an independent assumption')
        if transfer is None:
            unknowns.append(f'{sid}: ownership transfer unknown')
        if available is None:
            unknowns.append(f'{sid}: customer cash available date unknown; proceeds not credited')
            record_pending(s['bond_id'], {'id': sid, 'kind': 'sale', 'amount': out(net), 'reason': 'availability_unknown'})
        elif available > end:
            record_pending(s['bond_id'], {'id': sid, 'kind': 'sale', 'amount': out(net),
                            'date': available.isoformat(), 'reason': 'outside_horizon'})
        else:
            event(available)['receipts'].append({'id': sid, 'kind': 'sale', 'amount': net,
                                                'bond_id': s['bond_id']})

    for bid, b in bonds.items():
        total_sold = sum((s['face'] for s in b['sales']), ZERO)
        if total_sold > b['face']:
            raise ValueError(f'{bid}: aggregate sold face exceeds holding')
        registered = None if any(s['transfer'] is None or (s['transfer'] == end and s['timing'] == 'unknown')
                                 for s in b['sales']) else b['face'] - sum(
            (s['face'] for s in b['sales'] if s['transfer'] < end or
             (s['transfer'] == end and s['timing'] == 'before_close')), ZERO)
        inventory.append({'bond_id': bid, 'initial_face': out(b['face']), 'sold_face': out(total_sold),
                          'remaining_committed_face': out(b['face'] - total_sold),
                          'registered_face_at_horizon_close': None if registered is None else out(registered),
                          'note': 'face before contractual redemption; not a cash receipt or market value'})
        for f in b['flows']:
            if f['pay'] <= start:
                continue
            rec = f['record']
            lo = hi = b['face'] if f['snapshot'] is None else f['snapshot']
            if f['snapshot'] is None:
                for s in b['sales']:
                    transfer = s['transfer']
                    if rec is not None and s['trade'] > rec:
                        continue  # Transfer cannot precede trade; this coupon is already locked.
                    if rec is None or transfer is None or (transfer == rec and s['timing'] == 'unknown'):
                        lo -= s['face']
                    elif transfer < rec or (transfer == rec and s['timing'] == 'before_close'):
                        lo -= s['face']
                        hi -= s['face']
            resolved = rec is not None and lo == hi
            low_amount, high_amount = money(lo * f['rate'] / HUNDRED), money(hi * f['rate'] / HUNDRED)
            rights.append({'bond_id': bid, 'cashflow_id': f['id'], 'kind': f['kind'],
                           'payment_date': f['pay'].isoformat(), 'record_date': deepcopy(f['record_evidence']),
                           'customer_available_date': deepcopy(f['raw']['customer_available_date']),
                           'status': 'conditional_resolved' if resolved else 'unknown',
                           'eligible_face': out(lo) if resolved else None,
                           'eligible_face_min': out(lo), 'eligible_face_max': out(hi),
                           'amount': out(low_amount) if resolved else None,
                           'amount_min': out(low_amount), 'amount_max': out(high_amount),
                           'within_payment_horizon': f['pay'] <= end})
            # Future uncertain rights are disclosed, without invalidating an earlier cash horizon.
            if f['pay'] > end:
                continue
            if not resolved or f['avail'] is None:
                unknowns.append(f'{bid}/{f["id"]}: rights or cash availability unresolved; not credited')
                record_pending(bid, {'id': f['id'], 'kind': f['kind'], 'amount_min': out(low_amount),
                                'amount_max': out(high_amount), 'reason': 'rights_or_availability_unknown'})
            elif f['avail'] > end:
                record_pending(bid, {'id': f['id'], 'kind': f['kind'], 'amount': out(low_amount),
                                'date': f['avail'].isoformat(), 'reason': 'outside_horizon'})
            else:
                event(f['avail'])['receipts'].append({'id': f['id'], 'bond_id': bid,
                                                     'kind': f['kind'], 'amount': low_amount})

    need_ids = set()
    obligations = []
    for r in data['requirements']:
        rid = unique(r['id'], need_ids, 'requirement')
        d = iso(r['date'], 'requirement.date')
        if not start <= d <= end:
            raise ValueError('requirements must be within horizon')
        item = {'id': rid, 'due': d, 'amount': cash_input(r['amount'], 'requirement.amount'),
                'paid_on_time': ZERO, 'paid_late': ZERO, 'remaining': ZERO,
                'shortfall_when_due': ZERO, 'fully_paid_date': None}
        if 'priority' in r:
            priority = r['priority']
            if type(priority) is not int or priority < 1:
                raise ValueError('付款优先级须为正整数，1最先支付')
            item['priority'] = priority
        event(d)['needs'].append(item)
    total_gap = total_receipts = total_paid = ZERO
    rows, first_gap = [], None
    for d in sorted(events):
        bucket = events[d]
        opening, day_paid, day_late = cash, ZERO, ZERO
        receipts = sum((r['amount'] for r in bucket['receipts']), ZERO)
        new_needs = bucket['needs']
        priorities = [r['priority'] for r in new_needs if 'priority' in r]
        if priorities and (len(priorities) != len(new_needs) or len(set(priorities)) != len(priorities)):
            raise ValueError(f'{d}：请为当日每笔支出填写互不重复的优先级')
        historical = list(obligations)
        allocations = []

        def settle(items, late):
            nonlocal cash, day_paid, day_late
            for obligation in sorted(items, key=lambda r: (r['due'], r.get('priority', 0), r['id'])):
                payment = min(cash, obligation['remaining'])
                if payment == 0:
                    continue
                cash -= payment
                obligation['remaining'] -= payment
                obligation['paid_late' if late else 'paid_on_time'] += payment
                day_paid += payment
                if late:
                    day_late += payment
                if obligation['remaining'] == 0:
                    obligation['fully_paid_date'] = d
                allocations.append({'requirement_id': obligation['id'], 'amount': out(payment),
                                    'timing': 'late' if late else 'on_time'})

        if order == 'receipts_first':
            cash += receipts
        if arrears_mode == 'oldest_first':
            settle(historical, True)
        for r in new_needs:
            r['remaining'] = r['amount']
            if r['amount'] == 0:
                r['fully_paid_date'] = d
        settle(new_needs, False)
        day_gap = sum((r['remaining'] for r in new_needs), ZERO)
        for r in new_needs:
            r['shortfall_when_due'] = r['remaining']
        obligations.extend(new_needs)
        if day_gap > 0 and first_gap is None:
            first_gap = d.isoformat()
        if order == 'requirements_first':
            cash += receipts
            if arrears_mode == 'oldest_first':
                settle(obligations, True)
        total_gap += day_gap
        total_receipts += receipts
        total_paid += day_paid
        rows.append({'date': d.isoformat(), 'opening_cash': out(opening),
                     'sale_proceeds': out(sum((r['amount'] for r in bucket['receipts'] if r['kind'] == 'sale'), ZERO)),
                     'contractual_cashflow': out(sum((r['amount'] for r in bucket['receipts'] if r['kind'] != 'sale'), ZERO)),
                     'requirement': out(sum((r['amount'] for r in new_needs), ZERO)),
                     'paid_on_time': out(sum((r['paid_on_time'] for r in new_needs), ZERO)),
                     'paid_late': out(day_late), 'total_paid': out(day_paid),
                     'uncovered_requirement': out(day_gap), 'closing_cash': out(cash),
                     'outstanding_arrears': out(sum((r['remaining'] for r in obligations), ZERO)),
                     'payments': allocations,
                     'receipt_details': [{**r, 'amount': out(r['amount'])} for r in bucket['receipts']]})
        if len(new_needs) > 1 and day_gap:
            rows[-1]['allocation_basis'] = ('用户指定的付款优先级' if priorities else
                                             '同日总缺口已确定，逐笔分配暂按编号排列')
    outstanding = sum((r['remaining'] for r in obligations), ZERO)
    required_total = sum((r['amount'] for r in obligations), ZERO)
    if initial + total_receipts != total_paid + cash or required_total != total_paid + outstanding:
        raise ArithmeticError('cash or obligation conservation failed')
    obligation_output = []
    for r in obligations:
        closed = r['fully_paid_date']
        gap = r['shortfall_when_due']
        obligation_output.append({'id': r['id'], 'due_date': r['due'].isoformat(),
                                  'amount': out(r['amount']), 'paid_on_time': out(r['paid_on_time']),
                                  'paid_late': out(r['paid_late']), 'outstanding': out(r['remaining']),
                                  'shortfall_when_due': out(gap),
                                  'fully_paid_date': closed.isoformat() if closed else None,
                                  'shortfall_duration_calendar_days': ((closed or end) - r['due']).days if gap else 0,
                                  'duration_censored_at_horizon': bool(gap and closed is None),
                                  'same_day_late_payment': bool(gap and closed == r['due'])})
        if 'priority' in r:
            obligation_output[-1]['priority'] = r['priority']
    return {**({'settlement_review':paths,'calendar_version':calendar.data['version']} if latest else {}),'mode': 'ledger_v3', 'schema_version': 3, 'version': '0.2.1',
            'status': 'incomplete' if unknowns else 'conditional_calculation',
            'coverage_status': 'indeterminate' if unknowns else ('shortfall' if total_gap else 'covered_in_scenario'),
            'as_of': start.isoformat(), 'analysis_through': end.isoformat(),
            'same_day_order': order, 'arrears_policy': arrears_mode,
            'first_uncovered_date': first_gap, 'total_uncovered_when_due': out(total_gap),
            'closing_cash': out(cash), 'outstanding_arrears': out(outstanding),
            'total_receipts': out(total_receipts), 'total_paid': out(total_paid),
            'rows': rows, 'obligations': obligation_output, 'entitlements': rights,
            'holdings': inventory, 'sale_details': sales_audit, 'pending_receipts': pending,
            'unknowns': unknowns, 'calendar_audit': audit, 'redemption_windows': redemption_windows,
            'calendar_gaps': [x for x in audit if x['state'] == 'unknown'],
            'reconciliation': {'cash': True, 'obligations': True},
            'assumptions': '按约兑付、无融资；逐笔金额四舍五入到分，全价含应计利息。未知回款暂不入账，覆盖状态列为待确定。同日顺序采用给定日级情景；交收日与客户资金可用日分别输入。'}
