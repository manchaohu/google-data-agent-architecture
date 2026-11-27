这是教学用模拟器，不兼容真实 Dataform，语法和行为只覆盖实验需要的子集。

# 迷你 Dataform 模拟器（Mini Dataform Simulator）

本模块为 `data_agent_labs` 的共享基础设施（供 `LAB-11`、`LAB-12`、`DEMO-02` 共用），不注册为独立实验，也不加入 `run_all.py`。

## 1. 能力范围与受限子集

- **动作定义与宏**：
  - 受限 JSON `config` 块 + SQL 正文，支持 6 种动作类型：`table`、`incremental`、`view`、`assertion`、`operations`、`declaration`（仅声明只读源表，不产生写入，执行时为空操作）。
  - 支持宏：`${ref("name")}`、`${ref("schema", "name")}`、`${self()}`、`${var("name")}`，以及仅限 `incremental` 动作的 `${when(incremental(), "<SQL 片段>")}`（片段内可含 `${var()}`，非 `incremental` 动作使用时编译报错）。
- **隔离编译（`compile_project`）与 Dry-Run（`dry_run`）**：
  - 默认为 Hermetic 纯函数：输出不可变的 `CompilationResult`（含 `content_hash`、`canonicalTarget`、`target`、`dependencyTargets`、展开后 SQL、`warnings`）。相同输入（源码 + 合并后的 `defaultDatabase`、`defaultSchema`、`assertionSchema`、`schemaSuffix`、`tablePrefix`、`vars`）必然产生完全一致的 `content_hash`。
  - 编译期增量退化告警：当 `incremental` 动作原文缺少 `${when(incremental(), ...)}` 时，编译仍成功，但在 `CompilationResult.warnings` 中记录 `INCREMENTAL_DEGENERATED_TO_FULL` 告警。
  - `dry_run(compilation, invocation_config)`：复用执行器同一子图选择逻辑，零数据库连接、零 SQL 执行地返回受影响目标；覆写表只计 `table` 与 `incremental` 的物理 `target`，`view` / `assertion` / `operations` / `declaration` 另列。
  - 配置合并优先级：`override` 显式非 `None` 值 > 项目 `default_config` > 类默认；`vars` 按键合并。
  - `incremental` 动作同时编译保存 `full_refresh_sql`（去掉 `${when(incremental(), ...)}` 片段）和 `incremental_sql`（保留片段）。执行时若目标表不存在或开启 `fullyRefreshIncrementalTablesEnabled` 则执行 `full_refresh_sql`，否则执行 `incremental_sql`。
  - 支持注入 `FakeClock` 验证 `CompilationResult` 24 小时过期机制（`expires_at = compiled_at + 24h`）。**[D1] 建模选择**：采用 `at_time >= expires_at`（整 24 小时即判为过期，差 1 秒仍有效），过期后执行直接抛出 `MiniDataformExpiredError`（`COMPILATION_EXPIRED`）。
- **DAG 执行与子图裁剪（`MiniDataformSimulator.execute`）**：
  - 按 `dependencyTargets`（及动作级 `dependOnDependencyAssertions`）拓扑排序后在原生 DuckDB 上运行。
  - 支持 `InvocationConfig`：`included_targets`、`transitive_dependencies_included`、`transitive_dependents_included`、`fully_refresh_incremental_tables_enabled`。
  - 动作状态机：`PENDING` / `RUNNING` / `SUCCEEDED` / `FAILED` / `CANCELLED` / `SKIPPED`（采用第 12 章附录 A 统一的 `SKIPPED` 命名）。
- **断言门禁规则**：
  - `dependOnDependencyAssertions` 仅在动作级 `config` 中设置（默认 `False`），与 Dataform REST `InvocationConfig` 语义一致；`InvocationConfig` 不设断言覆盖字段。
  - 为 `True` 时，若上游 `targetTable` 或同上游关联的 `assertion` 为 `FAILED`，当前动作置为 `SKIPPED`；为 `False` 时，断言与下游并行，下游继续消费上游数据。
- **动作前快照恢复与清理**：
  - 修改物理对象前自动向 `_mini_dataform_snapshots` 捕获快照：
    - `table`、`incremental`、`operations` 动作对其自身的 `target` 表保存物理副本（未曾存在的对象记录 `existed_before = False`，恢复时按实际对象类型执行 `DROP TABLE` / `DROP VIEW`）。注意：`operations` 动作仅快照该动作自身的 `target`，若其 SQL 脚本修改了其他未声明的目标表，则不在本次快照范围内。
    - `view` 动作在替换前保存当前视图的 `view_definition`（未曾存在的视图记 `existed_before = False`，恢复时 `DROP VIEW`；已存在的视图按保存的定义执行 `CREATE OR REPLACE VIEW`）。
  - 提供 `restore_snapshot`、`restore_before_invocation` 与 `drop_snapshots(invocation_id)`（删除指定调用在 `_mini_dataform_snapshots` 里的快照副本并清理元数据，不反向修改已恢复的目标表）。
