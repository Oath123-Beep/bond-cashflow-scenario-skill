# 第三周方法与输入说明

v0.2.1按逐期登记持仓计算部分出售后的票息和本金，并用独立资金日期建立现金账。模型采用人民币、固定票息、一次还本、无新增买入和按约兑付假设。

## 登记权益

`ownership_transfer_date`记录登记持仓变更日，单独提供来源或情景说明。同日`before_close`表示登记截止前生效，`after_close`表示截止后生效，`unknown`表示顺序待确定。

登记截止前转出，扣减当期权益面值；截止后转出，保留已锁定票息，后续各期重新判断。变更顺序未知时列示权益范围，现金账暂不计入该笔票息。交易日晚于登记日时，该期票息已经锁定。分次出售的累计面值应在原持仓以内。

登记早于观察日、付款仍在未来时，使用`registered_face_snapshot`及`snapshot_source`说明历史登记持仓。观察日前已应付但尚未到账的现金流，需先完成开账应收款迁移，当前接口拒绝直接纳入。

## 本金兑付登记

GK25DDH2发行公告第十七项规定，兑付登记日为兑付日前一个交易日，收市后登记持有人取得相应本金及利息。条款依据见[证据索引](week3-evidence.md)。

引擎按到期登记持仓计算本金。对已选择`sse_bullet_last_trade_on_record`规则的普通上交所公司债券，最后交易日取兑付登记日，并保留该日期的证据状态。超过最后交易日的出售返回`after_last_trading_date`；登记截止后才变更持仓返回`principal_transfer_review_required`，分别说明交易窗口和交收资料问题。

登记日同日先后未知时，列示本金权益范围。登记早于观察日且本金尚未支付时，使用历史登记快照计算锁定本金，再按客户资金可用日入账。八个情景与规则定位见[本金登记对照](week3-redemption.md)。

分析期外的本金列在权益表，客户资金可用日进入分析期后才计入现金。`holdings`记录到期注销前的面值变化。摊还本金、回售与代收转付另需扩展。

## 输入字段

采用`schema_version: 3`，完整例子见[week3-single-sale.json](../examples/week3-single-sale.json)。

| 层级 | 字段 | 解释 |
|---|---|---|
| 总体 | schema_version / currency | 固定为3和CNY |
| 总体 | as_of / analysis_through | ISO日期，分析截止日含当日 |
| 总体 | initial_cash / initial_cash_basis | 期初现金包含观察日及此前合同现金流；值为 includes_cashflows_on_or_before_as_of；尚未处理输入中的当日出售与支出 |
| 总体 | same_day_order | receipts_first、requirements_first、unknown |
| 总体 | arrears_policy | none或oldest_first；无默认借款或外部补足 |
| 债券 | id / face_held / cashflows | 唯一标识、初始面值、完整的观察期内固定现金流及唯一到期本金 |
| 债券 | redemption_trading_rule | 可选对象：kind为sse_bullet_last_trade_on_record，source记录规则及适用依据；用于普通上交所公司债券正常到期安排 |
| 现金流 | id / kind / date / amount_per_100 | 唯一标识、coupon或principal、合同付款日、每100元面值的金额 |
| 现金流 | record_date | 带来源和状态的登记日，与付款日分开记录 |
| 现金流 | record_rule / record_rule_source | 可替代record_date，现仅接受previous_trading_day及其个券来源 |
| 现金流 | customer_available_date | 该笔票息或本金可用于本项付款的日期，独立于合同付款日 |
| 现金流 | registered_face_snapshot / snapshot_source | 登记早于观察日且付款尚未来临时，提供该历史登记持仓快照及依据 |
| 出售 | id / bond_id / face | 唯一出售编号、标的和出售面值 |
| 出售 | trade_date / settlement_date | 交易与交收日期分开；本版要求交易日期明确，后者可未知 |
| 出售 | ownership_transfer_date / transfer_timing | 登记持仓变更日期和相对于当日登记截止的先后关系 |
| 出售 | customer_available_date | 该字段触发出售现金入账，与交收日分别填写 |
| 出售 | dirty_price_per_100 / price_source / fee | 每百元全价、价格依据或模拟声明、费用；全价已包含应计利息 |
| 支出 | id / date / amount | 唯一编号、原始需求日、金额，不按交易日历自动顺延 |

日期对象示例：`{"date":"2027-03-01","status":"scenario","source":"模拟客户资金可用日"}`。

| 状态 | 使用方式 |
|---|---|
| verified | 提供者已核对依据，填写来源 |
| scenario | 给定模拟日期与假设 |
| derived | 按明确规则推导，记录规则与来源 |
| unknown | date为null，说明待补信息 |

采用`record_rule`时，程序根据个券规则与已覆盖日历推导登记日；推导失败则保持unknown。另设模拟登记日时，改用带scenario状态的`record_date`。资料真实性由提供者核对。

## 自动日历

`market_calendar.py`读取本地2026年上交所年度休市表，判断计划交易日，查找前一交易日或向后顺延。依照本例付息日前一个交易日的条款，可推导2026年登记日为12月10日。

已公布休市日上的交易或登记输入会被拒绝。超出2026年覆盖期返回unknown；行政补班周末仍按休市处理。本表离线使用，临时停市需要另行更新。中国结算交收日、银行营业日及客户资金可用日分别确认。

`following`用于辅助日期顺延，调用者需提供相应个券规则。示例的2027年12月13日付款、12月10日登记及2028年登记日期属于情景输入，年度日历待补充。支出日按原付款约定保留。

## 同日顺序与自动补付

`receipts_first`先入账后支付；`requirements_first`先处理付款截止点的支出，再入账当天收入；`unknown`输出两套分支。这是日级全局顺序，逐笔时分秒路径需另行扩展。

`none`保留现金与未付义务，关闭自动补付。`oldest_first`在现金可用时先补付更早到期义务，同到期日按唯一id排序，再处理当期需求。每笔分配记录支付对象、金额与时间分类。

历史到期缺口保留原付款日的未覆盖金额。补付后，期末未付可以归零；同日稍后补付仍标记晚付，自然日持续为0。尚未结清的缺口，持续天数截至分析终点并标记右截尾。模型使用已有现金，融资和逾期利息另行研究。

## 金额精度与守恒

现金、面值、费用和支出输入精确到分，分以下输入会被拒绝。每百元报价和现金流率保留输入精度，换算后用Decimal及ROUND_HALF_UP逐笔到分。出售总额先舍入，再扣费用。实际结算尾差按对账单核对。

现金守恒：期初现金＋入账金额＝已支付金额＋期末现金。

义务守恒：总需求＝按时支付＋补付＋期末未付。

历史到期缺口和期末未付分别报告，避免重复计为债务。回款日期或权益未知时，账本先排除该回款，覆盖状态标为`indeterminate`，解释结果时同时列出待补资料。

## 旧输入迁移与复现

未标schema_version的旧JSON走legacy接口，按付款日截止规则复现早期结果，并输出旧模型提示。新分析补全每期登记日、登记持仓变更日、客户资金可用日、编号和证据状态。两种接口均采用逐笔到分处理。

运行`python scripts/verify_week3.py`生成测试日志与示例输出。权益比较固定模拟全价98元，展示登记机制；解释实际持有期收益还需计入价格变化。输入使用全价，出售所得计算时已包含应计利息。

## 同日付款的约定次序（第七周）

同日各笔支出可分别填写 `priority`。1最先付，每个序号只用一次。当日启用优先级后，所有同日支出均须填写。原有数据仍可按编号复算。若资金不足且优先级尚未约定，报告同时注明按编号分配的假设。
