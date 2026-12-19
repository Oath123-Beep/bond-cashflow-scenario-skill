"""Week 4 evidence-aware entry point. Never fills absent prices, costs or dates."""
from copy import deepcopy
from evidence_extensions import review_applicability, observation_quality, conclusion_table
from datetime import datetime
from decimal import Decimal, DecimalException, InvalidOperation
import json
from pathlib import Path
import sys
from entitlement_ledger import ledger_v3
from evidence_tools import (CHINA_TZ, text_present, stamp, same_value,
                            review_sources, contractual_view, priorities)

ROOT = Path(__file__).resolve().parents[1]

def timestamp(value):
    return stamp(value)

def review(payload, *, order_time=None):
    issues, prices = [], []
    counterfactual = False
    def issue(code, path, message, action, blocks=False):
        issues.append(dict(code=code, path=path, message=message, action=action,
                           blocks_calculation=blocks))
    if not isinstance(payload, dict) or payload.get('review_version') != 1:
        raise ValueError('review_version must be 1')
    data = deepcopy(payload.get('ledger_input'))
    if not isinstance(data, dict) or data.get('schema_version') != 3:
        raise ValueError('ledger_input requires schema_version=3')
    info = payload.get('information', {})
    if not isinstance(info, dict):
        raise ValueError('information must be an object')
    # The field catalogue is also the machine-readable completeness contract.
    catalog = json.loads((ROOT/'references/week4-fields.json').read_text(encoding='utf-8'))
    def check(obj, parts, path, row):
        if not parts:
            if obj is None or obj == '':
                issue('missing_required', path, row['meaning']+'缺失', row['obtain'], True)
            elif row.get('type') == 'array' and not isinstance(obj, list):
                issue('invalid_type', path, '需要列表', row['obtain'], True)
            return
        key, *rest = parts
        if key == '*':
            if isinstance(obj, list):
                for i, item in enumerate(obj): check(item, rest, f'{path}/{i}', row)
        elif isinstance(obj, dict) and key in obj:
            check(obj[key], rest, f'{path}/{key}', row)
        else:
            issue('missing_required', f'{path}/{key}', row['meaning']+'缺失', row['obtain'], True)
    for row in catalog['fields']:
        if row['class'] == 'required':
            check(data, row['path'].split('/'), '/ledger_input', row)
    for group in ('bonds','sales','requirements'):
        objects=data.get(group)
        if isinstance(objects,list):
            ids=set()
            for i,obj in enumerate(objects):
                value=obj.get('id') if isinstance(obj,dict) else None
                if not text_present(value) or value in ids:
                    issue('invalid_identifier',f'/ledger_input/{group}/{i}/id','编号缺失、重复或格式不正确','填写唯一的文字编号',True)
                else: ids.add(value)
    cutoff = None
    try: cutoff = timestamp(info['information_cutoff'])
    except (KeyError, ValueError, TypeError):
        issue('information_cutoff_missing', '/information/information_cutoff',
              '信息截止时点未提供或未含时区', '填写本次研究信息截止时刻；不是未来情景的到账日')
    provenance=review_sources(payload,cutoff,issue)
    review_applicability(payload,provenance,issue)
    supplied = info.get('sale_evidence', {})
    if not isinstance(supplied, dict): raise ValueError('sale_evidence must be an object keyed by sale id')
    sales = data.get('sales') if isinstance(data.get('sales'), list) else []
    sale_ids = [s.get('id') for s in sales if isinstance(s, dict)]
    for sid in supplied:
        if sid not in sale_ids:
            issue('orphan_evidence', '/information/sale_evidence/'+sid, '证据未对应输入交易', '按sale id关联证据', True)
    kinds = ('scenario','historical_close','valuation','executable_quote','executed_trade','unknown')
    for i, sale in enumerate(sales):
        if not isinstance(sale, dict):
            issue('invalid_sale', f'/ledger_input/sales/{i}', '出售记录需要对象', '按完整示例填写', True)
            continue
        sid = sale.get('id')
        if not text_present(sid): continue
        path = '/information/sale_evidence/'+sid
        e = supplied.get(sid, {})
        if not isinstance(e, dict): raise ValueError('each sale evidence must be an object')
        kind = e.get('kind', 'unknown'); purpose = e.get('use', 'background')
        row = dict(sale_id=sid, kind=kind, use=purpose, quote_check='not_applicable')
        row['market_quality']=observation_quality(e,path,issue)
        prices.append(row)
        if kind not in kinds or purpose not in ('scenario_input','background','record_input'):
            issue('invalid_evidence_type',path,'价格类型或用途无效','按字段表填写',True)
        if not text_present(e.get('source')):
            issue('price_source_missing',path+'/source','价格依据缺失','给出原字段、文件位置或明确的情景说明',True)
        if e.get('basis') != 'dirty_per_100' or e.get('currency') != 'CNY':
            issue('price_basis_unconfirmed',path,'需确认人民币每百元全价','净价与应计需同日同口径核对后另给全价；本层不自动转换',True)
        if kind == 'unknown' or purpose == 'background':
            issue('price_not_authorized_for_calculation',path,'行情背景尚未指定为计算输入',
                  '提供报价，或显式选择scenario_input并说明假设',True)
        if kind in ('historical_close','valuation','scenario') and purpose != 'scenario_input':
            issue('not_a_trade_record',path,'该价格类型不构成成交记录','仅作为显式情景输入',True)
        if purpose == 'scenario_input' and not text_present(e.get('assumption')):
            issue('scenario_assumption_missing',path+'/assumption','缺少情景采用理由','说明为什么采用该价格及对应数量、日期',True)
        if kind != 'scenario':
            try:
                observed, obtained = timestamp(e['observed_at']), timestamp(e['obtained_at'])
                if observed > obtained: raise ValueError('observed after obtained')
                if cutoff is None or obtained > cutoff or observed > cutoff:
                    issue('outside_information_set',path,'数据不属于信息截止时点内的可用信息','调整研究信息时点或另列后续观察',True)
            except (KeyError, ValueError, TypeError):
                issue('evidence_time_invalid',path,'行情时间或取得时间缺失或不一致','填写含时区的observed_at与obtained_at',True)
        if kind == 'executable_quote':
            row['quote_check'] = 'incomplete'
            row['validity_basis'] = 'intended_trade_at_in_Asia_Shanghai'
            if order_time is not None:
                row['validity_basis'] = 'order.submitted_at'
                row['checked_at'] = order_time.isoformat()
            try:
                observed = timestamp(e['observed_at']); expires = timestamp(e['valid_until'])
                intent = order_time if order_time is not None else timestamp(e['intended_trade_at'])
                quantity = Decimal(str(e['quoted_face']))
                available_in_time = order_time is None or timestamp(e['obtained_at']) <= intent
                valid = (available_in_time and observed <= intent <= expires and quantity.is_finite() and
                         quantity >= Decimal(str(sale['face'])) and e['side'] == 'bid' and
                         text_present(e['counterparty']) and intent.astimezone(CHINA_TZ).date().isoformat() == sale['trade_date']['date'])
                row['quote_check'] = 'terms_consistent' if valid else 'terms_mismatch'
                if order_time is not None and intent > expires:
                    row['quote_check'] = 'expired_at_submission'
            except (KeyError, TypeError, ValueError, InvalidOperation): pass
            bindings=(('bond_id',sale.get('bond_id')),('price_per_100',sale.get('dirty_price_per_100')),
                      ('market',sale.get('market')),('settlement_method',sale.get('settlement_method')),
                      ('settlement_date',sale.get('settlement_date',{}).get('date') if isinstance(sale.get('settlement_date'),dict) else None))
            for key, expected in bindings:
                actual=e.get(key)
                if actual is None or expected is None or not same_value(actual,expected):
                    row['quote_check']='terms_mismatch'
                    issue('quote_binding_mismatch',path+'/'+key,'报价与出售记录的'+key+'缺失或不一致',
                          '核对同一债券的价格口径及结算约定；另设情景价格时单独标明来源',True)
            if row['quote_check'] != 'terms_consistent':
                issue('quote_terms_not_met',path,'报价有效期、买方方向、面值或对应时点不完整/不匹配',
                      '取得对应卖出数量的买入报价并核对有效时间；情景输入仍可比较')
            if purpose == 'record_input':
                issue('quote_is_not_execution',path,'有效报价仍不等于成交','提供成交回报，或改为明确情景输入',True)
        if kind == 'executed_trade' and purpose == 'record_input':
            row['record_check']='terms_consistent'
            targets={'side':'sell','market':sale.get('market'),
                     'settlement_method':sale.get('settlement_method'),
                     'settlement_date':sale.get('settlement_date',{}).get('date') if isinstance(sale.get('settlement_date'),dict) else None}
            for key, expected in targets.items():
                actual=e.get(key)
                if not text_present(actual) or expected is None:
                    row['record_check']='incomplete'
                    issue('execution_field_missing',f'/ledger_input/sales/{i}/'+key,
                          '成交回报或出售记录缺少'+key,'补齐客户方向、市场及结算约定',True)
                elif not same_value(actual,expected):
                    row['record_check']='terms_mismatch'
                    issue('execution_binding_mismatch',f'/ledger_input/sales/{i}/'+key,
                          '成交回报与出售记录的'+key+'不一致','核对同一笔客户卖出回报；保留冲突原件',True)
            try:
                same = (text_present(e['trade_confirmation_id']) and e['bond_id'] == sale['bond_id'] and
                        e['trade_date'] == sale['trade_date']['date'] and
                        Decimal(str(e['face'])) == Decimal(str(sale['face'])) and
                        Decimal(str(e['price_per_100'])) == Decimal(str(sale['dirty_price_per_100'])) and
                        timestamp(e['observed_at']).astimezone(CHINA_TZ).date().isoformat() == sale['trade_date']['date'] and
                        sale['trade_date']['status'] == 'verified')
            except (KeyError, TypeError, ValueError, InvalidOperation): same = False
            if not same:
                row['record_check']='terms_mismatch'
                issue('execution_record_mismatch',f'/ledger_input/sales/{i}','成交回报字段与出售输入不一致','核对代码、日期、面值、价格与回报号',True)
        constraints = e.get('sale_permission', {})
        if not isinstance(constraints, dict): constraints = {}
        state = constraints.get('status','unknown')
        if state not in ('unknown','allowed','prohibited'):
            issue('invalid_permission_status',path+'/sale_permission','出售许可状态无效','填写unknown、allowed或prohibited',True)
        if state != 'unknown' and not text_present(constraints.get('source')):
            issue('permission_source_missing',path+'/sale_permission','许可状态没有依据','填写账户核验资料位置',True)
        row['sale_permission'] = state
        if state == 'unknown':
            issue('sale_permission_unknown',path+'/sale_permission','账户出售条件尚未核对','核对投资者资格、交易方式、冻结/质押和结算路径')
        if state == 'prohibited':
            counterfactual=True
            issue('sale_prohibited',path+'/sale_permission','输入资料表明当前不可出售','现金结果仅作假设解除限制后的反事实比较')
            if purpose=='scenario_input' and not text_present(e.get('counterfactual_assumption')):
                issue('counterfactual_assumption_missing',path+'/counterfactual_assumption',
                      '需要说明假设解除哪项出售限制','填写具体的反事实条件',True)
            if purpose != 'scenario_input':
                issue('permission_record_conflict',path,'不可出售与实际成交记录冲突','核对限制生效时点及成交回报',True)
        if 'checks' in constraints:
            checks=constraints['checks']
            if not isinstance(checks,dict):
                issue('permission_checks_type',path+'/sale_permission/checks','限制分项应为对象','按示例分项填写',True)
            states=[]
            for key in ('investor_eligibility','position_restriction','trading_route'):
                item=checks.get(key,{}) if isinstance(checks,dict) else {}
                part=item.get('status','unknown') if isinstance(item,dict) else 'unknown'
                states.append(part)
                if part not in ('unknown','allowed','prohibited') or (part!='unknown' and not text_present(item.get('source'))):
                    issue('permission_check_invalid',path+'/sale_permission/checks/'+key,'限制分项状态或依据不完整','分别核对投资者资格、持仓限制与交易路径',True)
            aggregate='prohibited' if 'prohibited' in states else ('allowed' if all(s=='allowed' for s in states) else 'unknown')
            row['permission_checks']=checks
            if aggregate!=state:
                issue('permission_state_conflict',path+'/sale_permission','汇总状态与限制分项不一致','按分项依据修正出售状态',True)
        if provenance['status']=='indexed':
            ref=e.get('source_ref')
            target=f'/ledger_input/sales/{i}/dirty_price_per_100'
            if not text_present(ref) or target not in provenance['binding_paths'].get(ref,[]):
                issue('price_source_binding_missing',path+'/source_ref','售价没有关联到来源索引中的原值','填写资料编号并关联本笔售价字段',True)
            else:
                record=next(r for r in provenance['records'] if r['id']==ref)
                if record['type']!=kind:
                    issue('price_source_type_conflict',path+'/kind','价格类型与原始资料类型不同','保留历史、估值或报价类型，并单独选择用途',True)
                if record['unit']!='CNY/100_face':
                    issue('price_source_unit_conflict',path+'/basis','价格来源单位与人民币每百元口径不同','在来源索引中明确原单位和换算后单位',True)
    cost = info.get('acquisition')
    cost_status = 'not_provided'
    if isinstance(cost, dict):
        try:
            value = Decimal(str(cost['total_cost']))
            valid = value.is_finite() and value > 0 and cost['currency']=='CNY' and text_present(cost['source']) and cost['basis']=='cash_paid_including_fees'
            cost_status = 'provided_not_reconciled' if valid else 'incomplete'
        except (KeyError, TypeError, ValueError, InvalidOperation): cost_status = 'incomplete'
    if cost is not None and cost_status != 'provided_not_reconciled':
        cost_status = 'incomplete'
        issue('cost_record_incomplete','/information/acquisition','买入成本资料不完整或口径无效',
              '核对正数成本、人民币币种、含费用实付口径和来源；不影响未来现金账')
    issue('return_scope', '/information/acquisition',
          '买入成本'+('未提供' if cost_status=='not_provided' else '已记录；尚需持有期对账')+'；未来现金覆盖与投资收益分别判断',
          '计算持有期收益另需买入日期、成本分摊、历次分红及费用、卖出/期末估值和税费口径')
    result = None
    if not any(x['blocks_calculation'] for x in issues):
        try: result = ledger_v3(data)
        except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation) as exc:
            issue(getattr(exc, 'code', 'ledger_input_invalid'), '/ledger_input', str(exc),
                  '按第三周字段和日期约束修正输入后重算', True)
    partial = None
    if result is None:
        # A price-only problem leaves contractual quantities usable. A conflict
        # in opening cash, rights, needs or identifiers also affects this view.
        core_issues = [x for x in issues if x['blocks_calculation']
                       and x['path'].startswith('/ledger_input')
                       and not x['path'].endswith(('/dirty_price_per_100', '/fee'))]
        if core_issues:
            partial = {'status':'unavailable', 'full_coverage':'undetermined',
                       'reason':'期初现金、持仓、权益或需求资料需先核对。',
                       'input_issues':core_issues}
        else:
            partial = contractual_view(data)
    execution='prohibited' if any(p.get('sale_permission')=='prohibited' for p in prices) else 'unconfirmed'
    cash_status='unavailable' if result is None else result.get('coverage_status',result['status'])
    report = dict(version='0.3.2', mode='evidence_review',
                calculation_status='blocked' if result is None else 'computed_conditionally',
                analysis_nature='counterfactual' if counterfactual else 'conditional_scenario',
                execution_status=execution,
                information_cutoff=info.get('information_cutoff'), issues=issues,
                price_evidence=prices, acquisition_status=cost_status, ledger_result=result,
                partial_result=partial, source_review=provenance,
                information_priorities=priorities(issues,data,info),
                conclusions={'cashflow':cash_status,
                             'analysis_nature':'counterfactual' if counterfactual else 'conditional_scenario',
                             'execution_status':execution,
                             'actual_execution':'not_established_by_this_review',
                             'holding_period_return':'not_calculated', 'guaranteed_coverage':False},
                basis='核对用户提供资料的一致性；价格标签与来源保留，现金账沿用第三周引擎。')

    report['conclusion_table']=conclusion_table(data,report)
    return report

