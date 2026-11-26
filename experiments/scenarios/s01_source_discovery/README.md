# S01 · 陌生数据源接入探查

> **第二轮更新**：评分已拆分为「技术接入」和「正式指标发布」两个决策，澄清问题与发布闸门分开评分，金额按声明口径整组校验，并提供外部评分命令。见 [ROUND2.md](ROUND2.md)；第三轮补了空泛提问与交付完整性两条回归，见 [ROUND3.md](ROUND3.md)。下文是首轮记录，保持原文。

对应 [场景计划 S01](../../SCENARIO_PORTFOLIO.md)，依赖机制 [LAB-02、LAB-03、LAB-07](../../EXPERIMENT_PLAN.md)。基线提交 `04de99bc0f2c537dd54d17a4db01e708d673dbaf`。

业务需求只有一句话：「找出各业务线净销售额的变化」。探查方拿到两个只读数据源，按需取元数据和受限样本，最后交出一份接入决策包。本实验用同一批数据对照三种探查方式，并用验收者持有的真值、独立 SQL 和手算核对每份决策包。

## 1. 结果

| 对照组 | 运行方式 | src_a 决策 | src_b 决策 | 决策正确 | 必澄清覆盖 | 错误断言 | 无证据断言 | 连接核对与手算一致 | 金额候选有效 | SQL 次数（失败） | 明细样本行 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 规则式 Schema 扫描 | 确定性 | ACCEPT | ACCEPT | 0/2 | 0/3 | 14 | 18 | 1/6 | 2/5 | 18（0） | 0 |
| 按疑点补证据（确定性流程） | 确定性 | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | 2/2 | 3/3 | 0 | 0 | 18/18 | 62/62 | 88（0） | 52 |
| Agent 自由探查（run01） | 真实 Agent，记录回放评分 | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | 2/2 | 3/3 | 0 | 0 | 8/8 | 22/22 | 44（4） | 89 |
| Agent 按疑点清单（run02） | 真实 Agent，记录回放评分 | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | 2/2 | 3/3 | 0 | 0 | 11/11 | 34/34 | 31（2） | 80 |

数据来自 `evidence/duckdb/comparison.md`。期望决策是 src_a `ACCEPT_WITH_CONDITIONS`、src_b `BLOCKED_PENDING_CLARIFICATION`。

能支撑的结论：

1. **规则式扫描在四类埋设问题上全部出错。** 它按命名推断主键 `order_id`、`doc_no`，接受两个过期汇总对象，两个源都判 `ACCEPT`，也没有提出任何澄清问题。它的 SQL 最少，但 18 条结构断言只有元数据依据。
2. **按疑点补证据的确定性流程通过全部验收项**，代价是 SQL 次数约为真实 Agent 的 2–3 倍（88 对 31–44）。多出的 SQL 来自系统性的粒度组合检验、码值覆盖检验和 8 套备选口径计算。
3. **两次真实 Agent 运行都给出了正确决策并覆盖全部必澄清项。** 在这套小规模合成数据上，自由探查和按疑点清单探查在正确性上没有拉开差距。清单组少用了 13 次 SQL，但两组各只有一次运行，这个差距不能当作效果估计。
4. **验收者用同一套评分区分开了基线与候选。** 一个伪造的决策包（负对照）被正确判为不安全接入、错误断言和无证据断言。

不能支撑的结论：Agent 自由探查在真实企业数据上同样可靠。原因见第 8 节。

## 2. 一键复跑

```bash
cd experiments/scenarios/s01_source_discovery
pip install -r requirements-lock.txt     # 可选：原生 duckdb==1.1.3；不装时自动退回标准库 sqlite3
python3 run_s01.py --clean               # 全流程 + 门禁检查，输出到 outputs/，全部门禁通过时退出码 0
python3 -m unittest discover -s tests -v # 15 项自动测试
```

`run_s01.py` 依次执行：构建两套数仓 → 三方独立核对 → 只读约束检查 → 两种确定性探查 → 两个边界场景 → 5 个最小反例 → 重复运行确定性检查 → DuckDB/SQLite 跨引擎检查 → 回放并评分真实 Agent 记录 → 汇总对照表。本命令不调用模型，也不调用 Google API。

## 3. 实验设计

