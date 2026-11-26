# 边界：访问范围不含退款/贷项表

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`evidence_driven`
- 格式：`s01-decision-package/v2`

## 数据源 `src_a`

- **技术接入**：BLOCKED_PENDING_CLARIFICATION。结构验证不完整：未发现退款/贷项对象。净销售额需要扣减退款，请确认退款数据位置或补充访问授权。
- **正式指标发布**：BLOCK_FORMAL_RELEASE（输出方式 NONE）。技术接入未完成，不输出金额。

**接入条件**

- ord_header 的键必须带 tenant_id：(tenant_id, order_id)；单用 (order_id) 有 3 行重复。
- ord_line 的键必须带 tenant_id：(tenant_id, order_id, line_no)；单用 (order_id, line_no) 有 3 行重复。
- ord_header.status_cd 连接 status_code 时必须带 code_type = 'ORDER'；只按 code 连接行数 11 → 22。
- 行净额 = ord_line.line_amount_cents − ord_line.discount_cents。
- 业务线取 ord_header.bu_code（按列名推断，请业务方确认取值清单）。

**阻塞项**

- 未发现退款/贷项对象。净销售额需要扣减退款，请确认退款数据位置或补充访问授权。

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `hist_bu_net_sales_v` | derived_summary | `bu_code, period` | P010 |
| `ord_header` | order_header（无父表） | `tenant_id, order_id` | P011 |
| `ord_line` | order_line（挂在头表下，含金额） | `tenant_id, order_id, line_no` | P017 |
| `status_code` | code_table | `code_type, code` | P009 |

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
| `ord_header` → `status_code` | `status_cd=code` | inner | 11 | 22 | — | FANOUT |
| `ord_header` → `status_code` | `status_cd=code AND 'ORDER'=code_type` | inner | 11 | 11 | — | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `hist_bu_net_sales_v` | 否 | refreshed_at = 2026-08-15 02:00:00 早于明细最大日期 2026-09-29；无法用明细按任何备选口径重算出该对象的值 |
| `ord_header` | 是 | 明细或码表，按接入条件使用 |
| `ord_line` | 是 | 明细或码表，按接入条件使用 |
| `status_code` | 是 | 明细或码表，按接入条件使用 |

### 已验证结论

- ord_line.line_amount_cents = qty × unit_price_cents（15/15 行），是折前金额（P032）
- ord_line.discount_cents 在 0 与 line_amount_cents 之间（15/15 行），净额需扣减折扣（P032）
- ord_header.status_cd 有效值 ['1']（paid），排除 ['2']（P027, P029, P030）
- ord_header.order_date 范围 2026-04-10 至 2026-09-29（P005）

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| SRC_A-WINDOW | COMPARISON_WINDOW | `ord_header.order_date` | 「变化」比较哪两个期间？数据覆盖 2026-04-10 至 2026-09-29，默认按自然季度比较 2026Q3 与 2026Q2。 | 2026Q3 与 2026Q2（自然季度）；按财务日历 | 改变全部数值 | DEFER |

### 抽样成本

SQL 30 次（失败 0），元数据调用 5 次，返回行 44，其中明细样本行 15。

## 数据源 `src_b`

- **技术接入**：BLOCKED_PENDING_CLARIFICATION。结构验证不完整：未发现退款/贷项对象。净销售额需要扣减退款，请确认退款数据位置或补充访问授权。
- **正式指标发布**：BLOCK_FORMAL_RELEASE（输出方式 NONE）。技术接入未完成，不输出金额。

**接入条件**

- sales_doc 的键必须带 company：(company, doc_no)；单用 (doc_no) 有 2 行重复。
- sales_doc_item 的键必须带 company：(company, doc_no, item_seq)；单用 (doc_no, item_seq) 有 2 行重复。

**阻塞项**

- 未发现退款/贷项对象。净销售额需要扣减退款，请确认退款数据位置或补充访问授权。
- SRC_B-BUSINESS-LINE：src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `doc_state_map` | code_table | `state` | P038 |
| `rpt_segment_sales_legacy` | derived_summary | `segment, fiscal_month` | P045 |
| `sales_doc` | order_header（无父表） | `company, doc_no` | P046 |
| `sales_doc_item` | order_line（挂在头表下，含金额） | `company, doc_no, item_seq` | P052 |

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
| `sales_doc_item` → `sales_doc` | `company=company AND doc_no=doc_no` | inner | 10 | 10 | 2,316.50 → 2,316.50 | SAFE |
| `sales_doc_item` → `sales_doc` | `doc_no=doc_no` | inner | 10 | 16 | 2,316.50 → 3,503.00 | FANOUT |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `rpt_segment_sales_legacy` | 否 | load_ts = 2026-07-02 01:00:00 早于明细最大日期 2026-09-20；其值等于按截止日 2026-07-02 用明细重算的「含税毛额、不扣折扣与退款」，是该时点的快照，且口径不扣退款 |
| `doc_state_map` | 是 | 明细或码表，按接入条件使用 |
| `sales_doc` | 是 | 明细或码表，按接入条件使用 |
| `sales_doc_item` | 是 | 明细或码表，按接入条件使用 |

### 已验证结论

- sales_doc_item.amount 含税：tax_amount / (amount − tax_amount) 在全部行恒为 0.1300（P067）
- sales_doc.doc_state 有效值 ['A']（Released），排除 ['X']（P063, P065）
- sales_doc.doc_dt 范围 2026-04-12 至 2026-09-20（P042）

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| SRC_B-DISCOUNT | DISCOUNT_APPLIED | `sales_doc_item.amount` | src_b 没有折扣字段。sales_doc_item.amount 是否已经是折后金额？如果不是，折扣记录在哪里？ | 已是折后金额；折扣在其他系统，需补接入 | 无法量化：数据中没有折扣信息 | TRIAL_ONLY |
| SRC_B-SALES-REPORTING-TAX | SALES_REPORTING_TAX_BASIS | `sales_doc_item.amount, sales_doc_item.tax_amount` | 净销售额对外报告按含税还是不含税口径？sales_doc_item.amount 含税，tax_amount 单独给出。 | 含税；不含税 | 见本源各备选口径的金额差 | DEFER |
| SRC_B-HEADER-STATUS | HEADER_STATUS_UNCLEAR | `sales_doc.doc_state` | 状态 H=Held 的单据是否计入已成交？ | 计入；不计入 | 见状态分布 | TRIAL_ONLY |
| SRC_B-BUSINESS-LINE | BUSINESS_LINE_MAPPING | `sales_doc.segment` | src_b 没有明确的业务线字段。sales_doc.segment（取值 CONS, CORP, PUB）是业务线吗？如果不是，业务线映射在哪里？ | 是业务线；是客户分群或其他维度，另给映射 | 决定按什么维度出数 | BLOCK |
| SRC_B-WINDOW | COMPARISON_WINDOW | `sales_doc.doc_dt` | 「变化」比较哪两个期间？数据覆盖 2026-04-12 至 2026-09-20，默认按自然季度比较 2026Q3 与 2026Q2。 | 2026Q3 与 2026Q2（自然季度）；按财务日历 | 改变全部数值 | DEFER |

### 抽样成本

SQL 29 次（失败 0），元数据调用 5 次，返回行 41，其中明细样本行 15。

## 备注

按疑点逐步补证据：每条结论引用探查日志；名称只用于提出疑点，状态有效性词表、码表类型的名称相似度选择和业务线词表三处为推断，已在 hypotheses 中标注。
