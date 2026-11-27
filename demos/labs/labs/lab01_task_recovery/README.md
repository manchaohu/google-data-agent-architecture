# LAB-01：任务状态与断流恢复

> **核心问题**：连接断了，后台作业到底跑没跑？重发还是回查？  
> **对应章节**：Ch02（五类状态分离）、Ch06 (6.2)、Ch08 (8.1.2, 8.3.1–8.3.3)、Ch09 (9.3.1)  
> **证据等级**：`[G1]`（`jobs.get` / `jobs.getQueryResults` 控制面回查与 `:chat` 盲区行为） / `[D1]`（WAL 预写 `planned_job_id`、`state_version` CAS 条件更新、三级恢复状态机） / `[X1]`（合成数据 `23000` / `25000` 分跨进程崩溃恢复验证） / `[U]`（Google 托管服务端内部刷盘时序）

---

## 1. 运行命令

> 默认在 `demos/labs/` 目录下执行；不调用 Google Cloud，不调用任何大模型 API。支持原生 DuckDB 与兼容降级层双模式运行。

**Windows PowerShell**：

```powershell
cd demos\labs
.\.venv\Scripts\python.exe labs\lab01_task_recovery\run_lab01.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab01_task_recovery/run_lab01.py
```

*(查看完整结构化证据 JSON 追加 `--json`；强制兼容层追加 `--engine compat`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：盲目重发与嵌套重试放大）

- **做了什么**：
  1. 关闭 WAL `planned_job_id` 预写与发布幂等键，模拟断流后盲目重发同一请求。
  2. 使用规则桩 `NestedRetrySimulatorStub` 计算外层客户端重试（默认 `3` 次）× 服务端内部 SQL 自动重试（默认 `3` 次）的最坏执行次数。
- **观察到的错误结果**：
  - 断流后直接重发导致**物理执行 `2` 次、发布 `2` 次**；
  - `3 × 3` 嵌套重试在最坏情况下放大到 **`9` 次物理执行**。
- **根因**：缺乏独立于传输连接的预写式作业标识（`planned_job_id`）与发布层唯一幂等键，恢复端无法区分“作业未启动”与“作业已在后台完成但回执丢失”。

### 2.2 机制（WAL 预写 + `jobs.get` 先对账 + `state_version` CAS + 修订隔离）

- **做了什么**：
  1. **真实进程崩溃（`os._exit(42)`）**：子进程在 `--crash-point`（默认 `after_job`，即后端作业已 `DONE` 但本地尚未提交完成状态）调用 `os._exit(42)` 强制退出，**不写任何“中断状态”**（状态仍停留 `RUNNING`），由恢复进程自行依据 WAL 与控制面判断。
  2. **`jobs.get` 先对账后决策**：新进程读取 `task_attempts` 中的 `planned_job_id`，先调用 `jobs_get` 查询后端作业终态；若为 `DONE` 则直接拉取结果而不重跑 SQL；若为 `FAILED` 则在 `max_attempts`（总尝试次数上限，含首次；例如 `max_attempts=3` 为首次 + 最多 2 次恢复重试）预算内按 CAS 切换继续尝试，耗尽后进入专属终态 **`RETRY_EXHAUSTED`**。
  3. **发布幂等与 `state_version` CAS**：以 `(task_id, revision_no, contract_hash)` 为发布唯一键；当过期尝试 `att_01` 的迟到回执在 `att_02` 提交后到达时，`WHERE state_version = ? AND active_attempt_id = ?` 更新影响 `0` 行并被拒绝。
  4. **修订隔离**：`revision 2` 切换至 `v1` 口径得出 `25000` 分，而 `revision 1` 仍保持 `23000` 分不被污染。
- **验证结果**：
  - 默认 `after_job` 崩溃恢复：**物理执行 `1` 次、发布 `1` 次、交付 `23000` 分**；二次重复恢复**不新增物理执行与发布**（`created_new_publication = false`）。
  - 后端作业 `FAILED` 分支触发受限重试并成功交付 `23000` 分（`1` 次发布）。
  - `att_01` 迟到回执被 `state_version` 条件更新拒绝；`rev 2` = `25000` 分、`rev 1` = `23000` 分。

### 2.3 边界（防不住或会误判的情况）

- **无句柄盲区窗口**：若传输连接在后端未返回作业句柄（`planned_job_id` 为空）之前断开（例如未支持客户端指定 `jobId` 的托管 `:chat` 接口），协调器无法确认后端是否已执行，只能标记为 **`TRANSPORT_UNKNOWN_ABANDONED`**，无法保证零重发恢复。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 将崩溃点提前到作业提交前 `before_job` | `python labs\lab01_task_recovery\run_lab01.py --crash-point before_job` | 子进程在 WAL 登记后、`jobs.insert` 前以退出码 `42` 崩溃；恢复进程查无后端作业后补提交 1 次，最终仍是 `physical_tool_calls = 1`、`publication_count = 1`、`23000` 分。 |
| 练习 2 | 将崩溃点延后到发布前 `before_publish` | `python labs\lab01_task_recovery\run_lab01.py --crash-point before_publish` | 子进程在 `JOB_DONE_UNPUBLISHED` 后崩溃；恢复进程直接对账已完成的 `DONE` 作业并完成唯一一次发布（`1` 次执行、`1` 次发布、`23000` 分）。 |
| 练习 3 | 调整嵌套重试次数（例如客户端 2 × 服务端 4） | `python labs\lab01_task_recovery\run_lab01.py --client-retries 2 --server-retries 4` | 基线 `nested_retry_stub` 算出最坏 **`8` 次**物理执行；默认 `3 × 3` 时为 **`9` 次**。 |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - 即使工作进程以 `os._exit(42)` 硬崩溃且不写入任何中断状态，预写 `planned_job_id` + `jobs.get` 对账 + `(task_id, revision_no, contract_hash)` 幂等键也能保证物理执行 `1` 次、逻辑发布 `1` 次；
  - `state_version` 条件更新能够拦截过期尝试的迟到回执，`(task_id, revision_no)` 主键能够隔离口径修订版本。
- **本实验不能证明**：
  - 不代表 Google BigQuery 控制面或托管 `:chat` 服务端内部实现（`[U]`）；
  - 当外部工具不支持按客户端确定性 `jobId` 回查时（如无句柄盲区），本机制无法做到零重发恢复。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`NestedRetrySimulatorStub` 用确定性乘法模型演示客户端外层重试与服务端内部 SQL 重试的叠加放大效应。
- **模拟量（`[SIMULATED]`）**：`LocalBackendJobControlPlane` 在本地 SQLite 中模拟 BigQuery `jobs.get` / `jobs.getQueryResults` 控制面句柄结构及模拟扫描字节/槽位毫秒数（`sim_bytes_billed`、`sim_slot_ms`），不产生真实云端计费或 API 调用。
