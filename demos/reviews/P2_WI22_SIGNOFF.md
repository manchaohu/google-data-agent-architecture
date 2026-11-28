# WI-22 签收记录

> 签收日期：2026-11-27
> 签收范围：WI-22（LAB-12），提交 `8f61370`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-12 规格卡、第 12.4 节 LAB-12 四行；`demos/EXECUTION_PROMPTS.md` 提示词 WI-22；`demos/reviews/P2_WI20_REVIEW.md` 第 7 节归入 WI-22 的三项模拟器增量
> 结论：**WI-22 签收。** FB-11 确认。下一工作项是 WI-23（LAB-13），一次只做一个。DEMO-02 是 WI-41，本轮不开始。

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=9, PASS=9, FAIL=0, SKIP=0`（7797.68 ms；LAB-12 2215.64 ms，57/57）；`unittest` 123/123（66.078s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=9, PASS=7, FAIL=0, SKIP=2`（2933.35 ms；LAB-11 与 LAB-12 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.49.1`）；`unittest` 123 项，`skipped=25`（39.375s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=9, PASS=9, FAIL=0, SKIP=0`（13133.42 ms；LAB-12 4240.64 ms，57/57）；`unittest` 123/123（153.106s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=9, PASS=7, FAIL=0, SKIP=2`（1559.5 ms；LAB-11 与 LAB-12 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.54.1`）；`unittest` 123 项，`skipped=25`（46.525s）。
- 提交 `8f61370` 只改 `demos/labs/` 下 13 个文件。`fixtures/mini_dataform_project.json`、`seed_orders_refunds.json`、`demos/labs-r1/`、`book/`、`experiments/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。既有 `test_06`、`test_07`、`test_08` 仍在，并随 123 项单测通过。
- 第 12.4 节关键值未被修改。金额来自 SQL 计数，并与 `benchmarks` 的 S1 净额 23000、S0 净额 25000、fixture 脏行 `discounted_minor` 以及种子里两笔已清算退款核对。`run_lab12.py` 没有裸 `assert`。

## 2. 第 12.4 节核对

`test_01_section_12_4_all_rows_and_end_to_end_native` 从一次真实 `Lab12AssertionGateRecovery().run()` 的报告取值。

| 第 12.4 节场景 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 断言与下游并行（S1 + 2 条脏记录） | `baseline.parallel_assertion_dirty_absorption`：断言 `FAILED`，违规 2；`fct` 空 `order_id` 2 条；dws `SUCCEEDED`，Q3 31000 | 一致 |
| `dependOnDependencyAssertions = true` | `mechanism.assertion_gate_mechanism`：脏数据首次运行 dws `SKIPPED`，`rows_affected` 0，表不存在。干净运行后再注入脏记录：`fct` 空 `order_id` 2 条，dws Q3 仍 23000 | 一致 |
| `INSERT INTO` 中断后重跑 / 按 `uniqueKey` MERGE 重跑 | `baseline.insert_vs_merge_after_failure`：4 行、Q3 21000 / 2 行、23000 | 一致 |
| `late_arrival_scenario` run 2：`lookback_days = 3` / `= 30` / `= 3` 加 `fullyRefresh` | `mechanism.wap_and_late_arrival`：增量表 0 行、对外 Q3 25000 / 2 行、23000 / 2 行、dws Q3 23000。回退后对外 Q3 回到 25000 | 一致 |

`test_02` 用同一份报告做反事实：门禁打开后 dws Q3 为 23000，并行为 31000；MERGE 为 23000，INSERT 重跑为 21000。边界段不走 WAP 时物理 `fct` 空 `order_id` 为 2，走 WAP 且断言失败时 `pub_commerce.fct_order_settlement` 空 `order_id` 为 0。CLI 子进程 `test_10` 覆盖 `--depend-on-assertions`（dws `SKIPPED`、吸收 0）和 `--lookback-days 30`（2 行、Q3 23000）。

## 3. 三项模拟器增量

| 增量 | 结论 | 核对依据 |
| :--- | :--- | :--- |
| WAP 与发布指针 | 已交付 | `mini_dataform/wap.py` 导出 `WapPublishManager`。断言失败在 `BEGIN` 之前返回，原因码 `WAP_AUDIT_FAILED`，`generation` 不变。通过时同一事务内物化代际表、更新 `pub_commerce.publish_pointer`、`CREATE OR REPLACE VIEW`，然后 `COMMIT`。回退另开事务，`relation_name` 指回上一份，`generation` 加 1。`test_24` 覆盖失败不切换与回退后对外金额回到上一代 |
| 视图快照、operations 目标表快照、`drop_snapshots` | 已交付 | `TableSnapshot.view_definition` 默认 `None`。视图定义来自 `information_schema.views`，恢复时按保存的定义重建；`existed_before = false` 时 `DROP VIEW`。operations 只快照动作自己的 `target`。`drop_snapshots` 删掉 `_mini_dataform_snapshots` 副本并清元数据，不改已恢复的目标表。`test_25` 覆盖这三条 |
| MERGE 中途失败、多列 `uniqueKey`、失败与取消同时出现 | 已交付 | `merge_failpoint="after_delete"` 在事务内 `DELETE` 之后抛出 `MERGE_FAILPOINT` 并 `ROLLBACK`，目标行集不变（`test_26`）。`uniqueKey ["k1","k2"]` 合并后留下 `(1,'a',11)`、`(1,'b',20)`、`(1,'c',30)`；重复复合键为 `MERGE_DUPLICATE_SOURCE_KEY`，目标不变（`test_27`）。同一步取消优先；`fail_at_step=3` 且 `cancel_at_step=4` 时第 3 步 `FAILED`、第 4 步起 `CANCELLED`、调用 `CANCELLED`（`test_28`） |

## 4. FB-11 结论

| 事项 | 结论 |
| :--- | :--- |
| 发布时先物化 `dwd_commerce_wap.fct_order_settlement_gen_NNNN`，视图指向该代际表 | 确认。提示词写的是视图 `SELECT * FROM` 候选表。直接指向可覆写的 staging 表会让后续写入污染已发布视图，也无法在回退时保留上一份关系。代际副本与指针更新、视图替换在同一个 DuckDB 事务里完成，断言失败不进入该事务 |
| 原因码 `WAP_AUDIT_FAILED`、`WAP_PUBLISHED`、`WAP_POINTER_ROLLED_BACK`、`WAP_NO_PREVIOUS_GENERATION` | 确认。这些码只描述本地发布指针，不是 Dataform 字段 |
| `view_definition` 的捕获与恢复；`existed_before = false` 时按当前对象类型 `DROP VIEW` 或 `DROP TABLE` | 确认。恢复 SQL 来自快照当时的定义，不把 fixture SQL 写进恢复逻辑 |
| `--depend-on-assertions` 使用 `BooleanOptionalAction`，默认 `False` | 确认。实验本体始终跑完全部基线、机制和边界；该参数只决定 `interactive_cli_run` |

## 5. 仍留在后续工作项

下一工作项是 WI-23（LAB-13）。第 12.4 节已锁定「三层各 3 次 / 各 4 次 → 最坏 27 次 / 64 次」。WI-24（LAB-09）、WI-25（LAB-10）仍在 P2。DEMO-02 是 WI-41，复用本轮的 `WapPublishManager`，现在不实现。GitHub Actions 仍是已配置、未运行。

`mini_dataform/__init__.py` 对 `wap` 符号导入了两次。导入重复不影响行为，不阻断签收。LAB-04 在原生层 186 条断言、降级层 185 条，与 WI-21 复核时相同，不是本工作项的缺陷。
