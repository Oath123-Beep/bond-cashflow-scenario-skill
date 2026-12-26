# 第八周补充｜多期付款和 244356.SH 对照

本页保留早期版本的方法与当时的资料状态。个券行情、二期付息和2027年交易日以[12月26日核验](current.md)为准。

## 多期付款

八种条件使用第八周原来的两券、同一账户和四笔支出。甲出售 244356.SH，乙出售 243450.SH。每一行的成交面额、过户和到账都是课程情景。加息 50bp 及额外折价 5% 的全价，由各券剩余本息的现值比传导到原全价。每笔成交费用仍取 20 元账户总额。[上证发〔2026〕110 号第二条](https://www.sse.com.cn/lawandrules/sselawsrules2025/charge/c/c_20261122_10838643.shtml)延续 2027、2028 年普通公司债现券交易经手费减免，账户总额另核。

期初现金加截止前收到的本息和卖券款，先偿还已到期的旧账。其余可付当期。迟到款能补旧账，但不会改动按期实付。零成交不记出售、不扣本例费用，仍保留原本息。收付顺序在同一天整体切换，未给具体钟点。同日两类资金各有不同到账时间的复杂样本需另外录入。

- [八种情景总览](../examples/results/alm-overview.csv)
- [付款节点与补付](../examples/results/alm-deadlines.csv)
- [逐笔本息权益](../examples/results/alm-rights.csv)
- [完整 ALM 结果](../examples/results/week8-alm.json)
- [原第八周案例](week8-portfolio.md)
- [Bloomberg ALM 公开介绍](https://professional.bloomberg.com/solutions/buy-side/asset-liability-management/)是现金流匹配和压力情景的方法参考。

## 单券对照

244356.SH 起息于 2025-12-11，票息 1.85%，按年付息，到期一次还本。合同名义付息日为 2026–2028 各年 12 月 11 日。2027-12-11 是周六，例中顺延为 12 月 13 日。未来日期须查实际交易日历。首期付息日前一个交易日的收市登记确定归属，2026-12-10 按合同和官方日历推导。未查到当期付息公告。交收时刻和账户记录未取得，截止前后指假设过户。

价格使用同一组输入：估值日即模拟交收日，2% 年收益率、年复利、365 天不计闰日，交收日的给付款项不计入买方现金流，登记后除去 2026 年的票息。净价由全价减应计得到。登记截止后，买方应计扣去当期票息。逐笔对照日期、票息、到期本金。价格及应计误差目标 ≤0.0001 元／百元，反算收益率 ≤0.01bp，修正久期 ≤0.0001 年。两种算法各用对方的价格反算，与起始收益率复核。

- [发行公告 PDF 第 5 页，一（十一）至（十八）](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2025-12-08/244356_20251208_898I.pdf#page=5)
- [发行人年度报告 PDF 第 14 页](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-04-30/243450_20260430_JCVN.pdf#page=14)
- [债券受托报告 PDF 第 16 页](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-06-25/244356_20260625_59I1.pdf#page=16)
- [上交所 2026 年休市安排](https://www.sse.com.cn/disclosure/dealinstruc/closed/c/c_20251222_10802510.shtml)
- [QuantLib](https://www.quantlib.org/download.shtml)
- [保存的逐项输出](../examples/results/week9-gk25ddh2-quantlib.json) · [逐项 CSV](../examples/results/quantlib-compare.csv)

## 复算

~~~sh
python -X utf8 scripts/portfolio_alm.py
python -X utf8 scripts/quantlib_real_bond.py
python -X utf8 scripts/verify_continuation.py --with-quantlib
~~~

单券需要 QuantLib==1.44。省略最后一条的参数时，仍核对 ALM 和四张保存表，但不会重跑单券。原第八周的 input_review 和 payment_brief 入口继续用原 JSON。
