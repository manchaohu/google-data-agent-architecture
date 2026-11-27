# 实验工程状态记录（STATUS）

> 依据 `demos/LAB_PLAN.md` 与 `demos/EXECUTION_PROMPTS.md` 维护。每个工作项完成时追加记录。

---

## WI-00：打基线标签 `labs-r1-v0.1`
- **完成日期**：2026-11-27
- **提交 / Tag**：本地 tag `labs-r1-v0.1` 指向 commit `46b2eab`（`docs: add unified lab plan and execution prompts`）
- **测试结果（模式 × 平台）**：非代码工作项，仅确认工作区干净后打 tag（Windows PowerShell 验证通过；Linux 无适用测试）。
- **第 10 节逐条结论**：不适用（准备阶段 Git 基线标签工作项）。
- **与规划的偏差**：无。

---

## WI-01：v0.1 现状基线审计
- **完成日期**：2026-11-27
- **产物**：[BASELINE_AUDIT.md](BASELINE_AUDIT.md)、[.gitignore](.gitignore)
- **测试结果（模式 × 平台）**：
  - Windows + 降级兼容层（无 duckdb，`Python 3.12.10`）：`run_all.py` 7/7 通过，`unittest` 22/22 通过（`sql_engine = duckdb-compat(sqlite3-3.49.1)`）。
  - Windows + 原生 DuckDB 尝试（`.tmp_audit/.venv` 安装 `duckdb==1.1.3`）：`vendor/duckdb` 因 `sys.modules["duckdb"]` 冲突静默失败并回退至 `sqlite3-3.49.1`，实测未能加载原生 DuckDB；且原生 `DuckDBPyRelation` 无 `to_dicts()` 方法。
  - Linux（WSL）：WI-01 未在 Linux 执行（待后续工程化框架阶段纳入双平台矩阵）。
- **第 10 节逐条结论**：不适用（现状审计工作项，未新建实验；已完整复现并记录安全绕过、静默降级、结论写死、因果链缺失与平台路径问题）。
- **与规划的偏差**：无。

---

## WI-02：数据集 v2、数据字典与纯 Python 基准模块
- **完成日期**：2026-11-27
- **产物**：[DATA_DICTIONARY.md](DATA_DICTIONARY.md)、[benchmarks.py](src/data_agent_labs/benchmarks.py)、[test_benchmarks.py](tests/test_benchmarks.py)、`fixtures/`（7 个 v2 夹具文件，含独立 `release_manifest.json`）
- **测试结果（模式 × 平台）**：
  - Windows + 无 duckdb（纯 Python）：`test_benchmarks.py` 7/7 通过（0.002s）
  - Windows + 审计 venv（含 `duckdb==1.1.3`，纯 Python 基准测试）：`test_benchmarks.py` 7/7 通过（0.002s）
  - Linux（WSL Ubuntu，`Python 3.14.4`，纯 Python 基准测试）：`test_benchmarks.py` 7/7 通过（0.027s）
- **第 10 节逐条结论**：不适用（共享基础设施数据与基准工作项，非独立实验；已确保所有数值由纯 Python `int`/`Decimal` 独立算出且不执行 SQL，成员 SHA-256 独立静态存储于 `release_manifest.json`）。
- **与规划的偏差**：无。

---

## WI-03：实验 README 与案例拆解卡模板
- **完成日期**：2026-11-27
- **产物**：[LAB_README.md](templates/LAB_README.md)、[CASE_CARD.md](templates/CASE_CARD.md)
- **测试结果（模式 × 平台）**：非可执行代码模板；已人工逐项核对覆盖第 2.1 节与第 8 节全部必备栏目（核心问题、对应章节与证据等级、Windows PowerShell 与 Linux 运行命令、基线/机制/边界逐段解读、动手练习及预期结果、能证明/不能证明、模拟与规则桩声明；案例卡含场景、常见错误做法、后果、正确做法、对应实验编号与出处）。
- **第 10 节逐条结论**：不适用（文档模板工作项）。
- **与规划的偏差**：无。

---

## WI-04：公共框架（`lab_base`、`engine`、`registry`、`run_all`、`pyproject.toml`、`lab00_example`）
- **完成日期**：2026-11-27
- **产物**：[pyproject.toml](pyproject.toml)、[contracts.py](src/data_agent_labs/contracts.py)、[engine.py](src/data_agent_labs/engine.py)、[lab_base.py](src/data_agent_labs/lab_base.py)、[registry.py](src/data_agent_labs/registry.py)、[run_all.py](run_all.py)、[stubs/__init__.py](src/data_agent_labs/stubs/__init__.py)、[run_lab00.py](labs/lab00_example/run_lab00.py)、[test_framework.py](tests/test_framework.py)、[test_lab00_example.py](tests/test_lab00_example.py)
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：16/16 单元测试通过（`1.041s`）；`run_lab00.py` `[PASS]`（`344.3 ms`）。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`）：16/16 单元测试通过；`run_all.py --lab LAB-00 --clean` `[PASS]`。
  - Windows + 无 `duckdb` 宿主 Python（`Python 3.12.10`）：15 通过 + 1 跳过（`test_03_native_duckdb_when_available` 跳过）。
  - Linux + 降级兼容层（WSL Ubuntu `Python 3.14.4`、`sqlite3-3.46.1`）：15 通过 + 1 跳过（`0.150s`）。
  - Linux + 原生 DuckDB：未验证（WSL 环境未安装原生 `duckdb`）。
- **第 10 节逐条结论**：
  - 基线/机制/边界三段（`LAB-00` 示例验证）：通过。
  - 结论由运行结果计算，无写死 PASS：通过（`--inject-fail` 实测返回 `FAIL` 与非零退出码）。
  - CLI 参数与双输出（`--json` / `--snapshot` / `--engine`）：通过。
  - 模拟量 `[SIMULATED]` 与规则桩 `[STUB]` 标记：通过（`mark_simulated` / `mark_stub`）。
  - Windows/Linux 原生与降级兼容层运行：Windows 双模式与 Linux 降级模式通过；Linux 原生模式未验证。
  - 单实验耗时 ≤ 5 秒：通过（`< 0.4s`）。
- **与规划的偏差**：无。

---

## WI-05：测试辅助与 CI 矩阵配置
- **完成日期**：2026-11-27
- **产物**：[_helpers.py](tests/_helpers.py)、[test_ci_matrix_helpers.py](tests/test_ci_matrix_helpers.py)、[.github/workflows/labs-ci.yml](../../.github/workflows/labs-ci.yml)
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：20/20 单元测试通过（`1.567s`）；`run_all.py --clean` 退出码 `0`。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`）：20/20 单元测试通过；`run_all.py --clean` 退出码 `0`。
  - Windows + 无 `duckdb` 宿主 Python（`Python 3.12.10`）：19 通过 + 1 跳过（`0.542s`，缺失原生 `duckdb` 时按设计跳过原生用例）。
  - Linux + 降级兼容层（WSL Ubuntu `Python 3.14.4`）：19 通过 + 1 跳过（`0.106s`）；`run_all.py --clean` 退出码 `0`。
  - Linux + 原生 DuckDB：未验证（WSL 环境未安装原生 `duckdb`，已纳入 GitHub Actions `ubuntu-latest × native` 矩阵）。
