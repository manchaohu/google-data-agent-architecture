# 案例拆解卡：六平面与三条产品路径对照

> **书稿出处**：第 2 章（第 2.1 节、第 2.3 节、表 2-1、表 2-3、表 2-4）  
> **证据等级**：`[D1]`（六平面参考架构与三条实现路径映射） / `[G1]`（CA API `:chat` 契约、DEA A2A、Dataform Remote MCP） / `[G2]`（DAK v1.2.0、MCP 协议） / `[U]`（托管服务内部直连未公开边界）  
> **对应实验**：`LAB-01`、`LAB-08`

---

## 1. 场景

围绕同一个企业核心指标问题——“核对并维护 2026 年 Q3 净销售额（`net_sales_v2`）”——组织内同时存在三类使用诉求：
1. 业务分析师或企业内部经营门户需要高频查询季度净额与环比；
2. 数据工程师需要按迟到退款修复规则改造并上线 Dataform 数仓管道；
3. 研发与平台团队需要在 IDE/命令行中辅助排障，或基于自建后端编排多团队智能体协同。

架构师需要确定这三条产品路径如何落到统一的六平面参考架构上，以及哪些环节不能错用原生能力。

---

## 2. 常见错误做法

- **虚构单一串联流水线**：试图把 BigQuery Conversational Analytics、CA API、Knowledge Catalog、Data Engineering Agent、Dataform、DAK、MCP Toolbox、ADK 与 A2A 九个组件画成“所有请求依次经过全部组件”的单一流水线。
- **混用状态所有者与产品边界**：把 CA API 托管会话当作业务任务状态机；把 IDE 插件 DAK 当作 CA API 服务端内置工具层；把数据库连接器的 `selected tables` 当成安全 ACL；或在未建外层核验的情况下直接把流式结果当正式报送依据。

---

## 3. 后果

1. **断连重发导致重复扫描或重复写入**：把传输连接、会话历史与底层作业执行合并成单一状态枚举，一旦 HTTP 流闪断或 A2A 超时，盲目重发整条请求导致重复计费或非幂等写入。
2. **权限旁路与绕过门禁**：开发者在本地开着高权限 ADC 凭据运行 DAK 宿主，即使 MCP 工具被裁剪，模型仍可按 `SKILL.md` 后备指令调用本地 `bq` / `gcloud` CLI 改写资源。
3. **截断与静默口径偏差**：未在托管分析路径外层补建 `jobs.get` / `jobs.getQueryResults` 分页拉齐与独立对账门禁，超过 3,000,000 字节的 `DataResult` 截断导致榜单或总额错误。

---

## 4. 正确做法与判定准则

先用六平面分离职责与五类权威状态（第 2 章 第 2.1.1–2.1.2 节、表 2-1），再按三条产品路径与八类组件边界精确落位（第 2 章 第 2.3 节、表 2-3）：

### 4.1 同一个净销售额问题在三条产品路径上的落点对照（第 2 章 第 2.3.2–2.3.4 节、表 2-4）

