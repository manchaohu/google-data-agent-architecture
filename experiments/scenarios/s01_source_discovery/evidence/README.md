# S01 运行证据

- 代码提交：`6dee0b8712687ea4ecd765b0d8e98cedafef8789`（分支 `labs/r2-s01-source-discovery`，基线 `04de99bc0f2c537dd54d17a4db01e708d673dbaf`）
- 执行方式：把仓库克隆到独立目录，检出上述提交后运行，`acceptance_summary.json` 记录 `working_tree_dirty: false`。控制台日志里的绝对路径是该独立目录。
- 环境：Linux x86_64，Python 3.11.15；原生 duckdb 1.1.3 用 `pip install --target` 装在独立目录并经 `PYTHONPATH` 加载；sqlite 3.40.0。
- 执行时间：2026-11-25（UTC），确切时间见 `*/acceptance_summary.json` 的 `started_at`/`finished_at`。
- 本目录不含数仓文件（`*.duckdb`、`*.sqlite` 被忽略），运行 `run_s01.py` 时会从 `fixtures/` 重新构建。

## 命令与退出码

| 命令 | 退出码 | 结果 | 日志 |
| --- | --- | --- | --- |
| `PYTHONPATH=<duckdb> python3 run_s01.py --clean --out evidence/duckdb` | 0 | 门禁 12/12 通过 | [duckdb_run.console.log](duckdb_run.console.log) |
| `PYTHONPATH=<duckdb> python3 -m unittest discover -s tests -v` | 0 | 15/15 通过 | [duckdb_unittest.console.log](duckdb_unittest.console.log) |
| `python3 run_s01.py --clean --out evidence/sqlite_only`（未装 duckdb） | 0 | 门禁 9/9 通过，G10、G11 条件不足 | [sqlite_only_run.console.log](sqlite_only_run.console.log) |
| `python3 -m unittest discover -s tests -v`（未装 duckdb） | 0 | 14 通过，1 跳过（DuckDB 专属） | [sqlite_only_unittest.console.log](sqlite_only_unittest.console.log) |

## 每个输出目录的内容

| 文件 | 内容 |
| --- | --- |
| `acceptance_summary.json` | 环境、fixtures 摘要、每项检查的状态与明细、退出码 |
| `comparison.md` / `comparison.json` | 四个对照组的评分汇总 |
| `independent_verification.json` | 手写期望、纯 Python 手算、内存 SQLite 独立 SQL 的逐项比对 |
| `counterexamples.json` | 5 个最小反例：错误写法与正确写法的 SQL，以及三处复算结果 |
| `readonly_guard.json` | 只读约束检查的语句与拒绝信息 |
| `determinism.json` / `cross_engine.json` | 重复运行与跨引擎的摘要比对 |
| `deterministic/<策略>/` | `package.json`（接入决策包）、`decision_package.md`（数据源画像与接入建议）、`probes.jsonl`（可重复的探查脚本与结果）、`score.json` |
| `boundary/no_refund_scope/`、`boundary/sql_budget_15/` | 候选流程的两个边界场景 |
| `agent_runs/<运行>/` | 真实 Agent 记录的回放结果、评分和渲染后的决策包（原始记录在 `../agent_runs/`） |

接入决策包首选 [duckdb/deterministic/evidence_driven/decision_package.md](duckdb/deterministic/evidence_driven/decision_package.md)。
