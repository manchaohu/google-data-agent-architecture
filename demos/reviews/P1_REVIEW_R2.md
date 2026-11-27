# P1 第二轮复核（WI-17）

> 复核日期：2026-11-27
> 复核对象：提交 `3632a23`（WI-17），对照 `demos/reviews/P1_REVIEW.md` 和修订后的 `demos/LAB_PLAN.md`
> 复核方式：复跑全部实验与测试、重放第一轮的漏洞探针、逐项读代码
> 结论：**阻断级问题全部关闭。还剩 12 项范围很小的问题，主要是写死残留、断言强度和文档不同步。完成 WI-18 后签收 P1，签收时只复查本清单，不再全面复核。**

## 1. 复跑结果

- 原生 DuckDB：`run_all.py --clean` 7/7 PASS；`unittest` 63/63 通过。
- 受保护路径（`demos/labs-r1/`、`book/`、`demos/LAB_PLAN.md`、`demos/reviews/`、`experiments/`）自 `692f155` 起没有改动。
- 第 12.4 节关键值没有被修改。

## 2. 第一轮问题的关闭情况

| 编号 | 结论 | 依据 |
| :--- | :--- | :--- |
| B-1 命令行参数丢弃 | 已关闭 | 规划方重放：`run_lab04.py --output-dir X --disable-layer both --sql "SELECT 1 AS x"`，X 下写出证据文件，`custom_sql_evaluation` 为 ALLOWED / 1 行 |
| B-2 表函数绕过 | 已关闭 | 规划方重放：`read_csv`、`read_text`、`glob` 经完整门禁均被 `LAYER1_AST_TABLE_FUNCTION_GATE` 拒绝；仅引擎侧配置下被 `ENGINE_PERMISSION_DENIED` 拒绝 |
| B-3 ATTACH 绕过 | 已关闭 | 规划方重放：`ATTACH` 加多语句（含带引号写法）在三种配置下都被拒绝，0 行；CTE 遮蔽、`#` 注释、三段式名称也都被拒绝 |
| B-4 写死与同义反复 | 部分关闭 | 见第 3 节 R-1、R-4、R-5、R-7、R-8 |
| M-1 规划器 | 基本关闭 | CTE 与公式改为从上下文锚点解析；残留见 R-9 |
| M-2 C3 | 部分关闭 | 已真实执行得出 23000 / 25000；触发条件仍是短路，见 R-10 |
| M-3 C5 | 已关闭 | 真实 `ALTER TABLE … RENAME COLUMN` 后读列，断言只报 `discounted_minor` |
| M-4 MIXED_CAUSE | 基本关闭 | 四格点与两种顺序由 `benchmarks` 独立算出并断言；残留见 R-7 |
| M-5 对抗矩阵 | 部分关闭 | 用例已补齐 17 条，"仅引擎侧"已同时关闭正则；逐条断言不足，见 R-3 |
| M-6 两次 SUM 差分 | 已关闭 | 改为财务角色经门禁在 `sales_orders` 上做差分，期望值由数据推出（5000） |
| M-7 DEMO-01 | 基本关闭 | L3 截断分支真实走到；恢复先查作业状态；缺"作业不存在"测试，见 R-11 |
| M-8 LAB-01 FAILED | 基本关闭 | 有上限、耗尽终态、CAS 切换；语义瑕疵见 R-11 |
| M-9 CI | 已关闭（配置层面） | 每条命令单独一步。工作流从未在 GitHub 上运行，见第 4 节 |
| 过程记录 | 部分关闭 | PLAN_FEEDBACK 已建，FB-01 至 FB-06 已确认（第 5 节）；STATUS 有不实表述，见 R-12 |

## 3. 剩余问题（WI-18 范围）

