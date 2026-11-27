# 规划反馈记录（PLAN_FEEDBACK）

> 依据 `demos/LAB_PLAN.md` 第 12.2 节、第 12.5 节与 `demos/reviews/P1_REVIEW.md` 第 3.3 节 / 第 4.2 节维护。

---

## FB-01 WI-15 LAB-06 MIXED_CAUSE 曾自行引入规划外 `v0`（毛额）口径
- 现象：WI-15 实现 `LAB-06` `MIXED_CAUSE` 时自行构造了 `(v0, S0) -> (v2, S1)` 路径（`v0` 为含税毛额 `26000`，同时更换了 `metric_id`），且未按两种计算顺序同时报告。
- 规划原文位置：`demos/LAB_PLAN.md` 第 7.1 节 `LAB-06` 规格卡、第 4 节 `D-6`、第 12.4 节；`demos/reviews/P1_REVIEW.md` 第 3.2 节 `M-4` 与第 3.3 节。
- 你的建议：已在 `WI-17` 按已确认决策 `D-6` 修订为 `(v1, S0) -> (v2, S1)` 四格点（`25000 / 25000 / 25000 / 23000`）并同时报告两种顺序分解，移除 `v0` 口径；请规划方在 P1 复核时确认。
- 当前状态：规划方已确认（P1_REVIEW_R2 第 5 节）

## FB-02 WI-05 CI 工作流文件放置在仓库根目录 `.github/workflows/labs-ci.yml`
- 现象：原 `LAB_PLAN.md` 第 12.2 节要求新代码全部放在 `demos/labs/` 内，但 GitHub Actions 仅识别仓库根目录 `.github/workflows/`，因此 WI-05 将 `labs-ci.yml` 放在 `.github/workflows/` 下且未同步登记偏差。
- 规划原文位置：`demos/LAB_PLAN.md` 第 12.2 节第 2 条、第 4 节 `D-8`；`demos/reviews/P1_REVIEW.md` 第 3.3 节与第 5 节 `Q-3`。
- 你的建议：已补记为例外项；规划方已在 `D-8` 接受 `.github/workflows/` 为唯一允许的目录外路径，并已在 `WI-17` 修复 Windows 多行步骤退出码检查（`M-9`）。
- 当前状态：规划方已确认（P1_REVIEW_R2 第 5 节）

## FB-03 WI-16 DEMO-01 修改共享模块 `recovery.py` 且章节标注与第 6.1 节存在差异
- 现象：WI-16 为支持参数化 SQL 绑定向 `src/data_agent_labs/recovery.py` 的 `submit_or_execute_job()` 增加了可选 `sql_params` 参数，并在 `STATUS.md` 与 `registry.py` 中对 `DEMO-01` 标注为 `Ch01, Ch02, Ch06-Ch09, Ch12, Ch13, Ch15 (15.5)`（未逐一对齐第 6.1 节全部映射表），当时均在 `STATUS.md` 写了“与规划的偏差：无”。
- 规划原文位置：`demos/LAB_PLAN.md` 第 6.1 节、第 12.2 节第 7–8 条；`demos/reviews/P1_REVIEW.md` 第 3.3 节。
- 你的建议：已在 `STATUS.md` `WI-16` 条目下补记“修改共享模块 `recovery.py`”及“章节列表差异”，并在 `WI-18` 按 `P1_REVIEW_R2.md` 第 5 节将 `DEMO-01` 的 `book_chapters` 统一改为 `("Ch01", "Ch06-Ch09", "Ch12", "Ch13")`。
- 当前状态：规划方已确认（P1_REVIEW_R2 第 5 节）

## FB-04 WI-14 WSL Linux 虚拟环境建在仓库外 `~/.venvs/data-agent-labs`
- 现象：由于 Windows 与 WSL Linux 共用同一工作区目录下 `demos/labs/.venv` 会发生二进制/解释器冲突，WI-14 起在 WSL 中使用仓库外虚拟环境 `~/.venvs/data-agent-labs`（锁定 `duckdb==1.1.3`、`sqlglot==30.35.0`），此前未在偏差栏单独登记。
- 规划原文位置：`demos/LAB_PLAN.md` 第 4 节 `D-9`、第 12.2 节第 10 条；`demos/reviews/P1_REVIEW.md` 第 3.3 节与第 5 节 `Q-4`。
- 你的建议：规划方已在 `D-9` 正式采纳仓库外 Linux 虚拟环境方案，已在 `STATUS.md` 补记偏差并补充各环境解释器真实路径与版本。
- 当前状态：规划方已确认（P1_REVIEW_R2 第 5 节）

