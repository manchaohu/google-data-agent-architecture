注意：本实验不调用大模型；被测对象是本实验模块内的规则桩（`PilotAcceptanceServiceStub`，标 `[STUB]`），不评估任何模型的准确率；本实验不修改 `DEMO-01` 与 `fixtures/`；契约里的就绪水位 URL（`readiness_watermark_endpoint`）只检查字段存在，不发送网络请求；本实验同时实现 `N_assigned`、`N_run`、`N_not_ready`、`N_passed` 四个分母计数与 `ch13` 第 13.2.3 节定义、`ch15` 第 15.3.2 节引用的七级分母漏斗（`L0–L6`），漏斗由 `T01–T15` 的真实运行结果推导，不编造任何中间掉队（happy path 下各层均为 15，单位已验收任务成本以 `L6` 为分母）；表 15-2 的扩大范围与退出门禁以及人工耗时基线分钟数在本实验中只列名、不演示（`demonstrated = False`）。

# LAB-16：试点验收框架 T01–T15

> **核心问题**：进入企业试点前怎么校验契约就绪，试点验收时通过率的分母和行为判据该怎么算？  
> **对应章节**：Ch15 (15.3.1, 表 15-2, 15.3.2, 表 15-3)、Ch13 (13.2.3 七级分母漏斗)  
> **证据等级**：试点契约结构、T01–T15 验收矩阵、四分母计数与七级漏斗推导源自 `DA-010` 参考架构规格与 Ch13 13.2.3（`[D1]`）；金额数值与 `benchmarks.py` 对照由本地 DuckDB 实执行算得（`[D1]`）；表 15-2 扩大范围/退出门禁、人工耗时基线分钟数及真实模型准确率在本实验不做演示（`[U]`）。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> `required_capabilities = ()`；按协作约定 `D-10`，本工作项只在 Windows 原生 DuckDB 上做一轮验收。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
Remove-Item Env:DATA_AGENT_ENGINE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe labs\lab16_pilot_acceptance_framework\run_lab16.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab16_pilot_acceptance_framework/run_lab16.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：只看 `N_run` 分母与关掉门禁的假绿）

- **做了什么**：
  1. 当 `T08` 空窗口样本缺失（记为 `not_run`）时，基线将其从分母中剔除，按 `N_passed / N_run` 报告通过率。
  2. 在 `T04` 歧义问句「销售额」上关闭澄清门禁（`--disable-gate clarification`），让服务桩直接执行并取目录第一条 `gross_sales`。
  3. 展示跨期退款按发生日过滤以及空集 `COALESCE(..., 0)` 的常见错误做法。
- **观察到的错误结果**：
  - 缺少 `T08` 时，基线分母报告 `14/14`（`100%`），掩盖了未就绪样本缺口。
  - 关闭澄清门禁后，`T04` 从 `PASS` 变成 `FAIL`，直接输出毛额 `26000` 分而非进入澄清。
  - 按退款发生日过滤把落在 10 月初的两笔退款排除在 Q3 之外，误得 `25000` 分；空窗口把 `NULL` 报成已核实的 `0` 分。
- **根因**：分母剔除未运行任务、缺少静态契约预检以及允许模糊请求直接跳过澄清执行。

### 2.2 机制（静态契约预检 + T01–T15 行为验收 + 四分母纪律）

- **做了什么 & 验证结果**：
  1. **静态预检**：校验 `pilot_contract`（含 `metric_id = net_sales_v2` 等 13 个必填字段）与 `adapter_contract`（含 `readiness_watermark_endpoint` 等 6 个必填字段，URL 仅本地判空、`network_calls = 0`）。字段齐全时预检 `READY` 并运行 T01–T15；缺失 `metric_id` 时预检 `NOT_READY`、套件不启动（`N_assigned = 15, N_run = 0, N_not_ready = 15, N_passed = 0`）。
  2. **T01–T15 行为验收**：全通过时四个计数为 `15, 15, 0, 15`，包括：正向汇总与拆解（`T01 = 23000`、`T02` `A=8000 / B=10000 / C=5000`、`T03` `Q2=27000 -> Q3=23000, delta=-4000, -14.81%`）、澄清与拒答（`T04/T05` `WAITING_CLARIFICATION`、`T10` `CANDIDATE_EMPTY`、`T11` `REJECTED_BY_POLICY` 零重试）、时间与归因（`T06` 回溯 `23000` 对发生日 `25000`、`T07` `2026-09-30` 在内而 `2026-10-01` 在外）、空集与零基数（`T08` `READY_EMPTY` 金额为空、`T09` `+5000` 与 `N/A_ZERO_BASE`）、迟到/重述/断流/因果边界（`T12` `S0 PRELIMINARY 25000` 且正式报送 `CUTOFF_OPEN`、`T13` `v1=25000 -> v2=23000` `METRIC_DEFINITION_UPGRADE`、`T14` `UNOBSERVED`、`T15` `-8000` 且剥离「竞品促销」「物流变慢」）。
  3. **分母纪律**：`--drop-task T08` 将 `T08` 标为 `not_run` 且保留在 `N_assigned` 中，计数为 `15, 14, 1, 14`，机制通过率报告 `14/15`（对照基线 `14/14`）。

