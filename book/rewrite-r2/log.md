# R2 改写日志

每一阶段、每一章的改动都记在这里。正文的删除、迁移和事实修正必须能在本日志中查到原因。

## 阶段 0（2026-11-15）

### 决策

- 决策 1：DAK 内容按设计问题分散到各章，另在 ch02 新增"DAK 解剖"，并以 DAK 为主样本改写 ch11。
- 决策 2：采用 `baseline.md` 中的 L1–L6 与状态枚举。
- 决策 9：关闭 PR #1。DAK 事实底稿与统计工具 `booklib.py` 并入本分支。
- 其余决策按 README 第 6 节的建议执行。

### 正文的机械修改（不改变内容）

由 `tools/fix_format.py`、`tools/repair_code_blocks.py`、`tools/extract_figures.py` 完成，脚本均保留在仓库中，可复查。

- 移除导出器添加的 Markdown 转义（`\_`、`\+`、`\=`、`\-`、`\[`、`\]`、`\>`、`\.`、`\:`、`\!`、`\&`、`\)`，以及空格或数字前的 `\<`）。表格行内的 `\|` 保留；`\*`、`\~` 与货币符号前的 `\$` 保留，避免被渲染为强调、删除线或公式。
- 下划线开头的标识符（`_PARTITIONTIME` 等）、Dataform 宏 `${ref()}` / `${self()}` 与 `map<string, string>` 改为代码格式。
- 书前页 0.2 与 ch13 中的伪 LaTeX（如 `\$3^3 \= 27\$`）改为纯文本。
- 被拆成一行一个 token 的 JSON 块重新解析并格式化：ch03、ch06、ch10、ch14（2 处）、ch15。
- 被拆散的代码块按原 token 顺序手工复原：ch07 SQL、ch10 SQLX 与 Time Travel SQL、ch11 `tools.yaml`、ch12 两段 SQL。去空白后逐字符比对，与原内容一致。
- 代码本身的两处错误一并修正：
  - ch10 SQLX 的 `config {}` 是 JavaScript 对象，原文用了 SQL 注释 `--`，改为 `//`；
  - ch11 的 SKILL.md 示例原标为 `sql`，改为 `markdown`；`tools.yaml` 原标为 `sql`，改为 `yaml`，现在可以正常解析。
- 合计移除转义 2,659 处，剩余 18 处为有意保留。
- 校验：去掉代码块后，正文中消失的数字全部来自被删除的 Drive 链接行（图片尺寸、DPI、链接 ID），没有正文数字丢失。
- 25 段 Mermaid 源码移至 `book/figures/src/fig_XX_YY.mmd`，正文只保留 SVG 引用与图注。各章的"视觉资产与高清图库直达"行（私有 Google Drive 链接）删除。

### 已知遗留（在各章改写时处理）

- 编号列表"1. 1. 1."与缩进错误；
- ch09 的 4 处重复段落；
- 制作痕迹（"定点修订 v0.2"、"落实 R1-0x"等，约 160 处）；
- 书前页目录与图表索引（阶段 6 由脚本重建）。

## 阶段 1：ch09 样章（2026-11-15）

> 结果：作者否定了这一版的文风（"像技术文档，而不是技术图书"）。`chapters/ch09.md` 与 `ledger/claims.tsv` 已恢复为阶段 0 的版本；试写稿移至 `gemini/reference/ch09_kiro_draft.md`，作为文风反例放进 Gemini 任务包。下面记录的事实修正仍然有效，已写入任务包。新图 9-1（按基线重画）保留。

### 统计

| 指标 | 改写前 | 改写后 |
| :--- | ---: | ---: |
| 全章字符数 | 24,256 | 15,201（正文 12,659，其余为参考资料） |
| 正文平均句长（`booklib.readability`，不含参考资料） | 112 字 | 约 33 字 |
| 超过 120 字的句子 | 60 | 0 |
| 整段重复 | 4 | 0 |
| 制作痕迹（修订行、批次号、"落实 R1-0x"） | 22 | 0 |
| 正文引用到的参考资料 | 11 条中的 8 条 | 15 条全部引用，均附 URL |

### 结构

| 原节 | R2 位置 | 处理 |
| :--- | :--- | :--- |
| 章首 4 段 | 章首 | 按样章改写，删除修订行 |
| 9.1.1 六道关口 | 9.1.1 | 改为"五个技术阶段 + 独立核验"；实验结论拆成四条；表 9-1 由 5 列压为 3 列 |
| 9.1.2 三种成因与状态机流转 | 9.1.2 | 三种成因保留并缩短；状态机流转并入 9.2 与图 9-1 |
| 9.2.1 L1–L3、9.2.2 L4–L6 | 9.2.1–9.2.6 | 按基线 L1–L6 重排，每层一节；表 9-2 归入 L4 |
| 9.3.1 回执账本 | 9.3.1 | 只保留第 5 平面新增的核验报告与关联边升级，其余见第 7 章 |
| 9.3.2 交付谱系、表 9-3 | 9.3.2 | 表 9-3 改为 DeliverableRelease 字段表；ObservationNode、EvidenceLink 行删除（第 7 章已定义） |
| 9.3.3 示例库隔离 | 9.3.3 | 保留，删除重复条目 |
| 9.4 四重验收 | 9.4 | 改称 Q1–Q4；补充 DAK Dataform 远程 MCP 入口 |
| 9.5.1 原生边界 | 9.5.1 | 扩写 DAK 部分（定位调整的第一处落点） |
| 9.5.2 三级策略、表 9-4 | 9.5.2 | "Level 1–3"改为轻量级、标准级、严格级，避免与 L1–L6 混淆 |
| 9.6 短例证 | 9.6 | 拆成三个案例小节 |
| 9.7 第三篇总结 | 9.7 | 改为本章小结；第 6–8 章回顾与第四篇各章预告删除（全书回顾只在 ch15 保留） |

