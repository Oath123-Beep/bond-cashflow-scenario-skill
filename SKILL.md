---
name: bond-cashflow-scenario
description: 用中文描述固定利率债券持仓和付款需求，核对日期、报价、交易费用与资金成本。可求按期付款的最低出售面额、按总面额枚举出售组合、比较逐档净款与期末资产，核对本息归属、按期付款和补付，或反推单笔出售的最低全价与临界收益率，复核应计天数与 QuantLib 定价。
---

# 固定利率债券分期现金分析

第十周 v1.4.1　2026 年 12 月 26 日

分析新数据时，先核对券码、日期与单位。第四周旧字段仅供回放。把收盘全价、模型估值和模拟卖价分别列示，并注明日期。 [数据来源与复算方法](references/inputs.md)

运行 `python scripts/readiness.py` 查看[委托日期、部分成交与资金成本](examples/results/readiness.json)。若买量不足，先计算付款日缺口，再比较预留现金、借款或增加出售量。

交易日和过户日按交易所日历核对，交收日另查结算路径。客户能用钱的日期单独输入。2028年的顺延日期按情景列示。表格中保留零成交与缺报的差别。

问“最少卖多少”时，使用 `scripts/request_cash.py`，提供组合文件与 `--policy` 买盘文件。先展示假设，用户确认后再加 `--confirm`。报告最低面额、各券分配和净回款。无解时列出最低增补额和首次短缺日。问“合计卖出4000元”时保持总额不变，只比较分配。受买量或日期限制的方案逐条说明原因，保留其余方案。


先确认支出截止时间、可用现金、可售面额、报价和资金到账顺序。报告首缺日、首笔缺口、全程最低增补额、补清日和期末欠款。每个数字注明所用报价。资料不足时先列已知现金和缺少的条件。

- 比较价格与付款边界，用 `python scripts/reconcile.py`。甲卖二期，乙卖一期。原全价下乙差15.20元，两档买价下差19.20元。[条件与公式](references/final.md)
- 按总面额枚举，运行 `python scripts/decision.py --portfolio examples/updated-portfolio.json --policy examples/market-cost.json --total 4000`。先读 excluded，再读 plans。全部超出买量时列出原因，回到持有情景。
- 使用中文输入时，按[句式和参数](references/application.md)先预览后确认。只在用户选择课程案例时载入示例持仓。使用两档报价时加 --policy。优先采用已核对的组合和付款表。
- 核对日行情时读取[全价、量额与日期](references/current.md)。实际回报、模拟报价和历史收盘价分栏记录。2027年交易日按休市通知复核，2028年按假设处理。

询问应计差异时，先看交收日和观察日，再列计息起点、天数、每百元应计、净价与全价。用[日期对照](references/week9.md)核对两个周五和一个周二。询问哪种卖券方案能按期支付时，先报首缺日和金额，再解释哪期票息改变了结果。两笔金额同时变化时，按[两券案例](references/week10.md)重算每个时点。

本周复算用 `python -X utf8 scripts/verify_week10.py`。运行 `python -X utf8 scripts/week10.py` 查看[付款结果](examples/results/week10-decision.json)。加 `--pricing` 查看[两券定价](examples/results/week10-pricing.json)。

## 多期到账与单券核对

多期 ALM 保留同一四笔付款，通过 `python -X utf8 scripts/portfolio_alm.py` 查八种情景的截止前可用金额、首个缺口、补付及期末欠款。[总览](examples/results/alm-overview.csv) · [付款对照](examples/results/alm-deadlines.csv) · [本息权益](examples/results/alm-rights.csv)。

用 `python -X utf8 scripts/quantlib_real_bond.py` 核对 244356.SH 的真实合同条款及给定交收时间。分别计算应计、净价、全价、反算收益率和修正久期。[单券对照](examples/results/quantlib-compare.csv) · [口径、来源和运行方法](references/week8-9-continuation.md)。两种计算均用 2% 模拟收益率，登记日期按条款和交易日推算。

## 组合中卖哪只债，下一笔付款会受什么影响