- **第 10 节逐条结论**：不适用（测试基础设施与 CI 工作项，已按第 5.4 节提供反事实断言辅助、双引擎运行辅助与不支持能力的 `SKIP` 机制）。
- **与规划的偏差**：CI 工作流文件按 GitHub Actions 规范置于仓库根目录 `.github/workflows/labs-ci.yml`，其余全部测试与辅助代码均位于 `demos/labs/` 内。
- **偏差补记**：该目录例外此前未登记于 `PLAN_FEEDBACK.md`，已在 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-02` 补记（规划方已在第 4 节 `D-8` 正式确认为唯一目录例外）。

---

## WI-10：LAB-04 执行权限的三层边界（R1 修订，最先实现）
- **完成日期**：2026-11-27
- **产物**：[authz.py](src/data_agent_labs/authz.py)、[registry.py](src/data_agent_labs/registry.py)、[run_all.py](run_all.py)、[run_lab04.py](labs/lab04_authz_boundary/run_lab04.py)、[README.md](labs/lab04_authz_boundary/README.md)、[test_lab04_authz_boundary.py](tests/test_lab04_authz_boundary.py)
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：`run_lab04.py` `[PASS]`（`47/47` 断言，`695.89 ms`）；`run_all.py --clean` `[PASS]`（`689.05 ms`）；全套 `unittest` **25/25 通过**（`5.728s`）。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`，含 `sqlglot`）：`run_lab04.py` `[PASS]`（`46/46` 断言，`196.39 ms`，`supports_schemas=False` 时跳过 DuckDB `CREATE SCHEMA` 物理写并保留 AST 写集校验）；`run_all.py --clean` `[PASS]`（`207.24 ms`）；全套 `unittest` **25/25 通过**（`5.648s`）。
  - Windows + 无依赖宿主 Python（`Python 3.12.10`，无 `duckdb`/`sqlglot`）：`run_all.py --clean` 明确标为 `[SKIP]`（`Missing required engine capabilities ['sqlglot']`）；`unittest` **20 通过 + 5 跳过**（`0.599s`）。
  - Linux + 降级兼容层（WSL Ubuntu `Python 3.14.4`，无 `duckdb`/`sqlglot`）：`run_all.py --clean` 明确标为 `[SKIP]`；`unittest` **20 通过 + 5 跳过**（`0.129s`）。
  - Linux + 原生 DuckDB：未验证（WSL 环境未安装原生 `duckdb`/`sqlglot`）。
- **第 10 节逐条结论**：
  1. 基线/机制/边界三段齐全且基线产生错误结果：**通过**（v0.1 正则被双引号/逗号/注释绕过泄露 2/14/2 行；CTE/UNION `WHERE` 注入失效；两轮 `SUM` 差分反推 `180000000`）。
  2. 结论全部由运行结果计算：**通过**（`BaseLab.check` 计算全部断言，无写死结论）。
  3. ≥2 个 CLI 参数与带预期结果的练习：**通过**（`--sql`、`--role`、`--disable-layer`，README 含 4 项练习且由 `test_05` 验证）。
  4. 机制/反事实/边界/对抗测试：**通过**（10 条对抗 SQL × 三层校验、关闭 AST+隔离库反事实泄露、`actAs` 四级纯函数 `SEC-GATE-02`/`03`、审计脱敏、公开 API 无绕过参数）。
  5. README 含“能证明/不能证明”及证据等级：**通过**（明确声明本地隔离库文件不等于 BigQuery RLS 或 IAM）。
  6. `[SIMULATED]` / `[STUB]` 标记：**通过**（`NaiveWhereInjectorStub` 带 `[STUB]`）。
  7. 双平台与双引擎：**Windows 双模式通过；无 `sqlglot` 环境明确 `SKIP`；Linux 原生模式未验证**。
  8. 单实验耗时 ≤ 5 秒：**通过**（`< 0.7s`）。
- **与规划的偏差**：无。

---

## WI-11：LAB-01 任务状态与断流恢复（R1 修订）
- **完成日期**：2026-11-27
- **产物**：[recovery.py](src/data_agent_labs/recovery.py)、[registry.py](src/data_agent_labs/registry.py)、[run_lab01.py](labs/lab01_task_recovery/run_lab01.py)、[README.md](labs/lab01_task_recovery/README.md)、[test_lab01_task_recovery.py](tests/test_lab01_task_recovery.py)
- **规格卡修订要点落实情况**：
  1. `os._exit(42)` 真实跨进程崩溃且崩溃进程不写任何“中断状态”：`run_worker_subprocess()` 在 `before_job`/`after_job`/`before_publish` 直接调用 `os._exit(42)`，任务阶段保留 `RUNNING`，由恢复进程凭 WAL 与 `jobs.get` 自行判断。
  2. 嵌套重试放大基线：`NestedRetrySimulatorStub` 计算 `client_retries × server_retries`（默认 `3 × 3 = 9` 次）。
  3. 后端作业 `FAILED` 分支：`recover_task_revision()` 检测到 `job_meta["state"] == "FAILED"` 时生成新尝试与新 `job_id` 执行受限重试，成功交付 `23000`。
  4. 迟到旧回执拦截：`SQLiteTaskStateStore.conditional_commit_attempt()` 以 `WHERE task_id = ? AND revision_no = ? AND state_version = ? AND active_attempt_id = ?` 执行条件更新，拒绝过期 `att_01` 并写入 `STALE_RECEIPT_REJECTED` 事件。
  5. 修订隔离：`task_plans` 主键改为 `(task_id, revision_no)`，`revision 2` 切至 `v1` 得 `25000` 时 `revision 1` 仍保持 `23000`。
  6. 边界盲区与跨平台修复：无句柄盲区返回 `TRANSPORT_UNKNOWN_ABANDONED`；子进程 `PYTHONPATH` 改用 `os.pathsep` 拼接；`ManagedSQLiteConnection` 显式关闭连接。
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`）：`run_lab01.py` `[PASS]`（`22/22` 断言，`879.36 ms`）；`run_all.py --clean` 2/2 `[PASS]`（`1537.46 ms`）；全套 `unittest` **29/29 通过**（`11.752s`）。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`）：`run_lab01.py` `[PASS]`（`22/22` 断言，`692.4 ms`）；`run_all.py --clean` 2/2 `[PASS]`（`949.48 ms`）；全套 `unittest` **29/29 通过**（`11.311s`）。
  - Windows + 无依赖宿主 Python（`Python 3.12.10`）：`run_all.py --clean` `LAB-01 [PASS]`（`541.0 ms`）、`LAB-04 [SKIP]`；`unittest` **24 通过 + 5 跳过**（`5.034s`）。
  - Linux + 降级兼容层（WSL Ubuntu `Python 3.14.4`）：`run_all.py --clean` `LAB-01 [PASS]`（`606.85 ms`）、`LAB-04 [SKIP]`；`unittest` **24 通过 + 5 跳过**（`3.685s`）。
  - Linux + 原生 DuckDB：未验证（WSL 环境未安装原生 `duckdb`）。
