# 录屏口播稿：LAB-01 任务状态与断流恢复（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-01：任务状态与断流恢复**。本实验在本地离线运行，不连接 Google Cloud，也不调用大模型。我们要回答一个分布式 Data Agent 里最现实的问题：**网络连接突然断了，后台的数据库作业到底跑没跑？恢复时应该直接重发请求，还是先回查再决策？**

## 基线演示：盲目重发与嵌套重试放大（约 60 秒）
先看没有预写任务句柄和幂等发布键时的基线做法。在控制台默认运行里：
```powershell
python labs\lab01_task_recovery\run_lab01.py --client-retries 2 --server-retries 4
```
请观众看基线结果：
1. 断流后如果直接整包重发，底层物理执行会变成 **2 次**、逻辑发布也变成 **2 次**，发生重复扫描与重复交付。
2. 再看规则桩 `NestedRetrySimulatorStub` `[STUB]`：默认客户端重试 `3` 次乘以服务端内部 SQL 自动重试 `3` 次，最坏情况会放大到 **9 次**物理执行；当我们把参数改成 `--client-retries 2 --server-retries 4` 时，基线最坏次数会变成 **8 次**。

## 机制讲解与实操验证：WAL 预写与 `jobs.get` 先对账（约 90 秒）
现在看加上控制机制后的表现。我们在实验里用 `os._exit(42)` 让子进程真实硬崩溃，并且故意不写任何“中断状态”到数据库。恢复进程是怎么做到零重复执行的呢？关键在两步拦截与对账：
1. **第一步，预写 `planned_job_id` 与先对账**：子进程提交作业前先把确定性的 `planned_job_id` 写入本地 WAL 表。恢复进程醒来后，先调模拟控制面 `jobs_get` 查询后端终态。
   - 在默认的 `after_job` 崩溃点，后端作业其实已经 `DONE`，恢复进程直接取回 **23000 分**的结果，不再重跑 SQL；如果再恢复一次，因为有 `(task_id, revision_no, contract_hash)` 发布幂等键，也不会新增发布。结果始终是**物理执行 1 次、发布 1 次、交付 23000 分**。
   - 我们也可以试着把崩溃点提前到作业提交前或延后到发布前：
     ```powershell
     python labs\lab01_task_recovery\run_lab01.py --crash-point before_job
     python labs\lab01_task_recovery\run_lab01.py --crash-point before_publish
     ```
     在 `before_job` 下恢复进程查无后端作业才会补交 1 次；在 `before_publish` 下同样直接取已完结作业结果完成唯一 1 次发布。
2. **第二步，`state_version` CAS 与修订隔离**：如果过期尝试 `att_01` 的迟到回执在 `att_02` 提交后才到达，会被 `WHERE state_version = ? AND active_attempt_id = ?` 条件更新直接拒绝（影响 0 行）；切换 `revision 2` 到 `v1` 口径算出 **25000 分**时，`revision 1` 仍然保持 **23000 分**不被污染。

## 边界说明（约 30 秒）
最后说清楚这个机制的边界：如果传输连接在后端**还没有返回或登记任何作业句柄**之前就断开（也就是无句柄盲区窗口，例如不支持客户端指定 `jobId` 的接口），协调器无法判断后端到底执行了没有，只能标记为 `TRANSPORT_UNKNOWN_ABANDONED`，无法做到零重发恢复。

## 结束语（约 15 秒）
总结一下：断流恢复的关键是把会话状态、任务状态与底层作业状态拆开，先预写确定性句柄、先对账再决策。谢谢观看。
