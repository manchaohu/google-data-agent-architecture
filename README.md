# 《Google Data Agent 架构解析》：书稿、离线实验与工程场景仓库

> **核心命题**：大模型负责把自然语言翻译成查询意图或工程草稿，但**「口径对不对」「权限越没越界」「断流怎么恢复」「结果可不可信」「历史数字能不能重算」**，必须 100% 交给**确定性的工程控制面**来兜底。

---

## 一、工程师视角：为什么「提一句话 → 生成 SQL」在生产环境不够用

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

这条链路在 **90% 的演示场景** 下都能跑通；而本仓库的 **5 篇 15 章书稿（R7 工程师精修版 · 42 幅 800 pt 出版级矢量图 · 31 张对照表）**、**18 个可离线复跑机制与串联实验**，以及 **14 个端到端工程场景规划**，全部瞄准生产环境里**另外 10% 足以让人掉进深坑的真实失效**：

```text
用户说："Q3 净销售额是多少？"
           ↓
    【Ch06】     这句话到底在问什么？缺周期或有歧义时必须零计算澄清并冻结任务单
           ↓
    【Ch03–04】  去哪找「净销售额」的定义、表关系、多部门视角与 1:N 预聚合规则？
           ↓
    【Ch05】     口径升级了，旧模板和旧缓存怎么隔离？（含 NL → IR → SQL 选型取舍）
           ↓
    【Ch07】     SQL 执行中流式消息怎么解析？3 MB / 行数截断怎么办？纯函数怎么接管？
           ↓
    【Ch08】     网断了或容器滚动重启怎么办？先凭 WAL 作业句柄对账，绝不盲目重试
           ↓
    【Ch09】     SQL 跑完（DONE）不等于业务正确，如何过 L1–L6 六层核验并防记忆库毒化？
           ↓
    【Ch10–12】  诉求从「只读查数」变成「改表/写管道」，如何做隔离编译、WAP 发布与权限纵深防御？
           ↓
    【Ch13–15】  月底账单翻倍怎么去重归因？上周 250 这周 230 怎么可重述？非 GCP 如何分步落地？
```

---

## 二、仓库结构与分支地图

### 目录导航（`main` 分支 — 唯一权威基线）

| 目录 / 文件 | 内容与定位 | 当前状态 |
| :--- | :--- | :---: |
| [`book/`](book/README.md) | 全书 5 篇 15 章正文（`front-matter.md`、`parts/`、`chapters/ch01`–`ch15`、**42 幅出版级 SVG 图**、**31 张工程对照表**、`scripts/` 与 `AUDIT_REPORT.md`） | **已合入 R7 工程师精修版（PR #14）** |
| [`demos/labs/`](demos/labs/README.md) | 配套离线实验工程（Python + `duckdb==1.1.3` + `sqlglot==30.35.0`，0 云端 API / 0 LLM 调用，含 **18 个正式实验**、6 张案例拆解卡、3 条角色学习路径与 18 份口播稿） | **已交付并通过原生 DuckDB `18/18 PASS`** |
| [`demos/labs-r1/`](demos/labs-r1/README.md) | 早期 R1 离线实验基线归档（`LAB-01`–`06` + `DEMO-01`） | 归档保留（日常运行请使用 `demos/labs/`） |
| [`experiments/`](experiments/EXPERIMENT_PLAN.md) | R2 增量规划文档：[机制实验规划](experiments/EXPERIMENT_PLAN.md)、[14 个端到端工程场景](experiments/SCENARIO_PORTFOLIO.md)、[Cloud Agent 执行工作包](experiments/CLOUD_AGENT_EXECUTION_PLAN.md) | 规划已入库；`S01` 在专题分支推进 |
| [`book/scripts/`](book/scripts/) | 16K 印刷级 PDF 构建脚本（`build_16k_pdf.py`）与自动化书稿/视觉审校脚本 | 可直接拉取 `main` 后本地构建 |

### 分支状态说明

| 分支 | 职责与最新进展 |
| :--- | :--- |
| **`main`** | **唯一权威最新主干**（已合并 PR #14：`book/r7-engineer-readability` 全书 15 章 R7 工程师精修 + 42 幅 SVG 插图 + 书前页/目录全量同步，以及 `demos/labs/` 18 个正式离线实验） |
| `labs/r2-s01-*` | 端到端场景 **S01 · 陌生数据源接入探查** 的双合成数仓、冻结评分器、Batch 1 盲测揭盲与 Batch 2 预检 |
| `plan/dak-offline-labs` | DAK 离线实验规划（`DAK-01..09`）与冻结的 13 个远程 MCP `tools/list` 快照 |
| `book/r7-engineer-readability` / `rewrite/book-r2` | 已合并或历史参考分支（后者保留早期事实台账 `ledger/` 与校验脚本，可按需归档） |

