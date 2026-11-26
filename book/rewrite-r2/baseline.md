# R2 统一基线

> 状态：已确认（2026-11-15）。作者确认了 README 第 6 节决策 1–3；其余事项按建议执行。
> 本文件是 R2 全书术语、枚举、字段和算例数字的唯一来源。改写时与本文件冲突的写法，一律按本文件修改。
> 标注"派生"的条目是我依据已确认原则做的具体化。如有异议，修改本文件即可，各章随之调整。

## 1. 六平面

| 编号 | 中文名 | 英文名 | 简称 |
| :--- | :--- | :--- | :--- |
| 1 | 任务与交互契约层 | Task & Interaction Plane | 第 1 平面 |
| 2 | 语义与上下文供给层 | Context Supply Plane | 第 2 平面 |
| 3 | 受控执行与工具层 | Execution & Tooling Plane | 第 3 平面 |
| 4 | 运行状态与证据层 | Runtime State & Evidence Plane | 第 4 平面 |
| 5 | 结果核验与交付放行层 | Verification & Acceptance Plane | 第 5 平面 |
| 6 | 横切治理层 | Cross-Cutting Governance Plane | 第 6 平面 |

正文首次出现写全称，之后写"第 N 平面"或中文名。不再使用"运行状态与恢复平面""结果核验与证据平面""横切控制面与治理层"等变体。

## 2. L1–L6 核验层

| 层 | 名称 | 检查内容 | 不通过时的去向 |
| :--- | :--- | :--- | :--- |
| L1 | 执行完整性 | 流正常闭合，没有尾部错误；作业 `DONE` 且无 `errorResult` | 流异常：转第 8 章对账恢复；作业失败：按根因分流 |
| L2 | 契约一致性 | 引用的表属于契约范围；时间窗口与必选谓词完整；实际执行的 SQL 与候选 SQL 语义一致 | 阻断（`FAILED_SEMANTICS`） |
| L3 | 关系代数安全 | 1:N 关联已预聚合；可加性与比率聚合顺序正确；精度与计价单位正确 | 阻断（`FAILED_SEMANTICS`） |
| L4 | 结果完整性 | 结果无截断（分页拉齐，或已确认聚合下推）；维度并集覆盖 | 无法补齐时降级为 `EXPLORATORY` |
| L5 | 数据就绪 | 依赖表水位越过期末，回记窗口关闭（五态就绪门禁，见第 7 节） | 正式任务等待；预览任务降级为 `PRELIMINARY` |
| L6 | 对账与表述 | 分项加总守恒；与独立基准一致（整数分严格相等）；文本中的数字零漂移；算术贡献与因果推断分离 | 对账失败：阻断转人工；越界因果：剥离后放行 |

"L"加数字只用于以上六层。其他分层的改名规则：

| 原写法 | 位置 | 改为 |
| :--- | :--- | :--- |
| 五层计算契约 L1–L5 | ch05 | 用名称：术语层、度量层、粒度层、时间层、模板层 |
| 工程证据四层 L1–L4 | ch10 表 10-3 | 用名称：源码、编译、运行、动作回执 |
| 工程质量四层 L1–L4 | ch10 表 10-5 | Q1–Q4 |
| SKILL.md L1/L2/L3 | ch02、ch11 | 一级加载（元数据）、二级加载（正文）、三级加载（资源） |
| 成本分级 L1/L2 | ch13 | Tier 1 / Tier 2 |
| 冲突模式 D1–D4 | ch05 | K1–K4 |
| 订单明细编号 L4 | ch14 等 | 保留数据值，但一律写成代码形式 `line_id = 'L4'` |

## 3. 三轴状态

### 3.1 `TaskLifecycleStage`（任务生命周期）

| 值 | 含义 |
| :--- | :--- |
| `DRAFTING` | 任务草拟，契约尚未冻结 |
| `WAITING_CLARIFICATION` | 等待发起人澄清口径、期间或分析依据 |
| `READY` | 契约已冻结，等待执行 |
| `RUNNING` | 至少一个 Attempt 在执行或对账中 |
| `WAITING_DATA_READINESS` | 结果已算出，等待上游数据就绪 |
| `WAITING_HUMAN_GATE` | 等待人工门禁（计划审查、写集审查、发布审批、恢复决策） |
| `COMPLETED` | 本任务的执行与核验已结束（不代表结果正确，结果见核验轴与发布轴） |
| `REJECTED` | 被拒绝，原因记录在 `reject_reason` |
| `HANDED_OFF` | 转为新任务（例如只读分析转数据工程变更） |

不再使用：`EXECUTING`（改为 `RUNNING`）、`VERIFIED` 作为生命周期值、`PENDING_VERIFICATION`、`REJECTED_BY_AUTH` / `REJECTED_BY_POLICY`（改为 `REJECTED` + `reject_reason`）。

`reject_reason`（派生）：`PERMISSION_DENIED`、`POLICY_BLOCKED`、`NO_SUPPORTING_DATA`、`CANDIDATE_EMPTY`。

