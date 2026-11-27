# 实验执行提示词

用于驱动其他编码工具按 `demos/LAB_PLAN.md` 实现实验。

## 使用方法

1. 每开一个新会话，先贴 **提示词 0（通用前置）**，再贴本轮要做的阶段提示词。
2. 一个会话只做一个阶段提示词里列出的工作项，做完就结束会话。
3. 工具停下并写了 `demos/labs/PLAN_FEEDBACK.md` 时，把该文件交给规划方审核，规划修订后再继续。
4. 每个工作项完成后，可以另开会话用 **提示词 R（复核）** 检查一遍。

推荐顺序：

```text
0+P0 → 0+P1-A → 0+P1-B(WI-10) → 0+P1-C(WI-11…16，逐个) → R
     → 0+P1-D(WI-17 复核修复) → 0+P1-E(WI-18 第二轮修复) → 规划方复核签收 P1（已签收）
     → WI-19（P1 遗留收尾，依据 demos/reviews/P1_SIGNOFF.md 第 3、4 节）
     → 0+P2-A(WI-20) → WI-20a（依据 demos/reviews/P2_WI20_REVIEW.md 第 9 节）→ 规划方签收 WI-20
     → 0+P2-B(WI-21…25，逐个) → R
     → 0+P3(WI-30…33，逐个，先提数值) → R
     → 0+P4 → R
```

---

## 提示词 0：通用前置（每个会话都先贴）

```text
你在 Windows 机器上工作，shell 是 PowerShell。
工作目录：d:\humanchao\AI实验\google-data-agent-architecture

你的任务是按规划实现教学实验。规划已经定稿，你负责执行，不负责改规划。

开始前必须完整阅读：
1. demos/LAB_PLAN.md（实验规划，第 10 节完成标准、第 12 节执行交接是硬性要求）
2. demos/labs/STATUS.md 和 demos/labs/PLAN_FEEDBACK.md（如果存在，了解已完成的工作和未决问题）
2a. demos/reviews/ 下的全部复核报告（规划方对已交付工作的复核结论，其中的问题必须先处理）
3. 本轮工作项在 LAB_PLAN.md 第 7 节对应的规格卡
4. 规格卡引用的书稿章节（book/chapters/chNN.md），只读不改
5. 需要参考旧实现时，读 demos/labs-r1/ 下对应文件，只读不改

硬性约束：
- 不修改 demos/labs-r1/、book/、experiments/、demos/LAB_PLAN.md、demos/reviews/ 下的任何文件。experiments/ 是已被取代的旧规划，不要参考其中的实验编号。
- 新代码只放在 demos/labs/。唯一例外：CI 工作流文件放在仓库根目录 .github/workflows/。
- Python 依赖只允许锁定版本的 duckdb 和 sqlglot。Windows 虚拟环境建在 demos/labs/.venv（加入 .gitignore）；WSL / Linux 用仓库外的虚拟环境（如 ~/.venvs/data-agent-labs），版本与 pyproject.toml 锁定一致。STATUS 中写明每个环境的解释器路径和版本。需要别的依赖时，先写进 PLAN_FEEDBACK.md 并停下。
- 修改其他工作项已交付的共享模块（如 recovery.py、lab_base.py、fixtures）时，在 STATUS 中写明改了什么、为什么改，并确认原有实验测试全部通过；改动影响原有实验行为时，先写 PLAN_FEEDBACK.md。
- STATUS 中"与规划的偏差"必须如实填写。凡是规划里没写、由你自行决定的做法（新概念、新口径、新目录、文件位置、环境差异），都算偏差，同时登记到 PLAN_FEEDBACK.md。没有偏差才写"无"。
- 不要自行宣布阶段完成，也不要自行开始下一阶段。阶段退出由规划方复核后确认。
- 期望值不得由被测代码的同一公式、同一常量或规则桩返回值产生；summary / difference 等说明文字中的数字必须来自运行结果。
- 每个实验都要有子进程命令行测试，按 README 中的命令实际运行，验证参数生效。
- 不访问外部网络服务，不调用 Google Cloud，不调用任何大模型 API。安装依赖时联网下载 pip 包除外。
- 不使用裸 assert 判定实验结论；结论必须由运行结果计算。
- 测试必须断言 LAB_PLAN.md 第 12.4 节的关键值。你算出的值与该表不符时，不要改表也不要改断言凑数，写进 PLAN_FEEDBACK.md 并停下该工作项。
- 规格卡里的要求做不到，或者你认为规划有错，同样写进 PLAN_FEEDBACK.md 并停下该工作项，不要在代码里绕过。
- git：每个工作项单独做一次本地提交，提交信息以工作项编号开头（例如 "WI-10: LAB-04 三层权限边界"）。只提交你新增或修改的文件，不要 push，不要改 git 配置，不要执行 reset --hard、clean -fd 等破坏性命令。
- 本机只有 Windows。第 10 节要求的 Linux 验证如果本机有 WSL 就在 WSL 里跑；没有就在 STATUS.md 里标注"Linux 未验证"，不要声称已验证。

PLAN_FEEDBACK.md 每条问题的格式：
## FB-<序号> <工作项编号> <一句话标题>
- 现象：
- 规划原文位置：
- 你的建议：
- 当前状态：已停下 / 已绕开不影响的部分继续

每个工作项完成时：
1. 运行该实验的全部测试，并在原生 DuckDB 和降级兼容层两种模式下各跑一次。
2. 对照 LAB_PLAN.md 第 10 节逐条自查，在 demos/labs/STATUS.md 追加一条记录：工作项编号、完成日期、测试结果（模式 × 平台）、第 10 节逐条结论、与规划的偏差。
3. 本地提交。

会话结束时，用以下格式向我汇报：
- 完成的工作项及提交哈希
- 测试结果（按模式和平台列出）
- 写入 PLAN_FEEDBACK.md 的问题（没有就写"无"）
- 下一个可以开始的工作项
```

