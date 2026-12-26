"""Recreate the frozen teaching examples, or compare them with the stored CSVs."""
import argparse
from copy import deepcopy
import csv
from decimal import Decimal as D, ROUND_HALF_UP
import io
import json
from pathlib import Path

from order_review import analyze
from yield_boundary import analyze as solve

EX = Path(__file__).resolve().parents[1] / "examples"


def load(filename):
    return json.loads((EX / filename).read_text(encoding="utf-8-sig"))


def cash(x):
    return x.quantize(D(".01"), rounding=ROUND_HALF_UP)


def generate():
    source = load("week7-boundary.json")
    payment = solve(source)["payment"]
    info = source["order_input"]["review_input"]["ledger_input"]
    bond = info["bonds"][0]
    face0 = D(bond["face_held"])
    rate = D(next(x["amount_per_100"] for x in bond["cashflows"] if x["id"] == "coupon-2027"))
    start, due = map(D, [payment["cash_before_sale"], payment["due_amount"]])
    price = next(x["sale_price"] for x in load("results/week5-results.json")["grid"]
                 if x["shock_bp"] == "50" and x["haircut_pct"] == "5" and x["group"] == "原案例")
    rows = [["课程情景（非成交记录）","付款日","付款前原有现金","申报面值","模拟成交面值","每百元全价","账户总费用",
             "卖券净款","截止前可用卖券款","应付","准时实付","到期缺口","首次缺口日期","扣款后当刻余额",
             "当日结束现金","剩余本金权益","下一次模拟票息","现金核差","负债核差","对照原账本"]]
    for name, face, quote, fee, when in [
        ("基准：收款在先",4000,"98",20,"on"),
        ("总费用零",4000,"98",0,"on"),
        ("总费用四十",4000,"98",40,"on"),
        ("全价恰好足额",4000,"91.75",20,"on"),
        ("全价低一分",4000,"91.74",20,"on"),
        ("加息50bp并折价5%",4000,price,20,"on"),
        ("加息折价且回款迟到",4000,price,20,"late"),
        ("部分成交",3000,"98",20,"on"),
        ("同日付款在先",4000,"98",20,"after"),
        ("三月一日才可用",4000,"98",20,"late"),
        ("有报价未成交",0,"98",0,"on"),
    ]:
        req = deepcopy(source["order_input"])
        req["order"]["fees"]["total"] = str(fee)
        if face == 0:
            req["order"]["execution"] = "unfilled"
        data = req["review_input"]["ledger_input"]
        data["same_day_order"] = "requirements_first" if when == "after" else "receipts_first"
        sale = data["sales"][0]
        sale.update(face=str(face), dirty_price_per_100=quote, fee=str(fee))
        if when == "late":
            sale["customer_available_date"]["date"] = "2027-03-01"
        ev = req["review_input"]["information"]
        ev["evidence_registry"][0]["raw_value"] = quote
        ev["sale_evidence"]["sale-1"]["assumption"] = name
        order = analyze(req)
        ref = order["cash"]
        net = cash(face*D(quote)/100)-fee
        usable = net if when == "on" else D("0.00")
        paid = min(start+usable, due)
        gap, after = due-paid, start + usable - paid
        close = after + (net if when == "after" else 0)
        rem = face0-face
        coupon = cash(rem*rate/100)
        if not ref or order["blocking"] or (
                D(ref["due_paid"]),D(ref["due_gap"]),D(ref["due_closing_cash"]),
                D(ref["holdings"][0]["registered_face_at_horizon_close"])) != (paid,gap,close,rem):
            raise AssertionError((name, ref, order["blocking"]))
        rows.append([name, payment["payment_date"], start, req["order"]["requested_face"], face, quote,
                     fee, net, usable, due, paid, gap, payment["payment_date"] if gap else "无",
                     after, close, rem, coupon, start + usable - paid - after, due - paid - gap, "一致"])
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="仅重建模拟付款表；不改任何真实对照模板")
    args = parser.parse_args()
    out = EX / "results/alm-compare.csv"
    rows = generate()
    buf = io.StringIO(newline="")
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    expected = buf.getvalue().encode("utf-8-sig")
    if args.write:
        out.write_bytes(expected)
    if out.read_bytes().decode("utf-8-sig").splitlines() != expected.decode("utf-8-sig").splitlines():
        raise ValueError("模拟付款表和原账本不一致")
    print(json.dumps({"simulation_rows":len(rows)-1,"ledger_matches":len(rows)-1,
                      "due_gaps":[str(row[11]) for row in rows[1:]]},ensure_ascii=False))


if __name__ == "__main__":
    main()
