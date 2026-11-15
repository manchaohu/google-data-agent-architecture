# 《Google Data Agent 架构解析》

**在概率推理模型与确定性数据工程之间建立契约边界（R1.1 出版总装基线 v1.0）**

---

## 0.1 书名页、版本基线与五级证据标注体例

| 元数据项 | 出版总装基线规格说明 |
| :---- | :---- |
| **专著书名** | 《Google Data Agent 架构解析：在概率推理模型与确定性数据工程之间建立契约边界》 |
| **出版基线版本** | R1.1 出版总装基线 `v1.0`（基于 R1.1 DDIA 工程文风重写版 `v0.2` 五篇成稿合稿与全量配图扩充渲染） |
| **基线冻结日期** | 2026 年 11 月 14 日 |
| **全书篇幅结构** | 书前页（Front Matter）+ 五篇十五章完整正文（Ch01–Ch15）+ 25 张出版级架构图（章内 24 张 \+ 导读 1 张）+ 77 张工程对比表 |
| **技术覆盖域** | Google Cloud BigQuery Conversational Analytics API、Knowledge Catalog（原 Dataplex Catalog）、Context Graph（`lookupContext` / `Context set`）、Verified Queries、Data Engineering Agent、Dataform（Workspace / Hermetic Compilation / WorkflowInvocation）、Agent Skills（`SKILL.md`）、Model Context Protocol（MCP / MCP Toolbox）、Agent Development Kit（ADK）、Agent2Agent（A2A）协议 |
| **云端实测声明** | 本专著所有涉及 Google Cloud 托管接口的行为边界均严格依据官方公开契约与发布说明整理，辅以本地真实语义编译引擎（Wren Engine \+ DuckDB）对照实验与合成数据集验证；**全书编写与审计期间对 Google Cloud 云端服务的在线实际 API 调用次数为 `0`（`google_api_calls = 0`）**。 |

### 全书统一五级证据标注体例

在企业级数据智能体（Data Agent）系统设计中，最危险的工程故障并非模型偶发的语法报错，而是架构师将“厂商营销演示中的理想路径”、“应用编排层必须自行兜底的控制逻辑”与“云端服务尚未公开的内部黑盒机制”混为一谈。为在全书十五章中建立可审计的事实边界，本书对所有核心架构原语、接口契约、实验结论与设计模式强制执行五级证据分类标注：

1. **`［G1］` Google 官方接口与产品契约（Official Product & API Contracts）**：直接源自 Google Cloud 官方公开 REST / RPC 接口定义、IAM 权限矩阵、资源对象 Schema 与产品文档的确定性事实（例如 Conversational Analytics API `:chat` 流消息结构、Knowledge Catalog `lookupContext` 单次 10 资源硬上限、Dataform `CompilationResult` 24 小时过期规则及严格 `iam.serviceAccounts.actAs` 校验机制）。  
2. **`［G2］` 官方发布说明、开源规范与仓库配置（Release Notes & Open Specifications）**：源自 Google Cloud 官方 Release Notes 演进记录、Google 官方开源仓库（如 `gemini-cli`、`data-agent-kit`、`mcp-toolbox`、`adk-python`）及开放协议标准（MCP、Agent Skills、`A2A v0.3` 规范）的受版本控制事实（例如 2026 年 2 月 11 日 BigQuery 连接器移除独立 `schema` 流消息并停用原生 Python 分析的变更记录）。  
3. **`［X1］` 本地真实语义引擎与数据库对照实验（Local Empirical Verification）**：作者团队在隔离实验环境中基于真实语义引擎（Wren Engine MDL 编译器）与关系型分析引擎（DuckDB / SQL AST 校验器）构造的可复现对照实验（涵盖 `DA-003` 至 `DA-012` 专项基准集，如验证“模型编译通过但因 1:N 直接关联导致主表金额从 100 元虚增至 200 元”的 `DA-006` 实证，以及同一期间 `250 元 -> 230 元` 的三类正交成因解耦实验）。  
4. **`［D1］` 作者参考架构与工程控制面设计（Author Reference Architecture & Control Primitives）**：针对云平台原生能力留白（如跨轮次口径漂移、流闪断重试竞态、未关账数据静默混算、历史报表重述追溯），由本书提出的企业应用控制面参考架构、状态机不变量与拦截门禁设计（包括六平面参考架构、显式 `TaskContract`、双层执行证据图、L1–L6 六层递进核验漏斗与只追加 `RevisionLedger`）。  
5. **`［U］` 厂商未公开的内部实现或待云端实测事项（Unverified Internal Mechanics / Pending Cloud Telemetry）**：截至本书基线冻结日（2026-11），Google 官方文档尚未公开披露内部实现细节、或处于 Preview 阶段且依赖特定租户配额与线上流量实测方能定量的黑盒边界（例如托管 Conversational Analytics 服务内部如何自动消费 Knowledge Catalog 元数据的物理拼装权重、不同复杂度任务在云端的真实 P95 延迟分布与账单折扣归因）。凡标注为 `［U］` 的环节，企业架构师在生产落地时必须将其视为不可轻信的黑盒边界，通过自建探针或试点验收门禁予以实测锁定。

---

## 0.2 全书序言：在概率推理模型与确定性数据工程之间建立契约边界

在企业数据平台演进史中，每一次交互范式的跃迁都会引发底层计算契约的重构。过去二十年间，关系型数据仓库、列式MPP计算引擎（如 Google BigQuery）、声明式转换框架（如 Dataform）与受治理语义层共同建立了一套严密的确定性工程体系：只要输入分区快照固定、SQL 转换脚本的抽象语法树（AST）不变、主键唯一性断言（Unique Key Assertion）通过，无论作业在何时由何人触发，计算引擎都必须返回字节级可复现的聚合结果。然而，当企业试图将大语言模型（LLM）引入数据栈以构建数据智能体（Data Agent）时，这一历经数十年沉淀的确定性基石便与概率生成模型的内在运行机制发生了剧烈的系统冲突。

### 1\. 系统冲突：为什么不能将大语言模型直接裸连企业数仓

将具备自然语言理解与代码生成能力的大语言模型直接连接到生产数据仓库（即业界早期普遍尝试的“Text-to-SQL 裸连模式”），在实验室演示中往往能取得令人瞩目的首轮问答效果，但在高合规要求的企业生产环境中却会迅速演变为系统性工程灾难。剖析其深层故障机理，概率推理模型与确定性数据工程之间横亘着四道无法靠提示词工程（Prompt Engineering）弥合的结构性鸿沟：

第一，**自然语言意图的欠定性与物理 Schema 的多义性冲突**。当业务高管或运营分析师提问“本季度净销售额环比下降了多少”时，自然语言提问本身并未携带严密的代数契约。在包含数千张物理表的企业数仓中，同时存在着含税毛额（260 元）、折后未扣退金额（250 元）与扣除已结算退款后的财务确认净额（230 元）；同时存在着按订单创建日切分与按财务结算日切分的时间口径。若缺乏强类型的领域语义绑定与入口澄清状态机，概率模型只会在上下文窗口内随机挑选一张看似名称相近的宽表生成语法合法的 SQL，将严重的口径错配掩盖在流畅的自然语言总结之下。

第二，**关系代数粒度不变量（Grain Invariant）的静默失真**。即使模型选对了底表，当查询涉及订单主表（`orders`）与多笔分批退款明细表（`refunds`）的一对多关联时，未经受控语义层或预聚合子查询约束的直接 `LEFT JOIN` 会瞬间破坏主表的行粒度不变量，导致主表订单金额随退款记录条数发生扇出翻倍（Fan-out Trap）。本地真实语义引擎对照实验（`DA-006`）证实：此类语法完全合法、数据库作业返回 `DONE` 终态且零报错的查询，恰恰是生产环境中最难靠肉眼察觉的“静默算错（Silent Semantic Corruption）”。

第三，**分布式长尾执行状态与流式会话历史的解耦失控**。企业级分析查询与数据管道编译并非毫秒级无状态函数调用，而是横跨网关、流式协议、后台计算槽位（Slots）与分页缓冲区的异步分布式过程。当 HTTP/2 响应流因网络抖动或网关超时（`DEADLINE_EXCEEDED`）中断时，底层 BigQuery 作业可能仍在后台继续扫描数 TB 数据甚至已成功写入目标表；若客户端恢复逻辑仅凭会话流报错便盲目重发请求，不仅会导致计算成本成倍膨胀（在客户端、编排器、工具层三层嵌套重试下最高可达 \$3^3 \= 27\$ 次乃至 \$4^3 \= 64\$ 次尝试风暴），在数据工程变更场景下更会引发非幂等重复写入与生产表状态撕裂。

第四，**时间演进下的双轴漂移与审计追溯断裂**。企业数据系统处于持续运动之中：一方面，业务委员会会将净销售额指标从 `v1`（未扣退款）正式升级为 `v2`（扣减已结算退款）；另一方面，跨期发生的迟到退款数据（Late-Arriving Data）会在财报初版发布后补入数仓快照（从 `S0` 演进至 `S1`）。这两类变化都会令同一季度净销售额从 `250 元` 变为 `230 元`（差额 `-20 元`）。如果系统直接覆写历史记录或混用未完整升级的“半更新状态（Half-Updated State）”，企业将彻底丧失区分“代码漏扣退款缺陷（`DA-006`）”、“合法口径版本升级（`DA-008`）”与“迟到数据补数重述（`DA-009`）”的审计定责能力。

### 2\. 架构原语：以六平面参考架构与确定性门禁驯服概率推理

本书的核心工程立场十分明确：**企业级 Data Agent 绝不是一个取代数据仓库、语义层或调度工作流的“全能大模型黑盒”，而是一套将概率推理严格关进确定性契约笼子里的分布式控制系统**。概率模型的价值在于处理开放入口的语义映射、多步查询规划草拟与工程代码补丁生成；而业务口径的合法性、关系代数的粒度安全、访问权限的硬隔离、作业终态的完整性以及交付结论的正式放行，必须 100% 交由确定性系统原语（Deterministic System Primitives）接管与裁决。

围绕这一架构原则，本书从企业数据平台最核心的两类业务负载——**只读分析请求（Analytical Request）与数据工程变更（Data Engineering Change）**——的交付责任边界出发，提炼并贯穿了**六平面参考架构（Six-Plane Reference Architecture）**：

