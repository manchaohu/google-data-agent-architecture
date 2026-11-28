# 《Google Data Agent 架构解析》：书稿、离线实验与工程场景仓库

> **核心命题**：大模型负责把自然语言翻译成查询意图或工程草稿，但**「口径对不对」「权限越没越界」「断流怎么恢复」「结果可不可信」「历史数字能不能重算」**，必须 100% 交给**确定性的工程控制面**来兜底。

---

## 一、数据工程师视角：为什么「提一句话 → 生成 SQL」在生产环境不够用

在原型阶段，Data Agent 的链路看似极简：

```text
用户说："Q3 净销售额是多少？"
           ↓
     Agent 生成 SQL
           ↓
     数据引擎执行
           ↓
     返回数字给用户
```

这条链路在 **90% 的演示场景** 下都能跑通；而本仓库的 15 章书稿、R1/R2 机制实验与 14 个端到端工程场景，全部瞄准生产环境里**另外 10% 足以让人掉进深坑的真实失效**：

```text
用户说："Q3 净销售额是多少？"
           ↓
    【Ch06】     这句话到底在问什么？缺周期或有歧义时必须零计算澄清
           ↓
    【Ch03–04】  去哪找「净销售额」的定义、表关系与 1:N 预聚合规则？
           ↓
    【Ch05】     口径升级了，旧模板和旧缓存怎么隔离？（含 NL → IR → SQL 取舍）
           ↓
    【Ch07】     SQL 执行中流式消息怎么解析？分页截断怎么办？
           ↓
    【Ch08】     网断了或进程崩溃怎么办？先凭 Job ID 对账，绝不盲目重试
           ↓
    【Ch09】     SQL 跑完（DONE）不等于业务正确，如何过 L1–L6 六层核验？
           ↓
    【Ch10–12】  如果诉求从「只读查数」变成「改表/写管道」，如何做沙箱编译与权限纵深防御？
           ↓
    【Ch13–14】  月底账单翻倍怎么归因？上周 25000 这周 23000 怎么可重述？
```

---

## 二、仓库结构与活跃分支地图

### 目录导航（`main` 分支）

| 目录 / 文件 | 内容与定位 | 当前状态 |
| :--- | :--- | :---: |
| [`book/`](book/README.md) | 全书 15 章正文（`front-matter.md`、5 篇、`ch01`–`ch15`、SVG 图表）与增补总规划 | R1.1 已入库；最新解耦版与 WP1/WP2 增量在专题分支 |
| [`demos/labs-r1/`](demos/labs-r1/README.md) | R1 纯离线可复跑实验（Python + DuckDB 兼容层/SQLite，0 云端 API 调用，含 6 个机制实验 + 1 个串联演示） | **已交付并验收通过** |
| [`experiments/`](experiments/EXPERIMENT_PLAN.md) | R2 规划文档：[20 项机制实验](experiments/EXPERIMENT_PLAN.md)、[14 个端到端工程场景](experiments/SCENARIO_PORTFOLIO.md)、[Cloud Agent 执行工作包](experiments/CLOUD_AGENT_EXECUTION_PLAN.md) | 规划已入库；`S01` 在专题分支推进 |
| [`experiments/DAK_OFFLINE_EXPERIMENT_PLAN.md`](experiments/DAK_OFFLINE_EXPERIMENT_PLAN.md) | Data Agent Kit 离线实验计划（DAK-01~09）与冻结快照 [`experiments/dak/fixtures/`](experiments/dak/fixtures/README.md) | 规划与快照已入库，实现待派发 |
| [`book/planning/DAK_AND_IR_GAP_MASTER_PLAN.md`](book/planning/DAK_AND_IR_GAP_MASTER_PLAN.md) | DAK 深度拆解、企业自建 Remote MCP Gateway 蓝图与 `NL → IR → SQL` 增补总规划 | 随 PR #3 交付 |

### 核心专题分支说明

| 分支 | 职责与最新进展 |
| :--- | :--- |
| `main` | 稳定基线（R1.1 书稿 + R1 实验源码 + R2 规划文档） |
| `rewrite/decoupled-google-impl` | **当前唯一书稿上游基线**（commit `59d49dd`，与 `backup/v1.3-decoupled-google-impl` / `dev_01` 同步）：已完成全书 5 篇「通用架构原则 / Google Cloud 实现 / 开源竞品对照（Wren AI、dbt Core、OpenMetadata、Iceberg）」解耦 |
| `feat/wp1-wp2-dak-and-ir-gaps` | 基于 `rewrite/decoupled-google-impl` 的 **WP1 / WP2 正文增量分支**（PR #4）：已完成 DAK v1.3.0 深度拆解、Remote MCP Gateway 蓝图、软硬护栏、非 GCP 落地路径与 `NL → IR → SQL` 选型补强，待同步 `book/front-matter.md` 索引后合入 |
| `rewrite/book-r2` | 全书事实台账（`ledger/`）与自动化文风/事实核验脚本 `check_r2.py` |
| `labs/r2-s01-acceptance-v3` / `labs/r2-s01-blind-batch1` / `labs/r2-s01-batch2-preflight` | 端到端场景 **S01 · 陌生数据源接入探查** 的双合成数仓、冻结评分器、Batch 1 盲测揭盲与 Batch 2 派发准备 |
| `plan/dak-ir-content-gap-plan` | 缺失内容补齐总规划与零冲突文档交付（PR #3） |

