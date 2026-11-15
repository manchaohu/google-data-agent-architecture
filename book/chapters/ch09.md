# 第 9 章 可信结果与证据

前三章把一次分析请求推进到了执行结束：第 6 章锁定任务契约，第 7 章执行查询并收集证据，第 8 章处理断流与恢复。现在，执行层交给核验层三样东西：

- 一条已在数据库中执行完毕的 SQL：`status.state == "DONE"`，且没有 `errorResult`；
- 一份非空的结果集；
- 一段模型生成的分析摘要。

这三样东西还不能直接交给决策者。数据系统中代价最大的事故，通常不是查询报错，而是执行全部成功、数字看上去合理、实际却算错了。例如 SQL 漏扣了退款，或者退款数据还没到齐。这类错误不会触发任何告警，本书称之为静默语义失效（silent semantic failure）。

本章讨论第 5 平面，也就是结果核验与交付放行层（Verification & Acceptance Plane）。它把三件事分开判定：

1. 执行是否完成，由数据库引擎判定；
2. 证据是否核验通过，由核验层的 L1–L6 判定；
3. 结果能否交付，由交付门禁和验收人判定。

本章的核验设计属于作者参考架构［D1］。其中引用的 Google 接口行为标注为［G1］，Data Agent Kit 插件包的内容标注为［G2］，本地语义引擎实验标注为［X1］。

## 9.1 执行成功不等于结果正确

### 9.1.1 一次语义引擎实验

很多 Data Agent 方案把"验证"简化为两步：先对 SQL 做一次 dry-run，再看查询能否返回非空结果。研究记录 DA-006 用一个开源语义引擎检验了这个假设［X1］。

实验环境如下：Linux，Python 3.12.14，wrenai 0.17.1，wren-core-py 0.8.2，DuckDB 2.0.0，sqlglot 30.30.0，PyArrow 26.0.1［13］。实验对象是一个净销售额语义模型 `sales_net`。

一条查询从语义模型走到结果，要经过五个技术阶段：

1. **模型编译**。`validate_project` 与 `build_json` 检查语义模型（MDL）的语法、实体关系和度量表达式，产出静态 manifest。
2. **策略检查**（`SQL_POLICY_CHECK`）。拦截非只读语句和越界的模型引用。
3. **逻辑规划**（dry-plan）。把面向模型的查询展开成目标方言的 CTE SQL。模型里定义的已支付过滤和净额公式被内联进 CTE，外层保留时间过滤和分组。
4. **数据库预检**（dry-run）。把展开后的 SQL 交给数据库做 Schema 绑定检查。对应 BigQuery 的 `configuration.dryRun = true`［G1］［6］。
5. **执行**（query）。数据库扫描数据并返回结果。

实验得到四个结论［X1］。

第一，dry-plan 通过不代表 SQL 能执行。查询 `SELECT invented_column FROM sales_net` 引用了一个不存在的列。它通过了编译和 dry-plan，并产出了包含这个列名的 `planned_sql`。原因是 dry-plan 还没有连接数据库，不做列级绑定。这个错误直到 dry-run 才被拦下。

第二，策略检查和规划报错是两道独立的防线。

- 对模型发起 `DELETE FROM sales_net`：无论 `strict` 取何值，都在 `SQL_POLICY_CHECK` 以 `BLOCKED_STATEMENT` 阻断。
- 绕过语义层、直接引用模型之外的物理表：`strict=True` 时在 `SQL_POLICY_CHECK` 以 `MODEL_NOT_FOUND` 拒绝；`strict=False` 时穿过策略检查，到 `SQL_PLANNING` 才因找不到模型报 `INVALID_SQL`。

所以，不能依赖规划器碰巧报错来代替显式的范围策略。

第三，金额类型在传输中保持精确。引擎返回 PyArrow 的 `decimal128(38,0)`，JSON 序列化层把它存为整数分字符串。这样既避免了浮点误差，也避免把金额字符串按字典序排序。

