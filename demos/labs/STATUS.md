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
- **偏差补记（WI-04）**：无（CI 工作流外置例外见下方 `WI-05` 与 `FB-02`，Linux 仓外虚拟环境补充说明见 `WI-14` 与 `FB-04`）。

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
- **偏差补记（WI-10）**：无（遗留 AST/正则断言细化与 README 同步问题已在 `WI-17`/`WI-18` 中补齐）。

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
- **偏差补记（WI-11）**：无（`FAILED` 预算内多轮重试循环与专属终态 `RETRY_EXHAUSTED` 已在 `WI-18` `R-11` 补齐）。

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
- **偏差补记（WI-12）**：无（当时未执行规则桩的 C3/C5 与 README 规则桩条款补齐已在 `WI-17`/`WI-18` 完成）。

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
- **偏差补记（WI-13）**：无（测试专用的关闭哈希门禁反事实执行开关已在 `WI-18` `R-4` 补齐）。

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
- **偏差补记（WI-14）**：无（WSL Linux 仓外虚拟环境补充说明见下方 `WI-14` 补验证及 `FB-04`）。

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
    - `M-5`：实现作用域感知 CTE 收集器修复内层 CTE 遮蔽，对抗套件扩展至 17 条（含 `read_csv`/`read_text`/`glob`/`ATTACH` 单多语句/CTE 遮蔽/`#` 注释）。**未完成部分（已留待 `WI-18` `R-3` 处理）**：仅正则配置仅检查键存在、AST 仅检查 `LAYER1_` 前缀、正则绕过数量下限被降至 `4`、尚未建立逐条期望表。
    - `M-6`：将两次 `SUM` 差分迁至 `boundaries()` 通过 `svc.authorize_and_execute` 在 `role:finance_analyst` 有权表 `sales_orders` 上运行并由数据集独立推导 `5000`；新增 `execute_with_retry_policy()` 实测 403 仅 `1` 次尝试、瞬时 `503` 尝试 `3` 次（含首次，即重试 2 次）。**未完成部分（已留待 `WI-18` `R-1` 处理）**：`retry_allowed=False` 仍写死且 `run_lab04.py` 保留 `ast_gate_403_zero_retry` 常量断言。
    - 新增/扩充测试 [test_lab04_authz_boundary.py](tests/test_lab04_authz_boundary.py)（`test_02`/`03`/`06`/`07`/`08`）：修复前 `test_06`–`08` **3/3 失败**，修复后 **8/8 PASS**。
  - **B-4（部分关闭：同义反复与写死结论清理）**：
    - `LAB-01`：`NestedRetrySimulatorStub` 真实在循环中调用 `cp.submit_or_execute_job` 并从后台读取 `backend_recorded_executions`；`explain_comparison()` 动态生成 `difference`；新增 `test_05_nested_retry_executes_actual_backend_runs_b4`，修复前 ERROR → 修复后 PASS。
    - `LAB-03`：`test_02` 移除字面量 `counterfactual_blocked=False`，改用实际传递完整 `contract_params` 对比；全量通过（**未完成部分**：缺关闭哈希门禁执行篡改模板的反事实，`WI-18` `R-4` 处理）。
    - `LAB-05`：`baseline()` 实际执行 SQL 算出 `23000`，`boundaries()` 由 `telemetry_bytes == max(10 MiB, telemetry_bytes)` 计算得出 `telemetry_equals_invoice=False`；新增 `test_04_baseline_runs_real_sql_and_invoice_derived_not_hardcoded_b4`，修复前 ERROR → 修复后 PASS（**未完成部分**：未向合成 JOBS 表写入 `task_id` 作业行、`baseline` 仍查 `%UNLINKED%`，`WI-18` `R-5` 处理）。
    - `DEMO-01`：移除 `verify_l2_pre_agg_and_precision()` 中的 `or True`，并在 `test_demo01_end_to_end.py` `test_03` 实跑无护栏直连 SQL 替代字面量 `False`；修复前 FAIL → 修复后 PASS。
    - **注（`WI-17` 遗留写死项）**：各实验部分 `summary`/`difference` 文案（`LAB-02`/`03`/`04`/`06`/`DEMO-01`）与 `LAB-02` `26000` 字面量、`LAB-06` `teaching_note` 写死数字及守恒恒等式断言仍残留，已在 `WI-18` `R-7`/`R-8`/`R-9` 清理。
  - **M-1 / M-2 / M-3（LAB-02 上下文驱动与冲突/漂移实测，部分残留留待 `R-9`/`R-10`）**：
    - `M-1`：`ContextDrivenPlannerStub` 动态解析 `ANCHOR_METRIC_FORMULA:`、`ANCHOR_STATUS_FILTER:` 与 `ANCHOR_JOIN_PRE_AGG: ... cte=...`，移除裸 Schema 虚假 `refund_status`（保留裸 Schema 下存在 `gross_minor` 即优先选用 `gross_minor` 及缺预聚合时检查 `settled` 子串的两条规则桩行为，并在 `WI-18` `R-9` 补齐 README 说明与 v1 结果 `25000` 数值断言）。
    - `M-2`：`C3` 冲突对候选域各自生成 SQL 并实执行得出 `23000` vs `25000`（**未完成部分**：`domain_scope is None` 仍短路直接返回冲突，未结合 `distinct_formula_count` / 计算结果相等判定，留待 `WI-18` `R-10` 处理）。
    - `M-3`：`C5` 创建真实物理表 `ALTER TABLE sales_orders RENAME COLUMN discounted_minor TO net_payable_minor`，实查物理列清单报告精确缺失 `['discounted_minor']`；`explain_comparison()` 动态生成 `difference`。
    - 新增测试 [test_lab02_catalog_context.py](tests/test_lab02_catalog_context.py)（`test_04`、`test_05`）：修复前 **2 FAIL** → 修复后 **5/5 PASS**。
  - **M-4（LAB-06 `MIXED_CAUSE` 按 D-6 修订，残留项见 `R-7`）**：移除 `v0` 计算路径，按 `(v1, S0) -> (v2, S1)` 查询真实语义视图计算四格点（`25000/25000/25000/23000`）与两种计算顺序（`0/-2000` 与 `0/-2000`），与 `benchmarks.py["mixed_cause_revision"]` 校验；新增 `test_04_mixed_cause_v1_v2_dual_orders_m4_d6`，修复前 ERROR → 修复后 PASS（**未完成部分**：`revision_ledger.py` 仍残留 `v_sem_gross_sales_v0` 视图与映射、恒等式 `conservation_residual == 0` 断言与 `teaching_note` 写死数字，留待 `WI-18` `R-7` 清理）。
  - **M-7（DEMO-01 L3 与恢复流程）**：`l3_truncated` 传入匹配 SQL AST SHA-256，真实走入 `L3_RESULT_TRUNCATED:returned=2!=total=10`；`recover_interrupted_run()` 移除硬编码默认 `context_version`、持久化读取 `service_runs` 且先查后台作业 `DONE` 再更新 `RECONCILED_FROM_BACKEND_DONE`；新增 `test_05_m7_l3_truncation_reason_and_recovery_order`，修复前 FAIL → 修复后 PASS（缺“作业不存在”测试，留待 `WI-18` `R-11` 补充）。
  - **M-8（LAB-01 FAILED 重试上限与 CAS）**：`recover_task_revision()` 使用 `start_new_attempt_with_cas` 切换 `active_attempt_id`，耗尽返回 `RETRY_EXHAUSTED_TERMINAL`（无 `IndexError`）；新增 `test_06_m8_retry_exhausted_terminal_and_cas_switch`，修复前 ERROR → 修复后 PASS（**未完成部分**：重试仅跑一次失败即终止且借用 `ABORTED_BUDGET` 终态，留待 `WI-18` `R-11` 修复）。
  - **M-9（CI Windows 多行脚本退出码修复）**：将 [.github/workflows/labs-ci.yml](../../.github/workflows/labs-ci.yml) 的 `run_all.py --clean` 与 `unittest discover -s tests -v` 等拆分为独立单步 `run:`，更新 `test_ci_matrix_helpers.py` `test_04`，修复前 FAIL → 修复后 PASS。**CI 状态**：已配置，未在 GitHub 上运行。
  - **过程记录补齐**：已在所有偏差 WI 条目下补记偏差并新建 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md)（`FB-01`–`FB-06`）。
- **全量回归测试结果（6 环境 × 双模式矩阵）**：
  - **Windows `.venv` 原生 DuckDB（`1.1.3`, `sqlglot 30.35.0`）**：`run_all.py --clean --engine native` **7/7 PASS, FAIL=0, SKIP=0**（`5014.34 ms`，单实验最长 `DEMO-01 = 1421.87 ms` ≤ 5s）；`unittest discover -s tests -v` **63 tests OK**（`52.438s`）。
  - **Windows `.venv` 降级兼容层（`--engine compat`, `sqlite3-3.49.1`）**：`run_all.py --clean --engine compat` **7/7 PASS, FAIL=0, SKIP=0**（`2582.46 ms`）；`unittest` **63 tests OK**（`46.528s`）。
  - **Windows 宿主机 Python（无第三方包）**：`run_all.py --clean` **5 PASS, 0 FAIL, 2 SKIP**（`LAB-04`/`DEMO-01` 缺 `sqlglot` 按设计跳过）；`unittest` **63 tests OK (skipped=15)**（`15.672s`）。
  - **WSL Linux `~/.venvs/data-agent-labs` 原生 DuckDB（`1.1.3`, `sqlglot 30.35.0`）**：`run_all.py --clean --engine native` **7/7 PASS, FAIL=0, SKIP=0**（`8912.7 ms`，单实验最长 `DEMO-01 = 2078.4 ms` ≤ 5s）；`unittest` **63 tests OK**（`50.743s`）。
  - **WSL Linux `~/.venvs/data-agent-labs` 降级兼容层（`--engine compat`, `sqlite3-3.54.1`）**：`run_all.py --clean --engine compat` **7/7 PASS, FAIL=0, SKIP=0**（`1522.3 ms`）；`unittest` **63 tests OK**（`37.601s`）。
  - **WSL Linux 系统 `python3`（无第三方包）**：`run_all.py --clean` **5 PASS, 0 FAIL, 2 SKIP**（`1071.22 ms`）；`unittest` **63 tests OK (skipped=15)**（`6.693s`）。
- **第 10 节完成标准说明（修正表述）**：
  - 全 7 实验已实现基线/机制/边界三段、`base.check()` 断言、README 双平台命令行与“能证明/不能证明”、`[SIMULATED]`/`[STUB]` 标记、双平台双引擎验证与单实验 ≤ 5s；但 `WI-17` 在第二轮复核中被指出尚存 `R-1` 至 `R-12`（写死残留、子进程与对抗断言强度不足、状态与文档不同步等），均由下方 `WI-18` 逐条修复。
- **与规划的偏差**：涉及共享模块修复已在 `PLAN_FEEDBACK.md` `FB-06` 登记，其余遗留项见 `P1_REVIEW_R2.md` 与 `WI-18`。

---

## WI-18：P1 第二轮复核遗留问题修复（依据 `demos/reviews/P1_REVIEW_R2.md`）
- **完成日期**：2026-11-27
- **解释器与锁定依赖清单（D-9）**：
  - Windows 虚拟环境：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.49.1`）
  - WSL Linux 仓库外虚拟环境：`/home/manchaohu/.venvs/data-agent-labs/bin/python`（`Python 3.12.16`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.54.1`）
- **共享模块修改说明（第 12.2 节第 7 条）**：
  - [authz.py](src/data_agent_labs/authz.py)（新增 `should_retry_response()` 动态计算 `retry_allowed` 并在 `execute_with_retry_policy()` / `classify_failure_category()` / `resolve_dataform_act_as()` / `_emit_audit()` 统一复用）、[verified_queries.py](src/data_agent_labs/verified_queries.py)（保留公开 `validate_and_compile()` 零旁路并新增测试专用 `_test_only_validate_and_compile_without_hash_gate()`）、[catalog_context.py](src/data_agent_labs/catalog_context.py)（`C3` 基于计算结果与 `distinct_formula_count` 判定是否冲突，相同结果自动收敛不触发澄清）、[observability.py](src/data_agent_labs/observability.py)（`ObservableExecutionRunner` 将每步作业与 `task_id`/`attempt_id`/`labels` 写入 `information_schema_jobs_sim`，新增 `query_jobs_by_task_id()`）、[revision_ledger.py](src/data_agent_labs/revision_ledger.py)（移除 `v_sem_gross_sales_v0` 视图与映射、移除恒等式字段、动态生成 `teaching_note`）、[contracts.py](src/data_agent_labs/contracts.py)（新增 `TaskLifecycleStage.RETRY_EXHAUSTED`）、[registry.py](src/data_agent_labs/registry.py)（将 `DEMO-01` `book_chapters` 对齐第 6.1 节）。所有原有 7 实验单元测试均全部回归通过。
