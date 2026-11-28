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

### 目录导航（`main` 分支 — 唯一权威基线）

| 目录 / 文件 | 内容与定位 | 当前状态 |
| :--- | :--- | :---: |
| [`book/`](book/README.md) | 全书 5 篇 15 章正文（`front-matter.md`、`parts/`、`ch01`–`ch15`、25 张 SVG 图、`AUDIT_REPORT.md` 与 `planning/`） | **已合入最新完整版**（五篇解耦 + WP1/WP2 + DDIA 工程叙事体） |
| [`demos/labs/`](demos/labs/README.md) | **配套离线实验主线**（Python + 原生 DuckDB / SQLite 降级兼容层，0 云端 API 调用，含 16 个机制实验 `LAB-01`–`LAB-16` + 2 个串联演示 `DEMO-01`/`DEMO-02`，另含 6 张案例拆解卡与学习路径） | **已交付**（原生/降级双引擎 + Windows/Linux CI 矩阵通过）|
| [`demos/labs-r1/`](demos/labs-r1/README.md) | R1 v0.1 初始基线（6 个机制实验 + 1 个串联演示，已被 `demos/labs/` 取代，保留作历史基线）| 历史归档 |
| [`experiments/`](experiments/EXPERIMENT_PLAN.md) | 早期 R2 规划文档（已由 [`demos/LAB_PLAN.md`](demos/LAB_PLAN.md) 取代，保留作历史记录）；[14 个端到端工程场景](experiments/SCENARIO_PORTFOLIO.md)与 [DAK 离线实验计划](experiments/DAK_OFFLINE_EXPERIMENT_PLAN.md)仍在用 | 规划入库；`S01` 与 `DAK-01..09` 在专题分支推进 |
| [`book/planning/`](book/planning/DAK_AND_IR_GAP_MASTER_PLAN.md) | DAK & IR 增补总规划、DDIA 风格改写计划与黄金语态基准 | 已随 PR #3 / PR #6 合入 `main` |

### 专题分支说明

| 分支 | 职责与最新进展 |
| :--- | :--- |
| **`main`** | **唯一最新书稿与仓库主干**（已合并 PR #3、PR #4、PR #5、PR #6：包含五篇解耦重构、DAK v1.3.0 与自建 Remote MCP Gateway 蓝图、`NL → IR → SQL` 选型闭环及全书 15 章 DDIA 风格升级；后续修订直接从 `main` 切分支） |
| `labs/r2-s01-acceptance-v3` / `labs/r2-s01-blind-batch1` / `labs/r2-s01-batch2-preflight` | 端到端场景 **S01 · 陌生数据源接入探查** 的双合成数仓、冻结评分器、Batch 1 盲测揭盲与 Batch 2 派发准备 |
| `plan/dak-offline-labs` | DAK 离线实验规划（`DAK-01..09`）与冻结的 13 个远程 MCP `tools/list` 快照 |
| `rewrite/book-r2` | 历史事实台账（`ledger/`）与自动化校验脚本 `check_r2.py`（留作辅助核验参考） |

---

## 三、快速上手：运行已交付的离线实验（`demos/labs`）

全部实验在本地离线运行，不依赖 GCP 账号和大模型 API（所有「模型规划/审批」行为由确定性规则桩 `[STUB]` 代替）。默认使用原生 DuckDB，缺少 `duckdb` / `sqlglot` 时自动降级到标准库 `sqlite3` 并对需要原生能力的实验标 `SKIP`：

```bash
cd demos/labs
python -m venv .venv && .venv/bin/python -m pip install -e .   # Windows 用 .venv\Scripts\python.exe
.venv/bin/python run_all.py --clean --engine native            # 全部 18 项
.venv/bin/python -m unittest discover -s tests                 # 169 项回归测试
```

