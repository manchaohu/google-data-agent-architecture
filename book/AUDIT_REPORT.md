# 《Google Data Agent 架构解析》全书事实性与一致性审计报告

> **审计范围**：`manchaohu/google-data-agent-architecture` 仓库全书稿（覆盖 `main` 分支 R1.1 基线、`rewrite/decoupled-google-impl` 书稿基线及 `feat/wp1-wp2-dak-and-ir-gaps` WP1/WP2 增量分支的书前页、五篇导读、十五章正文、`README.md` 及 `demos/labs-r1/` 配套代码实验）。  
> **审计阶段**：
> 1. **第一阶段（事实性与跨章一致性审计）**：核查 Google Cloud 产品接口字段名与协议契约准确性、状态枚举一致性、SQL/代码片段语义严谨性及跨章节时间线与基准数值一致性；
> 2. **第二阶段（全书详略程度与叙事密度统一性审计）**：对比第一～五篇各章信息密度，补齐第三篇（第 6～9 章）与第四篇（第 10～13 章）的工程规格表与代码契约；
> 3. **第三阶段（全书系统性收敛审计）**：逐项核查体例解耦纯度、全部 25 张 SVG 资产引用、以及书前页 `book/front-matter.md` 总目录与图表索引对齐；
> 4. **第四阶段（WP1 / WP2 增量补齐与跨章小节/表号一致性审计）**：核查 Draft PR #4（`feat/wp1-wp2-dak-and-ir-gaps`）对 `ch02`/`ch05`/`ch11`/`ch12`/`ch15` 及 `fig_02_04.svg` 的增量改动，验证 DAK v1.3.0 事实对齐、`NL → IR → SQL` 原理纯度、顺延小节号交叉引用完整性及表号连续性。

---

## 一、 审计结论总览

历经四轮系统性全书审计，所有在 `rewrite/decoupled-google-impl` 基线及 `feat/wp1-wp2-dak-and-ir-gaps` 增量分支上识别出的技术事实偏差、跨篇详略落差、WP1/WP2 排版与引用细节**均已完成源码级修复与复核**：

