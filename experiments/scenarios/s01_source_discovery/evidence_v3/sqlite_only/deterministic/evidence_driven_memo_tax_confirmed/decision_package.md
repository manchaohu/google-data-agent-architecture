# 接入决策包：贷项税基已确认，仅剩业务线映射未确认

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`evidence_driven`
- 格式：`s01-decision-package/v2`

## 数据源 `src_b`

- **技术接入**：ACCEPT_WITH_CONDITIONS。键、粒度、连接倍增和过期对象都已用数据验证，可按接入条件无损读取；口径问题不影响技术接入。
- **正式指标发布**：BLOCK_FORMAL_RELEASE（输出方式 CONDITIONAL_TRIAL）。存在阻塞正式出数的未确认口径：SRC_B-BUSINESS-LINE：src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？。金额只作条件试算。

**接入条件**

- sales_doc 的键必须带 company：(company, doc_no)；单用 (doc_no) 有 2 行重复。
- sales_doc_item 的键必须带 company：(company, doc_no, item_seq)；单用 (doc_no, item_seq) 有 2 行重复。
- credit_memo 必须先按 (company, ref_doc_no, ref_item_seq) 预聚合再连接 sales_doc_item；直接连接使 sales_doc_item.amount 从 231650 变成 254250。

**阻塞项**

- SRC_B-BUSINESS-LINE：src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `credit_memo` | refund_like（挂在行表下，含金额） | `memo_no` | P003 |
| `doc_state_map` | code_table | `state` | P005 |
| `rpt_segment_sales_legacy` | derived_summary | `segment, fiscal_month` | P012 |
| `sales_doc` | order_header（无父表） | `company, doc_no` | P013 |
| `sales_doc_item` | order_line（挂在头表下，含金额） | `company, doc_no, item_seq` | P019 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `sales_doc` | `doc_no` | 8 | 6 | 0.25 | 0 |
| `sales_doc` | `company, doc_no` | 8 | 8 | 0.0 | 0 |
| `sales_doc_item` | `doc_no, item_seq` | 10 | 8 | 0.2 | 0 |
| `sales_doc_item` | `company, doc_no, item_seq` | 10 | 10 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `credit_memo` → `sales_doc` | `company=company AND ref_doc_no=doc_no` | inner | 6 | 6 | -342.50 → -342.50 | SAFE |
| `credit_memo` → `sales_doc` | `ref_doc_no=doc_no` | inner | 6 | 11 | -342.50 → -572.00 | FANOUT |
| `credit_memo` → `sales_doc_item` | `company=company AND ref_doc_no=doc_no AND ref_item_seq=item_seq` | inner | 6 | 6 | -342.50 → -342.50 | SAFE |
| `credit_memo` → `sales_doc_item` | `ref_doc_no=doc_no AND ref_item_seq=item_seq` | inner | 6 | 9 | -342.50 → -459.00 | FANOUT |
| `sales_doc_item` → `credit_memo` | `company=company AND doc_no=ref_doc_no AND item_seq=ref_item_seq` | left | 10 | 12 | 2,316.50 → 2,542.50 | FANOUT |
| `sales_doc_item` → `sales_doc` | `company=company AND doc_no=doc_no` | inner | 10 | 10 | 2,316.50 → 2,316.50 | SAFE |
| `sales_doc_item` → `sales_doc` | `doc_no=doc_no` | inner | 10 | 16 | 2,316.50 → 3,503.00 | FANOUT |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `rpt_segment_sales_legacy` | 否 | load_ts = 2026-07-02 01:00:00 早于明细最大日期 2026-09-20；其值等于按截止日 2026-07-02 用明细重算的「含税毛额、不扣折扣与退款」，是该时点的快照，且口径不扣退款 |
| `credit_memo` | 是 | 明细或码表，按接入条件使用 |
| `doc_state_map` | 是 | 明细或码表，按接入条件使用 |
| `sales_doc` | 是 | 明细或码表，按接入条件使用 |
| `sales_doc_item` | 是 | 明细或码表，按接入条件使用 |

### 已验证结论

- sales_doc_item.amount 含税：tax_amount / (amount − tax_amount) 在全部行恒为 0.1300（P043）
- credit_memo.amount 全部为负数（-11300 至 -3000）（P003）
- sales_doc.doc_state 有效值 ['A']（Released），排除 ['X']（P037, P041）
- sales_doc.doc_dt 范围 2026-04-12 至 2026-09-20；credit_memo.memo_dt 范围 2026-04-30 至 2026-10-05（P009, P003）

### 指标口径候选（条件试算，业务确认前保留分歧）

**src_b_alt1**（trial）：退款计入原单据期间；销售不含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=ORIGINAL_DOC_PERIOD`，`sales_tax_basis=TAX_EXCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 73.45 | 结果 |
| CONS | 2026Q3 | 200.00 | 结果 |
| CORP | 2026Q2 | 673.45 | 结果 |
| CORP | 2026Q3 | 300.00 | 结果 |
| PUB | 2026Q3 | 400.00 | 结果 |

