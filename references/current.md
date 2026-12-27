# 全价、付息与日期复核

本次只用学校 Wind 全价导出表核对个券行情。按 B3 代码和 B4 简称核对工作表。读 E 列未复权收盘全价、F 列成交量和 G 列全价成交额。空白留作缺报，零值按该字段的零记录处理。早期字段留作历史复算。两档买价另由课程情景设定。

2026年1月5日至10月27日为观察期。10月28日至12月18日单列，12月21日只有全价，量额均缺。观察日之后的公告用来事后复核。交易日历只判断开市和登记日期，客户可用时刻取自账户或情景。

模型按票息乘已过天数除以365计算2026年应计，与 QuantLib 固定票息逐日核对。不含当日与含当日相差一天日息，扣除后分别得到两种倒算净价。原表没有净价、独立应计、笔数或到期收益率。

相邻两日量额同时为零时，比对全价增量与两种日期间隔对应的票息。A 用观察日间隔，B 用各自下一交易日之间的间隔。跨付息窗口的日期对排除，容差为每百元0.0001元。序列整体平移一天的应计在差分中抵消，绝对计息口径仍有多种可能。

[二期付息公告](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-12-03/244356_20261203_MENN.pdf)确认2026年12月10日登记、11日付息，每手税前18.50元。[上交所休市通知](https://www.sse.com.cn/disclosure/announcement/general/c/c_20261223_10841920.shtml)列出2027年开市安排。2028年仍按情景顺延。交易所[经手费减免](https://www.sse.com.cn/lawandrules/sselawsrules2025/charge/c/c_20261122_10838643.shtml)与客户支付的全部费用分列。

当前命令行市场日历和 latest.py 采用2027年休市表。早期回归示例保留2026年信息边界。调用库时，用 market_calendar.current_calendar() 上下文选择更新日历。

~~~text
python -m pip install -r requirements-review.txt
python -X utf8 scripts/latest.py
python -X utf8 scripts/verify_week9.py
python -X utf8 scripts/market_calendar.py following 2027-12-11
~~~

原表另存本地。将下行文件名换成原表路径，输出目录选空目录。

~~~text
python -X utf8 scripts/wind_review.py "WIND 全价.xlsx" --out local-review
~~~

登记日查付息公告，收盘全价和量额状态查本地行情表。全价表的逐日数值不随公开仓库分发。

## 五种组合与成交条件

~~~text
python -X utf8 scripts/verify_week10.py
python -X utf8 scripts/decision.py
python -X utf8 scripts/request_cash.py examples/updated-portfolio.json --text "明年2月26号要用5000块" --reference 2026-10-27 --policy examples/market-cost.json
~~~

上例先预览。核对付款表后在原命令末尾加 --confirm。可用 --reply "每笔费用4.80元" 补充条件。与只按中间全价成交的情景比较时，去掉 --policy。缺少报价量时先核实可成交面额。

decision.py 默认比较原课程持仓，固定卖出4,000元面额。换组合时同时传入 --portfolio、--policy 和 --total。shocks_by_bond_1_and_2_bp 各列为一期冲击基点、二期冲击基点、方案、净回款、最低增补和首缺日。分券冲击采用原全价，两档成交单独计算，费用只扣一次。原案例与更改付款表的结果分开阅读。


[两套价格的费用上限与反例](final.md)