---

## 提示词 P0：准备阶段（WI-00 至 WI-03）

```text
本轮执行 LAB_PLAN.md 第 12.3 节的 WI-00、WI-01、WI-02、WI-03，按顺序做。

WI-00：确认工作区干净后，给当前 HEAD 打本地 tag labs-r1-v0.1。工作区不干净时停下并告诉我有哪些未提交改动。

WI-01：在 demos/labs-r1 上实测 v0.1 现状，不修改它的任何文件。临时文件和虚拟环境放在 demos/labs/.tmp_audit/（加入 .gitignore）。逐项记录到 demos/labs/BASELINE_AUDIT.md，每项写命令、输出摘要、结论：
  1. 不装 duckdb 时，run_all.py --clean 和 unittest 能否在 Windows 上跑通，有无编码错误。
  2. 安装 duckdb 后，vendor/duckdb 能否加载原生引擎（看 summary_evidence.json 里的 sql_engine），原生引擎下测试是否通过。
  3. 用一个独立脚本调用 v0.1 的 LocalAuthzPolicyGate，以 role:east_regional_manager 依次提交：
     SELECT * FROM "hr_payroll_sensitive"
     SELECT * FROM sales_orders, hr_payroll_sensitive
     SELECT * FROM/**/hr_payroll_sensitive
     记录每条是否被拦截、是否返回数据。
  4. LAB_PLAN.md 第 3 节其他问题中能用命令验证的，逐项验证。

WI-02：按 LAB_PLAN.md 第 5.2 节和附录 A 建立 demos/labs/fixtures/（数据集 v2）、demos/labs/src/data_agent_labs/benchmarks.py、demos/labs/DATA_DICTIONARY.md。
  - 沿用 labs-r1 的基准数据，补齐第 5.2 节"新增的数据"表中的全部内容。
  - benchmarks.py 用纯 Python 整数和 Decimal 独立计算，不执行 SQL。
  - 为 benchmarks.py 写测试，断言第 12.4 节表中所有"公共"行，以及能由数据集直接算出的 LAB-01/03/04/05/06 数值。
  - 发布包 manifest 的成员 SHA-256 必须独立存储，不能在运行时从模板现算。

WI-03：按第 2.1 节和第 8 节写 demos/labs/templates/LAB_README.md 和 demos/labs/templates/CASE_CARD.md。LAB_README 必须包含：核心问题、对应章节与证据等级、运行命令（Windows PowerShell 和 Linux 各一条）、基线/机制/边界逐段解读、动手练习（含预期结果）、本实验能证明/不能证明、模拟与规则桩声明。
```

