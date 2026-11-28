# 录屏口播稿：DEMO-02 跨轨交接：从分析发现到管道修复与重述（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示第二个串联实验 **DEMO-02：跨轨交接：从分析发现到管道修复与重述**。先明确几点声明：本实验不调用大模型；使用的是教学用 `MiniDataformSimulator`，不是真实 Dataform，也不连接 Google Cloud；`r1` 的 `25000` 来自 `late_arrival_scenario` 中 `run 2` 在 `3` 天回刷窗口下经 WAP 发布的结果，不是 `S0` 快照查询；全流程只有一次模拟审批（`HG2_CHANGE_APPROVAL`）；Git PR、`actAs`、Cloud Scheduler 与其余三道人工门禁只列名、不演示。核心问题是：**只读分析发现对外数值与基准不一致时，系统如何禁止原地改表并安全交接给工程管道修复与账本重述？**

## 基线演示：3 天窗口漏退 25000 与只读连接禁写（约 60 秒）
我们先看默认不批准时的运行结果：
```powershell
python labs\demo02_cross_track_handoff\run_demo02.py --json
```
准备阶段跑完 `run 1`（`S0`）和 `run 2`（`lookback_days = 3`）并经 `WapPublishManager` 发布，增量表是 **0 行**，对外 Q3 净额是 **25000 分**，账本追加了 `r1 = 25000`。只读分析任务写集为空，用 `read_only=True` 的连接读到 **25000**，与独立基准 **23000** 不一致；同一条只读连接试图建表立即抛出 `EnginePermissionException` 被拦住，不产生新表。此时没有工程任务，账本只有 `r1`（没有 `r2`），人工门禁次数为 **0**。

## 机制讲解与实操验证：跨轨立项、HG2 审批、写集审查与 RESTATED（约 90 秒）
现在传入 `--approve-change`（默认 `--lookback-days 30`）运行完整跨轨交接：
```powershell
python labs\demo02_cross_track_handoff\run_demo02.py --approve-change --json
```
观察每一步的关键约束：
1. **跨轨派生任务**：状态机拒绝在只读任务上改表，新建工程任务并把 `parent_task_id` 指向分析任务的 `task_id`。
2. **唯一人工门禁 + 隔离编译写集审查**：`HumanApprovalGateStub` `[STUB]` 批准 `HG2_CHANGE_APPROVAL`（`human_gate_count = 1`）。工程任务用非空 `schemaSuffix = "eng_pr41"` 隔离编译，物理 schema 与规范 schema 不同，经 `inspect_compilation_write_set` 确认 `violations == []` 后才执行。
3. **30 天修复 + WAP + 重述账本**：`run 2` 在 30 天窗口下增量表写入 **2 行**，断言 `SUCCEEDED`，WAP 发布后对外 Q3 变为 **23000 分**；`AppendOnlyRevisionLedger.append_release` 追加 `r2`（`created = true`、`delivered_value_minor = 23000`、`parent_release_id = "r1"`、账本自动算出 `delta = -2000`、原因码 `LATE_REFUND_INGESTION`、状态 `RESTATED`），同时 `r1` 依然保持 **25000 分**不变。
4. **窗口边界对照**：如果批准变更但回刷窗口仍设为 3 天：
   ```powershell
   python labs\demo02_cross_track_handoff\run_demo02.py --approve-change --lookback-days 3 --json
   ```
   增量表仍是 **0 行**，对外 Q3 仍是 **25000 分**，也不会追加 `r2`。

## 边界说明（约 30 秒）
本实验的边界：`HG1`、`HG3`、`HG4`、真实 Git PR、`actAs`、Cloud Scheduler 与大模型的 `demonstrated` 均为 `False`，且不重做 `LAB-12` 的脏数据断言失败、Cancel 与回滚对照。

## 结束语（约 15 秒）
只读分析发现问题、跨轨派发工程任务、隔离编译与写集审查、WAP 切换并由只追加账本留下 `r1 -> r2` 完整谱系，这就是企业级跨轨闭环。谢谢观看。
