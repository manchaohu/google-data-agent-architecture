# WI-40 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-40（LAB-16），提交 `cd4a741`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-16 规格卡与 D-10；`demos/labs/PLAN_FEEDBACK.md` FB-18 正文与「规划方确认」；`demos/EXECUTION_PROMPTS.md` 提示词 WI-40 第二步
> 结论：**WI-40 签收。**

## 1. 复核依据

- 规划方按 D-10 只复跑 Windows 原生一轮（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`，已清除 `DATA_AGENT_ENGINE`）：
  - `run_all.py --clean --engine native`：`total=17, PASS=17, FAIL=0, SKIP=0`（10931.19 ms；LAB-16 868.92 ms，69/69）。
  - `test_lab16_pilot_acceptance_framework` 与 `test_18_lab16_subprocess_cli_params`：4 项通过（3.168s）。
- 本轮没有跑降级兼容层，也没有跑 WSL。这按 D-10 留到 WI-44。
- 提交 `cd4a741` 只改 `demos/labs/` 下 7 个文件。`fixtures/`、`benchmarks.py`、`DEMO-01`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。没有调用 Google API，也没有调用大模型。
- `required_capabilities = ()`。金额来自对种子表执行 SQL，并与 `benchmarks` 的同名键对照。被测对象是模块内的 `PilotAcceptanceServiceStub`，标 `[STUB]`。水位 URL 只检查字段存在，`network_calls` 为 0。

## 2. FB-18 核对

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 缺 `metric_id` 时预检 `NOT_READY`，计数 15、0、15、0 | `interactive_cli_run` 的 `--omit-contract-field metric_id` | 一致 |
| 全通过时计数 15、15、0、15。T01 为 23000，窗口 `[2026-07-01, 2026-10-01)`，S1 水位 `2026-10-03T08:00:00Z` | 默认套件 | 一致 |
| T02 为 A 8000、B 10000、C 5000，合计 23000，缺失桶 0 | T02 | 一致 |
| T03 为 Q2 27000、Q3 23000、差额 −4000、环比 −14.81%。A −1000，B −8000，C +5000 且 `N/A_ZERO_BASE` | T03 | 一致 |
| T04 为 `WAITING_CLARIFICATION`，候选三条，不选定金额。T05 原因码 `MISSING_TIME_WINDOW` | T04、T05 | 一致 |
| T06 选定回溯规则，金额 23000。按退款发生日为 25000 | T06 | 一致 |
| T07 中 `2026-09-30` 在窗口内，`2026-10-01` 不在。T08 行数 0，状态 `READY_EMPTY`，金额为空 | T07、T08 | 一致 |
| T09 产品 C 增量为 +5000，环比 `N/A_ZERO_BASE`。T10 原因码 `CANDIDATE_EMPTY` | T09、T10 | 一致 |
| T11 状态 `REJECTED_BY_POLICY`，重试 0，金额为空 | T11 | 一致 |
| T12 为 S0 的 25000，等级 `PRELIMINARY`，原因码 `CUTOFF_OPEN`。T13 差额 −2000，原因码 `METRIC_DEFINITION_UPGRADE` | T12、T13 | 一致 |
| T14 证据 `UNOBSERVED`，正式发布为 false，作业 ID 为空。T15 保留 B 的 −8000，两条经营短语被剥离 | T14、T15 | 一致 |
| `--drop-task T08` 后计数 15、14、1、14，基线 14/14，机制 14/15 | `test_18` | 一致 |
| `--disable-gate clarification` 后 T04 为 FAIL，金额 26000，`N_passed` 为 14 | `test_18` | 一致 |
| 未知任务为 `UNKNOWN_TASK`，未知门禁为 `UNKNOWN_GATE`。七级漏斗、扩大范围、退出、人工耗时、模型准确率、水位请求的 `demonstrated` 都是 false | 边界段与 `ERRATA.md` ERR-01 | 一致 |

## 3. 不阻断的观察

T14 的作业句柄写成常量空值，分支因此是 `UNOBSERVED`。T09 的 `zero_division_raised` 写成常量 false；环比字符串来自除零保护。T11 在 `REJECTED_BY_POLICY` 之外还带了 `PERMISSION_DENIED`，签收只锁定状态。

## 4. 仍留在后续阶段

下一工作项是 WI-41（DEMO-02）。第 12.4 节已有 r1 = 25000、r2 = 23000、差额 −2000，可以跳过提案。本记录不放行实现提示词，也不宣告 P4 退出。GitHub Actions 仍是已配置、未运行。
