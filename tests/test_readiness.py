from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from readiness import *
from request_cash import respond
class Preparation(unittest.TestCase):
    def ask(self,t):
        return respond(t,book(),None,True,read(EX/'market-cost.json'))
    def test_ambiguous(self):
        for s in ('大约卖4000元','每笔费用20元，合计卖出4000美元','先收后付，先付后收','最少卖多少，合计卖出4000元','每笔费用20元，每笔费用0.002万元','合计卖出0.4000001万元'):
            self.assertEqual(self.ask(s)['status'],'待补充',s)
    def test_mixed(self):
        x=self.ask('合计卖出0.4万元，每笔手续费0.002万元')
        y=self.ask('合计卖出4,000元，每笔手续费20元')
        self.assertEqual(x['status'],'完成情景复算')
        self.assertEqual(x['result'],y['result'])
    def test_lead(self):
        self.assertEqual(latest_start('2027-02-26',3)['start'],'2027-02-22')
        self.assertEqual(latest_start('2027-02-26',3,before=False)['start'],'2027-02-19')
        self.assertEqual(latest_start('2027-02-26',10)['start'],'2027-02-03')
    def test_closed(self):
        for d,n in [('2027-02-10',1),('2027-02-26',-1),('2028-02-01',0)]:
            with self.assertRaises(ValueError):latest_start(d,n)
    def test_sparse(self):
        a={'2026-10-23':(2000,D(2020)),'2026-10-26':None,'2026-10-27':(0,0)}
        r=windows(a)
        self.assertEqual(r['windows'][1]['missing'],1)
        self.assertEqual(r['windows'][0]['partial'],1)
        self.assertEqual(r['aggregate_per100'],'101.00')
        del a['2026-10-26']
        with self.assertRaises(ValueError):windows(a)
    def test_cash(self):
        r=study()
        self.assertEqual([v['buffer'] for v in r['fills']],['3860.00','1921.00','0.00','3860.00','1948.60','19.20'])
        self.assertEqual(r['reserve_adjusted'],r['split']['net_assets'])
        self.assertEqual(r['interest'][1]['credit_cost'],'0.10')
        self.assertEqual(r['interest'][1]['reserve_cost'],'0.22')
        self.assertEqual(r['incremental_net'],'983.50')
        self.assertEqual(r['asset_difference'],'41.52')
