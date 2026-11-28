注意：本实验不调用大模型；模块里的五行对话导出行是 `[SYNTHETIC]` 合成数据，不是 BigQuery 对话导出表；字符串相同（或不相同）不是结果等价与否的判据；枚举漂移哨兵只报告基数变化，不自动归类新枚举进既有口径；书中另外三个离线评测维度（检索绑定、AST 不变量、轨迹预算）以及 Dataplex、Cloud Scheduler、Looker 在本实验中只列名、不演示；本实验也不重做 `LAB-05` 的 `65` 对 `35` 防重账。

# LAB-15：评测口径与漂移哨兵

> **核心问题**：评测说“通过率 95%”，这个数字可信吗？上线后 SQL 都不报错，怎么第一时间知道已经系统性少算了？  
> **对应章节**：Ch13 (13.1.1 日志遮蔽与会话碎片化, 13.1.2 三类漂移, 13.2.3 七级评估漏斗与金丝雀哨兵)  
> **证据等级**：BigQuery 对话导出 `session_id` 单轮粒度来自 `[G1]`；对话导出 5 行样本为 `[SYNTHETIC]` 合成数据；结果集等价与枚举基数哨兵由本实验在 DuckDB 内存表中实执行验证（`[D1]`）；另三个评测维度及云端 Dataplex/Cloud Scheduler/Looker 在本地只列名不演示（`[U]`）。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> `required_capabilities = ()`；按协作约定 `D-10`，本工作项当前只在 Windows 原生 DuckDB 上做一轮验收。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
Remove-Item Env:DATA_AGENT_ENGINE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe labs\lab15_eval_drift_sentinel\run_lab15.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：单轮 `session_id` 计数、字符串比对与静默枚举漏算）

- **做了什么**：
  1. 在 5 行 `[SYNTHETIC]` 对话导出行（2 个 `conversation_id`、3 个 `task_id`、4 个 `(task_id, attempt_id)`、5 个 `session_id`）上用 `COUNT(DISTINCT session_id)` 当作会话数。
  2. 对两条等价反连接 SQL（`LEFT JOIN ... WHERE r.refund_id IS NULL` vs `NOT EXISTS (...)`）直接做 SQL 字符串精确比对。
  3. 当表内只有 2 行 `settled` 退款时，执行 `WHERE refund_status = 'settled'` 返回 `2000`。
- **观察到的错误结果**：
  - `COUNT(DISTINCT session_id)` 得到 `5`，高估真实会话数（`2`）。
  - 两条结果完全一致的等价反连接 SQL 因文本写法不同被字符串比对错判为 `INCONSISTENT`。
  - 未配置基数哨兵时，面对新增枚举值查询仍静默执行不报错，无法察觉净额或退款口径漏算。
- **根因**：把单轮问答键当作多轮会话键、把 SQL 文本当作执行等价代理、只看 SQL 是否报错而不监测枚举分布变化。

### 2.2 机制（三级标识、行序无关 $\varepsilon$ 结果集比对与枚举基数哨兵）

- **做了什么 & 验证结果**：
  1. **三级标识计数**：从 5 行 `[SYNTHETIC]` 导出数据中分别统计得 `conversation_id = 2`、`task_id = 3`、`(task_id, attempt_id) = 4`，清晰区分于单轮 `session_id = 5`。
  2. **结果集等价 vs 扇出发现**：在内存 DuckDB 加载 `ch03_minimal_fanout_sample` 两张表——两条等价反连接实执行均返回 `[(SL-2, 3000)]`，默认 $\varepsilon = 10^{-6}$ 下判为 `EQUIVALENT`；而预聚合净额（`10000`）与直接 `LEFT JOIN` 扇出净额（`20000`）在 $\varepsilon = 10^{-6}$ 下被抓住并判为 `RESULT_SET_DIVERGED`（若把 `--epsilon` 放宽到 `10000` 则被吞掉成 `EQUIVALENT`）。
  3. **枚举基数哨兵**：在内存加载 `refund_events_s3_drift`——未注入时仅含 2 行 `settled`，基数 `1`、金额 `2000`；注入 `PARTIAL_REFUNDED` 加入种子第 3 行（`500`）后，`WHERE refund_status = 'settled'` 仍不报错（`execution_error = False`）返回 `2000`，全量为 `2500`（少算 `500`），哨兵发现基数从 `1` 变为 `2`，立即触发 `ENUM_CARDINALITY_CHANGED` 与 `rerun_golden = True`，新口径桶保持 `None` 并挂起 `HUMAN_ADJUDICATION_REQUIRED`；传入未知枚举值则报 `UNKNOWN_ENUM_VALUE` 且不新增行。

### 2.3 边界（哨兵不自动裁决口径，未演示维度与云服务只列名）

- **构造的边界场景**：对比 Ch13 的四维离线评测指标与在线闭环组件，检查本实验实际演示范围。
- **机制的局限**：哨兵只报警集合改变，不会擅自把 `PARTIAL_REFUNDED` 并进 `settled`；`retrieval_binding`、`ast_invariants`、`trajectory_budget` 三个评测维度以及 `dataplex`、`cloud_scheduler`、`looker` 均标注 `demonstrated = False`，不在本地伪造云端连接。

---

## 3. 动手练习（附预期结果）

*(注：无论传入何种 CLI 参数，实验本体始终跑完三段；参数仅控制 `interactive_cli_run`。)*

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 默认空枚举与 $\varepsilon = 10^{-6}$ | `python labs/lab15_eval_drift_sentinel/run_lab15.py --json` | 枚举基数 `1`、`NO_ENUM_DRIFT`；扇出 `20000` vs 预聚合 `10000` 判 `RESULT_SET_DIVERGED` |
| 练习 2 | 注入枚举 `--inject-enum PARTIAL_REFUNDED` | `python labs/lab15_eval_drift_sentinel/run_lab15.py --inject-enum PARTIAL_REFUNDED --json` | `under_counted_minor = 500`、`reason_code = "ENUM_CARDINALITY_CHANGED"`、`adjudication_reason_code = "HUMAN_ADJUDICATION_REQUIRED"` |
| 练习 3 | 放宽误差 `--epsilon 10000` | `python labs/lab15_eval_drift_sentinel/run_lab15.py --epsilon 10000 --json` | 扇出 `20000` 与预聚合 `10000` 的结果集比较被误判为 `EQUIVALENT` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[G1, D1]` 用 `COUNT(DISTINCT session_id)` 会把轮次数误报为会话数，必须用 `conversation_id -> task_id -> attempt_id` 三级标识区分。
  - `[D1]` 行序无关 + 合理 $\varepsilon$ 的结果集比对能避免等价 SQL 误报并抓出扇出 SQL 虚增；枚举基数哨兵可在 SQL 零报错的静默漂移下第一时间触发回归与人工裁决。
- **本实验不能证明**：
  - 对话导出表为 `[SYNTHETIC]` 合成 5 行，未演示检索绑定、AST 不变量、轨迹预算三个维度，也未连入 Dataplex、Cloud Scheduler、Looker 或真实 BigQuery 导出表（`[U]`）。
