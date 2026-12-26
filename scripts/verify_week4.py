"""Run the inherited regressions and week-4 evidence cases; preserve historical logs."""
import hashlib
import io
import json
from pathlib import Path
import platform
import subprocess
import sys
import unittest
from datetime import datetime, timezone, timedelta
from input_review import review

ROOT=Path(__file__).resolve().parents[1]
def run():
    out=ROOT/'examples/results'
    log=io.StringIO()
    suite=unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
    (out/'week4-tests.txt').write_text(log.getvalue(),encoding='utf-8')
    if not result.wasSuccessful(): print(log.getvalue()); return 1
    from market_calendar import historical_calendar
    with historical_calendar():
        return archived(out,result)

def archived(out,result):
    cases=json.loads((ROOT/'examples/week4-cases.json').read_text(encoding='utf-8'))
    reviewed=[dict(id=c['id'],note=c['note'],result=review(c['input'])) for c in cases['cases']]
    (out/'week4-results.json').write_text(json.dumps(reviewed,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    enhanced=json.loads((ROOT/'examples/week4-enhanced-cases.json').read_text(encoding='utf-8'))
    enhanced_results=[dict(id=c['id'],note=c['note'],result=review(c['input'])) for c in enhanced['cases']]
    (out/'week4-enhanced-results.json').write_text(json.dumps(enhanced_results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    final=json.loads((ROOT/'examples/week4-final-cases.json').read_text(encoding='utf-8'))
    final_results=[dict(id=c['id'],note=c['note'],result=review(c['input'])) for c in final['cases']]
    (out/'week4-final-results.json').write_text(json.dumps(final_results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    old=json.loads((out/'week3-verification.json').read_text(encoding='utf-8'))
    cli=[]
    for c in old['cli_runs']:
        p=subprocess.run([sys.executable,'-X','utf8','scripts/legacy_command.py',*c['arguments']],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        expected=json.loads((ROOT/c['result_file']).read_text(encoding='utf-8'))
        equal=p.returncode==0 and json.loads(p.stdout)==expected
        if not equal: raise AssertionError(c['arguments'])
        cli.append(dict(arguments=c['arguments'],exit_code=p.returncode,unchanged=True))
    p=subprocess.run([sys.executable,'-X','utf8','scripts/legacy_command.py','scripts/input_review.py','examples/week4-input.json'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
    if p.returncode!=0 or json.loads(p.stdout)!=review(cases['cases'][0]['input']): raise AssertionError('new CLI')
    cli.append(dict(arguments=['scripts/input_review.py','examples/week4-input.json'],exit_code=p.returncode))
    for filename in ('week4-reviewed-input.json','week4-real-evidence.json','week4-record-input.json'):
        args=['scripts/input_review.py','examples/'+filename]
        p=subprocess.run([sys.executable,'-X','utf8','scripts/legacy_command.py',*args],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        expected=review(json.loads((ROOT/'examples'/filename).read_text(encoding='utf-8')))
        if p.returncode!=0 or json.loads(p.stdout)!=expected: raise AssertionError(filename)
        cli.append(dict(arguments=args,exit_code=p.returncode))
    report=dict(version='0.3.2',verification_date=datetime.now(timezone(timedelta(hours=8))).date().isoformat(),python=platform.python_version(),tests=result.testsRun,
                failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),cases=len(reviewed),
                enhanced_cases=len(enhanced_results),final_cases=len(final_results),total_cases=len(reviewed)+len(enhanced_results)+len(final_results),cli_runs=cli,
                input_sha256={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ROOT.rglob('*'))
                  if p.suffix in ('.py','.json') and 'results' not in p.parts and '__pycache__' not in p.parts},
                quantlib='第一周历史结果保留；本周不新增真实券对照。')
    (out/'week4-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('input_sha256','cli_runs')},ensure_ascii=False))
    return 0
if __name__=='__main__': sys.exit(run())
