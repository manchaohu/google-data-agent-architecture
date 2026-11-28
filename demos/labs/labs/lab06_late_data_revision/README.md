# LAB-06：迟到数据、口径升级与重述账本

> **核心问题**：同样是 250 变 230，原因可能完全不同。系统怎么区分，怎么保留历史？  
> **对应章节**：Ch05 (5.5.2)、Ch14 (14.1–14.5，表 14-1、表 14-2、第 14.2.3 节只追加重述账本，图 14-1、图 14-2)  
> **证据等级**：`[G1]` BigQuery `PARTITIONS` / Dataform Assertions / Dataplex Quality 底层信号源；`[X1]` 书中 DA-008 与 DA-009 双线实验（`25000 -> 23000`）；`[D1]` 本实验用本地 DuckDB/SQLite 视图模拟语义层（不使用 Wren）、五态就绪门禁、触发器防改写账本与 `MIXED_CAUSE` 拆解

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不调用 Google Cloud，不调用任何大模型 API。

**Windows PowerShell**：

```powershell
cd demos\labs
python labs\lab06_late_data_revision\run_lab06.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab06_late_data_revision/run_lab06.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：常见错误做法）

- **做了什么**：通过 `NaiveOverwriteStorageStub` `[STUB]` 在同一份可变库中直接 `INSERT` 迟到退款并对 `mutable_reports` 执行真实 SQL `UPDATE`，把初版 `25000` 分原地覆写为 `23000` 分。
- **观察到的错误结果**：事后试图重放初版 `r1` 时，底层表与报表均已变成新状态，重放只算出错误的 **`23000`** 分，历史原报 `25000` 分彻底丢失。
- **根因**：缺乏物理快照隔离与只追加重述账本，原地 `UPDATE` 会毁灭审计可复现性。

### 2.2 机制（引入控制面与门禁）

- **做了什么**：
  1. `FiveStateDataReadinessGate` 根据指标血缘（从 [catalog_context_releases.json](../../fixtures/catalog_context_releases.json) `context_sets` 动态解析 `required_tables`，不再硬编码 `metric_id`）判定五态数据就绪度：**`S0 -> INCOMPLETE`**、**`S1 -> READY`**、**`S2 -> REVIEW_REQUIRED`**（对账失败）、剥离证据 **`UNKNOWN`**、错配证据 **`EVIDENCE_MISMATCH`**。
  2. `AppendOnlyRevisionLedger`（带 SQLite `BEFORE UPDATE / BEFORE DELETE` 数据库触发器硬防改写）分别记录**轨道 A（DA-009 快照补数 `S0 -> S1`：`r1=25000 PRELIMINARY_RELEASED -> r2=23000, delta=-2000, LATE_REFUND_INGESTION`）**与**轨道 B（DA-008 口径升级 `v1 -> v2`：`m1=25000 -> m2=23000, delta=-2000, METRIC_DEFINITION_UPGRADE`）**。
  3. 重复投递 `S1` 到达事件 `N` 次，被五元组幂等约束折叠，版本数严格保持 **`2`**。
  4. 当定义（`v1 -> v2`）与快照（`S0 -> S1`）同时变化时，因“扣退款”口径只有在退款事件入库后才显现，四个格点为 `(v1,S0)=25000`、`(v2,S0)=25000`、`(v1,S1)=25000`、`(v2,S1)=23000`。**归因结果取决于计算顺序**，无法唯一拆分：顺序一（先在 `S0` 上换定义 `v1->v2` 得定义差额 `0`，再在 `v2` 下换快照 `S0->S1` 得快照差额 `-2000`）；顺序二（先在 `v1` 下换快照 `S0->S1` 得快照差额 `0`，再在 `S1` 上换定义 `v1->v2` 得定义差额 `-2000`）。因此系统标记 `MIXED_CAUSE` 并同时输出两种拆解。
  5. 重放 `r1` 对照冻结快照 `S0` 还原 **`25000`** 分，并核对结果摘要与账本 `record_content_sha256` 100% 一致。
- **验证结果**：与 [benchmarks.py](../../src/data_agent_labs/benchmarks.py) 完全一致，SQLite 触发器确定性拦截 `UPDATE`/`DELETE`。

### 2.3 边界（防不住或会误判的情况）

- **构造的边界场景**：物理快照 `S0` 按保留策略过期清理（`snapshot_expired=True`）。
- **机制的局限**：**快照过期后只能返回 `NON_RECOMPUTABLE_SNAPSHOT_EXPIRED` 与账本归档值 `25000` 分，无法现场重算**（第 14.4.2 节），严禁拿当前最新快照 `S1` 重算出的 `23000` 冒充历史重放回执。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 切换评估快照至 `S0` 或 `S2` | `python labs\lab06_late_data_revision\run_lab06.py --snapshot S2` | `--snapshot S0` 得 `INCOMPLETE`（`25000`）；`--snapshot S1` 得 `READY`（`23000`）；`--snapshot S2` 得 **`REVIEW_REQUIRED`**（阻断放行） |
| 练习 2 | 人为剥离就绪证据 | `python labs\lab06_late_data_revision\run_lab06.py --strip-evidence` | 就算底层算出 `23000` 分，仍判定为 **`UNKNOWN`**（`BLOCK_FORMAL_RELEASE_UNKNOWN_READINESS`），绝不因数值巧合放行 |
| 练习 3 | 模拟上游事件重复投递 5 次 | `python labs\lab06_late_data_revision\run_lab06.py --replay-event 5` | `created_flags` 为 `[true, false, false, false, false]`，DA-009 账本总版本数严格保持 **`2`** |

*(Linux bash 下将命令中的反斜杠 `\` 替换为正斜杠 `/` 即可。)*

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - 数据库触发器 + 五元组幂等键可在存储层强保证账本只追加不可变，重放 `r1` 精确还原 `25000` 分且与 `SHA-256` 一致 `[D1]`。
  - 五态就绪门禁与正交原因码可把同为 `25000 -> 23000` 的快照补数（DA-009）、口径升级（DA-008）与混合变更（`MIXED_CAUSE`）彻底区分 `[X1/D1]`。
- **本实验不能证明**：
  - 书中 DA-008 / DA-009 使用真实 Wren Engine 语义引擎 `[X1]`，本实验用本地 DuckDB/SQLite 视图模拟语义层，**不使用 Wren** `[D1]`。
  - 本地快照数据库文件隔离是 BigQuery Time Travel / Table Snapshots 的教学类比，不代表生产级 BigQuery 快照保留计费实现 `[U]`。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：
  - `NaiveOverwriteStorageStub`：代表原地 `INSERT/UPDATE` 覆写历史的反例策略。
  - `RestatementCoordinatorStub`：按契约变化与快照变化确定性判别 `LATE_REFUND_INGESTION` / `METRIC_DEFINITION_UPGRADE` / `MIXED_CAUSE`。
  - 定义于 [revision_stub.py](../../src/data_agent_labs/stubs/revision_stub.py)，输出带 `[STUB]` 标记。
- **模拟量（`[SIMULATED]`）**：
  - `duckdb_semantic_views` 标明本实验用 DuckDB/SQLite SQL 视图模拟可编译语义层（替代 Wren MDL）；`snapshot_retention_expired` 标明快照过期策略模拟。