- **WAP 与发布指针（`wap.py`）**：
  - 提供 `WapPublishManager` 管理候选表 `dwd_commerce_wap.fct_order_settlement_staging`、对外视图 `pub_commerce.fct_order_settlement` 与指针表 `pub_commerce.publish_pointer`。断言失败时不启动切换事务；断言通过或回退指针时，在同一 DuckDB 事务内更新指针并执行 `CREATE OR REPLACE VIEW` 后 `COMMIT`。

## 2. 增量写入与 DuckDB 1.1.3 `MERGE` 替代说明

由于锁定的 `duckdb==1.1.3` 原生解析器尚不支持 `MERGE INTO` 语法，本模拟器在增量 `merge` 模式下采用事务内 `DELETE FROM <target> AS tgt USING __mdf_stage AS src WHERE ...` + `INSERT INTO <target> SELECT * FROM __mdf_stage` 实现原子合并，并在写入前显式校验源暂存表主键唯一性（重复键抛出 `MERGE_DUPLICATE_SOURCE_KEY` 并中止在改动目标表之前）。该替代写法与真实 BigQuery / SQL `MERGE INTO` 存在以下 **3 处差异**：

1. **NULL 键匹配语义不同**：本模拟器使用 `tgt.<k> IS NOT DISTINCT FROM src.<k>` 匹配，`NULL` 键会互相匹配；而真实 SQL `MERGE ... ON tgt.<k> = src.<k>` 中 `NULL = NULL` 为 `UNKNOWN`，不会互相匹配。
2. **源表重复键检查方式不同**：裸 `DELETE + INSERT` 在 SQL 层不会像真实 BigQuery `MERGE` 那样因一条目标行匹配多条源行而报错；本模拟器通过前置 `GROUP BY uniqueKey HAVING COUNT(*) > 1` 检查在改动目标表之前抛出 `MERGE_DUPLICATE_SOURCE_KEY` 来对齐该失败语义。
3. **列映射按位置而非列名**：本模拟器使用 `INSERT INTO <target> SELECT * FROM __mdf_stage`，要求查询输出列顺序与目标表物理列顺序完全一致，不会像显式 `INSERT (col1, col2, ...)` 或 `MERGE` 那样按列名对齐。

## 3. 教学反例开关（真实 Dataform 无对应字段）

以下开关仅用于教学实验的基线反例或故障/恢复演练，在真实 Dataform / Dataform REST `InvocationConfig` 与 `CodeCompilationConfig` 中均**无对应字段**：

| 开关 / 参数 | 所在接口 | 用途 | 真实 Dataform 对应关系 |
| :--- | :--- | :--- | :--- |
| `non_hermetic = True` | `compile_project()` / `MiniDataformSimulator.compile()` | `LAB-11` 基线反例：编译期读取时钟使同输入两次编译哈希不同 | **真实 Dataform 无对应字段**（编译应始终为 Hermetic 纯函数） |
| `incremental_write_mode = "insert"` | `InvocationConfig` | `LAB-12` 基线反例：跳过 `uniqueKey` 合并改用 `INSERT INTO` 追加，重跑产生重复行 | **真实 Dataform 无对应字段**（增量表由动作 `uniqueKey` 等配置决定合并语义） |
| `allow_expired = True` | `MiniDataformSimulator.execute()` | 教学对照开关：跳过 24 小时编译过期校验，允许执行已过期 `CompilationResult` | **真实 Dataform 无对应字段**（过期编译产物在执行期直接拒绝） |
| `fail_at_step` / `cancel_at_step` / `should_cancel` | `MiniDataformSimulator.execute()` | `LAB-12` 演示开关：在第 k 步注入故障或触发取消，验证下游 `SKIPPED` 与 `Cancel != Rollback` | **真实 Dataform 无对应字段**（其中 `cancel_*` 仅模拟外部调用 `workflowInvocations.cancel` 的时机） |
| `merge_failpoint = "after_delete"` | `MiniDataformSimulator.execute()` | `LAB-12` 测试挂钩：在事务内 `DELETE` 之后、`INSERT` 之前抛出 `MERGE_FAILPOINT` 触发 `ROLLBACK` | **真实 Dataform 无对应字段**（仅为本地事务原子性测试挂钩） |

## 4. 引擎依赖说明

- 本模拟器依赖 **原生 DuckDB** 的多 Schema（`CREATE SCHEMA`）能力。
- 在 SQLite 降级兼容层（`DATA_AGENT_ENGINE=compat` 或未安装 `duckdb`）下，`MiniDataformSimulator` 会直接抛出 `MiniDataformUnsupportedEngineError` 并拒绝运行（不在 SQLite 上伪造 Schema）；对应模拟器单元测试将 `SKIP` 并明确打印原因。
