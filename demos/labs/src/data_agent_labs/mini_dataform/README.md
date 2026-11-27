这是教学用模拟器，不兼容真实 Dataform，语法和行为只覆盖实验需要的子集。

# 迷你 Dataform 模拟器（Mini Dataform Simulator）

本模块为 `data_agent_labs` 的共享基础设施（供 `LAB-11`、`LAB-12`、`DEMO-02` 共用），不注册为独立实验，也不加入 `run_all.py`。

## 1. 能力范围与受限子集

- **动作定义与宏**：
  - 受限 JSON `config` 块 + SQL 正文，支持 5 种动作类型：`table`、`incremental`、`view`、`assertion`、`operations`。
  - 支持宏：`${ref("name")}`、`${ref("schema", "name")}`、`${self()}`、`${var("name")}`。
- **隔离编译（`compile_project`）**：
  - 默认为 Hermetic 纯函数：输出不可变的 `CompilationResult`（含 `content_hash`、`canonicalTarget`、`target`、`dependencyTargets`、展开后 SQL）。相同输入（源码 + `defaultSchema`、`schemaSuffix`、`tablePrefix`、`vars`）必然产生完全一致的 `content_hash`。
  - 提供 `non_hermetic=True` 反例开关（供 `LAB-11` 基线使用，默认 `False`）：开启后编译过程读取时钟，导致相同输入两次编译生成不同哈希。
  - 支持注入 `FakeClock` 验证 `CompilationResult` 24 小时过期机制（`expires_at = compiled_at + 24h`，超时抛出 `MiniDataformExpiredError` / `COMPILATION_EXPIRED`）。
- **DAG 执行与子图裁剪（`MiniDataformSimulator.execute`）**：
  - 按 `dependencyTargets`（及有效断言依赖）拓扑排序后在原生 DuckDB 上运行。
  - 支持 `InvocationConfig`：`included_targets`、`transitive_dependencies_included`、`transitive_dependents_included`、`fully_refresh_incremental_tables_enabled`。
  - 动作状态机：`PENDING` / `RUNNING` / `SUCCEEDED` / `FAILED` / `CANCELLED` / `SKIPPED`（采用第 12 章附录 A 统一的 `SKIPPED` 命名）。
  - 支持 `fail_at_step` 注入失败与 `cancel_at_step` / `should_cancel` 中止（已完成动作写入保留在库中，演示 `Cancel != Rollback`）。
- **增量写入与 DuckDB 1.1.3 兼容说明**：
  - 增量表提供 `merge`（按 `uniqueKey` 幂等合并）与 `insert`（`INSERT INTO` 追加反例）两种模式。
  - 由于锁定的 `duckdb==1.1.3` 解析器尚不支持原生 `MERGE INTO` 语法，本模拟器在事务内通过 `DELETE FROM <target> USING __mdf_stage WHERE ...` + `INSERT INTO <target> SELECT * FROM __mdf_stage` 实现等价的 `uniqueKey` 原子合并语义。
- **动作前快照恢复**：
  - 修改物理表前自动向 `_mini_dataform_snapshots` 捕获表快照，支持 `restore_snapshot` 与 `restore_before_invocation` 近似演示 BigQuery Time Travel 恢复。

## 2. `dependOnDependencyAssertions` 生效规则

本模拟器同时支持**动作级** `config.dependOnDependencyAssertions` 与 **运行级** `InvocationConfig.depend_on_dependency_assertions` 设置，优先级规则如下：

1. 若 `InvocationConfig.depend_on_dependency_assertions` 为 **`None`**（默认）：遵循每个动作自身在定义中的 `config.get("dependOnDependencyAssertions", False)`。
2. 若 `InvocationConfig.depend_on_dependency_assertions` 显式设为 **`True`** 或 **`False`**：覆盖动作级配置（`True` 强制全子图开启前置断言门禁，上游 `targetTable` 或同上游断言 `FAILED` 时下游动作置为 `SKIPPED`；`False` 强制关闭门禁，断言与下游并行执行，即使断言 `FAILED` 下游仍继续吸收上游表数据）。

## 3. 引擎依赖说明

- 本模拟器依赖 **原生 DuckDB** 的多 Schema（`CREATE SCHEMA`）能力。
- 在 SQLite 降级兼容层（`DATA_AGENT_ENGINE=compat` 或未安装 `duckdb`）下，`MiniDataformSimulator` 会直接抛出 `MiniDataformUnsupportedEngineError` 并拒绝运行（不在 SQLite 上伪造 Schema）；对应模拟器单元测试将 `SKIP` 并明确打印原因。