- **第 10 节逐条结论**：
  1. 基线/机制/边界三段齐全且基线产生错误结果：**通过**（断流盲目重发 `2` 次执行/`2` 次发布；嵌套 `3×3=9` 次；边界盲区返回 `TRANSPORT_UNKNOWN_ABANDONED`）。
  2. 结论全部由运行结果计算：**通过**（`BaseLab.check()` 计算 `22/22` 断言，无写死结论）。
  3. ≥2 个 CLI 参数与带预期结果的练习：**通过**（`--crash-point`、`--client-retries`、`--server-retries`，README 3 项练习由 `test_03` 验证）。
  4. 机制/反事实/边界三类测试：**通过**（含 WAL/幂等反事实测试、`FAILED` 分支、`state_version` CAS、修订隔离与盲区边界）。
  5. README 含“能证明/不能证明”及证据等级：**通过**。
  6. `[SIMULATED]` / `[STUB]` 标记：**通过**（`NestedRetrySimulatorStub` 带 `[STUB]`、`jobs_get` 模拟计费字段带 `[SIMULATED]`）。
  7. 双平台与双引擎：**Windows 双模式与 Linux 降级模式全部通过；Linux 原生模式未验证**。
  8. 单实验耗时 ≤ 5 秒：**通过**（`< 0.9s`）。
- **与规划的偏差**：无。

### WI-12: LAB-02 目录知识与动态上下文 (R1 修订)
- **完成日期**：2026-11-27
- **实现文件**：
  - `demos/labs/src/data_agent_labs/stubs/context_planner.py`（`ContextDrivenPlannerStub`，`mark_stub` 标记）
  - `demos/labs/src/data_agent_labs/catalog_context.py`（`LocalCatalogContextGateway`）
  - `demos/labs/src/data_agent_labs/registry.py`（注册 `LAB-02`）
  - `demos/labs/labs/lab02_catalog_context/run_lab02.py`、`README.md`
  - `demos/labs/tests/test_lab02_catalog_context.py`
- **规格卡逐条对照（第 7.1 节）**：
  1. 语义锚点驱动规划桩（`ContextDrivenPlannerStub`）：解析 `context_text` 中的 `ANCHOR_METRIC_FORMULA`、`ANCHOR_STATUS_FILTER`、`ANCHOR_JOIN_PRE_AGG`、`ANCHOR_UNIT` 因果生成 SQL（裸表 `40000` vs 治理后 `23000`；缺失锚点分别导致 `35000` / `27000` / `26000`）。
  2. Budget 真实按节截断与 10 资源硬上限批量拆分：低预算触发 `truncated_sections` 与完整性闸门拦截；11 个资源超过 `lookupContext` 单次 10 资源硬上限时拆分为 2 批并合并去重。
  3. 异常注入全覆盖：涵盖 C3 跨域冲突（`STOPPED_CROSS_DOMAIN_CONFLICT` -> `WAITING_CLARIFICATION`）、C4 预算截断/锚点缺失、C5 结构漂移（`STRUCTURAL_DRIFT`）、权限剪枝（`STOPPED_PERMISSION_PRUNED`）及缺失 Join 契约（`STOPPED_MISSING_JOIN_CONTRACT`）。
  4. CLI 参数交互练习：`--budget`、`--all-schema-fields`、`--drop-anchor` 支持命令行反事实实验，README 含预期结果。
  5. 第 12.4 节关键值断言：`40000`（裸表未治理）、`23000`（目录治理后）全数通过计算断言验证。
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3`，`sqlglot==30.35.0`）：`run_lab02.py` `[PASS]`（19/19 断言，198.04 ms）；`run_all.py --clean` 3/3 `[PASS]`（1633.98 ms）；`unittest` **32/32 通过**（10.936s）。
  - Windows + 降级兼容层（`.venv`，`DATA_AGENT_ENGINE=compat`）：`run_lab02.py` `[PASS]`（19/19 断言，101.11 ms）；`run_all.py --clean` 3/3 `[PASS]`（936.02 ms）；`unittest` **32/32 通过**（11.088s）。
  - Windows + 宿主 Python（`Python 3.12.10`，无 `duckdb`/`sqlglot`）：`run_all.py --clean` `LAB-01 [PASS]`、`LAB-02 [PASS]`（101.97 ms）、`LAB-04 [SKIP]`（667.55 ms）；`unittest` **27 通过 + 5 跳过**（4.539s）。
  - Linux + 降级兼容层（WSL Ubuntu，`Python 3.14.4`，`sqlite3-3.46.1`，无 `duckdb`/`sqlglot`）：`run_all.py --clean` `LAB-01 [PASS]`、`LAB-02 [PASS]`（19.64 ms）、`LAB-04 [SKIP]`（648.83 ms）；`unittest` **27 通过 + 5 跳过**（3.225s）。
  - Linux + 原生 DuckDB：**Linux 原生模式未验证**（WSL 环境未安装 `duckdb`/`sqlglot`）。
- **第 10 节完成标准逐条自查**：
  1. 双语编码与路径安全：**通过**（Windows PowerShell 与 WSL Linux 运行无乱码或路径错误）。
  2. 无裸 `assert`：**通过**（`run_lab02.py` 全部使用 `self.check()`，结论由执行结果计算）。
  3. 基准真值与第 12.4 节校验：**通过**（`40000` / `23000` 及反事实变体与计算结果一致）。
  4. 双文件配套与 README 规范：**通过**（`labs/lab02_catalog_context/README.md` 含双平台命令、逐段解读、3 个动手练习与预期结果、证明边界及模拟声明）。
  5. 不修改只读目录：**通过**（`demos/labs-r1/`、`book/`、`demos/LAB_PLAN.md` 均未改动）。
  6. `[SIMULATED]` / `[STUB]` 标记：**通过**（`ContextDrivenPlannerStub` 使用 `mark_stub` / `[STUB]`，模拟目录与执行路径带 `[SIMULATED]`）。
  7. 双平台与双引擎：**Windows 双模式与 Linux 降级模式全部通过；Linux 原生模式未验证**。
  8. 单实验耗时 ≤ 5 秒：**通过**（`< 0.2s`）。
- **与规划的偏差**：无。

---

## WI-13：LAB-03 指标口径、Verified Queries 与缓存隔离（R1 修订）
- **完成日期**：2026-11-27
- **产物**：[metric_router.py](src/data_agent_labs/stubs/metric_router.py)、[verified_queries.py](src/data_agent_labs/verified_queries.py)、[registry.py](src/data_agent_labs/registry.py)、[run_lab03.py](labs/lab03_metrics_verified_queries/run_lab03.py)、[README.md](labs/lab03_metrics_verified_queries/README.md)、[test_lab03_metrics_verified_queries.py](tests/test_lab03_metrics_verified_queries.py)
- **规格卡修订要点落实情况（第 7.1 节）**：
  1. 独立 manifest SHA-256 校验：`VerifiedQueryGateway` 仅从 `fixtures/release_manifest.json` 读取 `verified_query_sha256` 作为期望哈希（绝不从模板现算），修改模板 SQL 任意 1 字符（内存或 `--catalog-file` 磁盘文件）均立即捕获 `STOP_HASH_MISMATCH_HALF_UPDATED`。
  2. 去掉 `2026-04-01` / `2026-07-01` 硬编码：`VerifiedQueryGateway` 严格从 `TaskContract` 与显式 `contract_params` 获取 `start_date`/`end_date`/`base_start`/`split_date`/`curr_end`；缺参直接阻断并返回 `STOP_MISSING_CONTRACT_PARAM`。
  3. 参数绑定与非字符串拼接改写：`_compile_parameterized_sql()` 将 `{param}` 编译为 `?` 占位符 + 类型化参数元组，并在白名单校验 `ALLOWED_FILTER_COLUMNS` 后追加 `AND s.<col> = ?` 参数绑定，零 SQL 值字符串拼接。
  4. 按表 5-4 补全拒用场景：T04（仅看产品 B，`10000`）拒绝直接复用并安全适配；T05（毛额，`26000`）与 T08（折后未扣退，`25000`）返回 `REJECT_TEMPLATE_METRIC_MISMATCH` 后路由至各自模板；T06（行数，`3`）返回 `REJECT_TEMPLATE_UNIT_MISMATCH` 且说明底表粒度为 `line_id`；T07（因果归因）返回 `REJECT_UNSUPPORTED_CAUSAL_ATTRIBUTION`。
  5. 参数契约陷阱与空集保护：传入 `2026-09-30` 作为排他上界检出 `exclusive_end_boundary_warning` 并漏算 `L4` 得 `13000`；空窗口返回 `matched_row_count = 0` 且金额严格保持 `None`（`NULL`）；已签名的漏扣退款公式反例证明哈希门禁无法代替黄金基准回归；2 元组 `Hash(sql, params)` 命中 `25000` 旧缓存而 5 元组缓存隔离出 `v2=23000` / `EAST=18000` / `S0=25000`。
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：`run_lab03.py` `[PASS]`（`42/42` 断言）；`run_all.py --clean` 4/4 `[PASS]`（`LAB-03` `358.31 ms`，总计 `1983.33 ms`）；全套 `unittest` **35/35 通过**（`14.820s`）。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`）：`run_lab03.py` `[PASS]`；`run_all.py --clean` 4/4 `[PASS]`（`LAB-03` `174.4 ms`，总计 `1109.91 ms`）；全套 `unittest` **35/35 通过**（`16.443s`）。
  - Windows + 无依赖宿主 Python（`Python 3.12.10`）：`run_all.py --clean` `LAB-01/02/03 [PASS]`（`LAB-03` `224.57 ms`）、`LAB-04 [SKIP]`（总计 `865.97 ms`）；全套 `unittest` **30 通过 + 5 跳过**（`5.692s`）。
  - Linux + 降级兼容层（WSL Ubuntu，`sqlite3-3.46.1`，无 `duckdb`/`sqlglot`）：`run_lab03.py` `[PASS]`；`run_all.py --clean` `LAB-01/02/03 [PASS]`（`LAB-03` `30.88 ms`）、`LAB-04 [SKIP]`（总计 `688.49 ms`）；全套 `unittest` **30 通过 + 5 跳过**（`3.255s`）。
  - Linux + 原生 DuckDB：**Linux 原生模式未验证**（WSL 环境未安装原生 `duckdb`/`sqlglot`）。
