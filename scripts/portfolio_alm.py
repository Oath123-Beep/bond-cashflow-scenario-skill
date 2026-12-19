"""Multiperiod A/B liquidity stresses on the unchanged W8 obligations."""
import argparse
from copy import deepcopy
from decimal import Decimal as D, localcontext
import json
from pathlib import Path

from entitlement_ledger import ledger_v3, money, out, iso
from portfolio_compare import analyze, check_offers, make_scenario, summary
from order_review import quantity_rule

EX = Path(__file__).resolve().parents[1] / "examples"
ZERO = D(0)


def stressed(offer, bond, shock_bp, haircut_pct):
    # Anchor to supplied per-100 dirty quote, not to an invented market yield.
    settle = iso(offer["settlement_date"]["date"],"settle")
    flows = [(D((iso(p["date"],"payment")-settle).days)/365,D(p["amount_per_100"]))
             for p in bond["cashflows"] if iso(p["date"],"payment")>settle]
    base_y = D("0.02")
    shock_y = base_y+D(shock_bp)/10000
    if not flows or shock_y <= -1 or not ZERO<=D(haircut_pct)<100:
        raise ValueError("不支持输入的折价、收益率或现金流")
    def pv(y):
        return sum(a/(1+y)**t for t,a in flows)
    return D(offer["dirty_price_per_100"])*pv(shock_y)/pv(base_y)*(1-D(haircut_pct)/100)


def replay(inputs, calc):
    # Separate numerical check of deadline phases using original cashbook events.
    initial = opening = D(inputs["initial_cash"])
    arrears=cumulative=peak=total_paid=total_receipts=total_due=ZERO
    first=None
    results=[]
    ordered=inputs["same_day_order"]=="receipts_first"
    for row in calc["rows"]:
        sale,contract,due=map(D,(row["sale_proceeds"],row["contractual_cashflow"],row["requirement"]))
        today=sale+contract
        assert D(row["opening_cash"])==opening
        incoming_before_cutoff=today if ordered else ZERO
        incoming_after_cutoff=today-incoming_before_cutoff
        prior_paid=min(arrears,opening+incoming_before_cutoff)
        spendable=opening+incoming_before_cutoff-prior_paid
        paid=min(due,spendable)
        gap=due-paid
        cutoff_unpaid=arrears-prior_paid+gap
        after=spendable-paid+incoming_after_cutoff
        paid_after=min(cutoff_unpaid,after) if not ordered else ZERO
        final=after-paid_after
        end_arrears=cutoff_unpaid-paid_after
        peak=max(peak,cutoff_unpaid,end_arrears)
        cumulative+=gap
        if gap and first is None:
            first=row["date"]
        assert (D(row["paid_on_time"]),D(row["uncovered_requirement"]),D(row["closing_cash"]),
                D(row["outstanding_arrears"]),D(row["paid_late"]))==(paid,gap,final,end_arrears,prior_paid+paid_after)
        assert final==opening+today-paid-prior_paid-paid_after
        assert end_arrears==arrears+due-paid-prior_paid-paid_after
        results.append({"date":row["date"],"opening":out(opening),
                        "contract_by_deadline":out(contract if ordered else ZERO),
                        "sale_by_deadline":out(sale if ordered else ZERO),
                        "after_deadline_receipts":out(incoming_after_cutoff),
                        "prior_unpaid":out(arrears),"prior_paid_before":out(prior_paid),
                        "available_at_cutoff_after_prior":out(spendable),
                        "due":out(due),"paid_on_time":out(paid),"due_gap":out(gap),
                        "unpaid_at_cutoff":out(cutoff_unpaid),"paid_after":out(paid_after),
                        "all_late_paid_today":out(prior_paid+paid_after),"closing":out(final),
                        "unpaid_at_end_of_day":out(end_arrears),"sum_due_gaps":out(cumulative)})
        opening=final
        arrears=end_arrears
        total_paid+=paid+prior_paid+paid_after
        total_receipts+=today
        total_due+=due
    assert initial+total_receipts-total_paid==opening==D(calc["closing_cash"])
    assert total_due-total_paid==arrears==D(calc["outstanding_arrears"])
    assert cumulative==D(calc["total_uncovered_when_due"]) and first==calc["first_uncovered_date"]
    assert len([d for d in results if D(d["due"])])==len({r["date"] for r in inputs["requirements"]})
    return results,first,cumulative,peak


