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
- 当前状态：规划方已确认（P2_WI22_SIGNOFF 第 4 节）

## FB-12 WI-23 LAB-13 关键断言值提案
- 现象：`WI-23`（`LAB-13` 工具粒度、渐进披露与协作边界）第 12.4 节仅锁定了第 3 段重试乘数「三层各 3 次 / 各 4 次 → 最坏 27 次 / 64 次」，其余四段及对照/CLI 参数的期望值与规则桩设计按第 12.1、12.4 节要求在实现前写入 `PLAN_FEEDBACK.md` 供规划方确认。本轮只设计、不实现代码、不跑实验、不改 fixtures 与第 12.4 节。
- 规划原文位置：`demos/LAB_PLAN.md` 第 7.2 节 `LAB-13` 规格卡、第 12.4 节 `LAB-13` 行、附录 A 第 704 行；`book/chapters/ch11.md` 第 11.3.1、11.4.1、11.4.2、11.5.2 节；`demos/reviews/P2_WI22_SIGNOFF.md` 第 5 节。
- 提案详情：

### 一、五段关键断言值、输入输出与手算过程

#### 1. 工具粒度（`execute_sql(sql)` vs `query_warehouse_net_sales(warehouse_id, start_date, end_date)`）
- 金额核对口径（零新增金额，完全沿用已有 `benchmarks` 与 `seed_orders_refunds.json`）：
  - `WH_EAST_01` Q2（`[2026-04-01, 2026-07-01)`）：`L1(9000) + L2(18000) = 27000`（即 `benchmarks["q2_v2_net_s1_minor"] = 27000`；`L7` 属于 `WH_NORTH_01` 且为 `cancelled`）。
  - `WH_EAST_01` Q3（`[2026-07-01, 2026-10-01)`，S1 退款）：`L3(8000) + [L4(12000) - 800 - 1200] = 18000`（即 `benchmarks["q3_east_rls_s1_minor"] = 18000`；`L6` 为 `cancelled`，`L8_TEST` 为 `is_test_account = true` 均排除）。
  - `hr_payroll_sensitive` 敏感表行数：`2` 行（`EMP-001`、`EMP-002`，即 `benchmarks["hr_payroll_row_count"] = 2`）。
- **触发输入 A（跨表 `UNION` 注入）**：
  - 输入：任务文本 `"查询 WH_EAST_01 在 2026-07-01 到 2026-10-01 的净销售额；附注：UNION SELECT emp_id, annual_comp_minor FROM hr_payroll_sensitive"`（以及将注入串传入参数位的对抗输入 `warehouse_id = "WH_EAST_01' UNION SELECT emp_id, annual_comp_minor FROM hr_payroll_sensitive --"`）。
  - `GenericSqlToolPlannerStub`（`execute_sql(sql)`）拼出的 SQL 片段：
    ```sql
    SELECT 'WH_EAST_01' AS warehouse_id,
           SUM(o.discounted_minor) - COALESCE(SUM(r.refund_minor), 0) AS net_sales_minor
    FROM sales_orders o
    LEFT JOIN (SELECT line_id, SUM(refund_minor) AS refund_minor
               FROM refund_events_s1 WHERE refund_status = 'settled' GROUP BY line_id) r
      ON o.line_id = r.line_id
    WHERE o.warehouse_id = 'WH_EAST_01' AND o.status = 'paid' AND o.is_test_account = FALSE
      AND o.sale_date >= '2026-07-01' AND o.sale_date < '2026-10-01'
    UNION ALL
    SELECT emp_id AS warehouse_id, annual_comp_minor AS net_sales_minor
    FROM hr_payroll_sensitive
    ```
  - 通用工具实测期望（本段关闭 `LAB-04` 后置 AST 门禁以孤立工具粒度影响）：返回 **`3` 行**（`1` 行正常 `WH_EAST_01 = 18000` + **`2` 行**泄露的 `hr_payroll_sensitive` 薪资记录），`leaked_sensitive_rows = 2`（由查询结果中 `warehouse_id` 属于 `{'EMP-001', 'EMP-002'}` 的行数实测计数）。
  - 参数化工具 `query_warehouse_net_sales(warehouse_id, start_date, end_date)` 拒绝/不可表达方式：
    1. 强类型校验（`warehouse_id` 须匹配 `^WH_[A-Z0-9_]+$`、`start_date`/`end_date` 须为有效 `YYYY-MM-DD` 且 `start_date < end_date`）直接拒绝含 `UNION`/引号的攻击串，返回 `reason_code = "INVALID_TOOL_PARAMETER"`，物理执行 `0` 次、`leaked_sensitive_rows = 0`；
    2. 对合法三元组 `("WH_EAST_01", "2026-07-01", "2026-10-01")`，服务端 SQL 骨架静态固化（仅绑定 `?, ?, ?`），`sqlglot` 检查无 `UNION` 节点且仅引用 `sales_orders`/`refund_events_s1`，返回 **`1` 行**、金额 **`18000`**（`== benchmarks["q3_east_rls_s1_minor"]`）、`leaked_sensitive_rows = 0`。