### 事实与口径修正

- `configuration.query.dryRun` 改为 `configuration.dryRun`（F10）。
- 原 9.3.3 说错误 SQL 通过"四个技术阶段"，与 9.1.1 不一致。统一为五个阶段（编译、策略检查、dry-plan、dry-run、执行）。
- 原图 9-1 采用"传输优先"的 L1–L6，与正文不一致；按基线重画。删除图中的"200 元/250 元"（混入了 ch03 小样本）和"误差 ≤ 10⁻⁶"（与"整数分严格相等"冲突）。
- 状态值按基线统一：`PASSED_FORMAL`、`FORMAL_RELEASED` → `FORMAL`；`PRELIMINARY_RELEASED` → `PRELIMINARY`；`EXPLORATORY_PREVIEW` → `EXPLORATORY`；`PRODUCTION_COMMITTED` → `deliverable_type = ENGINEERING_CHANGE` + `FORMAL`；`RESTATED`、`METRIC_UPGRADE` 删除；`BLOCKED_DEFECT`、`BLOCKED_RECON_MISMATCH` → `FAILED_SEMANTICS` 或"阻断，转人工"。
- `allowed_write_targets` → `authorized_write_set`。
- 缺陷案例的偏差由"+2000 分"改为"230 − 250 = −20 元"。
- 迟到退款由"一笔 20 元"改为基线的两笔（800 分与 1200 分），并写明 S0、S1 的时间。
- 删除"200 毫秒后"和"数百毫秒延迟"两处没有出处的数字。
- 缺陷案例中，主要拦截层由"L1/L2 + L5 对账"改为基线的 L2，L6 基准对账作为第二道。
- 参考资料 8（PARTITIONS 与 Dataplex 合并为一条）拆为两条；参考资料 9（Dataform 合并条目）拆为断言与依赖两条。

### 新增内容

- 9.5.1 的 DAK 段落：DAK 的形态与 IAM 身份［G1］；`bigquery-graph-author` 与 `accidental-data-loss-prevention` 作为提示层检查的样本［G2］；41 个 skill 名称中没有以业务对账为职责的［G2］，skill 内部是否含对账未逐一核实［U］。
- 9.4 的 DAK 1.3.0 Dataform 远程 MCP 入口［G2］。
- L1 引用 CA API `chat` 方法与 FAQ 中 trailers 错误的说明。

### 派生（需作者确认）

- 案例二中 S1 的重新执行写为"重新执行同一条 SQL"，并生成新交付记录；任务修订号如何变化留给第 14 章统一规定。
- 表 9-3 新增 `prior_release_record_id` 与 `as_of_watermark` 两个字段名。

## 流程调整：改由 Gemini 一次性改写全书（2026-11-15）

### 原因

作者认为第 9 章样章"像技术文档，而不是技术图书"，并决定把全部材料和改写要求打包，交给 Gemini 一次性改写全书，多轮迭代自检，不再逐章改写、逐章审阅。

### 任务包

- 源文件：`gemini/`（`README.md`、`TASK.md`、`STYLE.md`、`CHECKLIST.md`、`reference/ch09_kiro_draft.md`）。
- 生成脚本：`tools/build_gemini_pack.py`，产物为 `dist/google-data-agent-r2-pack.zip`。包内还有基线、事实台账、分析与计划、原稿（阶段 0 版本）、图与图源码。
- 自检脚本：`tools/check_r2.py`。除术语、事实、残留和引用检查外，新增两端的文风指标：平均句长 30–65 字、列表字数 ≤ 20%、单句段落 ≤ 35%、散文段落平均 ≥ 120 字、每万字表格 ≤ 2.5 张、每千字证据标签 ≤ 2 个。阈值用原稿和试写稿校准：原稿平均句长 103–141 字，试写稿列表占比 41%、段落平均 64 字，两者都会被拦下。`STYLE.md` 中的目标示意段落平均句长 39 字、段落平均 132 字、无列表，可以通过。
- 篇幅口径改为 `check_r2.py` 的"各章正文与表格非空白字符数"。原稿按此口径约 29.8 万字，目标 21–26 万字。README 中的"39 万字"是旧口径。

### Gemini 交付后由 Kiro 完成

