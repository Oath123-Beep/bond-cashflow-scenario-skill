import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from wind_review import period,START,LAST,CUTOFF,normalize,state,D,unit_scale,date,split
class Units(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(unit_scale('成交量\n[单位]元','成交量'),1)
        self.assertEqual(unit_scale('成交额\n[债券价格类型]全价\n[单位]万元','成交额',True),10000)
        self.assertEqual(normalize('.2',10000),D(2000))
    def test_ambiguous(self):
        for unit in ('亿元','美元','元/手','万','元（估计）',''):
            with self.assertRaises(ValueError):unit_scale('成交量\n[单位]'+unit,'成交量')
        with self.assertRaises(ValueError):unit_scale('成交额\n[债券价格类型]净价\n[单位]元','成交额',True)
    def test_missing(self):
        self.assertEqual(state(normalize('',10000),D(0)),'缺报')
        self.assertEqual(state(normalize(0,10000),D(0)),'量额为零')
    def test_range(self):
        window=period(START,date(2026,10,23),LAST)
        self.assertEqual(split(CUTOFF,window),'事后')
        self.assertEqual(split(CUTOFF),'观察期')
    def test_period_errors(self):
        for args in [(CUTOFF,START,LAST),(START,date(2026,10,25),LAST),(START,CUTOFF,date(2027,1,4))]:
            with self.assertRaises(ValueError):period(*args)
