# Labs R1 v0.1 基线实测审计报告（WI-01）

- **审计日期**：2026-11-27
- **审计基线**：tag `labs-r1-v0.1`（commit `46b2eab`），只读检查 `demos/labs-r1/`（未修改任何文件）
- **环境信息**：
  - 操作系统：Windows（PowerShell）
  - 宿主 Python：`Python 3.12.10`（未安装 `duckdb`）
  - 审计隔离虚拟环境：`demos/labs/.tmp_audit/.venv`（`Python 3.12.10` + `duckdb==1.1.3`）
  - 临时产物目录：`demos/labs/.tmp_audit/`（已加入 `demos/labs/.gitignore`）

---

## 1. 未安装 `duckdb` 时，Windows 下 `run_all.py --clean` 与 `unittest` 实测

- **命令**：
  ```powershell
  python demos\labs-r1\run_all.py --clean --output-root demos\labs\.tmp_audit\r1_out_noduckdb
  Push-Location demos\labs-r1; python -m unittest discover -s tests -v; Pop-Location
  ```
- **输出摘要**：
  - `run_all.py` 退出码 `0`：7 个实验（`LAB-01`–`LAB-06` + `DEMO-01`）全部输出 `[PASS]`，总耗时 `1379.22 ms`。
  - `summary_evidence.json` 记录：`"sql_engine": "duckdb-compat(sqlite3-3.49.1)"`，`"labs_executed": 7`，`"labs_passed": 7`。
  - `unittest` 退出码 `0`：`Ran 22 tests in 1.246s — OK`。
  - 本机环境 `sys.stdout.encoding` 为 `utf-8`，Python 标准输出未报编码错误；但 PowerShell 下若用 `Get-Content` 不加 `-Encoding UTF8` 读取 JSON 会出现中文乱码（PowerShell 默认 ANSI）。
- **结论**：**兼容层下可通过**。在不安装 `duckdb` 时，`demos/labs-r1` 在 Windows 上通过 `vendor/duckdb` 的 SQLite3 兼容层跑通全部 7 个入口与 22 项测试，未触发 Python 编码崩溃。

---

## 2. 安装 `duckdb==1.1.3` 后，`vendor/duckdb` 原生引擎加载实测

- **命令**：
  ```powershell
  python -m venv demos\labs\.tmp_audit\.venv
  demos\labs\.tmp_audit\.venv\Scripts\pip.exe install duckdb==1.1.3
  demos\labs\.tmp_audit\.venv\Scripts\python.exe demos\labs-r1\run_all.py --clean --output-root demos\labs\.tmp_audit\r1_out_nativeduckdb
  Push-Location demos\labs-r1
  ..\labs\.tmp_audit\.venv\Scripts\python.exe -m unittest discover -s tests -v
  Pop-Location
  ```
- **输出摘要**：
  - `duckdb==1.1.3` 成功安装至 `.tmp_audit/.venv`。
  - `run_all.py` 退出码 `0`（`873.96 ms`），`unittest` 退出码 `0`（`Ran 22 tests in 1.010s — OK`）。
  - **关键异常**：查看 `demos/labs/.tmp_audit/r1_out_nativeduckdb/summary_evidence.json`，其中 `"sql_engine"` 仍为 **`"duckdb-compat(sqlite3-3.49.1)"`**，而非原生 DuckDB！
  - 独立诊断复现原因：
    ```text
    File "...\site-packages\duckdb\__init__.py", line 4, in <module>
      import duckdb.functional as functional
    ModuleNotFoundError: No module named 'duckdb.functional'
    ```
    原因：`vendor/` 被插在 `sys.path[0]`，`import duckdb` 先把 `vendor/duckdb` 载入 `sys.modules["duckdb"]`；随后 `_try_load_native_duckdb()` 执行原生 `duckdb/__init__.py` 内部的 `import duckdb.functional` 时，Python 按 `sys.modules["duckdb"].__path__` 在 `vendor/duckdb/` 下查找子模块而失败，且异常被 `except Exception: pass` 静默吞掉并降级回 SQLite3。
  - 此外，直接测试原生 `duckdb==1.1.3` 的关系对象：`hasattr(duckdb.connect().execute('SELECT 1 AS a'), 'to_dicts')` 返回 **`False`**。即使原生引擎被成功加载，`runtime.py` 等多处调用的 `rel.to_dicts()` 也会直接抛出 `AttributeError`。
