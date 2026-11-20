import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from input_review import review

class Week4Tests(unittest.TestCase):
    def setUp(self):
        self.p=json.loads((ROOT/'examples/week4-input.json').read_text(encoding='utf-8'))
        self.cases={c['id']:c['input'] for c in json.loads((ROOT/'examples/week4-cases.json').read_text(encoding='utf-8'))['cases']}
    def codes(self,p): return [x['code'] for x in review(p)['issues']]
    def test_missing_cost_does_not_block_future_cash(self):
        r=review(self.p); self.assertEqual(r['ledger_result']['closing_cash'],'4230.00')
        self.assertEqual(r['ledger_result']['total_uncovered_when_due'],'0.00')
    def test_cost_does_not_change_future_cash(self):
        a,b=review(self.p),review(self.cases['cost_supplied'])
        self.assertEqual(a['ledger_result'],b['ledger_result']); self.assertEqual(b['conclusions']['holding_period_return'],'not_calculated')
    def test_review_does_not_mutate_input(self):
        before=copy.deepcopy(self.p); review(self.p); self.assertEqual(self.p,before)
    def test_required_price(self): self.assertEqual(review(self.cases['missing_price'])['calculation_status'],'blocked')
    def test_required_fee(self): self.assertEqual(review(self.cases['missing_fee'])['calculation_status'],'blocked')
    def test_initial_cash_not_imputed(self): self.assertIsNone(review(self.cases['missing_initial_cash'])['ledger_result'])
    def test_zero_fee_explicit(self):
        self.p['ledger_input']['sales'][0]['fee']='0.00'; self.assertEqual(review(self.p)['ledger_result']['closing_cash'],'4250.00')
    def test_historical_background_not_input(self): self.assertIn('price_not_authorized_for_calculation',self.codes(self.cases['history_background']))
    def test_historical_explicit_scenario_keeps_type(self):
        r=review(self.cases['history_explicit_scenario']); self.assertIsNotNone(r['ledger_result'])
        self.assertEqual(r['price_evidence'][0]['kind'],'historical_close')
    def test_future_data_excluded(self): self.assertIn('outside_information_set',self.codes(self.cases['future_information']))
    def test_clean_not_dirty(self): self.assertIn('price_basis_unconfirmed',self.codes(self.cases['clean_basis']))
    def test_unknown_arrival_is_not_zero_gap(self):
        r=review(self.cases['unknown_cash_date'])['ledger_result']
        self.assertEqual(r['coverage_status'],'indeterminate'); self.assertEqual(r['total_uncovered_when_due'],'650.00')
    def test_prohibition_is_retained(self): self.assertIn('sale_prohibited',self.codes(self.cases['prohibited_sale']))
    def test_quote_is_not_execution(self):
        r=review(self.cases['quote_terms_consistent']); self.assertEqual(r['price_evidence'][0]['quote_check'],'terms_consistent')
        self.assertEqual(r['conclusions']['actual_execution'],'not_established_by_this_review')
    def test_expiry(self): self.assertIn('quote_terms_not_met',self.codes(self.cases['quote_expired']))
    def test_quote_insufficient_size(self):
        p=copy.deepcopy(self.cases['quote_terms_consistent']); p['information']['sale_evidence']['sale-1']['quoted_face']='4999'; self.assertIn('quote_terms_not_met',self.codes(p))
    def test_ask_is_not_bid(self):
        p=copy.deepcopy(self.cases['quote_terms_consistent']); p['information']['sale_evidence']['sale-1']['side']='ask'; self.assertIn('quote_terms_not_met',self.codes(p))
    def test_quote_record_request_blocked(self):
        p=copy.deepcopy(self.cases['quote_terms_consistent']); p['information']['sale_evidence']['sale-1']['use']='record_input'; self.assertIsNone(review(p)['ledger_result'])
    def test_no_sales_no_quote_needed(self): self.assertEqual(review(self.cases['no_sales'])['ledger_result']['closing_cash'],'0.00')
    def test_source_required(self):
        self.p['information']['sale_evidence']['sale-1'].pop('source'); self.assertIn('price_source_missing',self.codes(self.p))
    def test_unknown_permission_not_allowed(self): self.assertEqual(review(self.p)['price_evidence'][0]['sale_permission'],'unknown')
    def test_invalid_permission(self):
        self.p['information']['sale_evidence']['sale-1']['sale_permission']['status']='yes'; self.assertIsNone(review(self.p)['ledger_result'])
    def test_permission_source_required(self):
        self.p['information']['sale_evidence']['sale-1']['sale_permission']['status']='allowed'; self.assertIn('permission_source_missing',self.codes(self.p))
    def test_extra_evidence_blocked(self):
        self.p['information']['sale_evidence']['wrong']={}; self.assertIn('orphan_evidence',self.codes(self.p))
    def test_schema_error(self):
        self.p['review_version']=99
        with self.assertRaises(ValueError): review(self.p)
    def test_missing_requirement_list(self):
        self.p['ledger_input'].pop('requirements'); self.assertIsNone(review(self.p)['ledger_result'])
    def test_historical_no_timezone(self):
        p=copy.deepcopy(self.cases['history_explicit_scenario']); p['information']['sale_evidence']['sale-1']['observed_at']='2026-10-20T15:00:00'; self.assertIn('evidence_time_invalid',self.codes(p))
    def test_scenario_reason_required(self):
        self.p['information']['sale_evidence']['sale-1'].pop('assumption'); self.assertIsNone(review(self.p)['ledger_result'])
    def test_partial_execution_mismatch(self):
        e=self.p['information']['sale_evidence']['sale-1']; e.update(kind='executed_trade',use='record_input',source='合成成交回报',observed_at='2026-10-20T15:00:00+08:00',obtained_at='2026-10-21T09:00:00+08:00')
        self.assertIn('execution_record_mismatch',self.codes(self.p))
    def test_matched_record_still_requires_external_authentication(self):
        p=copy.deepcopy(self.cases['quote_terms_consistent'])
        p['ledger_input']['sales'][0]['trade_date']['status']='verified'
        e=p['information']['sale_evidence']['sale-1']
        e.update(kind='executed_trade',use='record_input',trade_confirmation_id='SYNTHETIC-1',
                 bond_id=p['ledger_input']['sales'][0]['bond_id'],trade_date='2026-12-11',face='5000.00',price_per_100='98')
        p['ledger_input']['sales'][0].update(market='SSE',settlement_method='synthetic_bilateral')
        e.update(side='sell',market='SSE',settlement_method='synthetic_bilateral',settlement_date=p['ledger_input']['sales'][0]['settlement_date']['date'])
        r=review(p); self.assertIsNotNone(r['ledger_result'])
        self.assertEqual(r['conclusions']['actual_execution'],'not_established_by_this_review')
    def test_incomplete_cost_does_not_block_cash(self):
        self.p['information']['acquisition']={'total_cost':'NaN'}
        self.assertIn('cost_record_incomplete',self.codes(self.p)); self.assertIsNotNone(review(self.p)['ledger_result'])
    def test_blocked_cli_has_nonzero_exit(self):
        import subprocess, tempfile
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'input.json'; p.write_text(json.dumps(self.cases['missing_price']),encoding='utf-8')
            result=subprocess.run([sys.executable,'-X','utf8',str(ROOT/'scripts/input_review.py'),str(p)],capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(result.returncode,3); self.assertEqual(json.loads(result.stdout)['calculation_status'],'blocked')

if __name__=='__main__': unittest.main()