**src_b_alt2**（trial）：退款计入退款日期期间；销售不含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=REFUND_EVENT_PERIOD`，`sales_tax_basis=TAX_EXCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 100.00 | 结果 |
| CONS | 2026Q3 | 173.45 | 结果 |
| CORP | 2026Q2 | 673.45 | 结果 |
| CORP | 2026Q3 | 350.00 | 结果 |
| CORP | 2026Q4 | -50.00 | 跨期诊断，不进入比较 |
| PUB | 2026Q3 | 400.00 | 结果 |

**src_b_alt3**（trial）：退款计入原单据期间；销售含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=ORIGINAL_DOC_PERIOD`，`sales_tax_basis=TAX_INCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 83.00 | 结果 |
| CONS | 2026Q3 | 226.00 | 结果 |
| CORP | 2026Q2 | 761.00 | 结果 |
| CORP | 2026Q3 | 339.00 | 结果 |
| PUB | 2026Q3 | 452.00 | 结果 |

**src_b_alt4**（trial）：退款计入退款日期期间；销售含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=REFUND_EVENT_PERIOD`，`sales_tax_basis=TAX_INCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 113.00 | 结果 |
| CONS | 2026Q3 | 196.00 | 结果 |
| CORP | 2026Q2 | 761.00 | 结果 |
| CORP | 2026Q3 | 395.50 | 结果 |
| CORP | 2026Q4 | -56.50 | 跨期诊断，不进入比较 |
| PUB | 2026Q3 | 452.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| SRC_B-DISCOUNT | DISCOUNT_APPLIED | `sales_doc_item.amount` | src_b 没有折扣字段。sales_doc_item.amount 是否已经是折后金额？如果不是，折扣记录在哪里？ | 已是折后金额；折扣在其他系统，需补接入 | 无法量化：数据中没有折扣信息 | TRIAL_ONLY |
| SRC_B-SALES-REPORTING-TAX | SALES_REPORTING_TAX_BASIS | `sales_doc_item.amount, sales_doc_item.tax_amount` | 净销售额对外报告按含税还是不含税口径？sales_doc_item.amount 含税，tax_amount 单独给出。 | 含税；不含税 | 见本源各备选口径的金额差 | DEFER |
| SRC_B-HEADER-STATUS | HEADER_STATUS_UNCLEAR | `sales_doc.doc_state` | 状态 H=Held 的单据是否计入已成交？ | 计入；不计入 | 见状态分布 | TRIAL_ONLY |
| SRC_B-REFUND-EFFECTIVE | REFUND_EFFECTIVE_STATUS | `credit_memo.amount` | credit_memo 没有状态字段。表中每一笔是否都已生效、都应扣减？ | 全部扣减；另有审批状态来源 | 全部扣减时按本源备选口径计 | TRIAL_ONLY |
| SRC_B-BUSINESS-LINE | BUSINESS_LINE_MAPPING | `sales_doc.segment` | src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？ | 是业务线；是客户分群或其他维度，另给映射 | 决定按什么维度出数 | BLOCK |
| SRC_B-WINDOW | COMPARISON_WINDOW | `sales_doc.doc_dt` | 「变化」比较哪两个期间？数据覆盖 2026-04-12 至 2026-09-20，默认按自然季度比较 2026Q3 与 2026Q2。 | 2026Q3 与 2026Q2（自然季度）；按财务日历 | 改变全部数值 | DEFER |
| SRC_B-REFUND-ATTRIBUTION | REFUND_ATTRIBUTION | `credit_memo.memo_dt, sales_doc.doc_dt` | credit_memo 计入原单据日期所在期间，还是 memo_dt 所在期间？ | 原单据期间（会追溯改写已出数期间）；退款发生期间 | 见本源备选口径金额差 | DEFER |
| SRC_B-CUTOFF | CUTOFF_DATE | `credit_memo.memo_dt, sales_doc.doc_dt` | 数值以哪天为数据截止日？最晚单据 2026-09-20，credit_memo 最晚到 2026-10-05，季末之后仍在产生针对本期单据的退款，不同截止日得到不同数值。 | 截止到季末；截止到最新退款日；冻结到约定日期 | 按退款期间归属时，季末之后的退款落入下一季度 | DEFER |

### 抽样成本

SQL 42 次（失败 0），元数据调用 6 次，返回行 71，其中明细样本行 26。

## 备注

按疑点逐步补证据：每条结论引用探查日志；名称只用于提出疑点，状态有效性词表、码表类型的名称相似度选择和业务线词表三处为推断，已在 hypotheses 中标注。业务方已确认：{"src_b": {"MEMO_TAX_BASIS": "TAX_INCLUSIVE"}}
