注意：本实验不调用大模型；使用的 `MiniDataformSimulator` 与本地 DuckDB/SQLite 账本不是真实 Dataform，也不连接 Google Cloud；`r1` 的 `25000` 来自 `late_arrival_scenario` 中 `run 2` 在 `3` 天回刷窗口（`lookback_days = 3`）下经 WAP 发布的结果，不是 `S0` 快照查询的结果；全流程只有一次模拟审批（`HG2_CHANGE_APPROVAL`，由 `HumanApprovalGateStub` 规则桩执行）；真实 Git PR、`actAs`、Cloud Scheduler、大模型以及其余三道人工门禁（`HG1`、`HG3`、`HG4`）在本实验中只列名、不演示（`demonstrated = False`）。

# DEMO-02：跨轨交接：从分析发现到管道修复与重述

> **核心问题**：只读分析发现口径结果与独立基准不一致时，系统如何阻断原地改表并把变更安全交接给数据工程管道修复与账本重述？  
> **对应章节**：Ch01 (1.7), Ch10 (10.2–10.6), Ch11 (11.6), Ch14 (14.1–14.5)  
> **证据等级**：跨轨 Task 状态机、写集审查、WAP 发布与只追加重述账本源自参考架构（`[D1]`）与本地合成数据实执行（`[X1]`）；真实 Git PR、`actAs`、Cloud Scheduler 与大模型在本实验不做演示（`[U]`）。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> `required_capabilities = ("sqlglot", "native_duckdb")`；按协作约定 `D-10`，本工作项只在 Windows 原生 DuckDB 上做一轮验收。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
Remove-Item Env:DATA_AGENT_ENGINE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe labs\demo02_cross_track_handoff\run_demo02.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/demo02_cross_track_handoff/run_demo02.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：3 天回刷窗口导致对外 `25000` 与只读连接禁写）

- **做了什么**：
  1. 实验准备阶段按 `fixtures/mini_dataform_project.json` 的 `late_arrival_scenario` 运行 `run 1`（`2026-10-02`, `S0`）建表，再在 `run 2`（`2026-10-17`）加载迟到退款并用 `lookback_days = 3` 增量执行，经 `WapPublishManager` 发布对外消费视图，并向 `AppendOnlyRevisionLedger` 追加 `r1`。
  2. 只读分析任务持有空写集（`authorized_write_set = []`），通过 `read_only=True` 的 DuckDB 连接查询对外视图，并尝试在同一连接上建表。
- **观察到的错误/拦截结果**：
  - 增量表 `fct_refunds_incremental` 为 `0` 行，对外 Q3 净额为 `25000` 分（`r1 = 25000`），与 `benchmarks` 的独立基准 `23000` 分不一致。
  - 同一只读连接尝试建表直接抛出 `EnginePermissionException`，不产生新表；此时尚未创建工程任务，账本只有 `r1`。
- **根因**：`run 2` 发生在退款发生约 15 天后，`3` 天回刷窗口漏掉了两笔 L4 退款；只读分析轨道无写权限，不能原地改表修复。

### 2.2 机制（跨轨立项 + `HG2` 唯一审批 + 隔离编译写集审查 + 30 天修复与重述）

- **做了什么 & 验证结果**：
  1. 状态机拒绝在只读任务上改表，新建工程任务记录，其 `parent_task_id` 等于分析任务的 `task_id`。
  2. 全流程触发唯一一次人工门禁 `HG2_CHANGE_APPROVAL`（由 `HumanApprovalGateStub` `[STUB]` 批准，`human_gate_count = 1`）。
  3. 批准后以非空 `schemaSuffix = "eng_pr41"` 做隔离编译（物理 schema 与规范 schema 不同），经 `inspect_compilation_write_set` 验证 `violations == []` 后执行 `run 2`（`lookback_days = 30`）。
  4. 增量表写入 `2` 行，断言 `assert_settlement_quality` 为 `SUCCEEDED`，`WapPublishManager` 发布后对外 Q3 净额变为 `23000` 分。
  5. 调用 `AppendOnlyRevisionLedger.append_release` 追加 `r2`（`created = True`、`delivered_value_minor = 23000`、`parent_release_id = "r1"`、账本自动算得 `delta_from_parent_minor = -2000`、`revision_reason_code = "LATE_REFUND_INGESTION"`、`release_lineage_status = "RESTATED"`），同时 `r1` 的 `delivered_value_minor` 保持 `25000` 不变。

### 2.3 边界（未批准、窗口仍为 3 天及不演示范围）

- **构造的边界场景**：
  1. **未批准（`--no-approve-change`）**：不执行 30 天修复，不追加 `r2`，对外 Q3 仍为 `25000`，账本只有 `r1`，`human_gate_count = 0`。
  2. **已批准但 `lookback_days = 3`**：增量表仍为 `0` 行，对外 Q3 仍为 `25000`，不追加 `23000` 的 `r2`，`r1` 保持 `25000`。
- **机制的局限**：`HG1`、`HG3`、`HG4`、真实 Git PR、`actAs`、Cloud Scheduler 与真实大模型均标注 `demonstrated = False`，不在本实验演示；也不重做 `LAB-12` 的脏数据断言失败、Cancel 与回滚对照。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完基线、机制、边界三段；下面两个参数只决定 `interactive_cli_run`，且仅在内存中运行、不写回种子。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 默认不批准（无 `--approve-change`） | `python labs/demo02_cross_track_handoff/run_demo02.py --json` | 只读结果 `25000` vs 基准 `23000`，`human_gate_count = 0`，账本只有 `r1`，无 `r2` |
| 练习 2 | 批准变更（默认 `--lookback-days 30`） | `python labs/demo02_cross_track_handoff/run_demo02.py --approve-change --json` | 对外 Q3 为 `23000`，增量表 `2` 行，`r2 = 23000`，`delta = -2000`，`r1` 仍 `25000`，`human_gate_count = 1` |
| 练习 3 | 批准但窗口仍设为 3 天 | `python labs/demo02_cross_track_handoff/run_demo02.py --approve-change --lookback-days 3 --json` | 增量表 `0` 行，对外 Q3 仍为 `25000`，无 `r2` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1, X1]` 复现了只读分析连接发现 `25000 != 23000`、只读连接写表被 `EnginePermissionException` 拦截、跨轨派发带 `parent_task_id` 的工程任务经审批、隔离编译、写集审查与 WAP 切换将对外视图修正为 `23000`，并在只追加账本中保留 `r1 = 25000` 与 `r2 = 23000 (delta = -2000)` 的完整谱系。
  - `[D1]` 证明若未获批准或回刷窗口仍为 3 天，对外数值与账本不会错误变更或生成虚假重述。
- **本实验不能证明**：
  - `[U]` 迷你 Dataform 模拟器与本地 DuckDB/SQLite 账本不代表真实 Google Cloud Dataform、Git PR 工作流、`iam.serviceAccounts.actAs` 或 Cloud Scheduler。
  - `[U]` 不评估任何大语言模型的规划或 SQLX 编写准确率；其余三道人工门禁 `HG1`、`HG3`、`HG4` 仅列名未演示。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`HumanApprovalGateStub` 依据确定性开关 `--approve-change` 模拟 `HG2_CHANGE_APPROVAL` 人工门禁裁决，不调用大模型。
- **复用组件**：`MiniDataformSimulator`、`WapPublishManager`、`inspect_compilation_write_set`、`AppendOnlyRevisionLedger`、`TaskContract`（均原样调用，未作修改）。
