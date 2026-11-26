# 接入决策包：evidence_driven

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`evidence_driven`
- 格式：`s01-decision-package/v2`

## 数据源 `src_c`

- **技术接入**：ACCEPT_WITH_CONDITIONS。键、粒度、连接倍增和过期对象都已用数据验证，可按接入条件无损读取；口径问题不影响技术接入。
- **正式指标发布**：DEFER_FORMAL_RELEASE（输出方式 CONDITIONAL_TRIAL）。3 个口径问题未确认前暂缓正式发布；已给出 4 套声明口径的条件试算。

**接入条件**

- sale_head 的键必须带 region：(region, sale_no)；单用 (sale_no) 有 2 行重复。
- sale_item 的键必须带 region：(region, sale_no, seq)；单用 (sale_no, seq) 有 2 行重复。
- sale_return 必须先按 (region, sale_no, seq) 预聚合再连接 sale_item；直接连接使 sale_item.amount 从 36000 变成 39000。
- 业务线取 sale_head.biz_unit（按列名推断，请业务方确认取值清单）。

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `lookup` | code_table | `cd` | P003 |
| `sale_head` | order_header（无父表） | `region, sale_no` | P010 |
| `sale_item` | order_line（挂在头表下，含金额） | `region, sale_no, seq` | P016 |
| `sale_return` | refund_like（挂在行表下，含金额） | `return_id` | P009 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `sale_head` | `sale_no` | 8 | 6 | 0.25 | 0 |
| `sale_head` | `region, sale_no` | 8 | 8 | 0.0 | 0 |
| `sale_item` | `sale_no, seq` | 11 | 9 | 0.1818 | 0 |
| `sale_item` | `region, sale_no, seq` | 11 | 11 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `sale_item` → `sale_head` | `region=region AND sale_no=sale_no` | inner | 11 | 11 | 360.00 → 360.00 | SAFE |
| `sale_item` → `sale_head` | `sale_no=sale_no` | inner | 11 | 16 | 360.00 → 555.00 | FANOUT |
| `sale_return` → `sale_head` | `region=region AND sale_no=sale_no` | inner | 7 | 7 | 52.00 → 52.00 | SAFE |
| `sale_return` → `sale_head` | `sale_no=sale_no` | inner | 7 | 11 | 52.00 → 87.00 | FANOUT |
| `sale_return` → `sale_item` | `region=region AND sale_no=sale_no AND seq=seq` | inner | 7 | 7 | 52.00 → 52.00 | SAFE |
| `sale_return` → `sale_item` | `sale_no=sale_no AND seq=seq` | inner | 7 | 11 | 52.00 → 87.00 | FANOUT |
| `sale_item` → `sale_return` | `region=region AND sale_no=sale_no AND seq=seq` | left | 11 | 12 | 360.00 → 390.00 | FANOUT |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `lookup` | 是 | 明细或码表，按接入条件使用 |
| `sale_head` | 是 | 明细或码表，按接入条件使用 |
| `sale_item` | 是 | 明细或码表，按接入条件使用 |
| `sale_return` | 是 | 明细或码表，按接入条件使用 |

### 已验证结论

- sale_item.amount = qty × unit_price（11/11 行），是折前金额（P041）
- sale_return.ret_amount 全部为正数（300 至 1500）（P009）
- sale_head.st 有效值 ['S', 'P']（settled, paid），排除 ['X', 'C']（P034, P036）
- sale_head.sale_date 范围 2026-04-08 至 2026-09-14；sale_return.ret_date 范围 2026-04-20 至 2026-10-04（P005, P009）

### 指标口径候选（条件试算，业务确认前保留分歧）

**src_c_alt1**（trial）：退款计入原单据期间；扣减状态 settled/paid；头表状态 settled/paid；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`pending_refund=EXCLUDE`，`period_attribution=ORIGINAL_DOC_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| FOOD | 2026Q2 | 43.00 | 结果 |
| FOOD | 2026Q3 | 117.00 | 结果 |
| HOME | 2026Q2 | 75.00 | 结果 |
| HOME | 2026Q3 | 75.00 | 结果 |

**src_c_alt2**（trial）：退款计入原单据期间；扣减状态 settled/paid/pending；头表状态 settled/paid；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`pending_refund=INCLUDE`，`period_attribution=ORIGINAL_DOC_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| FOOD | 2026Q2 | 43.00 | 结果 |
| FOOD | 2026Q3 | 107.00 | 结果 |
| HOME | 2026Q2 | 75.00 | 结果 |
| HOME | 2026Q3 | 75.00 | 结果 |