### 3.2 `VerificationStatus`（核验状态）

`UNVERIFIED`、`CANDIDATE`、`VERIFIED`、`CONDITIONALLY_VERIFIED`、`FAILED_SEMANTICS`。

证据关联边（EvidenceLink）使用同一组值中的前三个，另加 `SUPERSEDED` 与 `AMBIGUOUS`（派生，仅用于关联边）。

### 3.3 发布轴

| 字段 | 取值 |
| :--- | :--- |
| `release_tier` | `EXPLORATORY`、`PRELIMINARY`、`FORMAL` |
| `lineage_status` | `ACTIVE`、`SUPERSEDED` |
| `revision_reason` | `LATE_DATA_INGESTION`、`METRIC_DEFINITION_UPGRADE`、`DEFECT_CORRECTION` |

- 不再使用 `PRELIMINARY_RELEASED`、`FORMAL_RELEASED`、`PASSED_FORMAL`、`PASSED_PRELIMINARY`、`EXPLORATORY_PREVIEW`、`PRODUCTION_COMMITTED`、`RESTATED`（作为状态值）、`LATE_REFUND_INGESTION`、`METRIC_UPGRADE`。
- "重述"专指 `revision_reason = METRIC_DEFINITION_UPGRADE` 的修订。迟到数据导致的新版本叫"修订"，不叫"重述"。
- 工程变更的放行（原 `PRODUCTION_COMMITTED`）用 `release_tier = FORMAL` 并在交付物类型上区分（派生）：`deliverable_type` ∈ `ANALYSIS_RESULT`、`ENGINEERING_CHANGE`。

### 3.4 其他枚举（派生）

| 枚举 | 取值 | 定义位置 |
| :--- | :--- | :--- |
| 入口四态路由 | `DIRECT`（直接执行）、`CONVERGE`（默认收敛）、`CLARIFY`（澄清）、`REJECT`（拒绝） | ch06 |
| `analysis_basis` | `ORIGINAL_REPORT`（重现原报）、`RESTATED_CURRENT`（按现行口径重述） | ch06；ch14 引用 |
| 上下文供给异常 | C1–C5（保留原编号） | ch04 |
| 五态就绪 `ReadinessState` | `READY`、`INCOMPLETE`、`UNKNOWN`、`REVIEW_REQUIRED`、`EVIDENCE_MISMATCH` | ch14 |
| 流传输观察 | `OK`、`INTERRUPTED`、`TRAILER_ERROR`、`UNKNOWN` | ch08 |

`analysis_basis` 原有的 `PRELIMINARY_VIEW` 与 `DATA_COMPLETION_REVISION` 删除，分别由 `release_tier = PRELIMINARY` 与 `revision_reason = LATE_DATA_INGESTION` 表达。

## 4. 四层状态对象

| 层 | 对象 | 主键 | 权威持有者 |
| :--- | :--- | :--- | :--- |
| 1 | Session | `session_id`（CA API 托管时对应 `conversation`） | 托管服务或企业会话库 |
| 2 | Task | `(task_id, revision_no)` | 企业应用 |
| 3 | Attempt | `(task_id, revision_no, attempt_id)` | 企业应用 |
| 4 | EngineJob | 引擎句柄：BigQuery `(projectId, location, jobId)`、Dataform `workflowInvocation`、Spark Batch、Dataflow Job | 引擎控制面 |

流传输（HTTP/2、gRPC 流）是观察通道，不算一层状态。第 2 章的"五类状态"改写为这四层加"交付发布记录"（由第 5 平面持有）。

## 5. TaskContract 字段

完整定义只在 ch06 出现一次。其他章只引用字段名。

| 组 | 字段 |
| :--- | :--- |
| 标识 | `task_id`、`revision_no`、`parent_task_id`、`session_id` |
| 类型与等级 | `workload_type`（`ANALYTICAL_REQUEST` / `DATA_ENGINEERING_CHANGE`）、`target_release_tier` |
| 身份 | `initiator`、`acceptor`、`effective_principal` |
| 口径与版本 | `metric_id`、`definition_version`、`release_id`、`analysis_basis`、`domain_scope` |
| 期间与数据 | `report_period`（左闭右开）、`snapshot_watermark`、`unclosed_policy` |
| 范围与动作 | `allowed_tables`、`allowed_actions`、`authorized_write_set`（只读任务为空集） |
| 预算 | `execution_budget`（`max_bytes_billed`、`timeout_ms`、`max_attempts`） |
| 执行与核验 | `attempts[]`、`verification_status`、`open_questions[]` |

不再使用：`allowed_write_targets`（改为 `authorized_write_set`）、`time_window`（改为 `report_period`）、`resource_budget`（改为 `execution_budget`）、`parent_session_id`（改为 `session_id`）。

## 6. 用词