---

## 三、快速上手：运行已交付的 R1 离线实验（`demos/labs-r1`）

R1 实验全部在本地离线运行，不依赖 GCP 账号和大模型 API，可直接复现 6 类高频生产事故与控制面防御效果：

```bash
cd demos/labs-r1
python3 run_all.py --clean
python3 -m unittest discover -s tests -v
```

| 实验 | 主题 | 状态 | 核心对比（基线 → 受控机制） | 对应生产痛点 |
| :--- | :--- | :---: | :--- | :--- |
| **LAB-01** | 任务状态与断流恢复 | ✅ 已交付 | 重发 2 次（嵌套重试最坏 9 次）→ WAL + `jobs.get` 对账后 **1 次执行 / 1 次发布** | 超时重发、进程 `os._exit(42)` 硬崩溃后的重复计算与重复交付 |
| **LAB-02** | 目录知识与动态上下文 | ✅ 已交付 | 裸 Schema 扇出误算 `40000` 分 → 四锚点完备性门禁 + 预聚合 CTE **`23000` 分** | 只给表结构不给口径/状态过滤/1:N 规则导致算错数 |
| **LAB-03** | 指标口径与缓存隔离 | ✅ 已交付 | 旧缓存命中 v1 `25000` 分 → 清单 SHA-256 + 5 元组缓存键隔离 **`23000` 分** | 口径换版半更新陷阱与跨版本/跨水位脏缓存 |
| **LAB-04** | 执行权限三层纵深防御 | ✅ 已交付 | 正则白名单被绕过泄露 14 行 → AST（`sqlglot`）+ 引擎只读隔离 + 403 零重试 **0 行泄露** | 多租户下应用层 SQL 白名单被注释/引号/逗号轻易击穿 |
| **LAB-05** | 运行观测与成本防重账 | ✅ 已交付 | `INFORMATION_SCHEMA.JOBS` 全表求和 `65` → 剔除 SCRIPT 父子重复后 **`35`** | 无法按 `task_id` 追责，且 SCRIPT 父子作业双倍计费 |
| **LAB-06** | 迟到数据与可重述账本 | ✅ 已交付 | 原地 `UPDATE` 永久丢失历史 `25000` → 五态就绪门禁 + 只追加账本可重播 | 上周 25000 这周 23000，区分迟到补数、口径升级与混合归因 |
| **DEMO-01** | 端到端可追溯分析交付 | ✅ 已交付 | 串联 L1–L6 六层核验 + 硬崩溃恢复 + 数据集动态重算，全程 **1 次物理执行** | 验证从业务提问到可追溯正式发布的完整闭环 |

---

## 四、全书 15 章与按需阅读地图

全书围绕**六平面参考架构**（任务契约、上下文供给、受控执行、状态与证据、核验与交付、横切治理）与**双业务主线**（只读分析 vs. 数据工程变更）展开：

* **第一篇 · 定位与蓝图（Ch01–Ch02）**：区分只读分析与写表变更责任边界；拆解 Google 九大组件定位与三条落地路径（托管分析 / Dataform 工程工作区 / DAK + Skills + MCP + ADK + A2A 自建）。
* **第二篇 · 目录、上下文与语义层（Ch03–Ch05）**：Knowledge Catalog（`Entry` / `Aspect` / `EntryLink` / `Context set`）、`lookupContext` 10 资源硬上限与预算截断门禁、Verified Queries 与五元组缓存隔离，以及 `NL → IR → SQL` 语义层选型取舍。
* **第三篇 · 受控运行时与结果验收（Ch06–Ch09）**：四态入口路由与显式 `TaskContract`、`:chat` 流式解码与 3 MB 分页补齐、SQL/Python 两段式计算、`Session / Task / Attempt / Job` 四层状态恢复、L1–L6 六层结果核验漏斗。
* **第四篇 · 工程管道、工具生态与治理（Ch10–Ch13）**：Dataform 隔离编译与 WAP 原子切换、DAK（Skills 可移植规程 + 托管 Remote MCP 网关蓝图 + 软硬双层护栏）、权限纵深与防间接提示词注入、全链路观测与成本核算。
* **第五篇 · 历史重述与企业落地（Ch14–Ch15）**：迟到数据与口径升级的只追加 `RevisionLedger`、试点验收门禁与严格分母纪律。