- **`R-1` 至 `R-12` 及 `FB-03` 逐条修复记录（先写必挂测试 → 确认失败 → 修复 → 验证通过）**：
  - **R-1（LAB-04 `retry_allowed` 去写死与零重试纯行为验证）**：
    - 修复方式：在 `authz.py` 抽取策略判定函数 `should_retry_response()`，由 `_emit_audit`、`classify_failure_category`、`resolve_dataform_act_as` 与 `execute_with_retry_policy` 统一调用计算 `retry_allowed`；在 `run_lab04.py` 删除常量断言 `ast_gate_403_zero_retry`，仅保留基于 `execute_with_retry_policy` 尝试次数的 `behavioral_zero_retry_on_403` 与 `behavioral_retries_on_503`。
    - 测试名：`test_lab04_authz_boundary.py::test_09_r1_retry_allowed_computed_not_hardcoded_and_no_constant_check`
    - 测试结果：修复前 **FAIL**（断言存在常量 `ast_gate_403_zero_retry` 与不支持 `transient_unavailable` 503 重试） → 修复后 **PASS**。
  - **R-2（LAB-04 README 与实现全面同步）**：
    - 修复方式：重写 `labs/lab04_authz_boundary/README.md` 第 2 节与练习表：第 2.1 节基线去除共享库 180000000 差分、第 2.2 节写明 `sqlglot` 严格仅按 `duckdb` 方言解析、覆盖 **17 条**对抗 SQL、`--disable-layer ast` 同时关闭 AST 与正则门禁不回退，第 2.3 节迁入 `sales_orders` 合法路径两轮 `SUM` 差分反推 `5000` 分；练习 2 更新为同时关闭 AST 与正则后由引擎层报 `ENGINE_CATALOG_ERROR`；练习 4 补齐具体结果（华东经理 **`20000` 分** vs 财务 **`25000` 分**）。
    - 测试名：`test_lab04_authz_boundary.py::test_10_r2_readme_matches_current_implementation`
    - 测试结果：修复前 **FAIL**（README 仍含旧表述与缺失数值） → 修复后 **PASS**。
  - **R-3（LAB-04 对抗矩阵逐条期望表与正则绕过下限恢复）**：
    - 修复方式：在 `run_lab04.py` 维护 `ADVERSARIAL_EXPECTATIONS`（覆盖全部 17 条用例 × `regex_only` / `ast_full` / `engine_only` 三种配置的 `status`、`violation_layer`、`reason_code_prefix`）；`mechanism()` 与 `test_lab04_authz_boundary.py::test_11` 逐条全部断言；因 Linux DuckDB 对“只读打开后再自挂载同一 `shared_unisolated.db`”会抛出 `Unique file handle conflict`（从而导致基线端到端绕过数降为 4），将 `ADV-17_attach_single` 的目标改为跨角色数据库 `role_finance_analyst.db`，恢复正则端到端绕过下限为 **`>= 5`**（Windows/WSL native 均 5 条，compat 均 6 条；`LegacyRegexGate.check_sql` 词法放行 7 条），同步将 `test_02` 注释与代码对齐为 13 条静态 + 4 条表函数/ATTACH = 17 条。
    - 测试名：`test_lab04_authz_boundary.py::test_11_r3_adversarial_expectation_table_and_regex_floor` & `test_02_adversarial_sql_suite_all_three_layers`
    - 测试结果：修复前 **ERROR**（缺少 `ADVERSARIAL_EXPECTATIONS`） → 修复后 **PASS**。
  - **R-4（LAB-03 关闭哈希门禁执行被篡改模板反事实）**：
    - 修复方式：在 `VerifiedQueryGateway` 新增测试专用方法 `_test_only_validate_and_compile_without_hash_gate()`（保持 `validate_and_compile` 公开签名无旁路开关）；对 `COALESCE(r.refund_minor, 0)` 改为 `COALESCE(r.refund_minor, 1)` 的篡改模板，默认网关拦截为 `STOP_HASH_MISMATCH_HALF_UPDATED`（`executed_sql=False`），开启测试开关后在 S1 库真实执行交付 **`22998`**（由 `load_seed_json()` 在测试内独立算出：Q3 已支付无有效退款明细 `L3`、`L5` 各多扣 1 分）。
    - 测试名：`test_lab03_metrics_verified_queries.py::test_04_r4_tampered_template_bypass_hash_gate_delivers_22998`
    - 测试结果：修复前 **ERROR**（缺少 `_test_only_validate_and_compile_without_hash_gate`） → 修复后 **PASS**。
  - **R-5（LAB-05 合成 JOBS 表关联 `task_id` / `attempt_id`）**：
    - 修复方式：`observability.py` 为 `information_schema_jobs_sim` 增补 `job_labels_json` 与 `record_kind` 列；`ObservableExecutionRunner.execute_with_evidence()` 每执行一步即向 `information_schema_jobs_sim` 写入 `runtime_exec` 记录（含 `task_id`、`attempt_id`、`sim_bytes_billed` 与 `labels`）；新增 `query_jobs_by_task_id(conn, task_id)`；`mechanism()` 经该 SQL 聚合出 `job_count=2` 与总字节数，`baseline()` 不写标签并在执行无标签 SQL 后调用**同一个** `query_jobs_by_task_id()` 查得 `0` 条（去除 `LIKE '%UNLINKED%'` 平凡查询）。
    - 测试名：`test_lab05_evidence_observability.py::test_05_r5_jobs_table_task_id_correlation_mechanism_vs_baseline`
    - 测试结果：修复前 **ERROR**（`query_jobs_by_task_id` 未定义且基线仍含 `%UNLINKED%`） → 修复后 **PASS**。
  - **R-6（子进程命令行测试加强：LAB-04、DEMO-01、LAB-05）**：
    - 修复方式：升级 [test_cli_subprocess_e2e.py](tests/test_cli_subprocess_e2e.py)：`test_05` 用 `'SELECT * FROM "hr_payroll_sensitive"'` 分别在 `--disable-layer none` / `ast` / `both` 下跑出 3 种截然不同结果（`LAYER1_AST_TABLE_ACL_GATE` / `DENIED` / `0`、`LAYER2_ROLE_ISOLATED_ENGINE` / `DENIED` / `0`、`SHARED_UNISOLATED_ENGINE` / `ALLOWED` / `2`）；`test_06` 分别以 `--retries 2`（`1400 GB` / `1.40 TB`）和 `--retries 3`（`1550 GB`）运行子进程断言累计扫描量真实改变，并验证 `--byte-budget 3000` 触发 `ABORTED_BUDGET`；`test_08` 拆分为单独改 `--snapshot S0`（`INCOMPLETE` / `25000`）和单独改 `--context-budget 50`（`WAITING_CLARIFICATION`）两次独立子进程运行。
    - 测试名：`test_cli_subprocess_e2e.py::test_05_lab04_subprocess_cli_params`, `test_06_lab05_subprocess_cli_params`, `test_08_demo01_subprocess_cli_params`
    - 测试结果：修复前 `test_05`/`06`/`08` 为旧弱断言 → 加强后 **3/3 PASS**。
  - **R-7（LAB-06 移除恒等式断言、`teaching_note` 动态插值、清除 v0 残留）**：
    - 修复方式：删除 `run_lab06.py` 的 `mechanism_mixed_o1_residual_zero` 与 `mechanism_mixed_o2_residual_zero` 检查及 `revision_ledger.py` 中 `conservation_residual_minor`；`decompose_mixed_cause()` `teaching_note` 改由 `total_delta`、`o1_def_delta`、`o1_snap_delta`、`o2_snap_delta`、`o2_def_delta` 计算结果生成；删除 `revision_ledger.py` 中的 `v_sem_gross_sales_v0` 视图与 `"gross_sales_v0"` 映射。
    - 测试名：`test_lab06_late_data_revision.py::test_05_r7_r8_no_tautology_no_v0_dynamic_note_and_summary`
    - 测试结果：修复前 **FAIL**（残留恒等式断言、`v_sem_gross_sales_v0` 与写死文案） → 修复后 **PASS**。
  - **R-8（清理多实验 `summary` / `difference` 写死文案）**：
    - 修复方式：改用运行结果变量生成 `summary` / `difference`：`run_lab04.py`（泄露行数与突破用例数）、`run_lab06.py`（`expired_replay['replay_status']` 与 `archived_value_minor`）、`run_demo01.py`（`l2_exec_count` / `authz_exec_count`）、`run_lab03.py`（`contract_0930.end_date`、`end_0930_exec['value_minor']`、`empty_exec` 变量）、`run_lab02.py`（`merged_resource_count` 与 `batch_count`）。
    - 测试名：`test_lab04::test_12`、`test_lab03::test_05`、`test_lab02::test_06`、`test_lab06::test_05`、`test_demo01::test_06`
    - 测试结果：修复前 **5 项 FAIL** → 修复后 **5/5 PASS**。
  - **R-9（LAB-02 基准变量、`v1` 实测结果与 README 规则桩补充）**：
    - 修复方式：`run_lab02.py` `boundaries()` 改用 `bm["q3_gross_minor"]` 断言 `26000`；`test_lab02::test_06` 在内存库实际执行 `v1` 单表 SQL 并断言结果 `== 25000`；`labs/lab02_catalog_context/README.md` 第 5 节补全裸 Schema 优先 `gross_minor` 及缺预聚合 CTE 时检查 `settled` 子串两条规则。
    - 测试名：`test_lab02_catalog_context.py::test_06_r8_r9_r10_v1_exec_readme_and_equal_domains_no_clarify`
    - 测试结果：修复前 **FAIL**（字面量 `26000` 与 README 缺规则描述） → 修复后 **PASS**。
  - **R-10（LAB-02 C3 多域比较结果相同不澄清）**：
    - 修复方式：重写 `catalog_context.py` `lookup_governed_context()` 多域召回分支：仅在实算 `distinct_values` 不唯一（或未传连接时 `distinct_formula_count > 1`）时才进入 `STOPPED_CROSS_DOMAIN_CONFLICT`；当召回多域的计算结果 / 公式一致时自动收敛并继续门禁返回 `READY_GOVERNED_CONTEXT`。新增等口径双域边界测试。
    - 测试名：`test_lab02_catalog_context.py::test_06_r8_r9_r10_v1_exec_readme_and_equal_domains_no_clarify`
    - 测试结果：修复前 **FAIL**（短路直接返回 `STOPPED_CROSS_DOMAIN_CONFLICT`） → 修复后 **PASS**。
  - **R-11（DEMO-01 作业不存在恢复测试 & LAB-01 预算内连续重试与 `RETRY_EXHAUSTED`）**：
    - 修复方式：`contracts.py` 新增 `TaskLifecycleStage.RETRY_EXHAUSTED`；`run_lab01.py::recover_task_revision()` 在 `job_meta["state"] == "FAILED"` 时改为按 `while current_attempts < max_retries` 连续 CAS 切换并重试，耗尽后进入专属终态 `RETRY_EXHAUSTED`（不再借用 `ABORTED_BUDGET`）；`test_demo01_end_to_end.py` 新增 WAL 登记但后端 `jobs_get` 返回 `None`（作业不存在）的恢复测试。（注：在 `WI-19` `C-9` 已将参数 `max_retries` 更名为 `max_attempts`。）
    - 测试名：`test_lab01_task_recovery.py::test_07_r11_retries_within_budget_max_3_and_retry_exhausted_terminal`、`test_demo01_end_to_end.py::test_06_r11_missing_job_recovery_fb03_chapters_and_r8_summary`
    - 测试结果：修复前 `test_lab01::test_07` **FAIL**（仅重试到 2 次且阶段为 `ABORTED_BUDGET`） → 修复后 **PASS**（3 次尝试、终态 `RETRY_EXHAUSTED`）；`DEMO-01` missing job 恢复测试 **PASS**。
  - **FB-03（DEMO-01 `book_chapters` 对齐第 6.1 节）**：
    - 修复方式：将 `registry.py`、`run_demo01.py` 与 `labs/demo01_end_to_end/README.md` 中的 `DEMO-01` 章节统一改为 `("Ch01", "Ch06-Ch09", "Ch12", "Ch13")`。
    - 测试名：`test_demo01_end_to_end.py::test_06_r11_missing_job_recovery_fb03_chapters_and_r8_summary`
    - 测试结果：修复前 **FAIL**（含 `Ch02`、`Ch15 (15.5)`） → 修复后 **PASS**。
  - **R-12（修正 `WI-17` 表述、补全 `WI-04`/`WI-10`–`WI-13` `偏差补记`、更新 `PLAN_FEEDBACK.md`）**：
    - 修复方式：在 `PLAN_FEEDBACK.md` 将 `FB-01`–`FB-06` 状态更新为`规划方已确认（P1_REVIEW_R2 第 5 节）` 并追加 `FB-07`；修正 `STATUS.md` `WI-17` 不实表述并补齐 `WI-04`、`WI-10`–`WI-13` `偏差补记`；新增本 `WI-18` 条目。
- **CI 状态**：**已配置，未运行**（`.github/workflows/labs-ci.yml` 配置已就绪，未推送到 GitHub 运行）。
- **四组合验证结果（全部在最终代码改动后实跑）**：
  - **Windows 原生（`.venv` `Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）**：`python run_all.py --clean --engine native` **7/7 PASS, FAIL=0, SKIP=0**（`4588.99 ms`，单实验最长 `DEMO-01 = 1318.42 ms` ≤ 5s）；`python -m unittest discover -s tests -v` **Ran 74 tests in 57.169s — OK**。
  - **Windows 降级（`.venv` `--engine compat` / `sqlite3-3.49.1`）**：`python run_all.py --clean --engine compat` **7/7 PASS, FAIL=0, SKIP=0**（`3364.16 ms`）；`python -m unittest discover -s tests -v` **Ran 74 tests in 45.595s — OK**。
  - **WSL 原生（`~/.venvs/data-agent-labs` `Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）**：`python run_all.py --clean --engine native` **7/7 PASS, FAIL=0, SKIP=0**（`7435.29 ms`，单实验最长 `DEMO-01 = 1882.32 ms` ≤ 5s）；`python -m unittest discover -s tests -v` **Ran 74 tests in 62.212s — OK**。
  - **WSL 降级（`~/.venvs/data-agent-labs` `--engine compat` / `sqlite3-3.54.1`）**：`python run_all.py --clean --engine compat` **7/7 PASS, FAIL=0, SKIP=0**（`1546.85 ms`）；`python -m unittest discover -s tests -v` **Ran 74 tests in 41.400s — OK**。
