import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from minimum import *
from request_cash import respond
A='GK25DDH2-244356.SH'
B='GK25DDH1-243450.SH'
class Search(unittest.TestCase):
    def setUp(self):
        self.fx=book()
        self.pol=read(EX/'market-cost.json')
    def test_by_hand(self):
        r=optimize(self.fx,self.pol)
        self.assertEqual((r['checked'],r['on_time'],r['minimum']['face']),(25,11,4000))
        self.assertEqual(r['minimum']['sell'],{A:'4000'})
        for row in r['all']:
            a,b=(int(row['sell'].get(k,0))//1000 for k in (A,B))
            # 以分计。每千元二档比一档少收1元。
            net=(97950*a+98450*b-100*(max(0,a-2)+max(0,b-2))-2000*((a>0)+(b>0)))
            self.assertEqual(D(row['net'])*100,net)
            self.assertEqual(D(row['buffer'])*100,max(0,365000-net,386000+1880*b-net,381000+1880*b+1850*a-net))
    def test_thin(self):
        self.pol['books'][A]['bids'].pop()
        r=respond('每笔费用20元',self.fx,None,True,self.pol)['result']
        self.assertEqual((len(r['excluded']),r['plans'][0]['buffer']),(1,'19.20'))
        m=optimize(self.fx,self.pol)
        self.assertEqual((m['checked'],m['minimum']['face']),(15,5000))
    def test_hold(self):
        self.fx['base']['initial_cash']='20000'
        self.assertEqual(optimize(self.fx,self.pol)['minimum']['face'],0)
    def test_none(self):
        self.fx['base']['same_day_order']='requirements_first'
        r=optimize(self.fx,self.pol)
        self.assertIsNone(r['minimum'])
        self.assertEqual(r['lowest_gap']['buffer'],'3650.00')
    def test_draft(self):
        self.assertEqual(respond('最少卖多少',self.fx,None,False,self.pol)['status'],'待确认')
        self.assertEqual(respond('最少卖多少',self.fx,None,True,self.pol)['result']['minimum']['face'],4000)
        self.assertEqual(respond('最少卖多少，合计卖出4000元',self.fx,None,True,self.pol)['status'],'待补充')
    def test_bound(self):
        with self.assertRaises(ValueError):optimize(self.fx,self.pol,limit=24)
    def test_missing_book(self):
        del self.pol['books'][A]
        r=respond('最少卖多少',self.fx,None,True,self.pol)
        self.assertIn('缺少买方报价',''.join(r['summary']))
        self.assertIn('2027-08-02',r['summary'][0])
    def test_public_paths(self):
        self.fx['offers'][A]['sale']['trade_date']['date']='2027-02-10'
        with self.assertRaises(ValueError):
            evaluate(self.fx,self.fx['plans'][0])
        self.assertEqual([p['buffer'] for p in compare(self.fx,self.pol)['plans']],['19.20'])
    def test_closed(self):
        self.fx['offers'][A]['sale']['trade_date']['date']='2027-02-10'
        m=optimize(self.fx,self.pol)
        self.assertEqual((m['checked'],len(m['excluded'])),(5,20))
        self.assertIsNone(m['minimum'])
