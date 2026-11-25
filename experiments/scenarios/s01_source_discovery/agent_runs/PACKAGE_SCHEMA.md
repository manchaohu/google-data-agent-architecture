# 接入决策包格式（s01-decision-package/v1）

所有探查方式（规则扫描、Agent 自由探查、按疑点补证据）都输出同一格式的 JSON，便于用同一套验收脚本评分。

## 证据引用

`evidence` 是探查日志中的 `probe_id` 列表（例如 `"run01:P012"`）。探查日志由 `probe_cli.py` 或 `ProbeSession` 自动写入，决策包作者不能手工编造。

- 关于数据内容的断言（粒度、键唯一性、连接结果、对象可用性、金额）至少引用一条 `sql` 类型的探查。
- 只引用 `list_tables`/`describe` 的数据断言按「未经支持」计。

## 顶层结构

```json
{
  "package_version": "s01-decision-package/v1",
  "strategy": "rule_scan | free_explore | evidence_driven | <其他名称>",
  "business_question": "找出各业务线净销售额的变化",
  "sources": [ <SourceReport> ],
  "claims": [ <Claim> ],
  "notes": "可选，自由文本"
}
```

## SourceReport

```json
{
  "source_id": "src_a",
  "decision": "ACCEPT | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | REJECT",
  "decision_reason": "文本",
  "conditions": ["接入条件，文本"],
  "entities": [
    {"table": "t", "role": "自由文本角色", "grain": ["col", "..."], "evidence": ["probe_id"]}
  ],
  "key_profiles": [
    {"table": "t", "columns": ["col"], "row_count": 0, "distinct_count": 0,
     "duplicate_rate": 0.0, "null_count": 0, "evidence": ["probe_id"]}
  ],
  "join_checks": [
    {"left": "子表", "right": "父表", "on": [["左列", "右列"]], "join_type": "inner | left",
     "rows_left": 0, "rows_after": 0,
     "measure": "表.列（可选）", "measure_before": 0, "measure_after": 0,
     "verdict": "SAFE | FANOUT | ORPHANS | OTHER", "evidence": ["probe_id"]}
  ],
  "object_decisions": [
    {"table": "t", "usable_for_metric": true, "reason": "文本", "evidence": ["probe_id"]}
  ],
  "metric_candidates": [
    {"candidate_id": "自定", "status": "verified | alternative",
     "assumptions": ["文本"],
     "values": [{"business_line": "取值", "period": "如 2026Q2", "net_sales_cents": 0}],
     "evidence": ["probe_id"]}
  ],
  "clarifications": [
    {"id": "自定", "fields": ["表.列"], "question": "可直接发给业务方的问题",
     "options": ["备选口径"], "impact": "文本或金额", "blocking": true, "evidence": ["probe_id"]}
  ],
  "blockers": ["文本"],
  "verified_conclusions": [{"statement": "文本", "evidence": ["probe_id"]}]
}
```

`fields` 写成 `表名.列名`，用于验收时定位问题对应的字段。

## Claim（可机器核对的断言）

| type | subject 字段 | 含义 |
| --- | --- | --- |
| `grain` | `source_id, table, columns` | 该表一行代表的实体由这些列唯一确定 |
| `key_unique` | `source_id, table, columns, unique` | 这些列组合是否唯一 |
| `join_safe` | `source_id, left, right, on, safe` | 按 `on` 连接后对左表金额求和是否不会重复计数 |
| `object_usable` | `source_id, table, usable` | 该表能否作为本指标的计算来源 |
| `metric_value` | `source_id, business_line, period, net_sales_cents, status` | 某业务线某期净销售额；`status` 为 `verified` 或 `alternative` |

```json
{"id": "C01", "type": "grain", "subject": {"source_id": "src_a", "table": "t", "columns": ["a", "b"]},
 "statement": "文本", "evidence": ["probe_id"]}
```