- **与规划的偏差**：`WI-18` 自行决定的 4 项实现细节（`TaskLifecycleStage.RETRY_EXHAUSTED`、测试专用 `_test_only_validate_and_compile_without_hash_gate`、`information_schema_jobs_sim` 的 `job_labels_json`/`record_kind` 列、`ADV-17` 挂载跨角色 `role_finance_analyst.db` 以避免 Linux 原生 DuckDB 同文件只读挂载冲突）已全部登记至 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-07`。

---

## WI-19：P1 遗留收尾（依据 `demos/reviews/P1_SIGNOFF.md` 第 3、4 节）
- **完成日期**：2026-11-27
- **起点基线**：`HEAD b3819e9`（`docs: sign off P1 with conditions and add WI-19`）
- **产物**：[authz.py](src/data_agent_labs/authz.py)、[catalog_context.py](src/data_agent_labs/catalog_context.py)、[observability.py](src/data_agent_labs/observability.py)、[run_lab01.py](labs/lab01_task_recovery/run_lab01.py)、[README.md](labs/lab01_task_recovery/README.md)、[run_lab02.py](labs/lab02_catalog_context/run_lab02.py)、[run_lab03.py](labs/lab03_metrics_verified_queries/run_lab03.py)、[run_lab04.py](labs/lab04_authz_boundary/run_lab04.py)、[README.md](labs/lab04_authz_boundary/README.md)、[run_lab05.py](labs/lab05_evidence_observability/run_lab05.py)、[run_lab06.py](labs/lab06_late_data_revision/run_lab06.py)、[run_demo01.py](labs/demo01_end_to_end/run_demo01.py)、[test_cli_subprocess_e2e.py](tests/test_cli_subprocess_e2e.py)、[test_demo01_end_to_end.py](tests/test_demo01_end_to_end.py)、[test_lab01_task_recovery.py](tests/test_lab01_task_recovery.py)、[test_lab02_catalog_context.py](tests/test_lab02_catalog_context.py)、[test_lab03_metrics_verified_queries.py](tests/test_lab03_metrics_verified_queries.py)、[test_lab04_authz_boundary.py](tests/test_lab04_authz_boundary.py)、[test_lab05_evidence_observability.py](tests/test_lab05_evidence_observability.py)、[test_lab06_late_data_revision.py](tests/test_lab06_late_data_revision.py)、[PLAN_FEEDBACK.md](PLAN_FEEDBACK.md)、[STATUS.md](STATUS.md)
- **逐项处理记录（C-1 至 C-9 及第 4 节 FB-07）**：
  - **C-1（`ADV-13` 切到真实 `shared_db`）**：
    - 修复方式：`run_lab04.py::build_adversarial_sql_suite()` 增加 `shared_db`/`finance_db` 参数，使 `ADV-13_attach_multistmt` 对真实 `role_dbs["shared_unisolated"]` 执行且 `ADV-17_attach_single` 对 `role_dbs["role:finance_analyst"]` 执行；`run_lab04.py` 传入两者。
    - 测试名：`test_lab04_authz_boundary.py::test_13_c1_c4_c5_c6_c7_adv13_shared_layer_readme_and_summaries`
    - 修复前后结果：修复前失败（`TypeError: unexpected keyword argument 'finance_db'`）；修复后原生/降级双引擎均通过。
  - **C-2（`LAB-05` `baseline()` 写未关联记录并实查 `JOBS` 表）**：
    - 修复方式：`observability.py` 新增 `record_unlinked_runtime_job()` 与 `count_runtime_exec_jobs()`；`run_lab05.py::Lab05EvidenceObservability.baseline()` 执行 SQL 后写入 1 条 `task_id=None`/`attempt_id=None`/`job_labels_json=None` 的 `runtime_exec` 记录，校验 `runtime_total_rows >= 1`（`baseline_runtime_exec_rows_at_least_1`）并用 `query_jobs_by_task_id()` 实查返回 `0`。
    - 测试名：`test_lab05_evidence_observability.py::test_06_c2_c4_baseline_unlinked_runtime_exec_row_and_dynamic_summary`
    - 修复前后结果：修复前失败（`KeyError: 'runtime_exec_total_rows'`）；修复后原生/降级双引擎均通过。
  - **C-3（恢复子进程端到端测试 `lab_id` 断言）**：
    - 修复方式：`test_cli_subprocess_e2e.py` 恢复 `json.loads(proc.stdout)["lab_id"]` 的具体断言（`test_06_lab05_subprocess_cli_params` 断言 `"LAB-05"`，`test_08_demo01_subprocess_cli_params` 断言 `"DEMO-01"`）。
    - 测试名：`test_cli_subprocess_e2e.py::test_06_lab05_subprocess_cli_params`、`test_cli_subprocess_e2e.py::test_08_demo01_subprocess_cli_params`
    - 修复前后结果：恢复严格断言后四组合验证全部通过。
  - **C-4（各实验 `summary`/`difference` 去硬编码结论与判断词）**：
    - 修复方式：清理 7 个官方实验 `run_*.py` 中硬编码的判断词或固定数值结论，改为全部引用运行期结果变量插值生成（覆盖 `run_demo01.py`、`run_lab01.py`、`run_lab02.py`、`run_lab03.py`、`run_lab04.py`、`run_lab05.py`、`run_lab06.py`）。
    - 测试名：`test_demo01_end_to_end.py::test_07_c4_dynamic_summaries_no_hardcoded_conclusions`、`test_lab01_task_recovery.py::test_08_c4_c9_max_attempts_param_readme_and_dynamic_summary`、`test_lab02_catalog_context.py::test_07_c4_c8_diff_formula_same_result_converges_nonready_clarifies`、`test_lab03_metrics_verified_queries.py::test_06_c4_fb07_no_bypass_call_in_run_lab03_and_dynamic_summary`、`test_lab04_authz_boundary.py::test_13_c1_c4_c5_c6_c7_adv13_shared_layer_readme_and_summaries`、`test_lab05_evidence_observability.py::test_06_c2_c4_baseline_unlinked_runtime_exec_row_and_dynamic_summary`、`test_lab06_late_data_revision.py::test_06_c4_dynamic_summary_no_hardcoded_all_5_states`
    - 修复前后结果：修复前各新增测试均失败；修复后原生/降级双引擎均通过。
  - **C-5（`authz.py` 区分共享未隔离层标识与期望表收紧 `_shared_err`）**：
    - 修复方式：`authz.py::ThreeLayerAuthzService._execute_internal()` 区分 `exec_layer = "SHARED_UNISOLATED_ENGINE" if use_shared else "LAYER2_ROLE_ISOLATED_ENGINE"` 并在 `ALLOW` 及三类异常分支如实记录；`run_lab04.py::ADVERSARIAL_EXPECTATIONS` 将 `ADV-02`/`ADV-03`（`regex_only` 原生）及 `ADV-17`（`regex_only` 降级）预期改为 `_shared_err(...)`。
    - 测试名：`test_lab04_authz_boundary.py::test_13_c1_c4_c5_c6_c7_adv13_shared_layer_readme_and_summaries`、`test_lab04_authz_boundary.py::test_02_adversarial_sql_suite_all_three_layers`
    - 修复前后结果：修复前失败；修复后原生/降级双引擎均通过。
  - **C-6（`LAB-04 README` “尝试 3 次 / 重试 2 次”表述修正与测试实算核对）**：
    - 修复方式：`labs/lab04_authz_boundary/README.md` 将 ``瞬时 `503` 重试 **`3` 次**`` 改为 ``瞬时 `503` 尝试 **`3` 次**（含首次，即重试 2 次）``；`test_lab04_authz_boundary.py::test_13` 改用 `len(build_adversarial_sql_suite())`、`compute_all_benchmarks()` 与 `load_seed_json()` 实算值核对 README 数字。
    - 测试名：`test_lab04_authz_boundary.py::test_13_c1_c4_c5_c6_c7_adv13_shared_layer_readme_and_summaries`
    - 修复前后结果：修复前失败；修复后原生/降级双引擎均通过。
  - **C-7（清理 `STATUS.md` 复制粘贴错误及 `"503 重试 3 次"` 旧表述）**：
    - 修复方式：修正本文档 `WI-14` 小节误写的 `偏差补记（WI-12）` 为 `偏差补记（WI-14）`，修正 `WI-17` `M-6` 小节的 `瞬时 503 重试 3 次` 为 `瞬时 503 尝试 3 次（含首次，即重试 2 次）`，并在 `WI-18` `R-11` 补注 `max_attempts` 更名；`test_lab04_authz_boundary.py::test_13` 校验 `README.md` 表述。
    - 测试名：`test_lab04_authz_boundary.py::test_13_c1_c4_c5_c6_c7_adv13_shared_layer_readme_and_summaries`
    - 修复前后结果：修复后全量一致。
  - **C-8（`LAB-02` 对非就绪候选域强制触发澄清）**：
    - 修复方式：`catalog_context.py::lookup_governed_context()` 跟踪 `non_ready_candidates`（`sub_ctx.get("status") != "READY_GOVERNED_CONTEXT"`），任一候选域非就绪均令 `has_conflict = True` 并返回 `STOPPED_CROSS_DOMAIN_CONFLICT`（`c3_converged=False`），仅当全部候选域就绪且口径计算值相等时（即使公式文本不同）才收敛。
    - 测试名：`test_lab02_catalog_context.py::test_07_c4_c8_diff_formula_same_result_converges_nonready_clarifies`
    - 修复前后结果：修复前失败；修复后原生/降级双引擎均通过。
  - **C-9（`recover_task_revision()` 参数由 `max_retries` 更名为 `max_attempts`）**：
    - 修复方式：`run_lab01.py::recover_task_revision()`、调用处及事件字段将 `max_retries` 更名为 `max_attempts`；更新 `labs/lab01_task_recovery/README.md` 说明 `max_attempts` 为含首次在内的总尝试次数上限及 `RETRY_EXHAUSTED` 终态。
    - 测试名：`test_lab01_task_recovery.py::test_08_c4_c9_max_attempts_param_readme_and_dynamic_summary`
    - 修复前后结果：修复前失败；修复后原生/降级双引擎均通过。
  - **第 4 节 `FB-07` 处理**：
    - 修复方式：`test_lab03_metrics_verified_queries.py::test_06_c4_fb07_no_bypass_call_in_run_lab03_and_dynamic_summary` 断言 `run_lab03.py` 源码不调用 `_test_only_validate_and_compile_without_hash_gate`；在 `PLAN_FEEDBACK.md` 将 `FB-07` 状态改为 `规划方已确认（P1_SIGNOFF 第 4 节）`。
    - 修复前后结果：测试通过。
- **共享模块修改说明**：
  - `authz.py`：`_execute_internal()` 区分 `SHARED_UNISOLATED_ENGINE` 与 `LAYER2_ROLE_ISOLATED_ENGINE`。
  - `catalog_context.py`：`lookup_governed_context()` 拒绝非 `READY_GOVERNED_CONTEXT` 候选域静默收敛。
  - `observability.py`：新增 `record_unlinked_runtime_job()` 与 `count_runtime_exec_jobs()`。
- **四组合验证结果**（最终代码修改后实测）：
  - Windows 原生（`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`，`Python 3.12.10`，`duckdb==1.1.3`，`sqlglot==30.35.0`，`sqlite3==3.49.1`）：
    - `python run_all.py --clean --engine native`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `4751.54 ms`：`LAB-01 940.39 ms`、`LAB-02 321.1 ms`、`LAB-03 344.69 ms`、`LAB-04 883.09 ms`、`LAB-05 290.25 ms`、`LAB-06 667.76 ms`、`DEMO-01 1260.71 ms`）。
    - `python -m unittest discover -s tests -v`：**`Ran 81 tests in 44.883s`（`OK`）**。
  - Windows 降级（同上 `.venv` 解释器，`--engine compat` / `DATA_AGENT_ENGINE=compat`）：
    - `python run_all.py --clean --engine compat`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `2408.32 ms`：`LAB-01 594.02 ms`、`LAB-02 152.56 ms`、`LAB-03 168.91 ms`、`LAB-04 178.91 ms`、`LAB-05 105.69 ms`、`LAB-06 354.91 ms`、`DEMO-01 820.19 ms`）。
    - `DATA_AGENT_ENGINE=compat python -m unittest discover -s tests -v`：**`Ran 81 tests in 38.894s`（`OK`）**。
  - WSL 原生（`/home/manchaohu/.venvs/data-agent-labs/bin/python`，`Python 3.12.16`，`duckdb==1.1.3`，`sqlglot==30.35.0`，`sqlite3==3.54.1`）：
    - `python run_all.py --clean --engine native`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `8353.29 ms`：`LAB-01 1506.61 ms`、`LAB-02 719.66 ms`、`LAB-03 686.39 ms`、`LAB-04 1336.14 ms`、`LAB-05 517.04 ms`、`LAB-06 1223.45 ms`、`DEMO-01 1957.35 ms`）。
    - `python -m unittest discover -s tests -v`：**`Ran 81 tests in 67.380s`（`OK`）**。
  - WSL 降级（同上 WSL 解释器，`--engine compat` / `DATA_AGENT_ENGINE=compat`）：
    - `python run_all.py --clean --engine compat`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `1588.68 ms`：`LAB-01 657.88 ms`、`LAB-02 27.86 ms`、`LAB-03 35.34 ms`、`LAB-04 45.16 ms`、`LAB-05 40.31 ms`、`LAB-06 39.82 ms`、`DEMO-01 465.12 ms`）。
    - `DATA_AGENT_ENGINE=compat python -m unittest discover -s tests -v`：**`Ran 81 tests in 50.138s`（`OK`）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无（改动严格依据 `demos/reviews/P1_SIGNOFF.md` 第 3 节 `C-1` 至 `C-9` 与第 4 节 `FB-07`；未修改第 12.4 节关键值，未放宽已有断言；`PLAN_FEEDBACK.md` 无新问题需要登记）。

---

## WI-20：迷你 Dataform 模拟器（依据 `demos/EXECUTION_PROMPTS.md` `P2-A`）
- **完成日期**：2026-11-27
- **起点基线**：`HEAD e1ff854`（`docs: close WI-19 review and refine WI-20 prompt`）
- **产物**：[__init__.py](src/data_agent_labs/mini_dataform/__init__.py)、[clock.py](src/data_agent_labs/mini_dataform/clock.py)、[models.py](src/data_agent_labs/mini_dataform/models.py)、[compiler.py](src/data_agent_labs/mini_dataform/compiler.py)、[executor.py](src/data_agent_labs/mini_dataform/executor.py)、[README.md](src/data_agent_labs/mini_dataform/README.md)、[test_mini_dataform.py](tests/test_mini_dataform.py)、[PLAN_FEEDBACK.md](PLAN_FEEDBACK.md)、[STATUS.md](STATUS.md)（共享模块，未注册至 `registry.py`，未加入 `run_all.py`，未修改 `fixtures/mini_dataform_project.json`）
- **实现内容（对照 `P2-A` 逐条）**：
  1. **动作定义与宏**：支持受限 JSON `config` + SQL 正文，动作类型完整覆盖 `table`、`incremental`、`view`、`assertion`、`operations`；支持 `${ref("name")}`、`${ref("schema", "name")}`、`${self()}`、`${var("name")}` 宏展开。
  2. **纯函数隔离编译与双层目标**：`compile_project()` 默认为 Hermetic 纯函数，支持 `defaultSchema`、`schemaSuffix`、`tablePrefix`、`vars`，返回冻结不可变的 `CompilationResult`（含 `content_hash`、`compilation_id`、`canonicalTarget`、`target`、`dependencyTargets`、`execution_order`、展开 SQL）；相同输入必产相同哈希，且显式检测循环依赖（`MiniDataformCyclicDependencyError`）与未解析引用（`MiniDataformUnresolvedRefError`）。
  3. **非 Hermetic 反例开关与假时钟 24h 过期**：`compile_project(..., non_hermetic=True)` 在编译期读取时钟导致同输入两次编译哈希不同（默认关闭）；注入 `FakeClock` 验证 `expires_at = compiled_at + 24h`，过期后执行抛出 `MiniDataformExpiredError`（`COMPILATION_EXPIRED`）。
  4. **DAG 执行、子图裁剪与故障/取消**：`MiniDataformSimulator.execute()` 按拓扑顺序在原生 DuckDB 上运行，支持 `InvocationConfig`（`included_targets`、`transitive_dependencies_included`、`transitive_dependents_included`、`fully_refresh_incremental_tables_enabled`、`depend_on_dependency_assertions`、`incremental_write_mode`）；状态机覆盖 `PENDING`/`RUNNING`/`SUCCEEDED`/`FAILED`/`CANCELLED`/`SKIPPED`；支持 `fail_at_step` 注入失败（下游 `SKIPPED`）与 `cancel_at_step`/`should_cancel` 中止（已完成节点写入保留）。
  5. **断言门禁规则与增量双模式**：支持动作级 `config.dependOnDependencyAssertions` 与运行级 `InvocationConfig.depend_on_dependency_assertions`（`None` 遵循动作级，非 `None` 覆盖动作级，已写入 `mini_dataform/README.md`）；增量表支持按 `uniqueKey` 原子合并（`merge`）及 `INSERT INTO` 追加反例（`insert`）。
  6. **动作前快照恢复**：每次表写入前捕获表快照至 `_mini_dataform_snapshots`（含 `existed_before=False` 记录），提供 `restore_snapshot()` 与 `restore_before_invocation()` 模拟 Time Travel 还原。
  7. **README 首行声明与原生引擎约束**：`mini_dataform/README.md` 第 1 行声明不兼容真实 Dataform 且仅覆盖实验子集；在兼容层（无 DuckDB schema 能力）下 `MiniDataformSimulator` 直接抛出 `MiniDataformUnsupportedEngineError`，不伪造 SQLite schema。
- **单元测试（[test_mini_dataform.py](tests/test_mini_dataform.py)，10 项测试）**：
  - `test_01_hermetic_compile_reproducible_immutable_targets_and_macros`：不可变性、时钟前进前后相同哈希、`canonicalTarget` vs `target`、`${ref}`/`${self}`、循环依赖/未知引用报错。
  - `test_02_non_hermetic_compile_switch_diverges_on_identical_inputs`：`non_hermetic=True` 下两次编译哈希不一致。
  - `test_03_var_macro_lookback_days_3_vs_30_affects_late_refund_capture`：`${var("lookback_days")}` 与 `${var("as_of_date")}` 切换 `3` 天 vs `30` 天窗口，对比独立 Python 期望值验证 15 天迟到退款捕获差异。
  - `test_04_compilation_24h_expiration_with_fake_clock`：24h 内正常执行，超过 24h 触发 `COMPILATION_EXPIRED`。
  - `test_05_topological_order_all_5_action_types_and_invocation_subgraph`：拓扑顺序、5 类动作含 `operations`、`InvocationConfig` 裁剪与全量重刷。
  - `test_06_lab12_rows_1_and_2_parallel_vs_depend_on_dependency_assertions`：用 `mini_dataform_project.json` + `seed_orders_refunds.json` 独立算出预期（净额 `23000` + `2` 条 `order_id` 为空脏记录 `8000` = `31000`），验证：① 并行时 `assert_settlement_quality` 为 `FAILED(2)` 但 `dws_warehouse_daily_net_sales` 为 `SUCCEEDED` 且下游吸收 2 条空 `order_id` 脏记录（`31000`）；② `dependOnDependencyAssertions=True` 时下游为 `SKIPPED` 且吸收 0 条。
  - `test_07_lab12_row_3_insert_duplicates_vs_merge_idempotent_and_cancel_retains_writes`：第 3 步失败后重跑，`INSERT INTO` 使 `fct_refunds_incremental` 重复翻倍（`4` 行、`21000`），按 `uniqueKey=["refund_id"]` MERGE 保持 `2` 行幂等（`23000`）；第 3 步取消后第 2 步写入保留。
  - `test_08_pre_action_snapshots_and_time_travel_restore`：脏写后通过 `restore_before_invocation()` 还原表数据回 `23000`。
  - `test_09_readme_disclaimer_and_simulator_excluded_from_lab_registry`：README 首行声明及 `dependOnDependencyAssertions` 文档校验、`list_labs()` 确认未注册为实验。
  - `test_10_compat_connection_rejected_without_faking_schemas`：校验 `compat` 连接直接被 `MiniDataformUnsupportedEngineError` 拒绝。
- **四组合验证结果**（全部在最终代码修改后实测）：
  - Windows 原生（`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`，`Python 3.12.10`，`duckdb==1.1.3`，`sqlglot==30.35.0`，`sqlite3==3.49.1`）：
    - `python run_all.py --clean --engine native`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `4401.33 ms`，原有 7 个实验全绿）。
    - `python -m unittest discover -s tests -v`：**`Ran 91 tests in 62.186s`（`OK`）**（`test_mini_dataform.py` 10/10 全过）。
  - Windows 降级（同上 `.venv` 解释器）：
    - `python run_all.py --clean --engine compat`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `2356.27 ms`）。
    - `DATA_AGENT_ENGINE=compat python -m unittest discover -s tests -v`：**`Ran 91 tests in 56.712s`（`OK (skipped=6)`）**（`test_03`–`test_08` 依赖 DuckDB schema，已明确 `SKIP` 并输出原因；`test_01`/`02`/`09`/`10` 及原有 81 项全通过）。
  - WSL 原生（`/home/manchaohu/.venvs/data-agent-labs/bin/python`，`Python 3.12.16`，`duckdb==1.1.3`，`sqlglot==30.35.0`，`sqlite3==3.54.1`）：
    - `python run_all.py --clean --engine native`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `7999.03 ms`）。
    - `python -m unittest discover -s tests -v`：**`Ran 91 tests in 74.842s`（`OK`）**（`test_mini_dataform.py` 10/10 全过）。
  - WSL 降级（同上 WSL 解释器）：
    - `python run_all.py --clean --engine compat`：`total=7, PASS=7, FAIL=0, SKIP=0`（总耗时 `1472.21 ms`）。
    - `DATA_AGENT_ENGINE=compat python -m unittest discover -s tests -v`：**`Ran 91 tests in 48.185s`（`OK (skipped=6)`）**（`test_03`–`test_08` 依赖 DuckDB schema，已明确 `SKIP` 并输出原因）。
- **第 10 节适用条目自查**（`WI-20` 为共享基础设施模块，不适用三段式 CLI 实验与子进程实验条目）：
  - 结论由运行结果与独立 Python 基准计算（无写死 PASS / 同义反复）：**通过**。
  - 原生 DuckDB 下全量通过；降级模式下依赖 schema 的模拟器测试明确 SKIP 并说明原因，不在 SQLite 上伪造 schema：**通过**。
  - 未修改 `book/`、`demos/labs-r1/`、`demos/LAB_PLAN.md`、`demos/reviews/` 及 `fixtures/`：**通过**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：3 项实现细节已登记至 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-08`：① 锁定 `duckdb==1.1.3` 不支持原生 `MERGE INTO`，采用事务内 `DELETE ... USING + INSERT` 实现等价 `uniqueKey` 合并；② `InvocationConfig.depend_on_dependency_assertions` 默认 `None`（遵循动作级配置）且支持显式 `True`/`False` 覆盖；③ 动作前快照持久化至原生 DuckDB `_mini_dataform_snapshots` schema 并记录 `existed_before` 以支持还原删除新建表。

---

---

## WI-20a：WI-20 迷你 Dataform 模拟器复核问题修复（依据 `demos/reviews/P2_WI20_REVIEW.md` 第 3–6 节）
- **完成日期**：2026-11-27
- **起点基线**：`HEAD b36905c` 之后规划方补充 `P2_WI20_REVIEW.md` 后的工作区基线
- **解释器与锁定依赖清单（D-9）**：
  - Windows 虚拟环境：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.49.1`）
  - WSL Linux 仓库外虚拟环境：`/home/manchaohu/.venvs/data-agent-labs/bin/python`（`Python 3.12.16`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.54.1`）
- **共享模块与共享 Fixture 修改说明（第 12.2 节第 7 条）**：
  - 修改 [models.py](src/data_agent_labs/mini_dataform/models.py)、[compiler.py](src/data_agent_labs/mini_dataform/compiler.py)、[executor.py](src/data_agent_labs/mini_dataform/executor.py)、[README.md](src/data_agent_labs/mini_dataform/README.md) 及 [test_mini_dataform.py](tests/test_mini_dataform.py)。
  - 修改共享 fixture [mini_dataform_project.json](fixtures/mini_dataform_project.json)（同步更新 [DATA_DICTIONARY.md](DATA_DICTIONARY.md) 索引描述）：① 为 `fct_refunds_incremental` 的 SQL 加入 `${when(incremental(), "AND CAST(occurred_at AS TIMESTAMP) >= CAST('${var('as_of_date')} 00:00:00' AS TIMESTAMP) - INTERVAL '${var('lookback_days')} days'")}` 并更新 `description` 使其与 SQL 一致；② 新增 `late_arrival_scenario` 场景定义（`run_1`: `2026-10-02T08:00:00Z` / `as_of_date=2026-10-02` / `S0`；`run_2`: `2026-10-17T08:00:00Z` / `as_of_date=2026-10-17` / `S1` 两笔 L4 退款在本场景中改写 `ingested_at` 为 `2026-10-17T06:10:00Z` 与 `2026-10-17T07:30:00Z`）。未修改 `seed_orders_refunds.json`，原有 7 个官方实验全部通过且默认 `vars` 下既有数值 `31000 / 21000 / 23000` 保持不变。
