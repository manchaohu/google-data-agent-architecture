# WI-20 签收记录

> 签收日期：2026-11-27
> 签收范围：WI-20 与 WI-20a，最后一次提交 `46e070f`
> 依据：`demos/reviews/P2_WI20_REVIEW.md` 第 8 节
> 结论：**WI-20 签收。** W-1 至 W-7 全部关闭。WI-21、WI-22、WI-41 可以开始。下一工作项是 WI-21（LAB-11），一次只做一个。

## 1. 复核依据

- 规划方复跑四个组合，原有 7 个实验全部 `PASS=7, FAIL=0, SKIP=0`：
  - Windows 原生（`demos/labs/.venv`，`duckdb==1.1.3`）：`run_all` 7/7；`unittest` 100/100。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` 7/7；`unittest` 100 项，`skipped=12`。
  - WSL 原生（`~/.venvs/data-agent-labs`，`duckdb==1.1.3`）：`run_all` 7/7；`unittest` 100/100。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` 7/7；`unittest` 100 项，`skipped=12`。降级跳过的是依赖 DuckDB schema 的模拟器测试，并输出原因。
- 提交 `46e070f` 只改 `demos/labs/`。`seed_orders_refunds.json`、`demos/labs-r1/`、`book/`、`experiments/` 未改。该提交之前的 `7730a89` 是规划方自己写入的复核与规划，不属于执行方改动。
- 第 12.4 节关键值未被修改。模拟器仍未注册为实验，未加入 `run_all`。

## 2. 手算核对

L4 两笔已清算退款为 800 分与 1200 分，发生于 `2026-10-01T14:20:00Z` 与 `2026-10-02T09:15:00Z`。run 2 的 `as_of_date` 为 `2026-10-17`。

| 配置 | 窗口起点 | 手算 | 测试断言 | 结论 |
| :--- | :--- | :--- | :--- | :--- |
| `lookback_days = 3` | `2026-10-14 00:00Z` | 两笔都早于起点，0 行；Q3 保持 S0 的 25000 | `test_18`：0 行 / 25000 | 一致 |
| `lookback_days = 30` | `2026-09-17 00:00Z` | 两笔都落入窗口，2 行；25000 − 2000 = 23000 | `test_18`：2 行 / 23000 | 一致 |
| `lookback_days = 3` + `fullyRefresh` | 不过滤 | 全量 SQL 纳入全部已清算退款，2 行 / 23000 | `test_18`：2 行 / 23000 | 一致 |

默认 `vars`（`as_of_date = 2026-10-03`，`lookback_days = 3`）的窗口起点是 `2026-09-30`，两笔 L4 退款仍在窗口内。`test_06` / `test_07` 仍为并行脏读 31000、`INSERT INTO` 重跑 21000、`uniqueKey` MERGE 重跑 23000。`test_18` 的期望来自 `compute_all_benchmarks()` 与测试内按 `occurred_at` 筛选，再与 SQL 结果对照。

## 3. 签收清单

| 条件 | 结论 | 核对依据 |
| :--- | :--- | :--- |
| W-1 | 已关闭 | `from_project_defaults()` 按字段合并，`None` 表示未设置。`test_11` 覆盖“只改 vars 时保留 `tablePrefix` / `schemaSuffix`”和“显式 `schemaSuffix=pr88` 覆盖项目值” |
| W-2 | 已关闭 | `InvocationConfig` 已无 `depend_on_dependency_assertions`。门禁只留在动作级 `config`。关闭门禁的测试在内存深拷贝上改动作配置，不改 fixture |
| W-3 | 已关闭 | `${when(incremental(), ...)}` 只允许 incremental 动作。编译结果同时保存全量 SQL 与增量 SQL。目标表不存在或 `fullyRefresh` 时用全量 SQL，否则用增量 SQL。`fct_refunds_incremental` 的描述与 SQL 一致 |
| W-4 | 已关闭 | `test_09` 不再断言实验总数，只断言注册表中没有模拟器条目 |
| W-5 | 已关闭 | `(a)`–`(f)` 分别由 `test_13` 至 `test_18` 覆盖。整 24 小时按 `>= expires_at` 判过期，README 标注为 [D1] |
| W-6 | 已关闭 | README 写明 `DELETE + INSERT` 与真实 MERGE 的三处差异。重复键在改动目标表之前失败，原因码 `MERGE_DUPLICATE_SOURCE_KEY`；`test_19` 断言目标行保持 `{(1,100), (2,200)}` |
| W-7 | 已关闭 | README 第 3 节列出教学反例开关并注明真实 Dataform 无对应字段。`expired_rejected` 已删除 |
| 共享 fixture 登记 | 已关闭 | STATUS 的 WI-20a 条目按第 12.2 节第 7 条登记了 `mini_dataform_project.json` 的 SQL、描述和 `late_arrival_scenario` |
| FB-08 | 已关闭 | 状态已标为“已确认（见 `P2_WI20_REVIEW.md` 第 4 节）” |
| 第 12.4 节回刷窗口 | 已关闭 | `test_18` 断言 0/25000、2/23000、2/23000 |

## 4. FB-09 结论

| 事项 | 结论 |
| :--- | :--- |
| `CompilationAction.full_refresh_sql` / `incremental_sql` | 确认。这是 W-3 要求的两套 SQL |
| `ActionExecutionRecord.error_code` 回填到动作记录和调用结果 | 确认。原因码需要有落点，公开编译入口没有旁路开关 |
| 原因码 `UNDEFINED_VAR`、`INVALID_INCREMENTAL_MACRO`、`INVALID_WHEN_MACRO` | 确认。前两个对应 W-5(a) 与 W-3；第三个用于非法 `when()` 语法 |
| `late_arrival_scenario` 的 JSON 结构 | 确认。字段覆盖第 5 节要求的运行时刻、`as_of_date`、快照和 `ingested_at` 改写，且只在加载本场景时改写 |

## 5. 仍留在后续工作项

`P2_WI20_REVIEW.md` 第 7 节的延后项不在本次签收范围：dry-run / 爆炸半径、增量退化告警、声明源表、纯编译测试在降级层运行，归 WI-21；WAP、view / operations 快照、MERGE 回滚与多列键等，归 WI-22。GitHub Actions 仍是已配置、未运行。