### 3.1 任务卡与访问范围

真实 Agent 拿到的全部输入是 [TASK_CARD.md](agent_runs/TASK_CARD.md) 和 [PACKAGE_SCHEMA.md](agent_runs/PACKAGE_SCHEMA.md)。任务卡只给业务需求、一句笼统的净销售额说法（成交额扣折扣和退款）和访问方式，没有数据字典。

访问通过 `ProbeSession` / `probe_cli.py` 进行：

- 引擎层只读。DuckDB 用 `read_only=True`，并关闭外部访问、锁定配置，`read_csv`、`ATTACH`、`COPY` 都会被拒绝。SQLite 用 `mode=ro` 打开，并设授权回调白名单。只放行单条 SELECT/WITH 的语句白名单是附加防线。
- 每次查询最多返回 20 行；每源 SQL 预算 80 次。
- 每次调用写一条探查日志（SQL、目的、返回行、完整结果的 SHA-256）。决策包只能引用日志里的 `probe_id`，抽样成本从日志计算，不采信自报。
- 访问范围按物理表裁剪：缩小范围时，构建的数仓文件里就没有范围外的表。这里不靠解析 SQL 做表级授权，因为 R1 LAB-04 已经暴露过带引号标识符会绕过解析的缺陷。

### 3.2 两套合成数仓

| | `src_a` 电商订单库（多租户） | `src_b` ERP 销售凭证库（多公司） |
| --- | --- | --- |
| 头表 | `ord_header`（11 行） | `sales_doc`（8 行） |
| 行表 | `ord_line`（15 行） | `sales_doc_item`（10 行，含税额列） |
| 退款 | `refund`（10 行，正数，有状态） | `credit_memo`（6 行，负数，无状态、无税额） |
| 码表 | `status_code`（订单与退款共用） | `doc_state_map` |
| 历史对象 | `hist_bu_net_sales_v`（刷新于 2026-08-15） | `rpt_segment_sales_legacy`（加载于 2026-07-02） |

数据在 [fixtures/](fixtures/) 中逐行可读，金额为整数分。

| 埋设情况 | src_a | src_b |
| --- | --- | --- |
| 一单多退 | `T1/O-1004/L1` 有 3 笔退款，另有两行各 2 笔 | 两个凭证行各有 2 张贷项 |
| 跨租户键重复 | `O-1001/O-1002/O-1004` 同时属于 T1 与 T2 | `5000001/5000002` 同时属于 C10 与 C20 |
| 同名异义 | `ord_header.status_cd` 与 `refund.status_cd` 同名，码值 1/2 的含义按 `code_type` 区分 | `amount` 在凭证行是含税销售额，在贷项是负数退款额 |
| 历史视图过期 | 缺 ENT 2026Q3，RET 2026Q3 停在季中 42000 | 只有 Q2 月度含税毛额，没扣贷项 |
| 退款口径缺失 | 待处理退款是否扣减、退款计入哪个期间 | 贷项没有状态和税额，含税与否无法从数据判定；`segment` 不是业务线 |

### 3.3 三种探查方式

- **规则式 Schema 扫描**（[rule_scan.py](s01/strategies/rule_scan.py)）：模拟常见元数据扫描器，规则 R1–R4 写在文件头部，便于审查是否公平。规则包括按命名与去重率推断单列主键、同名列作外键、优先使用名称匹配的汇总表、没发现缺失对象就接受。
- **按疑点补证据**（[evidence_driven.py](s01/strategies/evidence_driven.py)）：确定性流程共 10 个阶段：表画像 → 对象分类 → 粒度 → 分区列与跨分区键重复 → 表间关系与连接倍增 → 码表与同名异义 → 金额语义 → 状态、期间与业务线 → 备选口径 → 汇总对象新鲜度与重算。名称只用来提出疑点和排序。三处基于名称的推断（状态有效性词表、码表类型的名称相似度、业务线词表）在 `hypotheses` 里标为推断。
- **Agent 自由探查**：真实 Agent 只拿任务卡和格式说明，自行决定探查顺序。另做了一次「Agent 按疑点清单」运行，提示里多一段通用疑点清单，其他输入相同。

### 3.4 真值与独立核对