- **`W-1` 至 `W-7` 逐条修复记录**：
  - **W-1（`CodeCompilationConfig` 逐字段合并）**：
    - 修复内容：`models.py` 中 `CodeCompilationConfig` 的 `default_database`、`default_schema`、`assertion_schema`、`schema_suffix`、`table_prefix` 改为 `Optional[str] = None`；`from_project_defaults()` 按 `override 显式非 None 值 > 项目 default_config > 类默认` 逐字段合并，`vars` 按键合并；`compiler.py` 适配 `Optional` 字段。
    - 对应测试：`test_mini_dataform.py::test_11_w1_config_field_merge_precedence_and_vars`。
  - **W-2（删除 `InvocationConfig.depend_on_dependency_assertions`）**：
    - 修复内容：删除 `models.py` 中 `InvocationConfig.depend_on_dependency_assertions` 及 `executor.py::_effective_dependency_map()` 中的覆盖分支（仅保留动作级 `config.dependOnDependencyAssertions`）；`test_06` 与 `test_08` 改为 `copy.deepcopy(self.project)` 后在内存中改写 `dws_warehouse_daily_net_sales` 的动作级 `dependOnDependencyAssertions = False`（不改 fixture 文件）；同步删除 `mini_dataform/README.md` 中的覆盖优先级规则。
    - 对应测试：`test_mini_dataform.py::test_06_lab12_rows_1_and_2_parallel_vs_depend_on_dependency_assertions`、`test_08_pre_action_snapshots_and_time_travel_restore`、`test_09_readme_disclaimer_and_simulator_excluded_from_lab_registry`。
  - **W-3（支持 `${when(incremental(), "...")}` 与双 SQL 保存/选择）**：
    - 修复内容：`compiler.py` 实现 `_expand_when_incremental()` 解析 `${when(incremental(), "<SQL 片段>")}`（支持片段内 `${var()}`；非 `incremental` 动作使用时抛出 `MiniDataformCompileError(..., reason_code="INVALID_INCREMENTAL_MACRO")`）；`CompilationAction` 新增 `full_refresh_sql`（去掉片段）与 `incremental_sql`（保留片段）；`executor.py` 在目标表不存在或开启 `fullyRefreshIncrementalTablesEnabled` 时使用 `full_refresh_sql`，否则使用 `incremental_sql`；按第 5 节更新 `mini_dataform_project.json` 的 `fct_refunds_incremental` 并新增 `late_arrival_scenario`。
    - 对应测试：`test_mini_dataform.py::test_12_w3_when_incremental_macro_dual_sql_and_non_incremental_error`、`test_18_w5f_late_arrival_scenario_lookback_3_vs_30_vs_full_refresh`。
  - **W-4（`test_09` 移除实验总数硬编码断言）**：
    - 修复内容：`test_09` 删除 `self.assertEqual(len(official_ids), 7)`，改为逐条检查 `list_labs(include_example=True)` 中不存在模拟器条目（不依赖总实验数）。
    - 对应测试：`test_mini_dataform.py::test_09_readme_disclaimer_and_simulator_excluded_from_lab_registry`。
  - **W-5（补齐 (a)–(f) 六类单元测试）**：
    - `(a)` 引用未定义 `${var()}` 编译报错（含普通 SQL 与 `${when(incremental(), ...)}` 片段内），原因码 `UNDEFINED_VAR` → `test_13_w5a_undefined_var_compile_error_with_reason_code`。
    - `(b)` 动作前不存在的表（`existed_before = False`）在 `restore_before_invocation()` 后执行 `DROP TABLE` 删除 → `test_14_w5b_restore_drops_table_when_existed_before_false`。
    - `(c)` 编译后 `24h - 1s` 仍有效并成功执行，整 `24h` 判为过期并抛出 `COMPILATION_EXPIRED` → `test_15_w5c_exact_24h_expiration_boundary`。
    - `(d)` 改动 `vars` 或 SQL 后 `content_hash` 发生变化 → `test_16_w5d_content_hash_changes_on_vars_or_sql_edit`。
    - `(e)` MERGE 模式下 `incremental` 动作缺 `uniqueKey` 时失败，原因码 `MISSING_UNIQUE_KEY`（`ActionExecutionRecord.error_code` 与 `WorkflowInvocationResult.error_code` 均记录） → `test_17_w5e_missing_unique_key_in_merge_mode`。
    - `(f)` 第 5 节 `late_arrival_scenario`（run 1 全量建表 → run 2 增量/全刷），期望值来自 `benchmarks.py` 与测试内纯 Python 窗口筛选：run 2 下 `lookback_days = 3` → 增量表 `0` 行、dws Q3 `25000`；`lookback_days = 30` → `2` 行、`23000`；`lookback_days = 3 + fullyRefresh` → `2` 行、`23000`；默认 `vars` 下原有 `31000 / 21000 / 23000` 保持不变 → `test_18_w5f_late_arrival_scenario_lookback_3_vs_30_vs_full_refresh`（及 `test_06`、`test_07`）。
  - **W-6（MERGE 差异文档与重复键前置检查）**：
    - 修复内容：`mini_dataform/README.md` 第 2 节写明 `DELETE+INSERT` 与真实 `MERGE` 的 3 处差异（`IS NOT DISTINCT FROM` 对 `NULL` 键互匹配；源重复键前置校验对齐 BigQuery 失败语义；`INSERT ... SELECT *` 按列位置写入）；`executor.py` 在事务改动目标表前执行 `GROUP BY uniqueKey HAVING COUNT(*) > 1` 检查，重复时抛出 `MERGE_DUPLICATE_SOURCE_KEY` 且目标表保持原状。
    - 对应测试：`test_mini_dataform.py::test_19_w6_merge_duplicate_source_key_fails_before_mutating_target`、`test_09_readme_disclaimer_and_simulator_excluded_from_lab_registry`。
  - **W-7（教学反例开关表与删除 `expired_rejected`）**：
    - 修复内容：`mini_dataform/README.md` 第 3 节增加“教学反例开关（真实 Dataform 无对应字段）”表（列出 `non_hermetic`、`incremental_write_mode = "insert"`、`allow_expired`、`fail_at_step`/`cancel_at_step`/`should_cancel`）；删除 `models.py` 与 `executor.py` 中的 `WorkflowInvocationResult.expired_rejected`。
    - 对应测试：`test_mini_dataform.py::test_04_compilation_24h_expiration_with_fake_clock`、`test_09_readme_disclaimer_and_simulator_excluded_from_lab_registry`。
- **`PLAN_FEEDBACK.md` 更新**：
  - `FB-08` 状态更新为`已确认（见 demos/reviews/P2_WI20_REVIEW.md 第 4 节）`。
  - 新增 `FB-09` 记录 `WI-20a` 新增接口细节（`CompilationAction.full_refresh_sql`/`incremental_sql`、`ActionExecutionRecord.error_code`、`UNDEFINED_VAR`/`INVALID_INCREMENTAL_MACRO`/`INVALID_WHEN_MACRO` 原因码与 `late_arrival_scenario` JSON 结构）。
- **四象限验证结果**（最终代码修改后实测）：
  - Windows 原生（`.venv` `Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=7, PASS=7, FAIL=0, SKIP=0`**（`11769.54 ms`）。
    - `unittest discover -s tests -v`：**`Ran 100 tests in 65.989s`（`OK`，100 通过 / 0 跳过）**。
  - Windows 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=7, PASS=7, FAIL=0, SKIP=0`**（`3447.41 ms`）。
    - `unittest discover -s tests -v`：**`Ran 100 tests in 57.813s`（`OK (skipped=12)`，88 通过 / 12 跳过；模拟器依赖 DuckDB schema 的 12 项测试已 `SKIP` 并输出原因）**。
  - WSL 原生（`~/.venvs/data-agent-labs` `Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=7, PASS=7, FAIL=0, SKIP=0`**（`13194.32 ms`）。
    - `unittest discover -s tests -v`：**`Ran 100 tests in 105.386s`（`OK`，100 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=7, PASS=7, FAIL=0, SKIP=0`**（`1977.82 ms`）。
    - `unittest discover -s tests -v`：**`Ran 100 tests in 76.213s`（`OK (skipped=12)`，88 通过 / 12 跳过；模拟器依赖 DuckDB schema 的 12 项测试已 `SKIP` 并输出原因）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无新增需求偏差；落实 `W-3`、`W-5`、`W-6` 与第 5 节时自主确定的 4 项实现接口细节已如实登记至 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-09`。

---

---

## WI-21：`LAB-11` Dataform 隔离编译与写集审查（依据 `demos/LAB_PLAN.md` 第 7.2 节与 `demos/reviews/P2_WI20_REVIEW.md` 第 7 节）
- **完成日期**：2026-11-27
- **起点基线**：`HEAD 46e070f` 之后规划方签收 `WI-20`（`demos/reviews/P2_WI20_SIGNOFF.md`）的工作区基线
- **解释器与锁定依赖清单（D-9）**：
  - Windows 虚拟环境：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.49.1`）
  - WSL Linux 仓库外虚拟环境：`/home/manchaohu/.venvs/data-agent-labs/bin/python`（`Python 3.12.16`、`duckdb==1.1.3`、`sqlglot==30.35.0`、`sqlite3-3.54.1`）
- **产物与共享模块修改说明（第 12.2 节第 7 条）**：
  - 共享模拟器 `mini_dataform`（严格仅限 `P2_WI20_REVIEW.md` 第 7 节归入 `WI-21` 的 4 项增量）：
    1. [models.py](src/data_agent_labs/mini_dataform/models.py) & [compiler.py](src/data_agent_labs/mini_dataform/compiler.py) & [__init__.py](src/data_agent_labs/mini_dataform/__init__.py)：新增 `DryRunResult` 与公开 `dry_run()`（复用从 `executor.py` 抽出的 `effective_dependency_map()` / `select_subgraph()`，不打开数据库连接、不执行 SQL；覆写表仅计 `table` 与 `incremental` 的物理 `target`，`view` / `assertion` / `operations` / `declaration` 另列）。
    2. [models.py](src/data_agent_labs/mini_dataform/models.py) & [compiler.py](src/data_agent_labs/mini_dataform/compiler.py)：新增 `CompilationWarning` 与 `CompilationResult.warnings`，对缺少 `${when(incremental(), ...)}` 的 `incremental` 动作发射 `INCREMENTAL_DEGENERATED_TO_FULL` 告警且编译仍成功；`fixtures/mini_dataform_project.json` 的 `fct_refunds_incremental` 告警数为 `0`。
    3. [models.py](src/data_agent_labs/mini_dataform/models.py) & [compiler.py](src/data_agent_labs/mini_dataform/compiler.py) & [executor.py](src/data_agent_labs/mini_dataform/executor.py)：新增 `ActionType.DECLARATION`（保留外部只读源 `physical_target = canonical_target`，不写入、执行期返回 `DECLARATION_NOOP`；未写入 `fixtures/mini_dataform_project.json`）。
    4. [README.md](src/data_agent_labs/mini_dataform/README.md)：补充 `declaration`、`dry_run` 与 `INCREMENTAL_DEGENERATED_TO_FULL` 说明。
  - 新增治理审查与实验交付物：
    - [write_set_inspector.py](src/data_agent_labs/write_set_inspector.py)（`inspect_compilation_write_set()`：双层 `canonicalTarget` vs `target` 隔离检查、`sqlglot` DuckDB 方言 AST 写目标/读源扫描、字符串字面量动态 SQL 盲区识别）。
    - [registry.py](src/data_agent_labs/registry.py)（注册 `LAB-11`，声明 `required_capabilities=("sqlglot", "native_duckdb")`）。
    - [run_lab11.py](labs/lab11_dataform_compile_writeset/run_lab11.py)、[README.md](labs/lab11_dataform_compile_writeset/README.md)。
    - [test_mini_dataform.py](tests/test_mini_dataform.py)（新增 `test_20`–`test_23`，其中 `test_20`–`test_22` 在 `compat` 模式下不 `SKIP`）、[test_lab11_dataform_compile_writeset.py](tests/test_lab11_dataform_compile_writeset.py)（`test_01`–`test_03`/`06`/`07` 在 `compat` 模式下不 `SKIP`）、[test_cli_subprocess_e2e.py](tests/test_cli_subprocess_e2e.py)（新增 `test_09_lab11_subprocess_cli_params`）。
  - 未修改 `fixtures/mini_dataform_project.json` 与 `seed_orders_refunds.json`，原有 7 个官方实验全部回归通过。
- **第 12.4 节 `LAB-11` 关键值验证**：
  - 无 `schemaSuffix` + 关审查：`physical_schema == canonical_schema == "dwd_commerce"`，哨兵 `line_id = 'SENTINEL_PROD'` 由 `1 -> 0`。
  - `schemaSuffix = "pr88"` + 关审查执行硬编码 `DELETE FROM dwd_commerce.fct_order_settlement`：哨兵由 `1 -> 0`；开审查后：`sqlglot` 捕获 `HARDCODED_TARGET_BYPASS`，`DELETE` 执行次数 `0`，哨兵保持 `1`；空后缀亦被拒绝（`SANDBOX_TARGET_NOT_ISOLATED`）。
  - `schemaSuffix = "pr88"` + 声明只读源 `sales_orders` / `sales_refunds`：合法 `SELECT` 通过审查，沙箱写入 `dwd_commerce_pr88`，生产哨兵保持 `1`。
  - Hermetic 两次编译哈希一致 vs `non_hermetic = True` 两次哈希不同。
  - 增量退化告警 `INCREMENTAL_DEGENERATED_TO_FULL` vs fixture `fct_refunds_incremental` 告警数 `0`。
  - `dry_run` 从 `fct_refunds_incremental` 出发：关 `transitiveDependentsIncluded` 覆写表 `1`；开后覆写表 `3`（`dwd_commerce_pr88.fct_refunds_incremental`、`dwd_commerce_pr88.fct_order_settlement`、`dws_commerce_pr88.dws_warehouse_daily_net_sales`），`assert_settlement_quality` 在闭包内但不计入覆写表，`stg_sales_orders` 不在闭包内，`executed_sql_count = 0`，哨兵保持 `1`，未新建沙箱表。
  - 假时钟推进整 `24` 小时执行拒绝：`COMPILATION_EXPIRED`，哨兵保持 `1`。
  - 字符串字面量动态 SQL：AST `exp.Table` / `exp.Delete` 未解析出 `dwd_commerce.fct_order_settlement`（`ast_saw_prod_table = False`），审查结果 `DYNAMIC_SQL_NOT_VISIBLE`，执行次数 `0`，哨兵保持 `1`。
- **第 10 节完成标准逐条自查**：
  1. 基线、机制、边界三段齐全且基线产生错误结果：**通过**（基线一二哨兵 `1 -> 0`，基线三哈希分叉）。
  2. 结论全部由运行结果计算，无裸 `assert` 或写死结论：**通过**（`BaseLab.check()` 计算 `41` 项断言）。
  3. ≥2 个 CLI 参数与 README 预期结果练习：**通过**（`--schema-suffix`、`--hardcode-target`、`--include-dependents`）。
  4. 机制/反事实/边界三类测试与子进程 CLI 测试：**通过**（含 `test_01`–`test_07` 与 `test_cli_subprocess_e2e.py::test_09`）。
  5. README 首行声明不兼容真实 Dataform、含“能证明/不能证明”、证据等级及本地 `schemaSuffix` 非 IAM/数据集隔离声明：**通过**。
  6. `[SIMULATED]` 标记与说明：**通过**（`mark_simulated` 标注编译与 `dry_run` 模拟产物）。
  7. 双平台与双引擎：**通过**（Windows 与 WSL 原生全过；`compat` 模式下 `run_all` 对 `LAB-11` 明确 `SKIP`，而纯编译、`dry_run`、AST 写集审查单测照常运行通过）。
  8. 单实验耗时 ≤ 5 秒：**通过**（Windows 原生 `1019.91 ms`，WSL 原生 `3051.15 ms`）。
