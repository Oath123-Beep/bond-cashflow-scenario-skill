import copy,json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from input_review import review

class FinalReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c={c['id']:c['input'] for c in json.loads((ROOT/'examples/week4-final-cases.json').read_text(encoding='utf-8'))['cases']}
    def r(self,key):return review(copy.deepcopy(self.c[key]))
    def codes(self,r):return [i['code'] for i in r['issues']]
    def test_complete_record(self):
        r=self.r('matched_record');self.assertEqual(r['ledger_result']['closing_cash'],'4230.00');self.assertEqual(r['price_evidence'][0]['record_check'],'terms_consistent')
    def test_buy_cannot_support_sale(self):
        r=self.r('record_wrong_side');self.assertIn('execution_binding_mismatch',self.codes(r));self.assertIsNone(r['ledger_result']);self.assertEqual(r['partial_result']['status'],'unavailable')
    def test_trade_market_mismatch(self):self.assertIn('execution_binding_mismatch',self.codes(self.r('record_wrong_market')))
    def test_settlement_method_mismatch(self):self.assertIn('execution_binding_mismatch',self.codes(self.r('record_wrong_settlement_method')))
    def test_settlement_date_mismatch(self):self.assertIn('execution_binding_mismatch',self.codes(self.r('record_wrong_settlement_date')))
    def test_missing_record_direction(self):self.assertIn('execution_field_missing',self.codes(self.r('record_missing_side')))
    def test_blank_confirmation(self):
        p=copy.deepcopy(self.c['matched_record']);p['information']['sale_evidence']['sale-1']['trade_confirmation_id']='  ';self.assertIn('execution_record_mismatch',self.codes(review(p)))
    def test_scope_matching(self):self.assertEqual(self.r('scope_matches')['ledger_result']['closing_cash'],'4230.00')
    def test_other_bond(self):self.assertIn('source_scope_mismatch',self.codes(self.r('scope_wrong_bond_id')))
    def test_other_market(self):self.assertIn('source_scope_mismatch',self.codes(self.r('scope_wrong_market')))
    def test_other_account(self):self.assertIn('source_scope_mismatch',self.codes(self.r('scope_wrong_account_id')))
    def test_expired_scope(self):self.assertIn('source_effective_date',self.codes(self.r('scope_expired')))
    def test_future_scope(self):self.assertIn('source_effective_date',self.codes(self.r('scope_not_yet_effective')))
    def test_revision_blocks_old_input(self):self.assertIn('source_superseded',self.codes(self.r('revision_requires_adoption')))
    def test_future_revision_keeps_old_input(self):self.assertEqual(self.r('future_revision')['ledger_result']['closing_cash'],'4230.00')
    def test_revision_adopted(self):
        p=copy.deepcopy(self.c['revision_requires_adoption']);old,new=p['information']['evidence_registry'];new['bindings']=old['bindings'];old['bindings']=[];p['ledger_input']['sales'][0]['dirty_price_per_100']='99';p['information']['sale_evidence']['sale-1']['source_ref']='revised-price'
        self.assertEqual(review(p)['ledger_result']['closing_cash'],'4280.00')
    def test_revision_cycle_rejected(self):
        p=copy.deepcopy(self.c['revision_requires_adoption']);p['information']['evidence_registry'][0]['supersedes']='revised-price';self.assertIn('source_revision_invalid',self.codes(review(p)))
    def test_later_observation_does_not_rewrite_past(self):
        p=copy.deepcopy(self.c['revision_requires_adoption'])
        for r in p['information']['evidence_registry']:r['type']='public_document'
        p['information']['evidence_registry'][0]['obtained_date']='2026-10-20';p['information']['evidence_registry'][1]['obtained_date']='2026-11-20'
        self.assertNotIn('source_superseded',self.codes(review(p)))
    def test_zero_vs_missing_counts(self):
        self.assertEqual(self.r('zero_trades')['price_evidence'][0]['market_quality']['activity'],'no_recorded_trades')
        self.assertEqual(self.r('missing_trade_count')['price_evidence'][0]['market_quality']['activity'],'unknown')
    def test_inconsistent_observation(self):
        p=copy.deepcopy(self.c['zero_trades']);p['information']['sale_evidence']['sale-1']['market_observation']['traded_face']=100
        self.assertIn('market_observation_invalid',self.codes(review(p)))
    def test_quality_keeps_original_price_kind(self):
        r=self.r('zero_trades');self.assertEqual(r['price_evidence'][0]['kind'],'scenario');self.assertEqual(r['ledger_result']['closing_cash'],'4230.00')
    def test_metadata_survives_export(self):
        r=self.r('metadata_export');row=next(x for x in r['source_review']['records'] if x['id']=='wind-zero-trades')
        self.assertEqual(row['obtained_date'],'2026-11-04');self.assertEqual(row['observed_interval'],['2026-10-19','2026-10-30']);self.assertEqual(row['verification'],'inherited_week2_record');self.assertEqual(len(row['sha256']),64);self.assertTrue(row['publisher'])
    def test_conversion_is_reproducible(self):
        r=self.r('unit_conversion');b=next(x for x in r['source_review']['records'] if x['id']=='cash-unit')['bindings'][0]
        self.assertEqual(b['factor'],'100');self.assertEqual(b['converted_value'],'2500');self.assertEqual(b['target_unit'],'CNY')
    def test_conversion_requires_target_unit(self):
        p=copy.deepcopy(self.c['unit_conversion']);del p['information']['evidence_registry'][-1]['bindings'][0]['target_unit'];self.assertIn('source_binding_invalid',self.codes(review(p)))
    def test_conclusions_link_input_sources(self):
        r=self.r('scope_matches');row=r['conclusion_table'][0];self.assertIn('price-sale-1',row['source_ids']);self.assertTrue(row['depends_on']);self.assertEqual(row['status'],'covered_in_scenario')
    def test_unknown_available_day_in_open_items(self):
        p=copy.deepcopy(self.c['scope_matches']);p['ledger_input']['sales'][0]['customer_available_date']={'date':None,'status':'unknown','source':'待取得账户记录'};r=review(p)
        self.assertTrue(any(i['field'].endswith('customer_available_date') for i in r['conclusion_table'][0]['open_items']))
    def test_partial_and_return_separate(self):
        p=copy.deepcopy(self.c['scope_matches']);del p['ledger_input']['sales'][0]['dirty_price_per_100'];r=review(p)
        self.assertEqual(r['partial_result']['funding_by_due_date'][0]['resource_difference'],'-650.00');self.assertEqual(r['conclusion_table'][-1]['status'],'not_calculated')
    def test_extensions_do_not_mutate_inputs(self):
        p=copy.deepcopy(self.c['metadata_export']);old=copy.deepcopy(p);review(p);self.assertEqual(p,old)

if __name__=='__main__':unittest.main()