def main(argv):
    if len(argv) != 1:
        print('Usage: python input_review.py INPUT.json',file=sys.stderr); return 2
    try:
        raw = Path(argv[0]).read_text(encoding='utf-8-sig')
        payload = json.loads(raw)
        if isinstance(payload, dict) and 'portfolio_version' in payload:
            from portfolio_compare import analyze as analyze_portfolio
            print(json.dumps(analyze_portfolio(payload), ensure_ascii=False, indent=2))
            return 0
        if isinstance(payload,dict) and 'boundary' in payload and 'order_input' in payload:
            from yield_boundary import analyze as analyze_boundary
            payload = json.loads(raw, parse_float=str)  # retain exact decimal endpoints
            print(json.dumps(analyze_boundary(payload),ensure_ascii=False,indent=2))
            return 0
        if isinstance(payload,dict) and 'order_version' in payload:
            from order_review import analyze
            result = analyze(payload)
            print(json.dumps(result,ensure_ascii=False,indent=2))
            return 0
        result = review(payload)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, DecimalException) as exc:
        print(f'Input error: {exc}',file=sys.stderr); return 1
    print(json.dumps(result, ensure_ascii=False,indent=2))
    return 3 if result['calculation_status']=='blocked' else 0

if __name__=='__main__': sys.exit(main(sys.argv[1:]))
