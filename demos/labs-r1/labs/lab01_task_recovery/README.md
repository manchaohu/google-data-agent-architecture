# LAB-01｜任务状态与故障恢复（Task State & Crash Recovery）

## 1. 业务问题与系统冲突

在分布式对话式数据分析系统中，一次分析任务往往跨越“意图契约锁定 → 工具/SQL 作业提交 → 流式响应接收 → 本地状态落盘与结果发布”四个阶段。生产环境中最典型的故障是：**底层数据库查询作业已经执行成功（`status.state == "DONE"`），但在流式结果传回客户端或应用层提交任务终态前，网络发生闪断（TCP RST / HTTP/2 Trailers 错误）或工作进程意外退出**。

如果系统缺乏独立于传输连接的持久化状态账本与确定性作业幂等键，重启后的恢复进程只能重发整条请求，导致：
- **底层工具重复执行与双倍扫描计费**：同一条大表聚合 SQL 被执行 2 次（`physical_tool_calls = 2`）；
- **下游结果与证据重复发布**：向业务门户或消息总线发出 2 份重复交付物（`publication_count = 2`）。

## 2. 对应书稿章节与小节

- **第 6 章 6.2 节**：任务契约（`TaskContract`）与分析基准（`analysis_basis`）的形式化建模，锁定不可变 `contract_hash`［D1］。
- **第 8 章 8.1.2 节**：会话历史、业务任务、执行尝试（`attempt_id`）与传输连接的四层正交状态对象模型（落实 R1-04）［D1］。
- **第 8 章 8.3.1–8.3.3 节**：为什么 HTTP 200 与流断开不能决定后端作业生死；先对账、后决策的三级中断恢复状态机；跨通道状态对账中的确定性 `planned_job_id` 预写式日志（WAL）与幂等键设计［G1］［D1］。
- **第 9 章 9.3.1 节**：原始观察回执的只追加不可变性与结果发布门禁［D1］。

## 3. 可验证的架构命题

> **架构命题（LAB-01）**：在调用数据执行工具前，将确定性作业句柄 `planned_job_id = job_{task_id}_rev{revision_no}` 预写式落盘至 SQLite 状态库（WAL）；当工具执行成功后、状态提交前发生进程崩溃退出（Exit Code `42`）时，新进程以同一 `task_id` 恢复时通过控制面 `jobs.get(planned_job_id)` 先行对账并拉取已有结果，可严格保证**底层 SQL 工具实际调用次数 = 1、逻辑结果与证据发布次数 = 1**，且再次触发恢复保持幂等空操作（No-op）。

## 4. 运行命令

在 `experiments/` 根目录下执行：

```bash
# 运行 LAB-01 完整实验（含基线对照、跨子进程崩溃注入 exit=42、首次恢复与二次幂等恢复）
python3 labs/lab01_task_recovery/run_lab01.py

# 仅运行 LAB-01 自动化单元测试断言
python3 -m unittest tests/test_all_labs.py -k TestLab01TaskRecovery -v
```

## 5. 前后输出对照与预期错误

| 观测维度 | 基线行为（`naive_baseline`：无 WAL 幂等键，中断后盲目重试） | 引入机制后：跨进程崩溃中断瞬态（`crash_interruption_observation`） | 引入机制后：首次恢复（`governed_recovery_first`） | 边界场景：已完成任务二次重复恢复（`boundary_duplicate_recovery_second`） |
| :--- | :--- | :--- | :--- | :--- |
| **子进程退出码** | `0`（进程内直接重跑两次） | **`42`**（模拟工具成功后、状态提交前崩溃退出） | `0` | `0` |
| **任务生命周期状态** | `COMPLETED` | **`TRANSPORT_INTERRUPTED`** | **`COMPLETED`** | **`COMPLETED`** |
| **工具实际调用次数 (`physical_tool_calls`)** | **`2`**（重复扫描底层表） | **`1`**（后端作业已 `DONE`） | **`1`**（通过 `jobs.get` 对账复用，零重跑） | **`1`**（零新增调用） |
| **结果发布次数 (`publication_count`)** | **`2`**（产生重复交付记录） | **`0`**（阻断未核验半截发布） | **`1`**（`created_new_publication = true`） | **`1`**（`created_new_publication = false`，幂等短路） |
| **交付净销售额 (`delivered_value_minor`)** | `23000`（230.00 元） | 未发布 | **`23000`**（230.00 元，与手算基准一致） | **`23000`**（230.00 元） |