---

## 三、快速上手：运行已交付的 18 个离线实验（`demos/labs/`）

全部实验均在本地离线运行，不依赖 GCP 账号与大模型 API，直接复现“无机制算错 → 机制拦截 → 机制边界”三步对照（详细环境说明、引擎降级规则与学习路径见 [`demos/labs/README.md`](demos/labs/README.md)）：

```bash
# Linux / macOS (bash)
cd demos/labs
python3 -m venv .venv
.venv/bin/python -m pip install -e .
unset DATA_AGENT_ENGINE
.venv/bin/python run_all.py --clean --engine native
```

```powershell
# Windows PowerShell
cd demos\labs
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
$env:PYTHONIOENCODING = "utf-8"
Remove-Item Env:DATA_AGENT_ENGINE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe run_all.py --clean --engine native
```

### 已交付实验总览（`LAB-01`–`LAB-16` + `DEMO-01` + `DEMO-02`）

| 分组 | 编号与主题 | 对应章节 | 核心验证机制（基线缺陷 → 受控防线） |
| :--- | :--- | :--- | :--- |
| **目录与语义** | `LAB-02` 动态上下文 · `LAB-03` 指标与缓存隔离 · `LAB-07` 目录并发局部写入 | Ch03–Ch05 | 裸 Schema 扇出 `40000` → 四级裁剪 `23000`；半更新脏缓存 → 清单摘要 + 五元组键；`entries.patch` 四参数防误删与单写者队列 |
| **任务与执行** | `LAB-01` 断流恢复 · `LAB-08` 任务契约澄清 · `LAB-09` 流式证据与完整性 | Ch06–Ch08 | 窗口截断丢过滤 → 冻结任务表；3 MB 截断与 HTTP 200 尾错 → `jobs.getQueryResults` 拉齐；进程硬崩溃 → WAL 句柄查单零重扫 |
| **核验与演进** | `LAB-06` 迟到数据与重述 · `LAB-10` 技术全绿不等于业务正确 · `LAB-15` 漂移哨兵 | Ch09, Ch13–14 | SQL 零报错漏扣退款 → L1–L6 出口拦截；原地覆写丢历史 → 五态就绪 + 只追加账本；新增枚举漏算 → 凌晨哨兵告警 |
| **管道与协作** | `LAB-11` Dataform 隔离编译写集 · `LAB-12` 断言门禁与恢复 · `LAB-13` 工具粒度与协作 | Ch10–Ch11 | 硬编码写穿生产 → `canonicalTarget`/`target` + AST 拦截；Cancel≠Rollback → WAP 切视图与局部重算；嵌套重试风暴 → 顶层预算 |
| **安全与验收** | `LAB-04` 三层执行权限 · `LAB-05` 观测与成本防重账 · `LAB-14` 间接注入 · `LAB-16` 试点验收 `T01–T15` | Ch12–13, Ch15 | 正则绕过 → AST + 存储层隔离 + 403 零重试；`SCRIPT` 父子重账 `65` → `35`；脏文本外发 → 污点门禁；全分母 `T01–T15` 验收 |
| **端到端串联** | `DEMO-01` 只读可追溯交付 · `DEMO-02` 跨轨交接（分析发现 → 管道修复与重述） | 全书贯通 | 串联只读六层核验 + 硬崩溃 1 次物理执行恢复；串联只读发现偏差 → 派生工程任务 → 写集审查 → WAP 切流 → 账本追加 `r2` |

---

## 四、全书 15 章与按需阅读地图

全书围绕**六平面参考架构**（入口任务层、上下文层、执行层、状态层、核验层、治理层）与**双业务主线**（只读分析 vs. 数据工程变更）展开，每章落到具体的数据库表、协议载荷、拦截代码、出版级矢量图与开源选型对照（完整目录与 42 幅图 / 31 张表索引见 [`book/front-matter.md`](book/front-matter.md)）：

