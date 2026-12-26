"""Offline, versioned SSE trading calendar. Not a clearing or bank calendar."""
from datetime import date, timedelta
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'references' / 'sse-calendar-2026.json'


from contextvars import ContextVar
from contextlib import contextmanager
UPDATED=DATA.with_name('sse-calendar-2026-27.json')
_active=ContextVar('as_announced_dec23',default=True)

@contextmanager
def historical_calendar():
    """仅供旧周次的固定回归样本使用。"""
    token=_active.set(False)
    try:
        yield
    finally:
        _active.reset(token)

def use_current():
    _active.set(True)

@contextmanager
def current_calendar():
    token=_active.set(True)
    try:
        yield
    finally:
        _active.reset(token)



class TradingCalendar:
    def __init__(self, path=None):
        path = path or (UPDATED if _active.get() else DATA)
        self.data = json.loads(Path(path).read_text(encoding='utf-8'))
        self.start = date.fromisoformat(self.data['coverage_start'])
        self.end = date.fromisoformat(self.data['coverage_end'])
        self.closed = set()
        for start, end in self.data['holiday_ranges']:
            d, last = date.fromisoformat(start), date.fromisoformat(end)
            while d <= last:
                self.closed.add(d)
                d += timedelta(days=1)

    def check(self, value):
        d = date.fromisoformat(value) if isinstance(value, str) else value
        if not self.start <= d <= self.end:
            state = 'unknown'
            reason = 'outside verified annual calendar coverage'
        elif d.weekday() >= 5 or d in self.closed:
            state, reason = 'closed', 'weekend or published holiday'
        else:
            state, reason = 'scheduled_open', 'annual schedule; temporary changes not modeled'
        return {'date': d.isoformat(), 'state': state, 'reason': reason,
                'calendar_version': self.data['version'], 'source': self.data.get('source_2026',self.data['source']) if d.year==2026 else self.data['source']}

    def shift(self, value, direction=1, include_start=False):
        if direction not in (-1, 1):
            raise ValueError('direction must be -1 or 1')
        d = date.fromisoformat(value) if isinstance(value, str) else value
        if not include_start:
            d += timedelta(days=direction)
        for _ in range(370):
            result = self.check(d)
            if result['state'] == 'unknown':
                return {'date': None, 'status': 'unknown', 'source': result['source'],
                        'reason': result['reason']}
            if result['state'] == 'scheduled_open':
                return {'date': d.isoformat(), 'status': 'derived', 'source': result['source'],
                        'reason': 'derived from supplied rule and annual trading calendar'}
            d += timedelta(days=direction)
        raise ValueError('no trading day found within bounded search')


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('operation', choices=['check', 'preceding', 'following'])
    p.add_argument('date')
    a = p.parse_args()
    c = TradingCalendar(UPDATED)
    result = c.check(a.date) if a.operation == 'check' else c.shift(
        a.date, -1 if a.operation == 'preceding' else 1, include_start=a.operation == 'following')
    print(json.dumps(result, ensure_ascii=False, indent=2))