第四，五个阶段全部通过，结果仍然可能是错的。实验构造了对照工程 `project_wrong_definition`。它的模型名、`strict=True` 和外层查询都不变，只在模型公式中去掉了退款扣减 `refund_minor`。这个工程顺利通过了全部五个阶段，返回 25000 分（250 元）。已批准的净额是 23000 分（230 元）。

表 9-1 回答一个问题：每个阶段能发现什么，又漏掉什么。

**表 9-1：五个技术阶段与独立核验的能力和盲区**

| 阶段 | 能拦截 | 拦不住 |
| :--- | :--- | :--- |
| 1 模型编译 | MDL 语法错误、悬空引用、循环依赖 | 公式漏项、物理列缺失 |
| 2 策略检查 | 非只读语句；`strict=True` 时的越界表 | 数据库的行列级权限与 IAM |
| 3 dry-plan | 模型关联路径缺失、不支持的语法 | 不存在的列（如 `invented_column`） |
| 4 dry-run | 不存在的表和列、类型不兼容、预估扫描量超限 | 空结果、截断、扇出、公式漏扣退款 |
| 5 执行 | 运行期错误、资源超限 | 口径错误、迟到数据；只要 SQL 合法就返回 `DONE` |
| 独立核验（L1–L6） | 口径错配、扇出、截断、数据未就绪、加总不守恒、越界归因 | 依赖事先锁定的任务契约、基准和就绪元数据 |

前五个阶段回答"SQL 能否正确执行"。只有第六步回答"结果是否符合业务口径"。这第六步就是本章的 L1–L6。

### 9.1.2 同一个偏差，三种成因

核验层发现结果与基准不一致时，不能笼统归为"模型幻觉"。同样是 250 元对 230 元（230 − 250 = −20 元），背后有三种不同的成因［D1］：

- **实现缺陷**（DA-006）。口径是 v2，数据快照是 S1，退款早已入库。但 SQL 或语义模型漏扣了退款，算出 250 元。这是算错了，核验层必须阻断，结果不得交付，也不得写入查询示例库。
- **口径升级**（DA-008）。快照和实现都正确，变的是指标定义：v1 不扣退款，v2 扣退款。按 v1 算出的 250 元是当时合法的原报，不是缺陷。按 v2 算出的 230 元是一次重述。
- **迟到数据**（DA-009）。口径是 v2，SQL 也正确。但在快照 S0，退款还没入库，所以同一条 SQL 算出 250 元。到快照 S1，退款入库，结果变为 230 元。S0 的结果只能作为初步结果交付。

本章处理第一种，并为第三种提供就绪门禁。第二种和第三种如何形成修订版本，见第 14 章。

## 9.2 L1–L6 核验层

L1–L6 按顺序执行。前一层不通过，就不再执行后面的层，直接按该层的规则分流。图 9-1 画出了六层的顺序和各层的出口。

**图 9-1｜L1–L6 核验层与出口**

![图 9-1：L1–L6 核验层与出口](../figures/fig_09_01.svg)

*图 9-1 执行产物依次经过 L1–L6，每层不通过时走向各自的出口。*

本节为作者参考设计［D1］，引用的 Google 接口行为单独标注。

### 9.2.1 L1 执行完整性

L1 确认执行确实结束了，而且没有出错。它检查两件事：

- 流是否正常闭合。CA API（Conversational Analytics API）的 `chat` 方法以流的形式返回消息［G1］［1］。它可能在 HTTP 200 之后，通过 HTTP/2 尾部（trailers）返回错误［G1］［5］。所以，只有流的观察结果是 `OK`，才算闭合。
- 作业是否成功。BigQuery 作业的 `status.state` 为 `DONE`，且没有 `status.errorResult`［G1］［6］。