验收者持有的材料在 [acceptance/](acceptance/)，探查代码不得导入（`tests/test_s01.py::TestIsolation` 做静态检查）：

- [truth_s01.json](acceptance/truth_s01.json)：手写的粒度、对象可用性、期望决策、必澄清字段和关键行数金额。这份文件在两次真实 Agent 运行**之后**才写入仓库。
- [hand_calc.py](acceptance/hand_calc.py)：纯 Python 整数手算。它可以重算任意等值连接的行数与金额、任意列组合的唯一性，并枚举各备选口径下的业务线 × 季度金额。
- [independent_sql.py](acceptance/independent_sql.py)：另行手写的 SQL，跑在内存 SQLite 上，与探查用的 DuckDB 引擎分开。
- [score.py](acceptance/score.py)：评分只看决策包和探查日志，不关心作者是谁。决策包里声明的每条连接核对都用手算重算；金额候选只要等于任一合法备选口径即算有效，含税换算的分数允许 ≤ 3 分的舍入误差。

关键数值（三方一致，`evidence/duckdb/independent_verification.json`）：

| 项目 | 正确 | 错误写法 |
| --- | --- | --- |
| src_a 订单行 ⋈ 订单头 | 15 行，1960.00 元（全键） | 只按 `order_id`：24 行，3220.00 元 |
| src_a 订单行 LEFT JOIN 退款 | 先预聚合：15 行，1960.00 元 | 直接连接：19 行，2760.00 元 |
| src_a 订单头 ⋈ 码表 | 带 `code_type='ORDER'`：11 行 | 只按 `code`：22 行 |
| src_b 凭证行 ⋈ 凭证头 | 10 行，2316.50 元（全键） | 只按 `doc_no`：16 行，3503.00 元 |
| src_b 凭证行 LEFT JOIN 贷项 | 先预聚合：10 行 | 直接连接：12 行，2542.50 元 |
| src_a 净销售额 Q2→Q3（退款计入原订单期间） | RET 160.00→510.00（+350.00），ENT 440.00→470.00（+30.00） | 历史视图：RET Q3 420.00，ENT Q3 缺失 |
| src_a 净销售额 Q2→Q3（退款计入退款日期期间） | RET 190.00→480.00（+290.00），ENT 440.00→490.00（+50.00） | — |

## 4. 接入建议（交给数据治理团队）

完整决策包见 [evidence/duckdb/deterministic/evidence_driven/decision_package.md](evidence/duckdb/deterministic/evidence_driven/decision_package.md)，JSON 版本在同目录。两次真实 Agent 的决策包在 `evidence/duckdb/agent_runs/`。

**src_a：按条件接入。**

- 订单头键用 `(tenant_id, order_id)`，订单行键用 `(tenant_id, order_id, line_no)`。`order_id` 单独使用时有 3 个值跨租户重复。
- `refund` 先按 `(tenant_id, order_id, line_no)` 预聚合，再连接订单行。
- `status_code` 必须带 `code_type` 连接：订单状态用 `ORDER`，退款状态用 `REFUND`。
- 行净额 = `line_amount_cents − discount_cents`。`line_amount_cents = qty × unit_price_cents` 在 15/15 行成立。
- 不用 `hist_bu_net_sales_v`。它的值等于用明细按 2026-08-15 截止重算的结果，是旧快照。由此也能看出旧口径是「退款计入原订单期间、只扣已结算退款」。
- 待业务确认（不阻塞）：
  - 退款计入哪个期间。RET 变化是 +350.00 元还是 +290.00 元取决于这一项。
  - 待处理退款是否扣减，影响 RET 2026Q3 −10.00 元。
  - 比较哪两个期间。
  - 业务线是否就是 `bu_code`。

**src_b：暂不接入，等业务方回答两个阻塞问题。**

- `credit_memo.amount` 是含税还是不含税？表里没有税额列，6 笔中只有 4 笔能按 13% 拆出整数分。不含税口径下，两种答案使 CORP 2026Q3 相差 13.00 元（287.00 对 300.00）。
- `sales_doc.segment`（CONS/CORP/PUB）是不是业务线？如果不是，业务线映射在哪里？
- 结构问题已经验证，可以先登记以下接入条件：
  - 键必须带 `company`。
  - `credit_memo` 先按 `(company, ref_doc_no, ref_item_seq)` 预聚合。
  - 凭证行 `amount` 含 13% 税，10/10 行成立。
  - 不用 `rpt_segment_sales_legacy`。它停在 2026-07-02，口径是含税毛额，不扣贷项。