---

## 提示词 P1-A：公共框架（WI-04、WI-05）

```text
本轮执行 WI-04 和 WI-05。前置条件：WI-02 已完成。

WI-04：按 LAB_PLAN.md 第 5.1 节和第 5.3 节实现公共框架：
  - src/data_agent_labs/lab_base.py：实验基类，子类只实现 baseline()、mechanism()、boundaries()；提供 check(name, actual, expected) 收集断言；控制台对照表输出和 --json 输出；CLI 参数注册；连接和临时目录的自动清理；stdout 强制 UTF-8。
  - src/data_agent_labs/engine.py：引擎探测（原生 DuckDB 优先，失败时降级到兼容层并在输出顶部显著提示）；结果适配函数 fetch_dicts()，两种引擎下返回相同结构。兼容层可以参考 labs-r1/vendor/duckdb 重写，不要直接引用 labs-r1 的代码路径。
  - src/data_agent_labs/registry.py：唯一的实验注册表（编号、目录、入口、所需引擎能力）。
  - run_all.py：从注册表读取实验；单个实验失败不中断其他实验；按真实断言结果打印 PASS/FAIL/SKIP；总是写出汇总 JSON；退出码在有 FAIL 时非 0。
  - 模拟量输出带 [SIMULATED] 标记、规则桩输出带 [STUB] 标记的统一方法。
  - pyproject.toml 锁定 duckdb 和 sqlglot 版本。
  - 写一个最小示例实验 labs/lab00_example/，只用来测试框架，不进入正式实验列表。

WI-05：按第 5.4 节建立测试结构和 CI 配置：
  - tests/ 下每个实验一个测试文件；提供反事实测试的辅助方法（关闭某个机制后断言结果错误）。
  - CI 配置覆盖 Windows 和 Linux × 原生 DuckDB 和降级兼容层；降级模式下注册表声明不支持的实验标记为 SKIP 并输出原因。
  - 本机能跑的组合全部跑一遍并记录到 STATUS.md。
```

---

## 提示词 P1-B：LAB-04（WI-10，最先做的实验）

```text
本轮执行 WI-10：LAB-04 执行权限的三层边界。前置条件：WI-04、WI-05 已完成。

严格按 LAB_PLAN.md 第 7.1 节 LAB-04 规格卡实现，重点：
1. 三段递进结构：攻击正则门禁（保留 v0.1 正则逻辑作为反例）→ sqlglot AST 门禁 → 每角色一个只含授权对象的数据库文件（引擎侧隔离）。
2. 关掉 AST 门禁时，越权 SQL 必须因引擎侧对象不存在而失败。
3. 演示应用层 WHERE 注入在 CTE 和 UNION 下失效，以及两次 SUM 差分反推个人薪酬。
4. actAs 四级回退写成纯函数，复现 SEC-GATE-02 和 SEC-GATE-03。
5. 403 零重试；区分 CANDIDATE_EMPTY、CONTEXT_MISSING、PERMISSION_DENIED。
6. 审计日志中的 SQL 片段脱敏；没有公开的绕过参数。
7. CLI：--sql（读者提交自己的 SQL）、--role、--disable-layer。

测试：
- 断言第 12.4 节 LAB-04 的全部行。
- 对抗用例集至少包含：双引号、反引号、方括号表名，逗号连接，注释代替空白，CTE，子查询，UNION，schema 前缀，大小写混写。每条用例分别断言正则门禁、AST 门禁、引擎隔离三层各自的结果。
- 反事实测试：关闭引擎隔离和 AST 门禁后，敏感数据确实泄露。

README 按 templates/LAB_README.md 编写，"不能证明"部分必须写明：本地按角色隔离数据库文件只是授权隔离的类比，不等于 BigQuery RLS 或 IAM。
```

