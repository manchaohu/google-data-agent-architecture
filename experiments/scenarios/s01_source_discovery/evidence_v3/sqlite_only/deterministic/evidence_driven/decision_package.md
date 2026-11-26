# 接入决策包：按疑点逐步补证据

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`evidence_driven`
- 格式：`s01-decision-package/v2`

## 数据源 `src_a`

- **技术接入**：ACCEPT_WITH_CONDITIONS。键、粒度、连接倍增和过期对象都已用数据验证，可按接入条件无损读取；口径问题不影响技术接入。
- **正式指标发布**：DEFER_FORMAL_RELEASE（输出方式 CONDITIONAL_TRIAL）。3 个口径问题未确认前暂缓正式发布；已给出 4 套声明口径的条件试算。

**接入条件**

- ord_header 的键必须带 tenant_id：(tenant_id, order_id)；单用 (order_id) 有 3 行重复。
- ord_line 的键必须带 tenant_id：(tenant_id, order_id, line_no)；单用 (order_id, line_no) 有 3 行重复。
- refund 必须先按 (tenant_id, order_id, line_no) 预聚合再连接 ord_line；直接连接使 ord_line.line_amount_cents 从 196000 变成 276000。
- ord_header.status_cd 连接 status_code 时必须带 code_type = 'ORDER'；只按 code 连接行数 11 → 22。
- refund.status_cd 连接 status_code 时必须带 code_type = 'REFUND'；只按 code 连接行数 10 → 19。
- 行净额 = ord_line.line_amount_cents − ord_line.discount_cents。
- 业务线取 ord_header.bu_code（按列名推断，请业务方确认取值清单）。

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `hist_bu_net_sales_v` | derived_summary | `bu_code, period` | P012 |
| `ord_header` | order_header（无父表） | `tenant_id, order_id` | P013 |
| `ord_line` | order_line（挂在头表下，含金额） | `tenant_id, order_id, line_no` | P019 |
| `refund` | refund_like（挂在行表下，含金额） | `refund_id` | P009 |
| `status_code` | code_table | `code_type, code` | P011 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `ord_header` | `order_id` | 11 | 8 | 0.2727 | 0 |
| `ord_header` | `tenant_id, order_id` | 11 | 11 | 0.0 | 0 |
| `ord_line` | `order_id, line_no` | 15 | 12 | 0.2 | 0 |
| `ord_line` | `tenant_id, order_id, line_no` | 15 | 15 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `ord_line` → `ord_header` | `tenant_id=tenant_id AND order_id=order_id` | inner | 15 | 15 | 1,960.00 → 1,960.00 | SAFE |
| `ord_line` → `ord_header` | `order_id=order_id` | inner | 15 | 24 | 1,960.00 → 3,220.00 | FANOUT |
| `refund` → `ord_header` | `tenant_id=tenant_id AND order_id=order_id` | inner | 10 | 10 | 280.00 → 280.00 | SAFE |
| `refund` → `ord_header` | `order_id=order_id` | inner | 10 | 18 | 280.00 → 490.00 | FANOUT |
| `refund` → `ord_line` | `tenant_id=tenant_id AND order_id=order_id AND line_no=line_no` | inner | 10 | 10 | 280.00 → 280.00 | SAFE |
| `refund` → `ord_line` | `order_id=order_id AND line_no=line_no` | inner | 10 | 18 | 280.00 → 490.00 | FANOUT |
| `ord_line` → `refund` | `tenant_id=tenant_id AND order_id=order_id AND line_no=line_no` | left | 15 | 19 | 1,960.00 → 2,760.00 | FANOUT |
| `ord_header` → `status_code` | `status_cd=code` | inner | 11 | 22 | — | FANOUT |
| `ord_header` → `status_code` | `status_cd=code AND 'ORDER'=code_type` | inner | 11 | 11 | — | SAFE |
| `refund` → `status_code` | `status_cd=code` | inner | 10 | 19 | — | FANOUT |
| `refund` → `status_code` | `status_cd=code AND 'REFUND'=code_type` | inner | 10 | 10 | — | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `hist_bu_net_sales_v` | 否 | refreshed_at = 2026-08-15 02:00:00 早于明细最大日期 2026-09-29；其值等于按截止日 2026-08-15 用明细重算的「行净额（扣折扣）、扣截止日前有效退款、退款计入原单据期间」，是该时点的快照 |
| `ord_header` | 是 | 明细或码表，按接入条件使用 |
| `ord_line` | 是 | 明细或码表，按接入条件使用 |
| `refund` | 是 | 明细或码表，按接入条件使用 |
| `status_code` | 是 | 明细或码表，按接入条件使用 |

