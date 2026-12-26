import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from wind_review import *
from market_calendar import current_calendar
from latest import review
class TestCurrent(unittest.TestCase):
    def test_thursday_friday(self):
        trace=[]
        t=date(2026,10,23)
        z=D(0)
        stats=increments('244356.SH',[(t-timedelta(days=1),D('100'),z,z),(t,D('100.0051'),z,z)],trace)
        self.assertEqual((stats['observed_day'],stats['following_day']),(1,0))
        self.assertLess(abs(D(trace[0][8])),D('0.0001'))
        self.assertLess(D(trace[0][10]),D('-0.01'))
    def test_new_year(self):
        with current_calendar():
            c=TradingCalendar()
            self.assertEqual(c.shift('2026-12-31')['date'],'2027-01-04')
            self.assertEqual(c.shift('2027-02-04')['date'],'2027-02-15')
            self.assertEqual(c.check('2027-06-09')['state'],'closed')
            self.assertEqual(c.check('2027-02-26')['state'],'scheduled_open')
            self.assertEqual(c.check('2028-07-31')['state'],'unknown')
        self.assertEqual(TradingCalendar().check('2027-02-26')['state'],'scheduled_open')
    def test_notice(self):
        x=review()
        self.assertEqual(x['next_payment_derived'],'2027-12-13')
        self.assertEqual(x['next_record_derived'],'2027-12-10')
        self.assertEqual(x['record'],'2026-12-10')
    def test_missing(self):
        self.assertEqual(state(None,None),'缺报')
        self.assertEqual(state(D(0),D(0)),'量额为零')
        with self.assertRaises(ValueError):state(D(0),D(10))
        with self.assertRaises(ValueError):val('-1')
    def test_gap(self):
        a=summary([(START,D(100),D(0),D(0)),(CUTOFF,D(101),None,None)])
        self.assertEqual((a['zero'],a['missing'],a['trailing_zero']),(1,1,0))
    def test_cut(self):
        self.assertEqual(split(CUTOFF),'观察期')
        self.assertEqual(split(LAST),'事后')
        self.assertEqual(split(date(2026,12,21)),'表尾或区间外')
    def test_interest_reset(self):
        for code,(_,cp,m,d) in CODES.items():
            self.assertEqual(accrue(code,date(2026,m,d))[0],0)
            self.assertGreater(accrue(code,date(2026,m,d)-timedelta(days=1))[0],D(cp)-D('.01'))
    def test_price_base(self):
        r=row_result('244356.SH',CUTOFF,D('99.3'),D(0),D(0))
        self.assertLess(abs(D(r[5])+D(r[2])-D('99.3')),D('.000000001'))
        self.assertEqual(r[-1],'')
