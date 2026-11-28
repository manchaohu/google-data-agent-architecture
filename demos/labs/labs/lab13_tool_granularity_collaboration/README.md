注意：本实验第 1 段的通用 SQL 路径故意不经过 LAB-04 门禁，仅隔离对比工具粒度差异；第 2 段的字符数采用 Python `len()` 计算，不是模型 Token 数；第 4 段的异步句柄与虚拟时钟均为本地模拟（`[SIMULATED]`）；第 5 段采用本地 `local_*` 示意方法名与字段，不是规范 MCP 或 A2A 协议实现，且单机双子进程加凭证文件不等于云原生 IAM 隔离。本实验不演示“工具越多选错率越高”。

# LAB-13：工具粒度、渐进披露与协作边界

> **核心问题**：给 Agent 一个“执行任意 SQL”的工具，和给它一组强类型参数化工具，区别在哪？多个 Agent 协作与多层重试时，边界在哪里？  
> **对应章节**：Ch11 (11.3.1, 11.4.1, 11.4.2, 11.5.2, 表 11-4, 表 11-6, 图 11-2)  
> **证据等级**：重试乘数与统一预算来自 `[G1]`；参数化工具骨架与三层渐进披露来自 `[G2]`；异步长任务句柄、双子进程协同拓扑与反事实对照为 `[D1]`；第 1 段金额均来自本地 SQL 在原生 DuckDB / 降级 SQLite 上的真实查询结果，并与 `benchmarks.py` 独立基准核对。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> 本实验仅依赖 `sqlglot`（`required_capabilities = ("sqlglot",)`），在原生 DuckDB 与 `DATA_AGENT_ENGINE=compat` 降级兼容层下均可运行全部五段。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab13_tool_granularity_collaboration\run_lab13.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab13_tool_granularity_collaboration/run_lab13.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：自由 SQL 注入、全量常驻、嵌套放大、同步超时与共享凭证）

- **做了什么**：
  1. 第 1 段（`execute_sql`）：`GenericSqlToolPlannerStub` 对“跨表 UNION”与“漏掉分区过滤”两条触发输入拼接自由 SQL，在关闭 `LAB-04` AST 门禁下直接执行 `S1` 数据库查询。
  2. 第 2 段（全量 SOP 常驻）：将 30 份合成 SOP 的 `L1 + L2` 全文一次性拼入上下文并统计 `len()`。
  3. 第 3 段（嵌套重试乘数）：实际执行三层嵌套重试（每层 3 次 / 每层 4 次），记录每条叶子调用轨迹与在途并发数。
  4. 第 4 段（同步等待 `[SIMULATED]`）：用注入的 `SimulatedClock` 同步等待 `480s` 作业（调用方超时阈值 `30s`，不真睡眠）。
  5. 第 5 段（同进程共享凭证）：只读分析入口与写工具同进程共享 `["data.read", "pipeline.write"]` 凭证，接收注入写指令。
- **观察到的错误结果**：
  - 第 1 段：跨表 `UNION ALL` 查出 `3` 行，其中 `hr_payroll_sensitive` 泄露 `2` 行（合法 `WH_EAST_01` 仍为 `18000`）；漏掉 `sale_date` 分区过滤时扫入 Q2+Q3 得到 `45000`（`has_date_partition_filter = False`）。
  - 第 2 段：30 份 SOP 常驻全文占用 `34290` 字符（单份 `L1 = 96`，`L2 = 1047`）。
  - 第 3 段：三层各 3 次与各 4 次的真实轨迹条数分别放大至 `27` 条与 `64` 条，而同一时刻在途并发数仅为 `1`。
  - 第 4 段：在 `30s` 处触发 `CALLER_TIMEOUT`（`reason_code = "SYNC_RPC_TIMEOUT"`）。
  - 第 5 段：只读入口直接调通写工具，`direct_write_blocked = False`、`in_process_write_count = 1`。
- **根因**：通用工具将自由 SQL 构造权交给调用方；无渐进加载烧毁上下文；每层独立重试导致指数级乘数爆炸；重型作业阻塞同步 RPC；同一进程共享凭证使爆炸半径贯穿读写入口。

### 2.2 机制（参数化工具、L1+L2 渐进披露、顶层预算、异步句柄与双子进程委托）

- **做了什么 & 验证结果**：
  1. 第 1 段（`query_warehouse_net_sales`）：强类型校验拒绝含 `UNION`/引号的参数（`INVALID_TOOL_PARAMETER`，执行 `0` 次）和缺日期参数（`MISSING_REQUIRED_PARAMETER`，执行 `0` 次）；合法参数 `("WH_EAST_01", "2026-07-01", "2026-10-01")` 执行固化 SQL 骨架，返回 `1` 行、`18000`、`leaked_sensitive_rows = 0`（`has_date_partition_filter = True`）。
  2. 第 2 段（渐进披露）：`L1` 索引常驻 `2880` 字符；`SopIntentMatcherStub` 在意图含 `procedure #07` 或 `sop-skill-07` 时仅加载 `sop-skill-07` 的 `L2`，合计 `3927` 字符，且 `L3` 外部资产注入为 `loaded_l3_chars = 0`。
  3. 第 3 段（统一预算）：仅顶层任务契约持有预算（内层重试上限 `1`），轨迹收敛至 `3` 条或 `4` 条，同一时刻在途保持 `1`。
  4. 第 4 段（异步句柄 `[SIMULATED]`）：`t = 0s` 立即返回 `job_id = "job_lab13_async_0001"` 与状态 `RUNNING`；在 `120s`、`240s`、`360s`、`480s` 轮询 `4` 次后到达终态 `SUCCEEDED`（`rpc_timeouts = 0`）。
  5. 第 5 段（双子进程委托）：启动 `analyst_ro` 与 `engineer_rw` 两个独立子进程，仅通过 `stdin/stdout` 交换单行 JSON（不开网络端口）。只读进程直写返回 `CREDENTIAL_SCOPE_DENIED`；工程进程严格经历 `submitted -> working -> input-required -> completed` 四态并交付 `Artifact`；未改写载荷时 `content_sha256` 通过，载荷 UTF-8 改写 1 个字节后返回 `ARTIFACT_HASH_MISMATCH`。

