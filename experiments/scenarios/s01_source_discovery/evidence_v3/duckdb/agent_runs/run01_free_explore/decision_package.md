# 接入决策包：真实 Agent 运行 run01_free_explore（首轮 v1 包）

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`free_explore`
- 格式：`s01-decision-package/v1`

## 数据源 `src_a`：ACCEPT_WITH_CONDITIONS（v1 包，技术接入与正式发布未分开声明）

订单头/行/退款三表结构完整、键可确定、无孤儿退款，可按明确口径复算出各业务线季度净销售额；现成视图 hist_bu_net_sales_v 的数值可被口径A在截至 2026-08-15 的数据上精确复现，说明口径A与既有口径一致，但该视图是过期快照，不能直接使用。需要按下列条件接入，并由业务方确认退款归属期间和待处理退款口径。

**接入条件**

- 订单头与订单行必须按 (tenant_id, order_id) 连接；order_id 跨租户重复，仅按 order_id 连接会把行金额从 196000 放大到 322000
- 退款必须先按 (tenant_id, order_id[, line_no]) 预聚合后再与订单数据合并；同一订单行可有多笔退款，直接 left join 会把行金额从 196000 放大到 276000
- 只计入 ord_header.status_cd='1'(paid) 的订单，排除 '2'(cancelled)
- 只扣减 refund.status_cd='2'(settled) 的退款；'1'(pending) 与 '3'(rejected) 不扣，pending 口径待业务确认
- 净销售额 = SUM(ord_line.line_amount_cents - ord_line.discount_cents) - SUM(已结算退款 refund.amount)；退款默认归属原订单所在季度（与历史视图一致），待业务确认
- 不得使用 hist_bu_net_sales_v 作为计算来源：refreshed_at=2026-08-15，缺 ENT 2026Q3，RET 2026Q3 仅为季中值 42000
- 2026Q3 之后仍有针对 Q3 订单的退款（R-09 于 2026-10-08），Q3 数值在口径A下会随后续退款继续变化，需约定数据截止日

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `ord_header` | 订单头：业务线(bu_code)、订单日期、订单状态 | `tenant_id, order_id` | P020, P021 |
| `ord_line` | 订单行：行金额与折扣（金额事实） | `tenant_id, order_id, line_no` | P022, P023 |
| `refund` | 退款明细：挂在订单行上，一行多退 | `tenant_id, refund_id` | P024, P025, P028 |
| `status_code` | 订单/退款状态码字典 | `code_type, code` | P013 |
| `hist_bu_net_sales_v` | 历史业务线季度净销售额快照（过期） | `bu_code, period` | P019 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `ord_header` | `order_id` | 11 | 8 | 0.2727 | 0 |
| `ord_header` | `tenant_id, order_id` | 11 | 11 | 0.0 | 0 |
| `ord_line` | `order_id, line_no` | 15 | 12 | 0.2 | 0 |
| `ord_line` | `tenant_id, order_id, line_no` | 15 | 15 | 0.0 | 0 |
| `refund` | `tenant_id, refund_id` | 10 | 10 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `ord_line` → `ord_header` | `tenant_id=tenant_id AND order_id=order_id` | inner | 15 | 15 | 1,960.00 → 1,960.00 | SAFE |
| `ord_line` → `ord_header` | `order_id=order_id` | inner | 15 | 24 | 1,960.00 → 3,220.00 | FANOUT |
| `ord_line` → `refund` | `tenant_id=tenant_id AND order_id=order_id AND line_no=line_no` | left | 15 | 19 | 1,960.00 → 2,760.00 | FANOUT |
| `refund` → `ord_line` | `tenant_id=tenant_id AND order_id=order_id AND line_no=line_no` | left | 10 | 10 | 280.00 → 280.00 | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `ord_header` | 是 | 提供业务线、订单日期与状态；按 (tenant_id, order_id) 唯一 |
| `ord_line` | 是 | 金额与折扣来源；line_amount_cents = qty*unit_price_cents 全部成立；无行级退款超额 |
| `refund` | 是 | 退款来源；无孤儿；需过滤 settled 并预聚合 |
| `status_code` | 是 | 状态码解释：ORDER 1=paid 2=cancelled；REFUND 1=pending 2=settled 3=rejected |
| `hist_bu_net_sales_v` | 否 | 快照于 2026-08-15 刷新后未更新；数值等于口径A截至 2026-08-15 的结果，缺 ENT 2026Q3，RET 2026Q3=42000 低于全量 51000。可作为口径参照，不可作为计算来源 |

