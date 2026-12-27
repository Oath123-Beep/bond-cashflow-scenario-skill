import sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from decision import EX,read,book,screen,demo
from reconcile import recheck
from request_cash import respond

class FinalReview(unittest.TestCase):
    def setUp(self):
        self.fx=book()
        self.policy=read(EX/'market-cost.json')
        self.second='GK25DDH2-244356.SH'
    def test_recheck(self):
        r=recheck()
        self.assertEqual(r,read(EX/'results/reconciled.json'))
        self.assertEqual(r['no_sale']['buffer'],'3860.00')
        self.assertEqual(r['no_sale']['outstanding'],'3810.00')
        self.assertEqual(r['requirements_first'][0]['buffer'],'3650.00')
        self.assertEqual(r['comparison']['两档买价']['乙·卖一期']['fixed_fee_cap'],'0.80')
    def test_report(self):
        self.assertEqual(demo(),read(EX/'results/decision-current.json'))
        self.assertEqual(book(),read(EX/'updated-portfolio.json'))
    def test_limited(self):
        self.policy['books'][self.second]['bids'].pop()
        v=screen(self.fx,self.policy,4000)
        self.assertEqual([x['buffer'] for x in v['plans']],['9.60','19.20','24.40'])
        self.assertEqual(len(v['excluded']),2)
    def test_missing_book(self):
        del self.policy['books'][self.second]
        v=screen(self.fx,self.policy,4000)
        self.assertEqual(len(v['excluded']),4)
        self.assertEqual(v['plans'][0]['buffer'],'19.20')
    def test_bad_price(self):
        self.policy['books'][self.second]['ask']='97'
        with self.assertRaises(ValueError):screen(self.fx,self.policy,4000)
    def test_no_capacity(self):
        for k in self.policy['books'].values():k['bids']=[]
        v=respond('合计卖出4000元',self.fx,None,True,self.policy)
        self.assertEqual(v['status'],'待补充')
        self.assertEqual(len(v['result']['excluded']),5)
    def test_consistent_cli(self):
        v=respond('每笔费用20元，合计卖出4000元',self.fx,None,True,self.policy)
        self.assertEqual(v['assumptions']['parameters']['total'],'4000.00')
        self.assertEqual(v['result']['plans'],screen(self.fx,self.policy,4000)['plans'])
    def test_fifo(self):
        # 二月欠款可于七月清偿，后续欠款不能把首笔清偿时间推到十二月。
        v=respond('2027年2月26日付款5400元，新增2027年3月2日付款2000元',self.fx,None,True,self.policy)
        self.assertIn('2027-07-30',v['summary'][0])
        self.assertGreater(float(v['result']['plans'][0]['outstanding']),0)
    def test_calendar(self):
        self.assertEqual(demo()['plans'][0]['unchecked_dates'],['2028-07-28','2028-12-08'])
        self.fx['offers'][self.second]['sale']['trade_date']['date']='2027-02-10'
        report=respond('每笔费用20元',self.fx,None,True,self.policy)['result']
        self.assertEqual(report['plans'][0]['name'],'乙·卖一期')
        self.assertIn('2027-02-10',report['excluded'][0]['reasons'][0])