流的观察结果为 `INTERRUPTED`、`TRAILER_ERROR` 或 `UNKNOWN` 时，任务转入第 8 章的对账恢复流程。残缺的流文本不得当作结论展示。作业失败时，按失败根因分流，见第 8 章 8.4 节。

### 9.2.2 L2 契约一致性

L2 确认实际执行的查询没有偏离任务契约。它检查三件事：

- **表范围**。用 SQL 解析器列出查询引用的全部表，确认它们都属于 `allowed_tables`。数据代理配置中的"所选表"（selected tables）对部分数据库连接器只是引导，不是访问控制［G1］［4］。真正的访问边界必须放在数据库 IAM 上，见第 12 章。
- **期间与必选谓词**。`WHERE` 子句保留了契约中的 `report_period`（左闭右开）和必选过滤条件，例如已支付状态。模型在内部重试时可能改写 SQL，这一项防止过滤条件被悄悄丢掉。
- **候选 SQL 与实际 SQL 一致**。流里的 `generatedSql` 只是候选［G1］［2］。实际执行的语句以作业的 `configuration.query.query` 为准［G1］［6］。两者规范化后语义应一致。

L2 也检查指标所需的成分是否都在。例如契约指定 `metric_id = "net_sales_v2"`，那么 SQL 必须关联并扣减 `sales.refunds`。

不通过时，核验状态记为 `FAILED_SEMANTICS`，结果阻断。

### 9.2.3 L3 关系代数安全

L3 确认 SQL 的聚合方式不会把数算错。它检查三件事：

- **1:N 关联已预聚合**。一笔销售明细可以对应多笔退款。如果不先按 `line_id` 聚合退款就直接关联求和，销售额会被重复累加。第 3 章 3.4.2 节用小样本证明了这一点。L3 检查关联右侧是否已按连接键聚合，或者要求查询命中已认证的视图或 Verified Query 模板。
- **聚合顺序**。半可加指标（如期末余额、时点库存）不得跨期直接 `SUM`。比率指标（如毛利率）不得对行级比率直接 `AVG`，必须先分别聚合分子和分母，再用 `SAFE_DIVIDE` 相除。
- **精度与单位**。金额全程保持整数分或 `NUMERIC` 定点类型。以分计的 `23000` 不得未经换算就写成 23000 元。数字字符串不得按字典序排序。

不通过时，核验状态记为 `FAILED_SEMANTICS`，结果阻断。

### 9.2.4 L4 结果完整性

SQL 正确，客户端拿到的结果仍可能不全。CA API 对返回结果有容量上限：单个 `DataResult` 最多 3,000,000 字节，超出部分按整行截断；Looker 连接器最多 5,000 行；数据库连接器最多 1,000 行［G1］［4］。这些上限的说明见第 7 章 7.2.2 节。如果应用把截断后的明细再求和，合计就会偏小。

L4 检查两件事：

- **无截断**。要么已把分页全部取回，要么确认聚合已在 SQL 中完成，返回行数远低于上限。
- **维度覆盖**。分项结果覆盖了契约要求的全部维度值。例如产品 A、B、C 都在，没有因为当期为零或基期为零而缺行。

L4 的做法取决于数据源和调用方权限。只有 BigQuery 路径会在流中返回作业句柄 `bigQueryJob`［G1］［2］。表 9-2 回答一个问题：不同条件下，L4 怎样确认结果完整。

**表 9-2：L4 的条件化核验**

| 数据源与权限 | 探索性任务 | 正式任务 |
| :--- | :--- | :--- |
| BigQuery，可调用 `jobs.get` | 采用流内 `DataResult`；接近 3,000,000 字节时提示截断 | 用 `jobs.getQueryResults` 核对 `totalRows`［7］；缺页则补齐，或确认聚合已下推 |
| BigQuery，不能调用 `jobs.get` | 采用流内结果 | 确认聚合已在 SQL 内完成；核验状态最高为 `CONDITIONALLY_VERIFIED` |
| Looker | 检查是否达到 5,000 行 | 达到 5,000 行时禁止客户端再汇总，改为在 Looker 侧上卷粒度 |
| Cloud SQL、AlloyDB、Spanner | 采用流内结果 | 聚合必须下推为 `GROUP BY`；不得拉明细到应用端求和 |

