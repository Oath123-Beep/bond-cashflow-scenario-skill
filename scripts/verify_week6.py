"""Run week-6 order fixtures and compare prior releases in an isolated copy."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from order_review import analyze
from verify_week5 import execute, read, ROOT


def walk(obj, path):
    for key in path.split('/'):
        obj = obj[int(key)] if isinstance(obj,list) else obj[key]
    return obj


def amended(original, changes):
    config=deepcopy(original)
    for path,value in changes.items():
        parent,key=path.rsplit('/',1)
        target=walk(config,parent)
        target[key]=value
    return config


def run():
    ex=ROOT/'examples'
    legacy=json.loads(execute(ROOT,['scripts/verify_week5.py']))
    if legacy!=read(ex/'results/week5-verification.json'):
        raise AssertionError('前五周复算摘要与保存记录不同')
    records=[]
    for case in read(ex/'week6-cases.json'):
        cfg=amended(read(ex/case['input']),case['changes'])
        result=analyze(cfg)
        for path,expected in case['expected'].items():
            actual=walk(result,path)
            if actual!=expected:
                raise AssertionError(f"{case['label']} {path}: {actual!r} / {expected!r}")
        records.append({'case':case['label'],'checked':case['expected'],'result_basis':result['result_basis']})
    invalid=[
        {'review_input/ledger_input/sales/0/face':'0'},
        {'order/fees/total':'19'},
        {'order/fees/rate_bp':'1'},
        {'order/submitted_at':'2027-02-25T09:30:00'},
        {'review_input/ledger_input/sales/0/account_id':'different'},
        {'order/requested_face':'-1'},
        {'order/inventory/available_face':'110000'},
        {'order/clean_quote':{'bond_id':'GK25DDH2-244356.SH','settlement_date':'2027-02-25',
                             'clean':'97.4','accrued':'0.6','source':'模拟值'}},
    ]
    base=read(ex/'week6-order.json')
    for change in invalid:
        try:
            analyze(amended(base,change))
        except ValueError:
            continue
        raise AssertionError(change)
    files=('week6-order.json','week6-record.json','week6-quote.json','week6-zero.json')
    for file in files:
        a=json.loads(execute(ROOT,['scripts/order_review.py','examples/'+file]))
        b=json.loads(execute(ROOT,['scripts/input_review.py','examples/'+file]))
        if a!=b or a!=analyze(read(ex/file)):
            raise AssertionError(file)
    return dict(version='0.5.1',legacy=legacy,order_cases=len(records),invalid_inputs=len(invalid),
                week6_cli_runs=2*len(files),cases=records)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--write',action='store_true',help='保存本周验证记录')
    parser.add_argument('--case',help='输出一个具名情景的完整结果')
    args=parser.parse_args()
    if args.case:
        ex=ROOT/'examples'
        match=next((x for x in read(ex/'week6-cases.json') if x['label']==args.case),None)
        if match is None:
            parser.error('请使用week6-cases.json中的情景名称')
        print(json.dumps(analyze(amended(read(ex/match['input']),match['changes'])),ensure_ascii=False,indent=2))
        sys.exit(0)
    report=run()
    path=ROOT/'examples/results/week6-verification.json'
    if args.write:
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n','utf-8')
    elif read(path)!=report:
        sys.exit('第六周复算记录与保存值不同')
    print(json.dumps({k:v for k,v in report.items() if k not in ('cases','legacy')},ensure_ascii=False))