| 编号 | 实验 | 问题 | 要求 |
| :--- | :--- | :--- | :--- |
| R-1 | LAB-04 | `retry_allowed` 仍在 `_emit_audit`、`classify_failure_category`、`resolve_dataform_act_as` 中写死为 False，机制段仍有断言 `ast_gate_403_zero_retry` 对这个常量做比较 | 删除对 `retry_allowed` 常量的断言，零重试只以 `execute_with_retry_policy` 测出的尝试次数为准。`retry_allowed` 字段要么删除，要么由重试策略的判定结果填写 |
| R-2 | LAB-04 | README 与实现不一致：第 45 行仍写"解析全部方言"；第 46、50 行仍写"关掉 AST 后由引擎隔离兜底"和"全部 10 条"；第 39 行仍是共享库上的 180000000 差分；练习 2 的预期写"AST 关闭后落入正则门禁"，现在 `--disable-layer ast` 会同时关闭正则 | 按当前实现重写 README 第 2 节和练习表。对抗用例数、差分演示、各配置的拦截层与原因码全部与代码一致；补练习 4 的具体数值 |
| R-3 | LAB-04 | 对抗矩阵断言不足：仅正则配置只断言键存在；AST 配置只断言 `LAYER1_` 前缀；正则绕过下限从 5 降到 4；测试注释写 ">=15"、代码写 13 | 在代码里维护一张逐条期望表（每条用例 × 三种配置的 `status`、`violation_layer`、`reason_code` 前缀），测试逐条断言。恢复或说明正则绕过数量的下限，注释与代码一致 |
| R-4 | LAB-03 | 仍没有"关闭哈希门禁后，被篡改的模板真的执行并交付错误值"的反事实；`test_02` 的替代写法只是正向对照 | 增加一个测试专用开关关闭哈希门禁，用把 `COALESCE(r.refund_minor, 0)` 改成 `COALESCE(r.refund_minor, 1)` 的模板执行，断言交付值为 22998（Q3 已支付明细中 L3、L5 没有退款，各被多扣 1 分；该期望值要由 `benchmarks` 或测试内独立计算得出），并断言默认配置下同一模板被拦截 |
| R-5 | LAB-05 | 机制侧没有按 `task_id` / `job_id` / 标签关联 JOBS 表的查询；基线"无法关联"查的是从未写入的 `%UNLINKED%`，结果 0 是平凡的 | 让执行器把每步作业写入合成 JOBS 表（带 `labels.task_id`、`attempt_id`）。机制段用 SQL 按 `task_id` 聚合出该任务的作业与字节；基线执行同样的 SQL 但不写标签，演示按 `task_id` 查不到 |
| R-6 | LAB-04、DEMO-01、LAB-05 | 子进程命令行测试偏弱：LAB-04 用 `SELECT 1` 只证明能跑；DEMO-01 同时改了快照和预算，无法区分是哪个参数起作用；LAB-05 `--retries` 只检查回显 | LAB-04 用带引号敏感表 SQL 分别跑 `--disable-layer none / ast / both`，断言三种结果不同；DEMO-01 每次只改一个参数；LAB-05 断言 `--retries` 改变累计扫描量 |
| R-7 | LAB-06 | 新增的 `conservation_residual == 0` 断言代数上恒成立；`teaching_note` 写死了 0 和 −2000；`revision_ledger.py` 仍创建 `v_sem_gross_sales_v0` 视图（LAB-06 已不用） | 删除恒等式断言；`teaching_note` 中的数字改为引用计算结果；删除 v0 视图和映射 |
| R-8 | 多个 | `summary` / `difference` 中仍有写死内容：LAB-04 "3 种写法""（0 行泄露）"；LAB-06 "账本归档值 25000 分"；DEMO-01 "（0 泄漏）"；LAB-03 "2026-09-30 … 13000"；LAB-02 "11 资源分 2 批" | 全部改为引用运行结果的变量 |
| R-9 | LAB-02 | 边界段 `boundary_wrong_formula_produces_26000` 用字面量；`test_04` 改用 v1 公式时只断言 SQL 形状，没断言结果；裸 Schema 下"有 gross_minor 就用 gross_minor"、缺预聚合锚点时按子串 `settled` 拼过滤条件，这两条规则 README 没写 | 26000 改用 `bm["q3_gross_minor"]`；v1 公式测试断言结果为 25000；README 的规则桩说明列出这两条规则 |
| R-10 | LAB-02 | C3 触发条件仍是 `domain_scope is None` 短路，算出的 `distinct_formula_count` 没有参与判断 | 召回多个域后，比较两个口径的计算结果：结果不同才进入澄清；增加一个"两个域口径相同"的边界用例，断言不触发澄清 |
| R-11 | DEMO-01、LAB-01 | DEMO-01 缺"作业不存在"的恢复测试；LAB-01 重试一次失败就终止，不管剩余预算，并借用 `ABORTED_BUDGET` 作为终态 | DEMO-01 补作业不存在的测试；LAB-01 在预算内继续重试，耗尽后进入专门的终态（如 `RETRY_EXHAUSTED`），测试 `max_retries=3` 时连续失败的尝试次数 |
| R-12 | STATUS | WI-17 条目有不实表述（"三层均断言 violation_layer 与 reason_code""无同义反复与写死数字""移除特判"）；第一轮要求每个已有 WI 条目都追加"偏差补记"，WI-04、WI-10 至 WI-13 没有 | 修正 WI-17 条目，如实写已完成和未完成部分；为 WI-04、WI-10 至 WI-13 补"偏差补记"（没有偏差也写"无"）；WI-18 条目按 R-1 至 R-12 逐条记录 |