无法补齐时，结果降级为 `EXPLORATORY`，只供内部参考，不得用于正式汇报。

### 9.2.5 L5 数据就绪

SQL 写对了，结果也取全了，数字仍可能不对，因为上游数据可能还没到齐。9.1.2 节的迟到数据就是这种情况：在快照 S0，`line_id = 'L4'` 的两笔退款（800 分与 1200 分，合计 20 元）尚未入库，正确的 SQL 算出了 250 元。

L5 在放行前比较两个时间：

- 任务契约中报告期的排他上界，例如 `2026-10-01`；
- 每张依赖表的已验证水位，包括主表 `sales.orders` 和退款表 `sales.refunds`。

水位可以从三处获取：BigQuery 的 `INFORMATION_SCHEMA.PARTITIONS`、Dataplex 自动数据质量扫描结果，或企业自建的批次水位登记表［G1］［8］［9］。

| 比较结果 | 判定 | 处置 |
| :--- | :--- | :--- |
| 所有依赖表的水位都已越过期末，且退款回记窗口已关闭 | 就绪 | 进入 L6 |
| 任一依赖表水位滞后，或回记窗口未关闭 | 未就绪 | 按 `unclosed_policy` 处置 |

未就绪时，核验层不把任务退回 SQL 规划器。SQL 本身没有错，改写查询解决不了数据未到的问题。处置方式由任务契约中的 `unclosed_policy` 事先规定：

- 正式报送任务进入 `WAITING_DATA_READINESS`，等待上游补齐；
- 允许预览的内部任务以 `PRELIMINARY` 等级交付，结果上标明截至水位。迟到数据到达后，系统生成修订版本，原因为 `LATE_DATA_INGESTION`。

五态就绪门禁的完整定义见第 14 章 14.3 节。

### 9.2.6 L6 对账与表述

L6 是交付前的最后一层。它先核对数字，再核对文字。

数字方面有三项检查：

- **分项守恒**。互斥分项的基期值、当期值和差额，分别加总后等于合计行，按整数分严格相等。如果结果同时含毛额、折扣、退款和净额，逐行检查毛额 − 折扣 − 退款 = 净额。
- **独立基准**。结果与独立来源一致，例如已认证视图或 Verified Query 模板的结果，按整数分严格相等。
- **零基数**。基期为 0 时，增长率标记为 `N/A_ZERO_BASE`。出现 `Infinity`、`NaN`，或者把分母换成 1 算出的增长率，一律拦截。

文字方面有两项检查：

- **数字零漂移**。从摘要中提取全部金额、差额、百分比和方向词（增长、下降），逐项与已核对的派生表比较。单位、舍入或正负号不一致时，用参数化模板重写这段文字。
- **算术贡献与因果分离**。按产品分组的汇总表只能支持算术贡献的陈述。例如"净销售额下降 40 元，主要来自产品 B（−80 元），新产品 C（+50 元）抵消了一部分"。这张表不能证明产品 B 为什么下降。原因可能是需求下滑、缺货、竞品降价或渠道调整，表里没有任何一项的证据。

模型自行写出的因果解释，从正式结论中剥离。需要保留时，放进 `FOLLOWUP_QUESTIONS`［G1］［2］，或标为"待验证的排查假设"，并写明需要补充哪些数据，例如库存、流量或价格实验。

对账失败时，结果阻断并转人工。只有越界因果时，剥离后放行。

## 9.3 核验报告与交付记录

### 9.3.1 核验结果写入证据图

第 7 章建立了证据图：原始观察只追加、不修改，观察之间的关联边可以追加新版本，见第 7 章 7.3 节。第 5 平面在这张图上增加两类记录：核验报告和交付发布记录。本节为作者参考设计［D1］。