## FB-05 WI-16 STATUS 越权声明阶段退出与误标 `LAB-07` 阶段归属
- 现象：`WI-16` 提交的 `STATUS.md` 末尾曾自行声明 P1 全部完成可退出，并将 `LAB-07` 误写作 P2（实际 `LAB-07` 属于 P3 / `WI-30`，P2 起步工作项为 `WI-20` 迷你 Dataform 模拟器）。
- 规划原文位置：`demos/LAB_PLAN.md` 第 12.2 节第 9 条、第 12.3 节；`demos/reviews/P1_REVIEW.md` 第 3.3 节与第 4.2 节第 7–8 条。
- 你的建议：已在 `STATUS.md` `WI-16` 补记该过程偏差，并将文档末尾改为“等待规划方复核签收 P1，暂不进入 P2”。
- 当前状态：规划方已确认（P1_REVIEW_R2 第 5 节）

## FB-06 WI-17 为修复 P1 复核问题修改多项共享基础设施模块
- 现象：为完成 `P1_REVIEW.md` 的 `B-1`、`B-2`、`B-3`、`M-4`、`M-6`、`M-7`、`M-8` 修复，本轮修改了已交付的共享模块：`lab_base.py`（修复 `cli_main` 丢弃 `argv`）、`engine.py`（`EngineConnection`/`open_db` 增加 `disable_external_access` 禁用 DuckDB 外部访问与 SQLite `ATTACH`）、`authz.py`（`inspect_sql_ast` 收紧为 `duckdb`-only + 作用域 CTE + 表函数拦截，新增 `execute_with_retry_policy`）、`catalog_context.py`（支持 `C3` 真执行对比）、`context_planner.py`（真实解析上下文 CTE 与公式）、`benchmarks.py`（补充 `mixed_cause_revision`）、`revision_ledger.py`（双顺序 `decompose_mixed_cause`）、`demo_service.py`（去掉 `or True`、恢复先查 `DONE` 再改状态、持久化读取 `context_version`）。
- 规划原文位置：`demos/LAB_PLAN.md` 第 12.2 节第 7 条、`WI-17`。
- 你的建议：所有修改均为修复复核缺陷所需，已同步在 `STATUS.md` 的 `WI-17` 条目中详细说明修改内容与原因，并全量通过所有 P1 原有与新增单元测试及 6 环境验证矩阵。
- 当前状态：规划方已确认（P1_REVIEW_R2 第 5 节）

## FB-07 WI-18 为闭环 R-1..R-11 自行决定的共享基础设施细节与跨平台文件锁差异
- 现象：在落实 `P1_REVIEW_R2.md` 的 `R-1`、`R-3`、`R-4`、`R-5`、`R-11` 时，执行方作出了 4 项规划未逐字指定的实现决定：(1) `contracts.py` 新增 `TaskLifecycleStage.RETRY_EXHAUSTED` 终态；(2) `verified_queries.py` 新增测试专用方法 `_test_only_validate_and_compile_without_hash_gate` 保持公开 `validate_and_compile()` 零旁路参数；(3) `observability.py` 为合成表 `information_schema_jobs_sim` 补充 `job_labels_json` 与 `record_kind` 字段区分 `script_dedup_sample`（65/35/35）与 `runtime_exec`（`query_jobs_by_task_id`）；(4) `LAB-04` 对抗用例 `ADV-17_attach_single` 在 Linux 原生 DuckDB 上若挂载当前已只读打开的 `shared_unisolated.db` 会触发 `Binder Error: Unique file handle conflict`，因此改为挂载跨角色隔离库 `role_finance_analyst.db` 以实现 Windows 与 WSL 一致的 `ATTACH` 绕过对照。
- 规划原文位置：`demos/LAB_PLAN.md` 第 5.2 节、第 12.2 节第 7–8 条；`demos/reviews/P1_REVIEW_R2.md` 第 3 节。
- 你的建议：上述 4 项均已在 `STATUS.md` `WI-18` 的“共享模块修改说明”与“与规划的偏差”中如实记录，全量单测与 4 组合矩阵均已验证通过，建议规划方在签收 P1 时一并确认。
- 当前状态：规划方已确认（P1_SIGNOFF 第 4 节）

