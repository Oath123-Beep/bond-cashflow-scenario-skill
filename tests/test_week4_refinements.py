import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from input_review import review

class RefinedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c={c['id']:c['input'] for c in json.loads((ROOT/'examples/week4-enhanced-cases.json').read_text(encoding='utf-8'))['cases']}
    def r(self,name):return review(copy.deepcopy(self.c[name]))
    def codes(self,name):return [i['code'] for i in self.r(name)['issues']]
    def test_quote_binding_rejects_five_mismatches(self):
        for key in ('quote_wrong_bond','quote_wrong_price','quote_wrong_settlement','quote_wrong_market','quote_wrong_method'):
            with self.subTest(key=key):
                r=self.r(key);self.assertEqual(r['calculation_status'],'blocked');self.assertIn('quote_binding_mismatch',[i['code'] for i in r['issues']])
    def test_missing_quote_bond_rejected(self):self.assertIn('quote_binding_mismatch',self.codes('quote_missing_bond'))
    def test_consistent_quote_works(self):
        r=self.r('quote_complete');self.assertEqual(r['ledger_result']['closing_cash'],'4230.00');self.assertEqual(r['price_evidence'][0]['quote_check'],'terms_consistent')
    def test_shanghai_date_conversion(self):
        r=self.r('timezone_equivalence');self.assertEqual(r['calculation_status'],'computed_conditionally')
    def test_price_source_number_conflict(self):self.assertIn('source_value_conflict',self.codes('source_value_conflict'))
    def test_source_type_not_relabelled(self):self.assertIn('price_source_type_conflict',self.codes('source_type_relabel'))
    def test_source_ref_exists(self):self.assertIn('price_source_binding_missing',self.codes('source_ref_missing'))
    def test_blank_source_is_missing(self):self.assertIn('price_source_missing',self.codes('blank_source'))
    def test_bad_id_structured_issue(self):self.assertIn('invalid_identifier',self.codes('invalid_id'))
    def test_permission_aggregation(self):self.assertIn('permission_state_conflict',self.codes('permission_conflict'))
    def test_counterfactual_in_main_result(self):
        r=self.r('explicit_counterfactual');self.assertEqual(r['analysis_nature'],'counterfactual');self.assertEqual(r['execution_status'],'prohibited');self.assertEqual(r['ledger_result']['closing_cash'],'4230.00')
    def test_counterfactual_requires_specific_assumption(self):self.assertIn('counterfactual_assumption_missing',self.codes('counterfactual_missing'))
    def test_missing_price_keeps_partial_resources(self):
        r=self.r('partial_missing_price');self.assertIsNone(r['ledger_result']);p=r['partial_result'];row=p['funding_by_due_date'][0]
        self.assertEqual(row['opening_cash_plus_contractual_receipts'],'4350.00');self.assertEqual(row['resource_difference'],'-650.00');self.assertEqual(p['full_coverage'],'undetermined')
        self.assertIsNone(p['excluded_sales'][0]['net_proceeds']);self.assertEqual(p['holdings'][0]['sold_face'],'5000.00')
    def test_unknown_rights_not_known_cash(self):
        p=self.r('partial_rights_unknown')['partial_result'];self.assertEqual(p['funding_by_due_date'][0]['opening_cash_plus_contractual_receipts'],'2500.00')
        e=p['entitlements'][0];self.assertEqual(e['amount_min'],'1757.50');self.assertEqual(e['amount_max'],'1850.00');self.assertIsNone(e['amount'])
    def test_partial_order_branches(self):
        p=copy.deepcopy(self.c['partial_missing_price']);p['ledger_input']['same_day_order']='unknown'
        self.assertEqual(review(p)['partial_result']['status'],'partial_branches')
    def test_negative_face_does_not_produce_rights(self):
        p=copy.deepcopy(self.c['partial_missing_price']);p['ledger_input']['sales'][0]['face']='-1'
        self.assertEqual(review(p)['partial_result']['status'],'unavailable')
    def test_priority_arrival_above_cost(self):
        r=self.r('arrival_priority')['information_priorities'];arrival=next(i for i in r if i['field'].endswith('customer_available_date'));cost=next(i for i in r if i['field']=='/information/acquisition');self.assertLess(arrival['priority'],cost['priority'])
    def test_return_question_prioritizes_cost(self):
        p=copy.deepcopy(self.c['indexed_baseline']);p['information']['question']='holding_period_return'
        r=review(p);self.assertEqual(next(i for i in r['information_priorities'] if i['field']=='/information/acquisition')['priority'],1)
    def test_real_background_is_later_information(self):
        r=self.r('real_evidence_chain');self.assertEqual(r['ledger_result']['closing_cash'],'4230.00')
        self.assertEqual(next(x for x in r['source_review']['records'] if x['id']=='wind-zero-trades')['information_status'],'after_cutoff')
    def test_registry_duplicate_id(self):
        p=copy.deepcopy(self.c['indexed_baseline']);p['information']['evidence_registry']*=2;self.assertIn('registry_id',[i['code'] for i in review(p)['issues']])
    def test_background_not_promoted_to_input(self):
        p=copy.deepcopy(self.c['real_evidence_chain']);p['information']['evidence_registry'][-2]['bindings']=[{'path':'/ledger_input/initial_cash','method':'identity'}]
        self.assertIn('source_outside_information_set',[i['code'] for i in review(p)['issues']])
    def test_source_unit_conflict(self):
        p=copy.deepcopy(self.c['indexed_baseline']);p['information']['evidence_registry'][0]['unit']='USD/100_face';self.assertIn('price_source_unit_conflict',[i['code'] for i in review(p)['issues']])
    def test_nested_invalid_object_does_not_crash(self):
        p=copy.deepcopy(self.c['indexed_baseline']);p['ledger_input']['bonds'][0]['cashflows'][0]=None;self.assertEqual(review(p)['calculation_status'],'blocked')
    def test_input_unchanged(self):
        p=copy.deepcopy(self.c['partial_missing_price']);before=copy.deepcopy(p);review(p);self.assertEqual(p,before)
    def test_same_day_source_time_remains_unknown(self):
        p=copy.deepcopy(self.c['real_evidence_chain']);p['information']['information_cutoff']='2026-11-04T12:00:00+08:00'
        r=review(p);self.assertEqual(next(x for x in r['source_review']['records'] if x['id']=='wind-zero-trades')['information_status'],'same_day_time_unknown')
    def test_missing_initial_cash_keeps_partial_unavailable(self):
        p=copy.deepcopy(self.c['indexed_baseline']);p['ledger_input'].pop('initial_cash');self.assertEqual(review(p)['partial_result']['status'],'unavailable')
    def test_conflicting_core_source_blocks_partial_view(self):
        for path, raw in (('/ledger_input/initial_cash','2000'),
                          ('/ledger_input/bonds/0/cashflows/0/amount_per_100','2.00')):
            with self.subTest(path=path):
                p=copy.deepcopy(self.c['partial_missing_price'])
                p['information']['evidence_registry'].append({
                    'id':'core-conflict','publisher':'合成资料','locator':'本用例',
                    'field':'受控冲突值','raw_value':raw,'unit':'CNY','type':'scenario',
                    'bindings':[{'path':path,'method':'identity'}]})
                r=review(p);self.assertEqual(r['partial_result']['status'],'unavailable')
                self.assertIn('source_value_conflict',[i['code'] for i in r['partial_result']['input_issues']])
    def test_duplicate_identifiers_block_partial_view(self):
        p=copy.deepcopy(self.c['partial_missing_price'])
        p['ledger_input']['bonds'].append(copy.deepcopy(p['ledger_input']['bonds'][0]))
        self.assertEqual(review(p)['partial_result']['status'],'unavailable')

if __name__=='__main__':unittest.main()