问“某日最多能付多少”时，先运行 `python -X utf8 scripts/payment_brief.py examples/week8-portfolio.json`，用实际输入文件替换示例。逐日核对 payment_limits 的 through_date_limit、all_deadlines_limit 和 binding_date。前者只保证截至当日准时，后者还需照顾后续付款。单日上限以其余支出固定为前提。先前有欠款或权益待核时，列明受影响的付款日。[付款上限与复核](references/week8-review.md)

以[两券示例](examples/week8-portfolio.json)为起点。共用持仓、现金、报价、同日顺序及付款清单，在 `plans` 里分别填写要卖的券和面值。两只券分开出售时逐笔扣费。运行 `python scripts/input_review.py examples/week8-portfolio.json`。第三只券及分笔示例见[三券案例](examples/week8-three-bonds.json)。

先报首次逾期的日期、缺口和最少需增补的期初现金。说明是哪笔卖券净款或哪只券的票息造成差额，再列补付时间、期末未付和分券本金。若同日顺序待定，列出两条路径。资料缺失时报告已入账结果和待核字段。将已补清的欠款和已登记待到账的本息分列。[字段、资料来源和可复算对照](references/week8-portfolio.md)

## 指定付款日能否付清

读取[订单和付款清单](examples/week7-boundary.json)，运行 `python scripts/yield_boundary.py examples/week7-boundary.json`。先报付款日、应付金额、付款前已有资金和还差多少。需要出售时，先给最低净回款及每百元最低全价，再给起始模型收益率、能承受的变动及边界两侧的缺口。[计算口径](references/week7-boundary.md)

指令被拒或未成交时，写明订单状态和按原持仓计算的缺口。到账日或费用待查时，先用已经确定的资源判断付款。附加价格单独核查。同日有多笔支出，可用 `requirements[].priority` 指定支付次序，1最先付。顺序待定时先报告总缺口。[同日两笔支出](examples/week7-payment-priority.json)

当期付息公告用于核对登记与付息，客户资金流水用于核对可用日。取得新资料后，保留原观察日的案例，另存核验版本。[12月8日记录](references/week7-coupon.md) · [12月13日资料复核与两组付款结果](references/week7-coupon-20261213.md)

## 一笔出售能否支持付款

1. 用户给出指定出售方案时，先确定付款日、账户、券码、申报方式与面额。读取[订单示例](examples/week6-order.json)和[数量与费用口径](references/week6-order.md)。第六周规则用于上交所GK25DDH2。记录申报时的账户可售余额及快照后的新增占用。
2. 将拟申报面值填入 `order.requested_face`，成交或假设成交面值填入 `review_input.ledger_input.sales[0].face`。有回报时同步核对原始数量、账户、方向及交收日。未成交填 `execution=unfilled`、成交面值填0。分析假设交易选 `scenario`。对方只接部分数量时保留原申报量。
3. 在项目根目录运行 `python scripts/input_review.py INPUT.json`，其中 `order_version` 为1。从 `quantity_check`、`available_face` 和 `pending_checks` 查申报数量、可售余额及待核事项，另列费用依据。原单不合规时沿用无出售账本，另拟数量时单列情景。
4. 对付款人报告付款日前可用净款、到期缺口、期末未付及登记面值。区分指令通过、成交证据和资金到账。若仅知同日收付，列出两种先后顺序。若费用未知，采用报告中给出的同日费用上限及其假设。
5. 引用模拟结果时给出全价、费用、可用日及模拟账户条件。历史回报有冲突时复核原回报。用 `without_this_sale` 查看同一持仓在不出售时的付款情况。

### 报价过期和票息晚到账

按 `order.submitted_at` 核对买方报价是否已经取得且仍然有效。报价已过期，列出重新询价事项及无出售缺口。若用户要比较原价，把 `scenario_cash_at_input_price` 标为假设按原价成交。分别标明申报状态、成交量和付款前可用净款。

票息跨过支出日时，按 `cash.payment_history` 逐日列当日新增缺口和累计未付。多卖一档时，同时列当天增加的净款、按下一登记日持仓计算的票息及到期本金。[六周案例对照](references/week6-review.md)

## 利率和折价压力

