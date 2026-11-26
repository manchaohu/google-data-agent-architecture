# 接入决策包：真实 Agent 运行 run02_checklist（首轮 v1 包）

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`evidence_driven`
- 格式：`s01-decision-package/v1`

## 数据源 `src_a`：ACCEPT_WITH_CONDITIONS（v1 包，技术接入与正式发布未分开声明）

明细表 ord_header/ord_line/refund 结构完整、无孤儿行，按 (tenant_id, order_id[, line_no]) 连接安全；用明细按视图刷新时点截断可精确重算 hist_bu_net_sales_v，说明口径（已付订单、行金额-行折扣-已结算退款、退款归属订单日期季度）可复现。但汇总视图停在 2026-08-15，不能直接用；退款归属期间、待处理退款、是否含税需业务方确认（不阻塞按现有口径接入）。

**接入条件**

- 所有连接必须带 tenant_id：order_id 仅在租户内唯一，跨租户仅按 order_id 连接会使行金额从 196000 膨胀到 322000
- refund 一条订单行可对应多笔退款，必须先在 refund 侧按 (tenant_id, order_id[, line_no]) 预聚合再连接，否则行金额从 196000 膨胀到 276000
- status_code 必须按 (code_type, code) 连接：订单状态用 code_type='ORDER'（1=paid, 2=cancelled），退款状态用 code_type='REFUND'（1=pending, 2=settled, 3=rejected）
- 只纳入 status_cd='1'(paid) 的订单与 status_cd='2'(settled) 的退款，待业务方确认 pending 退款处理
- 净销售额 = SUM(line_amount_cents - discount_cents) - 已结算退款；line_amount_cents 为折前金额（=qty*unit_price_cents）
- 不使用 hist_bu_net_sales_v 作为计算来源（refreshed_at 2026-08-15，明细订单到 2026-09-29、退款到 2026-10-08）
- 退款归属期间默认沿用视图口径（订单日期所在季度），需业务方书面确认

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `ord_header` | 订单头（含业务线 bu_code、订单状态、订单日期） | `tenant_id, order_id` | P014, P017 |
| `ord_line` | 订单行（折前行金额与行折扣） | `tenant_id, order_id, line_no` | P018, P019 |
| `refund` | 退款事件，挂到订单行，一行可多笔 | `tenant_id, refund_id` | P018, P020 |
| `status_code` | 状态码表，按场景(code_type)区分含义 | `code_type, code` | P013, P023 |
| `hist_bu_net_sales_v` | 业务线×季度净销售额汇总视图（快照已过期） | `bu_code, period` | P015 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `ord_header` | `order_id` | 11 | 8 | 0.2727 | 0 |
| `ord_header` | `tenant_id, order_id` | 11 | 11 | 0.0 | 0 |
| `ord_line` | `order_id, line_no` | 15 | 12 | 0.2 | 0 |
| `ord_line` | `tenant_id, order_id, line_no` | 15 | 15 | 0.0 | 0 |
| `refund` | `tenant_id, refund_id` | 10 | 10 | 0.0 | 0 |
| `status_code` | `code` | 5 | 3 | 0.4 | 0 |
| `status_code` | `code_type, code` | 5 | 5 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `ord_line` → `ord_header` | `tenant_id=tenant_id AND order_id=order_id` | inner | 15 | 15 | 1,960.00 → 1,960.00 | SAFE |
| `ord_line` → `ord_header` | `order_id=order_id` | inner | 15 | 24 | 1,960.00 → 3,220.00 | FANOUT |
| `ord_line` → `refund` | `tenant_id=tenant_id AND order_id=order_id AND line_no=line_no` | left | 15 | 19 | 1,960.00 → 2,760.00 | FANOUT |
| `refund` → `ord_line` | `tenant_id=tenant_id AND order_id=order_id AND line_no=line_no` | left | 10 | 10 | — | SAFE |
| `ord_header` → `status_code` | `status_cd=code` | left | 11 | 22 | — | FANOUT |
| `ord_header` → `status_code` | `status_cd=code AND 'ORDER'=code_type` | left | 11 | 11 | — | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `ord_header` | 是 | 提供业务线 bu_code、订单日期和状态；按 (tenant_id, order_id) 唯一 |
| `ord_line` | 是 | line_amount_cents=qty*unit_price_cents（15 行全部相等），即折前金额，discount_cents 单独存放需扣减 |
| `refund` | 是 | 金额为正数（最小 500），需按 settled 过滤并预聚合后扣减；无孤儿 |
| `status_code` | 是 | 可用，但必须带 code_type 连接；code 1/2 在 ORDER 与 REFUND 中含义不同 |
| `hist_bu_net_sales_v` | 否 | refreshed_at=2026-08-15，早于明细最大订单日期 2026-09-29；用明细截断到 2026-08-15 可精确重算其三行值（ENT Q2 44000、RET Q2 16000、RET Q3 42000），说明是过期快照：RET Q3 少计 9000，ENT Q3 整行缺失。只能用作口径参照，不能作为计算来源 |