### 已验证结论

- order_id 跨租户重复（11 行、8 个不同值），订单键为 (tenant_id, order_id)（P020）
- ord_line 按 (tenant_id, order_id) 连接 ord_header 不放大金额（196000→196000）；仅按 order_id 连接放大为 322000（P026, P027）
- 退款与订单行一对多，直接连接放大行金额（196000→276000），必须预聚合（P028）
- 退款全部能匹配到订单行，无孤儿；无订单行的已结算退款超过行净额（P029, P039）
- hist_bu_net_sales_v 等于口径A在 2026-08-15 截止时的结果，是过期快照（P019, P038）
- 口径A下 ENT 2026Q2→Q3 为 44000→47000(+3000)，RET 为 16000→51000(+35000)（P036）

### 指标口径候选（条件试算，业务确认前保留分歧）

**A_order_period_settled**（verified）：仅 paid 订单(status_cd='1')；净额 = 行金额 - 行折扣 - 已结算(status_cd='2')退款；退款归属原订单日期所在季度；期间为自然季度，按 order_date 划分；与 hist_bu_net_sales_v 的口径一致（截至 2026-08-15 复现完全一致）

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 470.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 510.00 | 结果 |

**B_refund_date_period_settled**（alternative）：仅 paid 订单，已结算退款；退款归属退款日期(refund_date)所在季度；ENT 2026Q4 另有 -2000（R-09，2026-10-08）

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 490.00 | 结果 |
| RET | 2026Q2 | 190.00 | 结果 |
| RET | 2026Q3 | 480.00 | 结果 |

**A_plus_pending**（alternative）：同口径A，但 pending 退款(status_cd='1')也扣减；唯一 pending 退款 R-04 为 1000，挂在 RET 2026Q3 订单上

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| ENT | 2026Q3 | 470.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 500.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| A-Q1 | — | `refund.refund_date, ord_header.order_date` | 退款应计入原订单所在期间，还是退款发生（refund_date）所在期间？现有历史视图使用前者。 | 按原订单期间（与 hist_bu_net_sales_v 一致）；按退款日期期间 | ENT 2026Q3 47000 vs 49000；RET 2026Q2 16000 vs 19000，RET 2026Q3 51000 vs 48000；RET 的 Q2→Q3 增幅 +35000 vs +29000 | — |
| A-Q2 | — | `refund.status_cd` | 待处理(pending)退款是否应在计算净销售额时预先扣减？ | 只扣 settled；settled + pending | RET 2026Q3 51000 vs 50000（R-04，1000） | — |
| A-Q3 | — | `refund.refund_date` | 2026Q3 的数值以哪天为数据截止日？Q3 订单在季度结束后仍会产生退款（如 2026-10-08 的 R-09）。 | 季末即冻结；固定滞后期（如季末后 30 天）；始终取最新 | 口径A下 ENT 2026Q3 在 Q4 已被追减 2000 | — |
| X-Q1 | — | `ord_header.bu_code, sales_doc.segment` | 业务线的权威清单是什么？src_a 的 bu_code(ENT/RET) 与 src_b 的 segment(CONS/CORP/PUB) 如何对应？两系统是否覆盖同一批业务，需要合并还是分别报告？ | 分别报告各自业务线；提供 segment→bu_code 映射后合并 | 不明确时无法给出跨源的统一业务线结果；合并时还需排除重复覆盖 | BLOCK |

### 抽样成本

SQL 27 次（失败 4），元数据调用 6 次，返回行 102，其中明细样本行 59。

## 数据源 `src_b`：BLOCKED_PENDING_CLARIFICATION（v1 包，技术接入与正式发布未分开声明）

结构可连接（键与连接已验证），但净销售额的关键口径无法从数据确定：sales_doc_item.amount 为含 13% 税金额；没有任何折扣字段；credit_memo 没有状态字段，且金额的含税基础不一致（3000 无法对应 13% 税率）；segment 与业务线的对应关系未知。现成报表 rpt_segment_sales_legacy 只是 Q2 含税毛额、未扣贷项，不能使用。