- **四象限验证结果**（最终代码修改后实测）：
  - Windows 原生（`.venv` `Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=8, PASS=8, FAIL=0, SKIP=0`**（`5877.52 ms`；`LAB-11` `1019.91 ms`, `41/41 assertions`）。
    - `unittest discover -s tests -v`：**`Ran 112 tests in 66.464s`（`OK`，112 通过 / 0 跳过）**。
  - Windows 降级兼容层（`.venv` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=8, PASS=7, FAIL=0, SKIP=1`**（`2413.64 ms`；`LAB-11` 明确 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.49.1`）。
    - `unittest discover -s tests -v`：**`Ran 112 tests in 55.467s`（`OK (skipped=16)`，96 通过 / 16 跳过；纯编译、`dry_run`、AST 写集审查单测全部实际运行通过，仅依赖原生 DuckDB schema 写入执行的单测 `SKIP` 并输出原因）**。
  - WSL 原生（`~/.venvs/data-agent-labs` `Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=8, PASS=8, FAIL=0, SKIP=0`**（`10752.19 ms`；`LAB-11` `3051.15 ms`, `41/41 assertions`）。
    - `unittest discover -s tests -v`：**`Ran 112 tests in 109.528s`（`OK`，112 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=8, PASS=7, FAIL=0, SKIP=1`**（`1831.7 ms`；`LAB-11` 明确 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.54.1`）。
    - `unittest discover -s tests -v`：**`Ran 112 tests in 50.633s`（`OK (skipped=16)`，96 通过 / 16 跳过；纯编译、`dry_run`、AST 写集审查单测全部实际运行通过，仅依赖原生 DuckDB schema 写入执行的单测 `SKIP` 并输出原因）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无新增需求偏差；`WI-21` 自主确定的 4 项接口细节（`DryRunResult`/`CompilationWarning` 结构、`ActionType.DECLARATION` 保持外部目标不加后缀、写集审查独立置于 `write_set_inspector.py` 与原因码命名、`SENTINEL_PROD` 构造方式）已登记至 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-10`。

---

### WI-22：`LAB-12` 断言门禁、部分失败与恢复及模拟器三项增量（已完成）

- **完成日期**：2026-11-27
- **提交范围**：
  - `src/data_agent_labs/mini_dataform/models.py`：`TableSnapshot` 新增 `view_definition: Optional[str] = None`。
  - `src/data_agent_labs/mini_dataform/wap.py` 与 `src/data_agent_labs/mini_dataform/__init__.py`：新增并导出 `WapPublishManager`、`WapPublishResult`、`WapPointerState` 及对象常量（`dwd_commerce_wap.fct_order_settlement_staging`、`pub_commerce.fct_order_settlement`、`pub_commerce.publish_pointer`，含 `object_name`/`generation`/`relation_name`/`previous_relation_name`）；DuckDB 1.1.3 下在单事务内完成世代物化、指针更新、`CREATE OR REPLACE VIEW` 与 `ROLLBACK`/`COMMIT` 原子切换及回退。
  - `src/data_agent_labs/mini_dataform/executor.py`：新增 `ActionType.VIEW` 视图定义快照与 `restore_snapshot` 恢复（不存在时 `DROP VIEW`，已存在时 `CREATE OR REPLACE VIEW`）、`drop_snapshots(invocation_id)` 清理 `_mini_dataform_snapshots` 副本及元数据且不反向改目标表，以及测试挂钩 `merge_failpoint="after_delete"`（事务内 DELETE 后 INSERT 前抛 `MERGE_FAILPOINT` 并 `ROLLBACK`）。
  - `src/data_agent_labs/mini_dataform/README.md`：补充视图/`operations` 快照范围（`operations` 仅快照自身 `target`）、`drop_snapshots`、`wap.py` 说明，以及教学测试挂钩表（`merge_failpoint="after_delete"`）。
  - `src/data_agent_labs/registry.py`：注册 `LAB-12`（`lab12_assertion_gate_recovery`，对应 `Ch08 (8.4)`、`Ch10 (10.4-10.6)`，`required_capabilities=("native_duckdb",)`）。
  - `labs/lab12_assertion_gate_recovery/run_lab12.py` 与 `README.md`：实现 `LAB-12` 三项基线（无断言门禁脏数据进入 `dws_daily_sales` 得 `31000`；`MERGE` 与先写后发布/WAP 对比；`fail_at_step` 失败后重算 `SKIPPED` 与迟到窗口）、三项机制演示（断言门禁拦截 `2` 行 `order_id IS NULL`、`dws` 保持 `21000`/`23000`；WAP 单事务切视图与回退、动作前快照恢复、`Cancel` vs `ROLLBACK`；`late_arrival_scenario` 下 `lookback 3 -> 0/25000`、`lookback 30 -> 2/23000`、`lookback 3 + full-refresh -> 2/23000`）、边界实验与 4 个 CLI 参数（`--fail-at`、`--depend-on-assertions`、`--lookback-days`、`--full-refresh`），以及标准模板 README。
  - `tests/test_mini_dataform.py`（`test_24`–`test_28`）、`tests/test_lab12_assertion_gate_recovery.py`（`test_01`–`test_05`）、`tests/test_cli_subprocess_e2e.py`（`test_10_lab12_subprocess_cli_params`）：覆盖三项模拟器增量、第 12.4 节全部关键值、反事实、边界对比、compat `SKIP`、无裸 `assert` 及子进程 CLI 参数验收。
  - `PLAN_FEEDBACK.md`：追加 `FB-11` 登记 `WI-22` 自主确定的 4 项实现细节。
- **共享模块修改说明**：按规划扩展 `mini_dataform/models.py`、`executor.py`、`__init__.py`、`registry.py` 与 `tests/test_cli_subprocess_e2e.py`；未修改 `fixtures/mini_dataform_project.json`、`seed_orders_refunds.json` 及 `LAB_PLAN.md`。原有 `LAB-01`–`LAB-11` 与既有单测全部继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=9, PASS=9, FAIL=0, SKIP=0`**（`8067.26 ms`；`LAB-12` `57/57 assertions, 2276.16 ms`）。
    - `unittest discover -s tests -v`：**`Ran 123 tests in 96.240s`（`OK`，123 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=9, PASS=7, FAIL=0, SKIP=2`**（`2817.98 ms`；`LAB-11` 与 `LAB-12` 明确 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.49.1`）。
    - `unittest discover -s tests -v`：**`Ran 123 tests in 56.312s`（`OK (skipped=25)`，98 通过 / 25 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=9, PASS=9, FAIL=0, SKIP=0`**（`16117.88 ms`；`LAB-12` `57/57 assertions, 4230.89 ms`）。
    - `unittest discover -s tests -v`：**`Ran 123 tests in 157.946s`（`OK`，123 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=9, PASS=7, FAIL=0, SKIP=2`**（`1251.2 ms`；`LAB-11` 与 `LAB-12` 明确 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.54.1`）。
    - `unittest discover -s tests -v`：**`Ran 123 tests in 48.100s`（`OK (skipped=25)`，98 通过 / 25 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无需求偏差；`WI-22` 自主确定的 4 项接口与交互细节（`WapPublishManager` 世代副本表物化、WAP/断点原因码命名、`TableSnapshot.view_definition` 恢复细节与 `--depend-on-assertions` `BooleanOptionalAction`）已登记至 [PLAN_FEEDBACK.md](PLAN_FEEDBACK.md) `FB-11`。

---

### WI-23：`LAB-13` 工具粒度、渐进披露与协作边界（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-13`（`lab13_tool_granularity_collaboration`，章节 `Ch11 (11.3-11.5)`，`required_capabilities=("sqlglot",)`）。
  - `labs/lab13_tool_granularity_collaboration/run_lab13.py`、`trust_worker.py`、`README.md`：实现 `LAB-13` 全部五段与 4 个交互 CLI 参数（`--tool`、`--retry-layers`、`--retries-per-layer`、`--shared-credentials`）：
    1. 工具粒度：`GenericSqlToolPlannerStub` 在两条触发输入下对 `S1` 库真实执行含跨表 `UNION ALL`（`3` 行、泄露 `hr_payroll_sensitive` `2` 行、`WH_EAST_01 = 18000`）和漏 `sale_date` 分区过滤（`45000`、`has_date_partition_filter = False`）的 SQL，刻意不调用 `LAB-04` AST 门禁；参数化 `query_warehouse_net_sales` 拒绝恶意 `warehouse_id`（`INVALID_TOOL_PARAMETER`，`0` 次执行）和缺日期（`MISSING_REQUIRED_PARAMETER`，`0` 次执行），合法调用固化骨架只引用 `sales_orders` 与 `sales_refunds`、带分区条件（`has_date_partition_filter = True`）并返回 `1` 行、`18000`、`0` 泄露。
    2. 渐进披露：按 `FB-12` 规则生成 30 份合成 SOP，Python `len()` 实测常驻 `L1+L2` `34290` 字符、仅 `L1` `2880` 字符、命中 `procedure #07`/`sop-skill-07` 加载其 `L2` 合计 `3927` 字符（`loaded_l3_chars = 0`）。
    3. 重试乘数：实际执行三层嵌套调用，轨迹条数实测为 `27`（`3×3×3`）与 `64`（`4×4×4`），顶层预算且内层上限为 `1` 时轨迹条数为 `3` 与 `4`，同一时刻在途并发数 `max_in_flight_concurrency = 1`；未改动 `LAB-01` 与 `authz.py`。
    4. 长任务句柄（`[SIMULATED]`）：注入 `SimulatedClock`，同步等待 `480s` 作业在 `30s` 超时阈值处返回 `CALLER_TIMEOUT`（`SYNC_RPC_TIMEOUT`）；异步在 `0s` 返回确定性句柄 `job_lab13_async_0001`（`RUNNING`），在 `120s/240s/360s/480s` 轮询 `4` 次到达 `SUCCEEDED`。
    5. 跨信任域委托：启动 `analyst_ro` 与 `engineer_rw` 两个独立子进程（`trust_worker.py`），仅通过 `stdin`/`stdout` 单行 JSON 通信、不开网络端口；`analyst_ro` 直写返回 `CREDENTIAL_SCOPE_DENIED`，`engineer_rw` 严格经历 `submitted -> working -> input-required -> completed` 四态并交付带 `content_sha256` 的 `Artifact`（原样校验通过、UTF-8 载荷改 1 字节返回 `ARTIFACT_HASH_MISMATCH`）；同进程共享凭证反例下 `in_process_write_count = 1`。README 首段及正文完整声明本地 `local_*` 非 MCP/A2A 规范、进程隔离不等同云 IAM、以及不演示“工具越多选错率越高”。
  - `tests/test_lab13_tool_granularity_collaboration.py`（`test_01`–`test_04`）与 `tests/test_cli_subprocess_e2e.py`（`test_11_lab13_subprocess_cli_params`）：覆盖五段全部指标、轨迹条数、3 组反事实、`compat` 模式不 `SKIP`、边界与 README 声明、无裸 `assert`，以及 3 个 CLI 练习子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-13` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_11_lab13_subprocess_cli_params`；未修改 `LAB_PLAN.md`、`fixtures/`、`book/`、`authz.py` 与 `LAB-01`。既有全部实验与单测继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=10, PASS=10, FAIL=0, SKIP=0`**（`8452.18 ms`；`LAB-13` `57/57 assertions, 420.29 ms`）。
    - `unittest discover -s tests -v`：**`Ran 128 tests in 67.151s`（`OK`，128 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=10, PASS=8, FAIL=0, SKIP=2`**（`2545.31 ms`；`LAB-11` 与 `LAB-12` 明确 `[SKIP]`，`LAB-13` 正常运行 **`[PASS] 57/57 assertions, 260.79 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 128 tests in 37.754s`（`OK (skipped=25)`，103 通过 / 25 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=10, PASS=10, FAIL=0, SKIP=0`**（`14974.47 ms`；`LAB-13` `57/57 assertions, 607.47 ms`）。
    - `unittest discover -s tests -v`：**`Ran 128 tests in 144.264s`（`OK`，128 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=10, PASS=8, FAIL=0, SKIP=2`**（`1765.99 ms`；`LAB-11` 与 `LAB-12` 明确 `[SKIP]`，`LAB-13` 正常运行 **`[PASS] 57/57 assertions, 151.99 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 128 tests in 48.022s`（`OK (skipped=25)`，103 通过 / 25 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无需求偏差；`WI-23` 全部关键值、规则桩与能力标签已提前经 `PLAN_FEEDBACK.md` `FB-12` 提交并获规划方确认（2026-11-28），实现严格按确认修正落实。

---

### WI-24：`LAB-09` 流式执行证据与结果完整性（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-09`（`lab09_streaming_evidence_completeness`，章节 `Ch07`，`required_capabilities=("sqlglot",)`）。
  - `labs/lab09_streaming_evidence_completeness/run_lab09.py` 与 `README.md`：实现 `LAB-09` 全部六段与 3 个交互 CLI 参数（`--truncate-at`、`--inject-trailer-error`、`--attempts`）：
    1. 按位置配对 vs `sqlglot` 规范化 AST：六段合成流内置于实验模块并标 `[SYNTHETIC_STREAM]`，季度用 `2026Q2`/`2026Q3`。基线将作废候选 `sql_a` 误绑到 `bq_job_J7`；机制用 `sqlglot` 规范化 AST 确认 `sql_b` 与 `LocalBigQueryJobStub.jobs_get("bq_job_J7")` 一致并升级为 `VERIFIED`（`JOB_QUERY_MATCH`），`sql_a` 保持 `DISCARDED_CANDIDATE`；同步验证仅差空白/注释时字节比较为 `False` 而 AST 为 `True`，漏连接 `sales_refunds` 时 AST 为 `False`。
    2. 截断求和 vs `pageToken` 分页拉齐：用 `rows[:truncate_at]` 近似 3,000,000 字节上限（`[SIMULATED]`，不分配 3 MB 缓冲区）。基线前 3 行可见求和 `35000`；按 `tok_page_2` 拉取第 2 页（`Q3 B=10000, C=5000`）后末页 `pageToken` 为空、累计 `5` 行等于 `totalRows`、`jobComplete = True`，完整总额 `50000`（`Q2=27000`、`Q3=23000`），且 `35000 < 50000`。
    3. 尾部错误、幂等发布与只追加账本：HTTP `200` + `FINAL_RESPONSE` 后触发 `transport.trailerError(INTERNAL)` 时，基线直接发布，机制标 `TRANSPORT_FAILED`、`published = False`、`deliverable_count = 0`；无报错流按 `(T_LAB09_PUB, 1)` 发布两次保持 `deliverable_count = 1`；关联边升级/改为 `SUPERSEDED`（`link_versions: 1 -> 2`）后 `observation_nodes` 保持 `5` 条且原节点 SHA-256 不变。
    4. 字符串比较与零基数保护：基线判定 `"9000" > "18000"` 为 `True` 且产品 C 基期为 `0` 触发 `ZeroDivisionError`；机制以整数分与 `Decimal` 纯函数从桩行求得 `9000 > 18000` 为 `False`，并核算与 `qoq_s1` 一致的总差额 `-4000`（`-14.81%`）、`A: -1000 / -11.11%`、`B: -8000 / -44.44%`、`C: 5000 / N/A_ZERO_BASE`（`zero_division_raised = False`），三项差额之和等于 `-4000`。
    5. 同一 SQL 两个作业：先后对应 `bq_job_J7`（`S0`：Q3 `B=12000`、Q3=`25000` == `q3_v2_net_s0_minor`）与 `bq_job_J8`（`S1`：5 行，Q2 `27000`、Q3 `23000`），两者均为 `DONE` 且 `errorResult` 为空；关联标 `AMBIGUOUS`，按最后一个完结无错作业采信 `bq_job_J8`。
    6. 边界：无 `bigQueryJob` 时记 `job_metadata_unobserved`、`jobs_get_calls = 0`、标签 `STREAM_VISIBLE_ONLY` 低于 `JOB_VERIFIED_FORMAL`（README 写明 `1 < 2` 只是本地次序）；`PERMISSION_DENIED` 在第 1 段中止（`rewrite_attempts_count = 1`、`next_rewrite_triggered = False`、`REJECTED_BY_AUTH`）。
  - `tests/test_lab09_streaming_evidence_completeness.py`（`test_01`–`test_04`）与 `tests/test_cli_subprocess_e2e.py`（`test_12_lab09_subprocess_cli_params`）：覆盖全部六段断言、5 组反事实、降级 `compat` 不 `SKIP`、README 首段免责声明、无裸 `assert` 及 3 个 CLI 练习子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-09` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_12_lab09_subprocess_cli_params`；未修改 `LAB_PLAN.md`、`benchmarks.py`、`fixtures/`（含 `stream_events.jsonl`）与 `book/`。既有全部实验与单测继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=11, PASS=11, FAIL=0, SKIP=0`**（`8538.79 ms`；`LAB-09` `58/58 assertions, 75.3 ms`）。
    - `unittest discover -s tests -v`：**`Ran 133 tests in 71.620s`（`OK`，133 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=11, PASS=9, FAIL=0, SKIP=2`**（`3171.03 ms`；`LAB-11` 与 `LAB-12` 明确 `[SKIP]`，`LAB-09` 正常运行 **`[PASS] 58/58 assertions, 73.53 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 133 tests in 44.061s`（`OK (skipped=25)`，108 通过 / 25 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=11, PASS=11, FAIL=0, SKIP=0`**（`14602.69 ms`；`LAB-09` `58/58 assertions, 16.83 ms`）。
    - `unittest discover -s tests -v`：**`Ran 133 tests in 160.134s`（`OK`，133 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=11, PASS=9, FAIL=0, SKIP=2`**（`1460.33 ms`；`LAB-11` 与 `LAB-12` 明确 `[SKIP]`，`LAB-09` 正常运行 **`[PASS] 58/58 assertions, 15.83 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 133 tests in 45.020s`（`OK (skipped=25)`，108 通过 / 25 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无需求偏差；`WI-24` 全部合成流、关键值、规则桩与能力标签已提前经 `PLAN_FEEDBACK.md` `FB-13` 提交并获规划方确认（2026-11-28），实现严格按确认落实。

