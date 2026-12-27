"""中文付款清单。提供事先核对的组合文件后才计算，原文件保持不变。"""
import re, argparse, json
from copy import deepcopy
from datetime import date,timedelta
from entitlement_ledger import cash_input, out
NUM=r'((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(万?)(?:块钱|块|元|人民币)?'
ID=r'(\d{6}(?:\.SH)?)'
WHEN=r'((?:\d{4}年|今年|明年|后年)?\d{1,2}月\d{1,2}[日号]?|\d{4}[-/]\d{1,2}[-/]\d{1,2}|今天|明天|后天)'
def day(s,ref):
    if s in ('今天','明天','后天'):
        if not ref:raise ValueError('需要参照日期')
        return ref+timedelta(days=['今天','明天','后天'].index(s))
    if '月' not in s:return date(*map(int,re.split('[-/]',s)))
    if s[:2] in ('今年','明年','后年'):
        if not ref:raise ValueError('需要参照日期')
        s=str(ref.year+['今年','明年','后年'].index(s[:2]))+'年'+s[2:]
    if '年' not in s:raise ValueError('请补充年份')
    return date(*map(int,re.findall(r'\d+',s)))
def parse(text,reference=None):
    ref=date.fromisoformat(reference) if reference else None
    obj={'payments':[],'holdings':{},'review':[],'changes':{},'reference':reference}
    def val(s,u,positive=True):
        from decimal import Decimal
        raw=s.replace(',','')
        if len(raw)>24:raise ValueError('金额位数过多')
        v=cash_input(format(Decimal(raw)*(10000 if u else 1),'f'),'金额')
        if positive and v<=0:raise ValueError('持仓或支出必须大于零')
        return out(v)
    def add(k,v):
        if k in obj['changes']:raise ValueError('同一参数重复')
        obj['changes'][k]=v
    text=re.sub(r'(?<=\d)，(?=\d{3}(?:万|元|块|\.))',',',text)
    text=re.sub(r'(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])',lambda m:m[0].replace(',',''),text)
    for item in re.split('[；;，。！？?、,\n]',re.sub(r'(?<=\d),(?=\d)', '，',text)):
        s=re.sub(r'\s+','',item).upper()
        if not s or s in ('帮我算一下','帮我算算','算一下','能付清吗','比较一下','请计算','能否按时付款','帮我看看'):continue
        try:
            m=re.fullmatch(r'(?:我有|我持有|持有|持仓)'+ID+r'(?:面值|面额|共|为|有)?'+NUM+r'(?:面值|面额)?',s)
            rev=re.fullmatch(r'(?:我有|我持有|持有|持仓)'+NUM+r'(?:面值|面额)?的?'+ID,s)
            if m or rev:
                k,x,u=m.groups() if m else (rev[3],rev[1],rev[2])
                k=k.split('.')[0]+'.SH'
                if k in obj['holdings']:raise ValueError('重复持仓')
                obj['holdings'][k]=val(x,u)
                continue
            m=re.fullmatch(r'(新增)?(?:在|我)?'+WHEN+r'(?:我)?(?:要用|要付|需要支付|需要用|需支付|支付|支出|付款|付|要支付|需付|用)'+NUM,s)
            if m:
                row=dict(date=str(day(m[2],ref)),amount=val(m[3],m[4]))
                if m[1]:row['append']=True
                if any(z['date']==row['date'] for z in obj['payments']):raise ValueError('同日重复')
                obj['payments'].append(row)
                continue
            m=re.fullmatch(r'(期初现金|初始现金|可用现金|每笔手续费|每笔费用|卖出总面额|合计卖出)(?:为|是|有)?'+NUM,s)
            if m:
                k='fee' if '费' in m[1] else ('total' if '卖' in m[1] else 'cash')
                add(k,val(m[2],m[3],k=='total'))
                continue
            if s in ('最少卖多少','最少卖多少债券','最低出售面额','最少卖多少元'):
                add('minimum',True)
                continue
            if s in ('先收后付','先付后收'):
                add('order','receipts_first' if s=='先收后付' else 'requirements_first')
                continue
        except (ValueError,ArithmeticError,OverflowError):pass
        obj['review'].append(item.strip())
    obj['confirm']=['期初现金','合同本息与登记日','卖出面额、全价及费用','客户资金可用日和收付顺序']
    return obj

def respond(text,fx=None,reference=None,confirm=False,policy=None):
    from market_calendar import current_calendar
    with current_calendar():
        return _respond(text,fx,reference,confirm,policy)

