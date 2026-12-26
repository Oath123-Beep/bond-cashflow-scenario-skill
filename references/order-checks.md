# 委托面额和成交依据

甲各卖两只券的面额2,000元，乙只卖一期4,000元。若全单只成交1,000元，甲的两笔成交合计仍为1,000元。若每笔都成交一半，甲和乙各成交2,000元。

```text
python -X utf8 scripts/controls.py examples/week9-orders.json
python -X utf8 scripts/portfolio_alm.py examples/week9-orders.json examples/week9-fills.json
```

## 成交怎么填

每个情景只选一项。金额单位为元，按1,000元面额分配。

| 字段 | 算法 |
|---|---|
| fill_total | 各方案的合计成交面额。按委托比例分配整手，余量按小数余数从大到小分配，同余数按债券标识排序 |
| fill_ratio | 每笔委托乘以0至1的同一比例。结果须符合整手约束 |
| fill_by_plan | 以方案名为键，再逐券填写实际面额，未成交填0 |
| filled_face | 旧版单笔成交字段，仅供单笔方案使用 |

sale_lag 和 coupon_lag 分别调整卖券款与票息的可用日。提前到账用 sale_early 和 coupon_early。每次核对调整方向、登记持仓和付款日。

## 价格从哪里来

在 offers 的每只券下填写 evidence，与 sale 同层。先查 price_source，零成交和估值数据归D类。再按凭证核对下表。

| 等级 | 证据和用途 |
|---|---|
| A | execution。核对回报编号 ref、债券 bond、账户 account、交易日 date、全价 basis=dirty、价格 price、面额 face、流水 statement 和可用日期 available。核原件时还要核实账户用途 |
| B | bid。核对 ref 至 face，另填 side=bid 及报价、核验、失效时间 at、checked_at、valid_until。核验时刻须在有效期内，申报面额应在报价范围内 |
| C、D | history 为历史行情，valuation 为估值。将历史价或估值作压力假设时，明确写入 use_as_scenario 为 true |
| E、U | scenario 为模拟值。来源不明或证据不匹配归U，补齐后再算 |

## 用一条历史曲线估计利率变动

运行 `python -X utf8 scripts/controls.py curve.csv --cutoff 2026-10-27`。表头为 date,series,yield_pct。每个交易日一行，按日期升序，2.35%填2.35。缺值只留日期和序列名，防止跨空白日求差。

至少20个有效相邻变动后，按基点排序取第5、50、95、99百分位，位置为样本量乘分位比例后向上取整。课程示例使用设定的利率冲击，历史曲线留待导入。
