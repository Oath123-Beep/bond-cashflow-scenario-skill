# 如何复算一笔付款

先保留原付款表，分别卖出一期和二期。再固定出售总面额，比较拆成两笔后多付的费用和多保留的票息。

```text
python -X utf8 scripts/funding.py examples/week8-portfolio.json
python -X utf8 scripts/funding.py examples/week8-portfolio.json --params examples/funding-options.json
python -X utf8 scripts/showcase.py analysis-output
```

第一条输出原方案。第二条按千元枚举出售总面额4,000元的五种组合。第三条生成课程案例图表、36组费用明细和逐笔现金账。

## 修改参数

* 指定方案时删掉 total，在组合文件的 plans 中写方案名和 sell_face。全部持有填空对象 {}。按总额枚举时最多生成2,000个组合。
* execution 可填 [成交数量](order-checks.md) 中的一种。fee 按每笔实际成交计费。fixed、min、max 为元，gross_bp、face_bp 分别按成交总额和面额收取基点费用。haircut 填折让百分数。
* 细看同日付款时，先读 events 的 key，再给 times 逐项填入 HH:MM。同一天的全部收支都要填写。相同时刻按原收付顺序处理。可单独保留一个方案并设 bounds 为 null，复核该方案的收付过程。
* bounds 是收益率变动搜索区间，单位为基点。以2%为基准，按冲击前后本息现值之比调整情景全价，在0.01基点网格上找出最后可按期付款的位置。fee_limit 另按相同固定费用逐分查找上限。
* mark_pct 为期末剩余本息的年折现率。funding_pct 为欠款成本假设，示例分别填2和3。两券发行人相同，情景把各期票息共同推迟7个自然日。

## 从结果查原因

先看首缺日 first_gap 和最低增补 buffer，再沿 events 找到该日扣款前最后一笔可用资金。日终欠款乘至下一事件的自然日数，合计为 area_yuan_days。乘年资金成本再除365得到融资成本估算。同日补清也可能错过扣款时刻，逾期金额天数会是零。

期末净资产按现金加剩余本息现值减未付金额计算。估值采用 ACT/365F 和年复利。融资成本单列，避免与实际支付混算。

运行 `python -X utf8 scripts/funding.py --text "持有244356.SH 10万元面值，2027-02-26支付5,000元"` 可提取持仓与付款草稿。先核对未识别片段及待确认字段，再录入组合文件。
