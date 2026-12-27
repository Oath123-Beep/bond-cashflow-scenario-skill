"""生成两券案例的复算数据、明细和离线图表。"""
from funding import *
from decimal import Decimal as D
import csv,html
def research():
    fx=read(EX/'week8-portfolio.json')
    a,b=fx['plans']
    ii,i=fx['offers']
    p=run(fx,{})
    sale=run(fx,dict(total='4000'))['plans']
    mix={'name':'拆单','sell_face':{i:'2000',ii:'2000'}}
    intraday={}
    for when,t1,t2 in [('早到账','09:00','10:00'),('分批到账','09:00','15:05'),('晚到账','15:00','15:05')]:
        times={i+'/sale-'+i:t1,ii+'/sale-'+ii:t2,'due/need-2':'12:00'}
        intraday[when]=evaluate(fx,mix,times=times)
    issuer='国能大渡河'
    delayed=issuer_stress(fx,{i:issuer,ii:issuer},issuer,7)
    stress={}
    for label,book,h,v,scale in [('共同延迟7天',delayed,0,0,1),('共同利差上升50bp',fx,50,0,1),('成交75%并折让5%',fx,0,5,'.75'),('三项叠加',delayed,50,5,'.75')]:
        stress[label]=[evaluate(book,s,shock_bp=h,haircut=v,execution={'fill_ratio':scale}) for s in (a,b)]
    def gaps(book,**kwargs):return [evaluate(book,s,**kwargs)['buffer'] for s in (a,b)]
    fees=[]
    for x in ('1150','1160','1154.80','1154.81','1166','1166.01'):
        for cost in ('0','4.80','4.81','20','36','36.01'):
            t=deepcopy(fx)
            t['base']['requirements'][2]['amount']=x
            actual=gaps(t,fee={'fixed':cost})
            independent=[out(max(ZERO,D(x)+D(cost)-D(m))) for m in ('1186','1154.80')]
            require(actual==independent,'付款边界复核')
            fees.append([x,cost,*actual])
    spread={}
    for px in ('98','98.25','98.5'):
        t=deepcopy(fx)
        for offer in t['offers'].values():offer['sale']['dirty_price_per_100']=px
        spread[px]=gaps(t)
    matrix=[[h,*[gaps(fx,shock_bp=h,haircut=v)[0] for v in (0,1,3,5)]] for h in (-50,0,25,50,100)]
    region=[]
    for x in (1100,1135,1150,1166,1190,1200):
        row=[x]
        for y in (1750,1800,1820,1850,1870):
            t=deepcopy(fx)
            for r,v in zip(t['base']['requirements'][2:],(x,y)):r['amount']=str(v)
            g=gaps(t)
            row.append(''.join(k for k,val in zip('甲乙',g) if not D(val)) or '均缺')
        region.append(row)
    return dict(base=p,plans=sale,hold=evaluate(fx,dict(name='持有',sell_face={})),timing=intraday,
                issuer=stress,fees=fees,flat=spread,heat=matrix,region=region)
def report(r):
    def esc(v):return html.escape(str(v))
    def table(head,rows,heat=False):
        body='<table><tr>'+''.join('<th>'+esc(x)+'</th>' for x in head)+'</tr>'
        for row in rows:
            body+='<tr>'
            for j,v in enumerate(row):
                attr=''
                if j and heat:
                    color={'甲乙':'#bfe5d9','甲':'#d7ecff','乙':'#f9e0a4','均缺':'#f1bfbc'}.get(v)
                    if color is None:color='#c3e4dc' if not D(v) else 'rgba(202,91,51,'+str(round(.08+.4*min(1,float(v)/250),3))+')'
                    attr=' style="background:'+color+'"'
                body+='<td'+attr+'>'+esc(v)+'</td>'
            body+='</tr>'
        return body+'</table>'
    def panel(label,hint,content):return '<section><h2>'+label+'</h2>'+content+'<p>'+hint+'</p></section>'
    a,b=r['base']['plans']
    t=table(['付款日','应付','甲缺口','乙缺口'],[[x['date'],-D(x['change']),x['gap'],y['gap']] for x,y in zip(a['events'],b['events']) if x['key'].startswith('due/')])
    out=panel('01　付款时间表','乙在8月2日差15.20元，到12月13日才补清。期间欠款积数为2,021.60元·天。',t)
    out+=panel('02　乙的欠款持续了多久','按日终未付余额计算。133天按3%年化单利折算约0.17元，同日补清的缺口另记。','''<svg viewBox="0 0 500 154" role="img" aria-label="8月2日至12月13日欠款15.20元"><path d="M45 120H140V45H400V120H470" fill="#f6dec4" stroke="#ab4929" stroke-width="3"/><text x="166" y="32">15.20 元 × 133 天</text><text x="119" y="144">8/02</text><text x="377" y="144">12/13</text></svg>''')
    out+=panel('03　利率与折价共同变化','甲要准时付清四笔支出，至少还需多少元。行表示利率变化，列表示全价折让。',table(['基点','0%','1%','3%','5%'],r['heat'],True))
    out+=panel('04　哪种方案能按期付清','行是8月支出，列是12月支出。甲乙表示两种均能付清。',table(['8月 / 12月',1750,1800,1820,1850,1870],r['region'],True))
    out+=panel('05　共卖4,000元面额','按每笔20元扣费。两券各卖2,000元时，8月差7.60元。',table(['一期','二期','净款','需增补'],[[x,4000-x,p['net'],p['buffer']] for x,p in zip(range(0,5000,1000),r['plans'])]))
    out+=panel('06　现金结余与剩余资产','2027年12月15日统一按2%年复利折现。净资产为剩余本息现值加现金减未付，未扣假设融资成本。',table(['方案','现金','本息现值','净资产','DV01'],[[q['name'][0],q['closing_cash'],q['valuation']['pv'],q['valuation']['net_assets'],round(D(q['valuation']['dv01']),3)] for q in (a,b)]))
    return '''<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>两笔付款如何影响卖券选择</title><style>body{max-width:1200px;margin:4vh auto;padding:0 3%;color:#173a4b;font:16px/1.6 "Microsoft YaHei",sans-serif;background:#f4f6f3}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:20px}section{border-top:3px solid #107064;background:white;padding:12px 20px;overflow:auto}h2{font-size:20px}p{font-size:14px;color:#345366}table{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums}th{background:#19394b;color:white}td,th{padding:6px;border-bottom:1px solid #dae3df}td:first-child,th:first-child{text-align:left}svg{max-height:175px;width:100%}section{break-inside:avoid}</style><h1>卖券多收20元，8月为什么还缺钱？</h1><p>甲卖二期，乙卖一期。乙少收75.20元的7月票息。金额单位为元，成交、费用和到账时刻取自课程情景。</p><main>'''+out+'</main></html>'
if __name__=='__main__':
    import sys
    target=Path(sys.argv[1]) if len(sys.argv)>1 else Path('analysis-output')
    target.mkdir(exist_ok=True,parents=True)
    r=research()
    (target/'funding-report.html').write_text(report(r),encoding='utf8')
    (target/'funding-results.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    with (target/'fee-limits.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        csv.writer(stream).writerows([['八月付款','每笔固定费','甲最低增补','乙最低增补']]+r['fees'])

