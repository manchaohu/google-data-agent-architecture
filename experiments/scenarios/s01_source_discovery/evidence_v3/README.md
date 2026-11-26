# S01 第三轮运行证据

- 代码提交：`2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`（分支 `labs/r2-s01-acceptance-v3`，第二轮基线 `1959260670722c218f485e6e11d6b7d72ef14198`）。**评分冻结的提交就是它**：`scoring_freeze.json` 记录的 9 个评分文件摘要在该提交下一致。
- 执行方式：克隆仓库到独立目录，检出上述提交后运行，两份 `acceptance_summary.json` 都记录 `working_tree_dirty: false`。控制台日志里的绝对路径是该独立目录。
- 环境：Linux x86_64，Python 3.11.15；原生 duckdb 1.1.3 用 `pip install --target` 装在独立目录并经 `PYTHONPATH` 加载；sqlite 3.40.0。
- 首轮证据 `../evidence/`、第二轮证据 `../evidence_v2/` 没有改动。数仓文件和外部命令链生成的 Agent 工作目录已删除，用 `blind_cli.py kit` 可重新生成。

## 命令与退出码

| 命令 | 退出码 | 结果 | 日志 |
| --- | --- | --- | --- |
| `PYTHONPATH=<duckdb> python3 run_s01.py --clean --out evidence_v3/duckdb` | 0 | 门禁 17/17 通过（评分回归 35/35，外部命令链 14/14 步） | [duckdb_run.console.log](duckdb_run.console.log) |
| `PYTHONPATH=<duckdb> python3 -m unittest discover -s tests -v` | 0 | 53/53 通过 | [duckdb_unittest.console.log](duckdb_unittest.console.log) |
| `python3 run_s01.py --clean --out evidence_v3/sqlite_only`（未装 duckdb） | 0 | 门禁 14/14 通过，G10、G11 条件不足 | [sqlite_only_run.console.log](sqlite_only_run.console.log) |
| `python3 -m unittest discover -s tests -v`（未装 duckdb） | 0 | 52 通过，1 跳过（DuckDB 专属） | [sqlite_only_unittest.console.log](sqlite_only_unittest.console.log) |
| `PYTHONPATH=<duckdb> bash blind_test_demo.sh` | 0 | src_c 盲测链 7 步全部符合预期 | [blind_test_demo.console.log](blind_test_demo.console.log) |
| `python3 freeze_manifest.py --check` | 0 | 评分文件与冻结清单一致 | [freeze_check.console.log](freeze_check.console.log) |

## 与第二轮相比新增的检查

- `duckdb/regression_cases.json` 的 R25 到 R35：空泛提问、人工复核、声明交付却没交金额、`NONE` 的边界、试算维度标注。
- `duckdb/external_cli.json`：外部命令链从 10 步增加到 14 步，新增复核模板、要求复核但没有记录（应不通过）、复核全部接受（应通过）、复核者拒绝一条（应不通过）。
