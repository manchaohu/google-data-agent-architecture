# 《Google Data Agent 架构解析》缺失内容补齐与升级总规划

> **规划基线**：基于 `main` 分支（`04de99b`）目录结构、`demos/labs-r1`、`experiments/` R2 规划，以及书稿最新上游基线制定。  
> **唯一书稿上游基线（已裁决）**：`rewrite/decoupled-google-impl`（commit `59d49ddf`，2026-11-17，与 `backup/v1.3-decoupled-google-impl`、`dev_01` 指向同一提交）。后续所有章节正文修订（WP1 / WP2 / WP4）均以此版本作为唯一正文基底；`rewrite/book-r2` 的事实台账与 `check_r2.py`、`revision/r1.2-prompt-kit` 的 `dak_fact_sheet.md` 作为辅助核验与事实底稿使用。  
> **定位裁决**：采用**路径 A（顺应已成型的企业架构主骨架）**——完整保留「六平面参考架构 + 只读分析/工程变更双主线」核心体系，系统补齐 **Data Agent Kit（DAK）深度拆解与可移植架构**、**`NL → IR → SQL` 工程选型与双路径协同**、**R2 端到端盲测一手证据回填**及**数据工程师导读入口**，使本书兼顾 Google Cloud 原生深度与跨平台可迁移价值。

---

## 一、规划目标与解决的核心问题

当前书稿已形成高密度的企业级 Data Agent 控制面体系（并在 `rewrite/decoupled-google-impl` 完成通用原则与 Google Cloud 实现及开源竞品的五篇解耦），但对照「以工程实战切入、讲透 Data Agent 业务与落地要点」的目标，存在四类结构性缺口：

1. **DAK 欠账与版本漂移**：`ch09.md` 篇末预告「第 11 章拆解 Data Agent Kit（DAK）」，但正文缺乏 DAK 实质拆解；全书仅在 Ch02、Ch04、Ch09、Ch15 零星提及，且版本信息停留在旧版（v1.2.0），未同步最新官方事实与安全边界。
2. **非 GCP 读者的可移植抓手不足**：DAK 的四个组件中，Agent Skills 与生命周期编排具备高度可移植性，托管 Remote MCP 则是企业自建内部数据网关的绝佳架构蓝图，但此前缺少按「可直接复用 / 需补齐底座 / 参考架构蓝图」分层的系统拆解。
3. **`NL → IR → SQL` 选型边界尚未讲透**：Ch05 虽涉及三种语义载体并用 Wren Engine 做了对照实验，但未系统给出 `NL → IR → SQL` 与 `Knowledge Catalog + Verified Queries` 的适用边界、协同模式及 IR 路径自身的工程治理点。
4. **仓库新旧脉络与一手盲测证据脱节**：仓库已从 R1（6 实验 + `DEMO-01`）演进到 R2（20 项机制实验 + 14 个端到端场景 `S01`–`S14`），且 `S01` 已产出真实盲测与失败案例，但仓库根目录缺少面向数据工程师的总览导读，书稿尚未吸收 S01 一手证据。

---

## 二、缺失内容总清单（Gap Matrix）

