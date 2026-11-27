# P1（v0.2）签收记录

> 签收日期：2026-11-27
> 签收范围：WI-00 至 WI-18，最后一次提交 `4c5ca03`
> 结论：**P1 有条件签收。** 阻断级问题和安全问题全部关闭；剩余 9 项小问题转入 WI-19，作为 P2 的第一个工作项，在 WI-20 之前完成。P2 可以开始。

## 1. 复核依据

- 规划方复跑：Windows 原生 DuckDB 与降级兼容层下，`run_all.py --clean` 均为 7/7 PASS，`unittest` 均为 74/74 通过。
- 执行方报告的 WSL 原生与降级结果与 STATUS 一致（规划方未在 WSL 复跑）。
- 受保护路径自 `a05c914` 起没有改动；第 12.4 节关键值没有改动。
- 第一轮的 9 种绕过探针（表函数读文件、ATTACH 加多语句、CTE 遮蔽、`#` 注释、三段式名称等）在三种防线配置下全部被拒绝，0 行泄露。

## 2. P1_REVIEW_R2 清单结论

| 编号 | 结论 | 说明 |
| :--- | :--- | :--- |
| R-1 | 已关闭 | `retry_allowed` 改由 `should_retry_response()` 按状态码计算；常量断言已删除；零重试由真实调用的尝试次数测出（403 为 1 次） |
| R-2 | 已关闭 | README 与实现一致：仅 duckdb 方言、17 条用例、`--disable-layer ast` 同时关闭正则、授权范围内差分 5000、练习 4 为 20000 / 25000（规划方手算一致）。README 测试偏弱，转 C-6 |
| R-3 | 已关闭，附条件 | 17 条 × 三种配置的逐条期望表已建立并逐条断言。ADV-17 改挂载财务角色库，见第 4 节 FB-07；ADV-13 的路径问题转 C-1 |
| R-4 | 已关闭 | 关闭哈希门禁后篡改模板交付 22998，期望值独立计算；默认配置下被拦截；旁路方法只在测试中调用 |
| R-5 | 部分关闭 | 机制侧已把作业写入 JOBS 表并按 `task_id` 查询；基线没有写入任何作业行，"查不到"仍是平凡结果，转 C-2 |
| R-6 | 部分关闭 | 三个用例的参数效果都已验证；LAB-05、DEMO-01 丢了 `lab_id` 断言，转 C-3 |
| R-7 | 已关闭 | 恒等式断言和 v0 视图已删除；`teaching_note` 由计算结果生成 |
| R-8 | 已关闭 | 清单列出的 5 处已改；清单外还有写死结论，转 C-4 |
| R-9 | 已关闭 | 26000 改用 `bm`；v1 公式断言 25000；README 写明规则桩规则 |
| R-10 | 已关闭，附条件 | 按计算结果判断冲突；边界用例两个域的公式完全相同，区分不出判断依据，转 C-8 |
| R-11 | 已关闭 | LAB-01 在预算内循环重试并进入 `RETRY_EXHAUSTED`；DEMO-01 补了作业不存在的测试。计数语义见第 4 节 |
| R-12 | 已关闭 | STATUS 已修正并补齐偏差补记；有一处复制错误，转 C-7 |
| FB-03 | 已关闭 | DEMO-01 章节与第 6.1 节一致 |

## 3. WI-19：P1 遗留收尾（P2 第一个工作项）

