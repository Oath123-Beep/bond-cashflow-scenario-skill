---
name: bond-cashflow-scenario
description: 根据公开债券条款与持仓情景，分析部分出售后的票息和本金归属、客户资金可用时间及分期缺口，适用于中文金融课程研究。
---

# 固定利率债券组合的分期资金缺口与压力情景分析

第三周增补版 v0.2.1。根据项目说明书的十周计划，扩展部分出售权益，并实现自动日历、独立客户资金可用日、同日顺序和自动补付。

## 使用范围

采用人民币、固定票息、一次还本和无新增买入的持仓模型。GK25DDH2案例使用公开条款与模拟持仓；其发行对象为专业机构投资者。分析采用按约兑付假设，融资、税务和违约留待扩展。

## 工作流程

1. 确认观察日、分析期限、期初现金和持仓。将公开条款、用户资料与情景假设分别标注来源和日期；后取得的Wind数据作为后续观察。
2. 阅读[方法说明](references/week3-method.md)与[证据索引](references/week3-evidence.md)。逐期整理付款日、登记日、登记持仓变更和客户资金可用日。登记早于观察日时，提供历史登记持仓快照。
3. 新分析使用`schema_version=3`，参照[完整输入](examples/week3-single-sale.json)。每笔资料保留id、来源和状态；未知日期填null与unknown，模拟日期标scenario。
4. 运行`python scripts/bond_cashflow.py ledger INPUT.json`。核对票息权益、剩余本金、出售回款与持仓。权益未知时列示范围，现金账暂不计入该笔回款。
5. 用2026上交所本地日历检查交易日、推导前一交易日或辅助顺延。超出覆盖期返回unknown。交收与客户资金日期分别提供，支出日期按原付款约定保留。
6. 设置`same_day_order`为receipts_first、requirements_first或unknown；unknown输出两套日级分支。设置`arrears_policy`为none或oldest_first，后者按最早到期优先补付，同日按id排序。
7. 出售收入按每百元全价、面值和费用计算，全价已含应计利息。现金、面值、费用和支出输入到分；每笔换算结果用Decimal舍入后入账。
8. 运行`python scripts/compare_scenarios.py INPUT.json`比较方案，保持持仓、期初现金、合同现金流与需求一致，调整sales及显式列出的同日或补付政策。
9. 报告依次列出主要结果、输入依据、权益明细和现金账，分别解释历史到期缺口、期末未付与补付。输出含incomplete或indeterminate时，说明仍缺哪些资料及其影响。
10. 运行`python scripts/verify_week3.py`复现示例与检查，读取examples/results中的记录。

## 本金登记的处理

对适用上交所普通公司债券到期安排的案例，显式填写`redemption_trading_rule`及来源。程序以兑付登记日检查最后交易日，超过该日期返回`after_last_trading_date`。登记截止后才转出持仓，返回`principal_transfer_review_required`，提示核对交收与权益转付安排。

登记后持有的本金按历史登记快照计算，客户资金可用日决定入账。运行`python scripts/compare_redemption.py examples/week3-redemption-cases.json`复现八个情景。详见[本金登记对照](references/week3-redemption.md)。

## 旧输入与后续工作

旧JSON保留legacy接口，按付款日截止模型复现早期案例。迁移至新模型时补全登记日期、资金可用日与证据状态。

第4至10周继续按[ROADMAP](ROADMAP.md)推进数据缺失处理、压力情景、交易约束和QuantLib对照。当前现金流由用户整理输入，行情和账户资料由外部提供。

## 文档入口

- [README](README.md)：运行命令和结果。
- [VALIDATION](VALIDATION.md)：检查项目与验证记录。
- [第二周研究](references/week2-rules-and-dates.md)：交易、交收与资金可用规则。
- [条款档案](references/bond-case-gk25ddh2.md)：债券条款与出处。
- [旧接口说明](references/method-and-data.md)：price和legacy输入。