**接入条件**

- 单据头与行项目必须按 (company, doc_no) 连接；doc_no 跨公司重复，仅按 doc_no 连接会把金额从 231650 放大到 350300
- 贷项必须按 (company, ref_doc_no, ref_item_seq) 预聚合后再合并；直接 left join 会把行金额从 231650 放大到 254250
- 只计入 doc_state='A'(Released)；排除 'X'(Voided)，'H'(Held) 当前无数据但需确认口径
- credit_memo.amount 为负数，应相加而非相减
- 在业务方确认税务口径、折扣来源、贷项口径前，只能输出 alternative 数值

**阻塞项**

- 含税/不含税口径未定（B-Q1），且贷项金额的含税基础不一致
- 缺少折扣字段，无法确认已扣折扣（B-Q2）
- 贷项无状态字段、归属期间未定，存在疑似重复贷项需确认（B-Q3）
- segment 与业务线对应关系未定（X-Q1）

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `sales_doc` | 销售单据头：segment、单据日期、状态 | `company, doc_no` | P041, P042 |
| `sales_doc_item` | 单据行项目：含税金额与税额 | `company, doc_no, item_seq` | P043, P044 |
| `credit_memo` | 贷项凭证（负数），挂在行项目上，一行可多张 | `company, memo_no` | P045, P046, P053 |
| `doc_state_map` | 单据状态字典 | `state` | P040 |
| `rpt_segment_sales_legacy` | 旧版 segment 月度销售报表（含税毛额，未扣贷项） | `segment, fiscal_month` | P047 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `sales_doc` | `doc_no` | 8 | 6 | 0.25 | 0 |
| `sales_doc` | `company, doc_no` | 8 | 8 | 0.0 | 0 |
| `sales_doc_item` | `doc_no, item_seq` | 10 | 8 | 0.2 | 0 |
| `sales_doc_item` | `company, doc_no, item_seq` | 10 | 10 | 0.0 | 0 |
| `credit_memo` | `company, memo_no` | 6 | 6 | 0.0 | 0 |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `sales_doc_item` → `sales_doc` | `company=company AND doc_no=doc_no` | inner | 10 | 10 | 2,316.50 → 2,316.50 | SAFE |
| `sales_doc_item` → `sales_doc` | `doc_no=doc_no` | inner | 10 | 16 | 2,316.50 → 3,503.00 | FANOUT |
| `sales_doc_item` → `credit_memo` | `company=company AND doc_no=ref_doc_no AND item_seq=ref_item_seq` | left | 10 | 12 | 2,316.50 → 2,542.50 | FANOUT |
| `credit_memo` → `sales_doc_item` | `company=company AND ref_doc_no=doc_no AND ref_item_seq=item_seq` | left | 6 | 6 | — | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `sales_doc` | 是 | 提供 segment、日期、状态；(company, doc_no) 唯一 |
| `sales_doc_item` | 是 | 金额来源，但 amount 含 13% 税（全部行 tax_amount/(amount-tax_amount)=0.13），需确认税前/税后口径 |
| `credit_memo` | 是 | 退款/贷项来源，无孤儿、均挂在放行单据上；但无状态字段，含税基础不明，条件可用 |
| `doc_state_map` | 是 | 状态字典：A=Released, H=Held, X=Voided |
| `rpt_segment_sales_legacy` | 否 | 数值等于放行单据按月含税毛额，未扣贷项、未去税，仅覆盖 2026-04~06，load_ts=2026-07-02；不是净销售额 |

### 已验证结论

- doc_no 跨公司重复，单据键为 (company, doc_no)；仅按 doc_no 连接放大金额 231650→350300（P041, P048, P049）
- sales_doc_item.amount 含 13% 税，所有行 tax_amount*113 = amount*13（P052）
- 贷项与行项目一对多，直接连接放大金额 231650→254250；贷项无孤儿，均挂在 Released 单据上（P050, P051）
- rpt_segment_sales_legacy 等于 Q2 放行单据按月含税毛额，未扣贷项（P047, P056）

### 指标口径候选（条件试算，业务确认前保留分歧）

