import sys,unittest,tempfile,json
from datetime import date,timedelta
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from portfolio_alm import simulate
from portfolio_compare import analyze
from controls import grade,calibrate,fill
def read(s):return json.loads((ROOT/('examples/week8-'+s+'.json')).read_text('utf8'))
class Quality(unittest.TestCase):
    def setUp(self):
        self.fx=read('portfolio')
        self.cfg=read('alm-config')
        self.b,self.a=self.fx['offers']
        self.o=self.fx['offers'][self.b]
        self.p,self.q=self.fx['plans']
        self.p['sell_face']={self.a:'2000',self.b:'2000'}
    def stress(self,**fields):
        cases=[dict(id='experiment',label='分笔复核',**fields)]
        return simulate(self.fx,dict(self.cfg,cases=cases))['scenarios'][0]['plans']
    def test_total(self):
        for qty in [0,1000,2000,3000,4000]:
            self.assertEqual([float(v['total_filled_face']) for v in self.stress(fill_total=qty)],[qty,qty])
    def test_total_order(self):
        a=fill(self.p,{'fill_total':1000})
        self.p['sell_face']=dict(reversed(self.p['sell_face'].items()))
        self.assertEqual(a,fill(self.p,{'fill_total':1000}))
    def test_explicit(self):
        a,b=self.stress(fill_by_plan={self.p['name']:{self.a:0,self.b:1000},self.q['name']:{self.a:1000}})
        self.assertEqual(a['orders'][0]['fee'],'0.00')
        self.assertEqual(a['total_filled_face'],b['total_filled_face'])
    def test_ambiguous(self):
        for fields in [dict(filled_face=1000),dict(fill_ratio='.25'),dict(fill_total=5000),dict(fill_total=-1000),dict(fill_total=1500),dict(fill_ratio=1,fill_total=1000),dict(fill_by_plan={})]:
            with self.assertRaises(ValueError):self.stress(**fields)
    def test_percentage(self):
        self.assertEqual(self.stress(fill_ratio='.5')[0]['total_filled_face'],'2000.00')
    def test_sale_time(self):
        for o in self.fx['offers'].values():o['sale']['customer_available_date']['date']='2027-03-03'
        with self.assertRaises(ValueError):self.stress(sale_lag='2027-02-26')
        self.assertIsNone(self.stress(sale_early='2027-02-26')[1]['orders'][0]['cash_available'].get('missing'))
        self.assertEqual(self.stress(sale_early='2027-02-26')[1]['orders'][0]['cash_available']['date'],'2027-02-26')
    def test_coupon_time(self):
        self.fx['base']['bonds'][1]['cashflows'][0]['customer_available_date']['date']='2027-08-03'
        c=dict(bond=self.a,cashflow='coupon-2027',available='2027-07-30')
        with self.assertRaises(ValueError):self.stress(coupon_lag=c)
        self.assertEqual(self.stress(coupon_early=c)[1]['opening_buffer'],'15.20')
    def test_zero_trades(self):
        self.o['sale']['price_source']='零成交日收盘价'
        with self.assertRaises(ValueError):analyze(self.fx)
        self.o['evidence']={'type':'valuation','use_as_scenario':True}
        self.assertEqual(analyze(self.fx)['evidence'][self.b]['grade'],'D')
    def test_bid(self):
        self.o['sale']['price_source']='合成买价'
        e=dict(type='bid',ref='Q',bond=self.b,face=2000,account=self.fx['account'],date='2027-02-25',basis='dirty',price='98',side='bid',
               at='2027-02-25T09:30',checked_at='2027-02-25T09:31',valid_until='2027-02-25T09:32')
        self.o['evidence']=e
        self.assertEqual(grade(self.o),'B')
        e['face']=1000
        with self.assertRaises(ValueError):analyze(self.fx)
        e['checked_at']='2027-02-25T09:33'
        self.assertEqual(grade(self.o),'U')
    def test_calibration(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sample.csv'
            p.write_text('date,series,yield_pct\n'+''.join(f'{date(2026,1,1)+timedelta(days=i)},test,{1+i/100:.2f}\n' for i in range(26)))
            self.assertEqual(calibrate(p,'2026-01-21')['change_bp']['95'],'1.00')
            with self.assertRaises(ValueError):calibrate(p,'2026-01-20')