| 实验 | 主题 | 必需能力 | 核心对比（基线 → 受控机制） |
| :--- | :--- | :---: | :--- |
| **LAB-01** | 任务状态与断流恢复 | `()` | 重发 2 次（嵌套重试最坏 9 次）→ WAL + `jobs.get` 对账后 **1 次执行 / 1 次发布** |
| **LAB-02** | 目录知识与动态上下文 | `()` | 裸 Schema 扇出误算 `40000` 分 → 四锚点完备性门禁 + 预聚合 CTE **`23000` 分** |
| **LAB-03** | 指标口径、Verified Queries 与缓存隔离 | `()` | 旧缓存命中 v1 `25000` 分 → 清单 SHA-256 + 5 元组缓存键隔离 **`23000` 分** |
| **LAB-04** | 执行权限的三层边界 | `sqlglot` | 正则白名单被绕过泄露 14 行 → AST（`sqlglot`）+ 引擎只读隔离 + 403 零重试 **0 行泄露** |
| **LAB-05** | 运行观测与成本防重账 | `()` | `INFORMATION_SCHEMA.JOBS` 全表求和 `65` → 剔除 SCRIPT 父子重复后 **`35`** |
| **LAB-06** | 迟到数据、口径升级与重述账本 | `()` | 原地 `UPDATE` 永久丢失历史 `25000` → 五态就绪门禁 + 只追加账本可重播 |
| **LAB-07** | 目录元数据写入的陷阱 | `()` | 半字段覆盖写丢失既有口径 → 读-合并-写保全使用契约与单位谱系 |
| **LAB-08** | 任务契约与澄清路由 | `sqlglot` | 歧义问法直接生成 SQL → 缺周期零执行澄清，固定范围与版本后再执行 |
| **LAB-09** | 流式执行证据与结果完整性 | `sqlglot` | 见到首屏文本即当完成 → 对账终态 + 分页补齐，缺证据返回待核验 |
| **LAB-10** | 技术全绿不等于业务正确 | `sqlglot`, `native_duckdb` | 漏扣退款通过前五关 `25000` → 第六关 L5 独立基准对账拦下并拒发 |
| **LAB-11** | Dataform 隔离编译与写集审查 | `sqlglot`, `native_duckdb` | 目标偏离隔离命名空间 → 写集审查在编译期拦截 |
| **LAB-12** | 断言门禁、部分失败与恢复 | `native_duckdb` | 上游断言失败下游照跑 → WAP 原子切换 + `SKIPPED` 三分治恢复 |
| **LAB-13** | 工具粒度、渐进披露与协作边界 | `sqlglot` | 自由 SQL 工具 + 全量常驻 → 参数化工具 + L1/L2/L3 渐进加载 + 跨信任域委托 |
| **LAB-14** | 间接提示注入与出口门禁 | `sqlglot` | 脏文本诱导越权外发 → 污点标记 + 只读 AST 出口门禁 0 泄露 |
| **LAB-15** | 评测口径与漂移哨兵 | `()` | 按会话粒度虚报高通过率 → 正确分母 + 枚举基数漂移哨兵触发重跑 |
| **LAB-16** | 试点验收框架 T01–T15 | `()` | 按 `N_run` 剔除失败样本虚报 → `N_assigned` 分母 + 七级漏斗（`L0–L6`）|
| **DEMO-01** | 从业务问题到可追溯交付 | `sqlglot` | 串联 L1–L6 六层核验 + 硬崩溃恢复 + 数据集动态重算，全程 **1 次物理执行** |
| **DEMO-02** | 跨轨交接：从分析发现到管道修复与重述 | `sqlglot`, `native_duckdb` | 串联分析发现 → A2A 工程委托 → SQLX 编译审查 → 断言阻断 → 修复重述全链路 |

> `demos/labs-r1/` 为被取代的 R1 v0.1 初始基线（6 实验 + 1 演示），仅作历史归档保留。

---

## 四、全书 15 章与按需阅读地图

全书围绕**六平面参考架构**（任务契约、上下文供给、受控执行、状态与证据、核验与交付、横切治理）与**双业务主线**（只读分析 vs. 数据工程变更）展开，每章按「通用工程原理 → Google Cloud 设计与实现剖析 → 开源竞品对照 → 统一实战演练」递进组织：

