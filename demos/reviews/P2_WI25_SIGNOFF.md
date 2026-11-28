# WI-25 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-25（LAB-10），提交 `753c3ac`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-10 规格卡、第 12.4 节 LAB-10 那两行；`demos/EXECUTION_PROMPTS.md` 提示词 WI-25
> 结论：**WI-25 签收。** P2 的实验工作项到此齐套，阶段签收见 `demos/reviews/P2_SIGNOFF.md`。

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=12, PASS=12, FAIL=0, SKIP=0`（8764.34 ms；LAB-10 359.6 ms，48/48）；`unittest` 138/138（106.307s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=12, PASS=9, FAIL=0, SKIP=3`（3053.84 ms；LAB-10、LAB-11、LAB-12 `[SKIP]`，原因均为缺少 `native_duckdb`）；`unittest` 138 项，`skipped=28`（59.623s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=12, PASS=12, FAIL=0, SKIP=0`（16764.92 ms；LAB-10 1157.45 ms，48/48）；`unittest` 138/138（178.856s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=12, PASS=9, FAIL=0, SKIP=3`（1462.68 ms；同样只跳过 LAB-10、LAB-11、LAB-12）；`unittest` 138 项，`skipped=28`（44.424s）。
- 提交 `753c3ac` 只改 `demos/labs/` 下 6 个文件。`benchmarks.py`、`fixtures/`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。第 12.4 节未被修改。没有安装或调用 Wren。
- 降级层整项跳过 LAB-10，跳过原因是缺少 `native_duckdb`。`invented_column` 的失败来自 `conn.execute("EXPLAIN ...")` 抛出的 `EngineError`，解析阶段仍然通过，且没有取结果金额。

## 2. 第 12.4 节与提示词核对

金额来自 `execute_dicts`，再与 `q3_v1_discounted_minor`、`q3_v2_net_s0_minor`、`q3_v2_net_s1_minor` 对照。S0 / S1 使用 `build_warehouse_db` 的 `refund_events_s0` / `refund_events_s1`，与 `benchmarks` 同一套种子。漏扣退款的 SQL 只查 `sales_orders`，前五关通过并执行；第六关按契约 v2 对照 `q3_v2_net_s1_minor` 失败。

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 错误定义前五关通过，金额等于 `q3_v1_discounted_minor`；第六关失败，不发布，状态 `FAILED_SEMANTICS` | `mechanism.six_gates.wrong_definition_blocked`。契约传的是 `v2`，所以 L5 的期望是 `q3_v2_net_s1_minor` | 一致 |
| 同一快照上的 v2 SQL 发布，金额等于 `q3_v2_net_s1_minor` | `mechanism.six_gates.v2_passed` | 一致 |
| `invented_column`：dry-plan 通过，`EXPLAIN` 失败，金额为空 | `mechanism.six_gates.invented_column` | 一致 |
| `DELETE` 在策略关被拒，原因码 `BLOCKED_STATEMENT`，不进入 `EXPLAIN` | `mechanism.six_gates.delete_blocked` | 一致 |
| 同一量级的三类成因标签不同：缺陷、口径演进、快照补数 | `three_orthogonal_causes`。v1 金额等于 `q3_v1_discounted_minor`，原因码 `METRIC_DEFINITION_UPGRADE`。S0 金额等于 `q3_v2_net_s0_minor`，层级 `PRELIMINARY`，原因码 `LATE_REFUND_INGESTION`。S1 的 v2 为 `FORMAL` | 一致 |
| 基线把执行成功的错误 SQL 写入示例库并复用；机制在未发布时条数为 0，随后执行已批准 v2 | `baseline.memory_promotion_polluted` 与 `mechanism.memory_promotion_firewall` | 一致 |
| L6 词表剥掉「仓库缺货」，漏掉「买家兴趣变淡」，误伤「报告中没有缺货字段」 | `boundaries.l6_narrative_heuristic` | 一致 |
| CLI 四个练习的数字来自该次命令 | `test_13`：`--definition v2` 发布且等于 `q3_v2_net_s1_minor`；`v1` 等于 `q3_v1_discounted_minor` 且不是 `CASE-DEFECT-01`；`wrong` 不发布，拦截层是第六关 / L5；`--disable-gate L5` 后发布且等于 `q3_v1_discounted_minor` | 一致 |

## 3. 不阻断的观察

L3 的 `reported_rows` 直接取本次查询返回行数，`truncated`、`jobs_get_called`、`allocated_3mb_buffer` 是常量。这符合提示词里「只做本地规则、不调用 jobs.get、不分配 3,000,000 字节」的收窄，不能单独证明截断检测。机制侧的示例库没有做检索未命中再回退，未发布时不写入，然后直接执行已批准的 v2 SQL；基线则真的重跑了存进去的错误 SQL。`LAB-04` 在原生层 186 条断言、降级层 185 条，与先前复核相同，不是本工作项的缺陷。

## 4. 仍留在后续阶段

P2 阶段签收见 `demos/reviews/P2_SIGNOFF.md`。下一工作项是 P3 的 WI-30（LAB-07）。第 12.4 节没有它的关键值，先写提案。DEMO-02 仍是 WI-41。GitHub Actions 仍是已配置、未运行。
