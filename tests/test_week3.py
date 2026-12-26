import copy
import json
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from bond_cashflow import ledger
from compare_scenarios import compare
from market_calendar import TradingCalendar
from entitlement_ledger import RedemptionBoundaryError
from compare_redemption import compare_cases

def load(name):
    return json.loads((ROOT/'examples'/name).read_text(encoding='utf-8'))
def base():
    return load('week3-base.json')
def case(i=1):
    bundle=load('week3-timing-comparison.json')
    b=bundle['base']; s=bundle['scenarios'][i]
    b['sales']=s['sales'];b.update(s.get('settings',{}))
    return b
def right_case(i):
    bundle=load('week3-entitlement-comparison.json')
    b=bundle['base'];b['sales']=bundle['scenarios'][i]['sales']
    return b

class Week3Tests(unittest.TestCase):
    def test_record_date_before_on_after_and_principal(self):
        for i,expected in enumerate(['1757.50','1757.50','1850.00','1850.00']):
            with self.subTest(i=i):
                r=ledger(right_case(i))
                self.assertEqual(r['entitlements'][0]['amount'],expected)
                self.assertEqual(r['entitlements'][-1]['amount'],'95000.00')
                self.assertEqual(r['holdings'][0]['remaining_committed_face'],'95000.00')

    def test_locked_coupon_not_lost_when_sold_before_payment(self):
        b=right_case(2);r=ledger(b)
        self.assertEqual(r['entitlements'][0]['eligible_face'],'100000.00')
        self.assertEqual(r['entitlements'][1]['eligible_face'],'95000.00')

    def test_unknown_registration_order_not_given_false_cash_credit(self):
        r=ledger(right_case(4));e=r['entitlements'][0]
        self.assertIsNone(e['amount']);self.assertEqual(e['amount_min'],'1757.50')
        self.assertEqual(e['amount_max'],'1850.00');self.assertEqual(r['status'],'incomplete')
        self.assertFalse(any(D(x['contractual_cashflow']) for x in r['rows']))

    def test_multiple_sales_conserve_remaining_face(self):
        b=right_case(0);s=copy.deepcopy(b['sales'][0]);s['id']='sale-2';s['face']='12000'
        b['sales'].append(s);r=ledger(b)
        self.assertEqual(r['holdings'][0]['remaining_committed_face'],'83000.00')
        self.assertEqual(r['entitlements'][0]['amount'],'1535.50')

    def test_multiple_sales_cannot_oversell(self):
        b=right_case(0);s=copy.deepcopy(b['sales'][0]);s['id']='sale-2';s['face']='96000'
        b['sales'].append(s)
        with self.assertRaises(ValueError): ledger(b)

    def test_timing_reproduces_week2_and_adds_backfill(self):
        for i,gap,cash,owed in [(0,'3650.00','0.00','3650.00'),(1,'0.00','1230.00','0.00'),
                              (2,'3650.00','4880.00','3650.00'),(3,'3650.00','1230.00','0.00')]:
            with self.subTest(i=i):
                r=ledger(case(i))
                self.assertEqual((r['total_uncovered_when_due'],r['closing_cash'],r['outstanding_arrears']),(gap,cash,owed))

    def test_same_day_unknown_returns_branches_without_probability(self):
        r=ledger(case(4));a=r['branches']['receipts_first'];b=r['branches']['requirements_first']
        self.assertEqual(a['total_uncovered_when_due'],'0.00')
        self.assertEqual(b['total_uncovered_when_due'],'3650.00')
        self.assertEqual(a['closing_cash'],b['closing_cash'])
        self.assertEqual(b['outstanding_arrears'],'0.00')
        self.assertTrue(b['obligations'][1]['same_day_late_payment'])

    def test_unknown_customer_availability_is_not_settlement(self):
        r=ledger(case(5));self.assertEqual(r['status'],'incomplete')
        self.assertEqual(r['coverage_status'],'indeterminate')
        self.assertEqual(r['closing_cash'],'0.00')
        self.assertEqual(r['pending_receipts'][0]['amount'],'4880.00')

    def test_money_available_after_horizon_is_not_discarded(self):
        b=case(1);b['sales'][0]['customer_available_date']['date']='2027-03-02';r=ledger(b)
        self.assertEqual(r['total_uncovered_when_due'],'3650.00')
        self.assertEqual(r['pending_receipts'][0]['reason'],'outside_horizon')

    def test_cash_and_obligation_conservation_each_row(self):
        for i in (1,2,3):
            r=ledger(case(i));paid=D('0')
            for x in r['rows']:
                self.assertEqual(D(x['opening_cash'])+D(x['sale_proceeds'])+D(x['contractual_cashflow']),D(x['total_paid'])+D(x['closing_cash']))
                paid+=D(x['total_paid'])
            self.assertEqual(paid+D(r['outstanding_arrears']),D('8000'))

    def test_oldest_first_before_new_needs(self):
        b=case(3);b['requirements'].append({'id':'need-3','date':'2027-03-01','amount':'2000'})
        r=ledger(b);self.assertEqual(r['obligations'][1]['paid_late'],'3650.00')
        self.assertEqual(r['obligations'][2]['paid_on_time'],'1230.00')
        self.assertEqual(r['obligations'][2]['outstanding'],'770.00')
        self.assertEqual(r['total_uncovered_when_due'],'4420.00')

    def test_backfill_duration_is_calendar_days_not_trading_days(self):
        r=ledger(case(3));self.assertEqual(r['obligations'][1]['shortfall_duration_calendar_days'],3)
        self.assertFalse(r['obligations'][1]['duration_censored_at_horizon'])
        self.assertTrue(ledger(case(2))['obligations'][1]['duration_censored_at_horizon'])

    def test_auto_derived_record_date(self):
        r=ledger(base());self.assertEqual(r['entitlements'][0]['record_date']['date'],'2026-12-10')
        self.assertEqual(r['entitlements'][0]['record_date']['status'],'derived')

    def test_calendar_official_holiday_and_weekend_makeup_workday(self):
        c=TradingCalendar()
        for d in ('2026-10-01','2026-10-07','2026-10-10','2026-02-28','2026-09-20'):
            self.assertEqual(c.check(d)['state'],'closed')
        self.assertEqual(c.shift('2026-10-01',1,True)['date'],'2026-10-08')
        self.assertEqual(c.shift('2026-10-08',-1)['date'],'2026-09-30')

    def test_uncovered_year_and_cross_year_shift_remain_unknown(self):
        from market_calendar import DATA
        c=TradingCalendar(DATA)
        for d in ('2027-02-26','2027-02-27','2028-12-11'):
            self.assertEqual(c.check(d)['state'],'unknown')
        self.assertIsNone(c.shift('2026-12-31',1)['date'])
        self.assertIsNone(c.shift('2026-01-01',-1)['date'])

    from market_calendar import historical_calendar
    @historical_calendar()
    def test_unknown_automatic_record_date_remains_uncredited(self):
        b=base();b['analysis_through']='2027-12-13';f=b['bonds'][0]['cashflows'][1]
        del f['record_date'];f['record_rule']='previous_trading_day';f['record_rule_source']='issuer rule'
        r=ledger(b);self.assertEqual(r['entitlements'][1]['status'],'unknown')
        self.assertEqual(r['coverage_status'],'indeterminate')

    def test_known_closed_trade_is_rejected(self):
        b=right_case(0);b['sales'][0]['trade_date']['date']='2026-12-06'
        with self.assertRaises(ValueError): ledger(b)

    def test_subcent_cash_rejected_in_both_engines(self):
        for filename in ('week3-base.json','real-bond-scenario.json'):
            b=load(filename);b['initial_cash']='0.004'
            with self.assertRaises(ValueError): ledger(b)

    def test_derived_subcent_receipts_round_before_cash_use(self):
        b=right_case(0);b['initial_cash']='0.00';b['bonds'][0]['face_held']='1.00'
        b['sales'][0].update(face='0.01',dirty_price_per_100='50',fee='0.00')
        b['requirements']=[{'id':'p','date':'2026-12-15','amount':'0.03'}]
        r=ledger(b);self.assertEqual(r['sale_details'][0]['net_proceeds'],'0.01')
        self.assertEqual(r['entitlements'][0]['amount'],'0.02')
        self.assertEqual(r['total_uncovered_when_due'],'0.00')
        self.assertIsNone(r['first_uncovered_date'])

    def test_dirty_and_accrued_double_count_rejected(self):
        b=case(1);b['sales'][0]['accrued_interest_per_100']='1'
        with self.assertRaises(ValueError): ledger(b)

    def test_dates_and_duplicate_ids_rejected(self):
        b=case(1);b['sales'][0]['customer_available_date']['date']='2027-02-24'
        with self.assertRaises(ValueError): ledger(b)
        b=case(1);b['sales'].append(copy.deepcopy(b['sales'][0]))
        with self.assertRaises(ValueError): ledger(b)

    def test_unknown_date_cannot_carry_false_value(self):
        b=case(1);b['sales'][0]['customer_available_date']['status']='unknown'
        with self.assertRaises(ValueError): ledger(b)

    def test_missing_evidence_is_rejected(self):
        b=case(1);b['sales'][0]['ownership_transfer_date']['source']=''
        with self.assertRaises(ValueError): ledger(b)

    def test_snapshot_needed_when_registration_precedes_asof(self):
        b=right_case(3);b['as_of']='2026-12-11'
        # Same-day coupon is already in opening cash, so use next-day payment instead.
        f=b['bonds'][0]['cashflows'][0];f['date']='2026-12-14'
        del f['record_rule'];del f['record_rule_source']
        f['record_date']={'date':'2026-12-10','status':'scenario','source':'test'}
        f['customer_available_date']['date']='2026-12-14'
        with self.assertRaises(ValueError): ledger(b)
        f['registered_face_snapshot']='100000';f['snapshot_source']='opening registered position assumption'
        self.assertEqual(ledger(b)['entitlements'][0]['amount'],'1850.00')

    def test_unknown_transfer_does_not_invent_rights(self):
        b=right_case(0);b['sales'][0]['ownership_transfer_date']={'date':None,'status':'unknown','source':'unknown'}
        r=ledger(b);self.assertIsNone(r['entitlements'][0]['amount'])
        self.assertIsNone(r['holdings'][0]['registered_face_at_horizon_close'])

    def test_compare_does_not_mutate_and_only_allowed_settings(self):
        b=load('week3-timing-comparison.json');old=copy.deepcopy(b)
        r=compare(b);self.assertEqual(b,old);self.assertEqual(len(r['scenarios']),6)
        b['scenarios'][0]['settings']={'initial_cash':'999999'}
        with self.assertRaises(ValueError): compare(b)

    def test_repeat_run_no_double_payment(self):
        b=case(3);r=ledger(b);self.assertEqual(r,ledger(b))
        self.assertEqual(r['total_paid'],'8000.00')

    def test_later_trade_with_unknown_transfer_cannot_erase_locked_coupon(self):
        b=case(1);b['sales'][0]['ownership_transfer_date']={'date':None,'status':'unknown','source':'unknown'}
        self.assertEqual(ledger(b)['entitlements'][0]['amount'],'1850.00')

    def test_full_sale_before_record_has_no_future_coupon_or_principal(self):
        b=right_case(0);b['sales'][0]['face']='100000'
        r=ledger(b)
        self.assertTrue(all(e['amount']=='0.00' for e in r['entitlements']))
        self.assertEqual(r['holdings'][0]['remaining_committed_face'],'0.00')

    def test_sale_after_principal_lock_rejected(self):
        b=case(1);b['analysis_through']='2028-12-11'
        for name in ['trade_date','settlement_date','ownership_transfer_date','customer_available_date']:
            b['sales'][0][name]['date']='2028-12-09'
        with self.assertRaises(RedemptionBoundaryError) as cm: ledger(b)
        self.assertEqual(cm.exception.code, 'after_last_trading_date')
        for name in ['trade_date','settlement_date','ownership_transfer_date','customer_available_date']:
            b['sales'][0][name]['date']='2028-12-11'
        with self.assertRaises(RedemptionBoundaryError) as cm: ledger(b)
        self.assertEqual(cm.exception.code, 'after_last_trading_date')

    def test_final_registration_before_and_same_day(self):
        cases=load('week3-redemption-cases.json')['cases']
        for c in cases[:2]:
            r=ledger(c['input'])
            self.assertEqual([e['amount'] for e in r['entitlements']],['1757.50','95000.00'])
            self.assertEqual(r['total_receipts'],'101637.50')
            window=r['redemption_windows'][0]
            self.assertEqual(window['last_trading_date']['date'],'2028-12-08')
            self.assertEqual(window['last_trading_date']['status'],'scenario')

    def test_principal_transfer_review_distinct_from_closed_trading_window(self):
        r=compare_cases(load('week3-redemption-cases.json'))['cases']
        self.assertEqual(r[2]['outcome'],'ineligible_trade')
        self.assertEqual(r[3]['outcome'],'needs_transfer_review')
        self.assertNotIn('result',r[2])
        self.assertNotIn('result',r[3])

    def test_unknown_final_transfer_order_retains_principal_range(self):
        x=load('week3-redemption-cases.json')['cases'][4]['input']
        r=ledger(x);p=r['entitlements'][-1]
        self.assertIsNone(p['amount'])
        self.assertEqual((p['amount_min'],p['amount_max']),('95000.00','100000.00'))
        self.assertEqual(r['total_receipts'],'4880.00')
        self.assertEqual(r['coverage_status'],'indeterminate')

    def test_locked_principal_snapshot_and_final_coupon_paid_once(self):
        x=load('week3-redemption-cases.json')['cases'][5]['input']
        r=ledger(x)
        self.assertEqual([e['amount'] for e in r['entitlements']],['1850.00','100000.00'])
        self.assertEqual((r['total_receipts'],r['total_paid'],r['closing_cash']),('101850.00','100000.00','1850.00'))
        self.assertEqual(r['total_uncovered_when_due'],'0.00')
        self.assertEqual(len([p for row in r['rows'] for p in row['receipt_details'] if p['kind']=='principal']),1)

    def test_delayed_locked_principal_changes_cash_timing_not_entitlement(self):
        x=load('week3-redemption-cases.json')['cases'][6]['input']
        r=ledger(x)
        self.assertEqual(r['entitlements'][-1]['amount'],'100000.00')
        self.assertEqual((r['total_uncovered_when_due'],r['outstanding_arrears'],r['closing_cash']),('100000.00','0.00','1850.00'))
        self.assertEqual(r['obligations'][0]['shortfall_duration_calendar_days'],1)

    def test_unknown_locked_principal_availability_retains_pending_receipt(self):
        r=ledger(load('week3-redemption-cases.json')['cases'][7]['input'])
        self.assertEqual(r['entitlements'][-1]['amount'],'100000.00')
        self.assertEqual(r['total_receipts'],'0.00')
        self.assertEqual(r['coverage_status'],'indeterminate')
        for bound in ('amount_min','amount_max'):
            self.assertEqual(sum(D(x[bound]) for x in r['pending_receipts']),D('101850.00'))

    def test_sse_rule_requires_explicit_selection_and_evidence(self):
        b=load('week3-redemption-cases.json')['cases'][2]['input']
        del b['bonds'][0]['redemption_trading_rule']
        with self.assertRaises(RedemptionBoundaryError) as cm: ledger(b)
        self.assertEqual(cm.exception.code,'principal_transfer_review_required')
        b['bonds'][0]['redemption_trading_rule']={'kind':'sse_bullet_last_trade_on_record','source':''}
        with self.assertRaisesRegex(ValueError,'source is required'): ledger(b)

    def test_redemption_comparison_does_not_hide_unrelated_input_errors(self):
        x=load('week3-redemption-cases.json');x['cases'][0]['input']['initial_cash']='0.004'
        with self.assertRaisesRegex(ValueError,'exact cents'): compare_cases(x)

    def test_partial_backfill_does_not_repeat_paid_debt(self):
        b=case(3);b['sales'][0]['face']='2000'
        r=ledger(b);self.assertEqual(r['obligations'][1]['paid_late'],'1940.00')
        self.assertEqual(r['obligations'][1]['outstanding'],'1710.00')
        self.assertEqual(r['closing_cash'],'0.00')

    def test_principal_once_and_not_before_horizon(self):
        b=right_case(0);b['analysis_through']='2028-12-11'
        r=ledger(b)
        ps=[x for row in r['rows'] for x in row['receipt_details'] if x['kind']=='principal']
        self.assertEqual(len(ps),1);self.assertEqual(ps[0]['amount'],'95000.00')
        early=ledger(right_case(0))
        self.assertFalse(any(x['kind']=='principal' for row in early['rows'] for x in row['receipt_details']))

if __name__=='__main__': unittest.main()
