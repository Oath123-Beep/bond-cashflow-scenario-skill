# 12月15日的3,000元付款

本页保留早期版本的方法与当时的资料状态。个券行情、二期付息和2027年交易日以[12月26日核验](current.md)为准。

复核日为2026年12月13日。GK25DDH2（244356.SH）合同约定本期于12月11日付息。按前一交易日收市登记的规则，项目推算登记日为12月10日。华泰联合证券的2025年度受托管理事务报告也列明了这只券的付息安排。[发行公告第5页](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2025-12-08/244356_20251208_898I.pdf#page=5) · [受托管理事务报告第16页](https://static.sse.com.cn/disclosure/bond/announcement/company/c/new/2026-06-25/244356_20260625_59I1.pdf#page=16)

本次以券码、简称和发行人全称检索公开披露，尚未取得2026年度本期付息公告原件。提交材料中也没有付款账户的实收记录。原案例的10万元持仓对应1,850元合同票息，账户实际可用的金额和日期仍待核。[上交所公司债券公告入口](https://bond.sse.com.cn/disclosure/announ/cb/) · [12月13日证据记录](../examples/week7-coupon-evidence-20261213.json)

| 示例账户，金额为元 | 票息在付款前可用 | 票息12月16日才可用 |
| --- | ---: | ---: |
| 期初现金 | 2,500 | 2,500 |
| 付款前可用票息 | 1,850 | 0 |
| 12月15日按时实付 | 3,000 | 2,500 |
| 到期缺口 | 0 | 500 |
| 当日付后余额 | 1,350 | 0 |

两组案例沿用10月27日的期初持仓和现金，保留同一笔支出，观察到12月15日。两组之间仅调整票息可用日期。若只收到部分票息，按时付清所需的最低可用净额为500元。查到账记录时，对照券码、账户、净额和付款前可用时间即可。

在项目根目录复算。输出的 `obligations[0].shortfall_when_due` 为到期缺口。

```sh
python scripts/bond_cashflow.py ledger examples/week7-coupon-early.json
python scripts/bond_cashflow.py ledger examples/week7-coupon-late.json
```

国务院办公厅已在2026年11月5日公布2027年放假调休安排。本次查看上交所年度休市公告列表，尚未取得2027年交易所年度休市通知。2月26日仍是课程设定的付款日，交易和到账日期沿用模拟输入。[国务院办公厅通知](https://big5.www.gov.cn/gate/big5/www.gov.cn/zhengce/content/202611/content_7085101.htm) · [上交所休市公告列表](https://www.sse.com.cn/disclosure/dealinstruc/closed/list/)
