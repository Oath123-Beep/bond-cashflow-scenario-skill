# 周五能帮我们辨别应计天数吗？

以 244356.SH 为例，10 月 27 日是周二。计到当天，或计到下一交易日的前一天，都会算到周二。周五后隔着周末，两种算法才相差两天。

| 2026 年观察日 | 模型天数 | A 含当日 | 下一个交易日 | B 不含下一交易日 | A、B 相差天数 |
| --- | ---: | ---: | --- | ---: | ---: |
| 10 月 23 日 | 316 | 317 | 10 月 26 日 | 319 | 2 |
| 10 月 27 日 | 320 | 321 | 10 月 28 日 | 321 | 0 |
| 10 月 30 日 | 323 | 324 | 11 月 2 日 | 326 | 2 |

年票息 1.85 元，每百元日息为 1.85 / 365。独立折现与 QuantLib 1.44 都按给定交收日计算，跳过闰日，使用 2% 年复利。交收日当天支付的本息从买方未来现金流中扣除。A、B 两列只比较历史字段的计息天数。

## 复核顺序

1. 从[发行公告第 5 页](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2025-12-08/244356_20251208_898I.pdf#page=5)核对起息日、付息频率与登记规则。从[年报第 14 页](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-04-30/243450_20260430_JCVN.pdf#page=14)核对利率，再查[上交所休市安排](https://www.sse.com.cn/disclosure/dealinstruc/closed/c/c_20251222_10802510.shtml)。
2. 运行 `python -X utf8 scripts/verify_week9.py`。检查原六组和新增两个周五。十月三个观察日的模型结果在[三日对照](../examples/results/week9-dates.json)，登记前后和跨闰日结果在[原六组对照](../examples/results/quantlib-compare.csv)。
3. 持有全价导出表时，运行 [行情核验](current.md)。对两个周五和周二分别列出候选应计和倒算净价。仅凭全价无法识别应计绝对值。

[二期付息公告](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-12-03/244356_20261203_MENN.pdf)确认2026年12月10日登记、11日付息，每手税前18.50元。[上交所休市通知](https://www.sse.com.cn/disclosure/announcement/general/c/c_20261223_10841920.shtml)列出2027年开市安排。2028年仍按情景顺延。交易所[经手费减免](https://www.sse.com.cn/lawandrules/sselawsrules2025/charge/c/c_20261122_10838643.shtml)与客户支付的全部费用分列。
