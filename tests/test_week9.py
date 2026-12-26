"""Reproduce the four input and timing cases found in the week-eight review."""
import csv,io,json,sys,unittest
from pathlib import Path
from copy import deepcopy
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from verify_continuation import simulate, load, EX, SAVED, tables
from portfolio_compare import analyze
from market_calendar import TradingCalendar

class Audit(unittest.TestCase):
    def setUp(self):
        self.p=load(EX/'week8-portfolio.json')
        self.cfg=load(EX/'week8-alm-config.json')
    def runone(self,**conf):
        return simulate(self.p,{**self.cfg,'cases':[dict(id='probe',label='复核',**conf)]})
    def multi(self):
        s=self.runone()
        return list(csv.reader(io.StringIO(tables(s,load(SAVED/'week9-gk25ddh2-quantlib.json'))['alm-overview.csv'])))[1]
    def test_aggregate(self):
        self.p=load(EX/'week8-three-bonds.json')
        row=self.multi()
        self.assertEqual(row[2:6],['4000.00','4000.00','3920.00','2027-02-26'])
        plan=self.p['plans'][0]
        plan['sell_face']=dict(reversed(list(plan['sell_face'].items())))
        self.assertEqual(self.multi(),row)
    def test_dates(self):
        self.p=load(EX/'week8-three-bonds.json')
        self.p['offers']['SIM-3']['sale']['customer_available_date']['date']='2027-03-01'
        self.assertEqual(self.multi()[5],'2027-02-26 / 2027-03-01')
        self.assertEqual(self.runone()['scenarios'][0]['plans'][0]['obligations'][1]['shortfall_when_due'],'1710.00')
    def test_key(self):
        with self.assertRaisesRegex(ValueError,'fill_face'):self.runone(fill_face='0')
        self.assertEqual(self.runone(filled_face='0')['scenarios'][0]['plans'][0]['orders'][0]['net'],'0.00')
    def test_sequence(self):
        self.p['base']['same_day_order']='requirements_first'
        self.assertEqual(self.runone()['scenarios'][0]['plans'][0]['sum_due_gaps'],'3650.00')
        self.assertEqual(self.runone(same_day_order='receipts_first')['scenarios'][0]['plans'][0]['sum_due_gaps'],'0.00')
    def test_registration(self):
        sale=self.p['offers']['GK25DDH1-243450.SH']['sale']
        for k in ['trade_date','settlement_date','ownership_transfer_date','customer_available_date']:
            sale[k]['date']='2027-07-28' if k=='trade_date' else '2027-07-29'
        for phase,coupon,net in [('before_close','864.80','3704.93'),('after_close','940.00','3704.59')]:
            sale['transfer_timing']=phase
            plan=self.runone(shock_bp=50,haircut_pct=5)['scenarios'][0]['plans'][1]
            right=next(r for r in plan['rights'] if r['bond_id']==sale['bond_id'] and r['cashflow_id']=='coupon-2027')
            self.assertEqual((right['amount'],plan['orders'][0]['net']),(coupon,net))
        sale['transfer_timing']='unknown'
        with self.assertRaises(ValueError):self.runone(shock_bp=50)
    def test_next_days(self):
        cal=TradingCalendar()
        self.assertEqual([cal.shift('2026-10-'+d,1)['date'] for d in ['23','27','30']],
                         ['2026-10-26','2026-10-28','2026-11-02'])
if __name__=='__main__':unittest.main()