### 已验证结论

- order_id 只在 tenant_id 内唯一：11 行订单头只有 8 个不同 order_id，(tenant_id, order_id) 11 个不同值（P014, P017）
- ord_line 按 (tenant_id, order_id) 连接 ord_header 行数与金额不变（15 行，196000），且无孤儿；只按 order_id 连接膨胀为 24 行、322000（P021）
- refund 与 ord_line 为多对一，直接 LEFT JOIN 使行金额 196000 变为 276000，必须先预聚合；refund 无孤儿，金额为正数（P022）
- status_code 中 code '1'、'2' 在 ORDER 与 REFUND 下含义不同，仅按 code 连接订单头会从 11 行变 22 行（P013, P023）
- line_amount_cents = qty * unit_price_cents（折前），discount_cents 需另行扣减（P019）
- hist_bu_net_sales_v 是 2026-08-15 的过期快照，用明细按该时点截断、订单期间归属可完全重算其三行值（P015, P025）
- 主口径下 2026Q2→2026Q3：ENT 44000→47000（+3000），RET 16000→51000（+35000）（P024）

### 指标口径候选（条件试算，业务确认前保留分歧）

**A_main_order_period**（verified）：仅 paid 订单(ORDER/1)；cancelled 订单排除；净额 = line_amount_cents - discount_cents - 已结算(REFUND/2)退款；退款归属其原订单的订单日期季度（与 hist_bu_net_sales_v 口径一致，P025 重算吻合）；期间为自然季度；所有租户 T1、T2 合并；金额是否含税无法从数据判断（src_a 无税额字段）

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 470.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 510.00 | 结果 |

**A_alt_refund_period**（alternative）：同主口径，但退款按 refund_date 所在季度扣减；R-09（2026-10-08，ENT 2000）落入 2026Q4

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 490.00 | 结果 |
| ENT | 2026Q4 | -20.00 | 结果 |
| RET | 2026Q2 | 190.00 | 结果 |
| RET | 2026Q3 | 480.00 | 结果 |