## FB-08 WI-20 迷你 Dataform 模拟器自行决定的实现细节（DuckDB 1.1.3 MERGE 替代、断言门禁优先级与快照 Schema）
- 现象：在落实 `P2-A`（`WI-20`）时，执行方遇到并自行决定了 3 项规划未逐字指定的实现细节：(1) 锁定的 `duckdb==1.1.3` 原生解析器不支持 `MERGE INTO` 语法（实测报 `Parser Error: syntax error at or near "MERGE"`），因此在 `mini_dataform/executor.py` 中对增量表 `uniqueKey` MERGE 采用事务内 `DELETE FROM <target> USING __mdf_stage WHERE ...` + `INSERT INTO <target> SELECT * FROM __mdf_stage` 实现等价原子合并；(2) `InvocationConfig.depend_on_dependency_assertions` 定义为 `Optional[bool] = None`，规则为 `None` 时遵循动作级 `config.dependOnDependencyAssertions`（默认 `False`），显式设为 `True`/`False` 时覆盖动作级配置，以便在不改写共享 fixture JSON 的前提下复现 `LAB-12` 并行脏读基线；(3) 动作前表快照存放在原生 DuckDB `_mini_dataform_snapshots` schema，未曾存在的目标表记录 `existed_before=False`（还原时 `DROP TABLE`）。
- 规划原文位置：`demos/EXECUTION_PROMPTS.md` 提示词 `P2-A`、`demos/LAB_PLAN.md` 第 7.2 节 `LAB-11`/`LAB-12` 及第 12.2 节第 8 条。
- 你的建议：上述 3 项均不违背 `P2-A` 契约，且已在 `mini_dataform/README.md` 与 `STATUS.md` `WI-20` 条目如实写明，全量单测（含 `LAB-12` 第 12.4 节三行关键值独立计算验证）与四组合矩阵均已通过，请规划方在 P2 复核时确认。
- 当前状态：已确认（见 demos/reviews/P2_WI20_REVIEW.md 第 4 节）

## FB-09 WI-20a 复核修复中的新增实现接口细节（双 SQL 字段、原因码与 `late_arrival_scenario` 结构）
- 现象：在落实 `P2_WI20_REVIEW.md` 的 `W-3`、`W-5(a)/(e)`、`W-6` 与第 5 节时，执行方对规划未逐字指定的接口与 JSON 键名作出了 4 项具体设计：(1) `CompilationAction` 新增 `full_refresh_sql: Optional[str]` 与 `incremental_sql: Optional[str]` 字段（`incremental` 动作同时填充两份 SQL 并保持 `expanded_sql` 与 `incremental_sql` 一致，非 `incremental` 动作为 `None`）；(2) `ActionExecutionRecord` 新增 `error_code: Optional[str]` 字段，并在 `MiniDataformSimulator.execute()` 捕获异常时回填至动作记录与 `WorkflowInvocationResult.error_code`；(3) 编译错误原因码分别命名为 `UNDEFINED_VAR`（未定义 `${var()}`）、`INVALID_INCREMENTAL_MACRO`（非 `incremental` 动作使用 `${when(incremental(), ...)}`）与 `INVALID_WHEN_MACRO`（语法或条件无效）；(4) `fixtures/mini_dataform_project.json` 的 `late_arrival_scenario` 采用 `{description, runs: [{run_id, run_at_utc, as_of_date, refund_snapshot, ingested_at_overrides}]}` 结构。
- 规划原文位置：`demos/reviews/P2_WI20_REVIEW.md` 第 3 节（`W-3`、`W-5`、`W-6`）与第 5 节；`demos/LAB_PLAN.md` 第 12.2 节第 7–8 条。
- 你的建议：上述字段、原因码与场景结构均已写入单元测试与 `STATUS.md` `WI-20a` 条目，不影响已有 7 个实验与后续 `LAB-11`/`LAB-12`/`DEMO-02` 契约，请规划方在 `WI-20` 签收复核时一并确认。
- 当前状态：规划方已确认（P2_WI20_SIGNOFF 第 4 节）