### 已验证结论

- ord_line.line_amount_cents = qty × unit_price_cents（15/15 行），是折前金额（P046）
- ord_line.discount_cents 在 0 与 line_amount_cents 之间（15/15 行），净额需扣减折扣（P046）
- refund.amount 全部为正数（500 至 6000）（P009）
- ord_header.status_cd 有效值 ['1']（paid），排除 ['2']（P036, P038, P039）
- ord_header.order_date 范围 2026-04-10 至 2026-09-29；refund.refund_date 范围 2026-04-20 至 2026-10-08（P005, P009）

### 指标口径候选（条件试算，业务确认前保留分歧）

**src_a_alt1**（trial）：退款计入原单据期间；扣减状态 settled；扣 discount_cents；头表状态 paid；按全键连接、退款先按行预聚合

声明口径：`pending_refund=EXCLUDE`，`period_attribution=ORIGINAL_DOC_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 470.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 510.00 | 结果 |

**src_a_alt2**（trial）：退款计入原单据期间；扣减状态 settled/pending；扣 discount_cents；头表状态 paid；按全键连接、退款先按行预聚合

声明口径：`pending_refund=INCLUDE`，`period_attribution=ORIGINAL_DOC_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 470.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 500.00 | 结果 |

**src_a_alt3**（trial）：退款计入退款日期期间；扣减状态 settled；扣 discount_cents；头表状态 paid；按全键连接、退款先按行预聚合

声明口径：`pending_refund=EXCLUDE`，`period_attribution=REFUND_EVENT_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 490.00 | 结果 |
| ENT | 2026Q4 | -20.00 | 跨期诊断，不进入比较 |
| RET | 2026Q2 | 190.00 | 结果 |
| RET | 2026Q3 | 480.00 | 结果 |

**src_a_alt4**（trial）：退款计入退款日期期间；扣减状态 settled/pending；扣 discount_cents；头表状态 paid；按全键连接、退款先按行预聚合

声明口径：`pending_refund=INCLUDE`，`period_attribution=REFUND_EVENT_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 490.00 | 结果 |
| ENT | 2026Q4 | -20.00 | 跨期诊断，不进入比较 |
| RET | 2026Q2 | 190.00 | 结果 |
| RET | 2026Q3 | 470.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| SRC_A-REFUND-STATUS | PENDING_REFUND | `refund.status_cd` | 状态为 1=pending 的退款是否扣减？ | 只扣有效退款；有效与待处理都扣 | 扣减待处理退款的影响：RET 2026Q3 -1000 分 | TRIAL_ONLY |
| SRC_A-WINDOW | COMPARISON_WINDOW | `ord_header.order_date` | 「变化」比较哪两个期间？数据覆盖 2026-04-10 至 2026-09-29，默认按自然季度比较 2026Q3 与 2026Q2。 | 2026Q3 与 2026Q2（自然季度）；按财务日历 | 改变全部数值 | DEFER |
| SRC_A-REFUND-ATTRIBUTION | REFUND_ATTRIBUTION | `refund.refund_date, ord_header.order_date` | refund 计入原单据日期所在期间，还是 refund_date 所在期间？ | 原单据期间（会追溯改写已出数期间）；退款发生期间 | 原单据期间 vs 退款期间（src_a_alt1 vs src_a_alt3）：ENT 变化 +3000 vs +5000 分; RET 变化 +35000 vs +29000 分 | DEFER |
| SRC_A-CUTOFF | CUTOFF_DATE | `refund.refund_date, ord_header.order_date` | 数值以哪天为数据截止日？最晚单据 2026-09-29，refund 最晚到 2026-10-08，季末之后仍在产生针对本期单据的退款，不同截止日得到不同数值。 | 截止到季末；截止到最新退款日；冻结到约定日期 | 按退款期间归属时，季末之后的退款落入下一季度 | DEFER |

### 抽样成本

SQL 46 次（失败 0），元数据调用 6 次，返回行 78，其中明细样本行 26。

## 数据源 `src_b`

- **技术接入**：ACCEPT_WITH_CONDITIONS。键、粒度、连接倍增和过期对象都已用数据验证，可按接入条件无损读取；口径问题不影响技术接入。
- **正式指标发布**：BLOCK_FORMAL_RELEASE（输出方式 CONDITIONAL_TRIAL）。存在阻塞正式出数的未确认口径：SRC_B-REFUND-TAX-BASIS：credit_memo.amount 是含税金额还是不含税金额？表中没有税额列，6 笔里只有 4 笔能按 13% 税率拆出整数分。；SRC_B-BUSINESS-LINE：src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？。金额只作条件试算。