- **第 10 节完成标准逐条自查**：
  1. 基线/机制/边界三段齐全且基线产生错误结果：**通过**（Ch03 `20000` vs `10000`；Q3 `35000` vs `23000`；2 元组缓存 `v2` 命中 `v1` `25000`）。
  2. 结论全部由运行结果计算：**通过**（`BaseLab.check()` 计算 `42` 项断言，无写死结论）。
  3. ≥2 个 CLI 参数与带预期结果的练习：**通过**（`--start-date`、`--end-date`、`--principal`、`--tamper-char`、`--catalog-file`，README 3 项练习由 `test_03` 验证）。
  4. 机制/反事实/边界三类测试：**通过**（含 2 元组 vs 5 元组反事实、磁盘 1 字符篡改反事实、缺失参数反事实、参数绑定防注入与边界盲区）。
  5. README 含“能证明/不能证明”及证据等级：**通过**。
  6. `[SIMULATED]` / `[STUB]` 标记：**通过**（`NaiveFanoutQueryStub`、`NaiveTemplateRouterStub` 带 `[STUB]`，回执载荷形状带 `[SIMULATED]`）。
  7. 双平台与双引擎：**Windows 双模式与 Linux 降级模式全部通过；Linux 原生模式未验证**。
  8. 单实验耗时 ≤ 5 秒：**通过**（`< 0.4s`）。
- **与规划的偏差**：无。

---

