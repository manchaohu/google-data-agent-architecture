# 录屏口播稿：LAB-08 任务契约与澄清路由（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-08：任务契约与澄清路由**。本实验离线运行，不调用大模型也不访问 BigQuery。核心问题是：**用户只说一句“销售额”，系统该直接算、按默认算、追问还是拒答？多轮追问并截断聊天历史后，约束怎么才不会丢？**

## 基线演示：首项盲选与历史截断变数（约 60 秒）
看基线的两个典型失真：
1. 规则桩“取目录第一项”：面对歧义提问“2026Q3 销售额”，基线直接选中排第一的 `gross_sales`，输出 **26000 分**。
2. 只靠聊天历史记约束：第 1 轮说过“剔除测试账号”，等到把对话历史截断成最后 2 条后，过滤条件从可见文本里消失，测试订单 `L8_TEST`（`15000` 分）混进来，Q3 净额从 **23000 分**跳变成了 **38000 分**。

## 机制讲解与实操验证：TaskContract、四态路由与双门禁（约 90 秒）
看控制机制怎么用结构化契约和门禁接管，执行三条动手练习：
```powershell
python labs\lab08_task_contract_clarification_routing\run_lab08.py --question "2026Q3 销售额" --json
python labs\lab08_task_contract_clarification_routing\run_lab08.py --question "2026Q3 销售额" --org-default net_sales_v2 --json
python labs\lab08_task_contract_clarification_routing\run_lab08.py --history-window 2 --json
```
1. **四态路由（澄清与拒答 0 次计算）**：不带默认提问“2026Q3 销售额”，路由器挂起为 `WAITING_CLARIFICATION`，`compute_calls = 0`、`amount_minor = null`；若加上 `--org-default net_sales_v2`，才收敛为 `CONVERGE_WITH_DEFAULTS` 执行 1 次并算出 **23000 分**。
2. **契约取代聊天历史**：运行 `--history-window 2`，基线掉进 **38000 分**，而机制因为首轮就把 `is_test_account = FALSE` 写进了强类型 `TaskContract`，仍然稳定输出 **23000 分**。
3. **JSON Patch 与三轨失败、双门禁**：追问加维度时 `attempt_id` 变 `2`、换口径时 `revision_no` 变 `2`、转工程改表时新建 `T_LAB08_ENG`；语法修最多 **3 次**、权限错停在第 **1 次**；`sqlglot` 拦下 `DATE(create_time)`（`FUNCTION_WRAP`），干跑红区 `101 GiB` 触发 `DRY_RUN_EXCEEDED_BUDGET`（`compute_calls = 0`）。

## 边界说明（约 30 秒）
这个机制的边界在哪里？**路由器只能按“目录里已登记的口径”判别是否唯一**。如果我们把目录里其他口径删掉、只留 `net_sales_v2` 这一条，再问同样含混的“2026Q3 销售额”，路由器会误判为唯一口径直接执行（`false_unique = True`），虽然碰巧算得 `23000`，却掩盖了目录漏登隐患。

## 结束语（约 15 秒）
不要把聊天窗口当状态机，用 `TaskContract` 锁定口径，让澄清与拒答在计算发生前把好第一道门。谢谢观看。
