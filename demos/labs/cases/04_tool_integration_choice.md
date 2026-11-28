# 案例拆解卡：工具集成选型（托管 MCP、自建 Toolbox、进程内函数）

> **书稿出处**：第 11 章 第 11.4.2 节（表 11-3）、第 11.4.3 节  
> **证据等级**：`[G1]`（Google Cloud 托管 MCP 端点、ADK `FunctionTool`、`ToolContext`） / `[G2]`（MCP Streamable HTTP、开源 MCP Toolbox for Databases） / `[D1]`（三类路径工程权衡准则）  
> **对应实验**：`LAB-13`

---

## 1. 场景

企业在落地数据智能体时，需要把三类典型能力接入 Agent 运行时：
- **需求 A**：让研发人员在 IDE（Gemini CLI / Code Assist）中读写 Dataform 工作区、触发隔离编译与查询 BigQuery 标准原语；
- **需求 B**：把跨多部门共享的核心业务指标（覆盖 AlloyDB / Spanner / BigQuery）收敛成固定 SQL 骨架的参数化查询工具，供多语言/多团队 Agent 统一调用；
- **需求 C**：在 ADK 每次模型返回 SQL 或流事件后，在毫秒级内执行高频 SQL AST 静态门禁检查、证据图节点组装或局部格式转换。

架构评审中需要用选择题明确每类需求该选哪种工具集成路径。

---

## 2. 常见错误做法

- **“万物皆远程 MCP”教条**：把每轮都需要执行多次的本地 SQL AST 门禁、内存证据图拼接也拆成跨网络的独立远程 MCP 微服务，凭空引入 HTTPS 往返、序列化与认证开销。
- **把核心业务指标直接挂到宽泛通用工具或硬编码在单个应用函数里**：要么只给通用 `execute_sql` 暴露裸表，要么把不同部门共用的跨库黄金 SQL 写死在单个微服务的进程内函数里，导致连接池分散、多团队重复实现口径。

---

## 3. 后果

1. **高频护栏延迟暴增与状态割裂**：进程内 AST 检查无法直接读写 ADK `ToolContext` 内存对象，跨网调用增加延迟与瞬态失败面，放大重试风暴风险。
2. **多团队口径分叉与凭据散落**：缺少集中的参数化工具网关统一管控连接池与 OAuth2 Token 刷新，各业务团队各自拼装 SQL 导致指标漂移。
3. **无谓的服务器运维负担**：对于官方已托管的 Dataform / BigQuery 标准原语（如 IDE 辅助工程开发），自建封装层不仅增加运维成本，还要手动跟踪上游工具 Schema 变化。

---

## 4. 正确做法与判定准则

### 4.1 工具集成选型选择题与答案解析

- **题目 1**：数据工程师在本地 IDE / Gemini CLI 中快速接入 BigQuery 与 Dataform 标准操作原语，希望零基础设施运维并直接复用云原生 IAM 策略，应选哪一类？
  - A. Google Cloud 官方/托管远程 MCP 端点　B. 企业自建 MCP Toolbox for Databases　C. ADK 进程内原生函数工具
  - **答案与解析：A**（依据第 11 章 表 11-3「托管 Remote MCP」行）。Dataform Remote MCP / BigQuery 官方 MCP 服务提供零基础设施运维与官方维护的工具 Schema，通过跨网络 HTTPS (Streamable HTTP) + IAM 鉴权直接复用云原生策略，最适合 IDE 辅助开发与快速接入标准云服务原语。
- **题目 2**：企业需要统一收口跨 AlloyDB、Spanner 与 BigQuery 的黄金 SQL 业务指标模板，集中管理数据库连接池，并供多语言、多团队的 Agent 跨框架复用，应选哪一类？
  - A. Google Cloud 官方/托管远程 MCP 端点　B. 企业自建 MCP Toolbox for Databases　C. ADK 进程内原生函数工具
  - **答案与解析：B**（依据第 11 章 表 11-3「IDE 扩展 / CLI 插件」行与 11.4.3 节自建网关蓝图）。部署在 Cloud Run / GKE 上的自建 `genai-toolbox` 通过内部 VPC 网络 RPC 提供服务，集中管理数据库连接池与多数据库黄金 SQL 模板，适合企业级标准化业务指标工具库与跨部门受控数据读取网关（代价是企业自担容器与连接池运维）。
- **题目 3**：每次收到模型生成的候选 SQL 后，需要在零网络开销、极低延迟下直接读写 ADK `ToolContext` 完成 SQL AST 门禁校验、Dry Run 包装或分页拉取与证据图节点组装，应选哪一类？
  - A. Google Cloud 官方/托管远程 MCP 端点　B. 企业自建 MCP Toolbox for Databases　C. ADK 进程内原生函数工具
  - **答案与解析：C**（依据第 11 章 表 11-1「工具连接形态」维度）。ADK 进程内原生函数工具（`In-Process FunctionTool`）零网络开销、极低延迟且可直接操作内存中的结构化对象与流式状态机，是高频确定性护栏算子的首选。

### 4.2 三种工具集成路径的工程权衡矩阵（第 11 章 表 11-1 工具连接形态、表 11-3 可移植性分层；三路径权衡为 `[D1]` 归纳）

| 集成路径 | 典型代表 | 网络跳数与协议开销 | 治理与复用优势 | 推荐适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **1. Google Cloud 官方/托管远程 MCP 端点** | Dataform Remote MCP、BigQuery 官方 MCP 服务 | 跨网络 HTTPS (Streamable HTTP) + IAM 鉴权 | 零基础设施运维，直接复用云原生 IAM 策略与官方维护的工具 Schema | IDE 辅助数据工程开发（Gemini CLI / Code Assist）、快速接入标准云服务原语 |
| **2. 企业自建 MCP Toolbox for Databases 服务** | 部署在 Cloud Run / GKE 上的 `genai-toolbox` 容器集群 | 内部 VPC 网络 RPC，集中管理数据库连接池 | 统一收口多数据库（AlloyDB/Spanner/BQ）黄金 SQL 模板，供多语言/多团队 Agent 跨框架复用 | 企业级标准化业务指标工具库、跨部门共享的受控数据读取网关 |
| **3. ADK 进程内原生函数工具（`In-Process FunctionTool`）** | Python/Java 编写的 AST 校验器、Dry Run 包装器、分页拉取器 | 零网络开销（同进程函数调用），可直接读写 ADK `ToolContext` | 极低延迟，可直接操作内存中的结构化对象与流式状态机 | 高频确定性护栏算子（如 SQL AST 门禁、证据图节点组装、局部格式转换） |

---

## 5. 关联机制与实验入口

- **关联实验**：[LAB-13：工具粒度、渐进披露与协作边界](../labs/lab13_tool_granularity_collaboration/README.md)（通用 `execute_sql` 与参数化受控业务工具对比、进程边界与协议示意）
- **延伸阅读**：[第 11 章 MCP、Skills、ADK 与 A2A](../../../book/chapters/ch11.md)
