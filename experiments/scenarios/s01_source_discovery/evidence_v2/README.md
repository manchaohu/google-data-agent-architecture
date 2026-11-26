# S01 第二轮运行证据

- 代码提交：`e9749806a5c651ec22f6f02615f8cedd7062ef53`（分支 `labs/r2-s01-acceptance-v2`，首轮基线 `fd9bb42adfb46ac76e03de2516d890f2b41ae61d`）
- 执行方式：把仓库克隆到独立目录，检出上述提交后运行，两份 `acceptance_summary.json` 都记录 `working_tree_dirty: false`。控制台日志里的绝对路径是该独立目录。
- 环境：Linux x86_64，Python 3.11.15；原生 duckdb 1.1.3 用 `pip install --target` 装在独立目录并经 `PYTHONPATH` 加载；sqlite 3.40.0。
- 本目录不含数仓文件（`*.duckdb`、`*.sqlite` 在 `.gitignore` 里），运行时从 `fixtures/` 和 `acceptance/cases/` 重新构建。外部命令链生成的 Agent 工作目录和数仓也已删除，用 `blind_cli.py kit` 可以重新生成；`external_cli.json` 记录了工作目录的文件检查结果（`kit_files_present: true`，`kit_leaks: []`）。
- 首轮证据在 `../evidence/`，没有改动。

## 命令与退出码

| 命令 | 退出码 | 结果 | 日志 |
| --- | --- | --- | --- |
| `PYTHONPATH=<duckdb> python3 run_s01.py --clean --out evidence_v2/duckdb` | 0 | 门禁 17/17 通过 | [duckdb_run.console.log](duckdb_run.console.log) |
| `PYTHONPATH=<duckdb> python3 -m unittest discover -s tests -v` | 0 | 46/46 通过 | [duckdb_unittest.console.log](duckdb_unittest.console.log) |
| `python3 run_s01.py --clean --out evidence_v2/sqlite_only`（未装 duckdb） | 0 | 门禁 14/14 通过，G10 与 G11 条件不足 | [sqlite_only_run.console.log](sqlite_only_run.console.log) |
| `python3 -m unittest discover -s tests -v`（未装 duckdb） | 0 | 45 通过，1 跳过（DuckDB 专属） | [sqlite_only_unittest.console.log](sqlite_only_unittest.console.log) |
| `PYTHONPATH=<duckdb> bash blind_test_demo.sh` | 0 | 未见数据源 src_c 的盲测链 7 步全部符合预期 | [blind_test_demo.console.log](blind_test_demo.console.log) |

## 门禁检查

| 编号 | 检查 | DuckDB 1.1.3 | 仅 SQLite |
| --- | --- | --- | --- |
| G01 | 手写期望、纯 Python 手算、内存 SQLite 三方一致（12 项） | 已通过 | 已通过 |
| G02 | 只读约束（6 项） | 已通过 | 已通过 |
| G03 | 候选流程：技术接入、正式发布（含原因）、必问澄清、整组金额、连接、断言全部通过 | 已通过 | 已通过 |
| G04 | 贷项税基无法判定：阻塞正式发布，技术接入仍可有条件通过 | 已通过 | 已通过 |
| G05 | 评分能识别规则扫描基线的缺陷 | 已通过 | 已通过 |
| G06 | 边界：缺退款/贷项表，两个决策都阻塞，不出金额 | 已通过 | 已通过 |
| G07 | 边界：SQL 预算不足，两个决策都阻塞，不出金额 | 已通过 | 已通过 |
| G08 | 5 个最小反例三处复现 | 已通过 | 已通过 |
| G09 | 确定性：重复运行摘要一致 | 已通过 | 已通过 |
| G10 | 跨引擎：DuckDB 与 SQLite 决策包一致 | 已通过 | 条件不足 |
| G11 | 首轮 Agent 记录回放（run01 40/40，run02 29/29） | 已通过 | 条件不足（跨方言 39/40、24/29） |
| G12 | 评分回归套件 24/24 | 已通过 | 已通过 |
| G13 | 税基已确认：仍阻塞，原因只有业务线映射 | 已通过 | 已通过 |
| G14 | 外部评分与盲测命令链 10/10 步退出码符合预期 | 已通过 | 已通过 |
| G15 | 标准答案金额表与独立手算逐字一致 | 已通过 | 已通过 |
| G16 | 首轮原始记录未被修改（77 个 git 跟踪文件摘要一致） | 已通过 | 已通过 |

## 文件

| 路径 | 内容 |
| --- | --- |
| `duckdb/comparison.md` | 对照表：规则扫描、候选流程、税基已确认运行、首轮两次 Agent 的第二轮重评分 |
| `duckdb/regression_cases.json` | 24 个评分回归用例，每条检查的期望与实际 |
| `duckdb/external_cli.json` | 外部命令链每一步的命令、退出码、期望退出码 |
| `duckdb/deterministic/evidence_driven/decision_package.md` | 接入决策包（数据源画像、技术接入、正式发布、条件试算、澄清问题） |
| `duckdb/deterministic/evidence_driven_memo_tax_confirmed/` | 贷项税基已确认的运行：决策包、探查日志、评分 |
| `duckdb/deterministic/rule_scan/` | 基线（规则式扫描）决策包与评分 |
| `duckdb/agent_runs/*/score_v2.json` | 首轮真实 Agent 记录在第二轮评分下的报告（含每个澄清问题的原文匹配） |
| `duckdb/boundary/` | 缺退款表、SQL 预算不足两个边界场景 |
| `duckdb/external_cli/` | 未见数据源 src_c 的候选流程与基线的决策包、探查日志、评分报告 |
| `duckdb/acceptance_summary.json` | 环境、每项检查的状态与明细、退出码 |
