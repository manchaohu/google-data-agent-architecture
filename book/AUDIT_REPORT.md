# 《Google Data Agent 架构解析》全书事实性与一致性审计报告

> **审计范围**：`manchaohu/google-data-agent-architecture` 仓库全书稿（覆盖 `main` 分支 R1.1 基线与 `rewrite/decoupled-google-impl` 分支五篇十五章完整重构稿，以及 `demos/labs-r1/` 配套代码实验）。  
> **审计重点**：
> 1. **第一阶段（事实性与跨章一致性审计）**：Google Cloud 产品接口字段名与协议契约准确性、状态枚举一致性、SQL/代码片段语义严谨性、跨章节时间线与基准数值一致性，以及目录索引完整性；
> 2. **第二阶段（全书详略程度与叙事密度统一性审计）**：对比第一～五篇各章的信息密度、规格表格完整性、协议载荷细节与开源竞品对照深度，补齐第三篇（第 6～9 章）与第四篇（第 10～13 章）的工程厚度。

---

## 一、 审计结论总览

本次全书审计共识别并核实 **9 项技术事实性偏差（`FACT-01` 至 `FACT-09`）**、**4 项跨章结构及配套一致性问题（`CONS-01` 至 `CONS-04`）**，以及 **1 项跨篇详略密度失衡问题（`DENSITY-01`）**：

* **针对 `rewrite/decoupled-google-impl` 分支**：所有发现的事实性错误（`FACT-01` ~ `FACT-08`）、跨章一致性问题（`CONS-01` ~ `CONS-02`）以及第三、四篇详略密度偏薄问题（`DENSITY-01`）**已全部在同分支完成源码级修复与深度扩写并提交验证**；所有 25 张引用架构图路径（`../figures/fig_XX_XX.svg`）均 100% 匹配存在；所有基准数值（Q2 净额 `270.00 元`、Q3 含税毛额 `260.00 元`、折后未扣退额 `250.00 元`、跨期退款 `20.00 元`、真实净额 `230.00 元`、环比 `-40.00 元` / `-14.81%`、分产品 A `-10` / B `-80` / C `+50`）全书 15 章零误差一致。
* **针对 `main` 分支（R1.1 原稿基线）**：梳理出 4 处残留的事实与逻辑硬伤（见 `FACT-05`、`FACT-09` 与 `CONS-03`），供合并分支或维护基线时对照清理。

---

## 二、 Google Cloud 接口契约与技术事实核查明细（`FACT-01` ~ `FACT-09`）

