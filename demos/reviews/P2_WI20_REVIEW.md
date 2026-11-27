# P2 复核：WI-20 迷你 Dataform 模拟器

> 复核日期：2026-11-27
> 复核对象：提交 `b36905c`（WI-20），对照 `demos/LAB_PLAN.md` 第 7.2 节 LAB-11 / LAB-12、`demos/EXECUTION_PROMPTS.md` 提示词 P2-A、`book/chapters/ch10.md`
> 复核方式：复跑全部实验与测试；手算 LAB-12 会用到的数值；逐文件读 `mini_dataform/` 代码与测试；对照 Dataform REST 参考核对 InvocationConfig 字段
> 结论：**模拟器主体可用，手算数值与运行结果一致。存在 1 个配置合并缺陷、1 处由规划方提示词引入的非真实语义、增量表缺少"首次建表 / 增量运行"两套 SQL、若干缺测，以及 fixture 描述与 SQL 不符。完成 WI-20a 后签收 WI-20，签收时只复查本清单。WI-21、WI-22、WI-41 在签收后开始。**

## 1. 复跑结果

- 原生 DuckDB（`demos/labs/.venv`）：`run_all.py --clean --engine native` 7/7 PASS；`unittest` 91/91 通过。
- 受保护路径（`demos/labs-r1/`、`book/`、`demos/LAB_PLAN.md`、`demos/reviews/`、`experiments/`）自 `e1ff854` 起没有改动；第 12.4 节关键值未被修改；没有删除已有断言。
- 模拟器没有注册为实验，没有加入 `run_all`，符合 P2-A 要求。

## 2. 规划方手算核对

| 场景 | 手算 | 运行结果 | 结论 |
| :--- | :--- | :--- | :--- |
| 断言与下游并行（S1 + 2 条脏记录） | 23000 + 5000（L_DIRTY_01）+ 3000（L_DIRTY_02）= 31000，只影响 Q3 | dws Q3 = 31000 | 一致 |
| `INSERT INTO` 重跑 | 退款行 2 × 2 = 4，Q3 = 25000 − 4000 = 21000 | 4 行 / 21000 | 一致 |
| 按 `uniqueKey` MERGE 重跑 | 退款行 2，Q3 = 23000 | 2 行 / 23000 | 一致 |
| `dependOnDependencyAssertions = true` | 断言返回 2 行，下游阻断 | dws `SKIPPED` | 一致 |

## 3. 必须修复（WI-20a 范围）

