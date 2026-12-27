import sys, unittest,random
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from funding import *
class Funding(unittest.TestCase):
    def setUp(self):
        self.f=read(EX/'week8-portfolio.json')
        self.a,self.b=self.f['plans']
        self.ii,self.i=self.f['offers']
    def test_boundary(self):
        for spec,expected in [(self.a,'23.55'),(self.b,'-27.83')]:
            r=edge(self.f,spec)
            self.assertEqual(r['last_ok_bp'],expected)
            self.assertEqual(D(r['first_miss_bp'])-D(expected),D('.01'))
    def test_status(self):
        self.assertEqual(edge(self.f,self.a,-100,0)['status'],'区间内均可付')
        self.assertEqual(edge(self.f,self.b,0,100)['status'],'区间内均有缺口')
    def test_fees(self):
        for x,f,y in [(self.a,36,'0.00'),(self.a,'36.01','0.01'),(self.b,'4.8','0.00'),(self.b,'4.81','0.01')]:
            self.assertEqual(evaluate(self.f,x,fee={'fixed':f})['buffer'],y)
        self.assertEqual(fee_rule(D('3920'),D(4000),dict(gross_bp=10,face_bp=10,max=7)),D(7))
    def test_day(self):
        x=evaluate(self.f,self.b)
        self.assertEqual((x['area_yuan_days'],x['financing_proxy']),('2021.60','0.17'))
        self.f['base']['same_day_order']='requirements_first'
        r=evaluate(self.f,self.a)
        self.assertEqual((r['buffer'],r['area_yuan_days']),('3650.00','0.00'))
    def test_both(self):
        spec={'name':'两笔','sell_face':{self.i:'2000',self.ii:'2000'}}
        times={self.i+'/sale-'+self.i:'09:30',self.ii+'/sale-'+self.ii:'15:05','due/need-2':'12:00'}
        s=evaluate(self.f,spec,times=times)
        self.assertEqual(s['buffer'],'1700.00')
        times.pop('due/need-2')
        with self.assertRaises(ValueError):evaluate(self.f,spec,times=times)
    def test_enumerate(self):
        results=run(self.f,dict(total=4000,bounds=None))['plans']
        self.assertEqual([x['buffer'] for x in results],['0.00','0.00','7.60','21.40','15.20'])
        self.assertEqual(len(choices(read(EX/'week8-three-bonds.json'),4000)),15)
    def test_monotonicity(self):
        rng=random.Random(20261219)
        for _ in range(20):
            f=deepcopy(self.f)
            f['base']['requirements'][2]['amount']=str(rng.randint(1000,1300))
            r=evaluate(f,self.a)
            f['base']['initial_cash']='2550'
            t=evaluate(f,self.a)
            self.assertEqual(D(t['buffer']),max(ZERO,D(r['buffer'])-50))
    def test_price(self):
        a=evaluate(self.f,self.a)
        self.assertEqual(a['valuation']['net_assets'],'146201.46')
        self.assertGreater(D(a['valuation']['dv01']),0)
        down,up=[D(evaluate(self.f,self.a,mark_pct=y)['valuation']['pv']) for y in ('1.99','2.01')]
        self.assertLess(abs((down-up)/2-D(a['valuation']['dv01'])),D('0.0051'))
    def test_draft(self):
        t=draft('持有244356.SH 10万元面值，2027-02-26支付5,000元；明天支出100元')
        self.assertEqual(t['holdings']['244356.SH'],'100000.00')
        self.assertEqual(t['payments'][0]['amount'],'5000.00')
        self.assertTrue(t['review'])
        self.assertEqual(draft('2027-02-26支付5000元')['payments'][0]['amount'],'5000.00')
        self.assertFalse(draft('2027-02-29支付2万元')['payments'])
    def test_unknown(self):
        self.f['offers'][self.ii]['sale']['customer_available_date']=dict(status='unknown',date=None,source='待核')
        self.assertIsNone(evaluate(self.f,self.a)['buffer'])
    def test_issuer(self):
        z=issuer_stress(self.f,{self.i:'A',self.ii:'A'},'A',7)
        self.assertEqual(evaluate(z,self.a)['first_gap'],'2026-12-15')
    def test_no_sale(self):
        s=evaluate(self.f,dict(name='持有',sell_face={}))
        self.assertEqual((s['buffer'],s['outstanding']),('3860.00','3810.00'))
    def test_caps(self):
        self.assertEqual([fee_cap(self.f,p)['cap'] for p in [self.a,self.b]],['36.00','4.80'])
    def test_custom(self):
        f=read(EX/'week8-three-bonds.json')
        r=run(f,{'bounds':None,'total':4000})
        self.assertEqual(len(r['plans']),15)
    def test_natural(self):
        for phrase,wanted in [('明天支付5000元',0),('2027-02-26付款0.5万元',1),('2027-02-26付款500.001元',0),('2027-02-26支出0元',0)]:
            self.assertEqual(len(draft(phrase)['payments']),wanted)