def _respond(text,fx=None,reference=None,confirm=False,policy=None):
    from funding import run, D
    p=parse(text,reference)
    questions=[]
    ans={'draft':p,'questions':questions,'status':'待补充'}
    if p['review']:
        questions.append('请核对“'+'、'.join(p['review'])+'”。金额写清元或万元，同一条件只保留一个值。相对日期请给参照日。')
    if not (p['holdings'] or p['payments'] or p['changes']):questions.append('请说明持仓、付款日期和金额，或要修改的条件。')
    if fx is None:
        questions.append('请提供组合文件，列明债券条款、可售面额、付款表、报价、费用和到账日。')
        return ans
    data=deepcopy(fx)
    book=data['base']
    c=p['changes']
    current={b['id'].split('-')[-1]:b for b in book['bonds']}
    for code,v in p['holdings'].items():
        if code not in current:
            questions.append(code+' 未列入原组合，请补合同和交易条件。')
        elif D(v)!=D(str(current[code]['face_held'])):
            questions.append(code+' 面额与原组合不同，请同步核对持仓和可售面额后更新组合文件。')
    for pay in p['payments']:
        rows=[r for r in book['requirements'] if r['date']==pay['date']]
        if not rows and pay.get('append') and book['as_of']<pay['date']<=book['analysis_through']:
            book['requirements'].append(dict(id='extra-'+pay['date'],date=pay['date'],amount=pay['amount']))
            book['requirements'].sort(key=lambda r:r['date'])
        elif len(rows)==1 and not pay.get('append'):rows[0]['amount']=pay['amount']
        else:questions.append(pay['date']+' 未唯一匹配原付款表，请明确新增付款或指定付款编号。')
    if 'cash' in c:book['initial_cash']=c['cash']
    if 'order' in c:book['same_day_order']=c['order']
    params={}
    if 'fee' in c:params['fee']={'fixed':c['fee']}
    if 'total' in c:params['total']=c['total']
    ans['assumptions']={'as_of':book['as_of'],'through':book['analysis_through'],'initial_cash':book['initial_cash'],
      'holdings':{k:b['face_held'] for k,b in current.items()},'requirements':book['requirements'],'order':book['same_day_order'],
      'plans':data['plans'] if 'total' not in c else '按总面额枚举','parameters':deepcopy(params),
      'offers':{k:{'dirty':o['sale']['dirty_price_per_100'],'fee':c.get('fee',o['sale']['fee']),
                   'source':o['sale']['price_source'],'available':o['sale']['customer_available_date']} for k,o in data['offers'].items()}}
    if policy is not None:ans['assumptions']['cost_policy']=policy
    if c.get('minimum'):
        ans['assumptions']['plans']='从持有到各券可售上限，比较所有允许的面额'
        if 'total' in c:questions.append('请在固定总额和求最小面额中选一项。')
        if not policy or not policy.get('books'):questions.append('请提供各券买价与承接量。')
    if questions:return ans
    if not confirm:
        ans['status']='待确认'
        questions.append('保留原表其他付款及卖券条件，按列出的假设复算吗？')
        return ans
    if c.get('minimum'):
        from minimum import optimize
        r=optimize(data,policy,fee=c.get('fee'))
        best=r['minimum']
        if best is None:
            line=f"可计算的组合都无法按时付清。缺口最小的方案在{r['lowest_gap']['first_gap']}首次短缺，全程至少需补{r['lowest_gap']['buffer']}元。"
        elif best['face']==0:
            line='保留全部债券也能按时付清。'
        else:
            sale='、'.join(k+'卖出'+v+'元面额' for k,v in best['sell'].items())
            line=f"按现有买价和买量，{sale}，合计面额{best['face']}元，净收{best['net']}元。"
        notes=[key+' '+b['note'] for key,b in r['bounds'].items() if 'note' in b]
        notes+=list(dict.fromkeys(reason for x in r['excluded'] for reason in x['reasons']))
        ans.update(status='完成情景复算',result=r,summary=[line,*notes])
        return ans
    if policy is not None:
        from liquidity import compare
        if 'total' in params:
            from decision import screen
            results=screen(data,policy,params.pop('total'),params)

        else:
            results=compare(data,policy,params)
    else:
        results=run(data,params)
    if not results['plans']:
        ans.update(status='待补充',result=results)
        questions.append('各方案暂时都受限。请核对所列原因，或改算全部持有。')
        return ans
    ans.update(status='完成情景复算',result=results,summary=[])
    for skipped in results.get('excluded',[]):
        ans['summary'].append(skipped['name']+'未纳入计算。'+'。'.join(skipped['reasons'])+'。')
    for r in results['plans']:
        if r['buffer'] is None:
            questions.append(str(r.get('missing')))
            ans['status']='待补充'
            continue
        first=r['first_gap']
        if not first:
            ans['summary'].append(r['name']+'按期付清。')
        else:
            late=next(i for i,e in enumerate(r['events']) if e['date']==first and D(e['gap'])>0)
            # 按最早到期顺序，后续新增欠款不延长首笔的欠付期。
            left=D(r['events'][late]['unpaid'])
            covered='期末仍有欠款'
            for e in r['events'][late+1:]:
                left-=max(D(0),D(e['change']))
                if left<=0:
                    covered=e['date']
                    break
            ans['summary'].append(f"{r['name']}在{first}首次缺{r['events'][late]['gap']}元，全程至少需补{r['buffer']}元。{('首笔欠款于'+covered+'补清') if covered!='期末仍有欠款' else '首笔欠款到期末仍未付清'}。")
    return ans

if __name__=='__main__':
    from market_calendar import use_current
    use_current()
    from funding import read
    a=argparse.ArgumentParser()
    a.add_argument('--policy')
    a.add_argument('file',nargs='?')
    a.add_argument('--text',required=True)
    a.add_argument('--reply',action='append',default=[])
    a.add_argument('--reference')
    a.add_argument('--confirm',action='store_true')
    o=a.parse_args()
    try:
        print(json.dumps(respond('；'.join([o.text]+o.reply),read(o.file) if o.file else None,o.reference,o.confirm,read(o.policy) if o.policy else None),ensure_ascii=False,indent=2))
    except (KeyError,TypeError,ValueError,ArithmeticError,OSError) as e:a.error(str(e))
