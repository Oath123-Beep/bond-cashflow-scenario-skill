"""跨方案保留共用输入，按券记录无法成交的具体原因。"""
from decimal import Decimal as D
from market_calendar import TradingCalendar
from order_review import RULES,quantity_rule
from controls import fill,require,grade
from entitlement_ledger import cash_input

def check_books(fx,policy):
    from liquidity import book_cost
    books=policy.get('books',{})
    require(isinstance(books,dict) and set(books)<=set(fx['offers']),'核对报价对应的券码')
    require('books' not in policy or books,'买盘为空。若采用原全价，请省略 books 字段')
    for key,b in books.items():
        require(isinstance(b,dict) and isinstance(b.get('bids'),list),'请逐档填写买价和面额')
        if b['bids']:
            book_cost(b,D(1000),D(str(fx['offers'][key]['sale']['dirty_price_per_100'])))

def reasons(fx,spec,policy=None,params=None):
    cal=TradingCalendar()
    books=(policy or {}).get('books',{})
    held={x['id']:D(str(x['face_held'])) for x in fx['base']['bonds']}
    actual=fill(spec,(params or {}).get('execution') or {})
    errors=[]
    for key,f in spec['sell_face'].items():
        if key not in fx['offers']:
            errors.append(key+' 缺少卖券条件')
            continue
        o=fx['offers'][key]
        route=o.get('route','协商')
        qty=cash_input(f,'申报面额')
        if route not in RULES or not qty or quantity_rule(route,qty,held[key])!='符合':
            errors.append(f'{key} 的{qty}元不符合{route}常规申报条件')
        if qty>cash_input(o['available_face'],'可售余额'):
            errors.append(f'{key} 可售余额不足')
        sale=o['sale']
        for fld,cn in [('trade_date','交易'),('settlement_date','交收'),('ownership_transfer_date','过户')]:
            day=sale[fld]['date']
            if not day or cal.check(day)['state']!='scheduled_open':
                errors.append(f'{key} {cn}日{day or "未填"}不在已核开市日内，请核对对应路径')
        if not actual[key]:continue
        if actual[key]>qty or actual[key]<0 or actual[key]%1000:
            raise ValueError('成交量超出申报或步长不符')
        if grade(o)!='E' and books:
            errors.append(key+' 请保留原始凭证，逐档测算另用模拟中价')
        elif grade(o)!='U':
            from controls import check_plan
            try:check_plan(fx,dict(spec,sell_face={key:f}))
            except ValueError as e:errors.append(key+' '+str(e))
        if sale['settlement_date']['date'] and sale['trade_date']['date']:
            if sale['settlement_date']['date']<sale['trade_date']['date']:
                errors.append(key+' 交收日早于交易日')
            if sale['customer_available_date']['date'] and sale['customer_available_date']['date']<sale['settlement_date']['date']:
                errors.append(key+' 资金可用日早于交收日，请核对到账安排')
        if not sale['customer_available_date']['date']:
            errors.append(key+' 资金可用日待核')
        if grade(o)=='U':
            errors.append(key+' 报价来源待核')
        if books:
            if key not in books:
                errors.append(key+' 缺少买方报价')
            else:
                cap=sum(cash_input(x[1],'买量') for x in books[key]['bids'])
                if actual[key]>cap:
                    errors.append(f'{key} 需{actual[key]}元，买方只接{cap}元')
    return errors