核验报告（VerificationReport）绑定 `(task_id, revision_no)`，记录 L1–L6 每一层的结果和命中的规则。它本身也是一条只追加的观察。核验层改判时，追加一份新报告，不修改旧报告。

核验也会推动证据关联边升级。例如流刚结束时，`sql_1` 到作业 `J_901` 的关联边状态是 `CANDIDATE`，依据是两者出现在同一 `attempt_id` 的流中。随后核验层调用 `jobs.get("J_901")`，确认作业为 `DONE`，且执行的 SQL 与候选一致。于是它追加一个新版本，状态为 `VERIFIED`。新版本写明依据 `verification_basis = "bq_jobs_get_ast_match"`，以及核验时间和核验者身份。

### 9.3.2 交付发布记录

每次向用户或下游系统交付结论，都生成一条交付发布记录（DeliverableRelease），以 `release_record_id` 标识。它与任务的执行状态分开：任务可以已经 `COMPLETED`，而它的交付记录后来被新版本替代。

表 9-3 列出交付发布记录的主要字段。

**表 9-3：DeliverableRelease 的主要字段**

| 字段 | 取值或含义 |
| :--- | :--- |
| `release_record_id` | 交付记录标识 |
| `task_id`、`revision_no` | 产生这份交付物的任务 |
| `deliverable_type` | `ANALYSIS_RESULT` 或 `ENGINEERING_CHANGE` |
| `release_tier` | `EXPLORATORY`、`PRELIMINARY`、`FORMAL` |
| `lineage_status` | `ACTIVE` 或 `SUPERSEDED` |
| `prior_release_record_id` | 被替代的前一版本 |
| `revision_reason` | `LATE_DATA_INGESTION`、`METRIC_DEFINITION_UPGRADE`、`DEFECT_CORRECTION` |
| `as_of_watermark` | 交付时依据的数据水位 |

交付记录的内容一经写入就不再修改。新版本写入时带上 `prior_release_record_id` 和 `revision_reason`，同时把旧版本的 `lineage_status` 改为 `SUPERSEDED`。旧版本的金额、快照摘要和水位证据都保留。这样，审计时可以说清每一次数值变化的原因：是迟到数据、口径升级，还是缺陷修正。修订账本（RevisionLedger）的完整设计见第 14 章 14.4 节。

### 9.3.3 执行成功的查询不自动进入示例库

有些系统把执行成功的"问题—SQL"对自动写入示例库，供后续相似问题参考。9.1.1 节的实验说明了这种做法的风险：漏扣退款的 SQL 通过了全部五个技术阶段［X1］。如果它被自动写入示例库，后续每次检索都可能把错误口径带进新的查询。

因此，参考架构在第 5 平面与第 2 平面之间设一道隔离［D1］：

1. 线上生成的候选 SQL 和执行回执，默认只写入观察账本，用于排障、成本归因和离线回放。它们不会自动写入数据代理的 `exampleQueries`，也不会自动成为 Knowledge Catalog 的查询模板。
2. 一条查询要升格为 Verified Query 模板，必须满足四个条件：
   - 通过 L1–L6 核验；
   - 经过领域数据工程师和指标负责人的人工审查；
   - 完成参数化，去掉写死的日期和偶然出现的筛选条件；
   - 绑定一个不可变的上下文发布包 `release_id`，经正式发布流程进入第 2 平面。

## 9.4 工程变更的核验

数据工程变更的交付物不是一个数字，而是提交到代码库和数仓的变更。核验原则不变：执行成功不等于结果正确。

Data Engineering Agent 生成计划和工作区代码草稿，由工程师审阅后再执行［G1］［12］。Data Agent Kit 1.3.0 新增的 Dataform 远程 MCP，让编码代理也能走同一条路径［G2］［15］。无论哪个入口，变更都要通过四道质量门禁才能放行［D1］：