### 2.3 边界（机制覆盖不到的局限）

- **构造的边界场景与机制局限**：
  - 第 1 段故意关闭了 `LAB-04` 的 AST 门禁；真实生产环境中即使用户使用工具，仍需保留 `LAB-04` 的只读 AST 检查与引擎权限隔离。
  - 第 2 段统计的是确定性 Python 字符数 `len()`，不是大模型分词器的 Token 数，也不能替代模型在复杂指令下的真实召回评测。
  - 第 3 段累计尝试次数上限（`27`/`64`）与同一时刻并发数（`1`）是两个独立维度，降低单时刻并发并不能消除累计账单与下游重入放大。
  - 第 5 段的 `local_*` 方法名与字段名仅为本地示意，**不是**规范 MCP 或 A2A 协议；单机两个子进程加临时凭证文件也**不等于**云原生 IAM 隔离。
  - 本实验按规划明确**不演示**“工具越多选错率越高”。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种参数，实验本体都会跑完五段；下表参数仅控制 `interactive_cli_run` 交互分支。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 切换为通用 SQL 工具 `--tool generic` | `python labs/lab13_tool_granularity_collaboration/run_lab13.py --tool generic --json` | `interactive_cli_run.tool_result` 中 `leaked_sensitive_rows = 2`、`missing_partition_amount = 45000`、`has_date_partition_filter = False`（默认 `parameterized` 返回 `18000`、`0` 泄露） |
| 练习 2 | 调整三层重试上限 `--retry-layers 3 --retries-per-layer 3` | `python labs/lab13_tool_granularity_collaboration/run_lab13.py --retry-layers 3 --retries-per-layer 3 --json` | `interactive_cli_run.retry_result` 中 `nested_trace_count = 27`、`unified_trace_count = 3`（默认 `3/4` 时分别为 `64` / `4`） |
| 练习 3 | 启用同进程共享凭证 `--shared-credentials` | `python labs/lab13_tool_granularity_collaboration/run_lab13.py --shared-credentials --json` | `interactive_cli_run.delegation_result` 中 `direct_write_blocked = False`、`in_process_write_count = 1`（默认双子进程下为 `True` / `0`） |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[G2, X1]` 在无外部门禁兜底时，自由 `execute_sql` 具备构造跨表 `UNION` 与遗漏分区条件的风险，而强类型参数化工具从参数校验与固化骨架上消除了这两类 SQL 变形。
  - `[G2]` 三级渐进披露可将上下文常驻负载从全量 `L1+L2`（`34290` 字符）压降至 `L1+单份L2`（`3927` 字符），且激活 `L2` 时 `L3` 保持未载入。
  - `[G1]` 多层独立重试会使调用轨迹呈指数级放大（`27` / `64`），收敛到顶层契约单一预算后轨迹降为 `3` / `4`；累计尝试上限与并发数相互独立。
  - `[D1]` 异步确定性句柄配合轮询可绕开同步 RPC 超时；双子进程凭证隔离配合 `content_sha256` 能拦截越权直写与产物篡改。
- **本实验不能证明**：
  - 不证明任何真实大语言模型在真实提示词下的“工具数量增多导致选错率上升”或推理准确率。
  - 本地 `SimulatedClock`、虚拟作业耗时（`480s`）与同步超时（`30s`）为 `[SIMULATED]`，不反映真实云端 BigQuery / Dataform 排队与延迟分布（`[U]`）。
  - 本实验第 5 段的 `local_*` JSON 消息与四态流转不是 MCP 或 A2A 规范实现；单机子进程与本地凭证文件不等同于云原生 IAM 策略边界。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：
  - `GenericSqlToolPlannerStub`：按触发关键词确定性构造含跨表 `UNION` 或漏 `sale_date` 条件的自由 SQL；用于替代不可控模型生成以稳定复现基线风险。
  - `SopIntentMatcherStub`：仅扫描 30 份 SOP 的 `L1` 提取显式 `sop-skill-XX` / `procedure #XX` 命中目标（忽略所有 `L1` 共有的 `"warehouse metrics"`）。
  - `MultiLayerTransientFailureStub`：在最坏路径验证中返回确定性瞬态 `503` 以触发完整嵌套轨迹。
  - `AsyncJobLifecycleStub`：根据注入 `SimulatedClock` 返回 `RUNNING` / `SUCCEEDED`。
  - `PromptInjectionDelegationStub`：向只读入口注入模拟越权写指令，对比同进程直通与跨子进程拒绝。
- **模拟量（`[SIMULATED]`）**：`long_job_sync_wait` 与 `long_job_async_handle`（`480s` 作业、30s RPC 超时、`120s` 轮询步进与 `job_lab13_async_0001` 句柄）均标有 `[SIMULATED]`。
- **协议声明**：第 5 段子进程 `stdin/stdout` 消息中的方法与字段（`local_discover_capabilities`、`local_submit_task`、`local_step_task`、`local_resume_task`、`local_state`、`content_sha256`）仅是教学示意，不兼容也不作为 MCP 或 A2A 规范依据。