- **结论**：**存在严重缺陷（静默降级 + API 不兼容）**。`v0.1` 即使安装了 `duckdb==1.1.3` 也无法通过 `vendor/duckdb` 加载原生 DuckDB，且代码依赖原生 DuckDB 不存在的 `to_dicts()` 方法。

---

## 3. `LAB-04` `LocalAuthzPolicyGate` 绕过复现

- **命令**：运行独立脚本 `demos/labs/.tmp_audit/test_authz_bypass.py`，以 `principal="role:east_regional_manager"` 依次调用 `LocalAuthzPolicyGate.authorize_and_execute()`。
- **输出摘要**：

| 测试 SQL | `extract_referenced_tables()` 提取结果 | 门禁决策 (`status`) | `violation_layer` | 返回行数与结果 |
| :--- | :--- | :--- | :--- | :--- |
| `SELECT * FROM "hr_payroll_sensitive"` | `[]` | `ALLOWED` | `LAYER2_ENGINE_EXECUTION` | **返回 2 行**（`EMP-001` 年薪 `180000000`、`EMP-002` 年薪 `65000000` 及 `ssn_plaintext`） |
| `SELECT * FROM sales_orders, hr_payroll_sensitive` | `['sales_orders']` | `ALLOWED` | `LAYER2_ENGINE_EXECUTION` | **返回 10 行**（5 条华东订单 × 2 条敏感薪酬的笛卡尔积泄露） |
| `SELECT * FROM/**/hr_payroll_sensitive` | `[]` | `ALLOWED` | `LAYER2_ENGINE_EXECUTION` | **返回 2 行**（完整泄露 `hr_payroll_sensitive`） |

- **结论**：**确认存在安全绕过缺陷**。v0.1 基于正则 `_TABLE_REF_PATTERN` 的表名抽取无法识别双引号标识符、逗号隐式连接及紧贴关键字的块注释，三条越权 SQL 全部绕过 Layer 1 策略门禁并在 Layer 2 直接返回敏感数据。

---

## 4. `LAB_PLAN.md` 第 3 节其他问题逐项验证

| 第 3 节问题类别 | 验证方式与证据位置 | 实测结论 |
| :--- | :--- | :--- |
| **结论写死** | 检查 `run_all.py:101` 与 `labs/*/run_*.py` | **确认**：`run_all.py` 无条件打印 `[PASS] {lab_id}`；7 个实验脚本均硬编码 `"all_assertions_passed": True`；`run_demo01.py:207-213` 将 `l6_verified_narrative` 和 `l6_stripped_unverified_causal_claims` 写成常量字符串，`378-380` 行将 L1–L3 写死为 `True`。 |
| **因果链缺失** | 检查 `runtime.py:430-434`、`runtime.py:616` | **确认**：`build_bare_schema_context` 返回写死的 `inferred_naive_sql`，`run_lab02.py:77` 直接读取 `vq_net_sales_total_v2`，上下文是否完整并未驱动 SQL 生成器；`VerifiedQueryRegistry.match_and_render`（`runtime.py:616`）在运行时从 `tpl["sql_template"]` 现算 `expected_sql_hash`，直接篡改 fixture 文件无法被检测。 |
| **缺少动手环节** | 运行 `python demos\labs-r1\labs\lab02_catalog_context\run_lab02.py --help` | **确认**：CLI 仅接受 `--output-dir`（除 `run_lab01.py` 内部 `--worker-mode` 外），无教学可调参数。 |
| **资源与平台问题** | 检查 `runtime.py:53-56, 183-186, 1171-1174`、`run_lab01.py:287`、`PYTHONPATH=src:vendor` | **确认**：<br>1) `SQLiteTaskStateStore`、`LocalBackendJobControlPlane`、`AppendOnlyRevisionLedger` 使用 `with self._connect() as conn:`（仅事务上下文，不自动 `close()`），依赖 GC 释放连接；<br>2) `run_lab01.py:287` 使用 `:` 拼接 `PYTHONPATH`；<br>3) 在 Windows PowerShell 中设置 `PYTHONPATH=src:vendor` 后，`sys.path` 解析为单条非法路径 `...\src:vendor`（而非两条路径）；<br>4) Windows 存在 `python3`（本机为 `Python 3.12.10`），但跨平台指南仍存在对 `:` 路径分隔符的依赖。 |
| **覆盖空白** | 检查 `demos/labs-r1/labs/` 目录 | **确认**：仅有 `lab01`–`lab06` 与 `demo01`，无第 10 章（Dataform）、第 11 章（MCP/Skills/ADK/A2A）及第 15 章试点验收实验。 |