| 编号 | 问题 | 要求 |
| :--- | :--- | :--- |
| W-1 | `models.py` 中 `CodeCompilationConfig.from_project_defaults` 在传入 override 时，直接取 override 的 `default_database`、`schema_suffix`、`table_prefix`，`default_schema` 也总是取到类默认值 `"dwd_commerce"`，只有 `vars` 做了合并。只要调用方传了 override，项目级 `defaultDatabase` / `defaultSchema` / `schemaSuffix` / `tablePrefix` 就全部丢失。LAB-11 的 `--schema-suffix` 练习会直接踩到这个问题 | override 的各字段改为 `Optional`，`None` 表示未设置。逐字段合并，优先级为 override 显式值 > 项目默认 > 类默认；`vars` 按键合并。新增测试：项目默认带 `tablePrefix = "proj_"`、`schemaSuffix = "dev"`，override 只设 `vars` 时，target 仍带前缀和后缀；override 显式设 `schemaSuffix = "pr88"` 时覆盖项目值 |
| W-2 | `InvocationConfig.depend_on_dependency_assertions` 不是真实语义。Dataform REST 的 InvocationConfig 只有 `includedTargets`、`includedTags`、`transitiveDependenciesIncluded`、`transitiveDependentsIncluded`、`fullyRefreshIncrementalTablesEnabled`、`serviceAccount` 等字段，没有断言依赖开关（[Dataform REST：InvocationConfig](https://docs.cloud.google.com/dataform/reference/rest/v1/InvocationConfig)）。这个要求是规划方在 P2-A 提示词中写错的，执行方在 FB-08 第 2 项已指出 | 删除该字段及执行器中的覆盖逻辑。需要关闭门禁的场景（LAB-12 基线、现有测试），在内存中深拷贝 fixture，把 `dws_warehouse_daily_net_sales` 的 `dependOnDependencyAssertions` 改为 `false` 后再编译执行，不改 fixture 文件。README 删除相关规则说明 |
| W-3 | 增量动作首次建表、增量运行和 `fullyRefresh` 用的是同一条 SQL，模拟器不支持 `${when(incremental(), "...")}`。fixture 中 `fct_refunds_incremental` 的描述写"支持 lookback_days 回刷窗口"，SQL 却没有用到 `lookback_days`。结果是 3 天与 30 天窗口没有任何差别，`fullyRefresh` 也无法作为恢复手段演示 | 见第 5 节。支持 `${when(incremental(), "<SQL 片段>")}`：片段内可以出现 `${var()}`；incremental 动作的 CompilationResult 同时保存"全量 SQL"（去掉片段）和"增量 SQL"（保留片段）；执行时目标表不存在或开启 `fullyRefreshIncrementalTablesEnabled` 用全量 SQL，否则用增量 SQL；非 incremental 动作使用该宏时编译报错。按第 5 节修改 fixture 并登记 |
| W-4 | `test_09` 写死 `len(official_ids) == 7`，LAB-11 注册后必然失败 | 改为断言注册表中没有模拟器条目，不依赖实验总数 |
| W-5 | 缺测 | 补以下测试：(a) 引用未定义的 `${var()}` 时编译失败并带原因码；(b) 动作前不存在的表（`existed_before = False`）在恢复后被删除；(c) 编译后整 24 小时判为过期，差 1 秒仍有效；(d) 改动 vars 或 SQL 后内容哈希不同；(e) MERGE 模式下 incremental 动作缺 `uniqueKey` 时失败，原因码 `MISSING_UNIQUE_KEY`；(f) 第 5 节的增量场景：首次运行用全量 SQL，第二次用增量 SQL，开启 `fullyRefresh` 后用全量 SQL，并断言第 5 节的三组数值 |
| W-6 | MERGE 用事务内 `DELETE … USING` + `INSERT` 替代（DuckDB 1.1.3 不支持 `MERGE INTO`，FB-08 第 1 项）。替代写法与真实 MERGE 有三处差异：用 `IS NOT DISTINCT FROM` 匹配，NULL 键会互相匹配；源数据有重复键时不报错；`INSERT … SELECT *` 按列位置写入 | 接受替代写法。README 写明这三处差异。另外实现重复键检查：暂存表中 `uniqueKey` 有重复时，在改动目标表之前失败，原因码 `MERGE_DUPLICATE_SOURCE_KEY`（BigQuery 的 MERGE 在一条目标行匹配多条源行时会报错），并补测试 |
| W-7 | 教学用开关没有和真实字段区分开；`WorkflowInvocationResult.expired_rejected` 永远是 `False`，过期时实际抛出异常，这个字段没有用途 | README 增加一张表，列出 `incremental_write_mode = "insert"`、`non_hermetic`、`allow_expired` 等教学反例开关，注明"真实 Dataform 无对应字段"。删除 `expired_rejected` |

## 4. FB-08 裁决

| 项 | 裁决 |
| :--- | :--- |
| 1. 用 `DELETE` + `INSERT` 替代 MERGE | 接受，按 W-6 补文档和重复键检查 |
| 2. InvocationConfig 级断言依赖覆盖 | 不接受，按 W-2 删除。这是规划方提示词的错误，P2-A 提示词已同步更正 |
| 3. 快照放在 `_mini_dataform_snapshots` schema；原先不存在的表记 `existed_before = False`，恢复时 `DROP TABLE` | 接受，按 W-5(b) 补测试 |
| 补充：24 小时过期边界 | 接受 `>=`（整 24 小时即过期），README 标注为 [D1] 建模选择 |

FB-08 由执行方在 WI-20a 中标注"已确认（见 `demos/reviews/P2_WI20_REVIEW.md` 第 4 节）"。

## 5. 迟到退款与回刷窗口（规划方决定）

**问题**：种子数据中两笔 L4 退款发生于 10-01、10-02，10-03 入库，最多晚到 2 天。按天调度时 3 天窗口已经能覆盖，3 天与 30 天没有差别。新增一笔迟到退款会改变 S1 的 Q3 净额，破坏第 12.4 节的 23000（DEMO-02、LAB-10 都依赖它）。

**决定**：不新增退款，不改 `seed_orders_refunds.json`。在 `fixtures/mini_dataform_project.json` 中新增场景定义 `late_arrival_scenario`，只供 LAB-12、DEMO-02 和模拟器测试使用：

| 运行 | 运行时刻（UTC） | `as_of_date` | 源表 `sales_refunds` 内容 |
| :--- | :--- | :--- | :--- |
| run 1 | 2026-10-02T08:00:00Z | 2026-10-02 | S0（空） |
| run 2 | 2026-10-17T08:00:00Z | 2026-10-17 | S1 的两笔 L4 退款，`ingested_at` 在本场景中改写为 2026-10-17T06:10:00Z 和 2026-10-17T07:30:00Z |

- 两笔退款发生后约 15 天才到达，与 ch10.6"签收 15 天后才产生退货回执"一致。`ingested_at` 的改写只在加载本场景时进行，种子文件和 LAB-06 的 S0 / S1 语义不变。
- `fct_refunds_incremental` 的增量片段语义：保留 `occurred_at >= as_of_date 当天 00:00 UTC − lookback_days 天` 的退款。具体 SQL 写法由执行方决定。
- fixture 默认 vars（`as_of_date = 2026-10-03`、`lookback_days = 3`）下窗口起点是 09-30，两笔退款仍在窗口内，现有测试的 31000 / 21000 / 23000 不变。

**期望值**（run 1 先建表，run 2 为增量运行）：

| run 2 配置 | 窗口起点 | 增量表行数 | dws Q3 净额 |
| :--- | :--- | :--- | :--- |
| `lookback_days = 3` | 2026-10-14 | 0 | 25000 |
| `lookback_days = 30` | 2026-09-17 | 2 | 23000 |
| `lookback_days = 3` + `fullyRefresh` | 不过滤 | 2 | 23000 |

测试中的期望值来自 `benchmarks`（S0 = 25000、S1 = 23000）和测试内用纯 Python 按窗口起点筛选退款的结果，不得取自被测 SQL。

## 6. 其他口径决定

- **DEMO-02 的 −2000 来源**：r1 = 25000 是第 5 节 run 2 在 3 天窗口下发布的结果（管道漏掉迟到退款），不是"S0 快照"。工程任务把 `lookback_days` 改为 30（ch10 示例代码中的值）后重跑得到 23000，r2 = 23000，parent 为 r1，delta = −2000，原因码 `LATE_REFUND_INGESTION`。
- **"下游吸收 2 条"的测量位置**：断言目标 `fct_order_settlement` 中 `order_id` 为空的记录数为 2；下游 `dws_warehouse_daily_net_sales` 是聚合表，吸收体现为 Q3 净额 31000（比 23000 多 8000，正好是 2 条脏记录金额之和）。两处都要断言。门禁开启时 dws 为 `SKIPPED`，吸收 0 条。

以上决定已写入 `LAB_PLAN.md` 第 7.2 节 LAB-12、DEMO-02 规格卡和第 12.4 节。

## 7. 可以延后的问题

| 问题 | 归入 |
| :--- | :--- |
| 公开的 dry-run / 爆炸半径接口（不执行，只返回 InvocationConfig 子图会写的目标） | WI-21（LAB-11） |
| 编译期增量退化告警：incremental 动作没有 `${when(incremental(), ...)}` 片段时，每次运行都会全量读源表 | WI-21 |
| 声明源表（declaration），让写集审查区分读源和写目标 | WI-21 |
| 纯编译测试在降级兼容层下运行（编译不依赖 DuckDB，现在整体 SKIP） | WI-21 |
| WAP 候选表与原子切换、发布指针回退 | WI-22（LAB-12） |
| view / operations 动作的快照覆盖，快照清理 | WI-22 |
| 测试：MERGE 中途失败回滚、多列 `uniqueKey`、失败注入与取消同时发生 | WI-22 |

## 8. WI-20 签收条件

1. W-1 至 W-7 全部关闭，STATUS 新增 WI-20a 条目逐条记录。
2. 共享 fixture 的改动按第 12.2 节第 7 条登记，原有 7 个实验在四个象限（Windows / Linux × 原生 / 降级兼容层）全部通过；降级兼容层下模拟器测试 SKIP 并输出原因。
3. FB-08 标注"已确认"。
4. 第 12.4 节 LAB-12 新增的回刷窗口数值由 W-5(f) 测试断言。

## 9. WI-20a 执行提示词

配合提示词 0 使用。

```text
本轮执行 WI-20a：WI-20 迷你 Dataform 模拟器复核问题修复。依据 demos/reviews/P2_WI20_REVIEW.md 第 3 至 6 节。

1. 逐条修复 W-1 至 W-7，每条都要有对应测试。
2. 按第 5 节在 fixtures/mini_dataform_project.json 中新增 late_arrival_scenario，并修改 fct_refunds_incremental 的 SQL 与描述。不改 seed_orders_refunds.json。
3. W-5(f) 的期望值来自 benchmarks 和测试内的纯 Python 窗口筛选，不得取自被测 SQL。
4. 在 PLAN_FEEDBACK.md 的 FB-08 下标注"已确认（见 demos/reviews/P2_WI20_REVIEW.md 第 4 节）"。
5. 本工作项不实现 LAB-11 / LAB-12，不做第 7 节列出的延后项。
```