- **Q1 编译**。`.sqlx` 文件声明了粒度、增量合并键 `uniqueKey` 和分区策略。Dataform 编译无错误、无循环依赖，所有动作的写入目标都在 `authorized_write_set` 内。
- **Q2 单元测试**。在固定的合成输入上运行，输入覆盖正常订单、一笔明细多次部分退款、跨期迟到退款和格式损坏记录。全量分支和增量分支的结果都与基准一致。
- **Q3 运行期断言**。工作流运行时执行绑定的 Dataform 断言，例如主键唯一、净额恒等式、迟到退款对账［G1］［10］。下游动作可以声明依赖断言，断言失败时下游不执行［G1］［11］。
- **Q4 受影响键回归**。切换对外视图前，比较受影响业务键在变更前后的汇总差额，确认等于预期的修正量。

四道门禁全部通过后，生成一条交付记录：`deliverable_type = ENGINEERING_CHANGE`，`release_tier = FORMAL`。然后切换对外视图。完整流程见第 10 章 10.4 节。

## 9.5 平台边界与分级核验

### 9.5.1 平台提供什么，企业自建什么

Google 的服务提供了核验所需的原始线索，但不替企业做业务核验。

CA API 提供流式消息、`generatedSql`、`bigQueryJob`、`DataResult` 等结构化字段［G1］［2］。BigQuery 中的对话分析只执行只读查询，阻止 DDL 和 DML［G1］［3］。BigQuery 的作业接口可以回查实际执行的 SQL、状态和分页［G1］［6］［7］。这些都是 L1–L4 的输入。但 CA API 不会把结果与企业的口径基准对账，不会检查回记窗口是否关闭，也不会检查分项是否守恒［D1］。

Data Agent Kit（DAK）的情况相同。DAK 把 BigQuery、Spark、Dataflow、Dataform、Bigtable 等产品的 MCP 工具和 Agent Skills 装进开发者自己的编码代理。每一步都以开发者本人的 IAM 身份执行［G1］［14］。编码代理通过 BigQuery MCP 拿到的查询结果，同样只说明 SQL 执行成功。

DAK 把一部分检查写进了 skill。例如 `bigquery-graph-author` 要求先用实际数据核对每条关系，再请用户批准建图计划；`accidental-data-loss-prevention` 要求在不可逆操作前取得用户同意［G2］［15］。这类检查有用，但它们在提示层执行，不产出可审计的核验报告，也不能阻止模型跳过。按 1.3.0 的 41 个 skill 名称看，没有一个以业务结果对账为职责［G2］［15］。skill 内部是否包含对账步骤，本书没有逐一核实［U］。

所以，无论 Agent 是托管的 CA API，还是装了 DAK 的编码代理，L1–L6、确定性派生函数和交付发布记录都要由企业自己构建［D1］。

### 9.5.2 按风险分级核验

完整的 L1–L6 要多次调用控制面接口和元数据接口，会增加延迟。并非每个问题都需要最高强度。参考架构按交付用途分为三级［D1］。

表 9-4 回答一个问题：每一级做哪些核验，最高能交付到哪个等级。

**表 9-4：分级核验**

| 级别 | 典型场景 | 核验内容 | 最高 `release_tier` |
| :--- | :--- | :--- | :--- |
| 轻量级 | 个人探查、维度摸底 | L1、L2 表范围；L4 只看流内结果是否接近上限 | `EXPLORATORY` |
| 标准级 | 部门周报、月报，常规看板问答 | 完整 L1–L6；优先命中 Verified Query；有权限时回查作业 | `PRELIMINARY` 或 `FORMAL` |
| 严格级 | 对外披露、口径重述、生产管道变更 | 完整 L1–L6；必须命中已批准视图或模板；L5 未就绪时只能等待；工程变更走 Q1–Q4 与人工审批 | `FORMAL` |