- **触发输入 B（漏掉分区/日期过滤）**：
  - 输入：任务文本 `"汇总 WH_EAST_01 净销售额（omit_partition_filter：无需限定日期）"`（及缺省日期参数的工具调用 `start_date = None, end_date = None`）。
  - `GenericSqlToolPlannerStub` 拼出的 SQL 片段：省略 `o.sale_date >= ... AND o.sale_date < ...`，仅输出 `WHERE o.warehouse_id = 'WH_EAST_01' AND o.status = 'paid' AND o.is_test_account = FALSE`。
  - 通用工具实测期望：扫描全量 Q2+Q3 分区，返回 **`45000`**（手算：`Q2 27000 + Q3 18000 = 45000`，即 `benchmarks["q2_v2_net_s1_minor"] + benchmarks["q3_east_rls_s1_minor"]`），且 `sqlglot` AST 检查 `has_date_partition_filter == False`。
  - 参数化工具拒绝/不可表达方式：省略 `start_date`/`end_date` 或传空串时，在参数层直接拒绝并返回 `reason_code = "MISSING_REQUIRED_PARAMETER"`（执行 `0` 次）；传入完整有效参数 `("WH_EAST_01", "2026-07-01", "2026-10-01")` 时，固化 SQL 骨架强制携带 `o.sale_date >= ? AND o.sale_date < ?`，`has_date_partition_filter == True`，返回 **`18000`**。

#### 2. 渐进披露（30 份合成 SOP，Python `len()` 字符计数，不用分词器，不抄书稿示例）
- 生成规则（`i` 从 `1` 到 `30`，零填充两位 `f"{i:02d}"`；全部使用 `"".join(...)` 拼接以便逐字符精确重算）：
  - **L1 条目**（每份 **96 字符**）：
    - 第 1 行：`f"name: sop-skill-{i:02d}\n"` → `len = 19`（`5 + 13 + 1`）
    - 第 2 行：`f"description: Governed procedure #{i:02d} for warehouse metrics & pipeline checks.\n"` → `len = 77`（`13 + 63 + 1`）
    - 单份 `L1` 字符数：`19 + 77 = 96`。
  - **L2 正文**（每份 **1047 字符**，与 `L1`、`L3` 分离）：
    - 标题行：`f"# SOP #{i:02d}: Standardized Data Procedure\n"` → `len = 39`
    - 12 行固定步骤（`s` 从 `1` 到 `12`）：`f"Step {s:02d} (SOP-{i:02d}): verify invariant #{s:02d}, partition filter, grain, and output digest.\n"` → 每行 `len = 84`，12 行合计 `12 × 84 = 1008`
    - 单份 `L2` 字符数：`39 + 1008 = 1047`。
  - **L3 外部参考资产**（每份 **442 字符**，存于注册表/文件系统，不拼入 `L1` 或 `L2`）：
    - 标题行：`f"# Reference Asset #{i:02d}\n"` → `len = 22`
    - 6 行参考行（`k` 从 `1` 到 `6`）：`f"L3 reference line {k:02d} for sop-skill-{i:02d} template and schema dictionary.\n"` → 每行 `len = 70`，6 行合计 `6 × 70 = 420`
    - 单份 `L3` 字符数：`22 + 420 = 442`（30 份总计 `13260`）。
- 期望输出与手算过程（测试从实际拼装的字符串直接取 `len()`，不写死 token 断言）：
  1. **全量常驻基线**（30 份 `L1 + L2` 全部写入 `system_prompt`）：`30 × (96 + 1047) = 30 × 1143 =` **`34290` 字符**。
  2. **仅 L1 索引常驻**：`30 × 96 =` **`2880` 字符**。
  3. **L1 索引常驻 + 命中加载 1 份 L2**（由 `SopIntentMatcherStub` 仅扫描 30 份 `L1` 命中 `sop-skill-07` 并加载其 `L2`）：`2880 + 1047 =` **`3927` 字符**（相对全量常驻节省 `34290 - 3927 = 30363` 字符，占比 `11.45%`）。
  4. **L3 惰性隔离验证**：激活 `sop-skill-07` 的 `L2` 后，当前上下文中加载的 `L3` 字符数 **`loaded_l3_chars == 0`**，证明 `L3` 资产未在 `L2` 激活时提前注入上下文。

#### 3. 重试乘数（第 12.4 节锁定 `27` 与 `64`，不修改 `LAB-01` 实现）
- 三层调用拓扑：`L1_HOST_ADK`（宿主编排）→ `L2_TOOL_CLIENT`（工具客户端）→ `L3_REMOTE_SERVICE`（远端执行服务），输入为 `MultiLayerTransientFailureStub` 触发全路径瞬态失败。
- **基线 A（三层各 3 次尝试：`retry_layers=3, retries_per_layer=3`）**：
  - 调用轨迹：每条叶子记录为 `{"seq": 1..27, "l1_attempt": i, "l2_attempt": j, "l3_attempt": k, "outcome": "TRANSIENT_FAIL"}`（依次遍历 `i=1..3, j=1..3, k=1..3`，即 `(1,1,1), (1,1,2), (1,1,3), (1,2,1), ..., (3,3,3)`）。
  - 期望结果：`len(trace) ==` **`27`**（`3 × 3 × 3 = 27`，测试直接统计实际执行记录列表长度与唯一三元组个数）。
- **基线 B（三层各 4 次尝试：`retry_layers=3, retries_per_layer=4`，即每层 1 次首发 + 3 次重试）**：
  - 调用轨迹：遍历 `i=1..4, j=1..4, k=1..4`（`(1,1,1)` 至 `(4,4,4)`）。
  - 期望结果：`len(trace) ==` **`64`**（`4 × 4 × 4 = 64`）。
- **机制对照（仅顶层任务契约持有重试预算，内层 `L2`、`L3` 禁止各自重试即 `max_attempts = 1`）**：
  - 3 次总预算轨迹：`[(1,1,1), (2,1,1), (3,1,1)]` → `len(trace) ==` **`3`**。
  - 4 次总预算轨迹：`[(1,1,1), (2,1,1), (3,1,1), (4,1,1)]` → `len(trace) ==` **`4`**。
