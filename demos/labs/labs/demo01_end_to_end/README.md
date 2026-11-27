# DEMO-01：从业务问题到可追溯交付（端到端闭环与 Thin Service）

> **核心问题**：将自然语言业务提问送入工程化的 Data Agent 系统后，控制面与执行面之间到底发生了什么？  
> **对应章节**：Ch01、Ch02、Ch06–Ch09、Ch12、Ch13、Ch15（15.5）  
> **证据等级**：`[D1]` 参考实现（本地 DuckDB/SQLite + `sqlglot` AST 门禁 + WAL/账本 + `NarrativeDraftStub` `[STUB]`，不代表真实 Google Cloud 服务端点）  
> **R1 修订要点**（相对 `labs-r1` v0.1）：  
> 1. **L1–L3 核验做真实检查**：彻底移除 v0.1 常量 `True`，以 `verify_l1_contract_alignment`、`verify_l2_pre_agg_and_precision`、`verify_l3_job_and_completeness` 校验 AST、1:N 预聚合、`_minor` 精度与行数截断，并附完整负向测试。  
> 2. **结论动态生成与 L6 真实归因剥离**：通过 `NarrativeDraftStub` `[STUB]` 基于 Python 计算结果动态拼接结论并注入未验证归因，`verify_l6_narrative` 在生成文本上执行正则剥离与数值保真校验（绝不写死答案）。  
> 3. **消除授权重复执行 SQL**：授权仅做静态 AST 检查（`AstPolicyGate.check_sql`），端到端正常交付严格保持 **`physical_tool_calls == 1`**。  
> 4. **真实跨进程断线恢复**：子进程完成后台作业后调用 `os._exit(42)` 硬崩溃，父进程通过 WAL 与 `jobs_get` / `jobs_get_query_results` 零重跑完成 `FORMAL_RELEASED` 交付。  
> 5. **预算指标分离**：明确区分真实字符截断预算 `context_budget_chars` 与 `[SIMULATED] sim_budget_tokens`（不再混用）。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；**仅本地运行，不调用 Google Cloud，不调用任何大模型 API**。

**Windows PowerShell**（使用已安装的 `demos/labs/.venv`）：

```powershell
cd demos\labs
.\.venv\Scripts\python.exe labs\demo01_end_to_end\run_demo01.py
```

**WSL / Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/demo01_end_to_end/run_demo01.py
```

*(如需输出完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 实验能证明什么 vs 不能证明什么

- **能证明**：
  1. 在同一 Thin Service (`DataAgentThinService`) 内，单次业务提问经 Context Supply、Verified Query 编译、静态 AST 授权、L1–L3 真实核验、L4 五态就绪门禁、L5 守恒后处理与 L6 动态文字剥离后，**仅执行 1 次物理 SQL** 即可生成带 SHA-256 哈希链与版本账本的 `FORMAL_RELEASED` 交付。
  2. 将数据源（`--seed-file`）替换为任意合法订单/退款金额时，系统按新数据实时重算并生成新叙述文字与校验和，不崩溃、不依赖硬编码。
  3. Worker 进程在作业 `DONE` 后发生 `os._exit(42)` 崩溃，控制面依据 WAL 中的 `planned_job_id` 与幂等发布约束实现 **0 次 SQL 重跑** 恢复。
- **不能证明**：
  - 本实验中的 `NarrativeDraftStub` 为确定性规则桩（`[STUB]`），`sim_budget_tokens` / `sim_budget_bytes` 为 `[SIMULATED]` 模拟度量，不能替代真实 BigQuery/Looker/Gemini 服务延迟或配额行为。

---

## 3. 逐段解读

### 3.1 现象（基线：未治理链路）
- **做了什么**：跳过预聚合与校验，直接执行 `sales_orders LEFT JOIN sales_refunds` 计算 Q2/Q3 净额，并保留模板注入的未验证归因句。
- **结果**：在默认种子数据下，订单 `L4`（折后 12000 分）因 S1 阶段存在 2 笔已结清退款（800 + 1200 = 2000 分）产生 1:N 扇出膨胀，2026Q3 净额被错算为 **35000 分**（正确应为 **23000 分**），且结论保留“仓库缺货与竞品降价引起”等未经证据支持的归因。

### 3.2 机制（Thin Service 全链路治理）
1. **静态门禁零重跑**：`AstPolicyGate.check_sql` 仅对 AST 做静态检查，`submit_task` 全流程 `physical_tool_calls == 1`、`publication_count == 1`。
2. **L1–L6 真实校验漏斗**：
   - `L1` 检查只读、允许表范围、`status = 'paid'` 与半开日期区间；
   - `L2` 检查 `sales_refunds` 是否按 `line_id` 在 CTE/子查询中预聚合及 `_minor` 单位；
   - `L3` 校验 `job_meta['state'] == 'DONE'`、SQL AST 摘要一致、且 `len(rows) == totalRows` 无截断；
   - `L4` 评估快照就绪门禁（`S1 -> READY -> FORMAL_RELEASED`）；
   - `L5` 执行 Python 守恒后处理并与 `compute_qoq_breakdown` 动态 Oracle 对账；
   - `L6` 对 `NarrativeDraftStub` 生成文字剥离未验证因果并核对数值（分/百分比）零漂移。
3. **跨进程 `os._exit(42)` 恢复**：子进程执行 `--worker-mode crash_worker` 完成后硬退出，父进程调用 `recover_interrupted_run` 仅凭 WAL + `jobs_get` 完成发布（`physical_tool_calls == 1`、`publication_count == 1`）。

### 3.3 边界（负向测试）
- `verify_l1_contract_alignment` 拒绝越权表、缺 `status='paid'` 或缺半开时间窗 SQL；
- `verify_l2_pre_agg_and_precision` 拒绝未预聚合扇出 JOIN 与缺 `_minor` 精度列的 SQL（并经 `submit_task` 返回 `FAILED_SEMANTICS`）；
- `verify_l3_job_and_completeness` 拒绝 `returned != totalRows` 的截断结果；
- `verify_l6_narrative` 拒绝与衍生计算结果不一致的数字幻觉。

---

## 4. 动手练习

| 练习 | 命令 | 预期现象 |
| :--- | :--- | :--- |
| 替换快照 | `python labs\demo01_end_to_end\run_demo01.py --snapshot S0` | `interactive_cli_run` 输出 `INCOMPLETE` -> 在 `FORMAL_REPORTING` 契约下阻断为 `UNRELEASED`（25000 分）；若为 `S2` 则 `REVIEW_REQUIRED` -> `UNRELEASED` |
| 收缩字符预算 | `python labs\demo01_end_to_end\run_demo01.py --context-budget 50` | `Context Gateway` 返回 `STOPPED_BUDGET_TRUNCATED`（`WAITING_CLARIFICATION`），且与 `sim_budget_tokens=4000` 相互独立 |
| 替换数据集 | `python labs\demo01_end_to_end\run_demo01.py --seed-file <custom.json>` | 全流程按新订单/退款实时重算，Q2/Q3/delta/QoQ% 及 L6 叙述自动更新并通过所有断言 |