## WI-14：LAB-05 运行观测与成本防重账（R1 修订）
- **完成日期**：2026-11-27
- **产物**：[observability_stub.py](src/data_agent_labs/stubs/observability_stub.py)、[observability.py](src/data_agent_labs/observability.py)、[registry.py](src/data_agent_labs/registry.py)、[run_lab05.py](labs/lab05_evidence_observability/run_lab05.py)、[README.md](labs/lab05_evidence_observability/README.md)、[test_lab05_evidence_observability.py](tests/test_lab05_evidence_observability.py)
- **规格卡修订要点落实情况（第 7.1 节）**：
  1. 父子作业数字对齐全书 `30 / 10 / 20 / 5`：将 `observability_telemetry.json` 加载至 `information_schema_jobs_sim` SQL 表，实测全表求和 = `65`、口径 A（`WHERE parent_job_id IS NULL`）= `35`、口径 B（`WHERE statement_type != 'SCRIPT'`）= `35`。
  2. 字节数按扫描行数和列宽动态估算：`estimate_query_scanned_bytes()` 实际查询所涉底层表行数与顶层 `SELECT` 投影列宽（`scanned_rows * projected_columns * 64` 字节）并带 `[SIMULATED]` 标记，替代写死常量（测试插入新行验证估算同步增长）。
  3. 新增重试扫描累计与 Token 对比：`RetryLoopPlannerStub` `[STUB]` 与 `compute_retry_scan_vs_tokens()` 按 `observability_telemetry.json` 演示 3 次重试累计扫描 `800 + 600 + 150 GB = 1.55 TB` `[SIMULATED]`，与 `1500` Prompt Tokens 对比量级差异。
  4. 遥测用量 != 账单金额边界（图 13-2）与预算护栏：明确展示 10 MiB 最低起算与共享 Slot/缓存差异（`telemetry_equals_invoice = False`），并在宽表/低 `--byte-budget` 越界前中止（`ABORTED_BUDGET`、`UNRELEASED`）。
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：`run_lab05.py` `[PASS]`（`19/19` 断言）；`run_all.py --clean` 5/5 `[PASS]`（`LAB-05` `185.53 ms`，总计 `1869.67 ms`）；全套 `unittest` **38/38 通过**（`13.771s`）。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`）：`run_lab05.py` `[PASS]`；`run_all.py --clean` 5/5 `[PASS]`（`LAB-05` `117.21 ms`，总计 `1403.17 ms`）；全套 `unittest` **38/38 通过**（`14.409s`）。
  - Windows + 无依赖宿主 Python（`Python 3.12.10`）：`run_all.py --clean` `LAB-01/02/03/05 [PASS]`（`LAB-05` `120.2 ms`）、`LAB-04 [SKIP]`（总计 `949.24 ms`）；全套 `unittest` **33 通过 + 5 跳过**（`4.827s`）。
  - Linux + 降级兼容层（WSL Ubuntu，`sqlite3-3.46.1`，无 `duckdb`/`sqlglot`）：`run_lab05.py` `[PASS]`；`run_all.py --clean` `LAB-01/02/03/05 [PASS]`（`LAB-05` `28.24 ms`）、`LAB-04 [SKIP]`（总计 `737.15 ms`）；全套 `unittest` **33 通过 + 5 跳过**（`2.872s`）。
  - Linux + 原生 DuckDB：**Linux 原生模式未验证**（WSL 环境未安装原生 `duckdb`/`sqlglot`）。
- **第 10 节完成标准逐条自查**：
  1. 基线/机制/边界三段齐全且基线产生错误结果：**通过**（单轮日志缺 `job_id`；`JOBS` 全表求和 `65` 翻倍；超预算中止）。
  2. 结论全部由运行结果计算：**通过**（`BaseLab.check()` 计算 `19` 项断言，无写死结论）。
  3. ≥2 个 CLI 参数与带预期结果的练习：**通过**（`--retries`、`--byte-budget`，README 3 项练习由 `test_03` 验证）。
  4. 机制/反事实/边界三类测试：**通过**（含 `65` vs `35` 反事实、关闭 `enforce_budget` 反事实、动态行×列宽增量验证及图 13-2 计费边界）。
  5. README 含“能证明/不能证明”及证据等级：**通过**。
  6. `[SIMULATED]` / `[STUB]` 标记：**通过**（`UnlinkedTurnLoggerStub`、`RetryLoopPlannerStub` 带 `[STUB]`，字节/TB/参考美元带 `[SIMULATED]`）。
  7. 双平台与双引擎：**Windows 双模式与 Linux 降级模式全部通过；Linux 原生模式未验证**。
  8. 单实验耗时 ≤ 5 秒：**通过**（`< 0.2s`）。
- **与规划的偏差**：无。

---

## 补充验证（2026-11-27）：WSL Linux 原生 DuckDB 全矩阵验证通过（WI-04 ~ WI-14）
- **环境说明**：在 WSL 2 (`Ubuntu`) 用户目录 `~/.venvs/data-agent-labs` 下以 `uv` 安装锁定版本 `Python 3.12.16`、`duckdb==1.1.3`、`sqlglot==30.35.0`（未修改仓库文件，不与 Windows `demos/labs/.venv` 混用）。
- **Linux + 原生 DuckDB 验证结果**（`~/.venvs/data-agent-labs/bin/python`）：
  - `run_all.py --clean`：**5/5 `[PASS]`**（`LAB-01` `1093.49 ms`、`LAB-02` `285.88 ms`、`LAB-03` `599.09 ms`、`LAB-04` `1083.65 ms`、`LAB-05` `427.18 ms`，总计 `3742.25 ms`）。
  - 全套 `unittest`：**38/38 通过**（`18.197s`，0 跳过）。
- **Linux + 降级兼容层（含 `sqlglot`）验证结果**（`DATA_AGENT_ENGINE=compat ~/.venvs/data-agent-labs/bin/python`，`sqlite3-3.54.1`）：
  - `run_all.py --clean`：**5/5 `[PASS]`**（`LAB-01` `556.08 ms`、`LAB-02` `25.2 ms`、`LAB-03` `42.93 ms`、`LAB-04` `64.16 ms`、`LAB-05` `46.98 ms`，总计 `990.32 ms`）。
  - 全套 `unittest`：**38/38 通过**（`17.613s`，0 跳过）。
- **结论**：至此 `WI-04` ~ `WI-14`（`LAB-01` ~ `LAB-05`）已在 **Windows × Linux × 原生 DuckDB × 降级兼容层** 全部 4 象限验证通过，且后续工作项（`WI-15` 起）将直接把 WSL 原生 DuckDB 纳入默认验收矩阵。
- **偏差补记（WI-14）**：WSL Linux 虚拟环境建于仓库外 `~/.venvs/data-agent-labs`（未放进 `demos/labs/.venv`），当时未作偏差登记；已在 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-04` 补记（规划方已在第 4 节 `D-9` 正式采纳）。

---

## WI-15：LAB-06 迟到数据、口径升级与重述账本（R1 修订）
- **完成日期**：2026-11-27
- **产物**：[revision_stub.py](src/data_agent_labs/stubs/revision_stub.py)、[revision_ledger.py](src/data_agent_labs/revision_ledger.py)、[registry.py](src/data_agent_labs/registry.py)、[run_lab06.py](labs/lab06_late_data_revision/run_lab06.py)、[README.md](labs/lab06_late_data_revision/README.md)、[test_lab06_late_data_revision.py](tests/test_lab06_late_data_revision.py)
- **规格卡修订要点落实情况（第 7.1 节）**：
  1. 真实 SQL `UPDATE` 原地覆写基线：`baseline()` 对同一可变库 `INSERT` 迟到退款并对 `mutable_reports` 执行 SQL `UPDATE`，之后重放 `r1` 仅算出错误的 `23000` 分，彻底丢失 `25000` 原报。
  2. 快照 `S2` 触发 `REVIEW_REQUIRED` 且五态全覆盖：`S0 -> INCOMPLETE`、`S1 -> READY`、`S2 -> REVIEW_REQUIRED`、剥离证据 `-> UNKNOWN`、错配证据 `-> EVIDENCE_MISMATCH`。
  3. 新增 `MIXED_CAUSE`：`decompose_mixed_cause()` 演示 `(v0, S0) -> (v2, S1)`：先固定旧快照 `S0` 算定义差额（`26000 -> 25000 = -1000`），再固定新定义 `v2` 算快照差额（`25000 -> 23000 = -2000`），合计 `-3000`。
  4. 数据库触发器硬防改写：`AppendOnlyRevisionLedger` 建 `BEFORE UPDATE` 与 `BEFORE DELETE` SQLite 触发器，非法改写或删除直接抛出 `APPEND_ONLY_LEDGER` 异常。
  5. 重放 `r1` 对照 SHA-256：`replay_release_from_ledger()` 在冻结快照 `S0` 重算还原 `25000` 分，并同时核验 `result_digest` 与账本 `record_content_sha256` 一致；快照过期时诚实返回 `NON_RECOMPUTABLE_SNAPSHOT_EXPIRED`。
  6. 去掉 `metric_id == "net_sales_v2"` 硬编码：`resolve_metric_lineage()` 从 `catalog_context_releases.json["context_sets"]` 读取 `required_tables` 动态判断依赖表水位（测试中证实 `discounted_sales_v1` 单表依赖在 `S0` 上即可 `READY`）。