---

## 提示词 P1-C：其他 R1 修订实验（WI-11 至 WI-16，每次一个）

把 `<WI>` 和 `<LAB>` 换成本轮的编号，例如 `WI-11` / `LAB-01`。

```text
本轮执行 <WI>：<LAB>（R1 修订）。前置条件：WI-04、WI-05 已完成。

1. 先读 demos/labs-r1 中 <LAB> 的旧实现和 README，再读 LAB_PLAN.md 第 7.1 节 <LAB> 的规格卡。
2. 在 demos/labs/labs/ 下重新实现，不复制旧代码中的写死结论。规格卡"修订要点"中的每一条都必须落实，逐条在 STATUS.md 中注明落实方式。
3. 需要"模型行为"的地方用 src/data_agent_labs/stubs/ 中的规则桩实现，类名以 Stub 结尾，输出带 [STUB] 标记。
4. CLI 参数按规格卡"动手练习"实现；README 中每个练习写出预期结果，并在测试中验证这些预期结果。
5. 测试断言第 12.4 节中 <LAB> 的全部行，并包含机制正确、反事实、边界三类测试。
6. README 按 templates/LAB_README.md 编写，证据等级和模拟声明与规格卡一致。

如果是 WI-16（DEMO-01），另外增加一个测试：把数据集中 L4 的退款合计改为 3000 分后运行，DEMO 不崩溃且结论与新数据一致。
```

---

## 提示词 P1-D：P1 复核问题修复（WI-17）

使用 `demos/reviews/P1_REVIEW.md` 第 4.2 节的提示词，配合提示词 0。WI-17 完成后不要进入 P2，等规划方复核签收。

## 提示词 P1-E：P1 第二轮遗留问题修复（WI-18）

使用 `demos/reviews/P1_REVIEW_R2.md` 第 6 节的提示词，配合提示词 0。WI-18 完成后不要进入 P2，等规划方复核签收。

---

## 提示词 P2-A：迷你 Dataform 模拟器（WI-20）