| 参考架构平面 | 路径一：托管分析路径（BigQuery UI / CA API + Knowledge Catalog） | 路径二：工程工作区路径（DEA + Dataform + Remote MCP） | 路径三：开发宿主与自建应用路径（DAK / Skills / MCP Toolbox / ADK / A2A） | 对应书稿依据 |
| :--- | :--- | :--- | :--- | :--- |
| **1. 任务与交互契约** | 企业门户用 `TaskContract` 包装请求，再调用 CA API `:chat` 四种互斥上下文模式之一 | DEA A2A 携带 `GcpResource` 与 `ConversationToken` 锁定工作区；禁止顺延只读会话改表 | IDE/CLI 加载 DAK，或自建 ADK 运行时维护 `TaskContract` 与状态前缀（`temp:`/`user:`/`app:`） | 第 2 章 2.3.2–2.3.4、表 2-4 |
| **2. 语义与上下文供给** | 配置 Agent 指令、表字段描述与 Verified Queries；或应用侧调 `lookupContext`（至多 10 资源）组装 | 读取表结构、最高百万行抽样画像、目录语义及仓库 `SKILL.md` / `GEMINI.md` | `SKILL.md` 三级渐进加载（L1/L2/L3），企业上下文网关分发带哈希版本锁定的发布包 | 第 2 章 2.3.2–2.3.4、表 2-3 |
| **3. 受控执行与工具** | CA API 服务端仅限只读查询（BigQuery 2026-02-11 移除 `schema` 流消息与 Python 选项） | DEA 草拟开发工作区 SQLX（不能自跑全管道）→ Hermetic 隔离编译 → `actAs` 触发工作流 | 参数化查询封装在自建 MCP Toolbox；高频 AST/对账用 ADK 进程内函数；跨信任域走 A2A | 第 2 章 2.3.2–2.3.4、表 2-3 |
| **4. 运行状态与证据** | 应用层拦截流事件中的 `matchedQuery`、`generatedSql`、`bigQueryJob` 并绑定 `attempt_id` | 持久化 `ConversationToken`、Git Commit SHA、24 小时过期的 `CompilationResult` 摘要、动作级 `jobId` | ADK Event Sourcing 持久化会话与四级状态前缀，关联本地 `task_id` 与远端 A2A `Task` / `Artifact` | 第 2 章 2.1.2、2.3.2–2.3.4 |
| **5. 结果核验与放行** | 凭 `bigQueryJob` 调 `jobs.get` 查 `DONE`，用 `pageToken` 拉齐超过 3 MB 的分页，核对水位与基准 | 编译前比对 `canonicalTarget` vs 物理 `target` 写集、百行 mock 单元测试、开发断言与 Git PR | 进程内自动化 L1–L6 核验与工程四重门禁，区分 `EXPLORATORY` / `PRELIMINARY` / `FORMAL` / `RESTATED` | 第 2 章 2.3.2–2.3.4、表 2-4 |
| **6. 横切治理** | 区分控制面与数据面 IAM；严防把 `selected tables` 当安全 ACL；补齐审计账本 | 隔离工作区编辑者、Remote MCP 调用者与生产自定义服务账号；牢记 `Cancel != Rollback` | 收敛本地宿主云凭据与服务账号模拟；防 Shell 后备逃逸；自建连接池与观测关联 | 第 2 章 2.3.4、2.4.2、表 2-3 |

### 4.2 核心产品与组件边界速查（第 2 章 表 2-3）

| 产品或组件 | 对应参考架构平面 | 关键边界与常见误读警示（表 2-3） |
| :--- | :--- | :--- |
| BigQuery Conversational Analytics | 1、2、3 | 2026-06-30 GA；强制只读禁止 DML；共享 Agent 不自动共享他人会话历史 |
| Conversational Analytics API (CA API) | 1、2、3、4 | BQ/Looker 连接器 v1 GA，部分数据库连接器 Preview；BQ 已移除 `schema` 流消息与原生 Python；`selected tables` 绝非安全 ACL |
| Knowledge Catalog | 2、6 | `lookupContext` 至多 10 资源、`context_budget` 为软字符限制；Context set 与自学习增强处于 Preview；与 CA API 托管内部是否直连未公开 `[U]` |
| Data Engineering Agent (DEA) | 1、3（仅计划与草拟） | 2026-04-22 GA；不能自行执行完整数据管道，变更须工程师审阅后运行或调度 |
| Dataform & Dataform Remote MCP | 3、4、5 | Unit Tests（2026-09-17 GA）、Remote MCP（2026-09-21 GA）；DEA A2A 与 Remote MCP 入口独立；Cancel 不回滚已完成物理作业 |
| Data Agent Kit (DAK) | 1（宿主侧）、2、3 | 2026-09-30 GA（v1.2.0）；是开发宿主侧扩展包，绝不是 CA API 服务端内部调度层 |
| MCP Toolbox for Databases | 3、6 | 开源/企业自部署工具网关；不同于托管远程 MCP，企业自担部署、高可用与连接池运维 |
| ADK、A2A 与 EvalBench | 1、4、6（评估） | ADK 本地会话与 CA API 托管会话不同步；EvalBench `executable_sql` 语法分不能替代业务基准对账 |

---

## 5. 关联机制与实验入口

- **关联实验**：
  - [LAB-01：任务状态与断流恢复](../labs/lab01_task_recovery/README.md)（会话/任务/作业状态分离与先 `jobs.get` 对账后决策）
  - [LAB-08：任务契约与澄清路由](../labs/lab08_task_contract_clarification_routing/README.md)（`TaskContract` 锁定与只读/工程/澄清分流）
- **延伸阅读**：[第 2 章 Data Agent 参考架构与 Google 产品实现](../../../book/chapters/ch02.md)