- **第 1 平面（任务与交互契约层）**：拒绝将自然语言多轮聊天记录直接等同于执行指令。通过入口四态路由裁决机与结构化任务契约（`TaskContract`），在发起任何物理计算前显式冻结目标指标版本、时间开闭区间、允许动作集与分析基准（`analysis_basis`），并在从只读分析转向工程改表时强制阻断原会话顺延、拆单新建独立工程任务。  
- **第 2 平面（语义与上下文供给层）**：依托 Google Knowledge Catalog 的 `Entry`、`AspectType`、`EntryLink` 与 `Context set` 领域覆盖层组织企业数据知识，结合 `lookupContext` 动态供给与 `Verified Queries` 固化计算骨架；通过应用侧完备性门禁（`C1–C5`）与不可变语义发布包（`SemanticReleaseManifest` 的 `normalized_sha256` 校验）彻底阻断半更新配置与跨版本缓存串味。  
- **第 3 平面（受控执行与工具层）**：在分析轨道上实施“数据库 SQL 基础聚合（严守主表粒度不变量）+ 应用侧受控确定性 Python 派生算子（计算环比差额、增长率与零基数 `N/A`）”的两段式分工；在工程变更轨道上依托 Data Engineering Agent、Dataform 开发工作区（`Workspace`）与无网络隔离编译（Hermetic Compilation）生成可审查的 `CompilationResult` 动作图，并通过 MCP、Agent Skills（`SKILL.md` L1/L2/L3 渐进披露）、ADK 与 A2A 协议实现跨信任域的受控协作。  
- **第 4 平面（运行状态与证据层）**：将会话历史（`Session`）、业务任务（`Task`）、单次执行尝试（`Attempt`）与底层引擎句柄（`BigQuery Job` / `WorkflowInvocation`）纵向解耦为四层独立状态对象，构建“只追加不可变原始观察账本 \+ 带依据关联边”的双层执行证据图，并执行“先凭句柄向控制面对账、确认终态后再决策重试或恢复”的幂等恢复状态机。  
- **第 5 平面（结果核验与交付放行层）**：在技术作业到达 `DONE` 终态后，强制串联 **L1（传输闭合）-\> L2（引擎终态与 AST 粒度对齐）-\> L3（`jobs.getQueryResults` 分页无截断补齐）-\> L4（分区就绪水位门禁）-\> L5（独立黄金基准与算术守恒对账）-\> L6（算术贡献拆解与外部因果推断剥离）** 六层递进核验漏斗，并将跨期口径升级与迟到数据补数纳入只追加的结果重述账本（`RevisionLedger`）。  
- **第 6 平面（横切控制面、身份与可观测性治理层）**：破除将 `datasourceReferences`（Selected Tables）当作安全 ACL 的致命误区，将安全边界下推至 BigQuery 行级安全（RLS）、列级策略标签（CLS）、动态脱敏（DDM）与 Dataform 严格 `iam.serviceAccounts.actAs` 权限校验；同时以全局 `(task_id, attempt_id)` 缝合四面遥测日志，严格剔除 `SCRIPT` 多语句父作业汇总行以防双倍计费（`10 + 20 + 5 = 35`），建立三栏式 FinOps 成本归因账本。

### 3\. 工程权衡与全书推演主线

任何架构保障都伴随着明确的工程代价。全书十五章在阐述每一项控制原语时，始终遵循《Designing Data-Intensive Applications》（DDIA）与 Google SRE 的工程权衡方法论：**不提供脱离场景的“银弹”结论，而是量化呈现托管直连、开发宿主增强与企业自建受控编排在不同风险等级下的延迟、研发维护投入与合规保障边界**。为了使全书五个篇章形成严密的数学与逻辑闭环，本书设计了一组贯穿第 1 章至第 15 章的统一基准算例——包括完整季度净销售额环比基准（`2026Q2 270 元 -> 2026Q3 230 元`，差额 `-40 元`，环比 `-14.81%`，分产品贡献 `A: -10 元、B: -80 元、C: +50 元且环比标 N/A`）、同一期间 `250 元 -> 230 元（-20 元）` 的三类正交成因解耦（`DA-006 / DA-008 / DA-009`）以及多语句脚本作业去重算例（`10 + 20 + 5 = 35`）。读者可以跟随同一条业务请求与工程变更工单，亲历其从意图进入、目录寻址、模板绑定、流式执行、断流恢复、六层核验、Dataform 编译发布、安全拦截、成本核算直至跨期重述与试点验收的完整工程生命周期。

---

## 0.3 读者导读与按角色阅读路径（Reader's Guide）

本书面向企业数据与 AI 生产体系中的四类核心工程与治理角色编写。尽管第 1 章与第 2 章确立的双轨契约及六平面参考架构是所有读者的共同基线，不同职责的读者可根据自身负责的系统边界，按图 0-1 所示的分层阅读路径与表 0-1 的重点章节索引高效切入：

**图 0-1｜四类核心读者角色的分层阅读路径与全书五篇十五章导航图**

![图 0-1：四类核心读者角色的分层阅读路径与全书五篇十五章导航图](figures/fig_00_01.svg)

