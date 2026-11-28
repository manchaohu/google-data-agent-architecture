注意：本实验中的内存目录均保存在实验模块自身的本地模拟对象中（`[SIMULATED]`），不是 Google Cloud Knowledge Catalog；实验中的 Entry 资源不具备 `etag` 或 `ifMatch` 字段；即使对单个表条目 `PATCH` 写入成功，也不代表配套的概念条目、表条目和查询模板已经一起发布。本实验不读写 `fixtures/catalog_context_releases.json`，也不调用 Google Cloud。

# LAB-07：目录元数据写入的陷阱

> **核心问题**：一次看起来很普通的目录 `PATCH`，为什么会悄悄清空同级字段、删掉 47 列的标签、造出“幽灵条目”或覆盖别人的并发写入？  
> **对应章节**：Ch03 (3.3.2, 3.3.3, 3.8)  
> **证据等级**：`entries.patch` 参数语义（`updateMask`、`aspectKeys`、`deleteMissingAspects`、`allowMissing` 及 Entry 无 `etag`）来自 `[G1]`；先读全量再合并、写集所有权 `W_request <= W_owner`、不全覆盖时降级 `deleteMissingAspects` 与单写者增量队列为 `[D1]`；目录状态为 `[SIMULATED]` 内存模拟。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> `required_capabilities = ()`，原生 DuckDB 与 `DATA_AGENT_ENGINE=compat` 降级兼容层均可完整运行全部五段。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab07_catalog_metadata_write\run_lab07.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab07_catalog_metadata_write/run_lab07.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：整份替换、误删、幽灵条目与更新丢失）

- **做了什么**：
  1. 部分字段替换：对 `orders` 的 `usage-contract` 只发送 `evidence_ref = checks/order-grain/run-18`。
  2. 范围删除：扫描回执仅覆盖 `3/50` 列，仍带 `deleteMissingAspects=true` 提交全列范围同步。
  3. 幽灵条目：表名错拼为 `orderz` 时打开 `allowMissing=true`。
  4. 并发读改写：A 与 B 读到同一份初始 `data`，按 A 后 B 到达整份覆盖写回。
- **观察到的错误结果**：
  - 部分字段替换：`usage-contract` 只剩 `1` 个键（`evidence_ref`），原有的 `grain`、`domain_scope`、`rule_ref` 丢失（旁路 `unit-spec` 仍为 `1` 条 `CNY_MINOR_CENTS`）。
  - 范围删除：分类标签从 `50` 条暴跌至 `3` 条（均被改为 `restricted`），其余 `47` 条 `internal` 标签被静默删除。
  - 幽灵条目：不返回 `NOT_FOUND`，静默新建 `orderz`，条目总数变为 `2`。
  - 并发读改写：后到达的 B 覆盖先到达的 A，最终 `domain_scope = finance_close`，但 `evidence_ref` 退回 `run-17`（A 丢失）。
- **根因**：REST `entries.patch` 对内层 `Aspect.data` 执行整份替换、`allowMissing=true` 允许新建、范围删除按缺席即删，且 Entry 无 `etag`/`ifMatch`。

### 2.2 机制（读合并、覆盖降级、所有权、严格寻址与单写者增量队列）

- **做了什么 & 验证结果**：
  1. 先读全量再合并：四个键全部保留，前三个保持初始值，`evidence_ref` 更新为 `run-18`；`unit-spec` 保持 `1` 条。
  2. 范围安全与写集所有权：检测到 `coverage = 3/50`（`full_coverage_confirmed = false`）时把 `deleteMissingAspects` 降为 `false`，`50` 条分类全部保留（前 `3` 条 `restricted`，后 `47` 条 `internal`）。当 `W_request` 在 50 个分类键外夹带根路径 `usage-contract` 时，网关直接拒绝（`WRITE_SET_OUTSIDE_OWNERSHIP`），删除 `0` 条，分类与契约全数原样保留。
  3. 锁定 `allowMissing=false`：拼错 `orderz` 立即返回 `NOT_FOUND`，条目总数保持 `1`，无幽灵条目。
  4. 单写者增量队列：同一 `(entry, aspect_type, path)` 走单写者队列并按增量合并（不重放过期整份），最终四个键完整：`domain_scope = finance_close`、`evidence_ref = run-18`、`grain` 与 `rule_ref` 保持初始值。

### 2.3 边界（跨条目配套一致性不在单对象 PATCH 内）

- **构造的边界场景**：内存目录同时持有概念条目 `net_sales_v2`、表条目 `orders` 与查询模板 `vq_net_sales_qoq`；只对 `orders` 成功执行 `PATCH`。
- **机制的局限**：前后两次读取计算内容哈希可见，`net_sales_v2` 与 `vq_net_sales_qoq` 哈希完全不变，`changed_object_count = 1`、`companion_consistent = false`——跨条目配套发布必须依赖外部内容哈希发布清单（如 `LAB-03`）。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完五段；参数仅控制 `interactive_cli_run`。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 扫描覆盖率 `--scan-coverage 3/50` | `python labs/lab07_catalog_metadata_write/run_lab07.py --scan-coverage 3/50 --json` | `baseline_remaining_count = 3`，`mechanism_remaining_count = 50`（其中 `3` 条 `restricted`） |
| 练习 2 | 打开缺省新建 `--allow-missing` | `python labs/lab07_catalog_metadata_write/run_lab07.py --allow-missing --json` | 打开时 `entry_count = 2` 且 `orderz_exists = True`；默认关闭时 `reason_code = "NOT_FOUND"`、`entry_count = 1` |
| 练习 3 | 并发读改写 `--concurrent-writers 2` | `python labs/lab07_catalog_metadata_write/run_lab07.py --concurrent-writers 2 --json` | 基线 `evidence_ref` 仍为 `checks/order-grain/run-17`；机制为 `checks/order-grain/run-18` 且 `domain_scope = finance_close` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[G1, D1]` REST `entries.patch` 在不先读合并、不校验 `W_request <= W_owner`、不全覆盖检查或开启 `allowMissing=true` 时必然造成字段丢失、批量误删或幽灵条目。
  - `[D1]` 无 `etag`/`ifMatch` 时并发 RMW 会发生更新丢失，必须靠同寻址键单写者增量队列化解；单对象写成功不代表多条目配套生效。
- **本实验不能证明**：
  - 本实验目录为本地内存 `[SIMULATED]` 对象，不能证明真实 Google Cloud Knowledge Catalog 的服务端并发控制、IAM 权限校验或 Preview Context sets 运行时细节（`[U]`）。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`ScanCoverageScannerStub` 用于确定性模拟返回部分覆盖（如 `3/50`）的扫描回执，不连接外部扫描作业。
- **模拟量（`[SIMULATED]`）**：`SimulatedCatalogStore` 及其各段输出均带 `[SIMULATED]`，全部运行在实验模块的内存对象中；Entry 无 `etag` / `ifMatch`。