## FB-10 WI-21 模拟器增量与 LAB-11 写集审查实现细节（`DryRunResult`、`declaration` 目标规则与审查原因码）
- 现象：在实现 `P2_WI20_REVIEW.md` 第 7 节归入 `WI-21` 的 4 项模拟器增量与 `LAB-11` 时，执行方作出了 4 项规划未逐字指定的接口设计：(1) `mini_dataform` 新增 `DryRunResult`（含 `overwritten_tables`、`overwritten_table_count`、`view_targets`、`assertion_targets`、`operations_targets`、`declaration_targets`、`executed_sql_count=0`）与 `CompilationWarning`（`CompilationResult.warnings`），复用了从 `executor.py` 抽至 `compiler.py` 的同一子图选择函数；(2) `ActionType.DECLARATION` 保留外部只读表语义，令 `physical_target = canonical_target`（不叠加 `schemaSuffix` / `tablePrefix`），执行期返回 `DECLARATION_NOOP`；(3) 静态写集审查独立置于 `src/data_agent_labs/write_set_inspector.py`（`inspect_compilation_write_set()`），以区分“模拟器本体仅做 4 项增量”与“LAB-11 治理审查逻辑”，并定义 `SANDBOX_TARGET_NOT_ISOLATED`、`WRITE_SCHEMA_NOT_ALLOWED`、`UNDECLARED_SOURCE_READ`、`HARDCODED_TARGET_BYPASS`、`WRITE_SET_OK` 与边界 `review_result = "DYNAMIC_SQL_NOT_VISIBLE"`；(4) `LAB-11` 注册于 `registry.py`（`folder_name="lab11_dataform_compile_writeset"`、`required_capabilities=("sqlglot", "native_duckdb")`），并在 DuckDB 中通过 `setup_prod_sentinel()` 构造 `dwd_commerce.fct_order_settlement` 生产哨兵行 `SENTINEL_PROD`。
- 规划原文位置：`demos/LAB_PLAN.md` 第 7.2 节 `LAB-11`、第 12.2 节第 7–8 条、第 12.4 节 `LAB-11`；`demos/reviews/P2_WI20_REVIEW.md` 第 7 节。
- 你的建议：上述接口设计严格满足第 12.4 节全部断言与 4 项模拟器增量约束，未修改共享 fixtures，建议规划方在 `WI-21` 复核时确认。
- 当前状态：规划方已确认（P2_WI21_SIGNOFF 第 4 节）

## FB-11 WI-22 模拟器增量与 LAB-12 实现细节（WAP 代际物化表、视图快照恢复与 CLI 布尔参数）
- 现象：在实现 `P2_WI20_REVIEW.md` 第 7 节归入 `WI-22` 的 3 项模拟器增量与 `LAB-12` 时，执行方作出了 4 项规划未逐字指定的具体设计：(1) `WapPublishManager.publish_candidate()` 在同一 DuckDB 事务内从候选表 `dwd_commerce_wap.fct_order_settlement_staging` 物化不可变代际表 `dwd_commerce_wap.fct_order_settlement_gen_NNNN`，再更新 `pub_commerce.publish_pointer` 并执行 `CREATE OR REPLACE VIEW pub_commerce.fct_order_settlement AS SELECT * FROM <published_rel>`，以避免后续覆写 staging 时提前污染线上视图，并保证回退指针时上一代数据仍完好保留；(2) `WapPublishManager` 定义 `WapPublishResult` / `WapPointerState` 及原因码 `WAP_AUDIT_FAILED`、`WAP_PUBLISHED`、`WAP_POINTER_ROLLED_BACK`、`WAP_NO_PREVIOUS_GENERATION`；(3) `TableSnapshot.view_definition` 通过 `information_schema.views` 捕获既有视图 DDL 并在 `restore_snapshot()` 中按 `CREATE OR REPLACE VIEW` 还原，对 `existed_before=False` 按 DuckDB 当前对象类型执行 `DROP VIEW` 或 `DROP TABLE`；(4) `LAB-12` 的 `--depend-on-assertions` 采用 `argparse.BooleanOptionalAction`（默认 `False`），同时支持 `--depend-on-assertions` 与 `--no-depend-on-assertions`。
- 规划原文位置：`demos/LAB_PLAN.md` 第 7.2 节 `LAB-12`、第 12.2 节第 7–8 条、第 12.4 节 `LAB-12`；`demos/reviews/P2_WI20_REVIEW.md` 第 7 节。
- 你的建议：上述实现严格保证 WAP 切换/回退单事务原子性与第 12.4 节全部断言，未修改共享 fixtures，建议规划方在 `WI-22` 复核时确认。
- 当前状态：已绕开不影响的部分继续（已完成实现并纳入全部单元测试，待规划方复核确认）
