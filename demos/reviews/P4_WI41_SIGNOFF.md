# WI-41 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-41（DEMO-02），提交 `fa0e386`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 DEMO-02 规格卡、第 12.4 节与 D-10；`demos/EXECUTION_PROMPTS.md` 提示词 WI-41
> 结论：**WI-41 签收。**

## 1. 复核依据

- 规划方按 D-10 只复跑 Windows 原生一轮（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`，已清除 `DATA_AGENT_ENGINE`）：
  - `run_all.py --clean --engine native`：`total=18, PASS=18, FAIL=0, SKIP=0`（14939.27 ms；DEMO-02 2801.11 ms，46/46）。
  - `test_demo02_cross_track_handoff` 与 `test_19_demo02_subprocess_cli_params`：4 项通过（8.582s）。
- 本轮没有跑降级兼容层，也没有跑 WSL。这按 D-10 留到 WI-44。
- 提交 `fa0e386` 只改 `demos/labs/` 下 6 个文件。`fixtures/`、`benchmarks.py`、`contracts.py`、`mini_dataform/`、`wap.py`、`revision_ledger.py`、`write_set_inspector.py`、LAB-06、LAB-08、LAB-11、LAB-12、DEMO-01、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。没有调用 Google API，也没有调用大模型。
- `required_capabilities = ("sqlglot", "native_duckdb")`。r1 的 25000 来自 `late_arrival_scenario` run 2、`lookback_days = 3` 经 WAP 发布后的对外查询，增量表 0 行。r2 的差额由 `AppendOnlyRevisionLedger.append_release` 计算。

## 2. 提示词核对

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 只读分析读到 25000，基准 `q3_v2_net_s1_minor` 为 23000。写集为空。建表抛出 `EnginePermissionException`，不产生新表。账本只有 r1 | `readonly_analysis` 与 `baseline_setup` | 一致 |
| 工程任务 `parent_task_id` 等于分析任务。唯一门禁 `HG2_CHANGE_APPROVAL`，次数 1 | `cross_track_handoff` | 一致 |
| `schemaSuffix = eng_pr41`，物理 schema 与规范 schema 不同。`violations` 为空后才执行 | `engineering_execution` | 一致 |
| 30 天窗口增量表 2 行，断言 `SUCCEEDED`，WAP 发布后对外 23000 | `engineering_execution` 与 `final_public_q3_minor` | 一致 |
| r2 为 23000，parent 为 r1，差额 −2000，原因码 `LATE_REFUND_INGESTION`，状态 `RESTATED`。r1 仍是 25000。`created` 为 true | `ledger` | 一致 |
| 未批准时不执行，门禁次数 0，对外 25000，没有 r2 | 边界段与 `test_19` 默认运行 | 一致 |
| 已批准但窗口仍为 3 天时，增量表 0 行，对外 25000，没有 r2 | `test_19` 的 `--lookback-days 3` | 一致 |
| HG1、HG3、HG4、Git PR、actAs、Cloud Scheduler、大模型的 `demonstrated` 都是 false | `non_demonstrated_items` | 一致 |

## 3. 不阻断的观察

r1 的 `snapshot_id` 是 `S1_RUN2_LB3`，`snapshot_sha256` 用了 S0 快照哈希。交付金额来自 3 天窗口发布后的对外查询，不是对 S0 快照直接求和。`engineering_task_exists_yet` 写成常量 false。状态机拒绝来自空写集判断；只读连接上的 `EnginePermissionException` 是实测的。

## 4. 仍留在后续阶段

下一工作项是 WI-42（6 张案例卡）。本记录不放行 WI-43、WI-44，也不宣告 P4 退出。GitHub Actions 仍是已配置、未运行。
