注意：本实验所有流式事件序列均为实验模块内的合成数据（`[SYNTHETIC_STREAM]`），不是真实 Google API 录制；3 MB（3,000,000 字节）载荷上限通过行前缀（`rows[:truncate_at]`）与 `[SIMULATED]` 元数据做本地近似，并未实际分配 3,000,000 字节缓冲区；`LocalBigQueryJobStub` 是本地确定性规则桩（`[STUB]`），不是真实 BigQuery；核验标签 `STREAM_VISIBLE_ONLY` / `JOB_VERIFIED_FORMAL` 及代码中的本地次序（`1 < 2`）均为本实验本地名字与排序，不是书稿第 7 章定义的值或分数。

# LAB-09：流式执行证据与结果完整性

> **核心问题**：流里先后出现了几条 SQL 和几个作业，哪条 SQL 对应哪个结果？流正常结束或返回 HTTP 200，结果就完整、可发布了吗？  
> **对应章节**：Ch07 (7.2.2, 7.2.3 双层执行证据图, 7.3 表 7-1, 7.4.2 流帧解码与分页接管, 7.5, 图 7-1)  
> **证据等级**：3 MB 上限与分页参数、`FINAL_RESPONSE` 与 HTTP 200 Trailer 错误语义、权限不重写来自 `[G1]`；双层只追加证据图、`sqlglot` 规范化 AST 对账、两阶段发布门禁与纯函数后处理为 `[D1]`；所有数字由桩返回行计数算出，并与 `benchmarks.py` 独立基准核对，零 Google Cloud 调用。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> 本实验仅依赖 `sqlglot`（`required_capabilities = ("sqlglot",)`），原生 DuckDB 与 `DATA_AGENT_ENGINE=compat` 降级层均可全量运行，不整项 `SKIP`。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab09_streaming_evidence_completeness\run_lab09.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab09_streaming_evidence_completeness/run_lab09.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：按位置误绑、截断求和、盲发与字符串比较）

- **做了什么**：
  1. 第 1 段（按位置配对）：把流里最先出现的作废候选 `sql_a` 绑定到随后的作业 `bq_job_J7`。
  2. 第 2 段（截断求和）：直接对流内截断返回的前 `3` 行 `DataResult` 求和。
  3. 第 3 段（盲目发布）：观测到 `FINAL_RESPONSE` 后立即发布，无视 HTTP `200` 之后的 `transport.trailerError`。
  4. 第 4 段（字符串比较与裸除法）：直接按字符串比较 `"9000"` 与 `"18000"`，并对缺少 `2026Q2` 基期的产品 `C` 直接相除。
- **观察到的错误结果**：
  - 第 1 段：误绑作废候选 `sql_a`。
  - 第 2 段：截断 `3` 行求得 `35000`（漏掉第 2 页的 `Q3 B=10000` 与 `C=5000`）。
  - 第 3 段：在 `INTERNAL` 尾部错误下仍置 `published = True`（`deliverable_count = 1`）。
  - 第 4 段：字符串字典序判定 `"9000" > "18000"` 为 `True`，产品 C 抛出 `ZeroDivisionError`。
- **根因**：仅按流内位置或文本表面做决策，把未闭环的流片段当作完整且已核实的终态交付。

### 2.2 机制（规范化 AST、分页拉齐、两阶段门禁、纯函数与消歧）