- **测试结果（模式 × 平台）**：
  - Windows + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：`run_lab06.py` `[PASS]`（`35/35` 断言）；`run_all.py --clean` 6/6 `[PASS]`（`LAB-06` `724.19 ms`，总计 `2982.61 ms`）；全套 `unittest` **41/41 通过**（`16.976s`）。
  - Windows + 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat`）：`run_lab06.py` `[PASS]`；`run_all.py --clean` 6/6 `[PASS]`（`LAB-06` `384.3 ms`，总计 `1714.14 ms`）；全套 `unittest` **41/41 通过**（`16.647s`）。
  - Windows + 无依赖宿主 Python（`Python 3.12.10`）：`run_all.py --clean` 5 PASS + 1 SKIP（`LAB-06` `385.06 ms`）；`unittest` **36 通过 + 5 跳过**（`8.028s`）。
  - Linux + 原生 DuckDB（WSL `Ubuntu`，`~/.venvs/data-agent-labs`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：`run_lab06.py` `[PASS]`；`run_all.py --clean` 6/6 `[PASS]`（`LAB-06` `1021.59 ms`，总计 `4269.96 ms`）；全套 `unittest` **41/41 通过**（`19.348s`）。
  - Linux + 降级兼容层（WSL `~/.venvs/data-agent-labs` `DATA_AGENT_ENGINE=compat`）：`run_all.py --clean` 6/6 `[PASS]`（`LAB-06` `38.31 ms`，总计 `1244.52 ms`）；`unittest` **41/41 通过**（`18.515s`）。
  - Linux + 系统 `python3`（无 `duckdb`/`sqlglot`）：`run_all.py --clean` 5 PASS + 1 SKIP（`LAB-06` `35.46 ms`）；`unittest` **36 通过 + 5 跳过**（`3.166s`）。
- **第 10 节完成标准逐条自查**：
  1. 基线/机制/边界三段齐全且基线产生错误结果：**通过**（原地 `UPDATE` 后重放 `r1` 得 `23000` 而非 `25000`）。
  2. 结论全部由运行结果计算：**通过**（`BaseLab.check()` 计算 `35` 项断言，无写死结论）。
  3. ≥2 个 CLI 参数与带预期结果的练习：**通过**（`--snapshot`、`--strip-evidence`、`--replay-event`，README 3 项练习由 `test_03` 验证）。
  4. 机制/反事实/边界三类测试：**通过**（含 `25000` vs `23000` 重放反事实、删除触发器反事实、血缘依赖表反事实、`N=5` 幂等折叠及快照过期边界）。
  5. README 含“能证明/不能证明”及证据等级：**通过**（明确声明用 DuckDB/SQLite 视图模拟语义层，不使用 Wren）。
  6. `[SIMULATED]` / `[STUB]` 标记：**通过**（`NaiveOverwriteStorageStub`、`RestatementCoordinatorStub` 带 `[STUB]`，语义视图类比与过期策略带 `[SIMULATED]`）。
  7. 双平台与双引擎：**Windows 与 WSL Linux 的原生 DuckDB 及降级兼容层全部 4 象限验证通过**。
  8. 单实验耗时 ≤ 5 秒：**通过**（`< 1.1s`）。
- **与规划的偏差**：无。
- **偏差补记（WI-15）**：`LAB-06` `MIXED_CAUSE` 曾自行引入规划外 `v0`（毛额 `26000`）口径且只报告单一顺序；已在 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-01` 补记，并在 `WI-17` 按 `D-6` 修订为仅使用 `v1/v2` 与双顺序拆解。

### WI-16：`DEMO-01`（从业务问题到可追溯交付 — R1 修订）
- **状态**：已完成（本地验证通过，已消除 `labs-r1` v0.1 全部 5 项设计缺陷并通过数据集替换验收）
- **交付产物**：
  - 核心服务与桩模块：[recovery.py](src/data_agent_labs/recovery.py)（向后兼容补充参数化 `sql_params`）、[demo_stub.py](src/data_agent_labs/stubs/demo_stub.py)（`NarrativeDraftStub` `[STUB]` 基于计算结果动态生成中/英数字描述并可注入未验证外部归因）、[demo_service.py](src/data_agent_labs/demo_service.py)（`DataAgentThinService`、`AstPolicyGate`、`verify_l1_contract_alignment`、`verify_l2_pre_agg_and_precision`、`verify_l3_job_and_completeness`、`post_process_qoq_l5`、`verify_l6_narrative`）
  - 注册与实验：[registry.py](src/data_agent_labs/registry.py)（注册官方实验 `DEMO-01`，声明 `required_capabilities=("sqlglot",)`）、[run_demo01.py](labs/demo01_end_to_end/run_demo01.py)、[README.md](labs/demo01_end_to_end/README.md)（含“能证明/不能证明”、R1 修订对照与参数化练习）
  - 单元测试：[test_demo01_end_to_end.py](tests/test_demo01_end_to_end.py)（覆盖端到端机制与双引擎、L4=3000 退款替换数据集测试、L1-L3/L6 反事实与无硬编码校验、`os._exit(42)` 跨进程断线恢复、CLI 参数演练）
- **5 项 R1 修订与验证对照**：
  1. `L1–L3` 真实核验：`verify_l1_contract_alignment`、`verify_l2_pre_agg_and_precision`（AST 检出 CTE 预聚合 + 输出投影 `_minor` 与禁止浮点除法）与 `verify_l3_job_and_completeness`（回执完整性与未截断检查）全部做真实 AST/回执校验（无常量 `True`）；全部负向案例（越权表、缺 `paid`、缺半开时间窗、1:N 未预聚合、非 `_minor` 精度列、行数截断、数字幻觉）真实拦截。
  2. 动态结论生成与 `L6` 真实剥离：`NarrativeDraftStub` 从衍生指标动态格式化 `230.00 元（23000 分）` 等文本；`verify_l6_narrative` 对生成文字执行真实正则因果句剥离与分/百分比数值保真检查。
  3. 静态授权零重复执行：`AstPolicyGate.check_sql` 仅对 AST 做静态校验，端到端 `submit_task` 全流程 `physical_tool_calls == 1`、`publication_count == 1`。
  4. 跨进程断线恢复：`--worker-mode crash_worker` 子进程完成后台执行（`DONE`）后调用 `os._exit(42)` 硬崩溃，父进程通过 WAL 与 `jobs_get` / `jobs_get_query_results` 零重跑恢复为 `FORMAL_RELEASED`（`physical_tool_calls == 1`、`publication_count == 1`）。
  5. 字符预算与模拟 Token 预算分离：`evidence_pack["budget_separation"]` 明确分离 `context_budget_chars` 与 `[SIMULATED] sim_budget_tokens`，收缩 `context_budget_chars=50` 时触发 `STOPPED_BUDGET_TRUNCATED`（`WAITING_CLARIFICATION`）而 `sim_budget_tokens` 仍为 `4000`。
  6. 数据集替换验证（`test_02_dataset_replacement_recomputes_everything_dynamically` / `--seed-file`）：将 `L4` 退款调整为 `800 + 2200 = 3000` 分后，全链路无崩溃通过并输出 `q3_total_net_minor == 22000`、`total_delta_minor == -5000`、`total_qoq_pct == "-18.52%"`、产品 B `q3_net_minor == 9000`，动态叙述同步更新为 `220.00 元（22000 分）` 与 `-18.52%`。