### 数据工程师按需切入表

| 你当前在做的形态 | 最快踩到的坑 | 优先阅读章节 | 对应实验 / 场景 |
| :--- | :--- | :--- | :--- |
| **只读分析 / Text-to-SQL Agent** | 口径歧义、1:N 扇出算错、脏缓存、数字变了说不清 | Ch03、Ch05、Ch06、Ch08、Ch09、Ch14 | `LAB-01`–`03`、`LAB-06`、`DEMO-01`、`S01`、`S04` |
| **多租户 / 治理问答 Agent** | SQL 白名单被绕过、跨部门同名异义、账单不可追责 | Ch03、Ch05、Ch12、Ch13 | `LAB-04`、`LAB-05`、`S02`、`S07` |
| **会改表 / 写管道的工程 Agent** | 沙箱写穿生产表、半途取消无法回滚、多 Agent 重试风暴 | Ch10、Ch11、Ch12 | `LAB-10`–`16`、`DEMO-02`、`S05`、`S09` |

---

## 五、R2 演进蓝图：20 项机制实验与 14 个端到端场景

在 R1 基础上，`experiments/` 目录规划了两层增量验证（严格区分**已交付**、**进行中**与**计划中**）：

### 1. R2 新增机制实验与串联演示（详见 [`experiments/EXPERIMENT_PLAN.md`](experiments/EXPERIMENT_PLAN.md)）

| 分组 | 编号与主题 | 状态 | 验证重点 |
| :--- | :--- | :---: | :--- |
| **A. 本地分析与运行时** | `LAB-07` 意图澄清与任务契约 · `LAB-08` 流式完成与分页 · `LAB-09` SQL/Python 分工与守恒 | 计划中 | 补齐只读分析主线中澄清零执行、缺页拦截与派生计算守恒 |
| **B. 工具协议与工程管道** | `LAB-10` Skill 渐进加载 · `LAB-11` MCP 工具契约 · `LAB-12` ADK 状态分离 · `LAB-13` A2A 异步委托 · `LAB-14`–`16` Dataform 编译/断言/取消与补数 | 计划中 | 引入真实本地 MCP/ADK/A2A SDK 与 Dataform CLI，验证工程变更主线 |
| **C. 云端实测与服务化** | `LAB-17` CA API 原生运行时 · `LAB-18` BigQuery 身份与 RLS · `LAB-19` 黄金集回归 · `LAB-20` 服务化与适配器降级 | 计划中 | 在隔离 GCP 沙箱与多后端适配器下验证云端契约与降级策略 |
| **串联演示** | `DEMO-02` 从迟到退款到受控管道修复 | 计划中 | 串联 `LAB-06` + `LAB-13`–`16` 的工程变更全链路 |

### 2. 14 个端到端工程场景（详见 [`experiments/SCENARIO_PORTFOLIO.md`](experiments/SCENARIO_PORTFOLIO.md)）

| 阶段 | 场景清单 | 当前进度 |
| :--- | :--- | :--- |
| **一、发现、治理与处置** | **S01** 陌生数据源接入探查 · **S02** 数据治理巡检与工单闭环 · **S03** 数据事故定位与恢复 · **S04** 指标迁移与历史重述 · **S05** 迟到退款与可审查回填 | **S01** 已在 `labs/r2-s01-*` 分支完成双合成数仓、冻结评分器与 Batch 1 盲测，进入 Batch 2 预检；其余场景计划中 |
| **二、优化、交付与演进** | **S06** SQL 优化与回归 · **S07** 企业治理问答与证据交付 · **S08** 跨人跨会话分析交接 · **S09** 上游变更影响分析 · **S10** 数据平台适配与退化 · **S11** 并发、预算与故障恢复 | 计划中 |
| **三、探索、采用与算力收益** | **S12** 混合数据协议探索 · **S13** 影子运行与试点验收 · **S14** Cloud Agent 协作方式对照 | 计划中 |

---

## 六、证据分级约定

仓库中所有书稿论述与实验结论均遵循统一证据标签，避免把参考设计或待测行为包装成官方保证：

* **`[G1]` / `[G2]`**：Google Cloud 官方公开契约、API 规范或发布说明。
* **`[X1]`**：本仓库本地离线或独立盲测可复跑实证证据。
* **`[D1]`**：作者参考架构设计与企业自建控制面规范（例如企业自建无状态 Remote MCP Gateway 与 `tools/list` 按角色动态裁剪）。
* **`[U]`**：尚未经实测验证或云端未公开承诺的待观察行为。
