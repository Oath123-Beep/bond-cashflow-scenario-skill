"""Reproduce the finite week-3 validation and save audit outputs locally."""
import hashlib
import io
import json
import platform
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def run():
    output = ROOT / 'examples' / 'results'
    output.mkdir(exist_ok=True)
    log = io.StringIO()
    suite = unittest.TestSuite(unittest.defaultTestLoader.discover(str(ROOT / 'tests'), pattern=name)
                               for name in ('test_cashflow.py','test_scenarios.py','test_week3.py'))
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
    (output / 'week3-tests.txt').write_text(log.getvalue(), encoding='utf-8')
    if not result.wasSuccessful():
        print(log.getvalue())
        return 1
    commands = [
        ('legacy-comparison.json', ['scripts/compare_scenarios.py','examples/scenario-comparison.json']),
        ('week3-timing-results.json', ['scripts/compare_scenarios.py','examples/week3-timing-comparison.json']),
        ('week3-entitlement-results.json', ['scripts/compare_scenarios.py','examples/week3-entitlement-comparison.json']),
        ('week3-single-sale-result.json', ['scripts/bond_cashflow.py','ledger','examples/week3-single-sale.json']),
        ('price-result.json', ['scripts/bond_cashflow.py','price','examples/price.json']),
        ('week3-redemption-results.json', ['scripts/compare_redemption.py','examples/week3-redemption-cases.json']),
    ]
    for filename,args in commands:
        p=subprocess.run([sys.executable,'-X','utf8','scripts/legacy_command.py',*args],cwd=ROOT,capture_output=True,text=True,encoding='utf-8')
        if p.returncode:
            raise RuntimeError(p.stderr)
        parsed=json.loads(p.stdout)
        (output/filename).write_text(json.dumps(parsed,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    hashes={}
    for folder in ('scripts','tests','examples','references'):
        for p in sorted((ROOT/folder).rglob('*')):
            if p.suffix not in ('.py','.json') or '__pycache__' in p.parts or output in p.parents:
                continue
            hashes[p.relative_to(ROOT).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    report={'version':'0.2.1','generated_at':datetime.now().astimezone().isoformat(),
            'python':platform.python_version(),'tests_run':result.testsRun,
            'failures':len(result.failures),'errors':len(result.errors),'skipped':len(result.skipped),
            'cli_runs':[{'arguments':args,'result_file':'examples/results/'+name,'exit_code':0} for name,args in commands],
            'sha256':hashes,'scope':'模拟权益、资金时间与兑付交易边界；保留旧案例回归。',
            'quantlib':'Week-1 historical result preserved; not rerun or expanded in week 3.'}
    (output/'week3-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='sha256'},ensure_ascii=False,indent=2))
    return 0

if __name__=='__main__': sys.exit(run())