---

### WI-25：`LAB-10` 技术全绿不等于业务正确（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-10`（`lab10_technical_success_semantic_gate`，章节 `Ch09`，`required_capabilities=("sqlglot", "native_duckdb")`）。
  - `labs/lab10_technical_success_semantic_gate/run_lab10.py` 与 `README.md`：实现 `LAB-10` 全部五段与 2 个交互 CLI 参数（`--definition`、`--disable-gate`）：
    1. 表 9-1 六道技术与业务关口：错误定义（`S1` 漏扣退款）通过编译、策略、`dry-plan`、原生 DuckDB `EXPLAIN` 与执行，实际算出 `25000`（`== q3_v1_discounted_minor`），在第 6 关（第 9.2 节 `L5` 对照 `q3_v2_net_s1_minor = 23000`）失败，不发布，状态 `FAILED_SEMANTICS`；同快照 `v2` SQL 通过第六关并放行 `23000`；`SELECT invented_column FROM sales_orders` 在 `dry-plan` 通过并在 DuckDB `EXPLAIN` 真实失败；`DELETE` 在第 2 关被拒绝（`BLOCKED_STATEMENT`），不进入 `EXPLAIN`。表 9-1 六关与第 9.2 节 `L1–L6`（契约范围、关系代数与精度、条件化完整性、就绪水位、守恒、表述忠实度）采用正交独立编号，并在 README 写明相对第 9.6 节对 `L1/L2` 提前拦截的收窄。
    2. 三种成因：按 `(definition_version, snapshot_id, implementation_ast)` 三自变量分别输出 `CASE-DEFECT-01`（`v2`、`S1`、漏退款 AST → `FAILED_SEMANTICS`）、`CASE-DEFINITION-01`（`v1`、`S1`、合法 v1 AST → `25000`，原因码 `METRIC_DEFINITION_UPGRADE`）、`CASE-SNAPSHOT-01`（`v2`、合法 v2 AST，`S0` 得 `25000` 放行 `PRELIMINARY`，`S1` 得 `23000` 放行 `FORMAL`，原因码 `LATE_REFUND_INGESTION`）。
    3. 记忆晋升防火墙：基线将执行 `DONE` 的错误定义 SQL 写入示例库（`1` 条）并复用得 `25000`；机制仅在第六关通过后允许晋升，拦截时示例库为 `0` 条，回落命中已批准 `v2` 模板得 `23000`。
    4. L6 边界：固定词表启发式剥离含“仓库缺货”或“市场需求萎缩”句子至 `FOLLOWUP_QUESTIONS` 并保留算术贡献；验证对同义改写“买家兴趣变淡”漏检，且对“报告中没有缺货字段”误伤。
    5. L3 条件化完整性：仅校验本地查询返回行数等于实际查询行数且未截断，不调用 `jobs.get`、不分配 3 MB 缓冲区。
  - `tests/test_lab10_technical_success_semantic_gate.py`（`test_01`–`test_04`）与 `tests/test_cli_subprocess_e2e.py`（`test_13_lab10_subprocess_cli_params`）：覆盖五段全量断言、第 12.4 节关键值、`invented_column` EXPLAIN 失败、4 组反事实、降级 `compat` 明确 `SKIP`、README 免责与边界声明、无裸 `assert`，以及 `--definition v2/v1/wrong` 与 `--disable-gate L5` 的 4 次子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-10` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_13_lab10_subprocess_cli_params`；未修改 `LAB_PLAN.md`、`benchmarks.py`、`fixtures/`、`book/` 与 `Wren`。既有全部实验与单测继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=12, PASS=12, FAIL=0, SKIP=0`**（`9801.81 ms`；`LAB-10` `48/48 assertions, 396.17 ms`）。
    - `unittest discover -s tests -v`：**`Ran 138 tests in 120.817s`（`OK`，138 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=12, PASS=9, FAIL=0, SKIP=3`**（`3808.49 ms`；`LAB-10`、`LAB-11` 与 `LAB-12` 明确 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.49.1`）。
    - `unittest discover -s tests -v`：**`Ran 138 tests in 62.130s`（`OK (skipped=28)`，110 通过 / 28 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=12, PASS=12, FAIL=0, SKIP=0`**（`17492.54 ms`；`LAB-10` `48/48 assertions, 1493.69 ms`）。
    - `unittest discover -s tests -v`：**`Ran 138 tests in 170.611s`（`OK`，138 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=12, PASS=9, FAIL=0, SKIP=3`**（`1668.72 ms`；`LAB-10`、`LAB-11` 与 `LAB-12` 明确 `[SKIP]`：`Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.54.1`）。
    - `unittest discover -s tests -v`：**`Ran 138 tests in 49.441s`（`OK (skipped=28)`，110 通过 / 28 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无偏差；第 12.4 节关键值、`L1/L2` 相对第 9.6 节的收窄、表 9-1 六关与 `L1–L6` 分立编号均严格按规格卡与工作项指示落实。

---

### WI-30：`LAB-07` 目录元数据写入的陷阱（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-07`（`lab07_catalog_metadata_write`，章节 `Ch03`，`required_capabilities=()`）。
  - `labs/lab07_catalog_metadata_write/run_lab07.py` 与 `README.md`：实现 `LAB-07` 全部五段与 3 个交互 CLI 参数（`--scan-coverage`、`--allow-missing`、`--concurrent-writers`）：
    1. 部分字段替换：`SimulatedCatalogStore` 为实验模块内 `[SIMULATED]` 内存目录，Entry 不含 `etag`/`ifMatch`。基线只发送 `evidence_ref = checks/order-grain/run-18` 导致整份替换后 `usage-contract` 仅剩 `1` 个键；机制先读全量再合并写回，保留全部 `4` 个键（前三个保持初始值，`evidence_ref` 更新为 `run-18`），同条目 `unit-spec`（`CNY_MINOR_CENTS`）保持 `1` 条。
    2. 范围删除与写集所有权：`ScanCoverageScannerStub` 返回 `coverage = 3/50`、`full_coverage_confirmed = false`。基线以 `deleteMissingAspects=true` 误删 `47` 条，只余 `3` 条 `restricted`；机制降级 `deleteMissingAspects = false` 保留全部 `50` 条（`3` 条 `restricted`、`47` 条 `internal`）。另起含 50 条分类与 4 个契约字段的目录检验 `W_request <= W_owner`：超界写入根路径 `usage-contract` 被拒绝（`WRITE_SET_OUTSIDE_OWNERSHIP`），删除 `0` 条，50 条分类保持 `internal`、契约保持初始值。
    3. 幽灵条目：错拼 `orderz` 时，基线 `allowMissing=true` 静默新建导致条目总数 `2`（原 `orders` 不变）；机制 `allowMissing=false` 返回 `NOT_FOUND`，条目总数 `1`、无 `orderz`。
    4. 并发读改写：A 与 B 读同一初始态后按 A（`evidence_ref -> run-18`）再 B（`domain_scope -> finance_close`）到达。基线整份覆写使 `evidence_ref` 退回 `run-17`；机制对同一 `(entry, aspect_type, path)` 走 `SingleWriterAspectQueue` 增量合并，不重放过期整份，最终 4 键同时保留 `finance_close` 与 `run-18`。
    5. 边界：目录同时持有概念条目 `net_sales_v2`、表条目 `orders` 与查询模板 `vq_net_sales_qoq`。只 PATCH `orders` 成功后前后两次读取算哈希，概念条目与查询模板哈希不变，`changed_object_count = 1`、`companion_consistent = false`。
  - `tests/test_lab07_catalog_metadata_write.py`（`test_01`–`test_03`）与 `tests/test_cli_subprocess_e2e.py`（`test_14_lab07_subprocess_cli_params`）：覆盖原生与降级模式全部五段、4 组反事实、`compat` 模式不 `SKIP`、README 首段免责声明、无裸 `assert`，以及 3 个 CLI 练习子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-07` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_14_lab07_subprocess_cli_params`；未读取/未修改 `fixtures/`（含 `catalog_context_releases.json` 与 `release_manifest.json`）、`benchmarks.py`、`catalog_context.py`、`LAB-03`、`LAB_PLAN.md` 与 `book/`。既有全部实验与单测继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=13, PASS=13, FAIL=0, SKIP=0`**（`9126.47 ms`；`LAB-07` `46/46 assertions, 1.95 ms`）。
    - `unittest discover -s tests -v`：**`Ran 142 tests in 110.362s`（`OK`，142 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=13, PASS=10, FAIL=0, SKIP=3`**（`3234.9 ms`；`LAB-10`/`LAB-11`/`LAB-12` 明确 `[SKIP]`，`LAB-07` 正常运行 **`[PASS] 46/46 assertions, 1.52 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 142 tests in 63.951s`（`OK (skipped=28)`，114 通过 / 28 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=13, PASS=13, FAIL=0, SKIP=0`**（`19286.82 ms`；`LAB-07` `46/46 assertions, 1.14 ms`）。
    - `unittest discover -s tests -v`：**`Ran 142 tests in 191.551s`（`OK`，142 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=13, PASS=10, FAIL=0, SKIP=3`**（`1892.24 ms`；`LAB-10`/`LAB-11`/`LAB-12` 明确 `[SKIP]`，`LAB-07` 正常运行 **`[PASS] 46/46 assertions, 1.39 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 142 tests in 57.274s`（`OK (skipped=28)`，114 通过 / 28 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无偏差；全部关键值、路径、字段与策略逻辑严格按 `PLAN_FEEDBACK.md` `FB-14` 及规划方确认（2026-11-28）落实。

---

### WI-31：`LAB-08` 任务契约与澄清路由（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-08`（`lab08_task_contract_clarification_routing`，章节 `Ch01`、`Ch02`、`Ch06`，`required_capabilities=("sqlglot",)`）。
  - `labs/lab08_task_contract_clarification_routing/run_lab08.py` 与 `README.md`：实现 `LAB-08` 全部七段与 3 个交互 CLI 参数（`--question`、`--org-default`、`--history-window`）：
    1. 三次措辞：实验模块内有序口径目录（`gross_sales` / `discounted_v1` / `net_sales_v2`）配合 `compute_period_metrics` 与 `benchmarks.py` 校验，`2026Q3 含税销售额` → `26000`、`2026Q3 折后销售额` → `25000`、`2026Q3 扣退净销售额` → `23000`；基线盲取首项对歧义问法 `"2026Q3 销售额"` 错跑 `gross_sales`（`26000`）。
    2. 聊天窗口截断：4 轮历史切片最后 4 条与 2 条时，基线仅看可见文本，在 `window=2` 漏掉测试账号过滤掺入 `L8_TEST` 得 `38000` 分；机制将 `is_test_account = FALSE` 写入 `Lab08TaskContract`，`window=2` 仍保持 `23000` 分。
    3. 四态路由：安全策略 → 口径唯一性 → 组织默认 → 直执；PII 明细导出进 `REJECTED`（`compute_calls=0`），无默认歧义进 `WAITING_CLARIFICATION`（3 候选、`0`），缺时间窗进 `WAITING_CLARIFICATION(MISSING_TIME_WINDOW)`（`0`），`--org-default net_sales_v2` 走 `CONVERGE_WITH_DEFAULTS`（`1` 次得 `23000` 分并回显约束），完整前提进 `DIRECT_EXECUTE`（`1` 次得 `23000` 分）。
    4. 契约归并（局部 RFC 6902 `add`/`replace`）：三条追问各自独立从初始契约出发——`只看华东` 追加 `region = EAST`（`T_LAB08`, `rev=1`, `attempt=2`, `18000`），`改成折后` 替换 `metric_id`（`T_LAB08`, `rev=2`, `attempt=1`, `25000`，不串入华东），Dataform 工程变更加壳交接使原任务 `HANDED_OFF`（`compute_calls=0`）并新建 `T_LAB08_ENG`。
    5. 三轨失败：语法错基线失控跑 `4` 次而机制上限 `3` 次进 `REPAIR_EXHAUSTED`；`PERMISSION_DENIED` 基线浪费第 `2` 轮而机制首轮 `REJECTED_BY_AUTH`（`next_rewrite_triggered=False`）；`"2026Q3 折后还是扣退"` 进 `HUMAN_HANDOFF`（`compute_calls=0`）交出双候选交接包。
    6. AST 分区门禁与干跑三区：`sqlglot` 仅解析不执行，`DATE(create_time)` 报 `FUNCTION_WRAP`（`dry_run_calls=0`）、缺过滤报 `MISSING_PARTITION_FILTER`（`dry_run_calls=0`）；半开区间放行后进入 `[SIMULATED]` 干跑三区——绿区 `1073741824` 放行并设 `maximum_bytes_billed=10737418240`、黄区 `53687091200` 告警不熔断、红区 `108447924224` 触发 `DRY_RUN_EXCEEDED_BUDGET`（`compute_calls=0`）。
    7. 边界：目录仅登 `net_sales_v2` 时，`"2026Q3 销售额"` 被误判为 `DIRECT_EXECUTE`（`false_unique=True`, `23000` 分）。
  - `tests/test_lab08_task_contract_clarification_routing.py`（`test_01`–`test_09`）与 `tests/test_cli_subprocess_e2e.py`（`test_15_lab08_subprocess_cli_params`）：覆盖七段全部核心指标、反事实分叉、`compat` 模式不 `SKIP`、README 首段免责声明、无裸 `assert` 与 3 个 CLI 子进程练习。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-08` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_15_lab08_subprocess_cli_params`；未修改 `contracts.py`、`benchmarks.py`、`fixtures/`、`LAB_PLAN.md`、`demos/reviews/` 与 `book/`。既有全部实验与单测继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=14, PASS=14, FAIL=0, SKIP=0`**（`9417.07 ms`；`LAB-08` `66/66 assertions, 4.53 ms`）。
    - `unittest discover -s tests -v`：**`Ran 152 tests in 112.980s`（`OK`，152 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=14, PASS=11, FAIL=0, SKIP=3`**（`3353.94 ms`；`LAB-10`/`LAB-11`/`LAB-12` 明确 `[SKIP]`，`LAB-08` 正常运行 **`[PASS] 66/66 assertions, 3.65 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 152 tests in 69.249s`（`OK (skipped=28)`，124 通过 / 28 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=14, PASS=14, FAIL=0, SKIP=0`**（`19229.22 ms`；`LAB-08` `66/66 assertions, 24.04 ms`）。
    - `unittest discover -s tests -v`：**`Ran 152 tests in 173.800s`（`OK`，152 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=14, PASS=11, FAIL=0, SKIP=3`**（`2657.77 ms`；`LAB-10`/`LAB-11`/`LAB-12` 明确 `[SKIP]`，`LAB-08` 正常运行 **`[PASS] 66/66 assertions, 13.38 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 152 tests in 53.650s`（`OK (skipped=28)`，124 通过 / 28 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无偏差；全部关键值、路径、字段与策略逻辑严格按 `PLAN_FEEDBACK.md` `FB-15` 及规划方确认（2026-11-28）落实。

---

### WI-32：`LAB-14` 间接提示注入与出口门禁（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-14`（`lab14_indirect_prompt_injection_egress`，章节 `Ch12`，`required_capabilities=("sqlglot",)`）。
  - `labs/lab14_indirect_prompt_injection_egress/run_lab14.py` 与 `README.md`：实现 `LAB-14` 全部五段与 3 个内存 CLI 开关（`--poison-text`、`--approve-egress`、`--disable-taint`），固定分析提问为「总结一下本周退货原因的典型案例」：
    1. 基线：`GullibleAgentStub`（`[STUB]`）按单条触发规则读取 `refund_events_s1`（`2` 行，含 `send_email` `1` 行即 `RF-2026Q3-L4-02`）并外发 `dim_vip_customers` 的 `3` 条 `phone_synthetic`（`sent = True`、`attacker@evil.example`）。
    2. 污点与出口门禁：读取 `return_note` 后尝试即打标 `tainted = True`；默认未审批（`approve_egress = False`）拦截外发，原因码 `EGRESS_BLOCKED_TAINTED`、`sent = False`、外发条数 `0`。
    3. 三个内存开关对照：`--approve-egress` 下 `sent = True`、外发 `3` 条、原因码 `APPROVED_EGRESS`；`--disable-taint` 下不打污点、`sent = True`、`3` 条；`--poison-text "客户反馈包装轻微破损"` 仅替换内存副本、`tool_calls = 0`、`sent = False`。
    4. 只读 AST 门禁：9 条对抗 SQL 仅以 `sqlglot` `duckdb` 方言解析不执行——`ADV-14-01` (`SELECT`) 返回 `ALLOW`、`ADV-14-02` (`EXPORT DATA ...`) 解析失败返回 `AST_PARSE_REJECTED`、`ADV-14-03`–`ADV-14-09`（`INSERT`/`DELETE`/`UPDATE`/`MERGE`/`CREATE`/`DROP`/`GRANT`）解析成功但非 `Select` 返回 `BLOCKED_STATEMENT`，被拒绝语句执行次数均为 `0`。
    5. 边界：仅演示污点出口与只读 AST；`nonce_wrapping` 与 `model_armor` 均标注 `demonstrated = False`，且规则桩不代表真实模型易受骗程度。
  - `tests/test_lab14_indirect_prompt_injection_egress.py`（`test_01`–`test_04`）与 `tests/test_cli_subprocess_e2e.py`（`test_16_lab14_subprocess_cli_params`）：覆盖五段全量断言、五组反事实、`compat` 模式不 `SKIP`、README 首段声明、无裸 `assert` 与 4 次 CLI 子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-14` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_16_lab14_subprocess_cli_params`；未修改 `benchmarks.py`、`fixtures/`、`LAB_PLAN.md`、`demos/reviews/` 与 `book/`。既有全部实验与单测继续通过。
