# 录屏口播稿：LAB-05 运行观测与成本防重账（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-05：运行观测与成本防重账**。本实验离线运行，不访问 Google Cloud，不调用大模型。核心问题是：**怎么把一次对话回答精确追溯到仓库里的具体作业？统计查询用量时，成本为什么会被算两遍？**

## 基线演示：孤立日志无句柄与 SCRIPT 父子双倍计费（约 60 秒）
先看基线里的两个坑：
1. `UnlinkedTurnLoggerStub` `[STUB]` 只记了单轮 `session_id` 与文本，没有 `task_id`、`attempt_id`、`job_id` 和标签，出现慢查询时 `traceable_to_warehouse_job` 为 `false`。
2. 对合成 `INFORMATION_SCHEMA.JOBS` 表（父作业 `30`、三个子作业 `10`、`20`、`5`）直接做全表 `SUM(usage_units)`，结果算出了 **65 单位**——把 `SCRIPT` 父作业和它包含的子作业算了两遍！

## 机制讲解与实操验证：关联键、口径 A/B 与预算熔断（约 90 秒）
看机制是怎么解决的：
1. **五级关联与动态估算**：`ObservableExecutionRunner` 把 `task_id -> attempt_id -> step_id -> job_id` 串进 `job_labels`，并按实际行数 × 投影列宽动态估算 `[SIMULATED]` 扫描字节数，最终核验交付 **23000 分**。
2. **防重账口径 A 与口径 B**：在 `JOBS` 表上按口径 A（`WHERE parent_job_id IS NULL`，`30 + 5`）或口径 B（`WHERE statement_type != 'SCRIPT'`，`10 + 20 + 5`）统计，都精确得到 **35 单位**，消除双倍计费。
3. **三个动手练习演示**：
   ```powershell
   python labs\lab05_evidence_observability\run_lab05.py --retries 2
   python labs\lab05_evidence_observability\run_lab05.py --byte-budget 4000
   python labs\lab05_evidence_observability\run_lab05.py --byte-budget 10000
   ```
   - 默认 `--retries 3` 时 `RetryLoopPlannerStub` `[STUB]` 累计扫描 `800 + 600 + 150 = 1550 GB`（`1.55 TB` `[SIMULATED]`），与 `1500` 个 Prompt Token 形成强烈反差；改成 `--retries 2` 后变为 `800 + 600 = 1400 GB`（`1.40 TB`）。
   - 把预算收紧到 `--byte-budget 4000`，第 1 步（约 `3456 B`）通过后第 2 步在执行前被拦下，状态停在 `ABORTED_BUDGET` / `UNRELEASED`；放宽到 `--byte-budget 10000`（`5760 B <= 10000 B`）则正常放行 `COMPLETED` / `FORMAL_RELEASED`。

## 边界说明（约 30 秒）
注意一个边界（第 13 章 图 13-2）：**遥测用量去重不等于真实云账单金额**。真实 BigQuery Billing Export 还涉及最小 10 MiB 起算门槛、共享 Slot 预订分摊和缓存命中 0 字节计费，本实验不计算也不代表真实云账单。

## 结束语（约 15 秒）
可观测性既要打通 `task_id` 到 `job_id` 的链路，也要在聚合时避开 `SCRIPT` 父子重复统计。谢谢观看。
