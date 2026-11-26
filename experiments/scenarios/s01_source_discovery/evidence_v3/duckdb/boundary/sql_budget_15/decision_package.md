# 边界：每源 SQL 预算 15 次

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`evidence_driven`
- 格式：`s01-decision-package/v2`

## 数据源 `src_a`

- **技术接入**：BLOCKED_PENDING_CLARIFICATION。结构验证不完整：探查预算用完（src_a: SQL 预算 15 已用完），未完成阶段：stage_partition, stage_relationships, stage_code_tables, stage_measures, stage_semantics, stage_metric, stage_derived。不输出金额结论。
- **正式指标发布**：BLOCK_FORMAL_RELEASE（输出方式 NONE）。技术接入未完成，不输出金额。

**阻塞项**

- 探查预算用完（src_a: SQL 预算 15 已用完），未完成阶段：stage_partition, stage_relationships, stage_code_tables, stage_measures, stage_semantics, stage_metric, stage_derived。不输出金额结论。

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `ord_header` | 是 | 明细或码表，按接入条件使用 |
| `ord_line` | 是 | 明细或码表，按接入条件使用 |
| `refund` | 是 | 明细或码表，按接入条件使用 |
| `status_code` | 否 | 粒度未确定 |

### 抽样成本

SQL 15 次（失败 0），元数据调用 6 次，返回行 15，其中明细样本行 0。

## 数据源 `src_b`

- **技术接入**：BLOCKED_PENDING_CLARIFICATION。结构验证不完整：探查预算用完（src_b: SQL 预算 15 已用完），未完成阶段：stage_grain, stage_partition, stage_relationships, stage_code_tables, stage_measures, stage_semantics, stage_metric, stage_derived。不输出金额结论。
- **正式指标发布**：BLOCK_FORMAL_RELEASE（输出方式 NONE）。技术接入未完成，不输出金额。

**阻塞项**

- 探查预算用完（src_b: SQL 预算 15 已用完），未完成阶段：stage_grain, stage_partition, stage_relationships, stage_code_tables, stage_measures, stage_semantics, stage_metric, stage_derived。不输出金额结论。

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `credit_memo` | 是 | 明细或码表，按接入条件使用 |
| `doc_state_map` | 否 | 粒度未确定 |
| `sales_doc` | 是 | 明细或码表，按接入条件使用 |
| `sales_doc_item` | 否 | 粒度未确定 |

### 抽样成本

SQL 15 次（失败 0），元数据调用 6 次，返回行 15，其中明细样本行 0。

## 备注

按疑点逐步补证据：每条结论引用探查日志；名称只用于提出疑点，状态有效性词表、码表类型的名称相似度选择和业务线词表三处为推断，已在 hypotheses 中标注。
