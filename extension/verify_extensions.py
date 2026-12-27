"""Rebuild the two payment ledgers in integer cents for each scenario."""
import csv
from collections import Counter
from decimal import Decimal
from pathlib import Path

if not __debug__:
    raise SystemExit("Run Python without -O to enable the numeric checks.")

def cents(value):
    result = Decimal(value) * 100
    assert result == int(result), value
    return int(result)

def ledger(plan, initial, h1, h2):
    # Sold face is 4,000. A sells bond 2 and B sells bond 1.
    price, july, december = ((9800-h2, 94000, 177600) if plan == "a"
                             else (9850-h1, 86480, 185000))
    net = 40*price - 2000
    balance = initial
    peak = 0
    result = {"net": net}
    for event, flow in (("coupon",185000), ("first",-300000), ("sale",net),
                        ("feb",-500000), ("july",july), ("aug",-115000),
                        ("coupon",december), ("dec",-180000)):
        balance += flow
        peak = max(peak, -balance)
        if event in ("feb", "aug", "dec"):
            result[event] = balance
    result["gap"] = peak
    return result

def verify(path):
    prices = [0, 5, 10, 15, 40, 50, 78, 79, 80, 100]
    wanted = {(c,h,h,"cash") for c in range(245000,255001) for h in (0,10)}
    wanted.update((250000,a,b,"price") for a in prices for b in prices)
    counts = Counter()
    with path.open(encoding="utf-8-sig", newline="") as source:
        for index, row in enumerate(csv.DictReader(source), start=2):
            c,a,b = [cents(row[key]) for key in ("initial","h1","h2")]
            key = (c,a,b,row["panel"])
            assert key in wanted, (index, "duplicate or unexpected condition", key)
            wanted.remove(key)
            for plan in ("a","b"):
                for field, value in ledger(plan,c,a,b).items():
                    assert int(row[field+plan]) == value, (index, field+plan, value)
            if row["panel"] == "price":
                ga,gb = int(row["gapa"]),int(row["gapb"])
                assert (ga,gb) == (max(0,40*b-1600),1520+40*a)
                counts["A" if ga<gb else "B" if gb<ga else "tie"] += 1
    assert not wanted, len(wanted)
    assert counts == Counter(A=93,B=6,tie=1)
    # Additional formula checks, outside the published 100 pairs.
    for h1 in (0,10,20):
        h2 = h1 + 78
        for plan in ("a","b"):
            assert ledger(plan,250000,h1,h2)["gap"] == 1520 + 40*h1
    print("20102 rows / 40204 payment paths verified", counts)

if __name__ == "__main__":
    verify(Path(__file__).with_name("extensions.csv"))