1. 合并到 `rewrite/book-r2`，重跑 `check_r2.py`；
2. 渲染修改过的图；
3. 用脚本重建书前页目录与图表索引，更新 `book/README.md`；
4. 核实 `NEW_FACTS.md` 中的新事实；
5. 交作者审阅。

## 自检脚本加固：用于第 2 轮交付的验收（2026-11-15）

第 2 轮任务包已发给 Gemini，原稿不再改动。全书评审中发现的问题，凡能用脚本判断的，都加进了 `tools/check_r2.py`，在 Kiro 验收第 2 轮稿时使用。Gemini 手上的第 2 轮包里仍是旧版脚本，所以新增项可能在第 2 轮稿中报出，需要再返工一轮或由 Kiro 修正。

### 新增 ERROR

- 范围：附录（`appendices/`）纳入检查；参考资料一节也检查假名、Drive 链接、转义、工程日志用语和事实错误。
- 残留：日文假名；工程日志用语（`google_api_calls`、`agent_runs`、"出版总装"、"工程对比表"）。
- 证据标签：写法变体（［G1, D1］、［G1/Preview］、（G1）、半角 [G1]）；G1–G4、D1–D4、X1 被用作门禁或模式编号（讲解标签体系本身时不报）。
- 结构：正文内联 Mermaid；代码块被拆成一词一行；章内与跨章整段重复；图表标题编号重复；引用不存在的节号、表号、图号或章号。
- 实验编号：DA-0xx 不在事实台账中（疑似编造）；附录 A 存在时，正文引用的编号必须列入附录 A。
- 全书必须出现的已核实事实：F02 `big_query_max_billed_bytes`、F03 `ca-bq-job`、F04 `data-agent-kit-plugin`、F05 `2026-07-28`、F08 `invocationConfig.serviceAccount`。
- 事实：A2A v0.3 与 `/.well-known/agent.json`（F06）；MCP 2025-06-18 / 2025-11-25（F05）；"四级"服务账号优先级（F08）；`genai-toolbox`（F11，"原名"等合法提及除外）；`DataAgentReference`（F12）；lookupContext 的 HTTP 400（F15）；会话日志 `user_question` / `thumbs_up_down` 列（新增 F17）；`releaseCommitish`；`incrementalTableConfig.uniqueKey`；`deleteConversation` 与 2026-03-30 同句；第 1 轮 DAK 编造项（`dc569bb`、`gemini-extension.json`、`dak-bq`、`GoogleCloudPlatform/data-agent-kit`、"5 类连接器"、"16 个 Skills"）；"3 × 3 = 9"。

### 新增 WARN

LaTeX 公式；繁体残字；代码块未标语言或语言标错；有序列表编号不连续；单一归属关键词在非归属章出现超过 2 次（selected tables、3 MB、schema 流与 Python 停用、四种上下文模式）；`listMessages` 1,000 与 `QueryData`（无法核实）；"评分卡/Scorecard"（F13）；依赖失败写成 DISABLED；24 小时过期范围写宽；F09（由 ERROR 改为 WARN，否定句不报）。

### 修正

- F01 原来对所有 `2026-03-30` 报错，但这一天也是 `ca-bq-job` 标签和新增数据源的正确日期。现在只在与 schema 流、Python 停用同句时报错。
- 事实检查前先把"2026 年 3 月 30 日"统一为 ISO 日期。原稿 ch06 用的就是中文日期，旧规则漏报。

### 校准结果

| 稿件 | ERROR | WARN | 新增项命中的主要问题 |
| :--- | ---: | ---: | :--- |
| 阶段 0 原稿（`book/`） | 466 | 414 | 标签变体与复用、5 处整段重复（ch03 一处、ch09 四处）、列表编号、缺失的 F02–F04 |
| R1.1 原稿（`main`） | 530 | 416 | 另有 25 处内联 Mermaid、6 个被拆碎的代码块 |
| Gemini 第 1 轮稿 | 149 | 85 | 编造的实验编号 DA-001、002、004、011、013、014、015；ch12 有两张"表 12-1"，正文引用的表 12-2、表 10-3 不存在；DAK 编造项 41 处；"四级"服务账号 16 处；假名 2 处（ch07 参考资料、ch14）；繁体残字 3 处 |

第 1 轮审查（`review/gemini-round1.md`）手工找到的正文问题，新脚本都能自动报出。`NEW_FACTS.md` 编号和 `CHANGELOG_R2.md` 统计不在正文里，仍需人工核对。另外它还发现了 3 类人工审查漏掉的问题：编造的实验编号、重复的表号和失效的表引用。

### 脚本无法判断、验收时需人工核对的事项

- ch14 时间线：v2 口径的批准日期必须早于 DA-009 补数使用它的日期（原稿 v2 于 11-08 批准，却用于 10-03 的 S1）。
- ch14 修订语义：r2 是新 task 还是同一 task 的新 attempt，须与 baseline 第 4 节一致。
- ch12 服务账号回退规则在全章内只有一种说法，且与 ch10 一致。
- 图 6-1 是否补上"默认收敛态"与重规划回路，图 8-1 托管 `:chat` 分支是否还在用客户端标签检索作业。
