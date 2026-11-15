# LAB-05｜可信结果与运行观测（Verifiable Evidence & Runtime Observability）

## 1. 业务问题与系统冲突

在企业生产运营中，仅靠云平台原生对话日志与 HTTP 200 状态码无法支撑数据 Agent 的可信交付与成本治理：
1. **原生日志盲区与追踪断裂**：Google Cloud Audit Logs 默认遮蔽提问与回答全文，而 BigQuery 原生对话导出表中的 `session_id` 仅代表单轮问答对，且不包含独立的 `generatedSql` 与 `jobId` 列［G1］。若应用层不打通 `task_id -> run_id -> step_id -> job_id` 关联，一旦发生慢查询或算错，运维人员无法还原执行链路。
2. **`SCRIPT` 多语句父子作业重复计费陷阱**：在 `INFORMATION_SCHEMA.JOBS` 中，多语句脚本（`statement_type = 'SCRIPT'`）的父作业已汇总包含所有子作业的 `total_bytes_billed`；若直接对全表求和，会导致脚本型查询的扫描成本被双倍累加［G1］。
3. **实测耗时与模拟成本混淆及失控重试**：本地或测试环境的 CPU 实测耗时（毫秒）受机器负载波动影响，不能直接当作计费预算锚点；而缺乏确定性预算护栏的多步重试会在后台烧穿扫描配额。

## 2. 对应书稿章节与小节

- **第 9 章 9.1–9.3、9.6 节**：执行完成、核验通过与业务放行的三层职责边界，双层执行证据图与不可变回执账本［X1］［D1］。
- **第 13 章 13.1、13.2、13.4、13.5 节**：Google 原生对话日志的双重通道与默认遮蔽边界、跨越五道异构边界的 Span 拓扑（`task_id / attempt_id / job_id`）、以及 `INFORMATION_SCHEMA.JOBS` 中排除 `SCRIPT` 父作业汇总行的防重账算式（如排除父作业 30，仅累加子作业 10 + 20 与独立作业 5 = 35）［G1］［D1］。

## 3. 可验证的架构命题

> **架构命题（LAB-05）**：通过 `ObservableExecutionRunner` 打通 `task_id -> run_id -> step_id -> job_id` 全链路关联，产出包含输入版本哈希、执行 SQL、行数、实测耗时（`measured_wall_time_ms`）、防重账模拟成本（剔除 `SCRIPT` 父作业汇总行后从 `6,500,000` 字节收敛为真实 `3,500,000` 字节）及结果校验（`23000` 分）的结构化证据包；当确定性模拟字节预算超限时，系统在超限步执行前精确触发中止（`STEP_ABORTED_BUDGET`），将终态置为 `ABORTED_BUDGET` 且阻断结果发布（`UNRELEASED`）。

## 4. 运行命令

在 `experiments/` 根目录下执行：

```bash
# 运行 LAB-05 完整实验
python3 labs/lab05_evidence_observability/run_lab05.py

# 仅运行 LAB-05 自动化单元测试断言
python3 -m unittest tests/test_all_labs.py -k TestLab05EvidenceObservability -v
```

## 5. 前后输出对照与预期错误

| 观测维度 | 基线行为（未去重账单 & 无预算护栏） | 引入机制后：正常全链路可观测交付 (`governed_evidence_pack`) | 边界场景：模拟预算超限触发中止 (`budget_abort_scenario`) |
| :--- | :--- | :--- | :--- |
| **`task / run / step / job` 关联** | 断裂（仅单轮 `session_id`） | 完整关联 4 个 Step 与各自 `job_id` | Step 1 完成，Step 2 在执行前被拦截 |
| **`SCRIPT` 扫描字节核算** | **`6,500,000` 字节**（误加父作业 `3,000,000` 汇总行） | **`3,500,000` 字节**（`1,000,000 + 2,000,000 + 500,000`，消除 `3,000,000` 重复计费） | 已消耗 `1,500,000` 字节（Step 2 申请 `2,000,000` 字节使累计 `3.5M > 2.5M` 上限） |
| **实测耗时 vs 模拟成本** | 混为一谈 | `measured_wall_time_ms`（实测毫秒）与 `simulated_cost_usd = 0.009022` 严格分栏 | `measured_wall_time_ms` 与 `simulated_cost_usd = 0.004009` 严格分栏 |
| **任务生命周期终态 (`lifecycle_stage`)** | 无结构化终态 | **`COMPLETED`** | **`ABORTED_BUDGET`** |
| **交付放行状态 (`release_status`)** | 直接返回前端 | **`FORMAL_RELEASED`**（核验通过 `23000` 分） | **`UNRELEASED`**（`delivered_value_minor = null`） |
| **中止原因 (`aborted_reason`)** | N/A | `null` | `SIM_BYTES_BUDGET_EXCEEDED: required=3500000 > limit=2500000 at step_02_unbounded_retry_scan` |

## 6. 结果解释与适用边界

1. **为什么必须区分实测耗时与模拟成本**：`measured_wall_time_ms` 反映本地 DuckDB/SQLite 引擎在当前容器 CPU 上的真实物理执行耗时（约 `0.2~0.6 ms`），每次运行会有微秒级自然浮动；而 `simulated_bytes_billed` 与 `simulated_tokens` 是绑定在步骤契约上的确定性计数器，确保预算熔断测试在任何机器上 100% 可重复复现［D1］。
2. **防重账算式对齐**：完全对应第 13 章 13.4.2 节与第 15 章 15.5 节的算术比例（父作业汇总 `3.0M` = 子作业 `1.0M` + `2.0M`，另加独立单语句作业 `0.5M`，去重后真值为 `3.5M` 字节）［G1］［D1］。
3. **证据标注边界**：Cloud Audit Logs 遮蔽规则、`session_id` 单轮粒度与 `SCRIPT` 父子作业计费语义属于官方公开契约 `［G1］`；四级追踪缝合与证据包结构属于作者参考架构 `［D1］`；云端生产环境下的真实 Slot 排队延迟分布属于待云端实测项 `［U］`。

## 7. 可录屏演示步骤（约 90 秒）

1. **步骤 1（展示 `SCRIPT` 父子作业防重账对比，30 秒）**：运行 `python3 labs/lab05_evidence_observability/run_lab05.py`，指向 `"baseline_observability_gaps"`，展示 `naive_script_bytes_sum (6,500,000)` 与 `deduplicated_script_bytes_sum (3,500,000)` 的 `3,000,000` 字节差额。
2. **步骤 2（展示完整证据包与实测耗时/模拟成本分栏，30 秒）**：指向 `"governed_evidence_pack"`，查看 `input_version`、`verification`（`23000` 分）、`metrics_separation` 以及包含 6 个事件的 `event_chain`。
3. **步骤 3（展示可重复的模拟预算超限中止，30 秒）**：指向 `"budget_abort_scenario"`，展示当累计模拟扫描字节达到 `3,500,000 > 2,500,000` 预算上限时，事件链记录 `STEP_ABORTED_BUDGET`，且最终交付状态锁定为 `UNRELEASED`。
