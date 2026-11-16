# 《Google Data Agent 架构解析》全书事实性与一致性审计报告

> **审计范围**：`manchaohu/google-data-agent-architecture` 仓库全书稿（覆盖 `main` 分支 R1.1 基线与 `rewrite/part-05-readability` 分支五篇十五章完整重构稿，以及 `demos/labs-r1/` 配套代码实验）。  
> **审计重点**：Google Cloud 产品接口字段名与协议契约准确性、状态枚举一致性、SQL/代码片段语义严谨性、跨章节时间线与基准数值一致性，以及目录索引完整性。

---

## 一、 审计结论总览

本次全书审计共识别并核实 **9 项技术事实性偏差（`FACT-01` 至 `FACT-09`）** 与 **4 项跨章结构及配套一致性问题（`CONS-01` 至 `CONS-04`）**：

* **针对 `rewrite/part-05-readability` 分支（重构可读版）**：审计发现的 `FACT-01` 至 `FACT-08` 以及 `CONS-01`、`CONS-02` **已全部在同分支完成源码级修复并提交验证**；所有 25 张引用架构图路径（`../figures/fig_XX_XX.svg`）均 100% 匹配存在；所有基准数值（Q2 净额 `270.00 元`、Q3 含税毛额 `260.00 元`、折后未扣退额 `250.00 元`、跨期退款 `20.00 元`、真实净额 `230.00 元`、环比 `-40.00 元` / `-14.81%`、分产品 A `-10` / B `-80` / C `+50`）全书 15 章零误差一致。
* **针对 `main` 分支（R1.1 原稿基线）**：梳理出 4 处残留的事实与逻辑硬伤（见 `FACT-05`、`FACT-09` 与 `CONS-03`），供合并分支或维护基线时对照清理。

---

## 二、 Google Cloud 接口契约与技术事实核查明细（`FACT-01` ~ `FACT-09`）

