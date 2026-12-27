"""复核公告与日历，原观察日模型留作比较。"""
from market_calendar import TradingCalendar,current_calendar
from datetime import date
import json
from decimal import Decimal as D
from pathlib import Path
EX=Path(__file__).resolve().parents[1]/'examples'
NOTICE='https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-12-03/244356_20261203_MENN.pdf'
def review():
    with current_calendar():
        cal=TradingCalendar()
        record=cal.shift('2026-12-11',-1)['date']
        if record!='2026-12-10':raise ValueError('二期登记日与公告不符')
        newday=cal.shift('2027-12-11',1,True)['date']
        return {'source':NOTICE,'published':'2026-12-03','record':record,'interest_day':'2026-12-11',
                'per_1000_before_tax':'18.50','customer_time':'待核实',
                'calendar':cal.data['source'],'next_payment_derived':newday,
                'next_record_derived':cal.shift(newday,-1)['date'],'next_2028':cal.check('2028-07-31')['state']}
def book():
    data=json.loads((EX/'week8-portfolio.json').read_text(encoding='utf8'))
    data['base']['case_note']='2026年10月27日收盘建仓情景。二期首次登记与2027年交易日事后核对，成交和客户可用时间均为模拟。'
    record=review()
    for b in data['base']['bonds']:
        for r in b['cashflows']:
            if r['kind']!='coupon':continue
            if b['id'].endswith('244356.SH') and r['date']=='2026-12-11':
                if D(r['amount_per_100'])*10!=D(record['per_1000_before_tax']):raise ValueError('票息和公告不符')
                r.pop('record_rule',None)
                r.pop('record_rule_source',None)
                r['record_date']=dict(date=record['record'],status='verified',source=NOTICE)
            if r['date'].startswith('2027'):
                with current_calendar():
                    cal=TradingCalendar()
                    nominal='2027-12-11' if b['id'].endswith('244356.SH') else '2027-07-30'
                    expected=cal.shift(nominal,1,True)['date']
                    if r['date']!=expected:raise ValueError('支付日和更新日历不一致')
                    r['record_date']=cal.shift(expected,-1)
    return data
if __name__=='__main__':
    print(json.dumps(review(),ensure_ascii=False,indent=2))