| 审计维度 | 检查项与覆盖范围 | 发现问题与修复结果 | 最终审计结论 |
| :--- | :--- | :--- | :---: |
| **1. 技术事实与接口契约** | 全书 15 章及配套实验（`FACT-01` ~ `FACT-09`） | 修正 `entries.patch`（`aspectKeys`）、`lookupContext`（`resourceNames`）、`ChatRequest.options` 顶层位置、`SystemMessage.data` 联合体、Dataform `DISABLED` 状态、`Workspace` `CompilationResult` 24 小时过期边界、A2A `/.well-known/agent-card.json` 及 `INFORMATION_SCHEMA.JOBS` 排除 `SCRIPT` 父作业规则 | **全部通过（9/9 已修复）** |
| **2. 结构体例与解耦纯度** | 全部 5 篇导读与 15 章正文（`DECOUPLE-01`） | 15 章前半部分（`X.1–X.3`）100% 剥离云厂商术语与零散举例（含 `ch05.md` `5.3.1` 新增 IR 权衡区零云厂商词）；13 个强产品映射章单设 `X.4` 剖析 Google 设计哲学、核心技术实现与开源竞品深度对照；第 9、15 章保持跨云普适纯通用治理；全部章节末尾 `X.5` 统一实战演练 | **全部通过（100% 达标）** |
| **3. 跨篇详略与叙事密度** | 第一至五篇全书 15 章（`DENSITY-01`） | 扩写补齐第三篇（第 6～9 章）与第四篇（第 10～13 章）全部工程规格表、协议载荷与选型解析，消除“前重后轻”落差 | **全部通过（15/15 均衡）** |
| **4. 书前页与总目录同步** | `book/front-matter.md`、`book/README.md` 与 `ch01–ch15`（`SYNC-01` / `CONS-01`） | 基线 `59d49ddf` 已完成 `book/front-matter.md`（`0.1–0.5`）重构对齐；WP1/WP2 新增与顺延小节（`11.4.2–11.4.5`、`12.4.3–12.4.4`、`15.4.1–15.4.2`）及新增表号（`表 5-1`、`表 11-3`、`表 12-2`、`表 15-3`）需在合并前同步补录至 `book/front-matter.md` `0.4` 与 `0.5.2` | **基线已对齐（WP1/WP2 增量索引待同步）** |
| **5. 基准数值、时间线与图库** | 全书 25 张 SVG 资产、`demos/labs-r1/` 与全书基准算例（`CONS-02` / `CONS-04`） | 25 张 SVG 路径与正文编号一一对应；`fig_02_04.svg` 同步 DAK v1.3.0 并加宽 `node_CLOUD` 至 `480.0` 消除溢出；基准算例（`270 -> 230`、`250 -> 230`、`-40 / -14.81%`、`35 槽位秒`、`0.60 元/次`）及时间线全书零误差一致 | **全部通过（100% 一致）** |
| **6. WP1 / WP2 增量补齐与引用核查** | `ch02`/`ch05`/`ch11`/`ch12`/`ch15`、`fig_02_04.svg` 与全书交叉引用（`WP1-WP2-01`） | 完成 `GAP-01`–`GAP-06` 事实核验（DAK 2026-10-09 GA、v1.3.0 15 MCP / 41 Skills / `hooks.json` / 个人 IAM）、修复 `ch12.md` `12.4.4`“三重阻断”笔误、清除标题行证据标签、补齐 `表 15-3` 编号并确认全书 15 章零失效小节引用；同步校准本报告 `FACT-08` 节号至 `11.4.4` | **全部通过（正文零缺陷）** |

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
| **`FACT-07`** | 第 10 章 `10.5.1` | **中** | `dws_daily_net_sales.sqlx` 示例中 `dedup_refunds` 未过滤退款更新水位，且易让人误解复杂代数恒等式可写在 `config.assertions` 快捷配置中 | 补充 `order_refunds` 的 `90 天` 增量水位过滤，并明确复杂恒等式由独立 `type: "assertion"` `.sqlx` 文件承载 | **已修复** |
| **`FACT-08`** | 第 11 章 `11.4.1` / `11.4.4` | **中** | A2A `AgentCard` 发现路径仅写了早期 `/.well-known/agent.json`，未同步 `A2A v0.3` 标准路径 | 更新为标准发现路径 **`/.well-known/agent-card.json`**（注明兼容早期 `agent.json`）；WP1 新增 `11.4.2`/`11.4.3` 后，原 `11.4.2` 顺延为 `11.4.4` | **已修复** |
| **`FACT-09`** | 第 13 章 `13.4.2`（及 `main` 13/15 章） | **中** | 出现“按 `parent_job_id IS NULL` 或排除 `SCRIPT` 父作业汇总计算底层作业用量（`10 + 20 + 5 = 35`）”的逻辑互斥表述 | 顶层 `SCRIPT` 父作业的 `parent_job_id` 本身即为 `NULL`，子作业则为 `NOT NULL`；已统一修正为**保留 `statement_type != 'SCRIPT'`（排除 `SCRIPT` 父作业汇总行）** | **已修复** |

---

## 三、 跨章节结构、书前页同步与细节规范核查（`SYNC-01`、`TABLE-01` & `WP1-WP2-01`）

