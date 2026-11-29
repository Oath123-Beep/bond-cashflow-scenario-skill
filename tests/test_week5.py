import json
import sys
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from week5_stress import analyze, priced_ledger, cash_summary


class SaleStressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.input = json.loads((ROOT/'examples/week5-input.json').read_text('utf-8'))
        cls.out = analyze(cls.input)
        cls.grid = {(int(r['shock_bp']), int(r['haircut_pct'])): r for r in cls.out['grid']}

    def test_baseline(self):
        row = self.grid[0,0]
        self.assertEqual((row['net_sale'],row['due_cash'],row['due_gap']),('4880.00','1230.00','0.00'))

    def test_independent_cashflows_and_price(self):
        def pv(y):
            return 1.85/(1+y)**(290/365) + 101.85/(1+y)**(654/365)
        row = self.grid[25,0]
        self.assertAlmostEqual(float(row['base_pv']),pv(.02),places=8)
        self.assertAlmostEqual(float(row['sale_price']),98*pv(.0225)/pv(.02),places=8)
        self.assertEqual(row['net_sale'],'4858.77')

    def test_coupon_rights(self):
        self.assertEqual([(r['kind'],r['days']) for r in self.out['flows']],
                         [('coupon',290),('coupon',654),('principal',654)])

    def test_price_monotonic_and_no_matrix_shortfall(self):
        self.assertEqual(len(self.grid),20)
        self.assertTrue(all(r['due_gap']=='0.00' for r in self.grid.values()))
        for h in (0,1,3,5):
            v = [Decimal(self.grid[b,h]['sale_price']) for b in (-50,-25,0,25,50)]
            self.assertEqual(v,sorted(set(v),reverse=True))
        for b in (-50,-25,0,25,50):
            v = [Decimal(self.grid[b,h]['sale_price']) for h in (0,1,3,5)]
            self.assertEqual(v,sorted(set(v),reverse=True))

    def test_combination_and_fee(self):
        self.assertEqual(self.grid[0,1]['net_change'],'-49.00')
        self.assertEqual(self.grid[25,1]['net_change'],'-70.02')
        self.assertEqual(self.grid[50,5]['due_cash'],'944.80')

    def test_late_and_low_price(self):
        self.assertEqual(self.out['historical_stress']['due_gap'],'170.00')
        row = self.out['late']
        self.assertEqual((row['net_sale'],row['due_gap'],row['closing_cash'],row['arrears']),
                         ('4880.00','3650.00','4880.00','3650.00'))

    def test_break_even_price_on_receipt_date(self):
        p = self.input['review_input']
        for price, gap in [('73.40','0.00'),('73.39','0.50')]:
            out = priced_ledger(p,Decimal(price),'手算付款边界')
            self.assertEqual(cash_summary(out,self.out['payment_date'],'sale-1')['due_gap'],gap)

    def test_retrospective_reference(self):
        market = self.out['retrospective']
        self.assertEqual(market['benchmark_pct'],'1.211240')
        self.assertEqual(market['result']['base_yield_pct'],'2.011240')
        self.assertGreater(market['source']['retrieved_date'],self.out['information_cutoff'][:10])
        for field, value in [('unit','bp'),('url',''),('retrieved_date','2026-10-01')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                cfg = deepcopy(self.input)
                cfg['retrospective_curve'][field]=value
                analyze(cfg)

    def test_missing_curve_keeps_primary_results(self):
        p = deepcopy(self.input)
        del p['retrospective_curve']
        out = analyze(p)
        self.assertEqual(out['grid'],self.out['grid'])
        self.assertIn('待补充',out['retrospective']['status'])

    def test_anchor_mismatch_blocks_repricing(self):
        p = deepcopy(self.input)
        p['review_input']['ledger_input']['sales'][0]['dirty_price_per_100'] = '97'
        with self.assertRaises(ValueError):
            analyze(p)

    def test_invalid_axis_late_date_and_haircut(self):
        for k,v in [('shocks_bp',[0,0]),('shocks_bp',[25]),('haircuts_pct',[0,100]),('late_date','2027-02-26')]:
            with self.subTest(k=k,v=v), self.assertRaises(ValueError):
                p = deepcopy(self.input)
                p['model'][k]=v
                analyze(p)

