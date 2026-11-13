# 定价与旧账本接口

本页说明price和legacy接口，供复现前两周案例。新登记权益模型见[第三周方法](week3-method.md)。v0.2.0为旧账本增加逐笔到分与现金输入校验。

## 资料来源

- 课程《金融市场与金融机构》第十版PPT，第三章及第十二章。
- [上交所债券披露](https://bond.sse.com.cn/disclosure/)及[GK25DDH2档案](bond-case-gk25ddh2.md)。
- [QuantLib](https://www.quantlib.org/)与[固定收益接口文档](https://quantlib-python-docs.readthedocs.io/en/latest/instruments/fixedincome.html)。
- [美国国债拍卖资料](https://www.treasurydirect.gov/auctions/auction-query/auction-query-help/)和[FRED DGS10](https://fred.stlouisfed.org/series/DGS10)可提供美国市场背景；个券估值与报价使用相应市场资料。

## Price模式

输入包含valuation_date、face_amount、frequency_per_year、annual_nominal_yield及cashflows。每条现金流填写period和amount_per_100；period为对应付息频率的非负整数期数，收益率用小数表示，例如0.12代表12%。

程序按给定收益率逐期折现每百元面值现金流，再乘face_amount/100得到总额。现金流完整且口径匹配时，可解释为该模型的理论全价。valuation_date用于记录估值日期；当前price接口适用于整期现金流，应计利息、净价、不规则日期和零息曲线需其他模型处理。

## Legacy账本输入

| 字段组 | 内容 |
|---|---|
| 分析期间 | as_of、analysis_through，截止日含当日 |
| 期初现金 | initial_cash，已包含观察日及此前到账的合同现金流，尚未处理输入中的当日出售与支出 |
| 债券 | id、face_held、cashflows |
| 现金流 | date、amount_per_100、kind，kind为coupon或principal |
| 出售 | bond_id、face、trade_date、settlement_date、entitlement_cutoff、dirty_price_per_100、fee |
| 支出 | date、amount |

每只债券提供一条每百元面值归还100元的到期本金，付款日晚于观察日。本金日期可超出分析期，用于界定到期；入账只计算分析期内的现金流。交易和支出日期应落在分析期内。日期格式为YYYY-MM-DD，金额可用数字或字符串。

期初持仓为处理当日出售前的面值。使用者应确认期初现金包含哪些事件，并整理完整现金流。程序按用户输入运行。

## 旧版权益与现金处理

legacy按现金流付款日与entitlement_cutoff比较：早于截止日保留原持仓权益，从截止日起扣减出售面值。它用于复现早期账本；登记日分析使用schema_version=3。

旧版要求交易、结算严格早于本金支付日，entitlement_cutoff不晚于本金支付日，累计出售面值不超过初始持仓。净回款＝全价×出售面值÷100－费用，在settlement_date入账；全价已包含应计利息。

同日按先收后付处理，支出不足时使用已有现金并记录缺口，后续回款保留在现金中。第二周延迟例因此得到现金4,880元、未付3,650元；若再补付，余额为1,230元。独立客户可用日与自动补付于第三周加入。

## 资料分类

条款、公开报告、持仓与报价、模拟假设分别标注来源。实际使用时结合报价和账户记录确认金额及日期。第二周规则与日期见[研究记录](week2-rules-and-dates.md)。
