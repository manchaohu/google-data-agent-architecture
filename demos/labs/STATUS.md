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




