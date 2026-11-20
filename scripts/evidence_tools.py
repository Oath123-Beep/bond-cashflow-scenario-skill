"""Source bindings and partial information reports for week 4."""
from copy import deepcopy
from datetime import datetime, timezone, timedelta, date
from decimal import Decimal, InvalidOperation
from entitlement_ledger import ledger_v3, out

CHINA_TZ = timezone(timedelta(hours=8))

def text_present(value):
    return isinstance(value, str) and bool(value.strip())

def stamp(value):
    if not isinstance(value, str): raise ValueError('timestamp must be text')
    result = datetime.fromisoformat(value)
    if result.tzinfo is None: raise ValueError('timezone required')
    return result

def decimal_value(value):
    if isinstance(value, bool): raise ValueError('boolean is not a financial amount')
    result = Decimal(str(value))
    if not result.is_finite(): raise ValueError('finite number required')
    return result

def same_value(a, b):
    if isinstance(a, bool) or isinstance(b, bool): return type(a) is type(b) and a == b
    try: return decimal_value(a) == decimal_value(b)
    except (ValueError, TypeError, InvalidOperation): return type(a) is type(b) and a == b

def pointer(payload, path):
    if not isinstance(path, str) or not path.startswith('/ledger_input/'):
        raise ValueError('binding must address /ledger_input/...')
    obj = payload
    for part in path[1:].split('/'):
        part = part.replace('~1','/').replace('~0','~')
        obj = obj[int(part)] if isinstance(obj,list) else obj[part]
    return obj

def review_sources(payload, cutoff, issue):
    records = payload.get('information',{}).get('evidence_registry')
    if records is None:
        return {'status':'source_text_only','records':[], 'binding_paths':{}}
    if not isinstance(records,list):
        issue('registry_type','/information/evidence_registry','来源索引应为列表','按示例填写资料记录',True)
        return {'status':'invalid','records':[], 'binding_paths':{}}
    rows, ids, bound = [], set(), {}
    for n, record in enumerate(records):
        path=f'/information/evidence_registry/{n}'
        if not isinstance(record,dict) or not text_present(record.get('id')) or record['id'] in ids:
            issue('registry_id',path,'资料编号缺失或重复','使用唯一资料编号',True); continue
        rid=record['id']; ids.add(rid)
        complete=all(text_present(record.get(k)) for k in ('publisher','locator','field','unit','type')) and 'raw_value' in record
        if not complete: issue('source_details_missing',path,'来源定位或原始字段不完整','填写发布主体、文件位置、字段、原值、单位和类型',True)
        temporal='scenario' if record.get('type')=='scenario' else 'unknown'
        try:
            if record.get('obtained_at'):
                obtained=stamp(record['obtained_at'])
                temporal='available_by_cutoff' if cutoff and obtained<=cutoff else 'after_cutoff'
            elif record.get('obtained_date') and cutoff:
                day=date.fromisoformat(record['obtained_date']); target=cutoff.astimezone(CHINA_TZ).date()
                temporal='available_by_cutoff' if day<target else ('after_cutoff' if day>target else 'same_day_time_unknown')
        except (TypeError,ValueError):
            issue('source_time_invalid',path,'资料取得时间格式有误','填写真实取得日期或带时区的时刻',True)
        bindings=record.get('bindings',[])
        if not isinstance(bindings,list):
            issue('bindings_type',path,'资料关联应为列表','按示例填写bindings',True); bindings=[]
        row={'id':rid,'type':record.get('type'),'locator':record.get('locator'),
             'field':record.get('field'),'raw_value':record.get('raw_value'),
             'unit':record.get('unit'),'information_status':temporal,'bindings':[]}
        for key in ('publisher','obtained_at','obtained_date','observed_at','observed_interval',
                    'verification','sha256','scope','effective_from','effective_to','supersedes'):
            if key in record: row[key]=deepcopy(record[key])
        for binding in bindings:
            try:
                if not isinstance(binding,dict): raise ValueError('binding object required')
                target=binding['path']; actual=pointer(payload,target)
                method=binding.get('method','identity'); expected=record['raw_value']
                if method=='scale':
                    if not text_present(binding.get('target_unit')): raise ValueError('target unit required')
                    expected=decimal_value(expected)*decimal_value(binding['factor'])
                elif method!='identity': raise ValueError('unsupported transformation')
                agrees=same_value(str(expected) if isinstance(expected,Decimal) else expected,actual)
                row['bindings'].append({'path':target,'method':method,'matches':agrees, 'factor':binding.get('factor') if method=='scale' else None, 'converted_value':str(expected) if isinstance(expected,Decimal) else expected, 'input_value':actual, 'target_unit':binding.get('target_unit',record.get('unit') if method=='identity' else None)})
                bound.setdefault(rid,[]).append(target)
                if not agrees: issue('source_value_conflict',target,'输入数值与所关联的原始资料不同','核对原值、单位和转换；保留冲突资料并记录采用理由',True)
                if record.get('type')!='scenario' and temporal!='available_by_cutoff':
                    issue('source_outside_information_set',target,'所用资料在信息截止时点尚不可确认取得','调整研究时点或保留为后续观察',True)
            except (ValueError,TypeError,KeyError,IndexError,InvalidOperation):
                issue('source_binding_invalid',path,'字段关联或转换不成立','核对字段路径与明确的单位换算',True)
        rows.append(row)
    return {'status':'indexed','records':rows,'binding_paths':bound}

