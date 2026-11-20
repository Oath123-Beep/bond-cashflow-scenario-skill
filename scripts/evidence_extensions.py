"""Scope, revisions and readable conclusions for the week-four review."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation


def review_applicability(payload, provenance, issue):
    data = payload['ledger_input']
    records = payload.get('information', {}).get('evidence_registry', [])
    if not isinstance(records, list):
        return
    by_id = {r['id']: r for r in records if isinstance(r, dict) and isinstance(r.get('id'), str)}
    output = {r['id']: r for r in provenance['records']}

    def context(path):
        parts = path.split('/')
        result = {'date': data.get('as_of'), 'account_id': data.get('account_id')}
        try:
            if parts[2] == 'sales':
                sale = data['sales'][int(parts[3])]
                result.update(bond_id=sale.get('bond_id'), market=sale.get('market'),
                              account_id=sale.get('account_id', data.get('account_id')),
                              date=sale.get('trade_date', {}).get('date'))
            elif parts[2] == 'bonds':
                bond = data['bonds'][int(parts[3])]
                result.update(bond_id=bond.get('id'), market=bond.get('market'))
                if len(parts) > 5 and parts[4] == 'cashflows':
                    result['date'] = bond['cashflows'][int(parts[5])].get('date')
        except (KeyError, IndexError, TypeError, ValueError):
            pass
        return result

    def valid_at(record, target_date):
        try:
            target = date.fromisoformat(target_date)
            start = date.fromisoformat(record['effective_from']) if record.get('effective_from') else None
            end = date.fromisoformat(record['effective_to']) if record.get('effective_to') else None
            if start and end and end < start:
                return None
            return (not start or start <= target) and (not end or target <= end)
        except (TypeError, ValueError):
            return None

    for rid, record in by_id.items():
        if rid not in output:
            continue
        row = output[rid]
        scope = record.get('scope', {})
        row['applicability'] = []
        bindings = record.get('bindings', [])
        paths = [b.get('path') for b in bindings if isinstance(b, dict) and isinstance(b.get('path'), str)] if isinstance(bindings, list) else []
        if not isinstance(scope, dict):
            issue('source_scope_invalid', '/information/evidence_registry/'+rid,
                  '资料适用范围格式有误', '按债券、市场和账户填写scope', bool(paths))
            scope = {}
        for path in paths:
            ctx = context(path)
            mismatches = [key for key in ('bond_id', 'market', 'account_id')
                          if key in scope and (not isinstance(scope[key], str) or not scope[key].strip() or scope[key] != ctx.get(key))]
            active = valid_at(record, ctx.get('date'))
            status = 'matches' if scope else 'scope_not_provided'
            if mismatches:
                status = 'mismatch'
                issue('source_scope_mismatch', path, '资料适用对象与输入不一致：'+', '.join(mismatches),
                      '核对同一债券、市场及账户的资料', True)
            if active is not True:
                status = 'date_mismatch' if active is False else 'date_unconfirmed'
                issue('source_effective_date', path, '资料有效期间与分析日期不对应',
                      '核对生效日、失效日与所支持事项的日期', True)
            row['applicability'].append({'path': path, 'context': ctx, 'status': status})

        previous = record.get('supersedes')
        if previous is None:
            continue
        prior = by_id.get(previous) if isinstance(previous, str) else None
        chain, seen = rid, set()
        cyclic = False
        while isinstance(chain, str) and chain in by_id:
            if chain in seen:
                cyclic = True
                break
            seen.add(chain)
            chain = by_id[chain].get('supersedes')
        comparable = bool(prior) and all(record.get(k) == prior.get(k) for k in ('field','unit','type','scope'))
        if not comparable or cyclic or not record.get('effective_from'):
            issue('source_revision_invalid', '/information/evidence_registry/'+rid,
                  '资料更正关系缺少对应原件、相同口径或生效日期',
                  '关联同一对象与字段的原记录，填写effective_from并消除循环关系', True)
            continue
        row['revision_status'] = 'pending'
        # Later observations cannot overwrite the historical information set.
        if row['information_status'] not in ('available_by_cutoff', 'scenario'):
            continue
        for path in provenance['binding_paths'].get(previous, []):
            applicable = valid_at(record, context(path).get('date'))
            if applicable is True:
                row['revision_status'] = 'effective'
                issue('source_superseded', path, '所用资料已有适用的更正版本',
                      '保留原记录，核对新值后更新输入与资料关联', True)
            elif applicable is None:
                issue('source_revision_date_invalid', path, '更正资料的生效期间格式有误',
                      '核对更正日期后重算', True)


def observation_quality(evidence, path, issue):
    raw = evidence.get('market_observation')
    if raw is None:
        return {'status': 'not_provided'}
    if not isinstance(raw, dict):
        issue('market_observation_invalid', path+'/market_observation', '行情质量记录格式有误', '按字段表填写观察信息', True)
        return {'status':'invalid'}
    result = deepcopy(raw)
    result.update(status='recorded', activity='unknown', field_interpretation='preserve_original_field')
    try:
        observation = date.fromisoformat(raw['data_date'])
        latest = date.fromisoformat(raw['last_trade_date']) if raw.get('last_trade_date') else None
        if latest and latest > observation:
            raise ValueError('last trade after observation')
        result['days_since_last_trade'] = (observation-latest).days if latest else None
        for key in ('trade_count', 'traded_face'):
            value = raw.get(key)
            if value is None:
                continue
            number = Decimal(str(value))
            if not number.is_finite() or number < 0 or isinstance(value, bool):
                raise ValueError('nonnegative observation required')
            if key == 'trade_count' and number != number.to_integral_value():
                raise ValueError('integer count required')
        count, face = raw.get('trade_count'), raw.get('traded_face')
        if count is not None:
            result['activity'] = 'no_recorded_trades' if Decimal(str(count)) == 0 else 'trades_recorded'
        if face is not None and Decimal(str(face)) > 0 and result['activity'] == 'no_recorded_trades':
            raise ValueError('zero trades with positive volume')
        if raw.get('fill_method', 'unknown') not in ('none','previous_value','vendor_method','unknown'):
            raise ValueError('unsupported fill method')
    except (KeyError, TypeError, ValueError, InvalidOperation):
        result['status'] = 'invalid'
        issue('market_observation_invalid', path+'/market_observation', '行情日期、成交数量或填充口径需要核对',
              '保留原字段，核对日期顺序和成交笔数；缺失值使用null', True)
    return result


def conclusion_table(data, report):
    provenance = report['source_review']
    issues = report['issues']
    def item(key, text, paths, status):
        selected = [p for p in paths if isinstance(p, str)]
        refs = sorted({rid for rid, bound in provenance['binding_paths'].items()
                       if any(b == p or b.startswith(p+'/') for b in bound for p in selected)})
        relevant = [i for i in issues if any(i['path'] == p or i['path'].startswith(p+'/') for p in selected)]
        return {'conclusion':key, 'status':status, 'text':text, 'depends_on':selected,
                'source_ids':refs, 'evidence_coverage':'indexed_partly' if refs else 'input_and_source_text',
                'open_items':[{'field':i['path'], 'action':i['action']} for i in relevant]}
    cash = report['conclusions']['cashflow']
    rows = [item('future_cash_coverage', '按期付款结果取决于金额、登记权益和客户资金可用日。',
                 ['/ledger_input', '/information/sale_evidence'], cash),
            item('sale_record', '成交与出售条件逐笔核对；客户资金可用日单独记录。',
                 ['/ledger_input/sales', '/information/sale_evidence'], report['execution_status']),
            item('holding_period_return', '持有期收益需另行核对买入成本和期间现金流。',
                 ['/information/acquisition'], 'not_calculated')]
    partial = report.get('partial_result')
    if partial and partial['status'] in ('partial', 'partial_branches'):
        rows.insert(1, item('contractual_resources', '本息视图列出期初现金与合同本息，出售回款另待核对。',
                           ['/ledger_input/initial_cash','/ledger_input/bonds','/ledger_input/requirements','/ledger_input/sales'], partial['status']))
    for i, sale in enumerate(data.get('sales', [])):
        if isinstance(sale, dict) and isinstance(sale.get('customer_available_date'),dict) and sale['customer_available_date'].get('status') == 'unknown':
            rows[0]['open_items'].append({'field':f'/ledger_input/sales/{i}/customer_available_date',
                                         'action':'取得付款账户的客户资金可用日期'})
    return rows