> **视觉资产与高清图库直达**：[300 DPI 高清 PNG（2600×739 px，`fig_00_01.png`）](https://drive.google.com/file/d/1ejEQcmH4GYEzOH9vCnxlR_H3EWWcGWM6/view?usp=drivesdk) ｜ [出版级矢量 SVG（`fig_00_01.svg`）](https://drive.google.com/file/d/1Y_HygLj3aDsCclSrQT5rYr5ZRkIhOXVM/view?usp=drivesdk) ｜ [Mermaid 源码（`fig_00_01.mmd`）](https://docs.google.com/document/d/1Tgue-SvMHSP8ukYGlsMX5qDJOAXtbw7A1rmzVg5GvpA/edit?usp=drivesdk)

```
%%{init: {'theme': 'base', 'themeVariables': {'background': '#FFFFFF', 'primaryColor': '#EFF6FF', 'primaryTextColor': '#0F172A', 'primaryBorderColor': '#1E3A8A', 'secondaryColor': '#FEF3C7', 'secondaryTextColor': '#78350F', 'secondaryBorderColor': '#D97706', 'tertiaryColor': '#F8FAFC', 'tertiaryTextColor': '#1E293B', 'tertiaryBorderColor': '#94A3B8', 'lineColor': '#334155', 'fontFamily': 'Noto Sans CJK SC, sans-serif', 'fontSize': '13px'}, 'flowchart': {'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, 'rankSpacing': 52}, 'sequence': {'actorMargin': 60, 'messageMargin': 38, 'boxMargin': 12}}}%%
flowchart LR
  subgraph Roles["四类核心读者角色 (Reader Personas)"]
    R_ARCH["① 企业数据架构师与 AI 平台负责人<br/>关注：六平面边界 / 选型矩阵 / 演进门禁"]
    R_DATA["② 数据平台与数仓工程团队 (Dataform / BigQuery)<br/>关注：语义层 / 隔离编译 / 作业去重 / 重述账本"]
    R_GOV["③ 数据治理、合规与安全负责人<br/>关注：目录契约 / actAs 鉴权 / RLS·CLS / 六层核验"]
    R_DEV["④ 企业 AI 应用研发工程师 (ADK / MCP / A2A)<br/>关注：任务契约 / 流式解码 / 断流恢复 / 多代理协同"]
  end

  subgraph P1_2["基础与语义供给篇 (第一、二篇)"]
    C01_02["第1–2章：双轨交付边界与六平面参考架构<br/>(全员必读基线：TaskContract / 五类状态不变量)"]
    C03_04["第3–4章：Knowledge Catalog 与 Context Graph<br/>(Entry·Aspect·Context set / lookupContext 10资源上限)"]
    C05["第5章：指标契约、语义模型与 Verified Queries<br/>(五层映射 / 发布包哈希门禁 / 五元组缓存 K_cache)"]
  end

  subgraph P3["运行时与证据核验篇 (第三篇)"]
    C06_07["第6–7章：任务规划、SQL/Python 与流式执行证据图<br/>(analysis_basis / jobs.get 回查 / pageToken 分页补齐)"]
    C08_09["第8–9章：四层状态恢复与 L1–L6 六层递进核验<br/>(流闪断幂等恢复 / 算术贡献 vs 因果推断剥离)"]
  end

  subgraph P4_5["工程生产、安全治理与演进落地篇 (第四、五篇)"]
    C10["第10章：Data Engineering Agent 与 Dataform<br/>(Hermetic 编译 / 24h 过期 / 断言阻断 / 三分治恢复)"]
    C11["第11章：MCP、Skills、ADK 与 A2A 跨组件协作<br/>(五层所有权 / L1–L3 渐进披露 / 3^3=27 重试护栏)"]
    C12_13["第12–13章：身份安全、可观测性与 FinOps 成本归因<br/>(严格 actAs / 防间接注入 / SCRIPT 防重账 10+20+5=35)"]
    C14_15["第14–15章：语义演化、结果重述账本与企业分阶段落地<br/>(250->230 三因正交解耦 / Adopt vs Build / T01–T15 门禁)"]
  end

  R_ARCH --> C01_02
  R_DATA --> C01_02
  R_GOV --> C01_02
  R_DEV --> C01_02

  C01_02 --> C03_04 --> C05
  C01_02 --> C06_07 --> C08_09

  R_ARCH --> C14_15
  R_DATA --> C05 --> C10 --> C14_15
  R_GOV --> C03_04 --> C08_09 --> C12_13 --> C14_15
  R_DEV --> C06_07 --> C11 --> C12_13
```

*图 0-1 四类核心读者角色的分层阅读路径与全书五篇十五章导航图（作者参考设计［D1］）。实线表示各角色主修必读链路，虚线表示跨领域按需查阅路径。*

**表 0-1：四类核心读者角色的主修章节、选读路径与核心验收交付物索引表**

| 核心读者角色 | 面临的首要生产痛点与架构诉求 | 必读主修章节（Core Track） | 按需深读章节（Deep-Dive Track） | 读毕可直接落地的工程契约与验收清单 |
| :---- | :---- | :---- | :---- | :---- |
| **① 企业数据架构师与 AI 平台负责人** | 如何在采购 Google Cloud 托管 Data Agent 的同时划清企业自建责任边界？如何防止试点项目沦为无法上线的演示玩具？ | 第 1 章、第 2 章、第 6 章、第 9 章、第 14 章、第 15 章 | 第 4 章（4.2/4.6）、第 8 章（8.5）、第 10 章（10.1/10.5）、第 11 章（11.1/11.5） | 六平面参考架构（表 2-1/图 2-1）、Adopt vs. Build 全景边界表（表 15-1/图 15-1）、T01–T15 试点准入与退出门禁（表 15-3/表 15-4） |
| **② 数据平台与数仓工程团队（Dataform / BigQuery）** | 如何防止自然语言查询破坏 1:N 关联粒度？如何让 Agent 安全编写 `.sqlx` 而不污染生产表？如何应对迟到退款补数与口径升级？ | 第 1 章、第 3 章、第 5 章、第 10 章、第 13 章（13.4）、第 14 章 | 第 2 章（2.3.3）、第 4 章（4.3）、第 7 章（7.2/7.4）、第 8 章（8.4.2） | 五层指标契约与防半更新发布包（表 5-1/表 5-5/图 5-1）、Dataform 隔离编译与 WAP 发布（图 10-1/图 10-2）、SCRIPT 防重账 SQL（表 13-4）、重述账本（表 14-4） |
| **③ 数据治理、合规与安全负责人** | 如何管理跨部门同名指标冲突？为何 `selected tables` 挡不住越权访问？如何防范数据库脏文本引发的间接提示词注入？ | 第 1 章、第 3 章、第 5 章（5.5）、第 9 章、第 12 章、第 14 章、第 15 章 | 第 2 章（2.4.2）、第 4 章（4.4/4.5）、第 8 章（8.2.2）、第 13 章（13.1/13.3） | Context set 覆盖层与完备性门禁（图 3-2/表 4-4）、L1–L6 六层核验漏斗（图 9-1/表 9-4）、严格 `actAs` 裁决链与防注入网关（图 12-1/图 12-2/表 12-5/表 12-6） |
| **④ 企业 AI 应用研发工程师（ADK / MCP / A2A）** | 如何解码 `:chat` 流消息并补齐 3 MB 截断分页？HTTP/2 流闪断后如何幂等恢复？如何用 ADK、Skills、MCP 与 A2A 编排多 Agent？ | 第 2 章、第 4 章（4.3）、第 6 章、第 7 章、第 8 章、第 11 章、第 13 章 | 第 1 章（1.5）、第 5 章（5.3/5.4）、第 9 章（9.2/9.3）、第 12 章（12.2/12.4） | `TaskContract` 与状态跃迁机（表 6-2/图 6-1）、流式证据链与分页补齐（图 7-1/表 7-4）、断流先对账后恢复时序（图 8-1/表 8-3）、五层协作拓扑与重试上限护栏（图 11-1/图 11-2） |

---

## 0.4 全书总目录（Master Table of Contents）

- **书前页（Front Matter）**  
  - 0.1 书名页、版本基线与五级证据标注体例  
  - 0.2 全书序言：在概率推理模型与确定性数据工程之间建立契约边界  
  - 0.3 读者导读与按角色阅读路径（Reader's Guide）  
  - 0.4 全书总目录（Master Table of Contents）  
  - 0.5 全书图表总索引（List of Figures & Tables）  
- **第一篇 Data Agent 的业务内涵、参考架构与 Google 实现**  
  - **第 1 章 Data Agent 的业务任务与交付边界**  
    - 1.1 企业数据工作的两类核心任务与平台边界  
      - 1.1.1 稳定问题通过显式建模固化，开放工作需要在已有资产之间完成选择  
      - 1.1.2 分析请求与数据工程变更的业务要素对照  
    - 1.2 四个业务维度决定 Agent 的责任上界  
      - 1.2.1 歧义度：来自业务对象、分析目的与隐含工程假设  
      - 1.2.2 变化频率：影响固定路径与动态组合的维护取舍  
      - 1.2.3 可核验性：独立证据的强度决定可开放的选择空间  
      - 1.2.4 副作用：按状态变更的破坏性与可逆性分级授权  
      - 1.2.5 两种实质不同的责任分配方案比较与四维裁决矩阵  
    - 1.3 分析请求的任务边界：从自然语言提问到可核验的业务结论  
      - 1.3.1 分析请求的发起、触发与业务口径契约  
      - 1.3.2 输入资产、就绪水位与只读授权边界  
      - 1.3.3 什么构成有证据且可核验的业务结论  
    - 1.4 数据工程变更的任务边界：从变更意图到受控生产交付  
      - 1.4.1 工程变更的发起、触发与计划审查（Plan Review）  
      - 1.4.2 工作区变更、隔离编译与动作图审查（Code & Compilation Review）  
      - 1.4.3 批准、有效执行身份与生产运行的责任归属  
      - 1.4.4 动作级验证、部分失败与四层恢复责任  
    - 1.5 从业务交付要求推导任务契约与人工裁决门禁  
      - 1.5.1 将自然语言请求转化为显式任务契约（Task Contract）  
      - 1.5.2 执行完成、结果正确与业务采用的三层分离  
      - 1.5.3 按任务用途和风险触发的人工裁决门禁  
    - 1.6 企业采用与演进：从受控试点到生产化契约维护  
      - 1.6.1 首个切入点的准入条件  
      - 1.6.2 覆盖失败分母与人工投入的评价口径  
      - 1.6.3 授权阶梯演进与契约维护分工  
    - 1.7 短例证｜季度净销售额环比分析与退款管道变更的责任交接  
  - **第 2 章 Data Agent 参考架构与 Google 产品实现**  
    - 2.1 从业务交付要求推导全书共用的参考架构  
      - 2.1.1 为什么需要显式的六大架构平面  
  - **第 1 章 的工程分析表明，无论是面向高并发门户的只读分析，还是面向核心数仓的数据工程变更，生产级 Data Agent 都绝不能简化为“自然语言输入 → 大模型单步生成 SQL → 数据库直接返回结果”的无状态黑箱。为了在分布式环境中同时兑现 口径版本可绑定、执行权限可收敛、异步过程可回查、产出结果可独立核验、中途失败可定点恢复 五项系统不变量，参考架构将系统解耦为 五个纵向运行平面 与 一个横切治理平面 ［D1］：**  
    - 2.1.2 核心状态与对象不变量：为什么会话、任务、执行与业务状态不可合并  
    - 2.1.3 失败分流与责任交接机制  
    - 2.2 沿两类核心业务工作走通参考架构  
      - 2.2.1 分析请求走通参考架构：从意图澄清到带证据交付  
      - 2.2.2 数据工程变更走通参考架构：从计划生成到动作级恢复  
      - 2.2.3 两类工作在参考架构上的共性机制与关键分叉  
    - 2.3 Google 产品谱系与三条实现路径的架构映射  
      - 2.3.1 产品对象边界：拆解独立能力，拒绝虚构单一物理流水线  
      - 2.3.2 路径一：托管分析路径（BigQuery 对话界面与 Conversational Analytics API）  
      - 2.3.3 路径二：工程工作区路径（Data Engineering Agent 与 Dataform 生命周期）  
      - 2.3.4 路径三：开发宿主与自建应用路径（Data Agent Kit、Skills、MCP、Toolbox、ADK 与 A2A）  
    - 2.4 架构选型取舍与企业适配层设计  
      - 2.4.1 三种典型落地架构形态的深度比较  
      - 2.4.2 横切治理平面的落地：权限裁决链与四类观测记录面对齐  
      - 2.4.3 面向后续各篇的统一对象与状态术语基线  
      - 2.4.4 跨版本演进与企业适配层的契约隔离设计  
    - 2.5 短例证｜同一净销售额与退款问题在三条产品路径下的架构落点  
- **第二篇 企业数据上下文**  
  - **第 3 章 Knowledge Catalog 与数据知识组织**  
    - 3.1 知识组织在参考架构中的供给职责与四维独立变化  
      - 3.1.1 为什么业务任务契约不能直接映射到物理表结构  
      - 3.1.2 协调四种独立变化的工程约束  
    - 3.2 资源模型将身份、类型结构与元数据实例分离  
      - 3.2.1 Entry 构成跨平面资源引用的基本寻址单位  
      - 3.2.2 AspectType 定义强类型模板，Aspect 保存可核查实例  
      - 3.2.3 EntryType 建立最低结构完备性要求  
    - 3.3 元数据附着路径与 PATCH 写集及并发控制边界  
      - 3.3.1 附着路径将表级元数据与列级元数据精确隔离  
      - 3.3.2 PATCH 的字段掩码与 Aspect 选择器共同定义最小写集  
      - 3.3.3 范围删除的所有权约束与单对象并发边界  
    - 3.4 关系模型（EntryLink）：方向、基数不变量与专项指南勘误  
      - 3.4.1 EntryLink 的端点契约与四类关系语义  
      - 3.4.2 关系存在不等于聚合安全：一对多关联的基数不变量  
      - 3.4.3 EntryLink 的系统 Aspect 限制与 schema-join 专项指南勘误  
    - 3.5 领域覆盖层（Context set）：隔离共享资产与多领域业务解释  
      - 3.5.1 为什么需要基于覆盖层（Overlay）的领域容器  
      - 3.5.2 领域范围绑定、维护复杂度与身份校验  
    - 3.6 知识增强提案、分批审批边界与应用侧发布清单  
      - 3.6.1 自学习知识增强的沙箱隔离与可观察审批边界  
      - 3.6.2 应用侧发布清单固定知识组合（历史复算条件见第14章）  
    - 3.7 权限分离、依赖失效传播与架构选型取舍  
      - 3.7.1 目录访问权限与底层数据执行权限的双重边界  
      - 3.7.2 面向知识依赖图的细粒度失效传播  
      - 3.7.3 四种数据知识组织方案的架构选型取舍  
    - 3.8 短例证｜净销售额与退款资产在目录与领域覆盖层中的组织  
  - **第 4 章 Context Graph 与动态上下文供给**  
  - **第 3 章 剖析了企业如何依托 Google Knowledge Catalog 的 Entry 、 Aspect 、 EntryLink 与 Context set 资源元模型，将离散的数仓知识沉淀为可寻址、可并发更新、可按域隔离的静态与半静态语义资产。然而，在分布式系统工程中，“元数据已被完备地持久化在目录存储中”绝不意味着“当线上用户发起一次实时分析提问或工程师提交一项管道变更时，智能体运行时就能在延迟与窗口预算内自动获取恰当的知识子集”。在六平面参考架构中， 语义与上下文供给层（Context Supply Plane，第 2 平面） 除了承担静态建模职责外，更关键的运行期职责是解决四个动态调度问题：针对第 1 平面传入的当前任务契约（ Task Contract ），执行规划器究竟需要哪一个最小完备的知识子集？该子集应当通过哪一条检索与组装路径获取？当服务端返回的上下文文本因软字符预算（ context\_budget ）收缩、推断关联（Inferred Joins）未审定或 IAM 权限裁剪而发生残缺时，供给层门禁如何拦截其向第 3 平面的错误扩散？拦截或失败后又应将状态机路由至哪一个接手主体［D1］？**  
    - 4.1 为什么仅靠物理 Schema 或静态全集无法支撑业务任务  
      - 4.1.1 裸 Schema 推理与全量静态注入的双向困境  
      - 4.1.2 Context Graph 的供给目标与证据边界  
    - 4.2 两条上下文供给路径：动态发现后读取与预绑定领域覆盖  
      - 4.2.1 路径 A：先动态发现候选资源，再调用 lookupContext 组装  
      - 4.2.2 路径 B：预绑定领域 Context set 与四阶渐进式供给  
      - 4.2.3 两条供给路径的工程取舍比较  
    - 4.3 lookupContext REST v1 接口契约与四个关键工程边界  
      - 4.3.1 请求与响应的公开结构  
      - 4.3.2 决定系统稳定性的四个接口边界与文档勘误  
    - 4.4 调用身份、权限过滤与跨平面安全边界  
      - 4.4.1 两种调用身份传递模式及其安全代价  
      - 4.4.2 知识可见性不等于数据可执行性  
    - 4.5 关联约束、软预算截断与上下文完备性门禁  
      - 4.5.1 五类典型上下文供给异常及其拦截策略  
      - 4.5.2 完备性门禁的工程落地方式  
    - 4.6 架构选型取舍：三种上下文供给实现模式比较  
    - 4.7 短例证｜季度净销售额分析与退款管道任务的上下文供给对照  
  - **第 5 章 指标、语义模型与 Verified Queries**  
    - 5.1 从自然语言术语到可执行计算定义的五层映射  
      - 5.1.1 为什么业务词汇表不等于可执行指标  
      - 5.1.2 先划分三类根因：信息缺失、定义冲突与模板错套  
    - 5.2 语义计算载体：受治理视图、逻辑语义模型与内联语义的边界  
      - 5.2.1 三种语义载体的运行机制与真实引擎验证  
      - 5.2.2 三种语义载体的工程选型取舍  
    - 5.3 已验证查询模板：Catalog Query Template 与 CA API Verified Queries 契约对照  
      - 5.3.1 两套公开查询模板契约的结构解析  
      - 5.3.2 跨产品模板互通与内部匹配机制的证据边界（U）  
    - 5.4 动态生成、模板复用与模板拒用的边界机制  
      - 5.4.1 参数契约与为什么不能构建“无约束万能模板”  
      - 5.4.2 模板适用域与必须拒用或适配模板的边界  
      - 5.4.3 历史查询召回为什么不能直接等同于 Verified Queries  
    - 5.5 定义冲突、版本演进与模板过期的治理门禁  
      - 5.5.1 发布前与运行期的两阶段冲突消解  
      - 5.5.2 指标版本演进中的“半更新陷阱”与一致性绑定（DA-008 实证）  
    - 5.6 短例证｜毛额、折后额与净销售额在三组语义配置下的对照检验  
- **第三篇 数据 Agent 的任务与运行时**  
  - **第 6 章 问题理解、任务建立与执行规划**  
    - 6.1 从模糊提问到受控任务：为什么不能“拿来就写 SQL”  
      - 6.1.1 自然语言提问的四类结构性歧义与运行时失效  
      - 6.1.2 澄清、拒答、收敛与直执的四态路由裁决机  
    - 6.2 任务契约（TaskContract）与分析基准（analysis\_basis）的形式化建模  
      - 6.2.1 为什么要把分析基准（analysis\_basis）从自然语言对话中剥离出来  
      - 6.2.2 语义层优先（Semantic-First）与原生物理表退化的双轨绑定  
    - 6.3 Google 公开请求契约与应用侧任务模型的架构对照  
      - 6.3.1 Gemini Data Analytics 公开 API 的四种对话调用模式与载荷结构  
      - 6.3.2 公开 API 原生字段与应用侧扩展契约的边界映射  
    - 6.4 执行规划器：从线性思维链到受控有向无环图（DAG）  
      - 6.4.1 单步直查、多步顺序拆解与动态重规划的触发条件  
      - 6.4.2 算子下推与引擎分工：什么应该留在 SQL，什么必须交由 Python 或外部工具  
    - 6.5 规划期的成本护栏、降级策略与架构反模式  
    - 6.6 短例证｜季度净销售额环比任务的建立、澄清与请求构造  
  - **第 7 章 SQL、Python 与工具执行**  
    - 7.1 运行时流式消息契约与连接器能力子集  
      - 7.1.1 顶层 Message 互斥结构与各连接器的实际事件子集  
      - 7.1.2 接收序号、展示分组、会话标识与结果命名的作用域分离  
    - 7.2 SQL 执行横跨候选语句、底层作业与结果集三个对象  
      - 7.2.1 查询声明逐步收敛为可核对的执行（落实 R1-01 条件化核验策略）  
      - 7.2.2 结果完整性的两层边界与按需分页补齐  
    - 7.3 执行证据图：不可变原始观察与可补录的带依据关联  
      - 7.3.1 落实 R1-04：分离不可变原始回执与可演进的证据关联边  
      - 7.3.2 复杂多尝试流中的证据消歧规则  
    - 7.4 把数据范围留在 SQL，把派生变换绑定到确定性输入  
      - 7.4.1 保持主表粒度不变量的 SQL 聚合设计  
      - 7.4.2 应用侧受控 Python 后处理与原生 Analysis 事件的边界  
      - 7.4.3 架构设计取舍：引擎内单条复杂 SQL 一步到位 vs "SQL 基础聚合 \+ 确定性后处理"两段式切分  
    - 7.5 流消费与结果发布的两阶段门禁及多维失败处置  
      - 7.5.1 流消费（Stream Consumption）与结果发布（Result Publication）解耦  
      - 7.5.2 工具异常、传输尾部错误与业务口径失败的分类处置  
    - 7.6 短例证｜季度净销售额环比查询的流事件解析、作业回查与派生计算  
  - **第 8 章 会话、状态和恢复**  
    - 8.1 会话历史、业务任务、执行尝试与传输连接的四层状态归属  
      - 8.1.1 为什么把所有状态压进单一会话消息流会导致恢复失验与契约漂移  
      - 8.1.2 四层正交状态对象模型与三轴解耦原则（落实 R1-04）  
    - 8.2 Google 公开状态管理模式与多宿主运行时的状态边界  
      - 8.2.1 Conversational Analytics API 的三种主要模式与第四种上下文字段（G1）  
      - 8.2.2 STAGING / PUBLISHED 动态指向与会话隔离的权限边界  
      - 8.2.3 ADK Session State、A2A 任务令牌与 Dataform 工程状态机的协同  
    - 8.3 流式传输中断、超时与后端作业的对账恢复协议  
      - 8.3.1 为什么 HTTP 200 与流断开不能决定后端作业生死  
      - 8.3.2 先对账、后决策的三级中断恢复状态机  
      - 8.3.3 跨通道状态对账中的幂等键设计与并发竞态防护  
    - 8.4 分析重算与数据工程部分失败的差异化恢复与异常分流  
      - 8.4.1 按异常根因与风险等级的确定性路由（落实 R1-02）  
      - 8.4.2 数据工程变更的动作级检查点、按键幂等重算与部分失败恢复  
    - 8.5 架构设计取舍：托管会话、框架会话与企业自建状态账本的权衡  
    - 8.6 短例证｜季度净销售额环比追问、流中断回查与口径演进隔离  
  - **第 9 章 可信结果与证据**  
    - 9.1 执行完成、核验通过与业务放行的三层职责边界  
      - 9.1.1 为什么技术成功不等于业务正确：来自真实语义引擎的六关口实证分析（X1）  
      - 9.1.2 同一结果偏差背后的三种截然不同成因：模型缺陷、定义演化与快照迟到  
    - 9.2 单次结果验收的六层递进核验体系  
      - 9.2.1 L1–L3：契约范围对齐、关系代数防扇出与条件化执行完整性（落实 R1-01）  
      - 9.2.2 L4–L6：数据就绪水位线、算术守恒对账与归因表述边界（落实 R1-02、R1-05）  
    - 9.3 证据图谱构建与不可变回执账本（落实 R1-04）  
      - 9.3.1 原始观察回执的只追加不可变性与证据关联边的受控演进  
      - 9.3.2 跨任务交付物谱系：初版放行、正式放行与历史重述（RESTATED）  
      - 9.3.3 历史成功查询（Query Memory）的准入隔离：为什么执行成功绝不等于可信示例  
    - 9.4 数据工程变更的四重验收闭环与门禁交接  
    - 9.5 架构设计取舍：基于任务风险的分级核验策略与 Google 原生能力边界  
      - 9.5.1 认清 Google 原生保障与企业自建验收层的真实边界  
      - 9.5.2 三级风险自适应核验策略（Risk-Tiered Verification Policy）  
    - 9.6 短例证｜季度净销售额环比的六层核验、退款漏算拦截与归因边界裁决  
    - 9.7 第三篇总结与向第四篇（工程生产、协作与治理）的衔接  
- **第四篇 工程生产、协作与治理**  
  - **第 10 章 Data Engineering Agent 与 Dataform**  
    - 10.1 工程变更的业务边界、双入口协议与六平面责任映射  
      - 10.1.1 为什么数据工程变更不能沿用只读分析的交互与授权契约  
      - 10.1.2 工程变更八步闭环在六平面参考架构上的产物、责任主体与授权边界  
      - 10.1.3 Data Engineering Agent 托管入口与 Dataform Remote MCP 工具入口的架构分离  
    - 10.2 工作区草拟、隔离编译与可执行动作图（Action DAG）审查  
      - 10.2.1 开发工作区（`Workspace`）的可变草拟态与隔离编译（Hermetic Compilation）不变量  
      - 10.2.2 动作图（Action DAG）的双层身份对齐：`canonicalTarget` 与物理 `target` 的差异审查  
    - 10.3 五大核心工程对象的解耦：工作区、编译产物、发布配置、工作流配置与具体运行  
      - 10.3.1 五大对象的职责边界、可变性特征与时间窗口分离  
      - 10.3.2 调用配置（`InvocationConfig`）在编译图上的子图裁剪与副作用放大风险  
      - 10.3.3 严格 `actAs` 模式下的有效执行身份裁决与作业项目归属  
    - 10.4 动作级质量验收门禁与受控数据发布  
      - 10.4.1 编译通过、单元测试、运行期断言与业务对账的四层质量防线  
      - 10.4.2 显式断言依赖（`dependOnDependencyAssertions`）与动作级阻断  
      - 10.4.3 内部 DAG 依赖阻断与外部消费者视图切换（WAP 模式）的协同  
    - 10.5 失败恢复架构：区分取消调用、回退发布定义与修复已写入数据  
      - 10.5.1 为什么工作流执行不是原子数据库事务：动作级状态诊断与未观察边界  
      - 10.5.2 三类恢复动作的严格解耦：取消调用（Cancel）、回退发布定义（Release Rollback）与修复已写入数据（Data Repair）  
      - 10.5.3 架构方案取舍：三种数据工程变更编排与发布模式的对比  
    - 10.6 短例证｜迟到退款清洗与日净额汇总管道的工程变更与失败恢复  
  - **第 11 章 MCP、Skills、ADK、A2A 与协作**  
    - 11.1 多组件协作的五层决策所有权与六平面参考架构映射  
      - 11.1.1 为什么“能读懂方法”、“能调用工具”与“能验收交付”必须分层解耦  
    - 11.2 开发宿主与云端运行时的双态分离：Gemini CLI、IDE 与生产网关  
      - 11.2.1 本地开发探索宿主（Developer Host）与云端无人值守运行时的环境差异  
    - 11.3 工作方法供给层：Agent Skills 的分层加载与三类同名“Skill”辨析  
      - 11.3.1 `SKILL.md` 的 L1/L2/L3 渐进披露（Progressive Disclosure）与上下文预算保护  
      - 11.3.2 严禁张冠李戴：精确辨析生态中的三类同名“Skill”概念  
    - 11.4 工具调用与数据库接入层：MCP 协议演进、长任务句柄与 MCP Toolbox 部署取舍  
      - 11.4.1 通用任意查询工具与参数化受控业务工具的边界设计  
      - 11.4.2 MCP 协议演进、无状态 Streamable HTTP 与异步长任务句柄  
      - 11.4.3 Google Cloud 托管 MCP 端点、自建 MCP Toolbox 与应用内函数的部署取舍  
    - 11.5 应用内运行时与跨服务委托层：ADK 与 A2A 的协同及多级状态关联  
      - 11.5.1 ADK 应用运行时的事件循环（`Runner` / `Event`）与四类状态作用域隔离  
      - 11.5.2 本地子 Agent 编排与跨服务 A2A 委托（`AgentCard` / `Task` / `Artifact`）的边界  
    - 11.6 短例证｜从季度净销售额只读分析切换到迟到退款管道变更的跨组件协作  
  - **第 12 章 控制面、身份与安全**  
    - 12.1 威胁模型与糊涂侍从问题：为什么提示词与上下文裁剪不是安全边界  
      - 12.1.1 生产环境中最致命的架构误区：将 `datasourceReferences`（Selected Tables）误当作安全 ACL  
    - 12.2 控制面 IAM 与身份传播：从终端用户到执行引擎的端到端凭证链  
      - 12.2.1 Conversational Analytics API 与 Data Agent 资源的三层 IAM 职责分离  
      - 12.2.2 Dataform 与工程流水线中的严格 `actAs` 委托链及默认服务代理风险  
    - 12.3 行级、列级与动态脱敏策略：把安全下推到存储计算引擎  
      - 12.3.1 为什么应用层 SQL 改写（`WHERE` 注入）守不住行级与列级边界  
      - 12.3.2 BigQuery 行级安全（RLS）、列级策略标签（Policy Tags）与动态数据脱敏（DDM）  
    - 12.4 提示词注入、越权探测与安全护栏：阻断从数据到动作的攻击链  
      - 12.4.1 间接提示词注入（Indirect Prompt Injection via Data Rows）的攻击机理  
      - 12.4.2 纵深防御的四道运行时安全门禁  
    - 12.5 企业级控制面安全与身份治理核对清单  
    - 12.6 短例证｜双角色共享净销售额 Agent、数据库表越界拦截与工程写集门禁  
  - **第 13 章 可观测性、质量与成本**  
    - 13.1 观测盲区与三层遥测架构：为什么原生对话日志不够用  
      - 13.1.1 Google 原生对话日志的双重通道与默认遮蔽边界  
      - 13.1.2 贯通应用层、API 层与引擎层的三层联合遥测架构  
    - 13.2 全链路分布式追踪：从 `session_id` 到 `job_id` 的因果缝合  
      - 13.2.1 跨越五道异构边界的 Span 拓扑与关键属性契约  
    - 13.3 离线回归、在线监控与语义漂移闭环：为什么过了测试还会算错  
      - 13.3.1 黄金数据集（Golden Dataset）与四维离线基准评测  
      - 13.3.2 生产环境中的三类静默漂移与双轨哨兵检测  
    - 13.4 成本归因与防重账算式：Token、Slot 与存储字节的三维账本  
      - 13.4.1 为什么数据 Agent 的真实成本往往是大模型 API 账单的数倍  
      - 13.4.2 BigQuery 多语句脚本（ SCRIPT ）与存储过程的防重复计费铁律  
    - 13.5 面向 SRE 的可观测性、质量与成本联合治理矩阵  
    - 13.6 本章小结：没有全链路遥测，就没有生产级自治  
- **第五篇 演化、结果修订与企业采用**  
  - **第 14 章 语义演化、迟到数据与结果修订**  
    - 14.1 为什么单次核验通过仍不足够：时间演进下的双轴变化与三类数值差异解耦  
      - 14.1.1 静态单次正确与跨期动态一致的鸿沟  
      - 14.1.2 同一数值变化背后的三类正交成因与责任矩阵  
      - 14.1.3 落实 R1-04：为什么 RESTATED 属于交付版本谱系而非单次任务执行阶段  
    - 14.2 语义演化架构：版本包原子绑定、半更新阻断与分析依据（Analysis Basis）路由  
      - 14.2.1 为什么单改一个指标公式会导致"半更新状态（Half-Updated State）"失效  
      - 14.2.2 批准资产发布包（Approved Release Bundle）与内容摘要门禁  
      - 14.2.3 报告期间（report\_period）、定义版本（definition\_version）与分析依据（analysis\_basis）的三元分离  
    - 14.3 迟到数据与数据就绪架构：水位门禁、初版降级与补数触发重算  
      - 14.3.1 为什么"表刚刚刷新"或"最大交易日期已到期末"不等于数据就绪（Data Readiness）  
      - 14.3.2 五态数据就绪门禁（Data Readiness Gate）与交付方式路由  
      - 14.3.3 认清 Google 原生元数据同步与质量评分卡的边界  
    - 14.4 结果重述账本（Revision Ledger）构建、幂等防重与历史可重现性  
      - 14.4.1 原报、重述版本、父子继承链与重新验收的完整状态机  
      - 14.4.2 到达事件的幂等处理与历史原报重放（Replayability）  
      - 14.4.3 架构方案取舍：三种定义演进与结果修订管理模式的对比  
    - 14.5 短例证｜同为 250 → 230：DA-008 口径版本升级与 DA-009 迟到退款补数的双线对照推演  
  - **第 15 章 适用边界与企业落地**  
    - 15.1 双业务主线与六平面参考架构的采用边界：托管能力与企业自建责任划分  
      - 15.1.1 为什么“采购了托管 Data Agent”不等于“移交了业务交付与验收责任”  
      - 15.1.2 六大架构平面上的“现成产品能力（Adopt）”与“企业自建增强（Build）”全景矩阵  
    - 15.2 四种架构落地形态的选型矩阵：何时采用托管分析、工程工作区、开发宿主或自建编排  
      - 15.2.1 沿两条业务主线的四类落地形态剖析  
      - 15.2.2 哪些任务值得优先交给 Data Agent，哪些任务应当保持确定性程序或人工处理  
    - 15.3 分阶段企业落地路线：进入试点、扩大范围与退出的可检验条件及验收责任  
      - 15.3.1 阶段一：进入受控试点（Pilot Entry Gate）的六项可检验条件与 15 类标准任务集  
      - 15.3.2 阶段二与阶段三：扩大范围（Scale-Out）、降级与退出（Exit）的可检验条件及四方验收责任  
    - 15.4 证据边界声明与待验证事项清单  
    - 15.5 短例证｜净销售额与退款主线贯穿全书十五章的架构闭环回顾  
    - 15.6 全书结语

---

## 0.5 全书图表总索引（List of Figures & Tables）

> **图表盘点核验说明**：经对《Google Data Agent 架构解析》R1.1 DDIA 工程文风版五篇原稿执行逐行盘点，原稿在 Ch02（4 张）、Ch03（2 张）、Ch04（1 张）、Ch10（2 张）、Ch11（2 张）、Ch12（2 张）、Ch13（1 张）、Ch14（2 张）共 8 个章节中实际包含 **16 张**既有 Mermaid 架构图（任务说明中概称为 14 张）。为严守“原稿资产与正文段落 100% 零丢失”原则，本书完整保留并重绘了全部 **16 张原稿架构图**，同时在无图章节与成本治理关键位置精准补入 **8 张新增核心架构图**（`图 1-1`、`图 5-1`、`图 6-1`、`图 7-1`、`图 8-1`、`图 9-1`、`图 13-2`、`图 15-1`）及书前导读路径图（`图 0-1`），全书合计交付 **25 张出版级架构图（章内 24 张 \+ 书前导读 1 张）**。同理，全书完整保留并规范索引了五篇正文中全部 **75 张编号工程对比表（`表 1-1` 至 `表 15-5`）+ 第 3 章 1 张内嵌模板结构表（`表 3-1A`）+ 书前导读角色索引表（`表 0-1`）**，合计 **77 张工程对比表**。

### 一、全书架构图总索引（共 25 张：含章内 `图 1-1` 至 `图 15-1` 共 24 张 \+ 书前导读 `图 0-1`）

| 序号 | 图号 | 规范文件名 | 图题与核心架构机制 | 所属章节与位置 | 属性 | 证据标签 |
| :---- | :---- | :---- | :---- | :---- | :---- | :---- |
| 01 | **图 0-1** | [`fig_00_01`](https://drive.google.com/file/d/1ejEQcmH4GYEzOH9vCnxlR_H3EWWcGWM6/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1Y_HygLj3aDsCclSrQT5rYr5ZRkIhOXVM/view?usp=drivesdk)) | 四类核心读者角色的分层阅读路径与全书五篇十五章导航图 | 书前页｜读者导读（0.3） | 本次新增 | ［D1］ |
| 02 | **图 1-1** | [`fig_01_01`](https://drive.google.com/file/d/1-hrCpS_NafLtNjFMHASGoxJ-wCio-mcp/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1r6i12rKixmn06JqQX8SDSsiH72mnqsVA/view?usp=drivesdk)) | 分析请求与数据工程变更双轨边界及四道人工裁决门禁拓扑图 | 第 1 章｜Data Agent 的业务任务与交付边界（1.1.2） | 本次新增 | ［G1, D1］ |
| 03 | **图 2-1** | [`fig_02_01`](https://drive.google.com/file/d/1MbjQj707YdSKSViFEs58UEyKEGBwRrJP/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1M02fHv5cXsqZJDxh9CdZ9P5hGO1g-oIP/view?usp=drivesdk)) | 全书复用的 Data Agent 六平面参考架构图 | 第 2 章｜Data Agent 参考架构与 Google 产品实现（2.1.1） | 原稿精绘 | ［D1］ |
| 04 | **图 2-2** | [`fig_02_02`](https://drive.google.com/file/d/1h_YZbZv9-XDzIE4SHJwle4f7hcniGV6J/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1VtOr_PW3nohGKc0yV0fXHw6y3eif7G5K/view?usp=drivesdk)) | 托管分析路径架构映射图 | 第 2 章｜Data Agent 参考架构与 Google 产品实现（2.3.2） | 原稿精绘 | ［G1, D1, U］ |
| 05 | **图 2-3** | [`fig_02_03`](https://drive.google.com/file/d/1LsUMRTNBeeB5YDhqm5hcytvBcKJ5KgzD/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1l0y2iTucbU-4K9r3bIFKqVcH2TGFtfFT/view?usp=drivesdk)) | 工程工作区路径架构映射图 | 第 2 章｜Data Agent 参考架构与 Google 产品实现（2.3.3） | 原稿精绘 | ［G1, D1］ |
| 06 | **图 2-4** | [`fig_02_04`](https://drive.google.com/file/d/1SCHIu-quAHHEzoYp5iLM0J9sX7cv7K5O/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1yvxszN6gVNIl_GtILP-BAzL3IQH-tHaA/view?usp=drivesdk)) | 开发宿主与自建应用路径的四层组件组合架构图 | 第 2 章｜Data Agent 参考架构与 Google 产品实现（2.3.4） | 原稿精绘 | ［G1, G2, D1］ |
| 07 | **图 3-1** | [`fig_03_01`](https://drive.google.com/file/d/1nApKA20bhXMbtnv3ItyDVqBD5_hg2zw8/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1uMYgWjOhoN_4EyrK7LO7RY-WwXq6_3iS/view?usp=drivesdk)) | Knowledge Catalog 核心元数据资源的逻辑类型约束关系 | 第 3 章｜Knowledge Catalog 与数据知识组织（3.2.3） | 原稿精绘 | ［G1］ |
| 08 | **图 3-2** | [`fig_03_02`](https://drive.google.com/file/d/1SnPUq0hCdQVHjLPzcNEf_MuLtxXYqUoq/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1sHgIIvtPT5m8X4jsRl3hU77Vr2jKEum7/view?usp=drivesdk)) | 基于 Context set 覆盖层（Overlay）的多部门业务知识与共享物理资产解耦架构 | 第 3 章｜Knowledge Catalog 与数据知识组织（3.5.1） | 原稿精绘 | ［G1/Preview, D1］ |
| 09 | **图 4-1** | [`fig_04_01`](https://drive.google.com/file/d/1Qyxa-OaqR4fPmCTXNZkdyUT7uGu_RVpK/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/19cPnNPqb1Keh1g8CL-DYOX7c17NW2tDr/view?usp=drivesdk)) | 路径 A（动态资源发现后读取）的责任流转与五路异常分流架构图 | 第 4 章｜Context Graph 与动态上下文供给（4.2.1） | 原稿精绘 | ［G1, D1］ |
| 10 | **图 5-1** | [`fig_05_01`](https://drive.google.com/file/d/1Yb2DHyRrjkvpenrKJMIepGmapm9PgVlu/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1jRhN1uOBKXOcd30aNrVFscUmiYN-aFEa/view?usp=drivesdk)) | 五层计算契约映射、不可变发布包哈希门禁（Release Package Gate）与五元组缓存隔离架构图 | 第 5 章｜指标、语义模型与 Verified Queries（5.5.2） | 本次新增 | ［G1, X1, D1］ |
| 11 | **图 6-1** | [`fig_06_01`](https://drive.google.com/file/d/1zLr89yVHsgzuES7N4nwJurdqWM9MsB0E/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1Y2LGTQRIrWhc_doj6SmmkJcEDNVEIrT7/view?usp=drivesdk)) | 任务契约（Task Contract）初始化、多口径澄清路由与修订版本演进状态机 | 第 6 章｜问题理解、任务建立与执行规划（6.3） | 本次新增 | ［G1, D1］ |
| 12 | **图 7-1** | [`fig_07_01`](https://drive.google.com/file/d/12fzW-knDBHQRSW3GhNhlkIACeeqZ18rr/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/13r1FAQrwftv3N3Hcf6GjbiESQNFGMfdj/view?usp=drivesdk)) | Conversational Analytics API 流式消息解码、BigQuery 作业独立回查与分页补齐证据链图 | 第 7 章｜SQL、Python 与工具执行（7.3） | 本次新增 | ［G1, D1］ |
| 13 | **图 8-1** | [`fig_08_01`](https://drive.google.com/file/d/10dV93CxxACIeVNDyvvVx-Coo4hoomtLY/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1AmAPAIOfbO11jLPRleQV-EmRveBYghP0/view?usp=drivesdk)) | 跨层状态分离映射与流断连/超时幂等恢复时序图（Sequence Diagram） | 第 8 章｜会话、状态和恢复（8.4） | 本次新增 | ［G1, D1］ |
| 14 | **图 9-1** | [`fig_09_01`](https://drive.google.com/file/d/1cFnv6GCel0iWGPbCCQdGDdXYJ31c5awF/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1YTkbHDBfeuffnV9qpDcV51JaO085nxCq/view?usp=drivesdk)) | 从技术执行终态到业务正式放行的六层递进核验漏斗图 | 第 9 章｜可信结果与证据（9.2） | 本次新增 | ［G1, X1, D1］ |
| 15 | **图 10-1** | [`fig_10_01`](https://drive.google.com/file/d/1EBBvIJDsx28JHzTeEs0rspYpZEQ5quhV/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/19JMLK7O5al5Wkk9RMT_QYa6KfZnADHUu/view?usp=drivesdk)) | Dataform 五大工程核心对象的生命周期解耦与生产执行关系图 | 第 10 章｜Data Engineering Agent 与 Dataform（10.3.1） | 原稿精绘 | ［G1, D1］ |
| 16 | **图 10-2** | [`fig_10_02`](https://drive.google.com/file/d/1fkoGL4CDCI8SJGZXWGgLatF2nW3TQ9m6/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1s5VGJVz3z_MQK6pk6m8fe7n5Pzwecnih/view?usp=drivesdk)) | 结合 Dataform 内部断言依赖与外部受控消费入口切换（WAP 模式）的工程发布架构图 | 第 10 章｜Data Engineering Agent 与 Dataform（10.4.2） | 原稿精绘 | ［G1, D1］ |
| 17 | **图 11-1** | [`fig_11_01`](https://drive.google.com/file/d/1Zk4giY6xnrdO3iyUpsv97r0daXlzKkOy/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/16B5P_C1Yu0oUDhDOhgYNK3oelULJ2rUg/view?usp=drivesdk)) | 宿主入口、ADK 运行时、Agent Skills 方法层、MCP 工具层与 A2A 跨代理委托层的五层正交拓扑 | 第 11 章｜MCP、Skills、ADK、A2A 与协作（11.1.1） | 原稿精绘 | ［G1, G2, D1］ |
| 18 | **图 11-2** | [`fig_11_02`](https://drive.google.com/file/d/1wi93yGeKkizSEsABtvrZxtSh3wQYTXQN/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1y5ZVwTGqMccsnRcpoUTy1zJMqBqb9Ibo/view?usp=drivesdk)) | 只读分析域与受控工程域之间通过 A2A 协议、ADK、Skills 与 MCP 协同的端到端拓扑 | 第 11 章｜MCP、Skills、ADK、A2A 与协作（11.5.2） | 原稿精绘 | ［G1, G2, D1］ |
| 19 | **图 12-1** | [`fig_12_01`](https://drive.google.com/file/d/1maoskQpTIOkxPmEFNiljB-hA6kM_fiAc/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1SxT-4o13O6dS9vl85EfJDxtkIgl5EpE1/view?usp=drivesdk)) | Dataform 严格 actAs 权限校验门禁与四级服务账号优先级裁决链 | 第 12 章｜控制面、身份与安全（12.2.2） | 原稿精绘 | ［G1］ |
| 20 | **图 12-2** | [`fig_12_02`](https://drive.google.com/file/d/1Ae6AAL-cz-kLp6sxeA5Ouyb484XXIGLx/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1Z6gZUtFkI_e61ZoMwfIvOazzAIduytNu/view?usp=drivesdk)) | 间接提示词注入（经由数据库脏文本列）的攻击链路与双层阻断网关 | 第 12 章｜控制面、身份与安全（12.4.1） | 原稿精绘 | ［G1, D1］ |
| 21 | **图 13-1** | [`fig_13_01`](https://drive.google.com/file/d/1Ti512Kx8n3kFM28-EKviqwV9k-8AaZy9/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1hAVSbeuWV0tSLtlBSugB-pan2KuT40XL/view?usp=drivesdk)) | 贯通应用编排层、云原生日志平面与 BigQuery INFORMATION\_SCHEMA.JOBS 的三层联合遥测架构 | 第 13 章｜可观测性、质量与成本（13.1.2） | 原稿精绘 | ［G1, D1］ |
| 22 | **图 13-2** | [`fig_13_02`](https://drive.google.com/file/d/18DnoRB4QwLlCPlxXaHyJBBml1txXmkBV/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1DOVmDsRgMejIFoYrHyUZLM6VG_nO3H-F/view?usp=drivesdk)) | 四面可观测性关联与 FinOps 成本及计费 SKU 归因架构图 | 第 13 章｜可观测性、质量与成本（13.5） | 本次新增 | ［G1, D1］ |
| 23 | **图 14-1** | [`fig_14_01`](https://drive.google.com/file/d/1XCa46SzmF7VERkXff6y1gNqmCJrywd29/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1dw1fSONkZiMppMvB4nzHG2W1jkre8WtG/view?usp=drivesdk)) | 单次任务执行阶段、单次核验结果与跨任务交付物重述谱系的三轴正交分离与演进图 | 第 14 章｜语义演化、迟到数据与结果修订（14.1.3） | 原稿精绘 | ［D1］ |
| 24 | **图 14-2** | [`fig_14_02`](https://drive.google.com/file/d/1mv8SHLGYWC-BCd7Wc2v2j7zbaHlxOYJ0/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1tcKndXhKbRfaj1QzK1ZMXB5nmQsmetbL/view?usp=drivesdk)) | 结果重述账本（RevisionLedger）的事件触发、五元组幂等去重、L1–L6 重新验收与只追加演进状态机 | 第 14 章｜语义演化、迟到数据与结果修订（14.4.1） | 原稿精绘 | ［X1, D1］ |
| 25 | **图 15-1** | [`fig_15_01`](https://drive.google.com/file/d/11HD71eUq2jXfZw9Q7guNUnr6AEHGGy1l/view?usp=drivesdk) ([SVG](https://drive.google.com/file/d/1AW-9AKVUBoD5IyJFoYA_JQys6Xy9okAI/view?usp=drivesdk)) | 双业务主线与六平面“Google 原生采纳（Adopt）vs. 企业自建（Build）”全景分工图 | 第 15 章｜适用边界与企业落地（15.1.2） | 本次新增 | ［G1, G2, D1］ |

### 二、全书工程对比表总索引（共 77 张：含书前导读 `表 0-1` \+ 正文 `表 1-1` 至 `表 15-5`）

| 序号 | 表号 | 表题与工程对比维度 | 所属章节 | 证据标签 |
| :---- | :---- | :---- | :---- | :---- |
| 01 | **表 0-1** | 四类核心读者角色的主修章节、选读路径与核心验收交付物索引表 | 书前页｜读者导读 | ［D1］ |
| 02 | **表 1-1** | 分析请求与数据工程变更的结构化契约对照 | 第 1 章｜Data Agent 的业务任务与交付边界 | ［G1, D1］ |
| 03 | **表 1-2** | 基于四维特征组合的架构路由与门禁裁决矩阵 | 第 1 章｜Data Agent 的业务任务与交付边界 | ［G1, D1］ |
| 04 | **表 1-3** | 分析请求核心执行阶段的正反例对照与架构拦截规则 | 第 1 章｜Data Agent 的业务任务与交付边界 | ［G1, D1］ |
| 05 | **表 1-4** | 数据工程变更全生命周期阶段的管控与恢复责任 | 第 1 章｜Data Agent 的业务任务与交付边界 | ［G1, D1］ |
| 06 | **表 2-1** | 六个架构平面的核心职责、输入输出与状态所有者 | 第 1 章｜的工程分析表明，无论是面向高并发门户的只读分析，还是面向核心数仓的数据工程变更，生产级 Data Agent 都绝不能简化为“自然语言输入 → 大模型单步生成 SQL → 数据库直接返回结果”的无状态黑箱。为了在分布式环境中同时兑现 口径版本可绑定、执行权限可收敛、异步过程可回查、产出结果可独立核验、中途失败可定点恢复 五项系统不变量，参考架构将系统解耦为 五个纵向运行平面 与 一个横切治理平面 ［D1］： | ［G1, D1］ |
| 07 | **表 2-2** | 两类工作在参考架构上的共性机制与关键分叉 | 第 1 章｜的工程分析表明，无论是面向高并发门户的只读分析，还是面向核心数仓的数据工程变更，生产级 Data Agent 都绝不能简化为“自然语言输入 → 大模型单步生成 SQL → 数据库直接返回结果”的无状态黑箱。为了在分布式环境中同时兑现 口径版本可绑定、执行权限可收敛、异步过程可回查、产出结果可独立核验、中途失败可定点恢复 五项系统不变量，参考架构将系统解耦为 五个纵向运行平面 与 一个横切治理平面 ［D1］： | ［G1, D1］ |
| 08 | **表 2-3** | Google Cloud 数据智能体核心产品与组件属性对比 | 第 1 章｜的工程分析表明，无论是面向高并发门户的只读分析，还是面向核心数仓的数据工程变更，生产级 Data Agent 都绝不能简化为“自然语言输入 → 大模型单步生成 SQL → 数据库直接返回结果”的无状态黑箱。为了在分布式环境中同时兑现 口径版本可绑定、执行权限可收敛、异步过程可回查、产出结果可独立核验、中途失败可定点恢复 五项系统不变量，参考架构将系统解耦为 五个纵向运行平面 与 一个横切治理平面 ［D1］： | ［G1, D1］ |
| 09 | **表 2-4** | 三种典型落地架构形态的深层工程比较 | 第 1 章｜的工程分析表明，无论是面向高并发门户的只读分析，还是面向核心数仓的数据工程变更，生产级 Data Agent 都绝不能简化为“自然语言输入 → 大模型单步生成 SQL → 数据库直接返回结果”的无状态黑箱。为了在分布式环境中同时兑现 口径版本可绑定、执行权限可收敛、异步过程可回查、产出结果可独立核验、中途失败可定点恢复 五项系统不变量，参考架构将系统解耦为 五个纵向运行平面 与 一个横切治理平面 ［D1］： | ［G1, D1］ |
| 10 | **表 2-5** | 面向全书的统一架构对象与状态不变量基线 | 第 1 章｜的工程分析表明，无论是面向高并发门户的只读分析，还是面向核心数仓的数据工程变更，生产级 Data Agent 都绝不能简化为“自然语言输入 → 大模型单步生成 SQL → 数据库直接返回结果”的无状态黑箱。为了在分布式环境中同时兑现 口径版本可绑定、执行权限可收敛、异步过程可回查、产出结果可独立核验、中途失败可定点恢复 五项系统不变量，参考架构将系统解耦为 五个纵向运行平面 与 一个横切治理平面 ［D1］： | ［G1, D1］ |
| 11 | **表 3-1** | 数据知识组织的四维独立演进解耦目标与系统工程契约［D1］ | 第 3 章｜Knowledge Catalog 与数据知识组织 | ［D1］ |
| 12 | **表 3-1A** | 数据治理契约（data-governance-contract）AspectType 模板核心字段规范［G1, D1］ | 第 3 章｜Knowledge Catalog 与数据知识组织 | ［G1, D1］ |
| 13 | **表 3-2** | Knowledge Catalog 四类核心 EntryLink 关系语义与聚合计算约束边界［G1, D1］ | 第 3 章｜Knowledge Catalog 与数据知识组织 | ［G1, D1］ |
| 14 | **表 3-3** | 面向知识依赖图的五类上游变更事件与下游失效传播处置矩阵［G1, D1］ | 第 3 章｜Knowledge Catalog 与数据知识组织 | ［G1, D1］ |
| 15 | **表 3-4** | 四种企业数据知识组织架构方案的工程取舍与适用边界对比［G1, D1］ | 第 3 章｜Knowledge Catalog 与数据知识组织 | ［G1, D1］ |
| 16 | **表 4-1** | 单次生产数据任务对上下文供给层的五项工程诉求与主权职责切分［G1, D1］ | 第 3 章｜剖析了企业如何依托 Google Knowledge Catalog 的 Entry 、 Aspect 、 EntryLink 与 Context set 资源元模型，将离散的数仓知识沉淀为可寻址、可并发更新、可按域隔离的静态与半静态语义资产。然而，在分布式系统工程中，“元数据已被完备地持久化在目录存储中”绝不意味着“当线上用户发起一次实时分析提问或工程师提交一项管道变更时，智能体运行时就能在延迟与窗口预算内自动获取恰当的知识子集”。在六平面参考架构中， 语义与上下文供给层（Context Supply Plane，第 2 平面） 除了承担静态建模职责外，更关键的运行期职责是解决四个动态调度问题：针对第 1 平面传入的当前任务契约（ Task Contract ），执行规划器究竟需要哪一个最小完备的知识子集？该子集应当通过哪一条检索与组装路径获取？当服务端返回的上下文文本因软字符预算（ context\_budget ）收缩、推断关联（Inferred Joins）未审定或 IAM 权限裁剪而发生残缺时，供给层门禁如何拦截其向第 3 平面的错误扩散？拦截或失败后又应将状态机路由至哪一个接手主体［D1］？ | ［G1, D1］ |
| 17 | **表 4-2** | 路径 A（动态资源发现后读取）与路径 B（预绑定领域渐进供给）六维工程取舍对比［G1, D1］ | 第 3 章｜剖析了企业如何依托 Google Knowledge Catalog 的 Entry 、 Aspect 、 EntryLink 与 Context set 资源元模型，将离散的数仓知识沉淀为可寻址、可并发更新、可按域隔离的静态与半静态语义资产。然而，在分布式系统工程中，“元数据已被完备地持久化在目录存储中”绝不意味着“当线上用户发起一次实时分析提问或工程师提交一项管道变更时，智能体运行时就能在延迟与窗口预算内自动获取恰当的知识子集”。在六平面参考架构中， 语义与上下文供给层（Context Supply Plane，第 2 平面） 除了承担静态建模职责外，更关键的运行期职责是解决四个动态调度问题：针对第 1 平面传入的当前任务契约（ Task Contract ），执行规划器究竟需要哪一个最小完备的知识子集？该子集应当通过哪一条检索与组装路径获取？当服务端返回的上下文文本因软字符预算（ context\_budget ）收缩、推断关联（Inferred Joins）未审定或 IAM 权限裁剪而发生残缺时，供给层门禁如何拦截其向第 3 平面的错误扩散？拦截或失败后又应将状态机路由至哪一个接手主体［D1］？ | ［G1, D1］ |
| 18 | **表 4-3** | lookupContext REST v1 接口核心字段契约、服务端边界与客户端防御规范［G1, D1, U］ | 第 3 章｜剖析了企业如何依托 Google Knowledge Catalog 的 Entry 、 Aspect 、 EntryLink 与 Context set 资源元模型，将离散的数仓知识沉淀为可寻址、可并发更新、可按域隔离的静态与半静态语义资产。然而，在分布式系统工程中，“元数据已被完备地持久化在目录存储中”绝不意味着“当线上用户发起一次实时分析提问或工程师提交一项管道变更时，智能体运行时就能在延迟与窗口预算内自动获取恰当的知识子集”。在六平面参考架构中， 语义与上下文供给层（Context Supply Plane，第 2 平面） 除了承担静态建模职责外，更关键的运行期职责是解决四个动态调度问题：针对第 1 平面传入的当前任务契约（ Task Contract ），执行规划器究竟需要哪一个最小完备的知识子集？该子集应当通过哪一条检索与组装路径获取？当服务端返回的上下文文本因软字符预算（ context\_budget ）收缩、推断关联（Inferred Joins）未审定或 IAM 权限裁剪而发生残缺时，供给层门禁如何拦截其向第 3 平面的错误扩散？拦截或失败后又应将状态机路由至哪一个接手主体［D1］？ | ［G1, D1, U］ |
| 19 | **表 4-4** | 上下文完备性门禁实时检测的五类运行期异常场景（C1–C5）与分流处置策略［G1, X1, D1］ | 第 3 章｜剖析了企业如何依托 Google Knowledge Catalog 的 Entry 、 Aspect 、 EntryLink 与 Context set 资源元模型，将离散的数仓知识沉淀为可寻址、可并发更新、可按域隔离的静态与半静态语义资产。然而，在分布式系统工程中，“元数据已被完备地持久化在目录存储中”绝不意味着“当线上用户发起一次实时分析提问或工程师提交一项管道变更时，智能体运行时就能在延迟与窗口预算内自动获取恰当的知识子集”。在六平面参考架构中， 语义与上下文供给层（Context Supply Plane，第 2 平面） 除了承担静态建模职责外，更关键的运行期职责是解决四个动态调度问题：针对第 1 平面传入的当前任务契约（ Task Contract ），执行规划器究竟需要哪一个最小完备的知识子集？该子集应当通过哪一条检索与组装路径获取？当服务端返回的上下文文本因软字符预算（ context\_budget ）收缩、推断关联（Inferred Joins）未审定或 IAM 权限裁剪而发生残缺时，供给层门禁如何拦截其向第 3 平面的错误扩散？拦截或失败后又应将状态机路由至哪一个接手主体［D1］？ | ［G1, X1, D1］ |
| 20 | **表 4-5** | 三种企业上下文供给实现模式的架构对比与工程代价评估［G1, D1, U］ | 第 3 章｜剖析了企业如何依托 Google Knowledge Catalog 的 Entry 、 Aspect 、 EntryLink 与 Context set 资源元模型，将离散的数仓知识沉淀为可寻址、可并发更新、可按域隔离的静态与半静态语义资产。然而，在分布式系统工程中，“元数据已被完备地持久化在目录存储中”绝不意味着“当线上用户发起一次实时分析提问或工程师提交一项管道变更时，智能体运行时就能在延迟与窗口预算内自动获取恰当的知识子集”。在六平面参考架构中， 语义与上下文供给层（Context Supply Plane，第 2 平面） 除了承担静态建模职责外，更关键的运行期职责是解决四个动态调度问题：针对第 1 平面传入的当前任务契约（ Task Contract ），执行规划器究竟需要哪一个最小完备的知识子集？该子集应当通过哪一条检索与组装路径获取？当服务端返回的上下文文本因软字符预算（ context\_budget ）收缩、推断关联（Inferred Joins）未审定或 IAM 权限裁剪而发生残缺时，供给层门禁如何拦截其向第 3 平面的错误扩散？拦截或失败后又应将状态机路由至哪一个接手主体［D1］？ | ［G1, D1, U］ |
| 21 | **表 5-1** | 从自然语言术语到可执行计算定义的五层指标计算契约体系［G1, D1］ | 第 5 章｜指标、语义模型与 Verified Queries | ［G1, D1］ |
| 22 | **表 5-2** | 三种语义计算载体（受治理视图、逻辑语义模型、内联语义）的选型裁决矩阵［G1, X1, D1］ | 第 5 章｜指标、语义模型与 Verified Queries | ［G1, X1, D1］ |
| 23 | **表 5-3** | Knowledge Catalog Query Template 与 CA API Verified Queries 公开契约对照［G1, D1, U］ | 第 5 章｜指标、语义模型与 Verified Queries | ［G1, D1, U］ |
| 24 | **表 5-4** | 面向五类用户提问意图（DA-003 评估集）的已验证查询模板复用、参数化适配与拒用裁决矩阵［X1, D1］ | 第 5 章｜指标、语义模型与 Verified Queries | ［X1, D1］ |
| 25 | **表 5-5** | 核心指标从 v1 升级至 v2 时五类关联资产的同步变更要求与发布包（release\_id）准入判据［X1, D1］ | 第 5 章｜指标、语义模型与 Verified Queries | ［X1, D1］ |
| 26 | **表 6-1** | 任务入口处的四态路由裁决条件与系统动作 | 第 6 章｜问题理解、任务建立与执行规划 | ［G1, D1］ |
| 27 | **表 6-2** | 应用侧 TaskContract 与 analysis\_basis 的核心字段契约规范［D1］ | 第 6 章｜问题理解、任务建立与执行规划 | ［D1］ |
| 28 | **表 6-3** | Google Conversational Analytics 公开请求载荷与应用侧 TaskContract 的边界映射 | 第 6 章｜问题理解、任务建立与执行规划 | ［G1, D1］ |
| 29 | **表 6-4** | 数据 Agent 执行规划中的跨引擎算子放置与分工准则 | 第 6 章｜问题理解、任务建立与执行规划 | ［G1, D1］ |
| 30 | **表 7-1** | 客户端流式适配层面向不同数据源连接器的协议解析与配置策略 | 第 7 章｜SQL、Python 与工具执行 | ［G1, D1］ |
| 31 | **表 7-2** | SQL 执行过程四类核心观察对象的识别主键与条件化核对矩阵 | 第 7 章｜SQL、Python 与工具执行 | ［G1, D1］ |
| 32 | **表 7-3** | 底层数据库 SQL、应用侧确定性 Python 与大模型生成式表达的职责切分矩阵 | 第 7 章｜SQL、Python 与工具执行 | ［G1, D1］ |
| 33 | **表 7-4** | 五种典型流式事件观察组合的状态机定级与标准处置规程 | 第 7 章｜SQL、Python 与工具执行 | ［G1, D1］ |
| 34 | **表 8-1** | 运行状态平面四层纵向状态对象的归属、接口映射与恢复准则 | 第 8 章｜会话、状态和恢复 | ［G1, D1］ |
| 35 | **表 8-2** | Conversational Analytics API 四种上下文字段与多宿主运行时状态所有权对比 | 第 8 章｜会话、状态和恢复 | ［G1, D1］ |
| 36 | **表 8-3** | 运行状态平面七类异常的按根因确定性路由与分流矩阵 | 第 8 章｜会话、状态和恢复 | ［G1, D1］ |
| 37 | **表 8-4** | 三种企业会话与运行状态管理架构方案的深度权衡对比 | 第 8 章｜会话、状态和恢复 | ［G1, D1］ |
| 38 | **表 9-1** | 从语义模型编译到独立业务核验的六道检验关口能力与盲区对照 | 第 9 章｜可信结果与证据 | ［G1, D1］ |
| 39 | **表 9-2** | 跨数据源连接器、回查权限与交付用途的 L3 条件化核验矩阵 | 第 9 章｜可信结果与证据 | ［G1, D1］ |
| 40 | **表 9-3** | 可信证据图谱与交付物放行谱系的核心数据结构及演进规则 | 第 9 章｜可信结果与证据 | ［G1, D1］ |
| 41 | **表 9-4** | 面向不同交付风险等级的三级自适应核验策略与放行上限矩阵 | 第 9 章｜可信结果与证据 | ［G1, D1］ |
| 42 | **表 10-1** | 数据工程变更八步闭环与六平面参考架构映射表［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 43 | **表 10-2** | 编译动作图（Action DAG）双层身份差分审查矩阵与风险拦截策略［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 44 | **表 10-3** | 数据工程变更的四级可复现性与证据留存契约［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 45 | **表 10-4** | Dataform 五大工程对象的契约边界与状态归属对比表［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 46 | **表 10-5** | 数据工程变更的四层质量检查体系与故障隔离边界［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 47 | **表 10-6** | Dataform 工程流水线中三类恢复动作的控制面原语与物理存储副作用边界［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 48 | **表 10-7** | 三种企业数据工程 Agent 变更编排与发布架构模式对比［G1, D1］ | 第 10 章｜Data Engineering Agent 与 Dataform | ［G1, D1］ |
| 49 | **表 11-1** | 五层协作技术栈在全书六平面参考架构中的职责所有权矩阵 | 第 11 章｜MCP、Skills、ADK、A2A 与协作 | ［G1, D1］ |
| 50 | **表 11-2** | 开发探索态宿主（Gemini CLI / IDE）与云端生产运行时的工程边界对照［G1, G2, D1］ | 第 11 章｜MCP、Skills、ADK、A2A 与协作 | ［G1, G2, D1］ |
| 51 | **表 11-3** | 数据 Agent 生态中三类同名“Skill”技术实体的严格辨析与边界划分［G1, G2, D1］ | 第 11 章｜MCP、Skills、ADK、A2A 与协作 | ［G1, G2, D1］ |
| 52 | **表 11-4** | 通用任意查询 MCP 工具与参数化受控业务 MCP 工具的架构对比［G1, G2, D1］ | 第 11 章｜MCP、Skills、ADK、A2A 与协作 | ［G1, G2, D1］ |
| 53 | **表 11-5** | 托管 MCP 端点、自建 MCP Toolbox 与 ADK 原生应用内函数的选型矩阵 | 第 11 章｜MCP、Skills、ADK、A2A 与协作 | ［G1, D1］ |
| 54 | **表 11-6** | MCP 工具调用、ADK 进程内子代理与 A2A 跨服务委托的三维架构边界对照［G1, G2, D1］ | 第 11 章｜MCP、Skills、ADK、A2A 与协作 | ［G1, G2, D1］ |
| 55 | **表 12-1** | 企业数据 Agent 的四类核心安全威胁模型与失效根因对照 | 第 12 章｜控制面、身份与安全 | ［G1, D1］ |
| 56 | **表 12-2** | Gemini Data Analytics 控制面与数据面 IAM 权限职责矩阵［G1］ | 第 12 章｜控制面、身份与安全 | ［G1］ |
| 57 | **表 12-3** | Dataform 四级服务账号配置位置、覆盖优先级与安全校验规则［G1］ | 第 12 章｜控制面、身份与安全 | ［G1］ |
| 58 | **表 12-4** | 数据 Agent 访问控制与隐私保护的四层技术机制对比［G1, D1］ | 第 12 章｜控制面、身份与安全 | ［G1, D1］ |
| 59 | **表 12-5** | 数据 Agent 各架构平面运行主体的 IAM 最小权限配置基线［G1, D1］ | 第 12 章｜控制面、身份与安全 | ［G1, D1］ |
| 60 | **表 12-6** | 生产上线前的五项强制安全红队验收测试（Red-Team Verification Gate）［G1, D1］ | 第 12 章｜控制面、身份与安全 | ［G1, D1］ |
| 61 | **表 13-1** | Google 原生对话日志通道与企业生产级可观测需求的差距对照 | 第 13 章｜可观测性、质量与成本 | ［G1, D1］ |
| 62 | **表 13-2** | 数据 Agent 单次任务尝试（`attempt_id`）的标准 Span 拓扑与强制采集属性［G1, D1］ | 第 13 章｜可观测性、质量与成本 | ［G1, D1］ |
| 63 | **表 13-3** | 数据 Agent 生产运行时的三类静默漂移与自动化检测闭环 | 第 13 章｜可观测性、质量与成本 | ［G1, D1］ |
| 64 | **表 13-4** | 基于 INFORMATION\_SCHEMA.JOBS 的两种无偏成本核算口径对比［G1］ | 第 13 章｜可观测性、质量与成本 | ［G1］ |
| 65 | **表 13-5** | 企业级数据 Agent 四维 SLI/SLO 核心监控指标矩阵 | 第 13 章｜可观测性、质量与成本 | ［G1, D1］ |
| 66 | **表 13-6** | 生产环境典型可观测性与成本异常的自动降级与止血剧本（SRE Runbook） | 第 13 章｜可观测性、质量与成本 | ［G1, D1］ |
| 67 | **表 14-1** | 同一数值偏差背后的三类正交成因、自变量控制与治理责任对比［X1］［D1］ | 第 14 章｜语义演化、迟到数据与结果修订 | ［X1］［D1］ |
| 68 | **表 14-2** | 指标定义升级时发布包（SemanticReleaseManifest）原子绑定的八类资产与门禁责任［X1］［D1］ | 第 14 章｜语义演化、迟到数据与结果修订 | ［X1］［D1］ |
| 69 | **表 14-3** | 五态数据就绪门禁的判定条件、交付方式路由与文案约束矩阵［X1］［D1］ | 第 14 章｜语义演化、迟到数据与结果修订 | ［X1］［D1］ |
| 70 | **表 14-4** | 不可变结果重述账本（RevisionLedger）的核心字段契约与审计不变量［X1］［D1］ | 第 14 章｜语义演化、迟到数据与结果修订 | ［X1］［D1］ |
| 71 | **表 14-5** | 三种语义演化与结果修订管理架构方案的深度取舍对比［G1］［X1］［D1］ | 第 14 章｜语义演化、迟到数据与结果修订 | ［G1］［X1］［D1］ |
| 72 | **表 14-6** | DA-008（定义变更）与 DA-009（快照补数）同现 250 → 230 的双线机制对照表［X1］［D1］ | 第 14 章｜语义演化、迟到数据与结果修订 | ［X1］［D1］ |
| 73 | **表 15-1** | 全书六平面参考架构的“现成产品采用”与“企业自建责任”全景边界表［G1］［G2］［D1］ | 第 15 章｜适用边界与企业落地 | ［G1］［G2］［D1］ |
| 74 | **表 15-2** | 四种企业 Data Agent 落地形态的适用条件与架构权衡矩阵［G1］［G2］［D1］ | 第 15 章｜适用边界与企业落地 | ［G1］［G2］［D1］ |
| 75 | **表 15-3** | 企业受控试点必备的 15 类标准验证任务矩阵（T01–T15，源自 DA-010 规格［D1］） | 第 15 章｜适用边界与企业落地 | ［D1］ |
| 76 | **表 15-4** | 企业进入试点、扩大范围与触发退出的可检验条件及四方验收责任总表［D1］ | 第 15 章｜适用边界与企业落地 | ［D1］ |
| 77 | **表 15-5** | 全书五类证据等级覆盖范围与待实测验证事项（U）最终盘点表［G1］［G2］［X1］［D1］［U］ | 第 15 章｜适用边界与企业落地 | ［G1］［G2］［X1］［D1］［U］ |

---