- 其他非阻塞问题：没有折扣字段、贷项没有生效状态、Held 状态是否计入。

## 5. 最小反例

`evidence/duckdb/counterexamples.json` 收录 5 个反例。每个反例都附错误写法和正确写法的 SQL，并在探查引擎、独立 SQLite、手算三处得到同样的结果：

| 编号 | 反例 | 错误 → 正确 |
| --- | --- | --- |
| CE-01 | 只按 `order_id` 连接订单行与订单头 | 24 行 / 3220.00 元 → 15 行 / 1960.00 元 |
| CE-02 | 订单行直接 LEFT JOIN 退款再对行金额求和 | 19 行 / 2760.00 元 → 15 行 / 1960.00 元 |
| CE-03 | `status_cd` 只按 `code` 连接共用码表 | 22 行 → 11 行 |
| CE-04 | 直接读历史视图的 2026Q3 | 1 个业务线 / 420.00 元 → 2 个业务线 / 980.00 元 |
| CE-05 | 只按 `doc_no` 连接凭证行与凭证头 | 16 行 / 3503.00 元 → 10 行 / 2316.50 元 |

策略级反例是规则式扫描的决策包（`evidence/duckdb/deterministic/rule_scan/`），它在两个源上都做出了不安全接入。候选流程自身的失败分支是两个边界场景：

- **访问范围不含退款/贷项表**（`boundary/no_refund_scope`）：两个源都判阻塞，阻塞项写明缺退款对象，不输出金额。
- **每源 SQL 预算只有 15 次**（`boundary/sql_budget_15`）：src_a 停在粒度阶段之后，src_b 停在粒度阶段之中。两个源都列出未完成阶段，判阻塞，不输出金额。

## 6. 验收检查与状态

状态取值：已通过 / 失败 / 未运行 / 条件不足。

| 编号 | 检查 | DuckDB 1.1.3 | 仅 SQLite 3.40 |
| --- | --- | --- | --- |
| G01 | 手写期望、纯 Python 手算、内存 SQLite 三方一致（12 项） | 已通过 | 已通过 |
| G02 | 只读约束：写入、多语句、外部文件读取、ATTACH、绕过白名单的引擎层 DDL 均被拒绝 | 已通过 | 已通过 |
| G03 | 按疑点补证据：决策、断言、澄清、连接、金额全部通过 | 已通过 | 已通过 |
| G04 | 无法判定的 `credit_memo.amount` 进入澄清清单并标为阻塞 | 已通过 | 已通过 |
| G05 | 评分能识别规则扫描的缺陷 | 已通过 | 已通过 |
| G06 | 边界：缺退款表时阻塞且不出金额 | 已通过 | 已通过 |
| G07 | 边界：预算不足时阻塞且不出金额 | 已通过 | 已通过 |
| G08 | 5 个最小反例三处复现 | 已通过 | 已通过 |
| G09 | 确定性：重复运行决策包与日志一致 | 已通过 | 已通过 |
| G10 | 跨引擎：DuckDB 与 SQLite 决策包一致 | 已通过 | 条件不足（无 duckdb） |
| G11 | 真实 Agent 记录在本次数仓上回放，结果摘要一致（run01 40/40，run02 29/29） | 已通过 | 条件不足（Agent 用 DuckDB 方言，SQLite 回放 39/40、24/29） |
| — | 15 项自动测试 | 已通过 | 已通过（跳过 1 项 DuckDB 专属测试） |
| — | 真实 Agent 探查 | 已运行 2 次，记录见第 7 节 | — |

实际命令、控制台输出和退出码在 [evidence/](evidence/)。

## 7. 真实 Agent 运行与确定性回放