| 概念 | 统一用词 | 不再使用 |
| :--- | :--- | :--- |
| 第 5 平面的自动检查 | 核验 | 校验、检验（"校验"只用于格式与 Schema 检查） |
| 测试与断言 | 验证（如单元测试验证） | — |
| 人的最终确认 | 验收 | — |
| 生成新版本交付物 | 修订 | 订正 |
| 因口径升级而修订 | 重述 | — |
| 原始观察存储 | 观察账本 | 回执账本、预写式观察账本 |
| 观察与关联边构成的图 | 证据图 | 证据图谱、可信证据图谱 |
| 结果重述账本 | RevisionLedger（中文"修订账本"） | 结果重述账本 |
| 指标口径 | 口径（指业务定义）、定义版本（指 `definition_version`） | 指标版本、口径版本混用 |
| 任务契约 | TaskContract（首次写"任务契约（TaskContract）"） | Task Contract |
| Conversational Analytics API | CA API（首次写全称） | Gemini Data Analytics API（仅在说明端点名 `geminidataanalytics.googleapis.com` 时出现） |
| Knowledge Catalog | Knowledge Catalog（首次注明"原 Dataplex Universal Catalog，2026-04-10 更名"） | Dataplex Catalog、Dataplex Universal Catalog（数据质量等仍属 Dataplex 的功能照旧称 Dataplex） |

## 7. 贯穿算例（唯一数字来源）

### 7.1 主算例：2026Q3 相对 Q2 净销售额

| 项 | 值 |
| :--- | :--- |
| Q2 期间 | `[2026-04-01, 2026-07-01)` |
| Q3 期间 | `[2026-07-01, 2026-10-01)` |
| Q2 净销售额（v2） | 27000 分（270 元）：A 90 元，B 180 元，C 0 元 |
| Q3 含税毛额 | 26000 分（260 元） |
| Q3 折后未扣退款（v1，`discounted_sales_v1`） | 25000 分（250 元） |
| Q3 有效退款 | 2000 分（20 元） |
| Q3 净销售额（v2，`net_sales_v2`） | 23000 分（230 元）：A 80 元，B 100 元，C 50 元 |
| 环比差额 | −40 元，−14.81% |
| 分产品贡献 | A −10 元，B −80 元，C +50 元（C 基期为 0，增长率为空，标记 `N/A_ZERO_BASE`） |

### 7.2 250 → 230 的三种成因

| 成因 | 编号 | 固定的变量 | 变化的变量 | 250 元的定性 |
| :--- | :--- | :--- | :--- | :--- |
| 实现缺陷 | DA-006（`DEFECT_CORRECTION`） | 口径 v2、快照 S1 | SQL 或模型漏扣退款 | 算错，阻断 |
| 口径升级 | DA-008（`METRIC_DEFINITION_UPGRADE`） | 快照 S1、实现正确 | 定义 v1 → v2 | v1 下的合法原报 |
| 迟到数据 | DA-009（`LATE_DATA_INGESTION`） | 口径 v2、SQL 正确 | 快照 S0 → S1 | S0 下的初步结果 |

差额一律写"230 − 250 = −20 元"。

### 7.3 迟到数据细节

- S0：2026-10-02 08:00。`line_id = 'L4'`（2026-09-30 成交，折后 12000 分）的两笔退款 800 分与 1200 分尚未入库，回记窗口 `OPEN`。
- S1：2026-10-03 08:00。退款入库，合计 2000 分，回记窗口 `CLOSED`。

### 7.4 其他固定算例

| 算例 | 值 | 定义位置 |
| :--- | :--- | :--- |
| 1:N 扇出小样本（与主算例无关，正文首次出现须注明） | 销售 100 + 30 = 130 元，退款 10 + 20 = 30 元；正确净额 100 元；直接 LEFT JOIN 得 200 元 | ch03 |
| SCRIPT 去重 | 父作业 30（含子作业 10、20），独立作业 5；正确合计 35；不去重得 65 | ch13 |
| 重试放大 | 三层各最多 3 次尝试：3^3 = 27；三层各首发加 3 次重试：4^3 = 64；CA API 单次请求内部最多自动改写重试 3 次 | ch11（放大），ch07（CA API） |

### 7.5 固定标识

| 用途 | 值 |
| :--- | :--- |
| 指标 | `net_sales_v2`、`discounted_sales_v1` |
| 上下文发布包 | `release_id = "finance-ctx-20261108-r2"`（与 labs-r1 一致） |
| 财务领域 Context set | `finance-cs` |
| 主任务 | `task_id = "T_2026Q3_NET_SALES"` |
| BigQuery 作业 | `jobId = "J_901"` |
| 工程变更 | `DE-TASK-202610-08`，编译产物 `cr_99201`（失败）、`cr_99205`（通过），`schemaSuffix = "pr88"` |

## 8. 版本与日期（以事实台账核实结果为准）

| 项 | 书中统一写法 | 来源 |
| :--- | :--- | :--- |
| DAK 版本 | 以事实台账为准（截至 2026-11-15 为 1.3.0） | `ledger/dak_fact_sheet.md` |
| 其他 GA、Preview 日期与版本 | 以 `ledger/key_facts.md` 为准 | 事实台账 |
