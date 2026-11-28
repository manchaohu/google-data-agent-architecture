# 案例拆解卡：Adopt / Build 六平面边界与四种落地形态误用

> **书稿出处**：第 15 章 第 15.2 节（表 15-1 Adopt/Build 分工）、第 15.4.1 节（关键战略选型与落地形态权衡）  
> **证据等级**：`[G1]`（Google Cloud 托管产品与协议能力） / `[G2]`（DAK、Agent Skills、`SKILL.md`） / `[D1]`（企业自建控制层职责与四种落地形态权衡） / `[U]`（原生留白与未公开内部机制）  
> **对应实验**：`LAB-16`

---

## 1. 场景

技术负责人、数据平台架构师与数据治理委员会在生产立项评审时，需要作出两项关键架构裁决：
1. 在全书六大架构平面上，哪些能力可以直接采购/采用（Adopt）Google Cloud 现成托管服务与开放协议，哪些必须由企业自己建设（Build）控制契约与门禁组件？
2. 针对不同的业务主线与团队能力，在“托管分析直连”“开发宿主增强”“受控工程工作区”“企业自建复合平台”四种落地形态中，该如何选型并防范典型误用？

---

## 2. 常见错误做法

- **把“采购托管 Data Agent”等同于“移交业务内控与验收责任”**：误以为接入 CA API 或 DEA 后，企业就可以不建指标发布包、水位门禁、分页拉齐核验与重述账本。
- **形态错配与跨场景误用**：
  - 形态一直接暴露 1:N 扇出原始贴源表、多租户共用静态 Looker API Key，或把 S0 未关账初值当正式财报放行；
  - 形态二把个人 IDE 开发宿主直接包装成多租户生产 Web 服务，或忽略 `SKILL.md` 中调用本地 `bq` CLI 的后备绕过路径；
  - 形态三把“工作区 Agent Plan 确认”误作生产发布批准，或误以为 `cancel` / 回退 `ReleaseConfig` 指针会自动回滚已写入物理表的数据；
  - 形态四过度工程化（把同进程简单 AST 校验拆成跨网 A2A 微服务），或在无服务器容器缩容退出时丢失尾部缓冲日志。

---

## 3. 后果

1. **账面算错与口径冲突上线**：缺少企业侧 `TaskContract`、L1–L6 核验与水位门禁，1:N 扇出虚增、DataResult 3 MB 截断或 S0 迟到退款缺口（如把 250 元误作 230 元定案）直通业务报表。
2. **多租户越权与绕过审批**：静态共享 API Key 混用权限，或本地 Shell 后备路径绕开 MCP 工具限制改写生产表。
3. **运维复杂度失控或脏数据难追**：过度拆网带来不必要延迟与故障面；未分离取消与物理修复边界导致已写入脏表无法定位恢复。

---

## 4. 正确做法与判定准则

遵循“原生能力复用与核心契约自持分离”原则（第 15 章 15.1.1 节、15.2 节），逐项核对六平面 Adopt/Build 分工与四种形态边界：

### 4.1 六平面“现成产品采用（Adopt）”与“企业自建（Build）”全景矩阵（第 15 章 15.2 节、表 15-1）

