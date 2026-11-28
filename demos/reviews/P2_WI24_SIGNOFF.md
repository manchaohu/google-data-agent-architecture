# WI-24 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-24（LAB-09），提交 `11f1667`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-09 规格卡；`demos/labs/PLAN_FEEDBACK.md` FB-13 规划方确认节
> 结论：**WI-24 签收。** 下一工作项是 WI-25（LAB-10）。第 12.4 节已经锁定 LAB-10 的关键值，可以跳过提案，直接实现。

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=11, PASS=11, FAIL=0, SKIP=0`（8158.55 ms；LAB-09 75.65 ms，58/58）；`unittest` 133/133（69.975s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=11, PASS=9, FAIL=0, SKIP=2`（3219.1 ms；LAB-11 与 LAB-12 `[SKIP]`，LAB-09 71.76 ms，58/58）；`unittest` 133 项，`skipped=25`（42.313s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=11, PASS=11, FAIL=0, SKIP=0`（12232.94 ms；LAB-09 16.82 ms，58/58）；`unittest` 133/133（141.727s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=11, PASS=9, FAIL=0, SKIP=2`（1661.96 ms；LAB-11 与 LAB-12 `[SKIP]`，LAB-09 16.71 ms，58/58）；`unittest` 133 项，`skipped=25`（43.399s）。
- 提交 `11f1667` 只改 `demos/labs/` 下 7 个文件。`benchmarks.py`、`fixtures/`（含 `stream_events.jsonl`）、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。第 12.4 节未被修改。
- 降级层跑完整个 LAB-09，没有因缺少 `native_duckdb` 而整项 `SKIP`。

## 2. FB-13 确认节核对

`test_01` 从一次真实 `Lab09StreamingEvidenceCompleteness().run()` 的报告取值。分页总额、分季合计与环比来自行求和，再与 `qoq_s1`、`q3_v2_net_s0_minor` 对照。`sql_b` 没有被执行。

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 基线把 `sql_a` 绑到 `bq_job_J7`；机制用规范化 AST 把 `sql_b` 标为 `VERIFIED` / `JOB_QUERY_MATCH`，`sql_a` 保持 `DISCARDED_CANDIDATE` | `baseline.positional_matching` 与 `mechanism.ast_reconciliation`。只差空白或注释时字节比较为假、AST 比较为真；漏掉 `sales_refunds` 时 AST 比较为假 | 一致 |
| 截断 3 行求和 35000；拉齐 5 行等于 `totalRows`，末页 `pageToken` 为空，总额 50000，且 35000 < 50000；Q2 27000、Q3 23000 | `baseline.truncated_sum` 与 `mechanism.paginated_completeness`。3,000,000 只出现在 `[SIMULATED]` 元数据里 | 一致 |
| 尾部错误为 `TRANSPORT_FAILED`，不发布，交付物 0 条；同一 `(T_LAB09_PUB, 1)` 发布两次后仍为 1 条；观察节点保持 5，原摘要不变，关联边版本为 2 | `mechanism.two_stage_gate_and_ledger`。重复插入走 `INSERT OR IGNORE` | 一致 |
| `"9000" > "18000"` 为真，基期 0 捕获 `ZeroDivisionError`；整数比较为假；差额 -4000、环比 -14.81%；A/B/C 为 -1000 / -11.11%、-8000 / -44.44%、5000 / `N/A_ZERO_BASE`；三项之和为 -4000 | `baseline.string_and_zero_div` 与 `mechanism.deterministic_qoq_python`。百分比由行上的整数分和 `Decimal` 算出，再对上 `qoq_s1` | 一致 |
| 同一 SQL 两个作业标为 `AMBIGUOUS`，采信最后一个完结且无错误的 `bq_job_J8`（Q3 23000）；`J7` 的 S0 里 Q3 的 B 为 12000、Q3 为 25000 | `mechanism.dual_job_disambiguation`。选择来自 `DONE` 且 `errorResult is None` 的最后一项。没有「J8 失败回退 J7」的测试 | 一致 |
| 无作业句柄时 `job_metadata_unobserved`，`jobs_get_calls` 为 0，标签 `STREAM_VISIBLE_ONLY` 低于 `JOB_VERIFIED_FORMAL`；`PERMISSION_DENIED` 停在第 1 段 | `boundaries`。`1 < 2` 只作本地次序 | 一致 |

`test_02` 用同一份报告做五组反事实：绑定 `sql_a` 对 `sql_b`，截断 35000 对拉齐 50000，尾部错误下发布对不发布，字符串比较为真对整数比较为假，`J7` 的 Q3 25000 对 `J8` 的 Q3 23000。CLI 子进程 `test_12` 覆盖 `--truncate-at` 1/2/3/4、`--inject-trailer-error` 与 `--attempts 3`，数字来自该次命令的 `interactive_cli_run`。

## 3. 不阻断的观察

只追加账本通过 `ctx.open_sqlite` 建表，原生层和降级层都写 SQLite。确认节允许这样做。实验本体的第 1 段用两次 `generatedSql`（`sql_a` 再 `sql_b`）；三次尝试并且在第 3 段绑定，只出现在 `interactive_cli_run`。本地次序 `1 < 2` 有断言，README 首段写明它不是书里的等级分。`LAB-04` 在原生层 186 条断言、降级层 185 条，与先前复核相同，不是本工作项的缺陷。

## 4. 仍留在后续工作项

下一工作项是 WI-25（LAB-10）。第 12.4 节已经给出错误定义返回 25000、`invented_column` 在 `EXPLAIN` 失败，可以跳过提案。DEMO-02 仍是 WI-41。GitHub Actions 仍是已配置、未运行。
