import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from decision import *
from request_cash import respond
class TestDecision(unittest.TestCase):
    def test_rank(self):
        r=demo()
        self.assertEqual(len(r['plans']),5)
        self.assertEqual(r['plans'][0]['buffer'],'0.00')
        self.assertEqual(r['paths']['两档报价'][1]['buffer'],'19.20')
        self.assertEqual(r['paths']['原全价'][1]['buffer'],'15.20')
        self.assertEqual(r['paths']['费用4.80元'][1]['buffer'],'0.00')
        self.assertEqual(len(r['shocks_by_bond_1_and_2_bp']),10)
    def test_terms(self):
        d=book()['base']['bonds']
        c=d[0]['cashflows'][0]
        self.assertEqual(c['record_date']['status'],'verified')
        self.assertEqual(c['customer_available_date']['status'],'scenario')
        self.assertEqual(d[1]['cashflows'][0]['record_date']['date'],'2027-07-29')
    def test_case(self):
        z=respond('明年2月26号要用5000块',book(),'2026-10-27',True,read(EX/'market-cost.json'))
        self.assertIn('19.20',z['summary'][1])
    def test_confirm(self):
        z=respond('每笔费用5元',book(),None,False,read(EX/'market-cost.json'))
        self.assertIn('cost_policy',z['assumptions'])
        self.assertNotIn('result',z)
    def test_enumerate(self):
        z=respond('合计卖出4000元',book(),None,True,read(EX/'market-cost.json'))
        self.assertEqual(len(z['result']['plans']),5)

