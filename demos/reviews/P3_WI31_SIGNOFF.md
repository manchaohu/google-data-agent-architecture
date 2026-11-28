# WI-31 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-31（LAB-08），提交 `dbbb5e8`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-08 规格卡；`demos/labs/PLAN_FEEDBACK.md` FB-15 正文与「规划方确认」；`demos/EXECUTION_PROMPTS.md` 提示词 WI-31 第二步
> 结论：**WI-31 签收。**

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=14, PASS=14, FAIL=0, SKIP=0`（9163.1 ms；LAB-08 4.94 ms，66/66）；`unittest` 152/152（83.794s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=14, PASS=11, FAIL=0, SKIP=3`（2734.34 ms；LAB-08 `[PASS]` 66/66，3.75 ms；LAB-10、LAB-11、LAB-12 `[SKIP]`）；`unittest` 152 项，`skipped=28`（45.624s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=14, PASS=14, FAIL=0, SKIP=0`（18769.46 ms；LAB-08 15.57 ms，66/66）；`unittest` 152/152（199.275s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=14, PASS=11, FAIL=0, SKIP=3`（2132.47 ms；LAB-08 `[PASS]` 66/66，58.0 ms；同样只跳过 LAB-10、LAB-11、LAB-12）；`unittest` 152 项，`skipped=28`（58.526s）。
- 提交 `dbbb5e8` 只改 `demos/labs/` 下 6 个文件。`fixtures/`、`benchmarks.py`、`contracts.py`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。没有调用 Google API，也没有调用大模型。
- `required_capabilities = ("sqlglot",)`。降级层整项运行 LAB-08。分区门禁用 sqlglot 解析，不执行那三条 SQL。

## 2. FB-15 核对

金额来自 `compute_period_metrics`。订单行是 `sales_orders` 拼上 `test_account_orders`，退款用 `refund_events_s1`。窗口 2 的差额由种子里的 `L8_TEST` 加总后再与 `q3_v2_net_s1_minor` 相加。契约在实验模块的 `Lab08TaskContract` 里。JSON Patch 只实现 `add` 和 `replace`。

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 三次措辞分别等于 `q3_gross_minor`、`q3_v1_discounted_minor`、`q3_v2_net_s1_minor` | `mechanism.metric_disambiguation` | 一致 |
| 窗口 4 的基线等于 `q3_v2_net_s1_minor`；窗口 2 的基线等于该值加 `L8_TEST` 的 15000，即 38000。机制两个窗口都保持净额 | `baseline.chat_window_baseline` 与 `mechanism.chat_window_contract` | 一致 |
| 拒答与澄清的 `compute_calls` 为 0。组织默认走 `CONVERGE_WITH_DEFAULTS`，回显 `net_sales_v2` 和 `is_test_account = FALSE`。缺时间窗原因码 `MISSING_TIME_WINDOW`。完整条件走 `DIRECT_EXECUTE` | `mechanism.four_state_routing` | 一致 |
| 下钻：`task_id` 不变，`revision_no` 为 1，`attempt_id` 为 2，金额等于 `q3_east_rls_s1_minor`。换口径：`revision_no` 为 2，`attempt_id` 回到 1，金额等于 `q3_v1_discounted_minor`，不带华东过滤。改表：原任务 `HANDED_OFF`，`compute_calls` 为 0，新任务 `T_LAB08_ENG` | `mechanism.contract_patching`。三次追问各自从初始契约出发 | 一致 |
| 语法错误基线 4 次，机制 3 次且状态 `REPAIR_EXHAUSTED`。权限错误机制停在第 1 次，`next_rewrite_triggered` 为 false，原因码 `REJECTED_BY_AUTH`；基线为 2 次。口径冲突走 `HUMAN_HANDOFF`，候选是 `discounted_v1` 与 `net_sales_v2`，不选定金额 | `mechanism.three_track_failure` 与 `baseline.three_track_baseline` | 一致 |
| `DATE(create_time)` 为 `FUNCTION_WRAP`，缺时间谓词为 `MISSING_PARTITION_FILTER`，两者 `dry_run_calls` 为 0。绿区放行且 `maximum_bytes_billed` 为 10737418240。黄区警告不熔断。红区原因码 `DRY_RUN_EXCEEDED_BUDGET`，`compute_calls` 为 0 | `mechanism.partition_gate_and_dry_run` | 一致 |
| 完整目录对「2026Q3 销售额」澄清。只留 `net_sales_v2` 时 `DIRECT_EXECUTE`，`false_unique` 为 true，`registered_count` 为 1，金额仍是净额 | `boundaries.catalog_omission_boundary` | 一致 |
| CLI 数字来自该次命令 | `test_15`：默认澄清且计算次数 0；`--org-default net_sales_v2` 收敛且金额等于 `q3_v2_net_s1_minor`；`--history-window 2` 基线 38000、机制等于净额 | 一致 |

## 3. 不阻断的观察

基线把歧义词「销售额」也当成命中，并取目录第一条 `gross_sales`。FB-15 写的是基线只看专用同义词。机制对这句仍走澄清，三次专用措辞的金额不受影响。下钻金额的 `region="EAST"` 与补丁字符串并排写入，不是从补丁文本解析出来的；换口径那条单独检查了没有串入 `region = EAST`。`LAB-04` 在原生层 186 条断言、降级层 185 条，与先前复核相同，不是本工作项的缺陷。

## 4. 仍留在后续阶段

下一工作项是 WI-32（LAB-14）。第 12.4 节没有它的关键值，先写提案，确认前不实现。LAB-15、LAB-16 同样先提案。DEMO-02 仍是 WI-41。GitHub Actions 仍是已配置、未运行。
