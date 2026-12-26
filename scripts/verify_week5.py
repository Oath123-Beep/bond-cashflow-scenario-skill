"""Reproduce all comparisons in a temporary directory, leaving historical files intact."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def execute(root, args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    return subprocess.run([sys.executable, '-X', 'utf8', *args], cwd=root, env=env,
                          check=True, capture_output=True, encoding='utf-8').stdout


def main():
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp)/'project'
        # The archived v0.4 report counts its original 155 tests. Run later tests
        # separately via unittest discovery at the current release root.
        old={'test_cashflow.py','test_scenarios.py','test_week3.py','test_week4.py',
             'test_week4_final.py','test_week4_refinements.py','test_week5.py'}
        def history(folder,entries):
            ignore=shutil.ignore_patterns('.git','__pycache__','*.pyc')(folder,entries)
            if Path(folder)==ROOT/'tests':
                if not old.issubset(entries):raise ValueError('缺少历史测试文件')
                ignore.update(k for k in entries if k not in old)
            return ignore
        shutil.copytree(ROOT,copy,ignore=history)
        execute(copy,['scripts/verify_week4.py'])
        saved = ROOT/'examples/results'
        results = copy/'examples/results'
        legacy = read(results/'week4-verification.json')
        files = ['week4-results.json','week4-enhanced-results.json','week4-final-results.json']
        for f in files:
            if read(saved/f) != read(results/f):
                raise ValueError('历史结果发生变化：'+f)
        current = json.loads(execute(copy,['scripts/legacy_command.py','scripts/week5_stress.py','examples/week5-input.json']))
        if current != read(saved/'week5-results.json'):
            raise ValueError('本周复算结果与交付记录不同')
        report = dict(version='0.4.0',tests=legacy['tests'],failures=legacy['failures'],
                      errors=legacy['errors'],skipped=legacy['skipped'],historical_cases=legacy['total_cases'],
                      historical_cli=len(legacy['cli_runs']),week5_cli=1,historical_complete_outputs=6,
                      stress_combinations=len(current['grid']),additional_comparisons=['延迟到账','原70元压力价','事后公开曲线'],
                      checks=['历史53个资料结果逐项一致','第五周完整输出一致','独立现值算式及边界回款复核'])
        print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