用户询问利率变化或让价后能否按期付款时，读取[第五周输入](examples/week5-input.json)，按[第五周方法](references/week5-method.md)核对本金、票息、登记权益、售价单位和资金日期。固定卖出面值和到账日，分别调整利率、折价，再比较两者同时变化的结果。检查回款迟到时，固定售价，只改客户资金可用日。

运行 `python scripts/week5_stress.py INPUT.json`。输入保留 `review_input` 和 `model` 两部分。给出年收益率、固定利差（基点）、平移幅度（基点）和折价（%），两条比较轴均含零。基准使用模拟全价，日期顺序和转让权益明确后计算。需要事后公开曲线对照时填写 `retrospective_curve`。缺曲线时仍可比较主案例。

报告同一付款日的出售净款、实付后余款和到期缺口，收款迟到时另报期末未付。逐项解释价格和回款变化，指出哪些日期与价格是模拟值。若全部组合缺口为零，要写出最低余款和能触发缺口的对照。国债曲线用于对照利率。核对实际交易时，查交易资格、有效报价和交割单。案例里的20元是模拟卖券费用。

## 单独核查输入资料

参照[完整输入](examples/week4-reviewed-input.json)填写ledger_input和information，运行：

```sh
python scripts/input_review.py INPUT.json
```

先读[第四周方法](references/week4-method.md)。登记、资金可用日和补付规则见[第三周方法](references/week3-method.md)。新方案统一经过资料核查入口，旧ledger及compare_scenarios命令用于历史复现和底层计算。

## 整理资料

1. 明确研究问题、观察日、分析期限、期初持仓、现金及支出。未来现金覆盖从期初条件出发，持有期收益另需成本和期间收支。
2. 分别记录每期登记日、持仓变更、交收日和客户资金可用日。未知日期填写null及unknown，模拟日期填写scenario。历史登记权益附持仓快照。
3. 价格采用人民币每百元全价，记录kind、use和来源。历史价格作为情景输入时保留原类型。净价先与同日应计利息核对。
4. 报价按报价方bid方向核对数量和有效时点。成交回报按客户视角sell核对方向、券码、价格、数量、交易日、市场、结算方式和结算日。日期冲突按回报原件核对，客户资金可用日独立提供。
5. 来源索引保存原字段、原值、单位、位置和真实取得时间，以source_ref关联售价。已知适用范围填写scope，生效期间填写effective_from及effective_to。更正记录用supersedes关联旧资料。后取得资料列为后续观察。
6. 出售状态使用allowed、prohibited或unknown，资格、持仓限制与交易路径可分项填写。比较解除限制后的结果时，说明counterfactual_assumption。
7. 处理学校全价表时先运行 scripts/wind_review.py，保留量额，成交笔数填 null。其他来源有行情质量记录时填写market_observation，保留数据日期、最近成交日、成交笔数与填充方式。成交笔数未知填null。零成交仍保留原价格字段。

## 解释结果

先列付款日、可用金额和缺口，再从 conclusion_table 查依据与缺少的资料。表中的source_ids指向source_review中的资料。只有文字来源的输入保留相应标识。

- ledger_result给出完整方案，分别说明到期缺口、期末未付与后续补付。
- partial_result单列期初现金和本息，保留出售面值及登记影响。完整覆盖待核对回款。期初资源或持仓依据存在冲突时，先处理这些冲突。
- price_evidence逐笔显示报价或回报对应情况、出售条件及行情质量。成交条件查交易回报，客户到账日查账户流水。
- source_review保留资料元数据、原值对应和换算结果。原始Wind表及账户凭证保留本地，公开示例采用公开条款和合成交易参数。
- information_priorities按问题排列补充顺序。分析付款能力时优先核对回款金额、权益和客户资金可用日。

## 复核

用 `python scripts/verify_week8.py` 核对组合现金账、分券权益和付款边界。用 `python scripts/verify_week7.py` 复核收益率边界，用 `python scripts/verify_week6.py` 复算前六周。详见[核验记录](VALIDATION.md)、[个券条款](references/bond-case-gk25ddh2.md)及[十周计划](ROADMAP.md)。

要核对期初现金或两券的相对折让，按[扩展检验](extension/README.md)确定单位。逐券计费，分档成交的同一只券只收一次固定费用。报告排序变化时，同时列出两种方案各自的资金缺口。
