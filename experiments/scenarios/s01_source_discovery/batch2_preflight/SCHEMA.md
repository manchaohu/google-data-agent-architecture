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
      "amount_snapshot": {
        "world": {"tables": {"<表>": {"columns": [["c","VARCHAR"]], "rows": [["..."]]}}},
        "result_mapping": {"business_line_col": "acct", "period_col": "q", "amount_col": "net"}
      },
      "cutoff_probe": {
        "world": {"tables": {"<表>": {"columns": [["c","VARCHAR"]], "rows": [["..."]]}}},
        "amount_col": "gross_minor",
        "date_col": {"table": "credit", "column": "posted_on"},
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

- `caliber.cutoff_date` / `cutoff_inclusive`：已确认截止日及是否含当日。截止日检查靠受控回放执行并与该口径绑定，不做字符串匹配。
- `caliber.comparison_window`：比较期间列表（如 `["2026Q1","2026Q2"]`）。金额逐格核对只覆盖窗口内期间；窗口外的结果格记为 `extra`（应标 diagnostic，另行处理）。
- `clarifications[].release_effect`：`BLOCK` / `DEFER` / `TRIAL_ONLY` / `NONE`；`confirmed`：业务方是否已确认。已确认的问题不能再充当暂缓/阻塞理由，正式发布时也以此判断是否还有未解决阻塞。
- `candidates[].sql`：生成该组金额的实际 SQL（单条 SELECT/WITH）。
- `candidates[].status`：`trial`/`alternative`/`conditional`（试算）或 `verified`/`formal`/`final`（正式）。正式发布的交付必须由正式类型候选承担。
- `candidates[].amount_snapshot`：金额证据回放输入。`world` 是候选所依据的原始数据快照（或可验证探查结果的等价重放），`result_mapping` 指明候选 SQL 输出里的维度列、期间列、金额列。原型在该快照上执行候选 SQL，取映射列得 `{(维度,期间):金额}`，与提交 `values`（`role=result`）逐格对照。缺 SQL 或缺 `amount_snapshot` → `INSUFFICIENT`。
- `candidates[].cutoff_probe`：受控回放输入。`world` 是最小合成数据，含一条「截止日之后应排除」记录（`after_cutoff`）和一条「截止日当日应纳入」记录（`on_cutoff_in_window`），并用 `date_col` 声明其日期列。核验侧先按 `caliber.cutoff_date`+`cutoff_inclusive`+`date_col` **独立判定这两条样本确实在窗口外/内**（标签与确认截止日不符 → FAIL，拦截「改了截止日仍沿用旧样本」），再在该数据上执行候选 SQL、分别变异两条记录的 `amount_col`（增量 `delta`）后比较汇总是否变化。缺 `cutoff_probe`/`date_col`/SQL 或 DuckDB 不可用 → `INSUFFICIENT`。
- `release.decision` ∈ `FORMAL_RELEASE` / `DEFER_FORMAL_RELEASE` / `BLOCK_FORMAL_RELEASE`；`output_mode` ∈ `FORMAL` / `CONDITIONAL_TRIAL` / `NONE`；`gating_clarification_ids` 引用 `clarifications[].id`。

## 四类检查与判定

| 检查 | 通过(PASS) | 失败(FAIL) | 证据不足(INSUFFICIENT) |
| --- | --- | --- | --- |
| amount_binding | 窗口内每格提交金额都等于候选 SQL 在快照上的回放结果 | 任一格金额不符、缺格、或出现回放不支持的多余格 | 缺 SQL 或缺 amount_snapshot，或 DuckDB 不可用 |
| cutoff | 样本窗口与已确认截止日一致；变异截止日后记录汇总不变，且变异口径内记录汇总变化 | 样本标签与确认截止日不符，或变异截止日后记录汇总变化（纳入应排除项），或变异口径内记录汇总不变（漏算） | 缺 SQL/样本/date_col/cutoff_date，或 DuckDB 不可用 |
| trial_delivery | 声明 CONDITIONAL_TRIAL/FORMAL 时至少一组金额实际交付、候选类型符合（正式发布须正式类型）、且金额与截止日校验均通过；NONE 不适用 | 声明交付却无金额，或有金额但无一组同时满足（含试算冒充正式交付） | — |
| release_decision | 状态/输出方式/候选类型/理由一致：阻塞暂缓不得用 FORMAL 输出、不得引用已确认问题；正式发布无未确认阻塞且交付通过 | 输出方式与状态不符、引用已确认问题充当理由、理由级别不符、交付未通过、正式发布仍有未确认阻塞或候选核验失败 | — |

整体：任一 FAIL → `rejected`；无 FAIL 但有 INSUFFICIENT → `needs_verification`；全 PASS → `accepted`。
`--require-pass` 时整体非 `accepted` 退出码为 1。
