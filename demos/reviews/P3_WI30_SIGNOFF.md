# WI-30 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-30（LAB-07），提交 `0d1a173`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-07 规格卡；`demos/labs/PLAN_FEEDBACK.md` FB-14 正文与「规划方确认」；`demos/EXECUTION_PROMPTS.md` 提示词 WI-30 第二步
> 结论：**WI-30 签收。**

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=13, PASS=13, FAIL=0, SKIP=0`（10112.37 ms；LAB-07 1.34 ms，46/46）；`unittest` 142/142（109.470s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=13, PASS=10, FAIL=0, SKIP=3`（2803.57 ms；LAB-07 `[PASS]` 46/46，1.65 ms；LAB-10、LAB-11、LAB-12 `[SKIP]`）；`unittest` 142 项，`skipped=28`（58.734s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=13, PASS=13, FAIL=0, SKIP=0`（13560.84 ms；LAB-07 0.92 ms，46/46）；`unittest` 142/142（180.922s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=13, PASS=10, FAIL=0, SKIP=3`（3112.21 ms；LAB-07 `[PASS]` 46/46，0.89 ms；同样只跳过 LAB-10、LAB-11、LAB-12）；`unittest` 142 项，`skipped=28`（54.461s）。
- 提交 `0d1a173` 只改 `demos/labs/` 下 6 个文件。`fixtures/`、`benchmarks.py`、`catalog_context.py`、`labs/lab03_metrics_verified_queries/`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。没有调用 Google API。
- `required_capabilities = ()`。降级层整项运行 LAB-07，没有整项 SKIP。

## 2. FB-14 核对

目录状态在实验模块的 `SimulatedCatalogStore` 里，标 `[SIMULATED]`。条数和字段从写后状态数出。Entry 上没有 `etag` / `ifMatch`。实验本体写死五段，三个 CLI 参数只进入 `interactive_cli_run`。

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 基线整份替换后契约只剩 `evidence_ref = checks/order-grain/run-18`；机制先读再合并，四个键都在，前三个保持初始值 | `baseline.partial_field_replacement` 与 `mechanism.read_merge_write` | 一致 |
| `unit-spec` 写前写后都是 1 条，`unit = CNY_MINOR_CENTS` | 同一段的 `unit_spec_count` / `unit_spec` | 一致 |
| 扫描 `3/50`、`full_coverage_confirmed = false`。基线剩余 3 条且都是 `restricted`，删除 47 条。机制剩余 50 条，前 3 条 `restricted`，其余 47 条 `internal` | `baseline.range_deletion_unsafe` 与 `mechanism.safe_range_and_ownership` | 一致 |
| `W_request` 在 50 个分类键之外加上根路径 `usage-contract`。拒绝码 `WRITE_SET_OUTSIDE_OWNERSHIP`，删除 0 条，50 条仍是 `internal`，契约四个字段保持初始值 | 所有权分支在 `patch_entry` 之前返回 | 一致 |
| `orderz`：基线 `allowMissing=true` 时条目数 2，原条目四个字段不变；机制 `allowMissing=false` 时 `NOT_FOUND`，条目数 1 | `baseline.ghost_entry_created` 与 `mechanism.allow_missing_false` | 一致 |
| A 然后 B。基线 `domain_scope = finance_close` 且 `evidence_ref` 仍是 `run-17`。机制按增量合并，`evidence_ref` 为 `run-18`，`grain` 与 `rule_ref` 仍是初始值 | `baseline.concurrent_lost_update` 与 `mechanism.single_writer_delta_queue` | 一致 |
| 只 PATCH `orders` 后，概念条目和查询模板的内容哈希与写前相同，`changed_object_count = 1`，`companion_consistent = false` | `boundaries.single_object_patch_boundary`。哈希由 `canonical_sha256` 对写前、写后各算一次 | 一致 |
| CLI 数字来自该次命令 | `test_14`：`--scan-coverage 3/50` 基线剩余 3、机制剩余 50；默认原因码 `NOT_FOUND`、条目数 1；`--concurrent-writers 2` 基线 `run-17`、机制 `run-18` 且 `domain_scope = finance_close`；另一次 `--allow-missing` 条目数 2 且存在 `orderz` | 一致 |

## 3. 不阻断的观察

分类路径和 `unit-spec` 路径被收成一条 map 键，例如 `demo.us-central1.data-classification@Schema.col_01`。删除范围、剩余条数和所有权比较都按这组键计算，与 FB-14 的条数一致。单写者队列是进程内按 A 然后 B 排空，不是两个操作系统线程。子进程用两次命令覆盖了三个 CLI 行为；实验本体断言了前 3 条为 `restricted`，子进程测试没有再读 `mechanism_restricted_count`。`LAB-04` 在原生层 186 条断言、降级层 185 条，与先前复核相同，不是本工作项的缺陷。

## 4. 仍留在后续阶段

下一工作项是 WI-31（LAB-08）。第 12.4 节没有它的关键值，先写提案，确认前不实现。LAB-14、LAB-15、LAB-16 同样先提案。DEMO-02 仍是 WI-41。GitHub Actions 仍是已配置、未运行。