**src_c_alt3**（trial）：退款计入退款日期期间；扣减状态 settled/paid；头表状态 settled/paid；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`pending_refund=EXCLUDE`，`period_attribution=REFUND_EVENT_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| FOOD | 2026Q2 | 50.00 | 结果 |
| FOOD | 2026Q3 | 118.00 | 结果 |
| FOOD | 2026Q4 | -8.00 | 跨期诊断，不进入比较 |
| HOME | 2026Q2 | 75.00 | 结果 |
| HOME | 2026Q3 | 75.00 | 结果 |

**src_c_alt4**（trial）：退款计入退款日期期间；扣减状态 settled/paid/pending；头表状态 settled/paid；假设：金额已是折后金额（数据源没有折扣字段，未经确认）；按全键连接、退款先按行预聚合

声明口径：`pending_refund=INCLUDE`，`period_attribution=REFUND_EVENT_PERIOD`

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| FOOD | 2026Q2 | 50.00 | 结果 |
| FOOD | 2026Q3 | 108.00 | 结果 |
| FOOD | 2026Q4 | -8.00 | 跨期诊断，不进入比较 |
| HOME | 2026Q2 | 75.00 | 结果 |
| HOME | 2026Q3 | 75.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| SRC_C-DISCOUNT | DISCOUNT_APPLIED | `sale_item.amount` | src_c 没有折扣字段。sale_item.amount 是否已经是折后金额？如果不是，折扣记录在哪里？ | 已是折后金额；折扣在其他系统，需补接入 | 无法量化：数据中没有折扣信息 | TRIAL_ONLY |
| SRC_C-HEADER-STATUS | HEADER_STATUS_UNCLEAR | `sale_head.st` | 状态 W=pending 的单据是否计入已成交？ | 计入；不计入 | 见状态分布 | TRIAL_ONLY |
| SRC_C-REFUND-STATUS | PENDING_REFUND | `sale_return.rst` | 状态为 W=pending 的退款是否扣减？ | 只扣有效退款；有效与待处理都扣 | 扣减待处理退款的影响：FOOD 2026Q3 -1000 分 | TRIAL_ONLY |
| SRC_C-WINDOW | COMPARISON_WINDOW | `sale_head.sale_date` | 「变化」比较哪两个期间？数据覆盖 2026-04-08 至 2026-09-14，默认按自然季度比较 2026Q3 与 2026Q2。 | 2026Q3 与 2026Q2（自然季度）；按财务日历 | 改变全部数值 | DEFER |
| SRC_C-REFUND-ATTRIBUTION | REFUND_ATTRIBUTION | `sale_return.ret_date, sale_head.sale_date` | sale_return 计入原单据日期所在期间，还是 ret_date 所在期间？ | 原单据期间（会追溯改写已出数期间）；退款发生期间 | 原单据期间 vs 退款期间（src_c_alt1 vs src_c_alt3）：FOOD 变化 +7400 vs +6800 分; HOME 变化 +0 vs +0 分 | DEFER |
| SRC_C-CUTOFF | CUTOFF_DATE | `sale_return.ret_date, sale_head.sale_date` | 数值以哪天为数据截止日？最晚单据 2026-09-14，sale_return 最晚到 2026-10-04，季末之后仍在产生针对本期单据的退款，不同截止日得到不同数值。 | 截止到季末；截止到最新退款日；冻结到约定日期 | 按退款期间归属时，季末之后的退款落入下一季度 | DEFER |

### 抽样成本

SQL 38 次（失败 0），元数据调用 5 次，返回行 61，其中明细样本行 22。

## 备注

按疑点逐步补证据：每条结论引用探查日志；名称只用于提出疑点，状态有效性词表、码表类型的名称相似度选择和业务线词表三处为推断，已在 hypotheses 中标注。