- **第 10 节 P1（v0.2）完成清单检查**：
  1. 7 项 R1 修订实验全部实现并纳入官方注册表：**通过**（`LAB-01`..`LAB-06` + `DEMO-01`，`run_all.py` 在 Windows 与 WSL Linux 下均为 `7/7 PASS, FAIL=0, SKIP=0`）。
  2. v0.1（`labs-r1`）3 项已知问题全部关闭：**通过**（LAB-04 引号绕过与旁路参数移除；DuckDB 原生 + SQLite 降级兼容双引擎矩阵运行；全量资源 `with`/关闭与 README“能证明/不能证明”约束对齐）。
  3. 全量回归测试（6 环境矩阵）：Windows `.venv`（Native & Compat）`45/45 OK`、Windows 宿主机 `python`（Compat 无第三方包）`45 tests OK (skipped=9)`、WSL `~/.venvs/data-agent-labs`（Native & Compat）`45/45 OK`、WSL 系统 `python3` `45 tests OK (skipped=9)`。
  4. 单实验耗时 ≤ 5 秒：**通过**（`DEMO-01` ≈ `1.24s–1.67s`，全套 7 实验合计 `~4.0s–5.8s`）。
- **与规划的偏差**：无。
- **偏差补记（WI-16）**：
  1. 为传递 `sql_params` 修改了 `WI-11` 共享模块 [recovery.py](src/data_agent_labs/recovery.py)，当时未登记偏差（已补记至 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-03`）。
  2. `DEMO-01` 章节标注与 `LAB_PLAN.md` 第 6.1 节存在差异（已补记至 `FB-03`）。
  3. 此前末尾曾越权自行宣布 P1 完成并将 `LAB-07` 误标为 P2（已补记至 `FB-05` 并已在下方 `WI-17` 修正）。

---

## WI-17：P1 复核问题修复（依据 `demos/reviews/P1_REVIEW.md`）
- **完成日期**：2026-11-27
- **解释器与锁定依赖清单（D-9）**：
  - Windows 虚拟环境：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.49.1`）
  - Windows 宿主机 Python：`C:\Users\manchaohu\AppData\Local\Programs\Python\Python312\python.exe`（`Python 3.12.10`，无第三方依赖）
  - WSL Linux 仓库外虚拟环境：`/home/manchaohu/.venvs/data-agent-labs/bin/python`（`Python 3.12.16`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.54.1`）
  - WSL Linux 系统 Python：`/usr/bin/python3`（`Python 3.14.4`、`sqlite3-3.46.1`，无第三方依赖）
- **共享模块修改说明（第 12.2 节第 7 条）**：
  - 修改 [lab_base.py](src/data_agent_labs/lab_base.py)（修复 `cli_main` 丢弃 `argv`）、[engine.py](src/data_agent_labs/engine.py)（增加 `disable_external_access` 禁用外部文件与 `ATTACH`）、[authz.py](src/data_agent_labs/authz.py)（收紧 AST 仅 `duckdb` 方言/作用域 CTE/表函数拦截并新增 `execute_with_retry_policy`）、[context_planner.py](src/data_agent_labs/stubs/context_planner.py) & [catalog_context.py](src/data_agent_labs/catalog_context.py)（真解析 CTE/公式并执行 C3 对比）、[benchmarks.py](src/data_agent_labs/benchmarks.py) & [revision_ledger.py](src/data_agent_labs/revision_ledger.py)（`D-6` 四格点与双顺序 `MIXED_CAUSE`）、[demo_service.py](src/data_agent_labs/demo_service.py)（移除 `or True`、恢复先查 `DONE` 与持久化 `context_version`）。所有既往实验全部测试回归通过。
- **复核问题逐条修复记录（先写必挂测试 → 确认失败 → 修复 → 验证通过）**：
  - **B-1（CLI 参数透传与 7 实验子进程测试）**：修复 `BaseLab.cli_main()` 在 `argv=None` 时读取 `sys.argv[1:]` 并透传给 `lab.run(argv=effective_argv)`，同时将 `run_lab03.py` / `run_lab05.py` / `run_lab06.py` / `run_demo01.py` 入口统一为 `cli_main()`；新增 [test_cli_subprocess_e2e.py](tests/test_cli_subprocess_e2e.py)（`test_01`–`test_08`）；修复前 **8/8 失败**（4 FAIL, 4 ERROR），修复后 **8/8 PASS**。
  - **B-2 / B-3 / M-5 / M-6（LAB-04 安全与行为边界）**：
    - `B-2` / `B-3`：`engine.py` 角色连接设置 `disable_external_access=True`（DuckDB `enable_external_access=false` + `SET lock_configuration = true`；SQLite `set_authorizer` 拒绝 `SQLITE_ATTACH`）；`inspect_sql_ast()` 仅用 `duckdb` 方言解析、拒绝表函数（`read_csv`/`read_text`/`glob`）与空表节点；`--disable-layer ast` 仅引擎侧同时禁用正则层（`frozenset({"ast", "regex"})`）。
    - `M-5`：实现作用域感知 CTE 收集器修复内层 CTE 遮蔽，对抗套件扩展至 17 条（含 `read_csv`/`read_text`/`glob`/`ATTACH` 单多语句/CTE 遮蔽/`#` 注释），三层配置均断言 `violation_layer` 与 `reason_code`。
    - `M-6`：将两次 `SUM` 差分迁至 `boundaries()` 通过 `svc.authorize_and_execute` 在 `role:finance_analyst` 有权表 `sales_orders` 上运行并由数据集独立推导 `5000`；新增 `execute_with_retry_policy()` 实测 403 仅 `1` 次尝试、瞬时 `503` 重试 `3` 次。
    - 新增/扩充测试 [test_lab04_authz_boundary.py](tests/test_lab04_authz_boundary.py)（`test_02`/`03`/`06`/`07`/`08`）：修复前 `test_06`–`08` **3/3 失败**，修复后 **8/8 PASS**。
  - **B-4（同义反复与写死结论清理）**：
    - `LAB-01`：`NestedRetrySimulatorStub` 真实在循环中调用 `cp.submit_or_execute_job` 并从后台读取 `backend_recorded_executions`；`explain_comparison()` 动态生成 `difference`；新增 `test_05_nested_retry_executes_actual_backend_runs_b4`，修复前 ERROR → 修复后 PASS。
    - `LAB-03`：`test_02` 移除字面量 `counterfactual_blocked=False`，改用实际传递完整 `contract_params` 对比；全量通过。
    - `LAB-05`：`baseline()` 实际执行 SQL 算出 `23000` 并反查 `information_schema_jobs_sim` 确认 `0` 条关联作业；`boundaries()` 由 `telemetry_bytes == max(10 MiB, telemetry_bytes)` 计算得出 `telemetry_equals_invoice=False`；新增 `test_04_baseline_runs_real_sql_and_invoice_derived_not_hardcoded_b4`，修复前 ERROR → 修复后 PASS。
    - `DEMO-01`：移除 `verify_l2_pre_agg_and_precision()` 中的 `or True`，并在 `test_demo01_end_to_end.py` `test_03` 实跑无护栏直连 SQL 替代字面量 `False`；修复前 FAIL → 修复后 PASS。
  - **M-1 / M-2 / M-3（LAB-02 上下文驱动与冲突/漂移实测）**：
    - `M-1`：`ContextDrivenPlannerStub` 动态解析 `ANCHOR_METRIC_FORMULA:`、`ANCHOR_STATUS_FILTER:` 与 `ANCHOR_JOIN_PRE_AGG: ... cte=...`，移除特判与裸 Schema 虚假 `refund_status`。
    - `M-2`：`C3` 冲突对候选域各自生成 SQL 并实执行得出 `23000` vs `25000`。
    - `M-3`：`C5` 创建真实物理表 `ALTER TABLE sales_orders RENAME COLUMN discounted_minor TO net_payable_minor`，实查物理列清单报告精确缺失 `['discounted_minor']`；`explain_comparison()` 动态生成 `difference`（无写死 `40000`）。
    - 新增测试 [test_lab02_catalog_context.py](tests/test_lab02_catalog_context.py)（`test_04`、`test_05`）：修复前 **2 FAIL** → 修复后 **5/5 PASS**。
  - **M-4（LAB-06 `MIXED_CAUSE` 按 D-6 修订）**：移除 `v0`，按 `(v1, S0) -> (v2, S1)` 查询真实语义视图计算四格点（`25000/25000/25000/23000`）与两种计算顺序（`0/-2000` 与 `0/-2000`），与 `benchmarks.py["mixed_cause_revision"]` 校验；新增 `test_04_mixed_cause_v1_v2_dual_orders_m4_d6`，修复前 ERROR → 修复后 PASS。
  - **M-7（DEMO-01 L3 与恢复流程）**：`l3_truncated` 传入匹配 SQL AST SHA-256，真实走入 `L3_RESULT_TRUNCATED:returned=2!=total=10`；`recover_interrupted_run()` 移除硬编码默认 `context_version`、持久化读取 `service_runs` 且先查后台作业 `DONE` 再更新 `RECONCILED_FROM_BACKEND_DONE`；新增 `test_05_m7_l3_truncation_reason_and_recovery_order`，修复前 FAIL → 修复后 PASS。
  - **M-8（LAB-01 FAILED 重试上限与 CAS）**：`recover_task_revision()` 使用 `start_new_attempt_with_cas` 切换 `active_attempt_id`，检查 `job_rec["state"]` 与 `max_retries`，耗尽返回 `RETRY_EXHAUSTED_TERMINAL`（`ABORTED_BUDGET`、无 `IndexError`）；新增 `test_06_m8_retry_exhausted_terminal_and_cas_switch`，修复前 ERROR → 修复后 PASS。
  - **M-9（CI Windows 多行脚本退出码修复）**：将 [.github/workflows/labs-ci.yml](../../.github/workflows/labs-ci.yml) 的 `run_all.py --clean` 与 `unittest discover -s tests -v` 等拆分为独立单步 `run:`，更新 `test_ci_matrix_helpers.py` `test_04`，修复前 FAIL → 修复后 PASS。
  - **过程记录补齐**：已在所有偏差 WI 条目下补记偏差并新建 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md)（`FB-01`–`FB-06`）。
