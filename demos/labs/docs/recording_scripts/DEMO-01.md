# 录屏口播稿：DEMO-01 从业务问题到可追溯交付（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示端到端串联实验 **DEMO-01：从业务问题到可追溯交付**。本实验完全在本地运行，不调用 Google Cloud，也不调用大模型，`NarrativeDraftStub` 为规则桩 `[STUB]`，Token 与字节预算为 `[SIMULATED]`。核心问题是：**把一句自然语言业务提问送进工程化的 Data Agent 系统后，控制面与执行面之间到底发生了什么？**

## 基线演示：未治理链路 1:N 扇出 35000 分与越界归因（约 60 秒）
看未治理基线的错误结果：跳过预聚合与六层核验，直接跑 `sales_orders LEFT JOIN sales_refunds`，Q3 订单 `L4` 因两笔退款产生 1:N 扇出膨胀，2026Q3 净销售额被错算成了 **35000 分**（正确应为 **23000 分**），而且结论文字里原封不动保留着“仓库缺货与竞品降价引起”等没有数据证据支持的因果臆测。

## 机制讲解与实操验证：1 次 SQL 执行 + L1–L6 核验 + 跨进程恢复（约 90 秒）
现在看 `DataAgentThinService` 如何在一个闭环里把前面各章机制串起来，我们跑三条动手练习命令：
```powershell
python labs\demo01_end_to_end\run_demo01.py --snapshot S0
python labs\demo01_end_to_end\run_demo01.py --context-budget 50
python labs\demo01_end_to_end\run_demo01.py --seed-file <custom.json>
```
1. **静态门禁零重跑**：`AstPolicyGate.check_sql` 只做静态 AST 检查，授权和执行不再重复跑 SQL，端到端正常交付严格保持 **`physical_tool_calls == 1`、`publication_count == 1`**，交付 `FORMAL_RELEASED` **23000 分**。
2. **L1–L6 真实校验漏斗**：`L1` 校验只读/状态/半开区间；`L2` 校验 `line_id` 预聚合与 `_minor` 单位；`L3` 校验 `DONE` 与无截断；`L4` 评估五态水位——把快照切到 `--snapshot S0` 会判 `INCOMPLETE`，在 `FORMAL_REPORTING` 契约下阻断为 `UNRELEASED`（**25000 分**），切 `S2` 则 `REVIEW_REQUIRED -> UNRELEASED`；`L5` 对账 `compute_qoq_breakdown`；`L6` 对 `NarrativeDraftStub` 动态生成的文本真实剥离未验证因果并核对数字。
3. **字符预算与换数据不崩溃**：把 `--context-budget 50` 收紧后会独立触发 `STOPPED_BUDGET_TRUNCATED`（`WAITING_CLARIFICATION`）；用 `--seed-file` 换任意合法数据集，所有数值与 L6 叙述都会实时重算通过，绝非写死常量。
4. **跨进程硬崩溃恢复**：Worker 子进程在作业 `DONE` 后 `os._exit(42)` 硬崩溃，父进程凭 WAL 与 `jobs_get` 实现 **0 次 SQL 重跑**恢复发布。

## 边界说明（约 30 秒）
需要提醒的边界：`NarrativeDraftStub` 是确定性规则桩，`sim_budget_tokens` / `sim_budget_bytes` 为 `[SIMULATED]` 模拟度量，不能替代真实 BigQuery、Looker 或 Gemini 服务的延迟、配额与模型准确率。

## 结束语（约 15 秒）
通过把静态门禁、L1–L6 核验与 WAL 幂等恢复收拢在一个薄服务里，我们能用 1 次物理 SQL 换来完全可追溯、可复算的交付。谢谢观看。
