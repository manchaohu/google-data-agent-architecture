这是教学用模拟器，不兼容真实 Dataform；动作级 `dependOnDependencyAssertions` 不是 `InvocationConfig` 字段；本地视图切换不是 BigQuery 表交换，也不是 Dataform `ReleaseConfig`；`Cancel` 不会回滚已完成步骤；本地快照表只是 Time Travel 的近似。

# LAB-12：断言门禁、部分失败与恢复

> **核心问题**：工作流跑到一半失败了，取消它能回滚吗？断言失败之前，下游读到脏数据了吗？  
> **对应章节**：Ch08 (8.4)、Ch10 (10.4–10.6, 图 10-2, 表 10-1 断言前置与 WAP)  
> **证据等级**：断言依赖语义、动作状态机与 `Cancel != Rollback` 来自 `[G1]`；WAP 原子视图切换与指针回退、表/视图快照恢复与清理为 `[D1]`；所有金额均来自本地 DuckDB SQL 计数，并与纯 Python 独立基准核对。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> 本实验依赖原生 DuckDB 多 Schema 与事务性视图切换；在 `DATA_AGENT_ENGINE=compat` 降级模式下，`run_all.py` 与本实验脚本会明确标记 `SKIP` 并说明原因。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab12_assertion_gate_recovery\run_lab12.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab12_assertion_gate_recovery/run_lab12.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：并行断言脏读、`INSERT` 重复与 `Cancel != Rollback`）

- **做了什么**：
  1. 基线一：内存中深拷贝 fixture，将 `dws_warehouse_daily_net_sales` 的动作级 `dependOnDependencyAssertions` 改为 `false`，在 `S1` 基础上注入 `dirty_rows_injection`（`5000 + 3000`）。
  2. 基线二：使用 `incremental_write_mode = "insert"` 在第 3 步失败后原样重跑，并与 `uniqueKey = ["refund_id"]` MERGE 对照。
  3. 基线三：执行至第 3 步调用 `cancel_at_step = 3` 取消，不调用快照恢复。
- **观察到的错误结果**：
  - 基线一：`assert_settlement_quality` 报 `FAILED`（`2` 条违规），但 `dws_warehouse_daily_net_sales` 并行运行并 `SUCCEEDED`，吸收两条脏记录，Q3 净额虚增至 `31000`（`fct_order_settlement` 中 `order_id IS NULL` 为 `2` 条）。
  - 基线二：`INSERT INTO` 重跑导致 `fct_refunds_incremental` 翻倍为 `4` 行、Q3 净额错扣为 `21000`（MERGE 对照保持 `2` 行、`23000`）。
  - 基线三：调用状态为 `CANCELLED`，第 3–5 步 `CANCELLED`，但第 2 步 `fct_refunds_incremental` 为 `SUCCEEDED` 且写入的 `2` 行永久保留在库中（`Cancel != Rollback`）。
- **根因**：DAG 内部未开启断言依赖时，断言与下游并行；增量表无去重合并时重跑会重复追加；分布式工作流不是单体 ACID 事务。

### 2.2 机制（断言门禁、WAP 指针切换/回退、回刷窗口与快照恢复）

- **做了什么**：
  1. 机制一：保持动作级 `dependOnDependencyAssertions = true`，脏行下 `dws` 置为 `SKIPPED`（`rows_affected = 0`，表未建）；先成功跑通干净 S1 再注入脏行重跑，虽然 `fct_order_settlement` 已有 `2` 条 `order_id` 为空行，但 `dws` 仍保持 `23000`。
  2. 机制二（WAP 与迟到退款场景 `[D1]`）：先发布干净 S1 至 `pub_commerce.fct_order_settlement`（`generation = 1`，Q3 = `23000`，空 `order_id` = `0`）；再向 `dwd_commerce_wap.fct_order_settlement_staging` 写入脏行并触发断言失败，切换事务不启动，`generation` 仍为 `1`，对外视图保持 `23000` / `0` 空行。随后在 `late_arrival_scenario`（run 1 S0 → run 2 迟到 15 天 S1）下：发布 `lookback_days = 3` 得 `0` 行、`25000`；发布 `lookback_days = 30` 得 `2` 行、`23000`（`generation + 1`）；回退指针后对外视图切回 `25000`；`lookback_days = 3` 加 `fullyRefresh` 得 `2` 行、`23000`。
  3. 机制三（视图/operations 快照恢复与清理 `[D1]`）：替换 `stg_sales_orders` 视图后通过保存的 `view_definition` 恢复原查询结果；`operations` 删除目标表 1 行后通过 `restore_snapshot` 找回，再调用 `drop_snapshots(invocation_id)` 清理 `_mini_dataform_snapshots` 副本且不影响已恢复的目标表。
