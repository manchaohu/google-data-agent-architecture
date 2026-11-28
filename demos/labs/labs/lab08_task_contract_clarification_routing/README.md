注意：本实验不调用大模型 API，也不调用 Google Cloud 或 BigQuery；实验中的聊天历史不是权威状态，真正生效的是结构化 `TaskContract`；需要澄清和拒答的请求绝对不下发计算（`compute_calls = 0`）；如果语义目录漏登，系统仍会把「销售额」这类歧义问法误判成唯一口径并直接执行；实验中的干跑字节数均来自本地模拟（`[SIMULATED]`），不是 BigQuery dry run。

# LAB-08：任务契约与澄清路由

> **核心问题**：为什么同一个“销售额”问题在截断对话或换问法时会算错，怎样靠结构化任务契约、四态路由、三轨失败隔离与干跑门禁守住确定性？  
> **对应章节**：Ch01 (1.5)、Ch02 (2.1.3)、Ch06 (6.1.2, 6.2, 6.3 图 6-1, 6.5, 6.6)  
> **证据等级**：金额均由 `compute_period_metrics` 对 `seed_orders_refunds.json` 计算并与 `benchmarks.py` 校验（`[D1]`）；AST 分区门禁使用 `sqlglot` 本地解析（`[D1]`）；错误序列与干跑字节为本模块确定性桩/模拟（`[STUB]` / `[SIMULATED]`）；真实 BigQuery dry run 与生产对话模型行为不在本地覆盖范围内（`[U]`）。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> `required_capabilities = ("sqlglot",)`，原生 DuckDB 与 `DATA_AGENT_ENGINE=compat` 降级兼容层均可完整运行全部七段。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab08_task_contract_clarification_routing\run_lab08.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab08_task_contract_clarification_routing/run_lab08.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：首项盲选、历史截断丢失过滤与无界重试）

- **做了什么**：
  1. 在有序口径目录（`gross_sales` → `discounted_v1` → `net_sales_v2`）上用“取第一个匹配口径”处理提问。
  2. 将 4 轮对话历史按最后 4 条与最后 2 条截断后仅从可见文本提取过滤条件。
  3. 对语法错不断重试至第 4 次、对 `PERMISSION_DENIED` 继续触发下一轮改写、且未做 AST 分区过滤与干跑预算熔断。
- **观察到的错误结果**：
  - 歧义问法“2026Q3 销售额”被基线直接命中排第一的 `gross_sales`（`26000` 分）。
  - 对话窗口截成最后 2 条后，“剔除测试账号”从可见历史中消失，Q3 净额掺入测试订单 `L8_TEST`（`15000` 分），从 `23000` 分变成 `38000` 分。
  - PII 明细与未授权/超预算查询被直接放行计算；语法修复超出 3 次上限，权限报错仍浪费一轮改写。
- **根因**：把聊天历史窗口当权威状态、把语义歧义和策略拒答直接交由执行层、缺乏结构化契约与执行前静态/干跑门禁。

### 2.2 机制（任务契约、四态路由、三轨失败与双门禁）