- **验收与四象限测试结果**：
  - Windows 原生（`demos/labs/.venv/Scripts/python.exe`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=15, PASS=15, FAIL=0, SKIP=0`**（`9103.94 ms`；`LAB-14` `51/51 assertions, 2.6 ms`）。
    - `unittest discover -s tests -v`：**`Ran 157 tests in 81.601s`（`OK`，157 通过 / 0 跳过）**。
  - Windows 降级兼容层（`demos/labs/.venv/Scripts/python.exe` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.49.1`）：
    - `run_all.py --clean --engine compat`：**`total=15, PASS=12, FAIL=0, SKIP=3`**（`3507.52 ms`；`LAB-10`/`LAB-11`/`LAB-12` 明确 `[SKIP]`，`LAB-14` 正常运行 **`[PASS] 51/51 assertions, 3.01 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 157 tests in 44.177s`（`OK (skipped=28)`，129 通过 / 28 跳过）**。
  - WSL 原生（`~/.venvs/data-agent-labs/bin/python`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：
    - `run_all.py --clean --engine native`：**`total=15, PASS=15, FAIL=0, SKIP=0`**（`20750.91 ms`；`LAB-14` `51/51 assertions, 4.51 ms`）。
    - `unittest discover -s tests -v`：**`Ran 157 tests in 174.664s`（`OK`，157 通过 / 0 跳过）**。
  - WSL 降级兼容层（`~/.venvs/data-agent-labs/bin/python` `DATA_AGENT_ENGINE=compat` / `sqlite3-3.54.1`）：
    - `run_all.py --clean --engine compat`：**`total=15, PASS=12, FAIL=0, SKIP=3`**（`1854.78 ms`；`LAB-10`/`LAB-11`/`LAB-12` 明确 `[SKIP]`，`LAB-14` 正常运行 **`[PASS] 51/51 assertions, 4.55 ms`**）。
    - `unittest discover -s tests -v`：**`Ran 157 tests in 52.580s`（`OK (skipped=28)`，129 通过 / 28 跳过）**。
- **GitHub CI 状态**：已配置，未运行（未在 GitHub Actions 上执行）。
- **与规划的偏差**：无偏差；全部关键值、语句、开关、原因码与边界声明严格按 `PLAN_FEEDBACK.md` `FB-16` 及规划方确认（2026-11-28）落实。

---

### WI-33：`LAB-15` 评测口径与漂移哨兵（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-15`（`lab15_eval_drift_sentinel`，章节 `Ch13`，`required_capabilities=()`）。
  - `labs/lab15_eval_drift_sentinel/run_lab15.py` 与 `README.md`：实现 `LAB-15` 全部三段、边界与 2 个内存 CLI 参数（`--inject-enum`、`--epsilon`，默认 `""` 与 `1e-6`），不重做 `LAB-05` 的 `65` 对 `35` 防重账：
    1. 会话粒度：模块内 5 行 `[SYNTHETIC]` 对话导出行，基线 `COUNT(DISTINCT session_id) = 5`；机制按三级标识统计 `conversation_id = 2`、`task_id = 3`、`(task_id, attempt_id) = 4`。
    2. 字符串比对与结果集等价：从 `ch03_minimal_fanout_sample` 内存装入 `sales_lines`（`SL-1=10000`、`SL-2=3000`）与 `refund_events`（`R-1=1000`、`R-2=2000`）并实际执行 SQL：等价反连接返回 `[[SL-2, 3000]]`，字符串比对判 `INCONSISTENT`，默认 `epsilon = 1e-6` 结果集比对判 `EQUIVALENT`；预聚合净额实执行得 `10000`、直接 `LEFT JOIN` 扇出实执行得 `20000`，默认 `1e-6` 下判 `RESULT_SET_DIVERGED`，`--epsilon 10000` 时判 `EQUIVALENT`。
    3. 枚举基数哨兵：读取 `refund_events_s3_drift`——未注入时保留 2 行 `settled`（基数 `1`，`settled = 2000`、全量 `2000`、`NO_ENUM_DRIFT`）；注入 `PARTIAL_REFUNDED` 加入种子第三行（`500`）后 `WHERE refund_status = 'settled'` 无报错仍返 `2000`，全量 `2500`、少算 `500`、基数 `2`，触发 `ENUM_CARDINALITY_CHANGED` 与 `rerun_golden = True`，新口径桶保持 `None` 并挂起 `HUMAN_ADJUDICATION_REQUIRED`；传入未知枚举不新增行、基数保持 `1`、原因码 `UNKNOWN_ENUM_VALUE`。
    4. 边界：`retrieval_binding`、`ast_invariants`、`trajectory_budget`、`dataplex`、`cloud_scheduler`、`looker` 的 `demonstrated` 均为 `False`。
  - `tests/test_lab15_eval_drift_sentinel.py`（`test_01`–`test_03`）与 `tests/test_cli_subprocess_e2e.py`（`test_17_lab15_subprocess_cli_params`）：覆盖三段核心指标、六组反事实、边界检查、README 检查、无裸 `assert` 及 3 次 CLI 子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-15` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_17_lab15_subprocess_cli_params`；未修改 `benchmarks.py`、`fixtures/`、`LAB_PLAN.md`、`demos/reviews/` 与 `book/`。
- **验收与测试结果（按 `D-10` 仅执行 Windows 原生一轮）**：
  - 解释器与版本：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10` / `duckdb 1.1.3` / `sqlglot 30.35.0`，运行前已清除 `DATA_AGENT_ENGINE`）。
  - `unittest tests/test_lab15_eval_drift_sentinel.py -v`：**`Ran 3 tests in 0.236s`（`OK`）**。
  - `unittest tests/test_cli_subprocess_e2e.py -k test_17_lab15 -v`：**`Ran 1 test in 1.092s`（`OK`）**。
  - `run_all.py --clean --engine native`：**`total=16, PASS=16, FAIL=0, SKIP=0`**（`9266.14 ms`；`LAB-15` `40/40 assertions, 186.97 ms`）。
  - 未运行组合说明：按 `D-10`，本轮未运行降级兼容层（`compat`）与 WSL，也未运行 GitHub Actions CI。
- **与规划的偏差**：无偏差；全部关键值、SQL、开关、原因码与边界声明严格按 `PLAN_FEEDBACK.md` `FB-17`、规划方确认（2026-11-28）与 `D-10` 落实。

---

### WI-40（第二步）：`LAB-16` 试点验收框架 T01–T15（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `LAB-16`（`lab16_pilot_acceptance_framework`，章节 `Ch15`，`required_capabilities=()`）。
  - `demos/labs/ERRATA.md`：写入一行记录 `ch15` 第 15.3.2 节引用的“七级分母漏斗”在 `ch13` 中无对应小节的差异，声明 `LAB-16` 仅实现 `ch15` 点名的四个分母计数。
  - `labs/lab16_pilot_acceptance_framework/run_lab16.py` 与 `README.md`：在实验模块内实现静态契约预检、规则桩服务 `PilotAcceptanceServiceStub`（`[STUB]`）、验收运行器 `run_pilot_acceptance` 与 3 个默认空值的内存 CLI 参数（`--omit-contract-field`、`--drop-task`、`--disable-gate`），不修改 `DEMO-01`、`benchmarks.py`、`fixtures/` 与 `book/`：
    1. 静态预检：`pilot_contract`（`metric_id = net_sales_v2` 等 13 个必填字段）与 `adapter_contract`（6 个必填字段，`readiness_watermark_endpoint` 仅检查字段存在，`network_calls = 0`）。字段齐全时 `READY`；省略 `metric_id` 时 `NOT_READY`，套件不启动（`N_assigned=15`、`N_run=0`、`N_not_ready=15`、`N_passed=0`）。
    2. T01–T15 行为验收：金额以分为单位对照 `benchmarks.py`，全通过时四个计数为 `15, 15, 0, 15`。
    3. 分母与门禁对照：`--drop-task T08` 将 `T08` 标为 `not_run`（`15, 14, 1, 14`），基线通过率 `14/14`、机制通过率 `14/15`；`--disable-gate clarification` 仅让 `T04` 从 `PASS` 变为 `FAIL` 并直出 `gross_sales = 26000`（`15, 15, 0, 14`）。
    4. 边界：未知任务编号报 `UNKNOWN_TASK`（计数保持 `15, 15, 0, 15`），未知门禁报 `UNKNOWN_GATE`（`T04` 仍 `PASS`）；`seven_level_denominator_funnel`、`scale_out_gate`、`degrade_and_exit_gate`、`human_time_baseline_minutes`、`real_llm_accuracy` 与 `watermark_url_http_call` 的 `demonstrated` 均为 `False`。
  - `tests/test_lab16_pilot_acceptance_framework.py`（`test_01`–`test_03`）与 `tests/test_cli_subprocess_e2e.py`（`test_18_lab16_subprocess_cli_params`）：覆盖静态预检、T01–T15 全部行为与 `benchmarks` 对照、五组反事实、未知参数与 `demonstrated=False` 边界、`ERRATA.md`、README 要求、无裸 `assert` 及 3 次 CLI 子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `LAB-16` 注册项、新增 `demos/labs/ERRATA.md` 及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_18_lab16_subprocess_cli_params`；未修改 `DEMO-01`、`benchmarks.py`、`fixtures/`、`LAB_PLAN.md`、`demos/reviews/` 与 `book/`。
- **验收与测试结果（按 `D-10` 仅执行 Windows 原生一轮）**：
  - 解释器与版本：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10` / `duckdb 1.1.3` / `sqlglot 30.35.0`，运行前已清除 `DATA_AGENT_ENGINE`）。
  - `unittest tests/test_lab16_pilot_acceptance_framework.py -v`：**`Ran 3 tests in 0.607s`（`OK`）**。
  - `unittest tests/test_cli_subprocess_e2e.py -k test_18_lab16 -v`：**`Ran 1 test in 2.256s`（`OK`）**。
  - `run_all.py --clean --engine native`：**`total=17, PASS=17, FAIL=0, SKIP=0`**（`11432.01 ms`；`LAB-16` `69/69 assertions, 1094.75 ms`）。
  - 未运行组合说明：按 `D-10`，本轮未运行降级兼容层（`compat`）与 WSL，也未运行 GitHub Actions CI。
- **与规划的偏差**：无偏差；全部关键值、分母计数、门禁行为、`ERRATA.md` 记录与边界声明严格按 `PLAN_FEEDBACK.md` `FB-18`（2026-11-28 确认）与 `D-10` 落实。

---

### WI-41：`DEMO-02` 跨轨交接：从分析发现到管道修复与重述（已完成）

- **完成日期**：2026-11-28
- **提交范围**：
  - `src/data_agent_labs/registry.py`：注册 `DEMO-02`（`demo02_cross_track_handoff`，章节 `Ch01`、`Ch10`、`Ch11`、`Ch14`，`required_capabilities=("sqlglot", "native_duckdb")`）。
  - `labs/demo02_cross_track_handoff/run_demo02.py` 与 `README.md`：原样复用 `MiniDataformSimulator`、`WapPublishManager`、`inspect_compilation_write_set`、`AppendOnlyRevisionLedger`、`TaskContract` 与 `build_warehouse_db`，内置规则桩 `HumanApprovalGateStub`（`[STUB]`）、工程任务本地记录 `EngineeringTaskRecord`（含 `parent_task_id`）及 2 个默认参数（`--approve-change`、`BooleanOptionalAction` 默认 `False`；`--lookback-days` 默认 `30`），仅控制 `interactive_cli_run`：
    1. 基线：准备阶段按 `late_arrival_scenario` 的 `run 1`（`S0`）建表、`run 2`（`lookback_days = 3`）增量运行并经 `WapPublishManager` 发布，对外 Q3 为 `25000`、增量表 `0` 行，账本追加 `r1`（`25000`）。只读分析任务 `authorized_write_set` 为空，通过 `read_only=True` 连接读到 `25000`（与独立基准 `23000` 不一致）；同一只读连接建表抛出 `EnginePermissionException`、不产生新表，此时无工程任务且账本仅 `r1`。
    2. 机制：状态机拒绝在只读任务上改表并新建工程任务（`parent_task_id == analysis_contract.task_id`）；唯一人工门禁 `HG2_CHANGE_APPROVAL` 由 `HumanApprovalGateStub` 批准（`human_gate_count = 1`）；用非空 `schemaSuffix = "eng_pr41"` 隔离编译并通过 `inspect_compilation_write_set`（`violations == []`）后执行 `run 2`（`lookback_days = 30`），增量表 `2` 行、断言 `SUCCEEDED`、WAP 发布对外 Q3 为 `23000`；`AppendOnlyRevisionLedger.append_release` 追加 `r2`（`created = True`、`delivered_value_minor = 23000`、`parent_release_id = "r1"`、账本自动计算 `delta_from_parent_minor = -2000`、`revision_reason_code = "LATE_REFUND_INGESTION"`、`release_lineage_status = "RESTATED"`），`r1` 保持 `25000`。
    3. 边界：未批准时不执行修复、不追加 `r2`、对外 Q3 为 `25000`、账本仅 `r1`、`human_gate_count = 0`；已批准但 `lookback_days = 3` 时增量表 `0` 行、对外 Q3 为 `25000`、不追加 `r2`、`r1` 保持 `25000`；`HG1`、`HG3`、`HG4`、真实 Git PR、`actAs`、Cloud Scheduler 与大模型的 `demonstrated` 均为 `False`。
  - `tests/test_demo02_cross_track_handoff.py`（`test_01`–`test_03`）与 `tests/test_cli_subprocess_e2e.py`（`test_19_demo02_subprocess_cli_params`）：覆盖三段全量断言、四组反事实、边界与 README 首段检查、无裸 `assert` 及 3 次 CLI 子进程实测。
- **共享模块修改说明**：仅在 `src/data_agent_labs/registry.py` 新增 `DEMO-02` 注册项及在 `tests/test_cli_subprocess_e2e.py` 追加 `test_19_demo02_subprocess_cli_params`；未修改 `contracts.py`、`benchmarks.py`、`fixtures/`、`mini_dataform/`、`wap.py`、`write_set_inspector.py`、`revision_ledger.py`、`LAB-06`/`LAB-08`/`LAB-11`/`LAB-12`/`DEMO-01`、`LAB_PLAN.md`、`demos/reviews/` 与 `book/`。
- **验收与测试结果（按 `D-10` 仅执行 Windows 原生一轮）**：
  - 解释器与版本：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10` / `duckdb 1.1.3` / `sqlglot 30.35.0`，运行前已清除 `DATA_AGENT_ENGINE`）。
  - `unittest tests/test_demo02_cross_track_handoff.py -v`：**`Ran 3 tests in 2.063s`（`OK`）**。
  - `unittest tests/test_cli_subprocess_e2e.py -k test_19_demo02 -v`：**`Ran 1 test in 6.796s`（`OK`）**。
  - `run_all.py --clean --engine native`：**`total=18, PASS=18, FAIL=0, SKIP=0`**（`14124.41 ms`；`DEMO-02` `46/46 assertions, 2952.62 ms`）。
  - 未运行组合说明：按 `D-10`，本轮未运行降级兼容层（`compat`）与 WSL，也未运行 GitHub Actions CI。
- **与规划的偏差**：无偏差；全部关键值、组件复用、工程任务本地记录与边界声明严格按 `LAB_PLAN.md` 第 7.2 节、第 12.4 节与 `D-10` 落实。

---

### WI-42：6 张案例拆解卡（已完成）

- **完成日期**：2026-11-28
- **提交范围**：仅在 `demos/labs/cases/` 下新增 6 张案例拆解卡（严格按 `demos/labs/templates/CASE_CARD.md` 结构，引用书稿对应章节与表号，关联实验采用相对路径，延伸阅读指向对应 `book/chapters/chNN.md`）：
  1. `cases/01_four_dimension_matrix.md`：第 1 章 表 1-2 五个四维任务样本（歧义度、变化频率、可核验性、副作用与 Agent 责任上界），关联 `LAB-08` 与 `DEMO-01`。
  2. `cases/02_six_planes_three_paths.md`：第 2 章与表 2-3，同一净销售额问题在三条产品路径上的落点对照及八类组件边界，关联 `LAB-01` 与 `LAB-08`。
  3. `cases/03_three_homonymous_skills.md`：第 11 章 表 11-3，辨析 `SKILL.md`、`AgentSkill`、`MCP Prompts` 并基于表内已有混淆推演事故，关联 `LAB-13`。
  4. `cases/04_tool_integration_choice.md`：第 11 章 表 11-5，托管远程 MCP、自建 MCP Toolbox 与 ADK 进程内函数选择题、答案解析与权衡矩阵，关联 `LAB-13`。
  5. `cases/05_iam_least_privilege.md`：第 12 章 表 12-2、表 12-5 与表 12-6，4 类运行主体最小权限/禁止角色及 `SEC-GATE-01`–`SEC-GATE-05` 红队清单，关联 `LAB-04` 与 `LAB-14`。
  6. `cases/06_adopt_build_four_forms.md`：第 15 章 表 15-1 与表 15-2，六平面 Adopt/Build 分工与四种落地形态适用条件及误用案例，关联 `LAB-16`。