### 预期错误（故障注入阶段）

当以 `--worker-mode crash_before_commit` 启动工作子进程时，程序会在后端作业 `job_T_LAB01_GOVERNED_RECOVERY_rev1` 落盘 `DONE` 后主动抛出预期异常并以返回码 `42` 退出：

```text
Simulated crash on task T_LAB01_GOVERNED_RECOVERY after backend job job_T_LAB01_GOVERNED_RECOVERY_rev1 succeeded
(Process exited with code 42)
```

## 6. 结果解释与幂等边界

1. **工具执行幂等边界（`planned_job_id` WAL）**：在调用工具前，状态机根据 `(task_id, revision_no)` 计算确定性 `planned_job_id` 并写入 `task_attempts` 表（状态 `WAL_REGISTERED`）［D1］。恢复协调器启动后，首先读取未闭合 Attempt 的 `planned_job_id` 并调用 `LocalBackendJobControlPlane.jobs_get`（对应 BigQuery REST v2 `jobs.get`［G1］），发现作业已处于 `DONE` 状态且 `sql_ast_sha256` 匹配，直接调用 `jobs_get_query_results` 接管结果，从而将 `physical_tool_calls` 锁死为 `1`。
2. **结果发布幂等边界（`idempotency_key`）**：发布门禁以 `idem:{task_id}:rev{revision_no}:{contract_hash}` 作为 `published_deliverables` 表的唯一约束键［D1］。首次恢复写入 `pub_T_LAB01_GOVERNED_RECOVERY_r1`（`created_new_publication = true`）；二次重复恢复命中唯一键直接返回原记录（`created_new_publication = false`），确保 `publication_count == 1`。
3. **适用边界与保障外事项**：本机制要求底层执行引擎支持按调用方指定的 `jobId` 查询作业状态（如 BigQuery `jobs.insert` 传入自定义 `jobReference.jobId`［G1］）。若外部工具不支持幂等查询句柄且已经产生不可逆外部副作用，则无法事后去重；此外，托管 Conversational Analytics API 服务端在流闪断瞬间的内部会话持久化时序未公开，标注为 `［U］`。

## 7. 可录屏演示步骤（约 90 秒）

1. **步骤 1（展示合成数据与基线双倍调用缺陷，20 秒）**：执行 `python3 labs/lab01_task_recovery/run_lab01.py`，指向输出 JSON 中的 `"baseline_naive_retry"`，展示无 WAL 时中断重试导致 `"physical_tool_calls": 2` 与 `"publication_count": 2`。
2. **步骤 2（演示跨进程崩溃中断，30 秒）**：指向 `"crash_interruption_observation"`（或单独执行 `python3 labs/lab01_task_recovery/run_lab01.py --worker-mode crash_before_commit ...`），展示子进程返回码 `42`、状态停留在 `"TRANSPORT_INTERRUPTED"`、此时后端工具已执行 1 次但 `"publication_count_after_crash": 0`。
3. **步骤 3（演示同任务 ID 对账恢复与二次幂等验证，40 秒）**：指向 `"governed_recovery_first"` 与 `"boundary_duplicate_recovery_second"`，对比说明恢复进程通过 `CONTROL_PLANE_JOB_RECONCILED` 事件复用后端作业（`"re_executed_sql": false`），工具调用次数保持 `1`，发布次数保持 `1`，净额精确为 `23000` 分（230.00 元）。
