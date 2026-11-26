# 关键事实核实（2026-11-15）

本文件记录阶段 0 核实过的硬事实：日期、版本、上限、字段名和产品状态。改写时，书中凡涉及这些事实的地方，一律以"核实结果"列为准。

所有 185 个参考来源的 URL 与逐条差异记录在 `sources.tsv`。其中 180 个已找到官方页面，4 个是内部研究报告（DA-0xx），1 个是书籍（DDIA）。114 个来源记录了差异，大多是页面改名或迁址，需要修改正文的列在下面。

## 1. 需要修改正文的事实

| # | 书中现状 | 位置 | 核实结果 | 来源 |
| :--- | :--- | :--- | :--- | :--- |
| F01 | BigQuery 移除 schema 流消息、停用 `options.analysis.python.enabled` 的日期写成 2026-03-30 | ch06 6.3.1、参考资料 6 | **2026-02-11**。2026-03-30 的发布说明是新增 AlloyDB、Cloud SQL、Spanner 数据源（Preview） | [CA API release notes](https://docs.cloud.google.com/gemini/data-agents/conversational-analytics-api/release-notes) |
| F02 | "ChatRequest 无公开请求级字节上限字段"，只能靠自管 `jobs.insert` 注入 `maximumBytesBilled` | ch06 表 6-3、6.5 | 2026-06-23 起，Agent 配置可用 **`big_query_max_billed_bytes`** 限制 Agent 发起的 BigQuery 作业计费字节数。书中结论需改为"托管路径有 Agent 级上限，没有请求级上限" | 同上，June 23, 2026 条目 |
| F03 | 托管 CA API 发起的 BigQuery 作业无法按标签归因，必须自管作业注入标签 | ch13 13.1.2 | 2026-03-30 起，CA API 发起的 BigQuery 作业自动带标签 `ca-bq-job: true`，可在 `INFORMATION_SCHEMA.JOBS` 中筛选。但没有 `task_id` 级标签，按任务归因仍需应用侧关联 | 同上，March 30, 2026 条目 |
| F04 | DAK 版本 1.2.0 | ch02 表 2-3、2.3.4、2.5；ch15 表 15-2、15.4 | **1.3.0**（CHANGELOG 2026-11-11，tag 2026-11-13）。新增 Dataform、Composer 远程 MCP 与 `discover-assets`、`curate-context` skills | [data-agent-kit-plugin](https://github.com/GoogleCloudPlatform/data-agent-kit-plugin/blob/main/CHANGELOG.md) |
| F05 | MCP 规范版本写 2025-03-26 | ch11 参考资料 7 | 当前版本 **2026-07-28**（`/specification/latest` 重定向至此）。ch02 的写法正确 | [MCP spec](https://modelcontextprotocol.io/specification/2026-07-28) |
| F06 | A2A 写成 v0.3；方法名 `tasks/send`、`tasks/sendSubscribe`、`message:send`；状态 `input-required` 等 | 书前页 0.1；ch02；ch11 表 11-3、表 11-6、图 11-1/11-2 | A2A 当前为 **v1.0**：方法改名为 `SendMessage`、`SendStreamingMessage`、`GetTask`、`ListTasks`、`CancelTask`；枚举值改为 SCREAMING_SNAKE_CASE。CA API 的 A2A 端点（Preview）仍使用 `message/send`、`message/stream` 路径。正文需区分"协议 v1.0 名称"与"CA API v1beta 端点路径" | [A2A v1.0 变更](https://a2a-protocol.org/latest/whats-new-v1/)；CA API release notes June 23, 2026 |
| F07 | ADK `SequentialAgent`、`ParallelAgent`、`LoopAgent` 作为推荐的确定性编排原语 | ch11 11.1、11.5.1、图 11-1、11.6（共 10 处） | 三者已被标为 **deprecated**，由基于图的 `Workflow` 取代（ADK 2.x，文档迁至 adk.dev）。正文需改为 Workflow 图，并说明旧类仍可用但将移除 | [adk-python multi-agent 参考](https://github.com/google/adk-python/blob/main/.agents/skills/adk-agent-builder/references/multi-agent.md)；adk.dev |
| F08 | `WorkflowConfig.serviceAccount` | ch10 10.3.3；ch12 图 12-1、表 12-3 | 不存在该字段。服务账号位于 **`invocationConfig.serviceAccount`**（WorkflowConfig 与 WorkflowInvocation 都通过 InvocationConfig 指定），其次是 `Repository.serviceAccount`。"四级优先级"需改为三级，并重画图 12-1 | sources.tsv S143、S025 |
| F09 | `InvocationConfig` 含"断言依赖"开关 | ch01 1.4.3；参考资料 | InvocationConfig 没有断言依赖字段。`dependOnDependencyAssertions` 是 SQLX `config` 块中的设置 | sources.tsv S025、S116 |
| F10 | `configuration.query.dryRun` | ch09 9.1.1、参考资料 6 | 字段是 **`configuration.dryRun`** | sources.tsv S103 |
| F11 | MCP Toolbox for Databases 原名 GenAI Toolbox，仓库 `genai-toolbox` | ch11 | 仓库已改名为 **`googleapis/mcp-toolbox`**，旧地址重定向 | sources.tsv S053、S132 |
| F12 | CA API 状态管理"三种模式"引用 `DataAgentReference` | ch02、ch03、ch04、ch05 | 官方页面使用的名称是 **`DataAgentContext`**；第四个字段 `clientManagedResourceContext` 只出现在 `chat` 方法参考中 | sources.tsv S031、S178 |
| F13 | Knowledge Catalog "质量评分卡（Scorecard）" | ch01、ch02、ch04、ch14、书前页 | 官方用语是**质量分数（quality scores）**与数据质量扫描结果，Scorecard 一词只在 Dataform 测试页出现。统一改为"数据质量扫描结果" | sources.tsv S044、S171 |
| F14 | Data Cloud connectors 博客日期 2026-11-05，称"Gemini Enterprise" | ch02 参考资料 28 | 博客日期 **2026-11-06**，页面用语为 "Gemini for business" | sources.tsv S039 |
| F15 | lookupContext 超过 10 个资源"返回 HTTP 400" | ch04 4.3.2 | 官方只说最多 10 个资源，未说明错误码。改为"超过上限的请求会被拒绝" | ch04 分析报告 |
| F16 | lookupContext 的 BASIC / STANDARD 视图"REST 未公开"［U］ | ch04 4.3.2、表 4-3 | 检索页面把 BASIC / STANDARD 描述为可配置的上下文视图，但 REST v1 `options` 仍未列出对应键。保留［U］，措辞改为"文档说明可配置，但 REST 参数未列出" | sources.tsv S078 |
| F17 | 会话日志导出表含 `user_question`、`thumbs_up_down` 等列；`session_id` 作为会话级标识 | ch13 13.1.1、表 13-1 | 官方表结构没有这两列。用户问题在 `USER_MESSAGE_RECEIVED` 事件的 `content.text_summary`；`session_id` 只对应一轮问答，跨轮串联要用 `attributes` 中的 conversation ID；另有 `trace_id`、`span_id` 可做关联（2026-11-15 核实） | [Conversation log schema](https://docs.cloud.google.com/bigquery/docs/conversation-log-schema) |

## 2. 核实无误的事实（书中写法可保留）

| 事实 | 书中写法 | 来源 |
| :--- | :--- | :--- |
| CA API 对 BigQuery 与 Looker GA | 2026-06-23 | CA API release notes |
| `DataResult` 截断上限 | 3,000,000 字节，保留完整行 | Known limitations |
| Looker / 数据库连接器行数上限 | 5,000 行 / 1,000 行 | Known limitations |
| SQL 验证或执行失败的自动改写重试 | 单次请求最多 3 次；权限与认证错误不重试 | Known limitations |
| selected tables 不是安全设置 | 数据库连接器 | Known limitations |
| lookupContext | 最多 10 个资源；`context_budget` 为字符数软目标；`all_schema_fields`；返回 `{"context": "..."}` | Retrieve data context |
| Knowledge Catalog 更名 | 2026-04-10 由 Dataplex Universal Catalog 更名，API、IAM 名称不变 | Knowledge Catalog MCP 参考页 |
| Data Engineering Agent | 抽样画像最多 1,000,000 行；Agent 本身不执行完整管道 | DEA overview |
| Dataform Unit Tests | 2026-09-17 GA；Core 3.0.56+；每个输入最多 100 行 | Dataform release notes、Test data quality |
| Dataform Remote MCP 工作区与 Git 操作 | 2026-09-21 GA | Dataform release notes |
| 工作区编译结果过期 | 24 小时（位于 Configure compilations 页面，不在 REST 资源页） | Configure compilations |
| Knowledge Catalog 增强提案 | 超过 250 项分批顺序审批；删除提案始终需人工批准 | Evaluate and approve enrichment proposals |
| DAK GA | **2026-09-30**（英文博客日期；日文译文为 2026-10-09） | [DAK GA 博客](https://cloud.google.com/blog/topics/developers-practitioners/data-agent-kit-is-now-ga-bring-google-data-cloud-to-any-coding-agent) |
| X1 实验依赖版本 | wrenai 0.17.1、wren-core-py 0.8.2、DuckDB 2.0.0、sqlglot 30.30.0、PyArrow 26.0.1 均存在于 PyPI（wrenai 已于 2026-11-10 发布 0.18.0，书中版本保持不变） | PyPI |

## 3. 书中未提及、改写时应补充的新事实

| 事实 | 建议落点 | 来源 |
| :--- | :--- | :--- |
| CA API 单次查询处理字节上限 500 GB（BigQuery 数据源） | ch07 连接器限制表 | Known limitations |
| CA API 最大输出 8,192 tokens，超出返回 `MAX_TOKENS` | ch07 | Known limitations |
| CA API 配额：chat 请求每项目 30 QPM、每用户 30 QPM；每个 chat 请求计 8 个配额单位 | ch13 成本与容量 | Known limitations |
| BigQuery Graph 连接在 CA API 中 GA（2026-09-30）；GQL 需要 Enterprise 版预留 | ch05 / ch07（与 DAK `bigquery-graph-*` skills 呼应） | CA API release notes |
| CA API Deep Dive 思考模式（Preview，单轮、3–5 分钟） | ch06 规划 | CA API release notes |
| CA API 自身会对 BigQuery 与 Looker 发起澄清（2026-03-30 起），`systemMessage.clarification` 已弃用，改用 `FINAL_RESPONSE` 文本 | ch06 四态路由的 Google 对应物 | CA API release notes |
| `dataAgentContext.credentials` 已弃用，凭据直接放在 ChatRequest 中 | ch12 | CA API release notes |
| CA API 可观测性（Cloud Monitoring、Cloud Trace，2026-09-03） | ch13 | CA API release notes |
| DAK 15 个 MCP 服务器、41 个 skills、hooks | ch02、ch11 | `dak_fact_sheet.md` |