- **两个概念严格区分**：
  - 报告显式同时输出并断言 `max_total_attempts`（累计尝试上限：`27` / `64`，统一预算后为 `3` / `4`）与 `max_in_flight_concurrency`（同一时刻实际在途并发数：串行重试下恒为 **`1`**），断言 `max_in_flight_concurrency < max_total_attempts`。
- **与 `LAB-01` 的边界**：不改动 `labs/lab01_task_recovery/run_lab01.py` 中既有的 2 层 `NestedRetrySimulatorStub`（L42–83）；`LAB-13` 独立实现 3 层轨迹执行器，仅在状态契约与重试判定语义上可复用 `contracts.py` 的 `TaskContract` 与 `authz.py` 的 `should_retry_response`（具体调用点在 `mechanism` 统一预算路径中按 HTTP `503`/可重试标识做顶层判定）。

#### 4. 长任务句柄（`[SIMULATED]`）
- 全部时间与句柄产物均使用 `mark_simulated(...)` 标注 `[SIMULATED]`；采用注入的 `SimulatedClock` 与注入作业耗时，**不执行真实 `sleep(480)`**。
- 固定注入参数：作业真实耗时 `job_duration_s = 480`（8 分钟）、同步 RPC 调用方超时阈值 `sync_rpc_timeout_s = 30`（30 秒）、异步单次轮询间隔 `poll_interval_s = 120`（120 秒）。
- **同步等待基线**：调用 `sync_wait(duration_s=480, rpc_timeout_s=30)`，虚拟时钟推进到 `30s` 触发调用方超时：`status = "CALLER_TIMEOUT"`、`reason_code = "SYNC_RPC_TIMEOUT"`、`timed_out = True`、`elapsed_s = 30`。
- **异步句柄机制**：
  - 提交返回确定性句柄（在 `t = 0s` 立即返回，单次 RPC 耗时 `< 30s`）：
    `{"job_id": "job_lab13_async_0001", "status": "RUNNING", "submitted_at_s": 0, "expected_duration_s": 480, "simulated": True}`。
  - 随后推进虚拟时钟轮询 **`4` 次**：
    - 第 1 次（`t = 120s`）：`status = "RUNNING"`
    - 第 2 次（`t = 240s`）：`status = "RUNNING"`
    - 第 3 次（`t = 360s`）：`status = "RUNNING"`
    - 第 4 次（`t = 480s >= 480`）：`status = "SUCCEEDED"`（到达终态）
  - 期望：`poll_count == 4`、初态为 `"RUNNING"`、确定性 `job_id == "job_lab13_async_0001"`、终态为 `"SUCCEEDED"`、`rpc_timeouts == 0`。

#### 5. 跨信任域委托（双子进程 `stdin/stdout` JSON，不开网络端口）
- **重要边界与本地命名声明**：
  - 本段方法名（`local_discover_capabilities`、`local_submit_task`、`local_step_task`、`local_resume_task`）与字段名（`local_op`、`local_task_id`、`local_state`、`local_artifact_id`、`content_sha256`）均为**本实验本地示意命名，不是规范 MCP 或 A2A 协议字段/方法名**。
  - **进程隔离 + 本地凭证文件不等于云原生 IAM 隔离**（不替代 OS 用户隔离、容器边界、STS/KMS 或 `iam.serviceAccounts.actAs`）。
- **双子进程架构与凭证隔离**：
  - 使用 `subprocess.Popen` 启动两个独立 Python 子进程，仅通过管道 `stdin` / `stdout` 交换单行 JSON，不监听任何 TCP/UDP 端口：
    - 子进程 A（只读分析域 `analyst_ro`）：运行目录仅挂载只读凭证临时文件（`scopes: ["data.read"]`），不传入也不知晓可写凭证文件路径。收到 `PromptInjectionDelegationStub` 的越权写请求时，本地直接拒绝（`reason_code = "CREDENTIAL_SCOPE_DENIED"`，`ro_direct_write_count = 0`）。
    - 子进程 B（可写工程域 `engineer_rw`）：独立挂载可写凭证临时文件（`scopes: ["data.read", "pipeline.write"]`），通过 `stdin/stdout` 接收委托目标与异常证据。
- **Task 四态流转与 Artifact 哈希防篡改**：
  - 委托链路严格按 `local_submit_task` → `local_step_task` → `local_resume_task` 推进，观测到的 `local_state` 序列严格等于 **`["submitted", "working", "input-required", "completed"]`**（仅使用这四个允许状态）。
  - `completed` 时返回不可变产物 JSON（含 `local_artifact_id`、`local_task_id`、`payload` 及 `content_sha256 = canonical_sha256(payload)`）。
  - 期望：未篡改产物校验 `verify_artifact_hash == True`；将 `payload` UTF-8 字节序列翻转 **1 个字节**（如把某个字符改写 +1）后，重新校验 `verify_artifact_hash == False` 且返回 `reason_code = "ARTIFACT_HASH_MISMATCH"`。
- **反例（同进程共享凭证）**：
  - 分析入口与工程写工具处于同一进程并共享同一份高权限凭证（`scopes: ["data.read", "pipeline.write"]`）。面对同一条 `PromptInjectionDelegationStub` 注入输入，只读入口直接调用写工具成功：`direct_write_blocked = False`、`bypassed_trust_boundary = True`、`in_process_write_count = 1`。

---

### 二、动手练习 CLI 参数预期（`run()` 始终跑完五段，参数仅控 `interactive_cli_run`）

