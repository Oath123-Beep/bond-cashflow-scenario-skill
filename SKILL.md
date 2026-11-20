---
name: bond-cashflow-scenario
description: 整理固定利率债券条款、报价和资金需求，核对资料对应关系，分析部分出售后的本息权益与分期现金缺口；适用于课程研究和条件情景比较。
---

# 固定利率债券分期现金分析

第四周完善版v0.3.2。先核对资料，再计算现金流，最后说明哪些信息会改变结论。范围为人民币、固定票息、一次还本、无新增买入和按约兑付的持仓模型。

## 分析入口

参照[完整输入](examples/week4-reviewed-input.json)填写ledger_input和information，运行：

```sh
python scripts/input_review.py INPUT.json
```

先读[第四周方法](references/week4-method.md)。登记、资金可用日和补付规则见[第三周方法](references/week3-method.md)。新方案统一经过资料核查入口，旧ledger及compare_scenarios命令用于历史复现和底层计算。

## 整理资料

1. 明确研究问题、观察日、分析期限、期初持仓、现金及支出。未来现金覆盖从期初条件出发，持有期收益另需成本和期间收支。
2. 分别记录每期登记日、持仓变更、交收日和客户资金可用日。未知日期填写null及unknown，模拟日期填写scenario；历史登记权益附持仓快照。
3. 价格采用人民币每百元全价，记录kind、use和来源。历史价格作为情景输入时保留原类型；净价先与同日应计利息核对。
4. 报价按报价方bid方向核对数量和有效时点；成交回报按客户视角sell核对方向、券码、价格、数量、交易日、市场、结算方式和结算日。日期冲突按回报原件核对，客户资金可用日独立提供。
5. 来源索引保存原字段、原值、单位、位置和真实取得时间，以source_ref关联售价。已知适用范围填写scope，生效期间填写effective_from及effective_to；更正记录用supersedes关联旧资料。后取得资料列为后续观察。
6. 出售状态使用allowed、prohibited或unknown，资格、持仓限制与交易路径可分项填写。比较解除限制后的结果时，说明counterfactual_assumption。
7. 有行情质量记录时填写market_observation，保留数据日期、最近成交日、成交笔数与填充方式。成交笔数未知填null；零成交仍保留原价格字段。

## 解释结果

先写主要现金结果，再用conclusion_table说明依据与待补项。表中的source_ids指向source_review中的资料；只有文字来源的输入保留相应标识。

- ledger_result给出完整方案，分别说明到期缺口、期末未付与后续补付。
- partial_result单列期初现金和本息，保留出售面值及登记影响；完整覆盖待核对回款。期初资源或持仓依据存在冲突时，先处理这些冲突。
- price_evidence逐笔显示报价或回报对应情况、出售条件及行情质量。结果属于给定条件下的分析，实际交易和客户到账以相应记录核对。
- source_review保留资料元数据、原值对应和换算结果。原始Wind表及账户凭证保留本地，公开示例采用公开条款和合成交易参数。
- information_priorities按问题排列补充顺序；分析付款能力时优先核对回款金额、权益和客户资金可用日。

## 核对与后续安排

运行`python scripts/verify_week4.py`复现[验证记录](VALIDATION.md)。本版144项检查、53个资料情景和10组命令行通过，原六组示例保持一致。

[GK25DDH2条款档案](references/bond-case-gk25ddh2.md)记录专业机构投资者范围。2027年以后交易日历及个券资金日期按取得的公告补充。[十周计划](ROADMAP.md)以Word为准，第五周继续研究利率变化与出售折价。
