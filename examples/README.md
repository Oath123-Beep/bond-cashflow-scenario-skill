# 示例说明

## 第八周

v0.7.1：[付款简报](results/week8-payment-brief.txt) · [如何读两种上限](../references/week8-review.md)。

[两券案例](week8-portfolio.json)的两种方案分别出售二期和一期面值4,000元。[三券案例](week8-three-bonds.json)另加测试券 SIM-3，甲方案拆成两笔，每笔2,000元。运行 `python scripts/input_review.py examples/week8-portfolio.json`，核对[各付款日及后续本息](results/week8-portfolio-result.json)。[输入字段与来源](../references/week8-portfolio.md)

## 第七周

[付款优先级示例](week7-payment-priority.json)中，4,350元用于两笔合计5,000元的支出。查[本期票息资料](week7-coupon-evidence.json)可区分合同日、推算登记日与实际到账。三组边界的[QuantLib对照](results/week7-quantlib.json)同时列出净款和到期缺口。

[临界收益率输入](week7-boundary.json)固定一笔4,000元面值的模拟出售，搜索区间为0%至8%。[基准输出](results/week7-boundary-result.json)列出售价、净款及按期支付额；[情景核验](results/week7-verification.json)列出其他成交量、折价、费用及到账顺序的结果。

## 第六周

[基础订单](week6-order.json)接续第五周两笔支出。输入中明确列出模拟账户、申报量、成交量、费用和可用日。[回报复盘](week6-record.json)使用合成成交记录练习核对。两者使用不同的付款清单。

[43组情景](week6-cases.json)逐项列出相对基础输入的变化及预期输出。输入 `python scripts/verify_week6.py --case "四千元费用未定"`，可查每笔费用待核时的覆盖边界。

[零成交原单](week6-zero.json)及[申报时已过期的合成报价](week6-quote.json)可以直接运行。运行情景“票息三月到账”，可查12月15日与次年2月26日各少付多少，以及3月1日尚欠多少。

## 第五周

[week5-input.json](week5-input.json)包含两笔支出、单笔出售、模拟收益率及中债历史节点。[完整结果](results/week5-results.json)列出20组利率与折价组合，另列低价出售、延迟到账和历史国债曲线三个对照。[核验摘要](results/week5-verification.json)给出复算项目。

## 第三周输入与输出

| 文件 | 用途 |
|---|---|
| week3-base.json | 公共现金与持仓基准 |
| week3-single-sale.json | 一笔出售的完整账本 |
| week3-entitlement-comparison.json | 登记日前、当日及之后的权益比较 |
| week3-timing-comparison.json | 客户资金可用日、同日顺序和补付比较 |
| week3-redemption-cases.json | 本金登记与到期兑付八情景 |
| results/ | 程序生成的账本、比较结果和验证日志 |

运行`python scripts/verify_week3.py`重建输出。所有持仓、需求、报价、费用及未来登记和账户日期均为模拟，债券条款的出处见[条款档案](../references/bond-case-gk25ddh2.md)。

2027年12月13日付款、12月10日登记，以及2028年12月8日登记用于展示后续权益，相关年度日历待核验。超过分析截止日的现金流只列权益，待进入分析期且资金可用时入账。

## 课件定价例题

面值1,000元，2年期，票息10%，每半年付息，年化名义收益率12%且半年复利。四期现金流为50、50、50、1,050元：

P = 50/1.06 + 50/1.06² + 50/1.06³ + 1050/1.06⁴ ≈ 965.35元。

price.json将现金流换算为每百元面值的5、5、5、105元。脚本结果与课件一致。

## 前两周基线

cash-plan.json使用模拟债券和支出建立现金账。real-bond-scenario.json采用GK25DDH2公开条款，模拟持仓100,000元、期初现金2,500元，假设2026-12-11收到票息1,850元。第一笔支出3,000元后余1,350元，2027-03-01第二笔支出5,000元，缺口3,650元。

scenario-comparison.json比较持有、及时出售、延迟到账和价格压力。旧文件走legacy接口，新登记权益案例使用schema_version=3。完整字段见[方法说明](../references/week3-method.md)。


## 第四周资料核查

`week4-input.json`为新入口示例，`week4-cases.json`为14个受控信息情景。使用第三周单笔出售参数，另设12月15日支出5,000元；及时到账结余4,230元，资金可用日未知时已知现金缺口650元。该付款清单与原两笔支出例不同，原例数值保持。

此处用合成价格、报价和成交回报检查字段，Wind原表保存在本地。运行`python scripts/input_review.py examples/week4-input.json`，完整复现使用`python scripts/verify_week4.py`。


## 第四周完善版

新研究从week4-reviewed-input.json开始，包含来源索引。week4-real-evidence.json串联前期公开条款与Wind核查，记录后取得的信息。week4-enhanced-cases.json提供21个补充情景，结果见results/week4-enhanced-results.json。旧14情景保留，报价例补齐了本版新增的关联字段。

## 第四周v0.3.2

`week4-final-cases.json`保存18个回报、来源和行情质量情景，`week4-record-input.json`提供完整合成成交回报。新增结果位于`results/week4-final-results.json`。两者均经第四周入口核查，原示例的金融参数保留。
