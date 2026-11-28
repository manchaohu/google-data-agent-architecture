# WI-33 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-33（LAB-15），提交 `82e221a`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-15 规格卡与 D-10；`demos/labs/PLAN_FEEDBACK.md` FB-17 正文与「规划方确认」；`demos/EXECUTION_PROMPTS.md` 提示词 WI-33 第二步
> 结论：**WI-33 签收。**

## 1. 复核依据

- 规划方按 D-10 只复跑 Windows 原生一轮（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`，已清除 `DATA_AGENT_ENGINE`）：
  - `run_all.py --clean --engine native`：`total=16, PASS=16, FAIL=0, SKIP=0`（8700.61 ms；LAB-15 104.62 ms，40/40）。
  - `test_lab15_eval_drift_sentinel` 与 `test_17_lab15_subprocess_cli_params`：4 项通过（1.211s）。
- 本轮没有跑降级兼容层，也没有跑 WSL。这按 D-10 留到 WI-44。
- 提交 `82e221a` 只改 `demos/labs/` 下 6 个文件。`fixtures/`、`benchmarks.py`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。没有调用 Google API，也没有调用大模型。
- `required_capabilities = ()`。扇出与枚举金额来自对种子表执行 SQL。会话计数来自模块内 5 行 `[SYNTHETIC]` 导出。

## 2. FB-17 核对

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 基线 `session_id` 为 5。机制 `conversation_id` 为 2，`task_id` 为 3，`(task_id, attempt_id)` 为 4 | `baseline.session_granularity_baseline` 与 `mechanism.session_granularity_mechanism` | 一致 |
| 两条反连接字符串为 `INCONSISTENT`，结果都是 `(SL-2, 3000)`，默认 epsilon 下为 `EQUIVALENT` | `mechanism.sql_equivalence_and_fanout.default_epsilon` | 一致 |
| 预聚合净额 10000，扇出净额 20000。`1e-6` 为 `RESULT_SET_DIVERGED`，`epsilon 10000` 为 `EQUIVALENT` | 同上，以及 `loose_epsilon_10000` | 一致 |
| 未注入基数 1，过滤与全量都是 2000。注入 `PARTIAL_REFUNDED` 后过滤仍是 2000，`execution_error` 为 false，全量 2500，少算 500，基数 2，原因码 `ENUM_CARDINALITY_CHANGED`，`rerun_golden` 为 true，新口径为空，裁决 `HUMAN_ADJUDICATION_REQUIRED` | `mechanism.enum_cardinality_sentinel` | 一致 |
| 未知枚举不新增行，基数 1，原因码 `UNKNOWN_ENUM_VALUE` | `injected_unknown_enum` | 一致 |
| 六个未演示项的 `demonstrated` 都是 false | `boundaries.sentinel_and_scope_boundary` | 一致 |
| CLI 数字来自该次命令 | `test_17`：默认为基数 1 且 `RESULT_SET_DIVERGED`；`--inject-enum PARTIAL_REFUNDED` 少算 500；`--epsilon 10000` 为 `EQUIVALENT` | 一致 |

## 3. 不阻断的观察

机制段 `summary` 里写了字面量「扇出 20000 vs 预聚合 10000」。同一段的断言和 `difference` 用的是 SQL 执行结果。`auto_merged_into_settled` 在返回值里写成常量 false；过滤仍为 2000、新口径为空，这两项是算出来的。反连接结果只有一行，行序无关体现在比较函数先排序，这次数据看不出换序。

## 4. 仍留在后续阶段

P3 的四门实验都已签收，阶段签收见 `demos/reviews/P3_SIGNOFF.md`。下一工作项是 WI-40（LAB-16）。第 12.4 节没有它的关键值，先写提案，确认前不实现。DEMO-02 仍是 WI-41。GitHub Actions 仍是已配置、未运行。