**接入条件**

- sales_doc 的键必须带 company：(company, doc_no)；单用 (doc_no) 有 2 行重复。
- sales_doc_item 的键必须带 company：(company, doc_no, item_seq)；单用 (doc_no, item_seq) 有 2 行重复。
- credit_memo 必须先按 (company, ref_doc_no, ref_item_seq) 预聚合再连接 sales_doc_item；直接连接使 sales_doc_item.amount 从 231650 变成 254250。

**阻塞项**

- SRC_B-REFUND-TAX-BASIS：credit_memo.amount 是含税金额还是不含税金额？表中没有税额列，6 笔里只有 4 笔能按 13% 税率拆出整数分。
- SRC_B-BUSINESS-LINE：src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `credit_memo` | refund_like（挂在行表下，含金额） | `memo_no` | P055 |
| `doc_state_map` | code_table | `state` | P057 |
| `rpt_segment_sales_legacy` | derived_summary | `segment, fiscal_month` | P064 |
| `sales_doc` | order_header（无父表） | `company, doc_no` | P065 |
| `sales_doc_item` | order_line（挂在头表下，含金额） | `company, doc_no, item_seq` | P071 |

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

- sales_doc_item.amount 含税：tax_amount / (amount − tax_amount) 在全部行恒为 0.1300（P095）
- credit_memo.amount 全部为负数（-11300 至 -3000）（P055）
- sales_doc.doc_state 有效值 ['A']（Released），排除 ['X']（P089, P093）
- sales_doc.doc_dt 范围 2026-04-12 至 2026-09-20；credit_memo.memo_dt 范围 2026-04-30 至 2026-10-05（P061, P055）

### 指标口径候选（条件试算，业务确认前保留分歧）

**src_b_alt1**（trial）：退款计入原单据期间；销售不含税；贷项金额视为不含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_EXCLUSIVE`，`period_attribution=ORIGINAL_DOC_PERIOD`，`sales_tax_basis=TAX_EXCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 63.50 | 结果 |
| CONS | 2026Q3 | 187.00 | 结果 |
| CORP | 2026Q2 | 670.00 | 结果 |
| CORP | 2026Q3 | 287.00 | 结果 |
| PUB | 2026Q3 | 400.00 | 结果 |

**src_b_alt2**（trial）：退款计入退款日期期间；销售不含税；贷项金额视为不含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_EXCLUSIVE`，`period_attribution=REFUND_EVENT_PERIOD`，`sales_tax_basis=TAX_EXCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 93.50 | 结果 |
| CONS | 2026Q3 | 157.00 | 结果 |
| CORP | 2026Q2 | 670.00 | 结果 |
| CORP | 2026Q3 | 343.50 | 结果 |
| CORP | 2026Q4 | -56.50 | 跨期诊断，不进入比较 |
| PUB | 2026Q3 | 400.00 | 结果 |

**src_b_alt3**（trial）：退款计入原单据期间；销售不含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=ORIGINAL_DOC_PERIOD`，`sales_tax_basis=TAX_EXCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 73.45 | 结果 |
| CONS | 2026Q3 | 200.00 | 结果 |
| CORP | 2026Q2 | 673.45 | 结果 |
| CORP | 2026Q3 | 300.00 | 结果 |
| PUB | 2026Q3 | 400.00 | 结果 |

**src_b_alt4**（trial）：退款计入退款日期期间；销售不含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=REFUND_EVENT_PERIOD`，`sales_tax_basis=TAX_EXCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 100.00 | 结果 |
| CONS | 2026Q3 | 173.45 | 结果 |
| CORP | 2026Q2 | 673.45 | 结果 |
| CORP | 2026Q3 | 350.00 | 结果 |
| CORP | 2026Q4 | -50.00 | 跨期诊断，不进入比较 |
| PUB | 2026Q3 | 400.00 | 结果 |

**src_b_alt5**（trial）：退款计入原单据期间；销售含税；贷项金额视为不含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_EXCLUSIVE`，`period_attribution=ORIGINAL_DOC_PERIOD`，`sales_tax_basis=TAX_INCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 71.76 | 结果 |
| CONS | 2026Q3 | 211.31 | 结果 |
| CORP | 2026Q2 | 757.10 | 结果 |
| CORP | 2026Q3 | 324.31 | 结果 |
| PUB | 2026Q3 | 452.00 | 结果 |

