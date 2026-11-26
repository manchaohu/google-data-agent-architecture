# 提交前核验请求格式（s01-batch2-preflight/v0.1）

`preflight_cli.py --request <json>` 的输入。所有口径、金额、SQL、发布决定都由请求提供；
原型不写死任何具体会话编号、日期或金额，也不读取私有验收真值。

```json
{
  "caliber": {
    "cutoff_date": "2026-06-30",
    "cutoff_inclusive": true,
    "period_attribution": "ORIGINAL_DOC_PERIOD",
    "comparison_window": ["2026Q1", "2026Q2"]
  },
  "clarifications": [
    {"id": "Q_BL", "release_effect": "BLOCK", "confirmed": false}
  ],
  "candidates": [
    {
      "candidate_id": "C1",
      "status": "trial",
      "sql": "WITH ... SELECT ...",
      "probe_ids": ["C1:P030"],
      "values": [
        {"business_line": "AC1", "period": "2026Q2", "net_sales_cents": 25000, "role": "result"}
      ],
      "cutoff_probe": {
        "world": {"tables": {"<表>": {"columns": [["c","VARCHAR"]], "rows": [["..."]]}}},
        "amount_col": "gross_minor",
        "after_cutoff": {"table": "credit", "match": {"memo": "CRAF"}},
        "on_cutoff_in_window": {"table": "credit", "match": {"memo": "CRON"}},
        "delta": 500000
      }
    }
  ],
  "release": {
    "decision": "BLOCK_FORMAL_RELEASE",
    "output_mode": "CONDITIONAL_TRIAL",
    "gating_clarification_ids": ["Q_BL"]
  }
}
```

## 字段说明

- `caliber.cutoff_date` / `cutoff_inclusive`：已确认截止日。仅用于报告说明；截止日检查靠受控回放执行，不做字符串匹配。
- `clarifications[].release_effect`：`BLOCK` / `DEFER` / `TRIAL_ONLY` / `NONE`；`confirmed`：业务方是否已确认（正式发布时用）。
- `candidates[].sql`：生成该组金额的实际 SQL（单条 SELECT/WITH）。
- `candidates[].cutoff_probe`：受控回放输入。`world` 是最小合成数据（与 fixtures 同结构 `tables->{columns,rows}`），里面要含一条「截止日之后、按口径应排除」的记录（`after_cutoff`）和一条「截止日当日、按口径应纳入」的记录（`on_cutoff_in_window`）。原型在该数据上执行候选 SQL，分别变异这两条记录的 `amount_col`（增量 `delta`）后重跑，比较汇总是否变化。缺 `cutoff_probe` 或缺 SQL → 该检查记 `INSUFFICIENT`（待核验）。
- `release.decision` ∈ `FORMAL_RELEASE` / `DEFER_FORMAL_RELEASE` / `BLOCK_FORMAL_RELEASE`；`output_mode` ∈ `FORMAL` / `CONDITIONAL_TRIAL` / `NONE`；`gating_clarification_ids` 引用 `clarifications[].id`。

## 三类检查与判定

| 检查 | 通过(PASS) | 失败(FAIL) | 证据不足(INSUFFICIENT) |
| --- | --- | --- | --- |
| cutoff | 变异截止日后记录汇总不变，且变异截止日当日口径内记录汇总变化 | 变异截止日后记录汇总变化（纳入了应排除项），或变异口径内记录汇总不变（漏算） | 缺 SQL 或缺受控回放样本 |
| trial_delivery | 声明 CONDITIONAL_TRIAL/FORMAL 时至少一组金额实际交付且通过 cutoff 校验；NONE 不适用 | 声明交付却无金额，或有金额但无一组通过校验 | — |
| release_decision | 状态、引用理由、交付三者一致；正式发布无未确认阻塞且交付通过 | 理由缺失/级别不符、交付未通过、正式发布仍有未确认阻塞或候选 cutoff 失败 | — |

整体：任一 FAIL → `rejected`；无 FAIL 但有 INSUFFICIENT → `needs_verification`；全 PASS → `accepted`。
`--require-pass` 时整体非 `accepted` 退出码为 1。