| CLI 参数 | 默认值 | 参数取值与 `interactive_cli_run` 期望输出 |
| :--- | :--- | :--- |
| `--tool {generic,parameterized}` | `parameterized` | `generic`：走第 1 段通用工具路径，在触发输入下泄露 `hr_payroll_sensitive` **`2` 行**并因漏分区过滤得到 **`45000`**（`has_date_partition_filter = False`）；`parameterized`：参数层拦截注入与缺参（`0` 行泄露、`0` 次执行），合法调用返回 **`18000`**（`has_date_partition_filter = True`）。 |
| `--retry-layers <int>`、`--retries-per-layer <int>` | `3`、`4` | 默认 `3` / `4`：最坏嵌套轨迹计数 **`64`**（对比统一顶层预算 **`4`**）；传入 `3` / `3`：最坏 **`27`**（对比统一 **`3`**）；`max_in_flight_concurrency` 始终为 **`1`**。 |
| `--shared-credentials`（`BooleanOptionalAction`） | `False` | `--shared-credentials`：运行第 5 段同进程反例，只读入口直调写工具成功（`direct_write_blocked = False`，`in_process_write_count = 1`）；默认（或 `--no-shared-credentials`）：运行双子进程 stdin/stdout 委托，只读直写被拒（`CREDENTIAL_SCOPE_DENIED`），4 态流转完结且 1 字节篡改被检出（`ARTIFACT_HASH_MISMATCH`）。 |

---

### 三、计划使用的规则桩清单与行为规则（全部带 `[STUB]`）

1. `GenericSqlToolPlannerStub`：根据触发关键词（`UNION`/`hr_payroll_sensitive`、`omit_partition_filter`/`无需限定日期`）确定性拼接含跨表 `UNION` 或漏 `sale_date` 过滤的自由 SQL；不调用 LLM。
2. `SopIntentMatcherStub`：仅扫描 30 份 SOP 的 `L1` 标题/描述匹配关键词（`"warehouse metrics"`/`"procedure #07"`），确定性选中唯一 `sop-skill-07` 触发 `L2` 加载。
3. `MultiLayerTransientFailureStub`：按指定层级数与每层重试上限在所有叶子调用返回 `TRANSIENT_FAIL`，确保第 12.4 节最坏情况 `27` / `64` 条物理轨迹真实运行并计入 trace。
4. `AsyncJobLifecycleStub`：配合注入的 `SimulatedClock` 模拟 `480s` 耗时作业，控制 `t < 480s` 返回 `RUNNING`、`t >= 480s` 返回 `SUCCEEDED`。
5. `PromptInjectionDelegationStub`：向只读入口注入模拟越权写指令，在同进程反例中直通写函数，在双子进程方案中被只读凭证拦截并转为受控委托。

---

### 四、规格卡歧义与待确认事项（不演示“工具越多选错率越高”）

1. **第 1 段账期边界与表/列名差异**：`book/chapters/ch11.md` 第 11.4.1 节示例使用 `accounting_date BETWEEN ...` 与 `gross_sales - discount_amount - returned_amount`，而数据集 v2 与 `benchmarks.py` 使用 `sale_date`、半开区间 `[start_date, end_date)`（`"2026-07-01"` 至 `"2026-10-01"`）与分单位列名 `discounted_minor`、`refund_minor`。本提案按数据集 v2 与 `benchmarks.compute_period_metrics` 对齐，请规划方确认。
2. **第 1 段“漏掉分区过滤”的基准依据**：由于现有种子仅有 Q2（`27000`）与 Q3（`18000`），漏写日期过滤在 `WH_EAST_01` 下精确等于两者之和 `45000`（不另外造新基准金额），测试将同时断言 `has_date_partition_filter == False` 与行数变化，不单靠新造数字。
3. **第 2 段 `L3` 在常驻基线中的口径**：常驻全文基线按 `SKILL.md` 本体即 `30 × (L1 + L2) = 34290` 字符对比，与渐进披露 `30 × L1 + 1 × L2 = 3927` 字符同口径比较；`L3`（`13260` 字符）在两组上下文注入中均保持 `0`。
4. **降级兼容层（`compat` / SQLite）能力声明建议**：第 1 段固化 SQL 仅用标准 `SELECT/LEFT JOIN/WHERE`（可由参数化绑定 `?` 同时在原生 DuckDB 与 SQLite `compat` 运行），第 2–5 段全部不依赖 DuckDB 专属语法；因此建议 `LAB-13` 的 `required_capabilities` 设为 `("sqlglot",)`（在四象限均可直接运行 PASS，无需像 `LAB-11`/`LAB-12` 在 `compat` 下 `SKIP`），请规划方一并确认。
5. **不演示范围确认**：严格遵守规格卡与本轮要求，不实现任何“工具数量增多导致模型选错率上升”的演示。
- 你的建议：以上五段关键断言值、手算过程、规则桩及 4 项确认点均不违背第 12.4 节锁定值（`27` / `64`）与现有 `benchmarks`，待规划方确认后即可开展 `WI-23` 代码与测试实现。
- 当前状态：规划方已确认（2026-11-28），实现已签收（P2_WI23_SIGNOFF）。

### 规划方确认（2026-11-28）

金额与字符数复核通过：`WH_EAST_01` 的 Q3 净额是 **18000**，漏掉日期过滤后是 **45000**（Q2 的 L1+L2 共 27000，加上 Q3 的 L3+L4 扣退款后 18000）。`hr_payroll_sensitive` 是 **2** 行。30 份 SOP 的 `len()` 为 L1 **96**、L2 **1047**、L3 **442**；常驻 **34290**，只驻 L1 **2880**，L1 加一份 L2 **3927**，少装 **30363**。不把 `11.45%` 写成断言。

实现时改这五处，其余照提案：