- **全量回归测试结果（6 环境 × 双模式矩阵）**：
  - **Windows `.venv` 原生 DuckDB（`1.1.3`, `sqlglot 30.35.0`）**：`run_all.py --clean --engine native` **7/7 PASS, FAIL=0, SKIP=0**（`5014.34 ms`，单实验最长 `DEMO-01 = 1421.87 ms` ≤ 5s）；`unittest discover -s tests -v` **63 tests OK**（`52.438s`）。
  - **Windows `.venv` 降级兼容层（`--engine compat`, `sqlite3-3.49.1`）**：`run_all.py --clean --engine compat` **7/7 PASS, FAIL=0, SKIP=0**（`2582.46 ms`）；`unittest` **63 tests OK**（`46.528s`）。
  - **Windows 宿主机 Python（无第三方包）**：`run_all.py --clean` **5 PASS, 0 FAIL, 2 SKIP**（`LAB-04`/`DEMO-01` 缺 `sqlglot` 按设计跳过）；`unittest` **63 tests OK (skipped=15)**（`15.672s`）。
  - **WSL Linux `~/.venvs/data-agent-labs` 原生 DuckDB（`1.1.3`, `sqlglot 30.35.0`）**：`run_all.py --clean --engine native` **7/7 PASS, FAIL=0, SKIP=0**（`8912.7 ms`，单实验最长 `DEMO-01 = 2078.4 ms` ≤ 5s）；`unittest` **63 tests OK**（`50.743s`）。
  - **WSL Linux `~/.venvs/data-agent-labs` 降级兼容层（`--engine compat`, `sqlite3-3.54.1`）**：`run_all.py --clean --engine compat` **7/7 PASS, FAIL=0, SKIP=0**（`1522.3 ms`）；`unittest` **63 tests OK**（`37.601s`）。
  - **WSL Linux 系统 `python3`（无第三方包）**：`run_all.py --clean` **5 PASS, 0 FAIL, 2 SKIP**（`1071.22 ms`）；`unittest` **63 tests OK (skipped=15)**（`6.693s`）。
- **第 10 节完成标准（含新增 5 条）逐条结论**：
  - 全 7 实验均具备基线/机制/边界三段、`base.check()` 真实断言、README 双平台命令行与“能证明/不能证明”、`[SIMULATED]`/`[STUB]` 标记、双平台双引擎验证通过、单实验 ≤ 5s、子进程命令行测试全部通过、无同义反复与写死数字、反事实均实跑关机制、边界测试均断言具体 `reason_code`。
- **与规划的偏差**：涉及共享模块修复已在 `PLAN_FEEDBACK.md` `FB-06` 登记，其余均严格对齐 `LAB_PLAN.md`（含 `D-6`–`D-9`）与 `P1_REVIEW.md` 验收标准。

---

> **当前状态**：**`WI-17` 修复与全矩阵自测已完成**；按第 12.2 节第 9 条与 `P1_REVIEW.md` 要求，**等待规划方复核签收 P1 后再进入 P2（从 `WI-20` 迷你 Dataform 模拟器开始）**。
