import sys,json,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'scripts'))
from market_calendar import historical_calendar,TradingCalendar
from portfolio_compare import make_scenario,check_offers
from entitlement_ledger import SettlementReview,ledger_v3
class Closing(unittest.TestCase):
    def setUp(self):
        self.fx=json.loads((root/'examples/week8-portfolio.json').read_text(encoding='utf-8-sig'))
        self.spec=self.fx['plans'][0]
        self.o=self.fx['offers'][next(iter(self.spec['sell_face']))]
    def run_one(self):
        sell=make_scenario(self.spec,self.fx,check_offers(self.fx))
        return ledger_v3(dict(self.fx['base'],sales=sell['sales']))
    def test_scope(self):
        self.assertEqual(TradingCalendar().check('2027-02-10')['state'],'closed')
        with historical_calendar():
            self.assertEqual(TradingCalendar().check('2027-02-10')['state'],'unknown')
        self.assertEqual(TradingCalendar().check('2027-02-10')['state'],'closed')
        self.assertEqual(TradingCalendar().check('2028-07-31')['state'],'unknown')
    def test_settle(self):
        self.o['sale']['settlement_date']['date']='2027-02-27'
        self.o['sale']['customer_available_date']['date']='2027-03-01'
        with self.assertRaises(SettlementReview):self.run_one()
    def test_delay(self):
        self.o['sale']['customer_available_date']['date']='2027-03-01'
        p=self.run_one()['settlement_review'][0]
        self.assertEqual((p['settlement_date'],p['available_date']),('2027-02-26','2027-03-01'))
    def test_route(self):
        self.o['route']='匹配'
        with self.assertRaisesRegex(ValueError,'匹配'):self.run_one()