## 4. 不纳入 WI-18 的事项

- **CI 实际运行**：工作流只有在推送到 GitHub 后才会运行。是否推送由你决定。在推送并跑通之前，STATUS 中写"CI 配置已就绪，未在 GitHub 上运行"，不得写"已验证"。
- **LAB-03 T05 毛额指标名 `gross_sales_v0`**：这是 LAB-03 的合法用法（T05 毛额 26000），与 LAB-06 无关。名字里的 `v0` 容易让读者误以为与 D-6 冲突，放到 P4 的 WI-44 一并改名为 `gross_sales`，并在附录 A 勘误清单中记录。

## 5. PLAN_FEEDBACK 确认

| 条目 | 规划方结论 |
| :--- | :--- |
| FB-01 LAB-06 v0 口径 | 已确认。v0 视图残留按 R-7 清理 |
| FB-02 CI 位置 | 已确认，按 D-8 |
| FB-03 DEMO-01 改 `recovery.py`、章节列表 | 已确认 `recovery.py` 的改动。章节列表以 `LAB_PLAN.md` 第 6.1 节为准，WI-18 中把 DEMO-01 的 `book_chapters` 改为第 6.1 节的列表 |
| FB-04 WSL 虚拟环境 | 已确认，按 D-9 |
| FB-05 越权宣布阶段完成 | 已确认已纠正 |
| FB-06 WI-17 改共享模块 | 已确认 |

## 6. 执行提示词（配合提示词 0 使用）

```text
本轮执行 WI-18：P1 第二轮复核遗留问题修复。依据 demos/reviews/P1_REVIEW_R2.md。

1. 完整阅读 demos/reviews/P1_REVIEW_R2.md。第 3 节 R-1 至 R-12 每一项都要处理；第 4 节的事项不在本轮范围；第 5 节是规划方对 PLAN_FEEDBACK 的结论，其中 FB-03 要求把 DEMO-01 的 book_chapters 改为 LAB_PLAN.md 第 6.1 节的列表。
2. 每修一项，先写一个修复前会失败的测试，确认失败后再修复，再确认通过。
3. 在 STATUS.md 新增 WI-18 条目，按 R-1 至 R-12 逐条记录：修复方式、新增或修改的测试名、修复前后的测试结果。只写实际做到的内容；有做不到或只做了一部分的，如实写明并登记到 PLAN_FEEDBACK.md。
4. 在 PLAN_FEEDBACK.md 中把 FB-01 至 FB-06 的状态更新为"规划方已确认（P1_REVIEW_R2 第 5 节）"。
5. 不允许修改第 12.4 节关键值，不允许为了通过测试而放宽已有断言。如果确实需要调整某个已有断言，先写 PLAN_FEEDBACK.md 并停下。
6. 完成后在 Windows 原生、Windows 降级、WSL 原生、WSL 降级四个组合下运行全部实验和测试，结果写进 STATUS。
7. 单独提交，提交信息以 "WI-18:" 开头。不要开始 P2 的任何工作项。
```