| 编号 | 缺失项 | 落点位置 | 当前现状与交付追踪 | 补齐目标 | 优先级 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: |
| **GAP-01** | DAK 事实同步与生态位校准 | `book/chapters/ch02.md`、`book/figures/fig_02_04.svg` | PR #4（`414e352d`、`eb434271`）已同步 DAK 2026-10-09 GA 与 v1.3.0 事实，修复 `fig_02_04.svg` 布局 | 同步至最新核实版本事实（对齐 `dak_fact_sheet.md`）；明确「开发宿主工作台」定位，预告三类可迁移价值 | **P0** | **正文已完成（PR #4）** |
| **GAP-02** | DAK 四大组件拆解与可移植性分层 | `book/chapters/ch11.md`（`11.4.2`、`表 11-3`） | PR #4（`79ba6014`）已完整补齐 | 完整拆解 IDE/CLI 宿主、Remote MCP、Agent Skills、生命周期编排与 NL2SQL；给出可移植性分层矩阵 | **P0** | **正文已完成（PR #4）** |
| **GAP-03** | 企业自建 Remote MCP Gateway 参考蓝图 | `book/chapters/ch11.md`（`11.4.3`） | PR #4（`79ba6014`）已完整补齐并显式标注 `[D1]` | 提炼 Google 托管 Remote MCP 的四大工程范式（无状态 HTTP 网关、上下文头透传、集中审计、细粒度拦截），并补充「`tools/list` 按角色动态裁剪」的企业改进方案 | **P0** | **正文已完成（PR #4）** |
| **GAP-04** | DAK 软硬双层护栏与 403 边界 | `book/chapters/ch12.md`（`12.4.3`、`表 12-2`） | PR #4（`db956b6c`、`eb434271`）已补齐并完成笔误与标签修正 | 补入「Agent Skills 软护栏 vs. IAM 条件（`tool.isReadOnly`/`resource.service`/`tool.name`）+ PAB + Model Armor 硬护栏」对照，落盘三大落地限制与 403 零重试规范 | **P0** | **正文已完成（PR #4）** |
| **GAP-05** | `NL → IR → SQL` 选型标准与双路径协同 | `book/chapters/ch05.md`（`5.3.1` `表 5-1`、`5.4.3`） | PR #4（`fb3c6e0b`）已按解耦体例补齐通用 IR 权衡与双路径选型治理 | 增补选型决策标准、两条路径协同定位（含 Verified Queries 的本质映射）及 IR 路径自身版本/澄清/重述治理要点 | **P1** | **正文已完成（PR #4）** |
| **GAP-06** | 非 GCP 企业最小切入路径 | `book/chapters/ch15.md`（`15.4.2`、`表 15-3`） | PR #4（`db956b6c`、`2ab0b2a3`）已补齐四步渐进落地路径并编号 `表 15-3` | 补充非 GCP 团队落地顺序：优先建设「私有 Skill 仓库 + 内部 Remote MCP Gateway」，再按需叠加语义层与控制面 | **P1** | **正文已完成（PR #4）** |
| **GAP-07** | 仓库根目录数据工程师导读 | `/README.md` | PR #3（`d658a706`）零冲突新增 | 以「用户提一句话 → 生成 SQL → 执行 → 返回」切入，串起全书 15 章、R1（`LAB-01`–`06`）、R2（`LAB-07`–`20` / `DEMO-02`）与端到端场景（`S01`–`S14`） | **P1** | **已交付（PR #3）** |
| **GAP-08** | S01 盲测实证反哺书稿 | `book/chapters/ch03.md`、`ch04.md`、`ch06.md` | 等待 `labs/r2-s01-batch2-preflight` 盲测收口 | 在 S01 Batch 1/2 稳定收口后，将真实 Agent 陌生数仓探查的双轴门禁结果与典型失败模式作为一手证据回填 | **P2** | 待执行 |

---

## 三、核心增量模块详细设计

### 模块 1：DAK 深度拆解与可移植架构（Ch02 / Ch11 / Ch12 / Ch15）

#### 1.1 DAK 四大组件可移植性评估矩阵（写入 Ch11 `11.4.2` / `表 11-3`）
明确回答「脱离 Google Cloud 后，数据团队能从 DAK 带走什么」：

| DAK 组件 | 直接复用度 | 架构模式可移植性 | 脱离 GCP 后的工程落地方式 |
| :--- | :---: | :---: | :--- |
| **Agent Skills（固化规程）** | 高 | **极高** | 保留 `SKILL.md` L1/L2/L3 渐进披露规范，替换底层方言与系统表命令（如 BigQuery → Spark SQL / StarRocks / dbt） |
| **端到端编排与 NL2SQL** | 低 | **编排高 / NL2SQL 低** | 复用「探查 → 建模 → 断言 → 读日志排障 → Git PR」研发闭环；NL2SQL 底座因强依赖云端语义层，需自配语义层或元数据目录 |
| **托管 Remote MCP Servers** | 无（GCP 专属） | **极高（核心参考蓝图）** | 参考无状态 HTTP 网关、上下文头透传、细粒度策略拦截与集中审计，自建企业内部数据平台 MCP Gateway |
| **IDE 扩展 / CLI 插件** | 低 | 中 | 复用 Cursor / VS Code / Claude Code / Codex CLI 等标准宿主，接入企业私有 Skill 仓库与自建 MCP 端点 |

#### 1.2 企业自建无状态 Remote MCP Gateway 参考蓝图（写入 Ch11 `11.4.3`）
围绕 Google 托管 Remote MCP 提炼四项核心工程要点：
* **告别本地 stdio 碎片化**：用集中部署的无状态 Remote HTTP Gateway 替代开发者本机 stdio 进程，消除静态凭证散落、工具版本漂移与审计盲区。
* **协议层上下文透传**：参考 `x-mcp-header` 模式透传租户、项目、环境与业务任务 ID，使网关天然具备路由与追踪能力。
* **统一审计与关联键注入**：在网关层强制绑定 `session_id` / `task_id` / `job_id` 与调用者身份，直接衔接第 13 章观测与成本核算。
* **超越原生的改进点（发现期动态裁剪）**：针对 Google 托管 MCP 当前「`tools/list` 仍可见无权工具、调用期才报 403」的妥协，明确企业自建网关应在 `tools/list` 阶段按角色动态裁剪工具清单，同时节省上下文 Token 并减少模型试探性越权调用。