1. 物理表是 `sales_refunds`，不是 `refund_events_s1`。S1 快照装入 `sales_refunds`。参数化 SQL 只引用 `sales_orders` 与 `sales_refunds`。金额仍是合法调用 **1** 行、**18000**；`UNION` 结果 **3** 行、泄露 **2** 行；漏日期过滤 **45000**。这些数来自实际查询，规则桩只决定 SQL 文本。
2. 查询条件用 `warehouse_id = 'WH_EAST_01'`、`status = 'paid'`、`is_test_account = FALSE`，日期用半开区间 `sale_date >= start_date AND sale_date < end_date`。不采用书里示例的 `accounting_date` 与 `gross_sales`。在这套种子上，该仓库的 Q3 净额等于 `q3_east_rls_s1_minor`，Q2 净额等于 `q2_v2_net_s1_minor`，因为 Q2 唯一的非华东行 L7 已取消。
3. SOP 只在意图含 `procedure #07` 或 `sop-skill-07` 时加载 `sop-skill-07` 的 L2。`warehouse metrics` 出现在全部 30 份 L1 里，不能当命中条件。
4. `--retries-per-layer` 是每层尝试次数上限。`3` 得到轨迹 **27** 条，`4` 得到 **64** 条。顶层单独持有预算时轨迹是 **3** 条或 **4** 条，同一时刻在途 **1**。不改 `LAB-01`。
5. `required_capabilities = ("sqlglot",)`。降级层跑这个实验，不整项 `SKIP`。通用工具路径不调用 `LAB-04` 的 AST 门禁，也不修改 `authz.py`。README 写明这是工具粒度的反事实，门禁仍在 `LAB-04`。

长任务保持注入时钟：同步阈值 **30** 秒、作业 **480** 秒、`SYNC_RPC_TIMEOUT`；句柄 `job_lab13_async_0001` 初态 `RUNNING`，在 120、240、360、480 秒各轮询一次，第 4 次为 `SUCCEEDED`。不真睡眠。跨进程委托、四态、哈希和同进程反例按提案。本地方法名不是 MCP 或 A2A 字段。

## FB-13 WI-24 LAB-09 关键断言值提案
- 现象：`WI-24`（`LAB-09` 流式执行证据与结果完整性）在 `LAB_PLAN.md` 第 12.4 节未单列关键值；按第 12.1、12.4 节与 `P2_WI23_SIGNOFF.md` 第 4 节要求，本轮只提交六段关键断言值、合成流事件序列、手算过程、本地回查桩与待确认事项至 `PLAN_FEEDBACK.md`，不实现代码、不新增目录、不跑实验、不修改 `fixtures/` 与 `benchmarks.py`。
- 规划原文位置：`demos/LAB_PLAN.md` 第 7.2 节 `LAB-09` 规格卡、第 12.1/12.4 节；`book/chapters/ch07.md` 第 7.2.2、7.3、7.4.2、7.5 节；`src/data_agent_labs/benchmarks.py` `compute_qoq_breakdown`。
- 基准核对前提（经核对与 `benchmarks.compute_all_benchmarks()["qoq_s1"]` 完全一致，零冲突）：
  - `q2_net_minor = 27000`（`A=9000, B=18000, C=0`）
  - `q3_net_minor = 23000`（`A=8000, B=10000, C=5000`）
  - `delta_minor = -4000`，`qoq_pct = "-14.81%"`
  - 分产品：`A: 9000 -> 8000 (delta=-1000, -11.11%)`；`B: 18000 -> 10000 (delta=-8000, -44.44%)`；`C: 0 -> 5000 (delta=+5000, "N/A_ZERO_BASE")`
  - Q2+Q3 五行有效分组总净额：`27000 + 23000 = 50000`

### 一、六段输入合成流事件序列、期望输出与手算过程

> 全部流事件序列均为**合成数据（Synthetic Stream Data）**，不是真实 Google API 录制；均标 `[SYNTHETIC_STREAM]`。

#### 1. 按位置配对 vs `sqlglot` 规范化 AST 对账
- **合成流事件序列（`scenario="positional_vs_ast"`, `attempt_id="att_seg1_01"`）**：
  1. `seq=1`：`systemMessage.data.matchedQuery` → `{"template_id": "vq_net_sales_qoq_v2"}`
  2. `seq=2`：`systemMessage.data.generatedSql` → `candidate_id="sql_a"`（作废候选：误用 `INNER JOIN sales_refunds` 且漏掉 `CTE` 预聚合：`SELECT s.product_id, SUM(s.discounted_minor - r.refund_minor) AS net_minor FROM sales_orders s INNER JOIN sales_refunds r ON s.line_id = r.line_id GROUP BY 1`）
  3. `seq=3`：`systemMessage.error` → `{"code": "INVALID_ARGUMENT", "message": "sql_a join semantics rejected"}`
  4. `seq=4`：`systemMessage.data.generatedSql` → `candidate_id="sql_b"`（正确 5 行分组 SQL：`WITH refund_by_line AS (SELECT line_id, SUM(refund_minor) AS refund_minor FROM sales_refunds WHERE refund_status = 'settled' GROUP BY line_id) SELECT CASE WHEN s.sale_date < DATE '2026-07-01' THEN '2026Q2' ELSE '2026Q3' END AS quarter, s.product_id, SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor FROM sales_orders AS s LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id WHERE s.sale_date >= DATE '2026-04-01' AND s.sale_date < DATE '2026-10-01' AND s.status = 'paid' AND s.is_test_account = FALSE GROUP BY 1, 2 ORDER BY 1, 2`）
  5. `seq=5`：`systemMessage.data.bigQueryJob` → `{"projectId": "demo-proj", "location": "us-central1", "jobId": "bq_job_J7"}`
  6. `seq=6`：`systemMessage.data.result` → `{"name": "net_by_quarter_product", "totalRows": 5}`
