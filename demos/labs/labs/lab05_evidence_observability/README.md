# LAB-05：运行观测与成本防重账

> **核心问题**：怎么把一次回答追溯到具体作业？成本为什么会被算两遍？  
> **对应章节**：Ch09 (9.1–9.4, 9.6)、Ch13 (13.1–13.5，第 13.2.2 节防重账与三栏式成本账本，图 13-2)  
> **证据等级**：`[G1]` `INFORMATION_SCHEMA.JOBS` 中 `SCRIPT` 父作业已包含子作业用量、导出表 `session_id` 单轮粒度与 Audit Logs 默认遮蔽规则；`[D1]` `task_id / attempt_id / job_id` 关联键、`job_labels` 注入、口径 A/B 防重账与预算熔断；`[U]` 云端真实 Slot 争用、共享容量分摊及实际计费账单金额

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不调用 Google Cloud，不调用任何大模型 API。

**Windows PowerShell**：

```powershell
cd demos\labs
python labs\lab05_evidence_observability\run_lab05.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab05_evidence_observability/run_lab05.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：常见错误做法）

- **做了什么**：
  1. 使用 `UnlinkedTurnLoggerStub` `[STUB]` 模拟只保留单轮对话文本（`session_id`）、没有 `task_id / attempt_id / job_id / generatedSql / labels` 的原生日志记录。
  2. 对加载到数据库中的 `information_schema_jobs_sim`（30 / 10 / 20 / 5 单位）直接执行全表 `SUM(usage_units)`。
- **观察到的错误结果**：
  - 单轮日志 `job_id = null`、`traceable_to_warehouse_job = false`，出现算错或慢查询时无法追溯底层作业。
  - `JOBS` 全表求和得到 **`65`** 单位（`30 + 10 + 20 + 5`），把 `SCRIPT` 父作业及其两个子作业的用量算了两遍。
- **根因**：`INFORMATION_SCHEMA.JOBS` 中 `statement_type = 'SCRIPT'` 的父作业汇总行已包含子作业用量，无过滤求和必然双倍计费。

### 2.2 机制（引入控制面与门禁）

- **做了什么**：
  1. `ObservableExecutionRunner` 在每步执行中关联 `task_id -> attempt_id -> step_id -> job_id` 并写入结构化 `job_labels`，同时将物理墙钟耗时（`measured_wall_time_ms`）与基于真实表行数 × 投影列宽动态估算的模拟扫描字节数（`[SIMULATED]`）严格分离，最终签发经黄金基准（`23000` 分）核验的 `EvidencePack`。
  2. 在 `information_schema_jobs_sim` 上分别执行防重账口径 A（`WHERE parent_job_id IS NULL`）与口径 B（`WHERE statement_type != 'SCRIPT'`）。
  3. 用 `RetryLoopPlannerStub` `[STUB]` 演示 1500 个 Prompt Token 触发 3 次工具重试循环时的扫描累计（`800 + 600 + 150 GB = 1.55 TB` `[SIMULATED]`）。
- **关键拦截点 / 生效步骤**：
  - `estimate_query_scanned_bytes()` 在每步执行前动态统计相关表实际行数与列宽；预算门禁在超限时提前阻断。
  - 口径 A（`30 + 5`）与口径 B（`10 + 20 + 5`）均消除父子重复计数。
- **验证结果**（与 [benchmarks.py](../../src/data_agent_labs/benchmarks.py) 一致）：
  - 正常执行产出 `COMPLETED` / `FORMAL_RELEASED`，交付 **`23000`** 分。
  - `SCRIPT` 口径 A = **`35`** 单位，口径 B = **`35`** 单位（基线误算为 `65`）。
  - 3 次重试累计扫描 = **`1550` GB = `1.55` TB** `[SIMULATED]`（与 `1500` Tokens 形成数量级反差）。

### 2.3 边界（防不住或会误判的情况）

- **构造的边界场景**：
  1. 宽表无裁剪扫描触发预算超限：步骤 2 模拟宽表扫描使累计字节超过 `10000` 字节上限，运行器在执行步骤 2 前中止（`ABORTED_BUDGET`、`UNRELEASED`、`steps` 长度保持 1）。
  2. 遥测用量 vs 账单金额边界（图 13-2）：比较本地估算遥测字节与云计费规则（最小 10 MiB 起算门槛、共享 Reservation Slot 摊销、缓存命中 0 字节计费）。
- **机制的局限**：**遥测用量去重结果不等于最终云账单金额（图 13-2）**。本实验只演示 `INFORMATION_SCHEMA.JOBS` 的用量去重、动态行×列宽模拟估算和重试扫描量对比，不计算也不代表真实 Google Cloud 账单金额。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 调整重试次数（对比 1/2/3 次累计扫描量） | `python labs\lab05_evidence_observability\run_lab05.py --retries 2` | `interactive_cli_run.retry_scan_summary` 仅累计前 2 次 `800 + 600 = 1400 GB = 1.40 TB` `[SIMULATED]`（默认 `--retries 3` 为 `1550 GB = 1.55 TB`） |
| 练习 2 | 收紧模拟字节预算触发中止 | `python labs\lab05_evidence_observability\run_lab05.py --byte-budget 4000` | 步骤 1（约 `3456 B`）执行通过，步骤 2 累计越界被拦截；`budget_pack.lifecycle_stage = ABORTED_BUDGET`、`release_status = UNRELEASED` |
| 练习 3 | 放宽预算观察完整交付 | `python labs\lab05_evidence_observability\run_lab05.py --byte-budget 10000` | 两步全量通过（`5760 B <= 10000 B`）；`budget_pack.lifecycle_stage = COMPLETED`、`release_status = FORMAL_RELEASED` |

*(Linux bash 下将命令中的反斜杠 `\` 替换为正斜杠 `/` 即可。)*

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - 按 `parent_job_id IS NULL`（口径 A）或 `statement_type != 'SCRIPT'`（口径 B）可消除 `INFORMATION_SCHEMA.JOBS` 父子双倍计数（`65 → 35`） `[G1/D1]`。
  - 依据实际表行数 × 列宽动态估算扫描字节，可在超限步骤物理执行前确定性中止并阻止未核验结果放行 `[D1]`。
  - 重试循环的存储扫描成本量级（`1.55 TB` `[SIMULATED]`）可远超单轮 Prompt Token 消耗（`1500` tokens） `[D1]`。
- **本实验不能证明**：
  - 不证明真实 BigQuery Billing Export 发票金额（10 MiB 起算门槛、Slot 预订折扣与共享分摊等不在此模拟，见图 13-2） `[U]`。
  - 本地的 `measured_wall_time_ms` 仅反映本机 DuckDB/SQLite 耗时，不代表云端多租户 Slot 排队延迟 `[U]`。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：
  - `UnlinkedTurnLoggerStub`：模拟只记录单轮文本且缺少 `job_id` 的原生日志行为。
  - `RetryLoopPlannerStub`：确定性生成 `retries` 轮 SQL 重试计划（`800 / 600 / 150 GB` 序列），代替大模型多轮纠错循环。
  - 两者定义于 [observability_stub.py](../../src/data_agent_labs/stubs/observability_stub.py)，输出带 `[STUB]` 标记。
- **模拟量（`[SIMULATED]`）**：
  - 动态估算的扫描字节（`scanned_rows * projected_columns * 64` 字节）、重试累计扫描（`800 + 600 + 150 GB = 1.55 TB`）、`usage_units` / `sim_bytes_billed` 遥测值与参考美元换算均带 `[SIMULATED]` 标记，明确与真实物理耗时（`measured_wall_time_ms`）和真实云账单区分。