#### 1.3 软硬双层护栏与三大落地边界（写入 Ch12 `12.4.3` / `表 12-2`）
* **双层护栏对照**：
  * **软护栏（提示与规程层）**：Agent Skills（如 `accidental-data-loss-prevention`），用于推理期收敛操作习惯，但不作为最终安全底线。
  * **硬护栏（平台控制面）**：IAM 条件策略拦截远程 MCP 的 `tools.call` 权限（基于 `tool.isReadOnly`、`resource.service`、`tool.name` 与 OAuth Client ID）+ Principal Access Boundary（PAB）锁死项目边界 + Model Armor 流量安全扫描。
* **生产落地必须规避的三条边界**：
  1. 权限拒绝发生在调用期而非 `tools/list` 发现期，宿主与状态机必须严格执行 **403 零重试与明确降级**。
  2. 该套 IAM 条件属性仅作用于 Google Cloud 官方托管 Remote MCP，对第三方或本地自建 MCP 不生效。
  3. 针对 `resource.service` 与 `tool.name` 的细粒度 IAM 条件需通过 `gcloud` CLI 配置（Web 控制台未完全暴露），须纳入 IaC / GitOps 管控。

---

### 模块 2：`NL → IR → SQL` 架构选型与双路径协同（Ch05 `5.3.1` & `5.4.3`）

在严格维护 `rewrite/decoupled-google-impl` 解耦体例（`5.3.1` 纯通用原理零云厂商词、`5.4.3` 承载产品与开源对照）的前提下，精准补入以下内容：

1. **通用原理层（`5.3.1` / `表 5-1`）**：阐明 `NL → IR → SQL` 工程动机，对比结构化 DSL / JSON IR、逻辑语义 SQL IR 与参数化模板（静态固化 IR）的权衡。
2. **两条路径的工程选型判断标准与协同架构（`5.4.3`）**：
   * **优先 `NL → IR → SQL`（Wren AI MDL / dbt Semantic Layer / LookML / Cube）**：核心指标数量可控（如 < 50 个核心指标）、表间 Join 关系稳定、团队有专人持续维护声明式语义模型文件。
   * **优先 `Knowledge Catalog + 上下文供给 + Verified Queries`**：指标规模大且变化快、多部门存在同名异义口径、重度依赖云端元数据自动发现与血缘治理。
   * **协同定位**：`Knowledge Catalog` 承担资产发现、权限与血缘治理；语义模型 / IR 承担核心指标确定性 SQL 编译；**Verified Queries 本质上就是人工固化的 IR 编译结果**。
3. **IR 路径自身的工程治理闭环（`5.4.3`）**：
   * 语义模型文件的 Git / CI 版本发布与哈希校验（对应 Ch05 半更新陷阱）。
   * `NL → IR` 解析置信度不足或槽位缺失时的澄清路由（对应 Ch06 零计算澄清）。
   * 编译生成 SQL 之后，依然必须复用全书的断流恢复（Ch08）、L1–L6 核验（Ch09）与只追加重述账本（Ch14）。

---

### 模块 3：数据工程师导读与 R2 盲测证据闭环（`/README.md` & Ch03/04/06）

1. **根目录导读（`/README.md`）**：
   * 以数据工程师最熟悉的「提一句话 → 生成 SQL → 执行 → 返回结果」为起点，解释生产环境 10% 深坑与本书控制面的对应关系。
   * 给出三张速览表：R1 离线实验（`LAB-01`–`06` + `DEMO-01`）、R2 机制实验（`LAB-07`–`20` + `DEMO-02`）、端到端工程场景（`S01`–`S14`），并附上按读者角色（只读分析 / 多租户隔离 / 工程变更管道）的按需阅读地图。
2. **一手盲测证据回填（P2）**：
   * 将 `labs/r2-s01-blind-batch1`（以及后续 Batch 2）中真实 Agent 在陌生数仓上的探查日志、双轴评分结果（「问对澄清问题」与「正确卡住正式口径发布」脱节的真实案例）整理为脱敏实证框，回填至 Ch03/Ch04（目录发现边界）与 Ch06（澄清与拒答路由）。

---

## 四、分批实施路线图与分支收敛策略