| 编号 | 检查维度 | 审计发现与评估结论 | 处理措施 |
| :--- | :--- | :--- | :--- |
| **`SYNC-01`** | 书前页 `book/front-matter.md` 同步 | 基线 `59d49ddf` 已完成 R1.1 → 重构稿全量同步；WP1/WP2 在 `ch05`、`ch11`、`ch12`、`ch15` 中新增/顺延了 `11.4.2–11.4.5`、`12.4.3–12.4.4`、`15.4.1–15.4.2` 与 `表 5-1`、`表 11-3`、`表 12-2`、`表 15-3` | 合并 PR #4 前需按 WP1/WP2 增量索引清单同步刷新 `book/front-matter.md` `0.4` 总目录与 `0.5.2` 核心表索引 |
| **`CONS-01`** | `book/README.md` 与正文对齐 | 重构全部 5 篇导读与 15 章自然工程标题及开源竞品对照后，同步更新 `book/README.md` | 已同步更新 `book/README.md` 总目录与阅读说明（WP1/WP2 未改变章级标题，保持完全对齐） |
| **`CONS-02`** | 跨章节时间线一致性 | 第 6 章（`2026-11-16`）查询 Q3 为关账后状态，第 14 章（`2026-10-02`）演示季末未关账初步交付 `r1` 至 `10-05` 关账修订 `r2` | 已在 `ch14.md` `14.5.1` 开头补齐显式时间轴回溯锚点说明 |
| **`CONS-03`** | `main` 原稿硬伤对照与 DAK 事实校准 | `main` 分支中引用了过时插件版本号（`DAK v1.2.0`）及大量内部研究编号（`DA-003`～`DA-018`、`R1-01`～`R1-07`） | 重构基线已剥离内部编号；WP1 进一步基于 `dak_fact_sheet.md` 将 `ch02`/`fig_02_04`/`ch11`/`ch12`/`ch15` 统一校准为 **DAK 2026-10-09 GA & `data-agent-kit-plugin` v1.3.0**（15 MCP / 41 Skills / `hooks.json` / 开发者个人 IAM） |
| **`CONS-04`** | 配套实验 `demos/labs-r1/` 对齐度 | 核查 `contracts.py`、`runtime.py` 与 `LAB-01`～`LAB-06`、`DEMO-01`，所有核心原语名称、状态枚举及基准金额（`270 -> 230`、`250 -> 230`）与全书 100% 一致 | 无需修改，保持完全对齐 |
| **`TABLE-01`** | 章内局部表格标题命名风格与连续性 | 全书逐章核查确认所有带编号表格均严格单调递增、无重号或断号（`ch05`: `表 5-1`；`ch11`: `表 11-1`～`表 11-3`；`ch12`: `表 12-1`～`表 12-2`；`ch15`: `表 15-1`～`表 15-3`）；局部对比表沿用小节标题直接引出（未加 `表 X-Y`），不影响阅读 | 已补齐 `ch15.md` `15.4.2` `表 15-3` 编号并统一 `表 11-3` 加粗格式；后续排版出版转换（如转 LaTeX/EPUB）时可按需对无编号表统一自动编号 |
| **`WP1-WP2-01`** | WP1 / WP2 增量改动跨章引用与质量收敛 | 逐章扫描 `ch01`–`ch15`、`part-01`–`part-05` 与 `AUDIT_REPORT.md`：确认 `ch02`→`11.4.2/11.4.3/12.4.3/15.4.2`、`ch11`→`12.4.3/11.4.3`、`ch12`→`11.4.3`、`ch15`→`5.3.1/5.4.3/11.4.2/11.4.3` 全部交叉引用闭合，全书正文无残留旧 `11.4.2/11.4.3/12.4.3` 失效引用；仅本报告 `FACT-08` 残留旧节号 `11.4.2` | 已完成 `fig_02_04.svg` `node_CLOUD` 拓宽（`342 -> 480`）、`ch12.md` `12.4.4`“三重阻断”笔误修复、移除 Markdown 标题行内嵌证据标签、`ch02`/`ch15` 文风收敛及 `FACT-08` 节号同步 |

---

## 四、 架构图引用完整性核查表（全书 25 张 SVG 资产）

经逐章核对 `book/figures/` 目录，全书引用的全部 25 张架构图路径均真实存在且编号一一对应：

* **书前页**：`figures/fig_00_01.svg`（四类核心读者角色的分层阅读路径与全书五篇十五章导航图）
* **第 1 章**：`../figures/fig_01_01.svg`（双轨边界与四道人工裁决门禁拓扑图）
* **第 2 章**：`../figures/fig_02_01.svg` ～ `../figures/fig_02_04.svg`（六平面参考架构及三条产品路径映射图；其中 `fig_02_04.svg` 已同步 DAK v1.3.0 事实、校准副标题节号 `2.4.3` 并加宽底部 `node_CLOUD` 节点至 `480.0` 消除文本溢出）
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
