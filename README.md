# 固定利率债券组合的分期资金缺口与压力情景分析

**第十周 v1.4.1　2026 年 12 月 26 日**

卖出同样面额的债券，2 月多收 20 元，8 月却差 15.20 元。这里按每笔付款的截止时间，比较卖券回款、后续票息和可用余额。 [付款测算与复算入口](#复算结果)

假设前三次委托都未成交，成交后下一个开市日资金可用。要赶上 2027 年 2 月 26 日扣款，最迟 2 月 22 日开始委托。若需提前一天备好现金，则从 2 月 19 日开始。 [数据来源与复算方法](references/inputs.md)

运行 `python scripts/readiness.py` 查看[委托日期、部分成交与资金成本](examples/results/readiness.json)。若买量不足，先计算付款日缺口，再比较预留现金、借款或增加出售量。

二期买量降到2,000元时，限定总面额4,000元，两券各卖一半还差9.60元。允许调整总额后，卖一期3,000元、二期2,000元就能付清。

若8月和12月分别付1,100元和1,870元，卖一期4,000元就能付清。若2月先付后收，25种分配在付款时都差至少3,650元。

[单券定价对照](examples/results/pricing-checks.csv) · [行情核对方法](references/current.md) · [版本与观察日](VERSION.json)

## 需要卖多少面额？

每只券从零开始，按申报步长增加，最高取可售面额与买量中的较小值。先选能按期付清的组合，再选面额最小的一组。如果面额相同，优先保留期末净资产较高的方案。每券至多一笔，最多比较2,000种组合。结果以输入的买价、费用和到账顺序为准。

~~~sh
python scripts/minimum.py --audit
python scripts/request_cash.py examples/updated-portfolio.json --policy examples/market-cost.json --text "最少卖多少"
~~~

第二条先列出付款表与报价。核对后在末尾加 `--confirm`。若已定好卖出总额，改问“合计卖出4000元”。[查看六组计算](examples/results/minimum.json)


## 卖出 4,000 元面额后，8 月还剩多少现金？

一期在七月付息。卖出后，七月少收 75.20 元，超过二月多拿到的 20 元。差额 55.20 元一直影响到八月的付款。二期在十二月付息，卖出二期能保住七月的收入，但年底少收 74 元。

[打开五种组合的逐笔账](examples/current.html)（下载后打开）　[核对公式和反例](references/final.md)　[查阅十周计划](ROADMAP.md)

## 先看现金，再看付款时间

期初现金 2,500 元。账户持有一期 5 万元、二期 10 万元面额。四笔付款依次为 3,000、5,000、1,150 和 1,800 元。甲卖二期，乙卖一期。两种方案都假设卖券款赶在第二笔付款前可用，每笔收费 20 元。

| 成交条件 | 甲净回款 | 乙净回款 | 甲最低增补 | 乙最低增补 |
|---|---:|---:|---:|---:|
| 按原全价成交 | 3,900 | 3,920 | 0 | 15.20 |
| 按两档买价成交 | 3,896 | 3,916 | 0 | 19.20 |
| 按两档成交，付款后才收到卖券款 | 3,896 | 3,916 | 3,650 | 3,650 |

若二期买盘只有 2,000 元，原来的甲方案卖不完。剩余三种组合中，两券各卖 2,000 元所需的增补最少，仍差 9.60 元。若两笔委托都没有成交，年中最多差 3,860 元，年底还有 3,810 元未付。

## 复算与使用

在根目录运行以下命令。第一条核对两套价格下的付款边界，第二条列出五种组合和分券利率冲击，第三条预览中文输入。核对付款清单后，在第三条末尾加 `--confirm`。

~~~text
python -X utf8 scripts/reconcile.py
python -X utf8 scripts/decision.py
python -X utf8 scripts/request_cash.py examples/updated-portfolio.json --text "合计卖出4000元，每笔费用20元" --policy examples/market-cost.json
~~~

Python 3.10 及以上版本可运行这三个案例。定价对照与原表核验另需安装依赖。

~~~text
python -m pip install -r requirements-review.txt
python -X utf8 scripts/verify_week10.py
python -X utf8 -m unittest discover -s tests
~~~

## 选择资料

- [组合与成本参数](references/application.md)列出如何更换持仓、支出、到账顺序和买量。输入示例见[组合文件](examples/updated-portfolio.json)和[两档报价](examples/market-cost.json)。
- [行情核验](references/current.md)说明如何在本地读取全价、成交量和成交额。申报前需另查买价、有效期及可成交面额。
- [定价比较](references/week9.md)核对非付息日的应计天数。[两券估值](references/week10.md)比较跨闰年贴现与登记日权益。
- [第七周收益率边界](references/week7-boundary.md)只看指定付款日。[多期付款](references/funding.md)逐笔检查后续支出。
- [使用说明](SKILL.md)、[复算记录](VALIDATION.md)和[版本变化](CHANGELOG.md)保留各阶段入口。

案例采用国能大渡河两期债券的公开条款。持仓、付款、成交价和到账时间均为模拟输入。两券的票息分属不同月份，信用风险仍集中于同一发行人。

## 复算结果

[Stata 计算说明](stata/README.md)列出了单券定价、付款清单和组合分配。[期初现金与成交折让](extension/README.md)说明两种卖券方案何时需要相同的增补资金。按参考全价卖出 4,000 元面额，甲卖二期至少需留 2,484 元，乙卖一期至少需留 2,515.20 元，才能按期付清四笔支出。

在仓库根目录用 Python 3.10 或更高版本核对随附结果。这两条命令只用标准库。

~~~sh
python stata/verify_stata.py
python extension/verify_extensions.py
~~~

第一条核对 58,870 组联合条件、成交与到账、现金收益和取值步长。第二条按付款顺序核对 40,204 条路径。若要重新生成数据，在各自目录用 Stata 分别执行 `do run.do` 和 `do extension.do`。QuantLib 用于核对债券定价。