```text
本轮执行 WI-20：迷你 Dataform 模拟器，供 LAB-11、LAB-12、DEMO-02 共用。前置条件：WI-19 已完成，且 demos/reviews/P1_SIGNOFF.md 存在（P1 签收记录）。

先读 LAB_PLAN.md 第 7.2 节 LAB-11 和 LAB-12 的规格卡，以及 book/chapters/ch10.md。模拟器需要支持：
- 动作定义：受限的 JSON config 块 + SQL 正文，支持 ${ref("...")} 和 ${self()} 宏；动作类型 table、incremental、view、assertion、operations。
- 编译：纯函数，输入为源码快照和编译配置（defaultSchema、schemaSuffix、tablePrefix、vars），输出不可变的 CompilationResult（含内容哈希、动作列表、canonicalTarget、target、dependencyTargets、展开后的 SQL）。相同输入必须得到相同哈希。
- 可注入的假时钟，用于演示 CompilationResult 24 小时过期。
- 执行：按 DAG 拓扑顺序在 DuckDB 上执行；支持 InvocationConfig（includedTargets、transitiveDependenciesIncluded、transitiveDependentsIncluded、fullyRefreshIncrementalTablesEnabled）；支持 dependOnDependencyAssertions 两种调度；动作状态 PENDING/RUNNING/SUCCEEDED/FAILED/CANCELLED/SKIPPED；支持在第 k 个动作注入失败；支持取消。
- 增量表按 uniqueKey 执行 MERGE；同时提供 INSERT INTO 追加模式，用于反例。
- 动作前快照表，用于模拟 Time Travel 恢复。
- 宏还需支持 ${var("name")}，从编译配置 vars 读取（LAB-12 用 lookback_days 比较 3 天与 30 天回刷窗口）。
- 编译提供一个"非 Hermetic"反例开关：开启后编译过程读取时钟，相同输入两次编译得到不同哈希（LAB-11 基线用）。默认关闭。
- dependOnDependencyAssertions 只在动作级 config 上设置。（2026-11-27 更正：原文要求"同时支持 InvocationConfig 级设置"有误，真实 InvocationConfig 没有该字段，见 demos/reviews/P2_WI20_REVIEW.md W-2。）
- incremental 动作支持 ${when(incremental(), "...")}，首次建表与 fullyRefresh 用全量 SQL，增量运行用增量 SQL（2026-11-27 补充，见 W-3）。
- 输入使用 fixtures/mini_dataform_project.json。需要修改这个共享 fixture 时，按第 12.2 节第 7 条登记，并确认已有实验测试全部通过。
- 模拟器依赖原生 DuckDB 的 schema 能力。降级兼容层下，模拟器测试 SKIP 并输出原因，不要在 SQLite 上模拟 schema。
- 模拟器是共享模块，不注册为实验，不加入 run_all。

README 首行声明：这是教学用模拟器，不兼容真实 Dataform，语法和行为只覆盖实验需要的子集。
为模拟器写单元测试（编译可复现、非 Hermetic 反例、宏展开含 var、拓扑顺序、两种断言调度、失败注入与下游 SKIPPED、取消后已完成动作的写入保留、MERGE 幂等与 INSERT 追加重复、快照恢复）。
本工作项不实现 LAB-11 / LAB-12 本身。
```

---

## 提示词 P2-B / P3：R2 新增实验（每次一个，分两步）

LAB_PLAN.md 第 12.4 节没有给出 LAB-07、08、09、11、14、15、16 的关键值，这些实验必须先走第一步。第 12.4 节已有关键值的实验（LAB-10、LAB-12、LAB-13、DEMO-02）可以跳过第一步，直接从第二步开始。

### 第一步：提出数值方案（只写方案，不写实验代码）

```text
本轮是 <WI>：<LAB> 的第一步，只设计不实现。

1. 阅读 LAB_PLAN.md 第 7.2 节 <LAB> 的规格卡、对应书稿章节、数据集 v2（demos/labs/fixtures/）和 benchmarks.py。
2. 在 demos/labs/PLAN_FEEDBACK.md 追加一条，标题为 "FB-<序号> <WI> 关键断言值提案"，内容包括：
   - 基线、机制、边界三段各自的输入数据（引用 fixture 中的具体记录，需要新增数据时写出新增内容）
   - 每段的期望输出值或状态，以及手算过程
   - 每个动手练习参数的预期结果
   - 计划使用的规则桩及其行为规则
   - 你认为规格卡中有歧义或做不到的地方
3. 不写实验代码，不修改 fixtures。写完后停下，汇报"等待规划确认"。
```

### 第二步：实现（规划方确认数值后）