* **第一篇 · 定位与蓝图（Ch01–Ch02）**：区分只读分析与写表变更责任边界；拆解 Google 九大组件定位（含 DAK v1.3.0 生态位）与三条落地路径（托管分析 / Dataform 工程工作区 / DAK + Skills + MCP + ADK + A2A 自建）。
* **第二篇 · 目录、上下文与语义层（Ch03–Ch05）**：Knowledge Catalog（`Entry` / `Aspect` / `EntryLink` / `Context set`）、`lookupContext` 10 资源硬上限与预算截断门禁、Verified Queries 与五元组缓存隔离，以及 `NL → IR → SQL` 语义层选型取舍与控制面治理闭环。
* **第三篇 · 受控运行时与结果验收（Ch06–Ch09）**：四态入口路由与显式 `TaskContract`、`:chat` 流式解码与 3 MB 分页补齐、SQL/Python 两段式计算、`Session / Task / Attempt / Job` 四层状态恢复、L1–L6 六层结果核验漏斗。
* **第四篇 · 工程管道、工具生态与治理（Ch10–Ch13）**：Dataform 隔离编译与 WAP 原子切换、DAK v1.3.0 可移植分层与企业自建无状态 Remote MCP Gateway 蓝图、软硬双层护栏与防间接提示词注入、全链路观测与防重账成本核算。
* **第五篇 · 历史重述与企业落地（Ch14–Ch15）**：迟到数据与口径升级的只追加 `RevisionLedger`、试点验收门禁、非 GCP / 多云团队四步最小渐进切入路径与严格分母纪律。

### 数据工程师按需切入表

| 你当前在做的形态 | 最快踩到的坑 | 优先阅读章节 | 对应实验 / 场景 |
| :--- | :--- | :--- | :--- |
| **只读分析 / Text-to-SQL Agent** | 口径歧义、1:N 扇出算错、脏缓存、数字变了说不清 | Ch03、Ch05、Ch06、Ch08、Ch09、Ch14 | `LAB-01`–`03`、`LAB-06`–`10`、`DEMO-01`、`S01`、`S04` |
| **多租户 / 治理问答 Agent** | SQL 白名单被绕过、跨部门同名异义、账单不可追责 | Ch03、Ch05、Ch12、Ch13 | `LAB-04`、`LAB-05`、`LAB-14`、`LAB-15`、`S02`、`S07` |
| **会改表 / 写管道的工程 Agent** | 沙箱写穿生产表、半途取消无法回滚、多 Agent 重试风暴 | Ch10、Ch11、Ch12 | `LAB-11`–`13`、`LAB-16`、`DEMO-02`、`S05`、`S09` |

---

## 五、演进蓝图：端到端场景与 DAK 离线实验

`demos/labs/` 的 16 个机制实验与 2 个串联演示已交付（见上表与 [`demos/LAB_PLAN.md`](demos/LAB_PLAN.md)）。在其之上，仓库另规划两条增量验证线：

> **编号说明**：早期 [`experiments/EXPERIMENT_PLAN.md`](experiments/EXPERIMENT_PLAN.md) 的 `LAB-07`–`LAB-20` 旧编号已被 [`demos/LAB_PLAN.md`](demos/LAB_PLAN.md) 取代，与 `demos/labs/` 中的同名编号含义不同；该规划文档仅作历史记录保留。

### 1. DAK 离线实验（详见 [`experiments/DAK_OFFLINE_EXPERIMENT_PLAN.md`](experiments/DAK_OFFLINE_EXPERIMENT_PLAN.md)）

以钉住的 Data Agent Kit v1.3.0 真实工件与 13 个远程 MCP `tools/list` 冻结快照为输入，规划 `DAK-01`–`DAK-09` 九个纯离线实验（工件对账、发现面与注解审计、Skill 加载预算、软硬护栏、断流恢复、成本闸门、分页与上下文上限、遥测钩子、六平面覆盖矩阵）。规划与快照已入库 `plan/dak-offline-labs` 分支，实现待派发。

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