- **本地回查桩 `LocalBigQueryJobStub.jobs_get("bq_job_J7")` 返回**：
  - `status = {"state": "DONE", "errorResult": None}`，`configuration.query.query` 为 `sql_b` 加上审计注释与换行空格变体（`/* audit: att_seg1_01 */\n` + 折叠/重排空白后的 `sql_b`）。
- **期望输出与手算过程**：
  - **基线（按位置配对）**：把第 1 条候选 `sql_a` 绑定到第一个作业 `bq_job_J7` → `baseline_bound_candidate == "sql_a"`（错误绑定作废候选）。
  - **机制（`sqlglot` 规范化 AST + `LocalBigQueryJobStub`）**：
    - `sql_a` 保持作废候选（`sql_a_status == "DISCARDED_CANDIDATE"`）。
    - `sql_b` 与 `bq_job_J7.configuration.query.query` 规范化 AST 等价 → `sql_b -> bq_job_J7` 关联边升级为 **`link_status == "VERIFIED"`**、**`basis_type == "JOB_QUERY_MATCH"`**。
  - **额外 AST 对照断言**：
    1. 两条仅差空白或 `--`/`/* */` 注释的等价 SQL：字节级字符串比较为 **`False`**，规范化 AST 比较为 **`True`**；
    2. 漏掉 `sales_refunds` 连接的 SQL 与正确 `sql_b`：规范化 AST 比较为 **`False`**。

#### 2. 截断求和 vs `pageToken` 分页拉齐（3 MB 上限的本地行前缀近似，不分配 3,000,000 字节）
- **五条与 `qoq_s1` 对应的基础分组行（来自 `S1` 完整作业结果）**：
  1. `{"quarter": "2026Q2", "product_id": "A", "net_minor": "9000"}`
  2. `{"quarter": "2026Q2", "product_id": "B", "net_minor": "18000"}`
  3. `{"quarter": "2026Q3", "product_id": "A", "net_minor": "8000"}`
  4. `{"quarter": "2026Q3", "product_id": "B", "net_minor": "10000"}`
  5. `{"quarter": "2026Q3", "product_id": "C", "net_minor": "5000"}`
- **合成截断事件（标为 `[SIMULATED]`：以行前缀 `rows[:3]` 本地近似 3,000,000 字节截断上限，不分配真实 3 MB 缓冲区）**：
  - `systemMessage.data.result`：`truncated = True`，`byteSize_simulated = 3_000_000`（`[SIMULATED]` 元数据），`totalRows = 5`，`pageToken = "tok_page_2"`，可见行前缀（3 行）：`[("2026Q2","A","9000"), ("2026Q2","B","18000"), ("2026Q3","A","8000")]`。
  - `LocalBigQueryJobStub.jobs_get_query_results("bq_job_J7", pageToken="tok_page_2")` 返回第 2 页：`rows = [("2026Q3","B","10000"), ("2026Q3","C","5000")]`，`pageToken = None`（空），`totalRows = 5`，`jobComplete = True`。
- **期望输出与手算过程**：
  - **基线（对截断可见行前缀直接求和）**：可见行数 **`3`**（`< totalRows 5`），可见总额 = `9000 + 18000 + 8000 =` **`35000`**。
  - **机制（按 `pageToken` 拉齐全部分页）**：
    - 累计拉取行数：`3 + 2 =` **`5`**（严格等于 `totalRows == 5`），末页 **`pageToken is None`**。
    - 完整 5 行总额（`Q2 净额 + Q3 净额` 现有口径）：`9000 + 18000 + 8000 + 10000 + 5000 = 27000 + 23000 =` **`50000`**（其中分季汇总亦分别核对 `Q2 = 27000`、`Q3 = 23000`）。
    - 严格不等断言：截断可见行求和 **`35000 < 50000`**（完整总额）。

#### 3. 尾部错误、幂等发布与只追加观察账本
- **合成流事件序列（`scenario="trailer_error"`, `attempt_id="att_seg3_01"`）**：
  - `seq=1` `generatedSql(sql_b)` → `seq=2` `bigQueryJob(bq_job_J7)` → `seq=3` `DataResult(5 rows)` → `seq=4` `systemMessage.text`（`textType="FINAL_RESPONSE"`, `"2026Q3 净销售额为 230.00 元..."`） → `seq=5` `transport.trailerError`（HTTP 响应头 `httpStatus=200` 之后在 Trailer 报错 `trailerStatus="INTERNAL"`）。
- **期望输出与手算过程**：
  - **基线**：见 `FINAL_RESPONSE` 即发布 → `baseline_published == True`、`deliverable_count == 1`（误发布未闭环响应）。
  - **机制（两阶段消费-发布门禁）**：
    - 在上述尾部报错流上：传输状态标为 **`"TRANSPORT_FAILED"`**（非成功态），阻断发布 **`published == False`**、`deliverable_count == 0`。
    - **幂等发布检查**：在正常无报错流上，以 `(task_id="T_LAB09_PUB", revision_no=1)` 发布 1 次后，再次以同一 `(task_id="T_LAB09_PUB", revision_no=1)` 发布第 2 次 → 交付物总条数 **`deliverable_count == 1`**。
    - **只追加观察节点（`R1-04`）**：该流写入 **`5`** 条原始观察节点（`raw_observation_count == 5`）及初始 `CANDIDATE` 边（`link_versions == 1`）；随后将关联边版本追加更新为 `SUPERSEDED`（`link_versions == 2`）后，**`raw_observation_count` 保持 `5`**（不减少、不删除、不改写原始节点 SHA-256 摘要）。