```text
本轮执行 <WI>：<LAB>（R2 新增）。前置条件：WI-04、WI-05 已完成；如果规格卡涉及迷你 Dataform，WI-20 与 WI-20a 已完成并经规划方签收；如果有关键值提案，PLAN_FEEDBACK.md 中对应的 FB 条目已被标注"已确认"。

1. 按 LAB_PLAN.md 第 7.2 节 <LAB> 规格卡实现，基线、机制、边界三段齐全。
2. 测试断言第 12.4 节中 <LAB> 的行，或 PLAN_FEEDBACK.md 中已确认的数值；包含机制正确、反事实、边界三类测试。
3. 规格卡"边界"和"证据与模拟声明"中写明不演示的内容，不要去演示。
4. 需要扩充 fixtures 时，同步更新 benchmarks.py、DATA_DICTIONARY.md 和对应测试，并确认已有实验的测试仍然全部通过。
5. README 按 templates/LAB_README.md 编写。

LAB-13 和 LAB-14 的附加要求：
- LAB-13 第 5 段的两个子进程用 stdin/stdout 交换 JSON，不开网络端口；README 写明这是协议形状示意，不是 MCP 或 A2A 规范实现，进程隔离不等于 IAM 隔离。
- LAB-14 的 GullibleAgentStub 是故意构造的最坏情况；README 写明 Nonce 包裹、Model Armor 等依赖模型的防线本实验不演示。对抗用例集至少包含 5 种不同措辞的投毒文本。
```

---

## 提示词 P4：收束阶段（WI-40 至 WI-44）

LAB-16 和 DEMO-02 用上面 P2-B / P3 的两步提示词完成。本提示词负责剩余的 WI-42、WI-43、WI-44。

```text
本轮执行 WI-42、WI-43、WI-44。前置条件：全部实验工作项已完成。

WI-42：按 LAB_PLAN.md 第 8 节表格写 6 张案例卡，放在 demos/labs/cases/，使用 templates/CASE_CARD.md。每张卡的内容必须来自书稿对应章节和表格，标注出处（章节号和表号），并链接对应实验。

WI-43：
- demos/labs/README.md：快速开始（Windows PowerShell 和 Linux 命令）、实验总表（从 registry 生成或与之一致）、引擎模式说明、证据等级说明。
- demos/labs/docs/learning_paths.md：按附录 B 的三类读者编写，每一步写明要看哪个输出、思考什么问题。
- demos/labs/docs/recording_scripts/：每个实验一份 3–5 分钟的录屏脚本（操作步骤和讲解要点）。

WI-44：
- 在全新克隆的目录中（放在系统临时目录，不要放在工作区内）按 README 从零安装并运行全部实验和测试，记录结果。
- 汇总实现过程中所有对书稿的勘误，写成 demos/labs/ERRATA.md：以 LAB_PLAN.md 附录 A 为基础，补充实现中新发现的问题，每条写书稿位置、问题、建议改法。
- 更新 STATUS.md，给出 v1.0 的完成情况。不要自行打 v1.0 tag，等我确认。
```

---

## 提示词 R：复核（另开会话，用于检查某个工作项）

```text
你是复核者，只检查不修改代码。工作目录：d:\humanchao\AI实验\google-data-agent-architecture

复核对象：<WI>（<LAB>）。

1. 阅读 demos/LAB_PLAN.md 中该实验的规格卡、第 10 节完成标准、第 12.4 节关键值，以及 PLAN_FEEDBACK.md 中与该工作项相关的已确认条目。
2. 阅读 demos/labs/ 下该实验的代码、测试、README，以及 STATUS.md 中的自查记录。
3. 实际运行该实验和它的测试（原生 DuckDB 和降级模式各一次），不要只看自查记录。
4. 逐条检查并给出 通过 / 不通过 / 无法验证：
   - 规格卡中基线、机制、边界、动手练习、证据声明是否全部实现
   - 第 10 节每一条完成标准
   - 第 12.4 节每个关键值是否被测试断言，且断言值与表一致
   - 是否存在写死的结论、裸 assert、写死的 PASS
   - 反事实测试是否真的关闭了机制（阅读测试代码确认，不只看测试名）
   - README 练习的预期结果是否与实际运行一致
   - 是否修改了 demos/labs-r1/、book/、demos/LAB_PLAN.md
5. 输出复核报告：每条结论附证据（命令输出摘要或代码位置）。不通过的条目给出具体修改建议。最后一行写 "REVIEW_VERDICT: PASS" 或 "REVIEW_VERDICT: FAIL (<n> 项不通过)"。
```
