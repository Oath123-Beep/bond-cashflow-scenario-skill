---
name: bond-cashflow-scenario
description: 根据固定利率债券条款、持仓和支出，核对部分出售后的本息权益和资金缺口。适用于比较成交面额、费用、到账日、利率与折价，或反推一笔支出能按时付清的模型收益率边界。
---

# 固定利率债券分期现金分析

第七周 v0.6.0，2026年12月6日。按登记持仓算本息，按客户资金可用日核对每笔支出。案例采用人民币固定票息债券，假定按约付息、到期一次还本。

## 指定付款日的临界收益率

读取[完整订单与收益率区间](examples/week7-boundary.json)，运行 `python scripts/yield_boundary.py examples/week7-boundary.json`。将用户指定的年收益率上下限、固定折价填入 `boundary`。核对假设成交面值、固定总费用、基准全价来源、付款日及客户可用日。[计算口径与字段](references/week7-boundary.md)

先报付款日和区间，再报始终足够、始终不足、存在边界或输入不足。出现边界时并列最后能付清和首次出现缺口的两个收益率、净款与缺口。顺序未知时读取两个分支；条件影响结论时说明需要哪项账户资料。交易规模不合规时注明被拒的指令及无出售缺口。分析结果采用模型年收益率。

## 一笔出售能否支持付款

1. 用户给出指定出售方案时，先确定付款日、账户、券码、申报方式与面额。读取[订单示例](examples/week6-order.json)和[数量与费用口径](references/week6-order.md)。本周规则用于上交所GK25DDH2。记录申报时的账户可售余额及快照后的新增占用。
2. 将拟申报面值填入 `order.requested_face`，成交或假设成交面值填入 `review_input.ledger_input.sales[0].face`。有回报时同步核对原始数量、账户、方向及交收日。未成交填 `execution=unfilled`、成交面值填0；分析假设交易选 `scenario`。对方只接部分数量时保留原申报量。
3. 在项目根目录运行 `python scripts/input_review.py INPUT.json`，其中 `order_version` 为1。从 `quantity_check`、`available_face` 和 `pending_checks` 查申报数量、可售余额及待核事项，另列费用依据。原单不合规时沿用无出售账本，另拟数量时单列情景。
4. 对付款人报告付款日前可用净款、到期缺口、期末未付及登记面值。区分指令通过、成交证据和资金到账。若仅知同日收付，列出两种先后顺序；若费用未知，采用报告中给出的同日费用上限及其假设。
5. 引用模拟结果时给出全价、费用、可用日及模拟账户条件。历史回报有冲突时复核原回报；用 `without_this_sale` 查看同一持仓在不出售时的付款情况。

### 报价过期和票息晚到账

按 `order.submitted_at` 核对买方报价是否已经取得且仍然有效。报价已过期，列出重新询价事项及无出售缺口；若用户要比较原价，把 `scenario_cash_at_input_price` 标为假设按原价成交。分别标明申报状态、成交量和付款前可用净款。

票息跨过支出日时，按 `cash.payment_history` 逐日列当日新增缺口和累计未付。多卖一档时，同时列当天增加的净款、按下一登记日持仓计算的票息及到期本金。[六周案例对照](references/week6-review.md)

## 利率和折价压力

用户询问利率变化或让价后能否按期付款时，读取[第五周输入](examples/week5-input.json)，按[第五周方法](references/week5-method.md)核对本金、票息、登记权益、售价单位和资金日期。固定卖出面值和到账日，分别调整利率、折价，再比较两者同时变化的结果。检查回款迟到时，固定售价，只改客户资金可用日。

运行 `python scripts/week5_stress.py INPUT.json`。输入保留 `review_input` 和 `model` 两部分。给出年收益率、固定利差（基点）、平移幅度（基点）和折价（%），两条比较轴均含零。基准使用模拟全价，日期顺序和转让权益明确后计算；需要事后公开曲线对照时填写 `retrospective_curve`。缺曲线时仍可比较主案例。

报告同一付款日的出售净款、实付后余款和到期缺口，收款迟到时另报期末未付。逐项解释价格和回款变化，指出哪些日期与价格是模拟值。若全部组合缺口为零，要写出最低余款和能触发缺口的对照。国债曲线用于对照利率。核对实际交易时，查交易资格、有效报价和交割单。案例里的20元是模拟卖券费用。

## 单独核查输入资料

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

先列付款日、可用金额和缺口，再从 conclusion_table 查依据与缺少的资料。表中的source_ids指向source_review中的资料；只有文字来源的输入保留相应标识。

- ledger_result给出完整方案，分别说明到期缺口、期末未付与后续补付。
- partial_result单列期初现金和本息，保留出售面值及登记影响；完整覆盖待核对回款。期初资源或持仓依据存在冲突时，先处理这些冲突。
- price_evidence逐笔显示报价或回报对应情况、出售条件及行情质量。成交条件查交易回报，客户到账日查账户流水。
- source_review保留资料元数据、原值对应和换算结果。原始Wind表及账户凭证保留本地，公开示例采用公开条款和合成交易参数。
- information_priorities按问题排列补充顺序；分析付款能力时优先核对回款金额、权益和客户资金可用日。

## 复核

用 `python scripts/verify_week7.py` 复核收益率边界，用 `python scripts/verify_week6.py` 复算前六周。分别查阅[核验记录](VALIDATION.md)、[个券条款](references/bond-case-gk25ddh2.md)及[十周计划](ROADMAP.md)。