| 参考架构平面 | 可直接采用的 Google 现成能力（Adopt）`[G1/G2]` | 原生能力的明确留白（`[G1/U]`） | 企业必须自建的架构与治理责任（Build）`[D1]` | 核心责任角色 |
| :--- | :--- | :--- | :--- | :--- |
| **1. 任务与交互契约层** | CA API `:chat` 流式入口、DEA A2A API、DAK 宿主插件与 ADK 交互抽象 | 不内置跨期任务状态机、不自动裁决 `analysis_basis`、不自动拦阻只读向写表的同会话顺延 | `TaskContract` / `EngineeringTaskContract` 状态机、多口径澄清路由与 `analysis_basis` 绑定、只读转工程强制拆单 | AI 应用架构师、业务指标负责人 |
| **2. 语义与上下文供给层** | Knowledge Catalog（`Entry`/`Aspect`/`EntryLink`/Context set/`lookupContext` 至多 10 资源）、CA API Verified Queries、`SKILL.md` L1/L2/L3 | Query Template 与 Verified Queries 未公开自动同步 `[U]`；物理 Schema 不等于核算规则；单改公式不自动同步模板/示例/缓存 | `SemanticReleaseManifest`（版本号+SHA-256）、上下文完备性门禁与记忆晋升防火墙、`SKILL.md` 版本与 CLI 后备权限管控 | 数据治理负责人、领域建模工程师 |
| **3. 受控执行与工具层** | BQ/Looker/DB 只读执行、Dataform Hermetic 编译与 `WorkflowInvocation`、托管 MCP 与 MCP Toolbox | BQ 已于 2026-02-11 移除 `schema` 流消息与原生 Python；DEA 不能跑全管道；通用 SQL 工具不防 1:N 扇出 | MCP Toolbox 固化高敏指标参数化工具、应用侧 Python 纯函数派生复算（并集补零/N/A 保护）、锁定生产 `InvocationConfig` | 数据平台工程师、AI 应用架构师 |
| **4. 运行状态与证据层** | CA API 状态模式、ADK Event/`Session.state` 作用域、DEA `ConversationToken`、MCP Tasks 与 A2A Task/Artifact | HTTP 200 后可能有 Trailer 错；非成功流可能已跑底层作业；工作区编译 24h 过期；Cancel 不回滚 | 四层状态账本与句柄关联表、先对账后决策断流恢复、多层重试风暴预算控制（区分 27/64 与并发）、取消/回退指针/幂等修数三分治 | 数据平台工程师、AI 应用架构师 |
| **5. 结果核验与交付放行层** | BQ `jobs.get` / `jobs.getQueryResults`、Dataform Unit Tests（<=100 行 mock）与 Assertions、Dataplex Auto DQ | 技术四关全绿仍可静默漏扣冲销（DA-006）；Looker/DB 连接器无 `bigQueryJob` 且受 3 MB 限制；断言在写入后执行 | 单次分析 L1–L6 核验（分页补齐、五态水位、L5 守恒、L6 因果剥离）、工程四重门禁（双目标写集审查+WAP 切换）、`RevisionLedger` | 数据治理负责人、数仓与质量工程师、业务验收负责人 |
| **6. 横切控制面与治理层** | CA API 预置 IAM、Dataform 严格 `actAs`、Monitoring/Trace 与对话日志、EvalBench 与 Billing Export | `selected tables` 非 ACL；Looker 静态 Key 混权；部分方法无 Audit Log；原生日志无生成 SQL 且 `session_id` 为单轮 | 五重权限裁决链与安全视图/RLS/CLS/DDM、403 零重试与空/无权区分、审计账本与 `K_cache`、分母纪律与防重账（`10+20+5=35`） | 企业安全架构师、平台 SRE 与 FinOps 负责人 |

### 4.2 四种企业落地形态的适用条件与误用案例对照（第 15 章 15.4.1 节关键战略选型；四种形态为 `[D1]` 参考架构归纳）

| 落地形态 | 适用前提与切入阶段 | 企业最小必建控制层 `[D1]` | 典型误用与失控风险（`[D1]`） |
| :--- | :--- | :--- | :--- |
| **形态一：托管分析服务直连形态** | 数据已在受控只读视图或 LookML 标准化；用户具原生 IAM/OAuth；**第一优先级分析试点入口** | 物理收窄至受治理视图（DB 内剥离非选表权）；门户拦截保存 `generatedSql`/`bigQueryJob`；正式报表启用 L1–L6 | 直接暴露 1:N 原始贴源表；多租户共用静态 Looker API Key；把 S0 未关账初值当正式财报放行 |
| **形态二：开发宿主增强形态（DAK + IDE/CLI）** | 交互主体为具代码审查能力的工程师/技术分析师；单租户个人开发沙箱；**第一优先级研发提效入口** | 用 SA Impersonation 收敛宿主机凭据；锁定 DAK 与团队 `SKILL.md` Git Commit；审计收敛本地 `bq`/`gcloud` 后备权限 | 把个人开发宿主包装成多租户生产 Web 服务；裁剪 MCP 写工具却被模型经 `SKILL.md` 本地 `bq` 绕过改写生产表 |
| **形态三：受控工程工作区与发布流水线（DEA + Dataform）** | ETL 已用或迁移至 Dataform SQLX；已建 `schemaSuffix` 隔离与 Git PR；**工程变更主线标准底座** | 绑定含 `resolvedGitCommitSha` 的编译产物；比对 `canonicalTarget` 与物理 `target`；开启 `dependOnDependencyAssertions`、严格 `actAs` 与 WAP 切换 | 把“工作区 Agent Plan 确认”误作生产发布批准；误以为 `cancel` 或回退 `ReleaseConfig` 指针能自动回滚已写入物理表的数据 |
| **形态四：企业自建复合编排与治理平台（ADK + Toolbox + A2A）** | 具专职 AI 运行时与 SRE 团队；已建权威指标字典、关账水位接口与状态库；**高敏/跨源/多团队成熟期形态** | 完整实现 `TaskContract`、断流恢复与 L1–L6 网关；句柄关联与重试预算控制；`SemanticReleaseManifest`、五态水位门禁与只追加 `RevisionLedger` | 过度工程化（把同进程 AST 校验拆成跨网 A2A 微服务）；无服务器容器缩容退出时丢失尾部缓冲日志 |

---

## 5. 关联机制与实验入口

- **关联实验**：[LAB-16：试点验收框架 T01–T15](../labs/lab16_pilot_acceptance_framework/README.md)（阶段一受控试点静态契约预检、`T01–T15` 行为验收与四分母纪律）
- **延伸阅读**：[第 15 章 适用边界与企业落地](../../../book/chapters/ch15.md)