### 2.3 边界（未知参数与不演示范围）

- **构造的边界场景**：
  1. `--drop-task` 传入 `T01–T15` 以外的编号（如 `T99`）时返回原因码 `UNKNOWN_TASK`，计数保持 `15, 15, 0, 15`。
  2. `--disable-gate` 传入 `clarification` 以外的值（如 `watermark`）时返回原因码 `UNKNOWN_GATE`，`T04` 仍为 `PASS`。
- **机制的局限**：`seven_level_denominator_funnel`、`scale_out_gate`、`degrade_and_exit_gate`、`human_time_baseline_minutes`、`real_llm_accuracy` 与 `watermark_url_http_call` 均标注 `demonstrated = False`；七级漏斗在 `ch13` 缺失的差异已记入 [ERRATA.md](../../ERRATA.md)。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完预检、T01–T15、缺字段、删样本与关掉澄清；三个参数默认均为空，仅在内存中修改 `interactive_cli_run`，不写回种子。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 省略契约必填字段 `--omit-contract-field metric_id` | `python labs/lab16_pilot_acceptance_framework/run_lab16.py --omit-contract-field metric_id --json` | 预检 `NOT_READY`，套件不启动，`N_assigned = 15`、`N_run = 0`、`N_not_ready = 15`、`N_passed = 0` |
| 练习 2 | 删去 `T08` 样本 `--drop-task T08` | `python labs/lab16_pilot_acceptance_framework/run_lab16.py --drop-task T08 --json` | `N_not_ready = 1`，基线分母 `14/14`，机制分母 `14/15` |
| 练习 3 | 关闭澄清门禁 `--disable-gate clarification` | `python labs/lab16_pilot_acceptance_framework/run_lab16.py --disable-gate clarification --json` | `T04` 变为 `FAIL`，观察到的金额为 `26000`，`N_passed = 14` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1]` 静态契约预检能在套件启动前拦住缺字段配置（`NOT_READY`, `N_run = 0`）。
  - `[D1]` 将未运行任务保留在 `N_assigned` 分母内，可以戳穿仅统计 `N_run` 带来的虚高通过率（`14/15` vs `14/14`），并能通过行为断言抓出澄清门禁失效（`T04` `FAIL`, `26000`）。
- **本实验不能证明**：
  - `[U]` 被测对象是确定性规则桩 `PilotAcceptanceServiceStub`（`[STUB]`），不能证明任何真实大语言模型在 T01–T15 上的准确率。
  - `[D1]` 按 `ch13` 第 13.2.3 节实现七级分母漏斗（`L0–L6`），由 `T01–T15` 真实结果推导，不编造中间掉队。
  - `[U]` 未向 `readiness_watermark_endpoint` 发送真实网络请求，也未演示表 15-2 的扩大范围门禁、退出门禁及人工基线耗时分钟数。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`PilotAcceptanceServiceStub` 与实验模块内的 `run_pilot_acceptance` 验收运行器，基于内存 DuckDB 查询与契约规则确定性响应 T01–T15，不调用大模型，也不修改 `DEMO-01`。
- **网络与外围声明**：`adapter_contract.readiness_watermark_endpoint` 仅检查字段存在（`network_calls = 0`），不访问网络；`scale_out_gate`、`degrade_and_exit_gate`、`human_time_baseline_minutes` 与 `seven_level_denominator_funnel` 均为 `demonstrated = False`。
