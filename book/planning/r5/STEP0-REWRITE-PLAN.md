# 迭代 1（`google-data-agent-architecture`）Step 0 体检与 R5+ 彻底重写方案

本方案面向《Google Data Agent 架构解析》（5 篇 15 章 + 25 幅 SVG + `demos/labs` 配套实验），是五书丛书串行重写计划的**首本样板工程**。

* **基准分支**：`main` @ `2f12274`
* **筹备分支**：`book/r5-prep-and-step0`
* **丛书定位**：**垂直工程栈 A（数据分析与数仓管道）**——全系列中唯一一本围绕“真实企业数仓 + 声明式管道 + Google Cloud 官方实现 vs 开源平替逐章横评”展开的实操架构专著。

---

## 一、Step 0 预检诊断：为什么此前的 R2/DDIA 润色“不够彻底”？

基于对 `book/front-matter.md`、`book/parts/part-01.md`–`part-05.md`、`book/chapters/ch01.md`–`ch15.md` 及 25 幅 `book/figures/fig_*.svg` 的实查，当前书稿存在五类结构性问题：

1. **极度一致的八股开篇与篇首复读**：
   * 全部 15 章几乎清一色采用“在原型/传统阶段……然而一旦进入生产环境……本章先从……随后剖析……并与开源……对照……最后以……收束”的三段式起手；
   * 5 篇 `part-*.md` 反复复读“沿着通用工程原理 → Google Cloud 产品设计与技术实现剖析 → 开源竞品深度对照 → 统一实战演练的递进脉络”。
2. **内部证据码泄漏至正文与全部 SVG 图稿**：
   * 正文高频残留 `[G1]`、`[G2]`、`[X1]`、`[D1]`、`[G1, D1]`、`[X1, D1]`；
   * 25 幅 SVG 图稿内部不仅残留 `[G1]`、`[D1]`、`[X1]`、`［G1, X1, D1］`，还残留内部评审编号 `(落实 R1-05)`，且底部统一图例写死为 `琥珀八角框 = 门禁/裁决节点`。
3. **“分类学数字汤”与大厂黑话过密**：
   * 全书密集叠放“双主线 + 四维标尺 + 六平面 + 五路分流 + 五层契约 + 四态入口 + 六层核验漏斗 + 五态就绪 + 三轴正交 + 七级分母 + 十五类验证任务”，章节之间反复刷屏；
   * 高频出现`门禁`、`闭环`、`链路`、`底座`、`受控`、`静默`、`落盘`、`扇出`、`透传`、`严禁`，且夹杂全大写枚举（`ANALYTICAL_READ`、`LEFT_CLOSED_RIGHT_OPEN`、`PROVISIONAL_OPEN`、`HOLD_FOR_REVIEW`）与英文类名（`TaskContract`、`EvidencePack`、`RevisionLedger`）。
4. **主讲权轻微越界**：
   * 第 2、8、12、15 章中有部分段落偏离了数仓/管道语境，泛化讲通用分布式控制论、通用多租户治理与通用 AI 组织演进，与总纲书《企业 AI 架构》重叠。
5. **缺少出版级 16 开 PDF 管线与单处图注转义瑕疵**：
   * 仓库尚无 16 开 PDF 构建脚本与 SVG 术语同步工具；`ch13.md` 图 13-1 图注残留 `INFORMATION\_SCHEMA.JOBS` 异常反斜杠；25 幅 SVG 均为宽幅彩图（如 `1446×1218`），需确认缩放到 16 开 `147 mm` 版心后的最小字号可读性。

---

## 二、本书差异化护城河与内容取舍

重写必须把本书最锋利的两张王牌推到台前，同时削掉与另外四本书重叠的抽象泛论：

1. **王牌一：数据工程师视角的硬核数仓问题**——用贯通全书的“Q2→Q3 净销售额与跨期退款”案例，讲透 1:N 关联重复计算、未关账初步数据、迟到退款补数修订、`dryRun` 扫描成本预估、多语句父子作业防重账、`Cancel != Rollback`、WAP 原子发布等只有一线数仓工程师才懂的真实痛点。
2. **王牌二：Google Cloud 官方架构 vs 开源自建栈的逐章实战对照**——把每章“Google 原生实现（BigQuery / Knowledge Catalog / Conversational Analytics / Dataform / DAK / Remote MCP）vs 开源标杆（OpenMetadata / Wren AI / Wren Engine / Vanna.AI / LangGraph / dbt Core / Apache Ranger / Langfuse / Iceberg）”的选型对比打磨成全系列独一无二的决策参考。
3. **减法边界**：
   * 不展开形式本体（OWL/SHACL/R2RML）建模细节（归《企业 AI 本体架构》）；
   * 不展开通用多租户 AI 平台、通用工作流引擎或人机组织演进泛论（归《企业 AI 架构》）；
   * 不推导贝叶斯校准与非对称损失方程（归《混合认知计算架构》）。

---

## 三、三档梯度与四波次重写执行计划