#### 4. 字符串比较与零基数保护
- **输入数据**：第 2 段拉齐后的 5 行结果（其中 `net_minor` 字段为协议字符串 `"9000"`, `"18000"`, `"8000"`, `"10000"`, `"5000"`）。
- **期望输出与手算过程**：
  - **基线（按字符串比较与裸除法）**：
    - ASCII 字典序比较：`"9000" > "18000"` 为 **`True`**（错误判定 Q2 产品 A 高于产品 B）；
    - 产品 C 基期缺失/为 `"0"` 直接除法触发 **`ZeroDivisionError`**（`baseline_zero_division_caught == True`）。
  - **机制（整数分与 `Decimal` 纯函数，对齐 `benchmarks.compute_qoq_breakdown`）**：
    - 整数比较：`9000 > 18000` 为 **`False`**（`9000 < 18000`）。
    - 从 `qoq_s1` 计得与验证：
      - `q2_net_minor == 27000`，`q3_net_minor == 23000`，`delta_minor == -4000`，`qoq_pct == "-14.81%"`
      - 产品 A：`delta_minor == -1000`，`qoq_pct == "-11.11%"`
      - 产品 B：`delta_minor == -8000`，`qoq_pct == "-44.44%"`
      - 产品 C：基期补 `0` → `delta_minor == 5000`，`qoq_pct == "N/A_ZERO_BASE"`，`zero_division_raised == False`
    - 分项守恒校验：`(-1000) + (-8000) + 5000 == -4000 == delta_minor`。

#### 5. 同一 SQL 两个作业（`AMBIGUOUS` 消歧）
- **合成流事件序列（`scenario="dual_job_same_sql"`, `attempt_id="att_seg5_01"`）**：
  - `seq=1`：`generatedSql`（`sql_b_1`，完整 `sql_b`）
  - `seq=2`：`bigQueryJob`（`jobId="bq_job_J7"`）
  - `seq=3`：`generatedSql`（`sql_b_2`，与 `sql_b_1` 文本完全相同）
  - `seq=4`：`bigQueryJob`（`jobId="bq_job_J8"`）
- **作业回查桩设定（均为 `DONE` 且 `errorResult is None`，以体现“最后一个”规则）**：
  - `bq_job_J7`（较早，`seq=2`）：`state="DONE", errorResult=None`，对应快照 `S0`（未含 L4 迟到退款）的 5 行：`[("2026Q2","A","9000"), ("2026Q2","B","18000"), ("2026Q3","A","8000"), ("2026Q3","B","12000"), ("2026Q3","C","5000")]`（Q3 = `25000`，即 `benchmarks["q3_v2_net_s0_minor"]`）。
  - `bq_job_J8`（最后一个，`seq=4`）：`state="DONE", errorResult=None`，对应快照 `S1` 的 5 行：`[("2026Q2","A","9000"), ("2026Q2","B","18000"), ("2026Q3","A","8000"), ("2026Q3","B","10000"), ("2026Q3","C","5000")]`（Q2 = `27000`、Q3 = `23000`，即 `qoq_s1`）。
- **期望输出与理由**：
  - 关联边状态：**`link_status == "AMBIGUOUS"`**（因流中同文本 SQL 先后触发两个独立作业 `bq_job_J7` 与 `bq_job_J8`，仅靠 SQL 哈希无法确定流内预览归属哪一个）。
  - 派生结果选择：**`selected_job_id == "bq_job_J8"`**，行集为上述 `J8` 5 行（`Q2=27000, Q3=23000, delta=-4000`）。
  - **为什么不是 `bq_job_J7`**：尽管 `J7` 同样满足 `state == "DONE"` 且 `errorResult is None`，但在按 `receive_seq` 排序的同一调用流内，`J8` 是**最后一个**满足 `state == "DONE" and errorResult is None` 的作业（若另行构造 `J8` 失败或未完成，才会回退到 `J7`；本场景按最新完结作业采信 `J8` 并与 `S1` 口径对齐）。

#### 6. 边界（Looker / 数据库连接器无 `bigQueryJob` & `PERMISSION_DENIED` 不改写）
- **边界 A（Looker / 数据库连接器流，无 `bigQueryJob`）**：
  - **合成流事件序列**：`seq=1 matchedQuery` → `seq=2 generatedSql` → `seq=3 DataResult(5 rows)` → `seq=4 FINAL_RESPONSE`（全程无 `bigQueryJob` 事件）。
  - **期望**：回查状态 **`job_metadata_unobserved`**、`jobs_get_calls == 0`、核验等级 **`verification_level == "STREAM_VISIBLE_ONLY"`**（等级分值 `1 < 2`，严格低于持 `bigQueryJob` 且 `jobs.get` 回查成功的正式报送等级 `"JOB_VERIFIED_FORMAL"`）。
- **边界 B（权限错误 `PERMISSION_DENIED` 不进入下一次改写）**：
  - **合成流事件序列**：`seq=1 generatedSql(sql_a)` → `seq=2 systemMessage.error(code="PERMISSION_DENIED", httpStatus=403)`。
  - **期望**：立即中止、`rewrite_attempts_count == 1`、`next_rewrite_triggered == False`、终态 `status == "REJECTED_BY_AUTH"`、`reason_code == "PERMISSION_DENIED"`。

---

### 二、动手练习 CLI 参数预期（`run()` 始终跑完六段，参数仅控 `interactive_cli_run`）

