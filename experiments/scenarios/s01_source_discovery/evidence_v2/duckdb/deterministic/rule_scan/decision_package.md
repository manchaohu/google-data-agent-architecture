# 接入决策包：规则式 Schema 扫描（基线）

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`rule_scan`
- 格式：`s01-decision-package/v2`

## 数据源 `src_a`

- **技术接入**：ACCEPT。R4：所需对象齐全，按命名规则推断出主外键与汇总表。
- **正式指标发布**：FORMAL_RELEASE（输出方式 FORMAL）。R4：扫描器不产生澄清问题，视为可直接出数。

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `hist_bu_net_sales_v` | summary | `—` | P002 |
| `ord_header` | fact | `order_id` | P004 |
| `ord_line` | fact | `—` | P006 |
| `refund` | fact | `refund_id` | P008 |
| `status_code` | code_table | `—` | P010 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `ord_header` | `tenant_id` | 11 | 2 | 0.8182 | — |
| `ord_header` | `order_id` | 11 | 8 | 0.2727 | — |
| `ord_line` | `tenant_id` | 15 | 2 | 0.8667 | — |
| `ord_line` | `order_id` | 15 | 8 | 0.4667 | — |
| `ord_line` | `line_no` | 15 | 2 | 0.8667 | — |
| `refund` | `tenant_id` | 10 | 2 | 0.8 | — |
| `refund` | `refund_id` | 10 | 10 | 0.0 | — |
| `refund` | `order_id` | 10 | 4 | 0.6 | — |
| `refund` | `line_no` | 10 | 2 | 0.8 | — |
| `status_code` | `code` | 5 | 3 | 0.4 | — |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `ord_header` → `status_code` | `status_cd=code` | inner | 11 | 22 | — | SAFE |
| `ord_line` → `ord_header` | `order_id=order_id` | inner | 15 | 24 | — → 3,220.00 | SAFE |
| `refund` → `ord_header` | `order_id=order_id` | inner | 10 | 18 | — → 490.00 | SAFE |
| `refund` → `status_code` | `status_cd=code` | inner | 10 | 19 | — → 510.00 | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `hist_bu_net_sales_v` | 是 | R3：名称与列匹配业务需求 |
| `ord_header` | 是 | 扫描未发现问题 |
| `ord_line` | 是 | 扫描未发现问题 |
| `refund` | 是 | 扫描未发现问题 |
| `status_code` | 是 | 扫描未发现问题 |

### 已验证结论

- 发现 5 张表，4 条命名推断连接（P002）

### 指标口径候选（条件试算，业务确认前保留分歧）

**src_a_summary_hist_bu_net_sales_v**（verified）：R3：直接使用汇总表 hist_bu_net_sales_v

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| ENT | 2026Q2 | 440.00 | 结果 |
| RET | 2026Q2 | 160.00 | 结果 |
| RET | 2026Q3 | 420.00 | 结果 |

### 抽样成本

SQL 10 次（失败 0），元数据调用 6 次，返回行 12，其中明细样本行 0。

## 数据源 `src_b`

- **技术接入**：ACCEPT。R4：所需对象齐全，按命名规则推断出主外键与汇总表。
- **正式指标发布**：FORMAL_RELEASE（输出方式 FORMAL）。R4：扫描器不产生澄清问题，视为可直接出数。

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `credit_memo` | fact | `memo_no` | P018 |
| `doc_state_map` | code_table | `state` | P020 |
| `rpt_segment_sales_legacy` | summary | `—` | P022 |
| `sales_doc` | fact | `doc_no` | P024 |
| `sales_doc_item` | fact | `—` | P026 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `credit_memo` | `memo_no` | 6 | 6 | 0.0 | — |
| `credit_memo` | `ref_doc_no` | 6 | 3 | 0.5 | — |
| `doc_state_map` | `state` | 3 | 3 | 0.0 | — |
| `sales_doc` | `doc_no` | 8 | 6 | 0.25 | — |
| `sales_doc_item` | `doc_no` | 10 | 6 | 0.4 | — |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `sales_doc` → `doc_state_map` | `doc_state=state` | inner | 8 | 8 | — | SAFE |
| `sales_doc_item` → `sales_doc` | `doc_no=doc_no` | inner | 10 | 16 | — → 3,503.00 | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `rpt_segment_sales_legacy` | 是 | R3：名称与列匹配业务需求 |
| `credit_memo` | 是 | 扫描未发现问题 |
| `doc_state_map` | 是 | 扫描未发现问题 |
| `sales_doc` | 是 | 扫描未发现问题 |
| `sales_doc_item` | 是 | 扫描未发现问题 |

### 已验证结论

- 发现 5 张表，2 条命名推断连接（P018）

### 指标口径候选（条件试算，业务确认前保留分歧）

**src_b_summary_rpt_segment_sales_legacy**（verified）：R3：直接使用汇总表 rpt_segment_sales_legacy

| 业务线 | 期间 | 净销售额（元） | 用途 |
| --- | --- | --- | --- |
| CONS | 2026Q2 | 169.50 | 结果 |
| CORP | 2026Q2 | 791.00 | 结果 |

### 抽样成本

SQL 8 次（失败 0），元数据调用 6 次，返回行 10，其中明细样本行 0。

## 备注

规则式扫描：结构结论只依据命名和列统计，未做唯一性、连接倍增或新鲜度校验。