| 编号 | 涉及章节 | 严重等级 | 审计发现的事实性错误 / 偏差 | 权威契约依据与修正方案 | 修复状态 |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **`FACT-01`** | 第 3 章 `3.2.2` / `3.5.2` | **高** | Knowledge Catalog REST v1 `entries.patch` 写入接口的切面选择器参数误写为 `aspectTypes` | `aspectTypes` 仅用于读取过滤；写入更新接口 `entries.patch` 的官方字段名为 **`aspectKeys`**（格式 `aspect_type_id@path`），已修正 | **已修复** |
| **`FACT-02`** | 第 4 章 `4.4.2` / `4.5.1` | **高** | `lookupContext` REST v1 请求 JSON 将资源列表字段误写为 `"resources"`，且元素使用了 `//bigquery.googleapis.com/...` 链接名 | 官方字段名为 **`"resourceNames"`**（单次上限 `<= 10` 项），元素需采用标准目录 Entry 资源路径 `projects/{p}/locations/{l}/entryGroups/.../entries/...`，已修正 | **已修复** |
| **`FACT-03`** | 第 6 章 `6.4.2` / `6.5.3` | **高** | `ChatRequest` 请求 JSON 将 `"options": {"analysis": {"python": {"enabled": false}}}` 嵌套在 `"inlineContext"` 内部 | 在 Conversational Analytics API `projects.locations.chat` 契约中，**`options`（`ConversationOptions`）为 `ChatRequest` 顶层字段**，与 `parent`、`messages`、`inlineContext` 平级，已修正 | **已修复** |
| **`FACT-04`** | 第 7 章 `7.4.2` / `7.5.2` | **中** | 将 `generatedSql`、`bigQueryJob` 与 `DataResult` 简写为 `SystemMessage` / `DataMessage` 的平铺顶层属性 | 明确 `SystemMessage` 通过联合体子事件 **`data`（`DataEvent`）** 承载 `generatedSql`、`bigQueryJob` 与 `result`（`DataResult`），并注明 BigQuery 连接器已于 `2026-02-11` 移除独立 `schema` 流消息 | **已修复** |
| **`FACT-05`** | 第 10 章 `10.4.2`（及 `main` 第 8 章） | **高** | Dataform `dependOnDependencyAssertions: true` 断言失败后下游被阻断节点的状态枚举误写为 `SKIPPED` | Dataform `WorkflowInvocationAction.State` 官方枚举中，因前置依赖失败被阻断的下游节点状态为 **`DISABLED`**，已修正 | **已修复** |
| **`FACT-06`** | 第 10 章 `10.2.3` / `10.4.2` | **高** | 笼统表述“所有 `CompilationResult` 在 24 小时后过期失效”，未区分开发工作区与生产 `ReleaseConfig` | 明确限定 `24 小时` 过期限制仅适用于基于**开发工作区（`Workspace`）**直接编译的临时产物，已修正 | **已修复** |
| **`FACT-07`** | 第 10 章 `10.5.1` | **中** | `dws_daily_net_sales.sqlx` 示例中 `dedup_refunds` 未过滤退款更新水位，且易让人误解复杂恒等式可写在 `config.assertions` 快捷配置中 | 补充 `order_refunds` 的 `90 天` 增量水位过滤，并明确复杂恒等式由独立 `type: "assertion"` `.sqlx` 文件承载 | **已修复** |
| **`FACT-08`** | 第 11 章 `11.4.1` / `11.4.2` | **中** | A2A `AgentCard` 发现路径仅写了早期 `/.well-known/agent.json`，未同步 `A2A v0.3` 标准路径 | 更新为标准发现路径 **`/.well-known/agent-card.json`**（注明兼容早期 `agent.json`） | **已修复** |
| **`FACT-09`** | 第 13 章 `13.4.2`（及 `main` 13/15 章） | **中** | 出现“按 `parent_job_id IS NULL` 或排除 `SCRIPT` 父作业汇总计算底层作业用量（`10 + 20 + 5 = 35`）”的逻辑互斥表述 | 顶层 `SCRIPT` 父作业的 `parent_job_id` 本身即为 `NULL`，子作业则为 `NOT NULL`；已统一修正为**排除 `statement_type != 'SCRIPT'` 父作业汇总行** | **已修复** |

---

## 三、 全书详略程度与叙事密度统一性审计（`DENSITY-01`）

### 3.1 审计发现

在对全书五篇十五章进行逐章定量与定性密度对比时，发现**第三篇（第 6～9 章）与第四篇（第 10～13 章）**存在明显的“前重后轻”落差：

* **定量差距**：第一篇单章平均 `39.3 KB`、第二篇单章平均 `30.4 KB`；而第三篇单章平均仅 `23.1 KB`（其中第 9 章低至 `18.2 KB`）、第四篇单章平均仅 `22.0 KB`（第 11 章低至 `21.0 KB`）。
* **定性缺口**：第三、四篇在架构权衡节（`X.3`）普遍缺少深入的选型解析子节，同时缺少关键工程规格表与契约载荷示例（例如第 6 章缺少 `TaskContract` 字段级规格表；第 7 章缺少双层执行证据图建模；第 8 章缺少七类异常根因路由矩阵与跨产品句柄关联表；第 9 章缺少 L1–L6 校验输入/规则/阻断码总表与 `Query Memory` 五项准入防火墙；第 10 章缺少四级工程凭证规范表；第 11 章缺少五层决策所有权矩阵与 MCP Toolbox `tools.yaml` 契约示例；第 12 章缺少选型深度解析与 IAM 角色映射；第 13 章缺少四面观测记录表与 `INFORMATION_SCHEMA.JOBS` 去重归因 SQL 示例）。

### 3.2 扩写与对齐结果