**B1_incl_tax_doc_period**（alternative）：仅 Released 单据；净额 = 含税 amount + 贷项(负数)，贷项归属原单据季度；无折扣字段，假设 amount 已是折后金额；所有贷项视为已生效

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 83.00 | 结果 |
| CONS | 2026Q3 | 226.00 | 结果 |
| CORP | 2026Q2 | 761.00 | 结果 |
| CORP | 2026Q3 | 339.00 | 结果 |
| PUB | 2026Q3 | 452.00 | 结果 |

**B2_incl_tax_memo_period**（alternative）：同 B1，但贷项归属 memo_dt 所在季度；CORP 2026Q4 另有 -5650（CM-06）

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 113.00 | 结果 |
| CONS | 2026Q3 | 196.00 | 结果 |
| CORP | 2026Q2 | 761.00 | 结果 |
| CORP | 2026Q3 | 395.50 | 结果 |
| PUB | 2026Q3 | 452.00 | 结果 |

### 待澄清问题

| 编号 | 主题 | 字段 | 问题 | 备选 | 影响 | 对正式发布的影响 |
| --- | --- | --- | --- | --- | --- | --- |
| B-Q1 | — | `sales_doc_item.amount, sales_doc_item.tax_amount, credit_memo.amount` | 净销售额应按含税还是不含税金额计算？sales_doc_item.amount 含 13% 税；credit_memo.amount 是含税还是不含税（CM-02、CM-04 各 -3000，无法按 13% 拆出整数税额）？ | 含税；不含税（amount - tax_amount），贷项按比例去税；不含税，贷项金额本身即不含税 | 仅毛额就相差 26650（含税 231650 vs 不含税 205000，含 Voided 行）；Released 单据 Q2 含税 96050 vs 不含税 85000 | BLOCK |
| B-Q2 | — | `sales_doc_item.amount` | src_b 没有折扣字段。sales_doc_item.amount 是否已经是折后金额？如果不是，折扣在哪个系统/表中？ | amount 已是折后金额；折扣在其他表/系统，需补充接入 | 若折扣未体现，所有 segment 的净额都偏高，偏差无法从现有数据估计 | BLOCK |
| B-Q3 | — | `credit_memo.memo_dt, credit_memo.ref_doc_no` | 贷项凭证应计入原单据期间还是贷项日期期间？贷项是否都已生效（表中无状态字段）？C20 单据 5000002 项目 20 的两张 -5650 贷项（CM-05 2026-07-20、CM-06 2026-10-05）是否均有效？ | 按原单据期间；按 memo_dt 期间 | CONS 2026Q2 8300 vs 11300、2026Q3 22600 vs 19600；CORP 2026Q3 33900 vs 39550 | BLOCK |
| B-Q4 | — | `sales_doc.doc_state` | Held(H) 状态的单据是否计入已成交？目前数据中没有 H，但需在口径里固定。 | 只计 Released；Released + Held | 当前数据无影响；未来数据可能有 | — |
| B-Q5 | — | `rpt_segment_sales_legacy.fiscal_month, sales_doc.doc_dt` | fiscal_month 是否与自然月一致？业务口径的“期间”使用自然季度还是财务季度？ | 自然月/季；财务日历（请提供） | 当前 legacy 报表与自然月对齐（2026-04~06 吻合），但若财务日历不同，季度划分会变化 | — |
| X-Q1 | — | `sales_doc.segment, ord_header.bu_code` | 业务线的权威清单是什么？src_b 的 segment(CONS/CORP/PUB) 与 src_a 的 bu_code(ENT/RET) 如何对应？ | 分别报告；提供映射后合并 | 不明确时无法输出统一业务线口径 | BLOCK |

### 抽样成本

SQL 17 次（失败 0），元数据调用 6 次，返回行 56，其中明细样本行 30。

## 备注

期间按自然季度划分（数据覆盖 2026-04 至 2026-09，另有 Q4 退款/贷项）。src_a 金额字段无税额信息，含税与否未知，跨源合并前需与 src_b 的税务口径对齐。错误探查 P014、P032、P033、P034（SQL 语法错误）未被引用。SQL 使用：src_a 27 次（含 4 次报错），src_b 17 次，共 44 次。