### 第一档：认知与选型入口（全量去代码化 + 砸碎八股开篇）
* **范围**：`book/front-matter.md`、`book/parts/part-01.md`、`ch01.md`、`ch02.md`、`ch15.md`
* **手术要点**：
  * 把 `book/front-matter.md` 升级为全书统一的**《前言与阅读指南》**（含“为何写这本书、四类读者路线、季度净销售额基准场景、证据分类与开源实验说明”），把 `[G1]/[G2]/[X1]/[D1]` 的定义收拢于此，正文不再夹带方括号代号；
  * `ch01`、`ch02` 彻底去英文类名与全大写枚举，直接从“一条语法全对的 SQL 把季度销售额算翻倍”切入，精简“六平面”的抽象铺陈，直奔双主线（只读查数 vs 写表改管道）与“Google 原生 vs 开源栈”全景对比；
  * `ch15` 聚焦数据团队落地的四步渐进路径与退出止损机制，删去泛化的企业管理套话。

### 第二档：上下文、语义与运行时核心（概念先行 + 精简片段 ≤ 15 行）
* **范围**：`part-02.md`–`part-03.md`、`ch03.md`–`ch09.md`
* **手术要点**：
  * 每章换用不同的真实事故开篇（如 `ch03` 从两个脚本互覆表注释切入、`ch04` 从截断尾部防重复计算规则切入、`ch05` 从指标升版后命中旧缓存切入、`ch07` 从 3MB 流截断算少总和切入、`ch08` 从流断连重发烧双倍扫描费切入、`ch09` 从错误 SQL 毒化少样本记忆库切入）；
  * 清除 `TaskContract`、`analysis_basis`、`EvidencePack` 等裸奔英文类名和 `LEFT_CLOSED_RIGHT_OPEN` 等全大写枚举；
  * 严控每章最多保留 1 个核心结构框架，削掉冗余“N 态/M 路”命名。

### 第三档：管道工程、协议栈、安全与演化（机制为主 + 选型表格锐化）
* **范围**：`part-04.md`–`part-05.md`、`ch10.md`–`ch14.md`
* **手术要点**：
  * `ch10` 重点打磨 `Cancel != Rollback`、三条时间轴隔离、WAP 原子发布与 Dataform vs dbt Core 对照；
  * `ch11` 保留 MCP / Agent Skills / ADK / A2A 与 DAK 可移植性分层，删去泛化的多智能体理论；
  * `ch12` 聚焦数仓真实安全面（`selected tables` 非 ACL、Dataform `actAs`、BigQuery RLS/CLS/DDM vs Apache Ranger），删去与总纲书重复的通用安全导论；
  * `ch13` 聚焦默认审计遮蔽、`INFORMATION_SCHEMA.JOBS` 父子去重账与单位有效成本，修复图 13-1 标题反斜杠；
  * `ch14` 讲透“上周 250 元这周 230 元”的三因区分与只追加修订账本，收束全大写状态码。

### 波次排布与验收门禁

| 波次 | 范围 | 主要产出与独立抽检重点 |
| :--- | :--- | :--- |
| **Step 0（当前）** | 共享 R5+ 工具包 + 本仓体检基线 | 本地运行 `r5_book_audit.py` 生成基线报告，运行 `build_16k_pdf.py --dry-run` 校验 15 章 + 25 图结构 |
| **波次一** | 第一、二篇（`ch01`–`ch05` + `part-01/02`） | 完成前 5 章彻底 R5+ 重写；跑 `r5_book_audit.py` 对比基线，控制面中段抽检 |
| **波次二** | 第三、四篇（`ch06`–`ch13` + `part-03/04`） | 完成中段 8 章彻底 R5+ 重写（分两批提交：`ch06–09`、`ch10–13`）；中段抽检 |
| **波次三** | 第五篇（`ch14`–`ch15` + `part-05`）+ 统一《前言》与全书引用收口 | 升级 `front-matter.md` 为统一免责舱；全书清除 `[G1]/[X1]/[D1]` 内联标签并拉齐章末参考文献 |
| **波次四** | 25 幅 SVG + 25 条图注同步 + 16 开 PDF 终验 | 运行 `sync_r5_visual_terminology.py`（清图内 `[G1]/[D1]/[X1]`、`(落实 R1-05)` 与旧行话）+ `build_16k_pdf.py` 构建 16 开 PDF，对宽幅 SVG 渲染页做清晰度与溢出目检，合入 `main` 并打 Tag |

---

## 四、本地前置验证命令（执行完即正式进入波次一）

切换到分支 `book/r5-prep-and-step0` 后运行：

```bash
git fetch origin
git checkout book/r5-prep-and-step0

# 1. 运行三套脚本的内置自测（零外部依赖，PDF 脚本用 --dry-run 校验）
python3 book/scripts/r5_book_audit.py --self-test
python3 book/scripts/sync_r5_visual_terminology.py --self-test
python3 book/scripts/build_16k_pdf.py --config book/planning/r5/book-r5-config.json --dry-run

# 2. 生成《Google Data Agent 架构解析》Step 0 全书量化体检基线报告
python3 book/scripts/r5_book_audit.py \
  --config book/planning/r5/book-r5-config.json \
  --report book/planning/r5/STEP0-BASELINE-AUDIT.md

# 3. 预演波次四 SVG 同步脚本（只读干跑，提前摸清 25 幅图稿改动面）
python3 book/scripts/sync_r5_visual_terminology.py \
  --config book/planning/r5/book-r5-config.json \
  --check
```