已在 `rewrite/decoupled-google-impl` 分支对第三篇（第 6～9 章）与第四篇（第 10～13 章）完成同等工程深度重写，补齐全部规格矩阵、协议契约载荷与选型深度剖析，使全书 15 章的详略厚度与工程严谨度达到高度统一。

---

## 四、 跨章节结构、元信息与配套代码一致性核查（`CONS-01` ~ `CONS-04`）

| 编号 | 检查维度 | 审计发现与评估结论 | 处理措施 |
| :--- | :--- | :--- | :--- |
| **`CONS-01`** | 目录索引与正文对齐 | 重构全部 5 篇导读与 15 章自然工程标题及开源竞品对照后，同步更新 `book/README.md` | 已同步更新 `book/README.md` 总目录与阅读说明 |
| **`CONS-02`** | 跨章节时间线一致性 | 第 6 章（`2026-11-16`）查询 Q3 为关账后状态，第 14 章（`2026-10-02`）演示季末未关账初步交付 `r1` 至 `10-05` 关账修订 `r2` | 已在 `ch14.md` `14.5.1` 开头补齐显式时间轴回溯锚点说明 |
| **`CONS-03`** | `main` 原稿硬伤对照 | `main` 分支中引用了缺乏公开实测依据的第三方插件具体小版本号（`DAK v1.2.0`），且存在大量内部研究编号（`DA-003`～`DA-018`）与审计编号（`R1-01`～`R1-07`）干扰主线阅读 | 改写版已剥离无依据小版本号并将内部编号转化为通俗工程语言 |
| **`CONS-04`** | 配套实验 `demos/labs-r1/` 对齐度 | 核查 `contracts.py`、`runtime.py` 与 `LAB-01`～`LAB-06`、`DEMO-01`，所有核心原语名称、状态枚举及基准金额（`270 -> 230`、`250 -> 230`）与全书 100% 一致 | 无需修改，保持完全对齐 |

---

## 五、 架构图引用完整性核查表（全书 25 张 SVG 资产）

经逐章核对 `book/figures/` 目录，全书引用的全部架构图路径均真实存在且编号一一对应：

* **第 1 章**：`../figures/fig_01_01.svg`（双轨边界与四道人工裁决门禁拓扑图）
* **第 2 章**：`../figures/fig_02_01.svg` ～ `../figures/fig_02_04.svg`（六平面参考架构及三条产品路径映射图）
* **第 3 章**：`../figures/fig_03_01.svg`、`../figures/fig_03_02.svg`（Knowledge Catalog 元模型与 `Context set` 覆盖层架构图）
* **第 4 章**：`../figures/fig_04_01.svg`（动态资源发现后读取与五路异常分流图）
* **第 5 章**：`../figures/fig_05_01.svg`（五层计算契约、不可变发布包门禁与五元组缓存隔离图）
* **第 6 章**：`../figures/fig_06_01.svg`（`TaskContract` 初始化、多口径澄清与修订演进状态机）
* **第 7 章**：`../figures/fig_07_01.svg`（流式消息解码、BigQuery 作业回查与分页补齐证据链图）
* **第 8 章**：`../figures/fig_08_01.svg`（跨层状态分离映射与断连/超时幂等恢复时序图）
* **第 9 章**：`../figures/fig_09_01.svg`（六层递进核验漏斗图）
* **第 10 章**：`../figures/fig_10_01.svg`、`../figures/fig_10_02.svg`（Dataform 五大工程对象生命周期与 WAP 发布架构图）
* **第 11 章**：`../figures/fig_11_01.svg`、`../figures/fig_11_02.svg`（五层协作协议拓扑与跨安全域 A2A 协同图）
* **第 12 章**：`../figures/fig_12_01.svg`、`../figures/fig_12_02.svg`（严格 `actAs` 权限校验门禁与间接提示词注入双层阻断网关）
* **第 13 章**：`../figures/fig_13_01.svg`、`../figures/fig_13_02.svg`（三层联合遥测架构与四面可观测及 FinOps 成本归因图）
* **第 14 章**：`../figures/fig_14_01.svg`、`../figures/fig_14_02.svg`（三轴正交分离演进图与 `RevisionLedger` 状态机）
* **第 15 章**：`../figures/fig_15_01.svg`（双业务主线与六平面原生采纳 vs. 企业自建全景分工图）
