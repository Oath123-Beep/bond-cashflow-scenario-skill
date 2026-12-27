from pathlib import Path
import sys,unittest,subprocess,tempfile,json
from copy import deepcopy
from decimal import Decimal as D
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from request_cash import parse,respond
from liquidity import compare,book_cost,rate_from,finance
from funding import read,EX
class Application(unittest.TestCase):
    def setUp(self):
        self.fx=read(EX/'week8-portfolio.json')
        self.pol=read(EX/'market-cost.json')
        self.msg='我有10万面值的244356.SH，明年2月26号要用5000块，帮我算一下'
        self.ref='2026-10-27'
    def test_conversation(self):
        z=respond(self.msg,self.fx,self.ref,True)
        self.assertEqual(z['draft']['payments'],[{'date':'2027-02-26','amount':'5000.00'}])
        self.assertEqual([a['buffer'] for a in z['result']['plans']],['0.00','15.20'])
    def test_missing_year(self):
        for m in [self.msg,'2月26号要付100元','明天支付100元','2027年2月29日支付200元']:
            self.assertTrue(parse(m)['review'])
    def test_invalid(self):
        for m in ['我有0万的244356.SH','2027年2月26号付-1元','明年2月26日付0元','明天支付0.001元','月底给我转点钱']:
            self.assertTrue(parse(m,self.ref)['review'])
    def test_reference(self):
        z=parse('明天付1.5万','2026-12-31')
        self.assertEqual(z['payments'][0],dict(date='2027-01-01',amount='15000.00'))
    def test_duplicate(self):
        for m in ['明年2月26号付5000元；明年2月26号付5000元','期初现金1000元；期初现金2000元']:
            self.assertNotIn('result',respond(m,self.fx,self.ref,True))
    def test_holding(self):
        for m in ['持有123456.SH 5万元','我有9万面值的244356.SH']:
            self.assertTrue(respond(m,self.fx,self.ref,True)['questions'])
    def test_confirmation(self):
        self.assertEqual(respond(self.msg,self.fx,self.ref)['status'],'待确认')
        self.assertNotIn('result',respond(self.msg,None,self.ref,True))
    def test_add_payment(self):
        m='2027年6月7日支付500元'
        self.assertTrue(respond(m,self.fx,self.ref,True)['questions'])
        z=respond('新增'+m,self.fx,self.ref,True)
        self.assertEqual(z['result']['plans'][0]['first_gap'],'2027-06-07')
        self.assertEqual(len(self.fx['base']['requirements']),4)
    def test_change(self):
        z=respond('每笔费用4.80元，先收后付',self.fx,None,True)
        self.assertEqual(z['result']['plans'][1]['buffer'],'0.00')
    def test_order(self):
        z=respond('先付后收',self.fx,None,True)
        self.assertEqual(z['result']['plans'][0]['buffer'],'3650.00')
    def test_choices(self):
        self.assertEqual(len(respond('合计卖出4000元',self.fx,None,True)['result']['plans']),5)
    def test_reply_cli(self):
        cmd=[sys.executable,'-B','-X','utf8','scripts/request_cash.py','examples/week8-portfolio.json','--text',self.msg,'--reference',self.ref,'--reply','每笔费用4.80元','--confirm']
        a=json.loads(subprocess.check_output(cmd,cwd=ROOT))
        self.assertEqual(a['result']['plans'][1]['buffer'],'0.00')
    def test_cost(self):
        a,b=compare(self.fx,self.pol)['plans']
        self.assertEqual((b['spread'],b['depth'],b['fees'],b['buffer'],b['funding']['interest']),('2.00','2.00','20.00','19.20','0.10'))
        self.assertEqual((a['after_financing'],b['after_financing']),('146197.46','146186.04'))
    def test_partial_fee(self):
        z=compare(self.fx,self.pol,{'execution':{'fill_ratio':'0.5'},'fee':{'gross_bp':10}})
        self.assertEqual(z['plans'][0]['depth'],'0.00')
        self.assertEqual(z['plans'][0]['fees'],'1.96')
    def test_short_depth(self):
        k=next(iter(self.pol['books']))
        self.pol['books'][k]['bids'].pop()
        report=compare(self.fx,self.pol)
        self.assertEqual(len(report['excluded']),1)
        self.assertEqual(report['plans'][0]['buffer'],'19.20')
    def test_market_order(self):
        k=next(iter(self.pol['books']))
        self.pol['books'][k]['bids'].reverse()
        with self.assertRaises(ValueError):compare(self.fx,self.pol)
    def test_mid(self):
        k=next(iter(self.pol['books']))
        self.pol['books'][k]['ask']='98.07'
        with self.assertRaises(ValueError):compare(self.fx,self.pol)
    def test_unknown(self):
        self.pol.pop('books')
        p=compare(self.fx,self.pol)['plans'][1]
        self.assertIsNone(p['spread'])
        self.assertEqual(p['buffer'],'15.20')
    def test_no_execution(self):
        p=compare(self.fx,self.pol,{'execution':{'fill_total':0}})['plans'][0]
        self.assertEqual((p['fees'],p['net'],p['depth']),('0.00','0.00','0.00'))
    def test_intraday(self):
        self.fx['base']['same_day_order']='requirements_first'
        self.pol.update(intraday_min_days=1,intraday_fee=3,day_basis=360)
        p=compare(self.fx,self.pol)['plans'][0]['funding']
        self.assertEqual((p['area'],p['interest'],p['intraday_fee']),('0.00','0.14','3.00'))
    def test_observation(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'x.csv'
            p.write_text('date,R007\n2026-10-27,1.3886\n2026-10-28,4\n',encoding='utf8')
            self.assertEqual(rate_from(p,self.ref,'R007'),'1.3886')
            with self.assertRaises(ValueError):rate_from(p,'2026-10-26','R007')
    def test_no_double_count(self):
        with self.assertRaises(ValueError):compare(self.fx,self.pol,{'haircut':1})
        with self.assertRaises(ValueError):compare(self.fx,self.pol,{'funding_pct':3})
    def test_crosscheck(self):
        for a in compare(self.fx,self.pol)['plans']:
            self.assertEqual(D(a['reference_gross'])-D(a['cost']),D(a['net'])-D(a['funding']['interest']))
