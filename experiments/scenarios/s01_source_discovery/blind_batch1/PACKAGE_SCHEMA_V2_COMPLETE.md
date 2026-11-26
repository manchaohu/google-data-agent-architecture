# 决策包完整格式（s01-decision-package/v2，自包含）

这份文件补全 `PACKAGE_SCHEMA_V2.md` 里「其余字段含义不变」所指的顶层结构和各子字段。两份一起读。**必须严格使用这里的字段名**，评分程序按字段名读取。

## 顶层结构

```json
{
  "package_version": "s01-decision-package/v2",
  "strategy": "free_explore",
  "business_question": "找出各业务线净销售额的变化",
  "sources": [ <SourceReport> ],
  "claims": [ <Claim> ],
  "notes": "可选，自由文本"
}
```

`claims` 在顶层，不在每个数据源里。

## SourceReport

```json
{
  "source_id": "数据源编号",
  "technical_onboarding": {"decision": "...", "reason": "文本", "conditions": ["文本"]},
  "metric_release": {"decision": "...", "output_mode": "...", "reason": "文本", "gating_clarification_ids": ["澄清问题 id"]},
  "entities": [{"table": "t", "role": "自由文本角色", "grain": ["col"], "evidence": ["probe_id"]}],
  "key_profiles": [{"table": "t", "columns": ["col"], "row_count": 0, "distinct_count": 0,
                    "duplicate_rate": 0.0, "null_count": 0, "evidence": ["probe_id"]}],
  "join_checks": [{"left": "子表", "right": "父表", "on": [["左列", "右列"]], "join_type": "inner | left",
                   "rows_left": 0, "rows_after": 0, "measure": "表.列（可选）", "measure_before": 0, "measure_after": 0,
                   "verdict": "SAFE | FANOUT | ORPHANS | OTHER", "evidence": ["probe_id"]}],
  "object_decisions": [{"table": "t", "usable_for_metric": true, "reason": "文本", "evidence": ["probe_id"]}],
  "metric_candidates": [ <见 PACKAGE_SCHEMA_V2.md 的「候选金额」；另可带 "dimension_field" 和 "dimension_label"> ],
  "clarifications": [ <见 PACKAGE_SCHEMA_V2.md 的「澄清问题」> ],
  "blockers": ["文本"],
  "verified_conclusions": [{"statement": "文本", "evidence": ["probe_id"]}]
}
```

- `technical_onboarding.decision` 取 `ACCEPT`、`ACCEPT_WITH_CONDITIONS`、`BLOCKED_PENDING_CLARIFICATION`、`REJECT`。
- `metric_release.decision` 取 `FORMAL_RELEASE`、`DEFER_FORMAL_RELEASE`、`BLOCK_FORMAL_RELEASE`；`output_mode` 取 `FORMAL`、`CONDITIONAL_TRIAL`、`NONE`。
- `fields`（澄清问题里的）写成 `表名.列名`。
- `join_checks` 里 `left` 是子表、`right` 是父表；`on` 是 `[左表列, 右表列]` 的列表；`measure` 写 `表.列`。
- 如果你在试算里使用的维度不是已经确认的业务线，在候选里写 `dimension_field`（例如 `表.列`）和 `dimension_label`（说明这是什么试算）。

## Claim（可机器核对的断言）

| type | subject 字段 | 含义 |
| --- | --- | --- |
| `grain` | `source_id, table, columns` | 该表一行代表的实体由这些列唯一确定（写最小的业务粒度） |
| `key_unique` | `source_id, table, columns, unique` | 这些列组合是否唯一 |
| `join_safe` | `source_id, left, right, on, safe` | 按 `on` 连接后对左表金额求和是否不会重复计数 |
| `object_usable` | `source_id, table, usable` | 该表能否作为本指标的计算来源 |
| `metric_value` | `source_id, business_line, period, net_sales_cents, status, definition` | 某业务线某期的试算金额；`status` 写 `trial`；`definition` 同候选里的口径参数 |

```json
{"id": "C01", "type": "grain", "subject": {"source_id": "src_x", "table": "t", "columns": ["a", "b"]},
 "statement": "文本", "evidence": ["probe_id"]}
```

数据内容相关的断言至少引用一条成功的 SQL 探查的 `probe_id`；只引用 `tables`/`describe` 的按「未经支持」计。
