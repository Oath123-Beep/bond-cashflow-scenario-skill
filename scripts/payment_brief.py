"""Print the dated payment decision without dumping the full evidence ledger."""
import argparse
from decimal import DecimalException
import json
from pathlib import Path

from portfolio_compare import analyze


def brief(report):
    lines = [f'固定利率债券｜指定方案复算 v{report["version"]}（人民币元）',
             f'{report["as_of"]} 至 {report["analysis_through"]}。' + report["assumption"],
             "每次只改一个付款日的合计支出，其余支出和收入固定。上限不能同时使用。"]
    for key, case in report["timing"].items():
        lines.append("\n" + ("同日先收后付" if key == "receipts_first" else "同日先付后收"))
        feasible = case["all_paid_on_time"]
        lines.append("全部按期：" + ("待核" if feasible is None else ("、".join(feasible) or "无")))
        for name, plan in case["plans"].items():
            lines.append("\n" + name)
            if plan["unresolved"]:
                lines.append("仅列已入账部分，暂不推算上限：" + "；".join(plan["unresolved"]))
            else:
                lines.append(f'最少增补期初现金 {plan["minimum_extra_opening_cash"]}；'
                             f'期末现金 {plan["closing_cash"]}；期末未付 {plan["outstanding_at_end"]}。')
            limits = {x["date"]: x for x in plan["payment_limits"] or []}
            for row in plan["payment_days"]:
                day = row["date"]
                line = f'{day}  应付 {row["requirement"]}，当期缺口 {row["uncovered_requirement"]}'
                if day in limits:
                    lim = limits[day]
                    if lim["status"] == "prior_shortfall":
                        line += f'；{lim["binding_date"]} 已逾期，改当日支出不能消除历史缺口。'
                    else:
                        line += f'；截至当日上限 {lim["through_date_limit"]}，'
                        if lim["status"] == "other_payments_insufficient":
                            line += "即使当日不支出，全程仍有缺口。"
                        else:
                            line += f'全程上限 {lim["all_deadlines_limit"]}（约束日 {lim["binding_date"]}）。'
                lines.append(line)
            for o in plan["obligations"]:
                if o["shortfall_when_due"] != "0.00":
                    settled = o["fully_paid_date"] or "期末仍未付清"
                    lines.append(f'补付核查 {o["id"]}：到期 {o["due_date"]}，结清 {settled}。')
    lines.append("\n本表按给定持仓、全价、费用和资金日期测算；不代表真实成交或账户到账。")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="输出组合付款对照简报")
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        result = analyze(json.loads(args.input.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, DecimalException) as exc:
        parser.error(f"请检查组合输入 {exc}")
    print(brief(result))


if __name__ == "__main__":
    main()