- **验证结果**：全部指标与 `LAB_PLAN.md` 第 12.4 节及纯 Python 基准完全一致。

### 2.3 边界（仅靠内部断言门禁防不住外部直查）

- **构造的边界场景**：不走 WAP、只开启 `dependOnDependencyAssertions = true`，当脏数据写入后直接查询物理 `fct_order_settlement` 表；对比走 WAP 且断言失败时查询对外视图 `pub_commerce.fct_order_settlement`。
- **机制的局限**：
  - `dependOnDependencyAssertions = true` 只保护 Dataform DAG 内部的下游（`dws`），**无法保护直接查询物理上游表的外部消费者**（物理 `fct_order_settlement` 仍含 `2` 条 `order_id` 为空脏记录）；只有配合 WAP 对外视图门禁才能将外部查询暴露的空 `order_id` 压回 `0`。
  - 本模拟器的动作前表/视图快照只是 BigQuery 7 天 Time Travel 的本地近似，不具备存储引擎历史版本查询能力。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 开启断言门禁 `--depend-on-assertions` | `python labs/lab12_assertion_gate_recovery/run_lab12.py --depend-on-assertions --json` | `interactive_cli_run.assertion_gate_run.dws_status = "SKIPPED"`，`dws_rows_affected = 0`，`dws_table_exists = 0`（关闭时为 `SUCCEEDED`、`31000`） |
| 练习 2 | 第 3 步注入故障 `--fail-at 3` | `python labs/lab12_assertion_gate_recovery/run_lab12.py --fail-at 3 --json` | `interactive_cli_run.fail_at_run.invocation_status = "FAILED"`，`fct_refunds_incremental = "SUCCEEDED"`，`fct_order_settlement = "FAILED"`，下游 `SKIPPED` |
| 练习 3 | 回刷窗口改 30 天 `--lookback-days 30` | `python labs/lab12_assertion_gate_recovery/run_lab12.py --lookback-days 30 --json` | `interactive_cli_run.late_arrival_run2.incremental_rows = 2`，`dws_q3_net_minor = 23000`（3 天默认窗口下为 `0` 行、`25000`） |
| 练习 4 | 3 天窗口强制全刷 `--lookback-days 3 --full-refresh` | `python labs/lab12_assertion_gate_recovery/run_lab12.py --lookback-days 3 --full-refresh --json` | `interactive_cli_run.late_arrival_run2.incremental_rows = 2`，`dws_q3_net_minor = 23000` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1]` 动作级 `dependOnDependencyAssertions = true` 能阻止 DAG 内部下游消费脏数据，但不能阻止外部直查物理上游表；配合 WAP 才能守住外部消费契约。
  - `[D1]` `Cancel` 不会回滚已完成步骤；幂等增量键、发布指针回退与动作前快照恢复各自解决不同层面的故障。
  - `[D1]` 3 天回刷窗口会漏掉迟到 15 天的退款（`25000`），扩大窗口至 30 天或 `fullyRefresh` 可完整补回（`23000`）。
- **本实验不能证明**：
  - 本地 DuckDB `CREATE OR REPLACE VIEW` 与指针表切换**不是** Google Cloud BigQuery 物理表交换或 Dataform `ReleaseConfig`（`[U]`）。
  - 动作前 `_mini_dataform_snapshots` 副本只是 Time Travel 的近似，不代表生产存储的多版本实现。
  - 动作级 `dependOnDependencyAssertions` 不是 `InvocationConfig` 字段。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：本实验不使用模型规则桩，故障与脏数据由固定测试夹具副本与确定性执行控制参数触发。
- **模拟量（`[SIMULATED]`）**：`wap_and_late_arrival` 与 `snapshot_restore_and_cleanup` 载荷带 `[SIMULATED]` 标记，用于本地模拟 WAP 原子发布指针切换及 Time Travel 恢复；实际销售额与行数均由 DuckDB SQL 计数产生并与纯 Python 基准核对。
- **模拟器声明**：本实验复用的 `mini_dataform` 为教学用受限子集模拟器，不兼容真实 Dataform。