def simulate(fx, config):
    legacy=analyze(fx)["timing"]["receipts_first"]["plans"]
    held=check_offers(fx)
    outcomes=[]
    if len(config["cases"]) != len({c["id"] for c in config["cases"]}):
        raise ValueError("情景编号不可重复")
    for c in config["cases"]:
        entry={"status":"scenario","id":c["id"],"label":c["label"],"drivers":c,"plans":[]}
        for spec in fx["plans"]:
            original=make_scenario(spec,fx,held)
            model=deepcopy(fx["base"])
            model["same_day_order"]=c.get("same_day_order","receipts_first")
            if model["same_day_order"] not in ("receipts_first","requirements_first") or model["arrears_policy"]!="oldest_first":
                raise ValueError("日级对照须写明收付先后，欠款先到期先补付")
            bonds={b["id"]:b for b in model["bonds"]}
            if c.get("coupon_lag"):
                lag=c["coupon_lag"]
                b=bonds[lag["bond"]]
                f=next(x for x in b["cashflows"] if x["id"]==lag["cashflow"])
                f["customer_available_date"]={"date":lag["available"],"status":"scenario","source":c["label"]}
            sales=[]
            orders=[]
            for sale in original["sales"]:
                req=D(sale["face"])
                face=req if "filled_face" not in c else D(c["filled_face"])
                if not ZERO<=face<=req or (face and quantity_rule("协商",face,held[sale["bond_id"]])!="符合"):
                    raise ValueError("成交面额超出原指令或不符合本例整数步长")
                if c.get("sale_lag"):
                    sale["customer_available_date"]={"date":c["sale_lag"],"status":"scenario","source":c["label"]}
                if "shock_bp" in c or "haircut_pct" in c:
                    with localcontext() as context:
                        context.prec=36
                        px=stressed(sale,bonds[sale["bond_id"]],c.get("shock_bp",0),c.get("haircut_pct",0))
                    sale["dirty_price_per_100"]=format(px,".12f")
                    sale["price_source"]="原全价锚定，按该券模拟本息、ACT/365F和年复利传导利率与折价"
                if face:
                    sale["face"]=out(face)
                    sales.append(sale)
                orders.append({"bond":sale["bond_id"],"requested_face":out(req),"scenario_filled_face":out(face),
                               "execution":"no_fill" if not face else "partial_fill" if face<req else "full_fill",
                               "fee":sale["fee"] if face else "0.00",
                               "net":out(money(face*D(sale["dirty_price_per_100"])/100)-D(sale["fee"])) if face else "0.00",
                               "cash_available":sale["customer_available_date"] if face else None})
            model["sales"]=sales
            calc=ledger_v3(model)
            if calc["unknowns"]:
                raise ValueError("本组内部还有未知项；不得把未知成交或可用金额置为零")
            path,first,cumulative,peak=replay(model,calc)
            base=summary(calc,model)
            if c["id"]=="base":
                assert base==legacy[spec["name"]]
            # Cross-check each entitlement against the input registration cutoff.
            # A modeled sale after that cutoff cannot reduce this coupon.
            for right in base["entitlements"]:
                bid=right["bond_id"]
                record=right["record_date"]["date"]
                flow=next(x for x in bonds[bid]["cashflows"] if x["id"]==right["cashflow_id"])
                if right["eligible_face"] is None or record is None:
                    raise ValueError("权益记录不足；不得按确定金额生成付款对照")
                face=D(flow["registered_face_snapshot"]) if "registered_face_snapshot" in flow else held[bid]
                if "registered_face_snapshot" not in flow:
                    for sale in sales:
                        if sale["bond_id"]!=bid:
                            continue
                        transfer=sale["ownership_transfer_date"]["date"]
                        if not transfer:
                            raise ValueError("过户日期未知；不能确认本息权益")
                        if transfer<record or (transfer==record and sale["transfer_timing"]=="before_close"):
                            face-=D(sale["face"])
                assert D(right["eligible_face"])==face
                assert D(right["amount"])==money(face*D(flow["amount_per_100"])/100)
            assert {x["bond_id"]:x["net_proceeds"] for x in calc["sale_details"]}=={
                x["bond"]:x["net"] for x in orders if x["execution"]!="no_fill"}
            if c["id"]=="no-fill":
                assert not calc["sale_details"] and all(x["fee"]=="0.00" for x in orders)
            entry["plans"].append({"name":spec["name"],"same_day_order":model["same_day_order"],
                                   "orders":orders,"first_gap":first,"sum_due_gaps":out(cumulative),
                                   "peak_unpaid":out(peak),"unpaid_at_end":calc["outstanding_arrears"],
                                   "cash_at_end":calc["closing_cash"],"cash_path":path,
                                   "obligations":calc["obligations"],"rights":base["entitlements"],
                                   "remaining_positions":base["positions"],"calendar_unverified":base["calendar_unverified"],
                                   "opening_buffer":base["minimum_extra_opening_cash"],"reconciled":True})
        outcomes.append(entry)
    return {"version":"0.8.0","mode":"portfolio_multiperiod_alm","unit":"CNY",
            "as_of":fx["base"]["as_of"],"through":fx["base"]["analysis_through"],"layout":config["layout"],
            "assumptions":config["assumptions"],"scenarios":outcomes,
            "checks":{"plan_runs":sum(len(c["plans"]) for c in outcomes),
                      "verified_deadlines":sum(1 for c in outcomes for s in c["plans"] for r in s["cash_path"] if D(r["due"])),
                      "checks":["逐日现金守恒","逐日欠款守恒","到期金额与实付对齐","逐笔登记权益","第八周基准逐项不变"]}}


def main():
    cli=argparse.ArgumentParser(description="第八周两券 A/B：多期 ALM 压力对照")
    cli.add_argument("baseline",nargs='?',type=Path,default=EX/"week8-portfolio.json")
    cli.add_argument("config",nargs='?',type=Path,default=EX/"week8-alm-config.json")
    args=cli.parse_args()
    def read(f):
        return json.loads(f.read_text(encoding="utf-8-sig"))
    print(json.dumps(simulate(read(args.baseline),read(args.config)),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