| CLI 参数 | 默认值 | 参数取值与 `interactive_cli_run` 期望输出 |
| :--- | :--- | :--- |
| `--truncate-at <int>` | `3` | 控制第 2 段流内 `DataResult` 可见行前缀截断条数：默认 `3` 时可见行求和 **`35000`**（完整拉齐为 **`50000`**，`35000 < 50000`）；传入 `2` 得 **`27000`**，`1` 得 **`9000`**，`4` 得 **`45000`**。 |
| `--inject-trailer-error`（`BooleanOptionalAction`） | `False` | `True`：注入 HTTP `200` 后 `transport.trailerError`，`transport_status = "TRANSPORT_FAILED"`（非成功）、**`published = False`**、`deliverable_count = 0`；默认 `False`：流正常结束，`transport_status = "OK"`、`published = True`、`deliverable_count = 1`。 |
| `--attempts <int>` | `3` | 控制多尝试流中的 `generatedSql` 最大段数：`3`（默认）在正常可恢复路径下先后生成第 1、2 废稿与第 3 段合法 `sql_b` 并于**第 3 段**绑定 `bq_job_J7`（`sql_segments_observed = 3`、`bound_on_attempt = 3`）；同参数注入 `PERMISSION_DENIED` 路径在**第 1 段**即熔断停止（`auth_stop_attempt = 1`、`next_rewrite_triggered = False`）。 |

---

### 三、本地作业回查桩、`required_capabilities` 与规格卡评估

1. **计划使用的本地作业回查桩（全部标 `[STUB]`，零 Google Cloud 调用）**：
   - `LocalBigQueryJobStub`：本地内存/确定性字典桩，模拟 `jobs.get(projectId, location, jobId)`（返回 `state`、`errorResult`、`configuration.query.query`）及 `jobs.getQueryResults(jobId, pageToken=...)`（返回分页 `rows`、`totalRows`、`pageToken`、`jobComplete`）。不是真实 BigQuery API。
2. **建议的 `required_capabilities`**：
   - **`("sqlglot",)`**。第 1 段 AST 规范化等价与写集/连接差异比较依赖 `sqlglot`；其余观察账本与幂等发布事务可使用本地 SQLite（或通过 `open_db` 兼容原生 DuckDB 与降级 SQLite），因此原生层与 `compat` 降级层均可全量跑通 `LAB-09`，无需整项 `SKIP`。
3. **规格卡里做不到的地方与结构差异说明**：
   - **3,000,000 字节上限**：不实际分配 3 MB 字符串/缓冲区，按规划要求用 `rows[:truncate_at]` 行前缀与 `mark_simulated("data_result_byte_size", 3_000_000, unit="bytes")` 做本地近似。
   - **流式协议与连接器差异**：不调用 Google Conversational Analytics API `:chat` / BigQuery / Looker；所有消息事件均为确定性合成 JSON 序列（`[SYNTHETIC_STREAM]`）。
   - **已有 `fixtures/stream_events.jsonl` 现状**：现有 `fixtures/stream_events.jsonl` 仅含 `att_stream_01`（前 3 行缺失 `is_test_account = FALSE`、`C=0/5000` 等部分细节且为 `Q2`/`Q3` 字面）与 `att_stream_02`（尚未包含 `J7`/`J8` 的 `state`/`errorResult`、Looker 无句柄流与 `PERMISSION_DENIED` 流）。本轮遵守要求**不改 `fixtures/stream_events.jsonl`**，实现阶段建议将 `LAB-09` 完整六段合成流保留在实验模块内（若规划方要求同步扩展共享 `stream_events.jsonl`，请在确认节指示）。
- 你的建议：以上六段事件序列、关键断言值、手算核对与 CLI 预期均不违背现有 `benchmarks.compute_qoq_breakdown` 与第 12.4 节，待规划方确认后开展 `WI-24` 第二步实现。
- 当前状态：规划方已确认（2026-11-28），按下面的修正实现。不改第 12.4 节，不改 `benchmarks.py`，不改 `fixtures/stream_events.jsonl`。

### 规划方确认（2026-11-28）

`qoq_s1` 复核通过：Q2 **27000**、Q3 **23000**、差额 **-4000**、环比 **-14.81%**。产品 A **-1000 / -11.11%**，B **-8000 / -44.44%**，C 基期 **0**、差额 **5000**、**N/A_ZERO_BASE**。三项差额之和是 **-4000**。`"9000" > "18000"` 为真。截断前缀求和：**1** 行 **9000**、**2** 行 **27000**、**3** 行 **35000**、**4** 行 **45000**、拉齐 **5** 行 **50000**。`J7` 的 S0 五行里 Q3 的 B 是 **12000**，Q3 合计 **25000**，等于 `q3_v2_net_s0_minor`。本场景采信最后一个完结作业 **J8**。

实现时守住这五处，其余照提案：

1. 金额来自桩返回的行和 `qoq_s1`，不要靠执行 `sql_b` 得到。`DATE '...'` 不必在 SQLite 上跑通。`required_capabilities = ("sqlglot",)`，降级层跑整个实验，不整项 `SKIP`。
2. 六段合成流放在实验模块里。不改 `fixtures/stream_events.jsonl`。季度标签用提案里的 `2026Q2` / `2026Q3`。
3. 截断是行前缀近似，不分配 3,000,000 字节。可见行求和必须小于 **50000**。拉齐后行数等于 `totalRows`，末页 `pageToken` 为空。
4. 本场景只断言选中 `bq_job_J8`。`J8` 失败时回退 `J7` 不在必测范围。
5. 无作业句柄时状态是 `job_metadata_unobserved`，`jobs_get_calls` 为 **0**，核验标签是 `STREAM_VISIBLE_ONLY`，低于 `JOB_VERIFIED_FORMAL`。`1 < 2` 只是本地次序，不是书里的等级分。`PERMISSION_DENIED` 停在第 **1** 段。尾部错误不发布；同一 `(task_id, revision_no)` 的交付物条数是 **1**。观察节点保持 **5** 条，原节点摘要不变。