轻量级的结果只在当前会话中参考，不能导出为正式报表。严格级以更长的等待和更多的人工审批，换取核心经营数据不出口径事故。

## 9.6 案例：季度净销售额的三次核验

本节用全书的主算例演示 L1–L6：2026Q3 相对 Q2 的净销售额。Q2 为 27000 分（270 元），Q3 为 23000 分（230 元）。分产品看，A 从 90 元降到 80 元，B 从 180 元降到 100 元，C 从 0 元增到 50 元。总差额为 −40 元，即 −14.81%。案例一基于 DA-006 实验［X1］，案例二、三基于本地原型［D1］。本节没有调用 Google 云服务。

### 案例一：执行成功，漏扣退款

某次执行没有命中标准模板。生成的 SQL 只算了 `gross_minor - discount_minor`，漏掉了 `refund_minor`。查询执行成功，`status.state == "DONE"`，返回 Q3 合计 25000 分（250 元）［X1］。

- L1 通过：流正常闭合，作业成功。
- L2 不通过：契约指定 `net_sales_v2`，该指标要求关联并扣减 `sales.refunds`，但 SQL 中没有退款关联和扣减表达式。

核验状态记为 `FAILED_SEMANTICS`，结果阻断。假如 L2 漏检，L6 的独立基准对账也会发现差异：230 − 250 = −20 元。这条 SQL 不得写入示例库。系统改用绑定正确口径的模板重新执行。

### 案例二：SQL 正确，退款未到

这次 SQL 使用正确的 `net_sales_v2` 口径，并按 `line_id` 预聚合退款。

快照 S0 为 2026-10-02 08:00。此时 `line_id = 'L4'`（2026-09-30 成交，折后 12000 分）的两笔退款 800 分与 1200 分尚未入库，回记窗口为 `OPEN`。查询返回 250 元。

- L1–L4 通过：作业成功，SQL 符合契约，聚合方式正确，结果无截断。
- L5 不通过：`sales.refunds` 的回记窗口未关闭。

这个任务允许预览，所以以 `PRELIMINARY` 交付 250 元，并标明"截至 2026-10-02 08:00 的数据，季末退款尚未关账，结果可能修订"。

快照 S1 为 2026-10-03 08:00。两笔退款入库，合计 2000 分，回记窗口为 `CLOSED`。系统重新执行同一条 SQL，得到 230 元，L1–L6 全部通过。新的交付记录 `release_tier = FORMAL`，`revision_reason = LATE_DATA_INGESTION`，并指向 S0 的交付记录。S0 记录的 `lineage_status` 改为 `SUPERSEDED`。两者相差 230 − 250 = −20 元，全部来自迟到的退款。

### 案例三：守恒检查与因果剥离

S1 的正式结果进入 L6。

分项守恒检查如下：

- Q2：90 + 180 + 0 = 270 元，等于合计；
- Q3：80 + 100 + 50 = 230 元，等于合计；
- 差额：(−10) + (−80) + (+50) = −40 元，等于 230 − 270 = −40 元；
- 产品 C 基期为 0，增长率已标记为 `N/A_ZERO_BASE`。

候选摘要中有两类内容：

- 算术陈述："Q3 净销售额环比下降 40 元（−14.81%），主要来自产品 B（−80 元），新产品 C（+50 元）抵消了一部分。"数字与派生表一致，保留。
- 因果推断："下滑源于 Q3 市场需求疲软或仓库缺货。"汇总表中没有需求或库存数据，这句话从正式结论中剥离，移入 `FOLLOWUP_QUESTIONS`。

剥离后，结果以 `FORMAL` 交付，核验报告和交付记录写入证据图。

## 9.7 小结