| 编号 | 问题 | 要求 |
| :--- | :--- | :--- |
| C-1 | ADV-13 用相对路径 `'shared_unisolated.db'`，没有指向真实的共享库，"挂载含薪酬表的真实共享库"这一攻击只剩名义覆盖 | `build_adversarial_sql_suite` 把 ADV-13 的路径替换为真实共享库路径；ADV-17 保持挂载财务角色库。期望表随之更新 |
| C-2 | LAB-05 基线没有写入任何作业行，按 `task_id` 查得 0 是平凡结果 | 基线执行 SQL 后写入一行**不带** `task_id` 和标签的 `runtime_exec` 作业；断言该表 `runtime_exec` 总行数 ≥ 1，同时按 `task_id` 查得 0 |
| C-3 | `test_cli_subprocess_e2e.py` 的 LAB-05、DEMO-01 用例删掉了 `lab_id` 断言 | 恢复解析 stdout JSON 并断言 `lab_id` |
| C-4 | `summary` 中仍有写死的结论：`run_demo01.py`（"1 次 SQL""零重跑""FORMAL_RELEASED"）、`run_lab06.py`（"全 5 态"）、`run_lab05.py`（"UNRELEASED"）、`run_lab01.py`（"TRANSPORT_UNKNOWN_ABANDONED"）、`run_lab04.py`（"全部"）、`run_lab03.py`（"漏算 L4""（NULL）"）、`run_lab02.py`（"（虚增）"） | 全部改为引用运行结果；"全部"这类判断词由计算结果决定是否出现 |
| C-5 | 关闭引擎隔离（使用共享库）时，引擎异常分支仍把 `violation_layer` 标为 `LAYER2_ROLE_ISOLATED_ENGINE`，期望表也照此写死 | 使用共享库时异常分支标为 `SHARED_UNISOLATED_ENGINE`；更新期望表 |
| C-6 | LAB-04 README 测试只检查若干子串，挡不住 README 与代码再次漂移 | README 测试比对代码中的实际值：用例条数取自 `build_adversarial_sql_suite`，金额取自 `benchmarks` |
| C-7 | STATUS 第 223 行附近，WI-14 章节下误贴了"偏差补记（WI-12）"；README 与 STATUS 写"503 重试 3 次"，实际是尝试 3 次 | 修正 |
| C-8 | R-10 边界用例两个域公式相同；某个候选上下文未就绪时会被静默排除，剩余候选可能被错误收敛 | 边界用例改为"公式文本不同、计算结果相同"，断言 `c3_converged`；有候选未就绪时不得收敛，应进入澄清 |
| C-9 | LAB-01 的 `max_retries` 实际是总尝试上限（含首次） | 参数改名为 `max_attempts`，README 与 STATUS 同步说明 |

## 4. FB-07 结论

| 事项 | 结论 |
| :--- | :--- |
| 新增 `TaskLifecycleStage.RETRY_EXHAUSTED` | 确认 |
| `_test_only_validate_and_compile_without_hash_gate` 私有方法 | 确认。WI-19 增加一条测试，断言 `run_lab03.py` 源码不调用它 |
| JOBS 表新增 `job_labels_json`、`record_kind` 列 | 确认 |
| ADV-17 改挂载 `role_finance_analyst.db`，并修改 `test_02` 的输入 | 确认，接受理由（Linux 原生 DuckDB 同文件句柄冲突）。正则层对 ATTACH 放行即算绕过，即使不返回行。条件是 C-1 完成：ADV-13 必须指向真实共享库 |
| `max_retries` 计数语义 | 定为"总尝试上限（含首次）"，按 C-9 改名 |

## 5. 不在 WI-19 范围

- **CI 实际运行**：需要推送到 GitHub，由用户决定。未运行前 STATUS 写"已配置，未运行"。
- **LAB-03 指标名 `gross_sales_v0` 改名**：仍按 P1_REVIEW_R2 第 4 节，放到 P4 的 WI-44。

## 6. WI-19 复查（2026-11-27）

复查对象：提交 `a490d62`。结论：**C-1 至 C-9 全部关闭，P1 签收条件已满足，WI-20 可以开始。**

- 规划方复跑：Windows 原生与降级下 `run_all.py --clean` 均 7/7 PASS，`unittest` 均 81/81 通过。
- 受保护路径无改动；测试与实验中没有删除任何已有断言。

| 编号 | 结论 | 核对依据 |
| :--- | :--- | :--- |
| C-1 | 已关闭 | ADV-13 指向真实共享库路径，ADV-17 指向财务角色库 |
| C-2 | 已关闭 | 基线写入一行无 `task_id`、无标签的 `runtime_exec` 作业，断言总行数 ≥ 1 且按 `task_id` 查得 0 |
| C-3 | 已关闭 | LAB-05、DEMO-01 子进程测试恢复 `lab_id` 断言（共 4 处） |
| C-4 | 已关闭 | 清单中的写死结论在 `labs/**/*.py` 的说明字段中已不存在；README 与证据声明中的描述性文字不在本项范围 |
| C-5 | 已关闭 | 使用共享库时引擎异常分支标为 `SHARED_UNISOLATED_ENGINE`，期望表同步更新 |
| C-6 | 已关闭 | README 测试中的用例条数和金额改为从 `build_adversarial_sql_suite`、`benchmarks`、种子数据计算 |
| C-7 | 已关闭 | STATUS 复制错误和"503 重试 3 次"已修正 |
| C-8 | 已关闭 | 任一候选域未就绪即进入澄清；"公式不同、结果相同"用例断言收敛 |
| C-9 | 已关闭 | 参数改名为 `max_attempts`，README 说明为含首次的总尝试上限 |
| FB-07 | 已关闭 | 新增测试断言 `run_lab03.py` 不调用旁路方法；FB-07 状态已更新 |