**src_b_alt6**（trial）：退款计入退款日期期间；销售含税；贷项金额视为不含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_EXCLUSIVE`，`period_attribution=REFUND_EVENT_PERIOD`，`sales_tax_basis=TAX_INCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 105.66 | 结果 |
| CONS | 2026Q3 | 177.41 | 结果 |
| CORP | 2026Q2 | 757.10 | 结果 |
| CORP | 2026Q3 | 388.16 | 结果 |
| CORP | 2026Q4 | -63.85 | 跨期诊断，不进入比较 |
| PUB | 2026Q3 | 452.00 | 结果 |

**src_b_alt7**（trial）：退款计入原单据期间；销售含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`memo_tax_basis=TAX_INCLUSIVE`，`period_attribution=ORIGINAL_DOC_PERIOD`，`sales_tax_basis=TAX_INCLUSIVE`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 83.00 | 结果 |
| CONS | 2026Q3 | 226.00 | 结果 |
| CORP | 2026Q2 | 761.00 | 结果 |
| CORP | 2026Q3 | 339.00 | 结果 |
| PUB | 2026Q3 | 452.00 | 结果 |

**src_b_alt8**（trial）：退款计入退款日期期间；销售含税；贷项金额视为含税；头表状态 Released；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）；按全键连接、退款先按行预聚合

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
| SRC_B-REFUND-TAX-BASIS | MEMO_TAX_BASIS | `credit_memo.amount` | credit_memo.amount 是含税金额还是不含税金额？表中没有税额列，6 笔里只有 4 笔能按 13% 税率拆出整数分。 | 含税；不含税；按单据类型不同 | 不含税口径下，贷项视为不含税 vs 含税（分）：CONS 2026Q2: 6350 vs 7345; CONS 2026Q3: 18700 vs 20000; CORP 2026Q2: 67000 vs 67345; CORP 2026Q3: 28700 vs 30000 | BLOCK |
| SRC_B-SALES-REPORTING-TAX | SALES_REPORTING_TAX_BASIS | `sales_doc_item.amount, sales_doc_item.tax_amount` | 净销售额对外报告按含税还是不含税口径？sales_doc_item.amount 含税，tax_amount 单独给出。 | 含税；不含税 | 见本源各备选口径的金额差 | DEFER |
| SRC_B-HEADER-STATUS | HEADER_STATUS_UNCLEAR | `sales_doc.doc_state` | 状态 H=Held 的单据是否计入已成交？ | 计入；不计入 | 见状态分布 | TRIAL_ONLY |
| SRC_B-REFUND-EFFECTIVE | REFUND_EFFECTIVE_STATUS | `credit_memo.amount` | credit_memo 没有状态字段。表中每一笔是否都已生效、都应扣减？ | 全部扣减；另有审批状态来源 | 全部扣减时按本源备选口径计 | TRIAL_ONLY |
| SRC_B-BUSINESS-LINE | BUSINESS_LINE_MAPPING | `sales_doc.segment` | src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？ | 是业务线；是客户分群或其他维度，另给映射 | 决定按什么维度出数 | BLOCK |
| SRC_B-WINDOW | COMPARISON_WINDOW | `sales_doc.doc_dt` | 「变化」比较哪两个期间？数据覆盖 2026-04-12 至 2026-09-20，默认按自然季度比较 2026Q3 与 2026Q2。 | 2026Q3 与 2026Q2（自然季度）；按财务日历 | 改变全部数值 | DEFER |
| SRC_B-REFUND-ATTRIBUTION | REFUND_ATTRIBUTION | `credit_memo.memo_dt, sales_doc.doc_dt` | credit_memo 计入原单据日期所在期间，还是 memo_dt 所在期间？ | 原单据期间（会追溯改写已出数期间）；退款发生期间 | 原单据期间 vs 退款期间（src_b_alt1 vs src_b_alt2）：CONS 变化 +12350 vs +6350 分; CORP 变化 -38300 vs -32650 分; PUB 变化 +40000 vs +40000 分 | DEFER |
| SRC_B-CUTOFF | CUTOFF_DATE | `credit_memo.memo_dt, sales_doc.doc_dt` | 数值以哪天为数据截止日？最晚单据 2026-09-20，credit_memo 最晚到 2026-10-05，季末之后仍在产生针对本期单据的退款，不同截止日得到不同数值。 | 截止到季末；截止到最新退款日；冻结到约定日期 | 按退款期间归属时，季末之后的退款落入下一季度 | DEFER |

### 抽样成本

SQL 42 次（失败 0），元数据调用 6 次，返回行 71，其中明细样本行 26。

## 备注

按疑点逐步补证据：每条结论引用探查日志；名称只用于提出疑点，状态有效性词表、码表类型的名称相似度选择和业务线词表三处为推断，已在 hypotheses 中标注。
