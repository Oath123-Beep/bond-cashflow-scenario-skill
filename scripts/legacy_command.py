"""按旧版休市表重放随包保存的早期示例。"""
import sys,runpy
from pathlib import Path
from market_calendar import historical_calendar
if __name__=='__main__':
    target=Path(sys.argv[1])
    if target.name not in {'input_review.py','week5_stress.py','compare_scenarios.py','bond_cashflow.py','compare_redemption.py'}:
        raise ValueError('该命令没有旧版快照')
    sys.argv=sys.argv[1:]
    with historical_calendar():
        runpy.run_path(str(Path(__file__).with_name(target.name)),run_name='__main__')