def contractual_view(data):
    """Retain sale quantities and transfers; never substitute a zero price."""
    try:
        raw=ledger_v3(data,include_sale_proceeds=False)
    except (ValueError,TypeError,KeyError,AttributeError,InvalidOperation) as exc:
        return {'status':'unavailable','reason':str(exc),'full_coverage':'undetermined'}
    def summarize(r):
        resources=decimal_value(data['initial_cash']); needs=Decimal('0'); rows=[]
        for day in r['rows']:
            receipt=decimal_value(day['contractual_cashflow'])
            if r['same_day_order']=='receipts_first': resources+=receipt
            needs+=decimal_value(day['requirement'])
            if decimal_value(day['requirement'])>0:
                rows.append({'date':day['date'],'opening_cash_plus_contractual_receipts':out(resources),
                             'cumulative_requirements':out(needs),'resource_difference':out(resources-needs)})
            if r['same_day_order']=='requirements_first': resources+=receipt
        return {'status':'partial','scope':'opening_cash_and_contractual_receipts',
                'funding_by_due_date':rows,'entitlements':r['entitlements'],
                'holdings':r['holdings'],'excluded_sales':r['sale_details'],
                'pending_receipts':r['pending_receipts'],'full_coverage':'undetermined',
                'basis':'沿用输入的登记与持仓变更条件；此视图单列期初现金和本息，出售回款待核查。'}
    if 'branches' in raw:
        return {'status':'partial_branches','branches':{k:summarize(v) for k,v in raw['branches'].items()},
                'full_coverage':'undetermined'}
    return summarize(raw)

def priorities(issues, data, info):
    rows=[]
    goal=info.get('question','future_cash_coverage')
    for item in issues:
        code=item['code']
        if code=='return_scope':
            rank=1 if goal=='holding_period_return' else 4
            effect='决定持有期收益是否可计算；给定期初条件下不改变未来现金'
        elif item['blocks_calculation']:
            rank=1; effect='补齐后重算完整方案'
        else:
            rank=3; effect='补充结论的适用条件'
        rows.append({'priority':rank,'field':item['path'],'effect':effect,'action':item['action']})
    for i,sale in enumerate(data.get('sales',[]) if isinstance(data.get('sales'),list) else []):
        if isinstance(sale,dict) and isinstance(sale.get('customer_available_date'),dict) and sale['customer_available_date'].get('status')=='unknown':
            rows.append({'priority':1,'field':f'/ledger_input/sales/{i}/customer_available_date',
                         'effect':'直接决定出售回款能否用于到期支出','action':'核对付款账户的客户资金可用日'})
    return sorted(rows,key=lambda x:(x['priority'],x['field']))