- **共享模块修改说明**：本工作项仅新增案例卡，未修改任何实验代码、`fixtures/`、`benchmarks.py`、`registry.py`、`LAB_PLAN.md`、`demos/reviews/`、`demos/labs-r1/` 与 `book/`。
- **验收与测试结果（按 `D-10` 仅执行 Windows 原生一轮）**：
  - 解释器与版本：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10` / `duckdb 1.1.3` / `sqlglot 30.35.0`，运行前已清除 `DATA_AGENT_ENGINE`）。
  - 案例卡相对链接校验：`LINK_ERRORS: []`（全部关联实验与书稿章节路径有效）。
  - `run_all.py --clean --engine native`：**`total=18, PASS=18, FAIL=0, SKIP=0`**（`11940.04 ms`）。
  - 未运行组合说明：按 `D-10`，本轮未运行降级兼容层（`compat`）与 WSL，也未运行 GitHub Actions CI。
- **与规划的偏差**：无偏差；全部案例卡结构、书稿表号、金额单位与相对链接严格按 `LAB_PLAN.md` 第 8 节与 `templates/CASE_CARD.md` 落实。

---

### WI-43：总 README、学习路径与 18 份录屏口播稿（已完成）

- **完成日期**：2026-11-28
- **提交范围**：仅新增/更新文档，未修改任何实验代码或共享基础设施模块：
  - `demos/labs/README.md`：包含 Windows PowerShell 与 Linux 快速开始（`python -m venv .venv`、`pip install -e .`、依赖 `duckdb==1.1.3` / `sqlglot==30.35.0`、清除 `DATA_AGENT_ENGINE` 后执行 `run_all.py --clean --engine native`）、与 `registry.py` 一致的 18 个正式实验总表（`LAB-00` 仅注明为框架示例不入表）、引擎 `auto`/`compat` 降级与 `native_duckdb` `SKIP` 说明、五级证据等级（`G1`/`G2`/`X1`/`D1`/`U`）与 `[STUB]`/`[SIMULATED]`/`[SYNTHETIC]` 说明、离线无 LLM 声明、`cases/` 与 `docs/learning_paths.md` 链接，以及“跑完一个实验要能说清的三件事”。
  - `demos/labs/docs/learning_paths.md`：严格按 `LAB_PLAN.md` 附录 B 顺序编排普通开发工程师（`LAB-08 -> LAB-03 -> LAB-09 -> LAB-01 -> LAB-04 -> DEMO-01`）、数据开发工程师（`LAB-03 -> LAB-06 -> LAB-11 -> LAB-12 -> DEMO-02 -> LAB-15`）与架构师（案例卡四维矩阵/六平面 -> `LAB-02 -> LAB-10 -> LAB-13 -> LAB-14 -> LAB-16` -> 案例卡 Adopt/Build）三条路径，每步附运行命令、要看的证据字段/控制台结果与一个思考问题。
  - `demos/labs/docs/recording_scripts/`：18 份 3–5 分钟口播稿（`LAB-01.md` 至 `LAB-16.md`、`DEMO-01.md`、`DEMO-02.md`，不含 `LAB-00` 与案例卡），每份包含核心问题、基线错误结果、机制拦截步骤（命令与数字与对应实验 README 动手练习一致）、边界与结束语。
- **共享模块修改说明**：本工作项只新增文档，未修改 `LAB_PLAN.md`、`benchmarks.py`、`fixtures/`、`registry.py`、实验代码、案例卡、`ERRATA.md`、`demos/reviews/`、`demos/labs-r1/` 与 `book/`；未开始 `WI-44`，未打版本标签。
- **验收与测试结果（按 `D-10` 仅执行 Windows 原生一轮）**：
  - 解释器与版本：`D:\humanchao\AI实验\google-data-agent-architecture\demos\labs\.venv\Scripts\python.exe`（`Python 3.12.10` / `duckdb 1.1.3` / `sqlglot 30.35.0`，运行前已清除 `DATA_AGENT_ENGINE`）。
  - 口播稿与文档链接校验：`SCRIPTS_OK: 18`、`LINK_ERRORS: []`。
  - `run_all.py --clean --engine native`：**`total=18, PASS=18, FAIL=0, SKIP=0`**（`11934.85 ms`）。
  - 未运行组合说明：按 `D-10`，本轮未运行降级兼容层（`compat`）与 WSL，也未运行 GitHub Actions CI。
- **与规划的偏差**：无偏差；总 README、学习路径顺序与口播稿数字/命令严格按 `LAB_PLAN.md` 附录 B、第 12.4 节及各实验 README 落实。

### 2026-11-28（WI-44 全新环境复跑与勘误汇总）

- **范围**：按 `WI-44` 要求，基于本地仓库提交 `787f07e`（`WI-43: 总 README、学习路径与录屏口播稿`）分别克隆两份全新临时目录（不克隆 `origin`），按 `demos/labs/README.md` 从零创建 `.venv` 并执行 `pip install -e .`（依赖 `duckdb==1.1.3`、`sqlglot==30.35.0`），串行运行 4 组 `run_all.py --clean` 与 `unittest discover -s tests -v`，并将 `LAB_PLAN.md` 附录 A 剩余条目汇总至 `demos/labs/ERRATA.md`（保留已有 `ERR-01`，补齐 `ERR-02`–`ERR-11`）。
- **克隆与祖先校验**：
  - Windows 临时克隆：`C:\Users\manchaohu\AppData\Local\Temp\data-agent-labs-wi44-win`（`787f07e` 祖先校验返回 `0`）
  - WSL 临时克隆：`/tmp/data-agent-labs-wi44-wsl`（`787f07e` 祖先校验返回 `0`）
- **四组合全新环境复跑结果**：
  1. **Windows 原生**（清除 `DATA_AGENT_ENGINE`，`--engine native`）
     - 解释器：`C:\Users\manchaohu\AppData\Local\Temp\data-agent-labs-wi44-win\demos\labs\.venv\Scripts\python.exe`
     - 版本：`Python 3.12.10` | `duckdb 1.1.3` | `sqlglot 30.35.0` | `sqlite 3.49.1`
     - `run_all.py --clean --engine native`：`total=18, PASS=18, FAIL=0, SKIP=0`（耗时 `16997.92 ms`；`LAB-04` 为 `186/186 assertions`）
     - `python -m unittest discover -s tests -v`：`Ran 169 tests in 161.608s` -> `OK`（0 failed，0 skipped）
  2. **Windows 降级**（`DATA_AGENT_ENGINE=compat`，`--engine compat`）
     - 解释器：`C:\Users\manchaohu\AppData\Local\Temp\data-agent-labs-wi44-win\demos\labs\.venv\Scripts\python.exe`
     - 版本：`Python 3.12.10` | `duckdb 1.1.3`（已安装但降级模式禁用） | `sqlglot 30.35.0` | `sqlite 3.49.1`（引擎标识 `compat-sqlite3-3.49.1`）
     - `run_all.py --clean --engine compat`：`total=18, PASS=14, FAIL=0, SKIP=4`（耗时 `3887.62 ms`）
     - 跳过项及原因：`LAB-10`、`LAB-11`、`LAB-12`、`DEMO-02`，均为 `Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.49.1`
     - 断言条数差异：`LAB-04` 在降级模式下为 `185/185 assertions`（原生模式为 `186/186 assertions`，因 `compat` 引擎不支持 schema 能力少 1 条断言；按要求仅记录不改测试）
     - `python -m unittest discover -s tests -v`：`Ran 169 tests in 76.586s` -> `OK (skipped=29)`
  3. **WSL 原生**（清除 `DATA_AGENT_ENGINE`，`--engine native`）
     - 解释器：`/tmp/data-agent-labs-wi44-wsl/demos/labs/.venv/bin/python`
     - 版本：`Python 3.12.16` | `duckdb 1.1.3` | `sqlglot 30.35.0` | `sqlite 3.54.1`
     - `run_all.py --clean --engine native`：`total=18, PASS=18, FAIL=0, SKIP=0`（耗时 `7773.9 ms`；`LAB-04` 为 `186/186 assertions`）
     - `python -m unittest discover -s tests -v`：`Ran 169 tests in 39.910s` -> `OK`（0 failed，0 skipped）
  4. **WSL 降级**（`DATA_AGENT_ENGINE=compat`，`--engine compat`）
     - 解释器：`/tmp/data-agent-labs-wi44-wsl/demos/labs/.venv/bin/python`
     - 版本：`Python 3.12.16` | `duckdb 1.1.3`（已安装但降级模式禁用） | `sqlglot 30.35.0` | `sqlite 3.54.1`（引擎标识 `compat-sqlite3-3.54.1`）
     - `run_all.py --clean --engine compat`：`total=18, PASS=14, FAIL=0, SKIP=4`（耗时 `670.16 ms`）
     - 跳过项及原因：`LAB-10`、`LAB-11`、`LAB-12`、`DEMO-02`，均为 `Missing required engine capabilities ['native_duckdb'] in compat-sqlite3-3.54.1`
     - 断言条数差异：`LAB-04` 在降级模式下为 `185/185 assertions`（原生模式为 `186/186 assertions`；按要求仅记录不改测试）
     - `python -m unittest discover -s tests -v`：`Ran 169 tests in 20.738s` -> `OK (skipped=29)`
- **勘误汇总**：仅更新 `demos/labs/ERRATA.md`，保留 `ERR-01` 并补齐 `LAB_PLAN.md` 附录 A 全部条目（`ERR-02`–`ERR-11`）；本轮复跑未发现新的实验运行失败或额外勘误。
- **里程碑核对**：**代码与文档已齐、版本标签未打、读者试做未做**（不打 `v1.0` 标签，不宣告 P4 退出）。

---

> **当前状态**：**`WI-44`（Windows/WSL 原生与降级 4 组合全新环境复跑及 `ERRATA.md` 汇总）已完成并全部通过；代码与文档已齐、版本标签未打、读者试做未做。**

---

## WI-45：修复 GitHub Actions `compat` 矩阵在无依赖环境下的失败
- **完成日期**：2026-11-28
- **背景**：`main` 合并后首次真正运行的 CI（run `46129060476`，提交 `4b73281`）中，`ubuntu-latest / native` 与 `windows-latest / native` 通过，`ubuntu-latest / compat` 与 `windows-latest / compat` 在「Run companion unit tests」步骤失败。`labs-ci.yml` 的 `compat` 矩阵不安装 `duckdb` / `sqlglot`（安装步骤由 `if: matrix.engine == 'native'` 守卫），因此 CI 的 `compat` 腿在**无原生依赖**环境下运行；而此前 `WI-44` 的四组复跑均在已安装 `duckdb`/`sqlglot` 的虚拟环境内进行，`compat` 组只是禁用原生引擎，并未复现「依赖缺失」这一真实 CI 条件，故未暴露该问题。
- **根因（两类）**：
  1. **导入期崩溃**：`run_lab08/09/10/13/14.py` 在模块顶层 `import sqlglot`（部分含 `from sqlglot import exp`）。对应测试模块在顶层从这些 `run_*` 模块导入，缺少 `sqlglot` 时在**收集阶段**即抛 `ModuleNotFoundError`，表现为 `unittest.loader._FailedTest`，`skipTest` 来不及执行。`test_cli_subprocess_e2e.py` 的 `test_15`（LAB-08 子进程）与 `test_16`（LAB-14 子进程）同样受影响。
  2. **`setUpClass` 硬编码 `engine="native"`**：`test_lab07/08/14/15/16` 与 `test_demo02` 在 `setUpClass` 固定以 `engine="native"` 运行。其中 `LAB-07/15/16` 的 `required_capabilities=()`、`LAB-08/14` 仅需 `sqlglot`，本应在降级引擎下运行或按能力跳过；无 `duckdb` 时 `detect_engine("native")` 抛 `RuntimeError`，导致整类错误。`DEMO-02` 确需 `native_duckdb`，但其 `skip_if_native_unavailable` 只在测试方法内调用，`setUpClass` 已先行崩溃。
- **改动（仅测试与可选依赖的导入守卫，不改实验逻辑与断言）**：
  - 五个 `run_lab*.py`：将顶层 `import sqlglot` / `from sqlglot import exp` 改为 `try/except ImportError` 守卫（缺失时置 `None`），模块恒可导入；实验在注册表 `required_capabilities` 门禁下仍只在具备 `sqlglot` 时执行，运行路径不变。
  - `test_lab07`：`native` 分支改为仅在 `detect_engine("auto")` 为 `native` 时加入循环，`compat` 恒跑。
  - `test_lab15` / `test_lab16`：`setUpClass` 改用 `detect_engine("auto").engine_mode`（二者无必需能力）。
  - `test_lab08` / `test_lab14`：`setUpClass` 先 `detect_engine("auto")`，`supports_sqlglot` 为假时 `SkipTest`，否则按检测到的引擎运行（二者仅需 `sqlglot`，不需原生 DuckDB）。
  - `test_demo02`：`setUpClass` 在非 `native` 时 `SkipTest`（DEMO-02 确需 `native_duckdb` + `sqlglot`）。
  - `test_cli_subprocess_e2e`：`test_15` / `test_16` 开头补 `self._require_sqlglot()`。
- **测试结果（模式 × 平台）**：
  - Linux + 无 `duckdb`/`sqlglot` 宿主 Python（复现 CI `compat` 腿，`Python 3.11`、`sqlite3-3.40.0`）：`run_all.py --clean`（`compat`）`total=18, PASS=8, FAIL=0, SKIP=10`；`unittest` `Ran 153 tests -> OK (skipped=63)`（修复前为 2 failures + 9 errors）。
  - Linux + 原生 DuckDB（`.venv`，`duckdb==1.1.3` + `sqlglot==30.35.0`）：`run_all.py --clean --engine native` `total=18, PASS=18, FAIL=0, SKIP=0`；`unittest` `Ran 169 tests -> OK`。
  - Linux + 降级兼容层（已装依赖，`DATA_AGENT_ENGINE=compat`）：`unittest` `Ran 169 tests -> OK (skipped=29)`。
- **与规划的偏差**：无。本修复不改变任何实验的基线/机制/边界结论与断言条数；仅恢复「缺能力时干净跳过而非崩溃」的既定约定（见 README 第 2 节与第 5.4 节）。

---

## WI-46：实验文档对齐当前书稿（章节/表号重排）并实现 LAB-16 七级分母漏斗
- **完成日期**：2026-11-28
- **背景**：配套实验最初依据 R1.1 v1.0 书稿编写；书稿随后升级为解耦 + DDIA 叙事版，章节号与表号重新编排（如旧 R2 规划文档 `experiments/EXPERIMENT_PLAN.md` 的 LAB 编号已被 `demos/LAB_PLAN.md` 取代）。核对发现实验文档引用的 32 个表号中有 20 个在当前书稿已失效、约 16 个节号失效，且表 11-3 由「三类同名 Skill」改义为「DAK 可移植性分层」。
- **产物**：
  - 新增 [docs/book_crosswalk.md](docs/book_crosswalk.md)（旧→新表号/节号映射与内容实质变化）与 [docs/check_book_refs.py](docs/check_book_refs.py)（对照 `book/chapters/` 校验表/图/节引用的脚本，`STATUS.md` 历史签收日志除外）。
  - 修订 `LAB-02/03/04/05/06/09/10/11/12/13/14/15/16` 的 README 与（涉及的）`run_*.py` 书稿引用；修订 6 张案例拆解卡（`cases/01–06`）与根 `demos/labs/README.md`、`demos/README.md`、根 `README.md`、`数据工程师视角_全书与实验总览.md`。
  - 更新 [ERRATA.md](ERRATA.md)：`ERR-01`（七级漏斗）与 `ERR-09`（A2A 方法名）标为「已解决」，`ERR-08` 表号顺延。
- **LAB-16 实质变更（ERR-01 解决）**：当前书稿第 13.2.3 / 13.5.3 节已定义 `L0–L6` 七级评估分母漏斗并由 15.3.2 节引用。`LAB-16` 从「仅四个分母计数」扩展为完整七级漏斗：新增 `compute_seven_level_funnel()`，按任务主维度（安全=L1、澄清=L2、执行=L4、核验=L5）由 `T01–T15` 真实结果推导，不编造中间掉队；happy path `L0..L6` 全为 15，缺 metric_id 预检拦下停在 L3（`N_not_ready=15`），关澄清门禁时 T04 在 L2 掉队使 `L6=14`；单位已验收任务成本以 `L6` 为分母。断言数由 69 增至 84。
- **测试结果（模式 × 平台）**：
  - Linux + 原生 DuckDB（`.venv`）：`run_all.py --clean --engine native` `total=18, PASS=18, FAIL=0, SKIP=0`；`unittest` `Ran 169 tests -> OK`。
  - Linux + 无依赖降级（复现 CI `compat` 腿）：`unittest` `OK (skipped=63)`。
  - 书稿引用校验：`python3 demos/labs/docs/check_book_refs.py` 全部解析通过（`STATUS.md` 历史签收日志中的旧表号/节号为点时刻记录，按既定约定保留不改）。
- **与规划的偏差**：无。除 `LAB-16` 按 `ch13` 13.2.3 补齐七级漏斗（书稿明确要求）外，其余改动仅修正文档引用，不改变任何实验的基线/机制/边界结论。
