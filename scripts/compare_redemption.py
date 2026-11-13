"""Compare principal registration cases, retaining explicit boundary outcomes."""
import json
import sys
from pathlib import Path
from bond_cashflow import ledger
from entitlement_ledger import RedemptionBoundaryError


def compare_cases(bundle):
    results = []
    ids = set()
    for case in bundle['cases']:
        cid = case['id']
        if not cid or cid in ids:
            raise ValueError('redemption case IDs must be nonempty and unique')
        ids.add(cid)
        row = {'id': cid, 'name': case['name']}
        try:
            row.update(outcome='calculated', result=ledger(case['input']))
        except RedemptionBoundaryError as exc:
            row.update(outcome=('ineligible_trade' if exc.code == 'after_last_trading_date'
                                else 'needs_transfer_review'),
                       code=exc.code, sale_id=exc.sale_id, explanation=str(exc), evidence=exc.evidence)
        results.append(row)
    return {'version': '0.2.1', 'case_note': bundle['case_note'], 'cases': results}


if __name__ == '__main__':
    source = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    print(json.dumps(compare_cases(source), ensure_ascii=False, indent=2))
