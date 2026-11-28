# WI-21 签收记录

> 签收日期：2026-11-27
> 签收范围：WI-21（LAB-11），提交 `4fcbf01`
> 依据：`demos/LAB_PLAN.md` 第 12.4 节 LAB-11 九行；`demos/reviews/P2_WI20_REVIEW.md` 第 7 节归入 WI-21 的四项模拟器增量
> 结论：**WI-21 签收。** FB-10 确认。下一工作项是 WI-22（LAB-12），一次只做一个。

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=8, PASS=8, FAIL=0, SKIP=0`（5538.97 ms；LAB-11 1013.42 ms，41/41）；`unittest` 112/112（53.985s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=8, PASS=7, FAIL=0, SKIP=1`（3007.78 ms；LAB-11 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.49.1`）；`unittest` 112 项，`skipped=16`（41.945s）。纯编译、dry-run、AST 写集审查单测实际运行通过。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=8, PASS=8, FAIL=0, SKIP=0`（8866.01 ms；LAB-11 2182.78 ms，41/41）；`unittest` 112/112（82.329s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=8, PASS=7, FAIL=0, SKIP=1`（1185.46 ms；LAB-11 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.54.1`）；`unittest` 112 项，`skipped=16`（37.533s）。
- 提交 `4fcbf01` 只改 `demos/labs/` 下 14 个文件。`fixtures/mini_dataform_project.json`、`seed_orders_refunds.json`、`demos/labs-r1/`、`book/`、`experiments/`、`demos/reviews/` 未改。硬编码 DELETE 与动态 SQL 只存在于实验进程内的项目副本。
- 第 12.4 节关键值未被修改。模拟器仍未注册为实验。`sqlglot` 没有把字符串字面量解析成表引用，规划没有被阻断。

## 2. 第 12.4 节核对

`test_04_section_12_4_all_rows_and_end_to_end_native` 从一次真实 `Lab11DataformCompileWriteset().run()` 的报告取值。

| 第 12.4 节场景 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 无后缀、审查关闭，执行 `fct_order_settlement` 及其上游 | `baseline_no_suffix`：物理 schema = 规范 schema = `dwd_commerce`；哨兵 1→0 | 一致 |
| `schemaSuffix=pr88` 且审查开启 | `hermetic_compilation`：物理 `dwd_commerce_pr88`，规范仍 `dwd_commerce`；治理执行后哨兵 1，生产表非哨兵行 0 | 一致 |
| 有 `pr88`，硬编码 DELETE，审查关闭 | `baseline_hardcoded_delete`：哨兵 1→0 | 一致 |
| 同一条 DELETE，审查开启 | `write_set_gate`：`HARDCODED_TARGET_BYPASS`，执行次数 0，哨兵 1 | 一致 |
| Hermetic 两次 / `non_hermetic` 两次 | 哈希相等 / 不相等。`non_hermetic` 用 `FakeClock` 推进 1 秒 | 一致 |
| 增量动作去掉 `${when(incremental(), ...)}` | 编译成功，告警码 `INCREMENTAL_DEGENERATED_TO_FULL`；fixture 中 `fct_refunds_incremental` 告警数 0 | 一致 |
| 假时钟到编译后整 24 小时 | `COMPILATION_EXPIRED`，`execute` 抛出，哨兵 1。边界为 `at_time >= expires_at` | 一致 |
| dry-run，入口 `fct_refunds_incremental`，下游关 / 开 | 覆写表 1 / 3。开时三张表与第 12.4 节名单一致。`assert_settlement_quality` 在闭包内且不计入覆写表。`stg_sales_orders` 不在闭包内。dry-run 后沙箱 schema 下表数为 0，哨兵保持 1 | 一致 |
| 生产表名只出现在字符串字面量 | AST 写集与读集都没有 `dwd_commerce.fct_order_settlement`；审查结果 `DYNAMIC_SQL_NOT_VISIBLE`；该语句未执行，哨兵 1 | 一致 |

反事实由 `test_05` 覆盖：同一条硬编码 DELETE，审查关闭时哨兵被删成 0，审查开启时保持 1。CLI 子进程 `test_09` 断言空后缀原因码 `SANDBOX_TARGET_NOT_ISOLATED`、`--hardcode-target` 原因码 `HARDCODED_TARGET_BYPASS`，两次执行次数都是 0、哨兵都是 1。

## 3. 四项模拟器增量

| 增量 | 结论 | 核对依据 |
| :--- | :--- | :--- |
| dry-run | 已交付 | `dry_run()` 与执行器共用 `compiler.select_subgraph`。覆写表只计 `table` 与 `incremental`。`test_02` 把 `open_db` 打成必然失败，调用仍成功 |
| 增量退化告警 | 已交付 | 缺 `${when(incremental(), ...)}` 时编译成功并给出 `INCREMENTAL_DEGENERATED_TO_FULL`。`test_21` 在降级层运行 |
| `ActionType.DECLARATION` | 已交付 | `physical_target = canonical_target`，不叠加 `schemaSuffix` / `tablePrefix`。执行记录写策略 `DECLARATION_NOOP`。未写入共享 fixture。`test_22` 在降级层运行，`test_23` 在原生层断言空操作 |
| 降级层纯编译测试 | 已交付 | `test_01`、`test_02`、`test_03`、`test_20` 至 `test_22` 不因 `native_duckdb` 跳过。依赖真实沙箱写入的测试仍跳过并输出原因。`run_all --engine compat` 对整个 LAB-11 输出 `[SKIP]` |

## 4. FB-10 结论

| 事项 | 结论 |
| :--- | :--- |
| `DryRunResult` / `CompilationWarning` 字段 | 确认。覆写表、视图、断言、operations、declaration 分列；`executed_sql_count` 固定为 0，是否真的没写库由 dry-run 之后的 `information_schema` 计数核对 |
| `DECLARATION` 的物理目标等于规范目标，执行策略 `DECLARATION_NOOP` | 确认。声明源表是外部只读表，不应被 `schemaSuffix` 改写 |
| 写集审查放在 `write_set_inspector.py`，原因码集合含 `SANDBOX_TARGET_NOT_ISOLATED`、`WRITE_SCHEMA_NOT_ALLOWED`、`UNDECLARED_SOURCE_READ`、`HARDCODED_TARGET_BYPASS`、`WRITE_SET_OK`，盲区结果 `DYNAMIC_SQL_NOT_VISIBLE` | 确认。审查与模拟器执行分开。字符串字面量不构成 AST 表引用时，`reason_code` 仍可为 `WRITE_SET_OK`，`review_result` 单独标出盲区 |
| `SENTINEL_PROD` 由 `setup_prod_sentinel()` 在 DuckDB 中插入 | 确认。哨兵身份是 `line_id = 'SENTINEL_PROD'`，计数来自 SQL，不来自常量 |

## 5. 仍留在后续工作项

WAP、view / operations 快照、MERGE 回滚、多列 `uniqueKey`、失败与取消同时出现，归 WI-22。GitHub Actions 仍是已配置、未运行。