| 编号 | 涉及章节 | 严重等级 | 审计发现的事实性错误 / 偏差 | 权威契约依据与修正方案 | 修复状态 |
| :--- | :--- | :---: | :--- | :--- | :---: |
| **`FACT-01`** | 第 3 章 `3.2.2` / `3.4.2` | **高** | 将 Knowledge Catalog REST v1 `entries.patch` 的切面选择器参数误写为 `aspectTypes` | `aspectTypes` 属于读取接口过滤参数；写入更新接口 `entries.patch` 的官方字段名为 **`aspectKeys`**（格式 `aspect_type_id@path`） | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-02`** | 第 4 章 `4.4.1` | **高** | `lookupContext` REST v1 请求 JSON 示例将资源列表字段误写为 `"resources"`，且混用了 `//bigquery.googleapis.com/...` 链接名而非目录 Entry 路径 | 官方 REST v1 请求字段名为 **`"resourceNames"`**（单次上限 `<= 10` 项），元素需采用 `projects/{p}/locations/{l}/entryGroups/.../entries/...` 标准路径 | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-03`** | 第 6 章 `6.4.3` | **高** | `ChatRequest` 请求 JSON 示例将 `"options": {"analysis": {"python": {"enabled": false}}}` 嵌套在了 `"inlineContext"` 内部 | 在 Conversational Analytics API `projects.locations.chat` 契约中，**`options`（`ConversationOptions`）为 `ChatRequest` 顶层字段**，与 `parent`、`messages`、`inlineContext` 平级 | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-04`** | 第 7 章 `7.2.2` / `7.4.2` | **中** | 将 `generatedSql`、`bigQueryJob` 与 `DataResult` 简写为 `SystemMessage` / `DataMessage` 的平铺顶层属性，忽略了中间子事件容器 | 在 `Message` 契约中，`SystemMessage` 通过联合体子消息 **`data`（`DataEvent`）** 承载 `generatedSql`、`bigQueryJob` 与 `result`（`DataResult`），且 BigQuery 连接器已于 `2026-02-11` 移除独立 `schema` 流消息 | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-05`** | 第 10 章 `10.2.3`（及 `main` 第 8 章） | **高** | 将 Dataform `dependOnDependencyAssertions: true` 断言失败后下游被阻断动作节点的状态枚举误写为 `SKIPPED` | Dataform `WorkflowInvocationAction.State` 官方枚举中，因前置依赖失败被阻断的下游节点状态为 **`DISABLED`**（非 `SKIPPED`） | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-06`** | 第 10 章 `10.2.3` 表 10-1 | **高** | 笼统表述“所有 `CompilationResult` 在 24 小时后过期失效”，未区分开发工作区编译与生产 `ReleaseConfig` 编译 | `24 小时` 自动过期限制仅适用于基于**开发工作区（`Workspace`）**直接创建的临时 `CompilationResult`；生产 `ReleaseConfig` 编译产物遵循发布配置保留策略 | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-07`** | 第 10 章 `10.4.1` | **中** | `dws_daily_net_sales.sqlx` 示例中 `dedup_refunds` 未限定增量水位过滤窗口，且易让人误解复杂代数恒等式可写在 `config.assertions` 快捷配置中 | 补充 `order_refunds` 的 `90 天` 更新水位过滤，并明确复杂恒等式校验由独立 `type: "assertion"` `.sqlx` 文件承载 | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-08`** | 第 11 章 `11.2.1` / `11.3.1` | **中** | 仅列出了早期 A2A 发现路径 `/.well-known/agent.json`，未同步标注 `A2A v0.3` 规范标准路径 | 更新为 **`/.well-known/agent-card.json`**（同时注明兼容早期 `/.well-known/agent.json` 路径） | **已修复**（`rewrite/part-05-readability`） |
| **`FACT-09`** | `main` 分支 第 13 章 & 第 15 章 | **中** | `main` 分支出现“按 `parent_job_id IS NULL` 或排除 `SCRIPT` 父作业汇总计算底层作业用量（如 `10 + 20 + 5 = 35`）”的逻辑互斥表述 | 顶层 `SCRIPT` 父作业的 `parent_job_id` 本身即为 `NULL`，而子作业（`10`、`20`）的 `parent_job_id` 非空；正确规则为**排除 `statement_type = 'SCRIPT'` 父作业汇总行** | 改写版已修复；`main` 需同步清理 |

---

## 三、 跨章节结构、元信息与配套代码一致性核查（`CONS-01` ~ `CONS-04`）

| 编号 | 检查维度 | 审计发现与评估结论 | 处理措施 |
| :--- | :--- | :--- | :--- |
| **`CONS-01`** | 目录索引与正文对齐 | `rewrite/part-05-readability` 重构了全部 5 篇导读与 15 章四段式标题后，`book/README.md` 仍指向旧版标题 | 已同步更新 `book/README.md` 总目录与四段式阅读说明 |
| **`CONS-02`** | 跨章节时间线一致性 | 第 6 章（`2026-11-16`）查询 Q3 为关账后状态，第 14 章（`2026-10-02`）演示季末未关账初步交付 `r1` 至 `10-05` 关账修订 `r2` | 已在 `ch14.md` `14.4.1` 开头补齐显式时间轴回溯锚点说明 |
| **`CONS-03`** | `main` 原稿硬伤对照 | `main` 分支中引用了缺乏公开实测依据的第三方插件具体小版本号（`DAK v1.2.0`），且存在大量内部研究编号（`DA-003`～`DA-018`）与审计编号（`R1-01`～`R1-07`）干扰主线阅读 | 改写版已剥离无依据小版本号并将内部编号转化为通俗工程语言 |
| **`CONS-04`** | 配套实验 `demos/labs-r1/` 对齐度 | 核查 `contracts.py`、`runtime.py` 与 `LAB-01`～`LAB-06`、`DEMO-01`，所有核心原语名称、状态枚举及基准金额（`270 -> 230`、`250 -> 230`）与全书 100% 一致 | 无需修改，保持完全对齐 |

---

## 四、 架构图引用完整性核查表（全书 25 张 SVG 资产）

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