### 1. 唯一书稿上游基线（已锁定）
* **书稿正文基线**：`rewrite/decoupled-google-impl`（commit `59d49ddfc5c30d906ca4a91f658743a442c8f479`，2026-11-17T08:44:24Z，对应 `backup/v1.3-decoupled-google-impl` / `dev_01`）。该分支是当前仓库最新的书稿版本，已完成全书 5 篇「通用原则 / Google Cloud 实现 / 开源竞品对照」解耦及 `front-matter.md`、`AUDIT_REPORT.md` 同步。
* **辅助校验与事实底稿**：执行 WP1/WP2/WP4 时，从 `revision/r1.2-prompt-kit` 引入 `dak_fact_sheet.md` 作为 DAK 版本、MCP 数量、Skill 数量与 IAM 属性的唯一真相来源，并复用 `rewrite/book-r2` 的事实与格式核验规则做回归检查。
* **零冲突先行**：不触碰任何既有章节文件的交付物（如根路径 `/README.md` 与规划文档）可直接基于 `main` 合并（PR #3）；正文工作包（WP1/WP2）基于 `rewrite/decoupled-google-impl` 在 PR #4 推进。

### 2. 四个可执行工作包（Work Packages）

| 工作包 | 覆盖缺口 | 基底分支 | 主要修改文件 | 交付验收门禁 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **WP1 · DAK 核心章节补齐** | GAP-01 ~ GAP-04、GAP-06 | `rewrite/decoupled-google-impl` (`59d49dd`) | `book/chapters/ch02.md`、`ch11.md`、`ch12.md`、`ch15.md`、`book/figures/fig_02_04.svg`、`book/front-matter.md`、`book/AUDIT_REPORT.md` | ① 全书 DAK 版本与组件事实 100% 一致；② Ch11 包含可移植性矩阵与自建 Remote MCP Gateway 蓝图；③ Ch12 包含软硬双层护栏与 403 边界；④ `front-matter.md` 目录/表索引同步完成 | **正文与审计已完成（PR #4 待同步 `front-matter.md`）** |
| **WP2 · `NL → IR → SQL` 选型补强** | GAP-05 | `rewrite/decoupled-google-impl` (`59d49dd`) | `book/chapters/ch05.md`（`5.3.1`、`5.4.3`）、`book/front-matter.md` | ① 选型标准、协同模式、IR 治理闭环三要素齐全；② 保持通用原理区零云厂商词；③ 与 Ch06/Ch08/Ch14 交叉引用无断链 | **正文与审计已完成（PR #4 待同步 `front-matter.md`）** |
| **WP3 · 仓库总览导读落地** | GAP-07 | `main`（零冲突新增） | `/README.md` | ① 准确映射 R1、R2（20 实验 + 2 演示）与 `S01`–`S14` 场景状态；② 区分「已交付」与「计划中」，不虚标完成态 | **已交付（PR #3 Ready）** |
| **WP4 · S01 盲测实证回填** | GAP-08 | `rewrite/decoupled-google-impl` | `book/chapters/ch03.md`、`ch04.md`、`ch06.md` | ① 每条实证标注固定 commit、样本规模与分母口径；② 与 `labs/r2-s01-*` 冻结证据哈希一致 | 待执行 |

### 3. 全书合流 `main` 前的专项扫尾提醒（历史基线遗留，不阻塞 PR #3 / PR #4）
* **基线 API 版本校准（源自 `rewrite/book-r2` 事实台账）**：`ch11.md` 原基线（现顺延为 `11.4.4`）仍提及 ADK `SequentialAgent` / `ParallelAgent` / `LoopAgent` 与 `A2A v0.3`；在将 `rewrite/decoupled-google-impl` 总装合回 `main` 前，建议安排一次独立的 API 事实扫尾，统一对照 `rewrite/book-r2` 的 `ledger/key_facts.md`（如 ADK 原语弃用状态、A2A v1.0、CA API `big_query_max_billed_bytes` 等）完成最终对齐。

### 4. 通用质量红线
* **证据分级纪律**：严格区分 Google 官方公开契约 `[G1/G2]`、本地可复跑实证 `[X1]`、作者参考架构设计 `[D1]` 与待观察项 `[U]`；企业自建 Remote MCP Gateway 与 `tools/list` 动态裁剪必须明确标注为 `[D1]`，不得与 Google 原生行为混淆。
* **自动化回归校验**：所有章节修订完成后，须跑通事实与格式校验脚本（参考 `rewrite/book-r2` 的 `check_r2.py` 规则集），确保无新增断链、无事实回退、无制作痕迹残留。