- **做了什么 & 验证结果**：
  1. 第 1 段（AST 对账）：`sqlglot` 规范化 AST 验证 `sql_b` 与 `LocalBigQueryJobStub.jobs_get("bq_job_J7")` 一致（升级为 `VERIFIED`、`JOB_QUERY_MATCH`），`sql_a` 保持 `DISCARDED_CANDIDATE`；同步验证仅差空白/注释时字节比较为 `False` 而 AST 为 `True`，漏连接 `sales_refunds` 时 AST 为 `False`。
  2. 第 2 段（分页拉齐）：经 `pageToken = "tok_page_2"` 拉取第 2 页（`Q3 B=10000, C=5000`），末页 `pageToken` 为空、累计 `5` 行等于 `totalRows`、`jobComplete = True`，完整总额 `50000`（`Q2 = 27000`、`Q3 = 23000`），满足 `35000 < 50000`。
  3. 第 3 段（两阶段门禁与只追加账本）：尾部报错流标 `TRANSPORT_FAILED`、`published = False`、`deliverable_count = 0`；无报错流按 `(T_LAB09_PUB, 1)` 重复发布 2 次交付物总数保持 `1`；关联边升级/改为 `SUPERSEDED`（`link_versions: 1 -> 2`）后，`observation_nodes` 保持 `5` 条且原节点 SHA-256 不变。
  4. 第 4 段（纯函数计算）：整数分判定 `9000 > 18000` 为 `False`；算出 `qoq_s1` 总差额 `-4000`（`-14.81%`）、`A: -1000 / -11.11%`、`B: -8000 / -44.44%`、`C: 5000 / N/A_ZERO_BASE`（`zero_division_raised = False`），三项差额之和等于 `-4000`。
  5. 第 5 段（同 SQL 双作业消歧）：同文本 SQL 对应 `bq_job_J7`（`S0`：Q3 B=`12000`、Q3=`25000`）与 `bq_job_J8`（`S1`：Q2=`27000`、Q3=`23000`），关联状态标为 `AMBIGUOUS`，按最后一个 `state == "DONE"` 且 `errorResult is None` 的作业采信 `bq_job_J8`。

### 2.3 边界（无作业句柄连接器与权限拒绝）

- **构造的边界场景**：
  - Looker / 数据库连接器流中没有 `bigQueryJob`：回查状态记为 `job_metadata_unobserved`、`jobs_get_calls = 0`、本地核验标签为 `STREAM_VISIBLE_ONLY`（低于 `JOB_VERIFIED_FORMAL`；代码内本地排序 `1 < 2` 仅供顺序断言，不是书中的分数）。
  - 权限错误 `PERMISSION_DENIED`：在第 1 段即中止，`rewrite_attempts_count = 1`、`next_rewrite_triggered = False`、`status = "REJECTED_BY_AUTH"`。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完六段；参数仅控制 `interactive_cli_run`。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 更改截断行前缀 `--truncate-at 1|2|3|4` | `python labs/lab09_streaming_evidence_completeness/run_lab09.py --truncate-at 3 --json` | `3 -> visible_sum_minor = 35000`（完整总额 `50000`）；`1 -> 9000`、`2 -> 27000`、`4 -> 45000` |
| 练习 2 | 注入 HTTP 200 尾部错误 `--inject-trailer-error` | `python labs/lab09_streaming_evidence_completeness/run_lab09.py --inject-trailer-error --json` | `trailer_result.published = False`、`deliverable_count = 0`（默认不注入为 `True`、`1`） |
| 练习 3 | 多尝试流段数 `--attempts 3` | `python labs/lab09_streaming_evidence_completeness/run_lab09.py --attempts 3 --json` | `attempts_result.sql_segments_observed = 3`、`bound_on_attempt = 3`，而权限路径 `auth_stop_attempt = 1` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1, X1]` 在出现中间重试候选、跨页截断、尾部错误或同 SQL 多作业时，双层只追加账本 + `sqlglot` AST 对账 + 分页拉齐 + 两阶段幂等门禁可确定性消除错绑、残缺求和与重复发布。
  - `[G1]` 整数分与 `Decimal` 后处理可彻底消除字符串字典序比较错判及零基数 `ZeroDivisionError`。
- **本实验不能证明**：
  - 不证明真实 Google Cloud Conversational Analytics API、BigQuery 或 Looker 运行时的网络延迟与配额表现（`[U]`）。
  - 本实验未执行 3,000,000 字节实体内存分配，仅用 `rows[:truncate_at]` 模拟行截断；`LocalBigQueryJobStub` 与 `STREAM_VISIBLE_ONLY`/`JOB_VERIFIED_FORMAL` 仅为本地模型，不代表官方 API 字段或书中固定分值。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`LocalBigQueryJobStub` 用于模拟 `jobs.get` 与带 `pageToken` 的 `jobs.getQueryResults`，只决定页切分、作业元数据与模拟 SQL 文本；不连接 Google Cloud。
- **模拟量（`[SIMULATED]`）**：`data_result_byte_size = 3_000_000`（bytes）为元数据标记，用于表示超过 3 MB 上限时服务端按行截断的边界条件。
- **合成流声明**：六段流事件均内置在本实验模块内并标记 `[SYNTHETIC_STREAM]`，均由规则构造而非真实 API 录制；核验标签 `STREAM_VISIBLE_ONLY` / `JOB_VERIFIED_FORMAL` 与本地次序值 `1 < 2` 仅是本地实现命名。