- 执行成功、核验通过、可以交付，是三件事，分别由引擎、核验层和交付门禁判定。
- DA-006 实验中，漏扣退款的模型通过了编译、策略检查、dry-plan、dry-run 和执行五个阶段，只有独立核验能发现它［X1］。
- 同样的 250 对 230，可能是实现缺陷、口径升级或迟到数据。三者的处置完全不同。
- L1–L6 依次检查执行完整性、契约一致性、关系代数安全、结果完整性、数据就绪、对账与表述。每层有自己的出口。
- 核验报告和交付发布记录只追加，替代关系和修订原因写在新记录上。
- 执行成功的查询不自动进入示例库。
- 工程变更走 Q1–Q4 四道门禁，放行后生成 `ENGINEERING_CHANGE` 类型的交付记录。
- CA API 和 DAK 提供执行线索与提示层护栏，业务核验由企业自建。

第四篇将从单次执行转向工程生产、协作与治理，第 10 章先讨论数据工程变更的完整生命周期。

## 参考资料

以下资料的核实日期为 2026-11-08 至 2026-11-15。

1. Google Cloud. Conversational Analytics API REST v1: projects.locations.chat. https://docs.cloud.google.com/gemini/data-agents/reference/rest/v1/projects.locations/chat
2. Google Cloud. Conversational Analytics API REST v1: Message（`generatedSql`、`bigQueryJob`、`DataResult`，以及 `TextType` 的 `FINAL_RESPONSE`、`FOLLOWUP_QUESTIONS` 等取值）. https://docs.cloud.google.com/gemini/data-agents/reference/rest/v1/Message
3. Google Cloud. Conversational analytics in BigQuery（只读执行边界）. https://docs.cloud.google.com/bigquery/docs/conversational-analytics
4. Google Cloud. Conversational Analytics API known limitations（`DataResult` 3,000,000 字节、Looker 5,000 行、数据库 1,000 行；selected tables 不是安全设置）. https://docs.cloud.google.com/gemini/data-agents/conversational-analytics-api/known-limitations
5. Google Cloud. Conversational Analytics API frequently asked questions（HTTP 200 之后通过 trailers 返回的错误）. https://docs.cloud.google.com/gemini/data-agents/conversational-analytics-api/frequently-asked-questions
6. Google Cloud. BigQuery REST v2: Job（`configuration.query.query`、`configuration.dryRun`、`status.state`、`status.errorResult`）. https://docs.cloud.google.com/bigquery/docs/reference/rest/v2/Job
7. Google Cloud. BigQuery REST v2: jobs.getQueryResults（`totalRows`、`pageToken`、`jobComplete`）. https://docs.cloud.google.com/bigquery/docs/reference/rest/v2/jobs/getQueryResults
8. Google Cloud. INFORMATION_SCHEMA.PARTITIONS view. https://docs.cloud.google.com/bigquery/docs/information-schema-partitions
9. Google Cloud. Auto data quality overview. https://docs.cloud.google.com/knowledge-catalog/docs/auto-data-quality-overview
10. Google Cloud. Dataform: Test data with assertions. https://docs.cloud.google.com/dataform/docs/test-data
11. Google Cloud. Dataform: Set dependencies. https://docs.cloud.google.com/dataform/docs/dependencies
12. Google Cloud. Data Engineering Agent overview. https://docs.cloud.google.com/gemini/data-agents/data-engineering-agent/agent-overview
13. Wren AI. wrenai 0.17.1（PyPI）. 与 wren-core-py 0.8.2、DuckDB 2.0.0、sqlglot 30.30.0、PyArrow 26.0.1 一起用于 DA-006 实验. https://pypi.org/project/wrenai/0.17.1/
14. Google Cloud Blog. Data Agent Kit is now GA: bring Google Data Cloud to any coding agent（2026-09-30）. https://cloud.google.com/blog/topics/developers-practitioners/data-agent-kit-is-now-ga-bring-google-data-cloud-to-any-coding-agent
15. GoogleCloudPlatform. data-agent-kit-plugin（1.3.0，`skills/` 与 `mcp.json`）. https://github.com/GoogleCloudPlatform/data-agent-kit-plugin