- **做了什么 & 验证结果**：
  1. **三次措辞分流**：`2026Q3 含税销售额` → `gross_sales`（`26000` 分）；`2026Q3 折后销售额` → `discounted_v1`（`25000` 分）；`2026Q3 扣退净销售额` → `net_sales_v2`（`23000` 分）。
  2. **聊天窗口截断不丢失契约**：首轮写入 `TaskContract.analysis_basis.population_filters = ["is_test_account = FALSE"]`，即使展示窗口只剩最后 2 条，仍稳定算得 `23000` 分。
  3. **四态路由**：严格按“安全策略 → 口径唯一性 → 组织默认 → 直执”判断；PII 导出触发 `REJECTED`（`compute_calls = 0`）、无默认歧义触发 `WAITING_CLARIFICATION`（3 候选，`0` 次执行）、缺时间窗触发 `WAITING_CLARIFICATION(MISSING_TIME_WINDOW)`（`0` 次执行）、带 `--org-default net_sales_v2` 走 `CONVERGE_WITH_DEFAULTS`（`1` 次执行得 `23000` 分）、条件完整直执 `DIRECT_EXECUTE`（`23000` 分）。
  4. **契约归并（JSON Patch `add`/`replace`）**：三条追问各自独立从初始契约出发——`只看华东` 追加 `region = EAST`（`T_LAB08`, `revision_no = 1`, `attempt_id = 2`, `18000` 分）；`改成折后` 替换 `metric_id`（`T_LAB08`, `revision_no = 2`, `attempt_id = 1`, `25000` 分，不带华东过滤）；Dataform 工程变更因超出写集使原任务进入 `HANDED_OFF`（`compute_calls = 0`）并转出新任务 `T_LAB08_ENG`。
  5. **三轨失败隔离**：语法错最多 3 轮进入 `REPAIR_EXHAUSTED`（第 4 轮不触发）；`PERMISSION_DENIED` 首轮熔断为 `REJECTED_BY_AUTH`（`next_rewrite_triggered = False`）；“折后还是扣退”进 `HUMAN_HANDOFF` 交出双候选交接包而不擅选。
  6. **AST 分区门禁 + 干跑三区**：`sqlglot` 拦截 `DATE(create_time)`（`FUNCTION_WRAP`）与无时间条件（`MISSING_PARTITION_FILTER`），两类均 `dry_run_calls = 0`；合法半开区间放行后进入干跑三区——绿区 `1 GiB` 放行并带 `maximum_bytes_billed = 10 GiB`、黄区 `50 GiB` 告警不熔断、红区 `101 GiB` 触发 `DRY_RUN_EXCEEDED_BUDGET` 熔断（`compute_calls = 0`）。

### 2.3 边界（目录漏登制造“假唯一”）

- **构造的边界场景**：将语义目录删至仅剩 `net_sales_v2` 1 条后，再次输入同样的歧义问法“2026Q3 销售额”。
- **机制的局限**：路由器在全量目录下会进入 `WAITING_CLARIFICATION`，但在漏登目录下只能看到 1 个匹配项，将其误判为 `DIRECT_EXECUTE`（`false_unique = True`）并直接算得 `23000` 分。控制面只能依据已登记目录判定唯一性，防不住上游语义目录缺失。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完七段；参数仅控制 `interactive_cli_run`。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 默认歧义提问（无默认） | `python labs/lab08_task_contract_clarification_routing/run_lab08.py --question "2026Q3 销售额" --json` | `routing_result.state = "WAITING_CLARIFICATION"`、`compute_calls = 0`、`amount_minor = null` |
| 练习 2 | 注入组织默认口径 | `python labs/lab08_task_contract_clarification_routing/run_lab08.py --question "2026Q3 销售额" --org-default net_sales_v2 --json` | `routing_result.state = "CONVERGE_WITH_DEFAULTS"`、`compute_calls = 1`、`amount_minor = 23000`、`echoed_filters` 含 `is_test_account = FALSE` |
| 练习 3 | 截断对话历史至 2 条 | `python labs/lab08_task_contract_clarification_routing/run_lab08.py --history-window 2 --json` | `history_window_result.baseline.amount_minor = 38000`（漏掉过滤），`mechanism.amount_minor = 23000`（契约守住） |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1]` 以结构化 `TaskContract` 替代文本对话窗口、配合四态路由与 JSON Patch 状态转移，可消除历史截断丢过滤、澄清前误算和追问误串条件等问题。
  - `[D1]` 三轨失败隔离、AST 分区门禁和干跑预算熔断可在执行前挡住函数包裹分区、无界语法重试、越权重写与超预算扫描。
- **本实验不能证明**：
  - 本实验不调用任何大模型或 Google Cloud API，干跑字节与报错序列均属 `[STUB]`/`[SIMULATED]` 本地仿真，不能替代真实 BigQuery `dry_run` 估算精度或 LLM 意图识别效果（`[U]`）。