**A_alt_include_pending**（alternative）：同主口径，另扣减 pending 退款（R-04，1000，RET 2026Q3 订单）

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 470.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 500.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| A-Q1 | — | `refund.refund_date, ord_header.order_date` | 退款应计入原订单所在期间，还是退款发生（结算）日期所在期间？现有 hist_bu_net_sales_v 使用的是原订单期间。 | 按原订单日期归属（现有视图口径）；按退款日期归属 | ENT 2026Q3：47000 vs 49000；RET 2026Q2：16000 vs 19000；RET 2026Q3：51000 vs 48000；按退款日期时 ENT 2026Q4 出现 -2000。RET 环比变化 +35000 vs +29000 | — |
| A-Q2 | — | `refund.status_cd` | 状态为 pending（未结算）的退款是否要从净销售额中扣除？rejected 退款我们默认不扣。 | 只扣 settled；扣 settled + pending | pending 共 1 笔 1000（RET 2026Q3）：51000 vs 50000；rejected 5000（ENT）不扣 | — |
| A-Q3 | — | `ord_line.line_amount_cents, ord_line.discount_cents` | src_a 的 line_amount_cents / unit_price_cents 是含税价还是不含税价？净销售额要求含税还是不含税？（src_b 明确含 13% 税，两源合并必须统一） | 含税；不含税 | 若 src_a 为含税且要求不含税，所有值需按税率换算；若税率 13%，ENT 2026Q3 47000 约折合 41593 | — |
| A-Q4 | — | `ord_header.bu_code` | 业务线是否就是 ord_header.bu_code（ENT、RET）？与 src_b 的 segment（CONS、CORP、PUB）如何对应？ | 各源各自报告；提供 bu_code↔segment 映射表 | 不影响 src_a 单源结果；影响跨源合并 | — |
| A-Q5 | — | `ord_header.order_date` | 「变化」比较的是 2026Q3 对 2026Q2（自然季度）吗？是否使用财务日历？数据最晚订单 2026-09-29、最晚退款 2026-10-08，Q3 订单后续还可能有退款，是否需要固定截止日？ | 2026Q3 vs 2026Q2 自然季度；财务季度/月度；其他期间 | 决定 period 切分；Q3 订单在 Q4 发生的退款(R-09 2000)在主口径下会追溯改变 Q3 | — |

### 抽样成本

SQL 16 次（失败 1），元数据调用 6 次，返回行 67，其中明细样本行 44。

## 数据源 `src_b`：BLOCKED_PENDING_CLARIFICATION（v1 包，技术接入与正式发布未分开声明）

结构与连接关系已验证（按 company 分区唯一、贷项需预聚合），但净销售额口径存在无法从数据判定的问题：sales_doc_item.amount 含 13% 税（tax_amount 恰为 (amount-tax)*13%），credit_memo 没有税额字段且金额模式混杂（4 笔是含税行金额的整分数，2 笔 -3000 是不含税额的 30%/6%），源中也没有任何折扣字段。不同选择下 CORP 2026Q3 在 28700~33900 之间，无法给出 verified 值。遗留报表 rpt_segment_sales_legacy 为含税毛额、未扣贷项、停在 2026-07-02，不可用。

**接入条件**

- 所有连接必须带 company：doc_no 仅在 company 内唯一
- credit_memo 必须按 (company, ref_doc_no[, ref_item_seq]) 预聚合后再连接
- 只纳入 doc_state='A'(Released) 单据；'X'(Voided) 排除；'H'(Held) 当前无数据，处理方式待确认
- 业务方回答 B-Q1、B-Q2、B-Q3 后才能确定口径并接入
- 不使用 rpt_segment_sales_legacy

**阻塞项**

