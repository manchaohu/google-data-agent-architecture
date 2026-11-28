注意：本实验使用 `sqlglot` 与原生 DuckDB `EXPLAIN` 在本地复现《Google Data Agent 架构解析》第 9 章表 9-1 的机制，不是 Wren，也不是书中 DA-006 的原实验，证据等级为 `[D1]`。本实验收窄了第 9.6 节的表述：L1/L2 不在前五关提前用“必须出现退款连接”拒绝单表 `sales_orders` 查询，而是让漏扣退款真实通过前五关执行并在第六关（第 9.2 节 L5 独立基准对账）被拦截。L6 表述忠实度采用固定词表启发式规则，会漏检同义改写，也会误伤包含关键词的元句子。

# LAB-10：技术全绿不等于业务正确

> **核心问题**：编译、策略、解析规划、数据库绑定和物理执行全绿通过了，结果为什么还是错的？  
> **对应章节**：Ch09 (9.1.1 表 9-1, 9.1.2, 9.2, 9.3.3, 9.6)、Ch14 (表 14-1)  
> **证据等级**：`[D1]` 本地复现（用 `sqlglot` 与原生 DuckDB `EXPLAIN` 复现表 9-1 的六道技术与业务关口，不使用 Wren，也不调用 Google Cloud）。本实验依赖原生 DuckDB `EXPLAIN` 绑定校验，`DATA_AGENT_ENGINE=compat` 降级层整项 `SKIP`。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用 Wren，不调用任何大模型 API。  
> 在 `DATA_AGENT_ENGINE=compat` 降级模式下，`run_all.py` 与本实验脚本会明确标记 `SKIP`（缺少 `native_duckdb`）。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab10_technical_success_semantic_gate\run_lab10.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab10_technical_success_semantic_gate/run_lab10.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：只看前五关技术成功 + 无门禁记忆晋升）

- **做了什么**：构造仅查 `sales_orders` 而漏扣退款的错误定义 SQL，关闭第六关 L5 数值对账；同时将执行状态为 `DONE` 的结果写入示例库并复用。
- **观察到的错误结果**：
  - `wrong` SQL 依次通过第 1 关（编译）、第 2 关（策略）、第 3 关（`dry-plan`）、第 4 关（DuckDB `EXPLAIN`）和第 5 关（执行 `DONE`），在 `S1` 上算出 `25000`（`q3_v1_discounted_minor`）并误放行（`published = True`）。
  - 基线示例库写入该错误 SQL（`1` 条），后续复用仍返回 `25000`。
- **根因**：前五关只检查语法、允许表、逻辑展开、物理列存在性与执行终态，不掌握合同口径与黄金基准。

### 2.2 机制（表 9-1 六关 + 三种成因 + 记忆晋升防火墙）

- **做了什么 & 验证结果**：
  1. **表 9-1 六道关口**：
     - 错误定义（`S1`，漏扣退款）通过第 1–5 关并真实执行得 `25000`，在第 6 关对照 `q3_v2_net_s1_minor`（`23000`）失败，不发布，状态 `FAILED_SEMANTICS`；同快照 `v2` SQL 通过第六关并发布 `23000`。
     - `SELECT invented_column FROM sales_orders`：第 3 关 `sqlglot` 解析与 `dry-plan` 通过，第 4 关原生 DuckDB `EXPLAIN` 报错失败，不执行、不取金额。
     - `DELETE FROM sales_orders WHERE line_id = 'L4'`：第 2 关策略检查拒绝（`BLOCKED_STATEMENT`），不进入 `EXPLAIN`。
  2. **三种成因（三自变量隔离）**：按 `(definition_version, snapshot_id, implementation_ast)` 区分：
     - `CASE-DEFECT-01`：契约 `v2`、快照 `S1`、AST 漏扣退款 → `FAILED_SEMANTICS`。
     - `CASE-DEFINITION-01`：契约 `v1`、快照 `S1`、AST 与 `v1` 一致 → `25000`（合法旧口径，相对 `v2` 原因码 `METRIC_DEFINITION_UPGRADE`）。
     - `CASE-SNAPSHOT-01`：契约 `v2`、AST 与 `v2` 一致，`S0` 得 `25000`（放行 `PRELIMINARY`），`S1` 得 `23000`（放行 `FORMAL`），原因码 `LATE_REFUND_INGESTION`。
  3. **记忆晋升防火墙**：仅第六关通过才允许写入示例库；错误定义被拦时示例库条数为 `0`，随后回落命中已批准 `v2` 模板返回 `23000`。

### 2.3 边界（L6 固定词表启发式与 L3 本地完整性）

- **构造的边界场景**：
  - **L6 固定词表启发式**：含“仓库缺货”或“市场需求萎缩”的句段会被剥离进 `FOLLOWUP_QUESTIONS`，正式正文保留算术贡献；但**会漏检**同义改写（如“买家兴趣变淡”仍留在正式文本中），也**会误伤**包含关键词的元描述句（如“报告中没有缺货字段”被误剥离）。
  - **L3 条件化完整性**：仅以本地规则校验结果行数等于本次查询返回行数且未截断，不调用 `jobs.get`，不分配 `3,000,000` 字节缓冲区。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完五段；参数仅控制 `interactive_cli_run`。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 默认正确口径 `--definition v2` | `python labs/lab10_technical_success_semantic_gate/run_lab10.py --definition v2 --json` | `published = True`、`amount_minor = 23000`（`q3_v2_net_s1_minor`） |
| 练习 2 | 历史旧口径 `--definition v1` | `python labs/lab10_technical_success_semantic_gate/run_lab10.py --definition v1 --json` | `published = True`、`amount_minor = 25000`、`cause_label = "CASE-DEFINITION-01"`（不是 `CASE-DEFECT-01`） |
| 练习 3 | 错误定义被第六关拦截 `--definition wrong` | `python labs/lab10_technical_success_semantic_gate/run_lab10.py --definition wrong --json` | `published = False`、`blocking_stage = "STAGE_6_BUSINESS_VERIFY"`、`blocking_layer = "L5"` |
| 练习 4 | 关闭第六关数值对账 `--definition wrong --disable-gate L5` | `python labs/lab10_technical_success_semantic_gate/run_lab10.py --definition wrong --disable-gate L5 --json` | `published = True`、`amount_minor = 25000` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1]` 静态解析/编译、策略门禁、只解析 `dry-plan`、物理绑定 `EXPLAIN`（拦截 `invented_column`）与物理执行各自职责正交；前五关全绿仍可能算出错误净额 `25000`，必须依靠第六关独立对账拦截。
  - `[D1]` 仅凭金额 `25000` 无法区分缺陷、口径演进与快照迟到，必须结合 `(definition_version, snapshot_id, implementation_ast)` 三自变量裁决。
  - `[D1]` 记忆晋升防火墙可阻止未过第六关的错误 SQL 污染后续查询。
- **本实验不能证明**：
  - 本实验**不能证明**真实 Google BigQuery `dryRun` 或开源引擎 Wren（DA-006 原实验）的真实运行时行为（`[U]` / `[X1]` 差异）。
  - L6 固定词表启发式只演示正则/子串规则会漏检也会误伤，不代表大模型事实核查能力。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`WrongDefinitionPlannerStub` 根据 `--definition` 选择对应 SQL 文本，替代模型生成步骤；不调用大模型 API。
- **模拟与收窄说明**：本实验用 `sqlglot` + DuckDB `EXPLAIN` 复现表 9-1 六关，不使用 Wren；相对第 9.6 节收窄了 L1/L2 对单表漏退款的提前拦截，使第 12.4 节场景可真实执行前五关并在第六关拦截。