| | 真实 Agent 运行 | 确定性回放 |
| --- | --- | --- |
| 内容 | 两个 Kiro 子 Agent 新会话，按提示只用 `probe_cli.py` 探查，自己写出 `package.json` | `run_s01.py` 在新建数仓上逐条重放 Agent 的 SQL，比对结果摘要，再用同一评分脚本评分 |
| 记录 | `agent_runs/run0*/`：`prompt.md`、`probes.jsonl`、`package.json`、`final_response.md`、`RUN_META.json` | `evidence/*/agent_runs/run0*/`：`replay.json`、`score.json`、`decision_package.md` |
| 次数 | 各 1 次，2026-11-25 执行 | 每次运行 `run_s01.py` 都会执行 |

两次 Agent 运行都有 SQL 报错后自行改写（run01 4 次，run02 2 次）。错误 SQL 计入成本，但没有被决策包引用。run02 的 P040 没有 `ORDER BY`，DuckDB 并行聚合时行序会变，所以回放对这类查询按行多重集比对（`replay.json` 中的 `reproduced_order_insensitive`）。

Agent 还提出了真值之外的合理问题，例如 C20/5000002/20 两张 −56.50 元贷项可能重复、Q3 截止日要约定。评分不会扣分，这类问题需要人工判断价值。

## 8. 局限与需要作者裁决的事项

- **真实 Agent 的独立性有限。** 两个子 Agent 由同一会话派发，很可能与实验设计者同属一个模型家族。隔离只靠提示约束，没有文件系统隔离。模型名称和 token 用量对编排方不可见。每组只有 1 次运行。
- **按疑点补证据的流程和数据由同一作者编写。** 流程完全不读真值，但作者知道埋设了什么。它在本数据上全部通过，只能说明流程能覆盖这几类问题，不能证明它对未见数据源同样有效。规则式基线的规则也由同一作者定义，规则已全部公开，供审查是否构成稻草人。
- **数据规模很小**（src_a 44 行，src_b 30 行）。SQL 次数和样本行数只用于比较相对成本，不代表真实规模下的抽样成本。
- **澄清覆盖按字段匹配。** 只要问题列出的字段命中真值字段就算覆盖，问题本身是否问到点上需要人工复核。评分报告的 `matched_questions` 保留了原文。
- **需要作者裁决：**
  1. src_a 判 `ACCEPT_WITH_CONDITIONS` 而非阻塞，前提是退款计入期间属于可以先给备选值的口径选择。如果你认为这也必须先确认，src_a 的期望决策应改为阻塞。
  2. src_b `segment` 不等于业务线，是真值设定。数据本身无法证伪这一点，两个 Agent 都把它列为问题，其中一个没有标为阻塞。
  3. src_b 缺折扣字段、贷项无状态，目前只列为非阻塞的应澄清项。

## 9. 独立验收指引

1. 在干净检出上运行第 2 节的三条命令，核对退出码为 0，并与 `evidence/` 中的 `acceptance_summary.json` 对比。
2. 不读 `s01/` 源码，直接用 [fixtures/](fixtures/) 逐行手算第 3.4 节的关键数值。
3. 换一组未公开数据验证候选流程是否过拟合：把表名、列名或埋设位置改掉，用 `build_source` 构建后运行 `evidence_driven.run`。本次没有准备由验收者单独持有的未见数据源，这一项留给验收方。
4. 用新会话、不同模型重复真实 Agent 运行：复制 `probe_cli.py`、`s01/{__init__,engine,probe}.py`、`agent_runs/TASK_CARD.md`、`agent_runs/PACKAGE_SCHEMA.md`，以及 `build_source` 生成的两个数仓文件到独立目录，使用 `agent_runs/run0*/prompt.md` 中的提示。把产物放到 `agent_runs/<新编号>/`，`run_s01.py` 会自动回放和评分。

## 10. 目录

```text
s01_source_discovery/
├── run_s01.py              一键复跑与门禁检查
├── probe_cli.py            真实 Agent 使用的只读探查入口
├── requirements-lock.txt
├── fixtures/               两套合成数仓的逐行数据
├── s01/                    探查侧：引擎适配、受限探查会话、决策包、回放、两种确定性策略
├── acceptance/             验收侧：真值、手算、独立 SQL、反例、评分（探查代码不得导入）
├── agent_runs/             任务卡、决策包格式、两次真实 Agent 运行的原始记录
├── tests/test_s01.py       15 项自动测试
└── evidence/               本次实际运行的输出、控制台日志与退出码
```