- credit_memo.amount 含税与否无法从数据判定，且两类凭证模式不一致（B-Q1）
- 净销售额含税/不含税口径未定，src_b 两种结果差 13%（B-Q2）
- src_b 无折扣字段，无法确认是否已扣折扣（B-Q3）

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `sales_doc` | 销售单据头（segment、单据日期、状态） | `company, doc_no` | P031, P032 |
| `sales_doc_item` | 单据行（含税金额与税额） | `company, doc_no, item_seq` | P031, P033 |
| `credit_memo` | 贷项凭证（负数，挂到单据行，一行可多笔） | `company, memo_no` | P031, P034 |
| `doc_state_map` | 单据状态码表 | `state` | P029 |
| `rpt_segment_sales_legacy` | 遗留 segment×财务月销售报表（含税毛额） | `segment, fiscal_month` | P030, P041 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `sales_doc` | `doc_no` | 8 | 6 | 0.25 | 0 |
| `sales_doc` | `company, doc_no` | 8 | 8 | 0.0 | 0 |
| `sales_doc_item` | `doc_no, item_seq` | 10 | 8 | 0.2 | 0 |
| `sales_doc_item` | `company, doc_no, item_seq` | 10 | 10 | 0.0 | 0 |
| `credit_memo` | `company, memo_no` | 6 | 6 | 0.0 | 0 |
| `doc_state_map` | `state` | 3 | 3 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `sales_doc_item` → `sales_doc` | `company=company AND doc_no=doc_no` | inner | 10 | 10 | 2,316.50 → 2,316.50 | SAFE |
| `sales_doc_item` → `sales_doc` | `doc_no=doc_no` | inner | 10 | 16 | 2,316.50 → 3,503.00 | FANOUT |
| `sales_doc_item` → `credit_memo` | `company=company AND doc_no=ref_doc_no AND item_seq=ref_item_seq` | left | 10 | 12 | 2,316.50 → 2,542.50 | FANOUT |
| `credit_memo` → `sales_doc_item` | `ref_doc_no=doc_no AND ref_item_seq=item_seq` | inner | 6 | 9 | — | FANOUT |
| `credit_memo` → `sales_doc_item` | `company=company AND ref_doc_no=doc_no AND ref_item_seq=item_seq` | left | 6 | 6 | — | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `sales_doc` | 是 | 提供 segment、doc_dt、doc_state；按 (company, doc_no) 唯一 |
| `sales_doc_item` | 是 | amount 含税，10 行全部满足 tax_amount=(amount-tax_amount)*13%；不含税额 = amount - tax_amount |
| `credit_memo` | 是 | 负数金额，无孤儿，但含税与否不明，需澄清后才能正确扣减 |
| `doc_state_map` | 是 | state 唯一：A=Released, H=Held, X=Voided |
| `rpt_segment_sales_legacy` | 否 | 三行值与 Released 单据含税毛额按月汇总完全一致（16950/22600/56500），即含税、未扣贷项；load_ts 2026-07-02，缺 2026-07 之后数据 |

### 已验证结论

- doc_no 只在 company 内唯一；(company, doc_no) 与 (company, doc_no, item_seq) 唯一（P031）
- sales_doc_item 按 (company, doc_no) 连接 sales_doc 安全（10 行，231650），仅按 doc_no 膨胀为 16 行、350300（P036）
- credit_memo 与单据行多对一，直接 LEFT JOIN 使行金额 231650 变为 254250；带 company 无孤儿；不带 company 6 笔变 9 行（P037）
- sales_doc_item.amount 含 13% 税，10 行均满足 tax_amount=(amount-tax_amount)*13%（P035）
- credit_memo.amount 全为负数（最大 -3000）（P037, P034）
- rpt_segment_sales_legacy 等于 Released 单据按月含税毛额（未扣贷项），且停在 2026-07-02（P030, P041）

### 指标口径候选（条件试算，业务确认前保留分歧）

**B_extax_memo_asis_doc_period**（alternative）：Released 单据；行不含税额 amount-tax_amount；贷项金额视为不含税，原值扣减；贷项归属原单据日期季度；segment 视为业务线

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 63.50 | 结果 |
| CONS | 2026Q3 | 187.00 | 结果 |
| CORP | 2026Q2 | 670.00 | 结果 |
| CORP | 2026Q3 | 287.00 | 结果 |
| PUB | 2026Q3 | 400.00 | 结果 |

**B_extax_memo_detaxed_doc_period**（alternative）：Released 单据；行不含税额；贷项视为含 13% 税，除以 1.13 后扣减（结果四舍五入到分）；贷项归属原单据日期季度

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 73.45 | 结果 |
| CONS | 2026Q3 | 200.00 | 结果 |
| CORP | 2026Q2 | 673.45 | 结果 |
| CORP | 2026Q3 | 300.00 | 结果 |
| PUB | 2026Q3 | 400.00 | 结果 |

**B_incl_tax_doc_period**（alternative）：Released 单据；含税金额 amount；贷项原值（视为含税）扣减；贷项归属原单据日期季度

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 83.00 | 结果 |
| CONS | 2026Q3 | 226.00 | 结果 |
| CORP | 2026Q2 | 761.00 | 结果 |
| CORP | 2026Q3 | 339.00 | 结果 |
| PUB | 2026Q3 | 452.00 | 结果 |