* **第一篇 · 业务内涵与参考架构（[Ch01](book/chapters/ch01.md)–[Ch02](book/chapters/ch02.md)）**：分析单步直出为何失效，划清只读分析与写表变更双轨及模型/代码/人工四维分工；落地 4 张后端核心状态表，对比 Google 九大组件、三条落地路径与 `Wren AI + OpenMetadata + dbt Core` 全栈。
* **第二篇 · 企业数据上下文（[Ch03](book/chapters/ch03.md)–[Ch05](book/chapters/ch05.md)）**：强类型目录（`Entry` / `Aspect` / `Context set`）与 `entries.patch` 并发隔离；`lookupContext` 10 条上限与四级优先级列投影；视图/可编译语义层（`NL → IR → SQL`）/参数模板选型及五元组缓存键隔离。
* **第三篇 · 任务与运行时（[Ch06](book/chapters/ch06.md)–[Ch09](book/chapters/ch09.md)）**：零扫描四向澄清路由与 `r1 → r2` 冻结任务表、CA API 四种互斥模式选型；SQL 聚合与 `Decimal` 纯函数黄金切分、双层证据图与 3 MB 分页接管；WAL 断连查单与租约 CAS 接管；L1–L6 出口校验中间件、记忆库五项硬准入与 `EvidencePack`。
* **第四篇 · 工程生产、协作与治理（[Ch10](book/chapters/ch10.md)–[Ch13](book/chapters/ch13.md)）**：Dataform 无外网编译、双层写集 AST 审查、WAP 原子切视图与三步局部修复；MCP / Agent Skills / ADK / A2A 协议栈、DAK v1.3.0 与企业自建无状态 Remote MCP Gateway；五重安全裁决、严格 `actAs`、防间接提示词注入与 DAK 硬护栏；三层联合遥测、`statement_type != 'SCRIPT'` 去重核算、七级全分母漏斗与凌晨金丝雀哨兵。
* **第五篇 · 演化与企业采用（[Ch14](book/chapters/ch14.md)–[Ch15](book/chapters/ch15.md)）**：三类数值变化成因与 `MIXED_CAUSE` 控制变量分解、五种数据就绪状态、只追加 `revision_ledger` 触发器与 BigQuery/Iceberg 快照回放；三阶段四方签章验收、`T01–T15` 回归集、`release_guard.yaml` 一键降级、非 GCP 四步渐进切入与 §15.5 真实工作场景速查表。

### 工程师按需切入表

| 你当前在做的形态 | 最快踩到的坑 | 优先阅读章节 | 对应离线实验 / 场景 |
| :--- | :--- | :--- | :--- |
| **只读分析 / Text-to-SQL Agent** | 口径歧义、1:N 扇出算错、3 MB 截断、脏缓存、数字变了说不清 | Ch03–Ch09、Ch14 | `LAB-01`–`03`、`LAB-06`、`LAB-08`–`10`、`DEMO-01` |
| **多租户 / 治理问答 Agent** | 正则白名单被绕过、跨部门同表异义、自由文本注入、账单翻倍 | Ch03、Ch05、Ch12–Ch13 | `LAB-04`、`LAB-05`、`LAB-07`、`LAB-14`、`LAB-15` |
| **会改表 / 写管道的工程 Agent** | 沙箱写穿生产表、Cancel 不等于 Rollback、本机 stdio 散落与重试风暴 | Ch10–Ch12、Ch15 | `LAB-11`–`13`、`LAB-16`、`DEMO-02` |

---

## 五、R2 演进蓝图：云端实测与 14 个端到端工程场景

本地机制实验（`LAB-01`–`LAB-16`、`DEMO-01`、`DEMO-02`）已全部交付在 [`demos/labs/`](demos/labs/README.md)；后续增量验证聚焦云端隔离沙箱实测与 14 个端到端场景（详见 [`experiments/SCENARIO_PORTFOLIO.md`](experiments/SCENARIO_PORTFOLIO.md)）：

| 阶段 | 场景清单 | 当前进度 |
| :--- | :--- | :--- |
| **一、发现、治理与处置** | **S01** 陌生数据源接入探查 · **S02** 数据治理巡检与工单闭环 · **S03** 数据事故定位与恢复 · **S04** 指标迁移与历史重述 · **S05** 迟到退款与可审查回填 | **S01** 已在 `labs/r2-s01-*` 分支完成双合成数仓、冻结评分器与 Batch 1 盲测，进入 Batch 2 预检；其余场景计划中 |
| **二、优化、交付与演进** | **S06** SQL 优化与回归 · **S07** 企业治理问答与证据交付 · **S08** 跨人跨会话分析交接 · **S09** 上游变更影响分析 · **S10** 数据平台适配与退化 · **S11** 并发、预算与故障恢复 | 计划中 |
| **三、探索、采用与算力收益** | **S12** 混合数据协议探索 · **S13** 影子运行与试点验收 · **S14** Cloud Agent 协作方式对照 | 计划中 |

---

## 六、证据分级约定

仓库中所有书稿论述与实验结论均遵循统一证据标签，避免把参考设计或待测行为包装成官方保证：

* **`[G1]` / `[G2]`**：Google Cloud 官方公开契约、API 规范、发布说明或开放协议规范（MCP / Agent Skills）。
* **`[X1]`**：本仓库本地离线或独立盲测可复跑实证证据。
* **`[D1]`**：作者参考架构设计与企业自建控制面规范（例如企业自建无状态 Remote MCP Gateway 与 `tools/list` 按角色动态裁剪）。
* **`[U]`**：尚未经实测验证或云端未公开承诺的待观察行为。