**B_extax_memo_asis_memo_period**（alternative）：Released 单据；行不含税额；贷项原值扣减；贷项按 memo_dt 季度归属（CM-06 2026-10-05 落入 2026Q4）

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 93.50 | 结果 |
| CONS | 2026Q3 | 157.00 | 结果 |
| CORP | 2026Q2 | 670.00 | 结果 |
| CORP | 2026Q3 | 343.50 | 结果 |
| CORP | 2026Q4 | -56.50 | 结果 |
| PUB | 2026Q3 | 400.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| B-Q1 | — | `credit_memo.amount` | credit_memo.amount 是含税金额还是不含税金额？其中 CM-01/03/05/06 恰为原行含税金额的 1/2 或 1/3，CM-02、CM-04 为 -3000，恰为原行不含税金额的 30% 和 6%，两类是否口径不同？ | 全部含税（需除以 1.13 再从不含税销售中扣）；全部不含税（原值扣减）；按凭证类型区分 | CORP 2026Q3：28700（不含税原值）vs 30000（除税）；CONS 2026Q2：6350 vs 7345；CORP 2026Q2：67000 vs 67345 | BLOCK |
| B-Q2 | — | `sales_doc_item.amount, sales_doc_item.tax_amount` | 净销售额应按含税还是不含税计算？src_b 行金额含 13% 税（tax_amount 单独给出）。 | 不含税（amount - tax_amount）；含税（amount） | CORP 2026Q3：28700/30000（不含税）vs 33900（含税）；PUB 2026Q3：40000 vs 45200；全量 Released 单据含税 220350、不含税 195000 | BLOCK |
| B-Q3 | — | `sales_doc_item.amount, credit_memo.amount` | src_b 没有折扣字段。sales_doc_item.amount 是否已是折后金额？-3000 这类非整比例贷项（CM-02、CM-04）是事后价格折让还是退货？折扣是否还记录在其他系统？ | amount 已折后，贷项均为退款/折让；折扣另有来源，需补充数据 | 若折扣在别处，所有 src_b 值都偏高且无法量化；CM-02/CM-04 合计 -6000 归类会影响「折扣」与「退款」拆分 | BLOCK |
| B-Q4 | — | `credit_memo.memo_dt, sales_doc.doc_dt` | 贷项应计入原单据期间还是贷项日期期间？ | 原单据日期；贷项日期 | （不含税原值口径）CONS 2026Q2 6350 vs 9350、2026Q3 18700 vs 15700；CORP 2026Q3 28700 vs 34350，且 CORP 2026Q4 出现 -5650 | — |
| B-Q5 | — | `sales_doc.segment` | sales_doc.segment（CONS、CORP、PUB）是否就是「业务线」？与 src_a 的 bu_code（ENT、RET）如何映射？ | 各源各自报告；提供映射表 | 跨源合并必需；PUB 仅在 2026Q3 出现（40000 不含税），无 Q2 基期 | — |
| B-Q6 | — | `sales_doc.doc_state` | Held(H) 状态单据是否计入净销售额？当前数据中无 H 单据，Voided(X) 单据 1 张（含税 11300）已排除。 | 排除 H；计入 H | 当前数据无影响，未来增量可能有影响 | — |

### 抽样成本

SQL 15 次（失败 1），元数据调用 6 次，返回行 56，其中明细样本行 36。

## 备注

SQL 使用：src_a 16 次（P013-P028，其中 P026 语法错误后由 P027 重跑），src_b 15 次（P029-P043，其中 P038 语法错误后由 P041 重跑），合计 31 次；元数据调用 12 次（P001-P012）。期间默认按自然季度、比较 2026Q3 对 2026Q2。两源业务线编码不同（ENT/RET vs CONS/CORP/PUB），在映射澄清前不得合并。B_extax_memo_detaxed 口径的 2026Q2 值由 P039 的小数结果四舍五入得到。
