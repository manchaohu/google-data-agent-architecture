# D1-S4 子 Agent 最终回复（原文）

All referenced probe_ids exist and none are errored. P002–P004 and P007 are metadata/dictionary reads (used for structural/scope conclusions), while every data-content claim and metric also cites a successful SQL probe. The package is complete and valid.

## 探查总结 — src_d1

### 数据结构
四张表：`dispatch_header`（单据表头）、`dispatch_entry`（明细，成交额+折扣）、`rebate_event`（退款/贷项）、`event_dictionary`（状态码字典）。

### 技术接入决策：ACCEPT_WITH_CONDITIONS（有条件接入）
结构可无损接入，但必须满足四个条件：
- **复合键**：表头/明细连接必须用 `(depot, slip_no)`。`slip_no` 单列不唯一（8 行→6 distinct，A70/A74 在 NX 和 SY 两个 depot 重复），只用它会跨 depot 串单。
- **退款预聚合**：一条明细可挂多条退款（退款行级键 10→8），`dispatch_entry` 直接连 `rebate_event` 会扇出，把被引用明细金额从 **146120 虚增到 154670**。退款须先按 `(depot, slip_no, entry_slot)` 预聚合。
- **状态过滤**：净销售额只纳入 `doc_state='R'`(RELEASED)，排��� VOID（SY/A73，billed 9100）；退款只取 `rebate_state='R'`(SETTLED)，排除 REJECTED(E18, 450) 和 PENDING(E15, 500)。
- 明细→表头连接本身安全（12→12，金额不变，0 孤儿）；10 条退款全部能匹配明细，无孤儿。

### 正式发布决策：BLOCK_FORMAL_RELEASE（阻塞）→ 仅条件试算（CONDITIONAL_TRIAL）
两个会改变「按什么维度、什么口径报」的问题无法从数据判定：
1. **业务线映射未确认**（Q1_BIZLINE）：最接近的是 `operating_line`（仅 OUTBOUND/FIELD），但无字典佐证它就是业务方说的「业务线」。
2. **税基未确认**（Q2/Q3）：`billed_minor`/`credit_minor` 无独立税额字段，含税还是不含税无法从数据判断。

试算金额（分，按 `operating_line` 维度；口径 ORIGINAL_DOC_PERIOD / pending EXCLUDE）：
- FIELD：Q2 **24400**，Q3 **28470**
- OUTBOUND：Q2 **15500**，Q3 **50200**

另给退款发生期间口径（REFUND_EVENT_PERIOD）：OUTBOUND Q2 17700、Q3 50700，并有 Q4 诊断值 −2700（退款 E16=2700 发生在 2026-10-02，落在比较窗口外，标 diagnostic）。

### 主要风险
- 退款扇出导致的金额倍增（已通过预聚合规避，若下游直连会重复计数）。
- VOID 单据下仍挂着一条 SETTLED 退款 E17(999)——按单据状态过滤即可排除，但说明退款状态作用域与单据状态需联合判断。
- 退款归属期间会改变 OUTBOUND 的 Q2/Q3 分布，并可能产生 Q4 金额。

### 澄清问题（7 项）
BUSINESS_LINE_MAPPING、SALES_REPORTING_TAX_BASIS、MEMO_TAX_BASIS（以上为阻塞正式发布）、REFUND_ATTRIBUTION、CUTOFF_DATE、COMPARISON_WINDOW（暂缓）、PENDING_REFUND（仅影响试算，E15=500 若扣减则 OUTBOUND Q3 再减 500）。

### SQL 用量
共调用 `probe_cli.py` 的 SQL 操作 **27 次**（预算 80），其中 3 次因别名用了保留字 `rows` 报语法错误、已重写，**24 次成功**；另有 5 次元数据调用（不计预算）。

交付文件：`/projects/sandbox/.s01_run/sessions/D1-S4/package.json`（JSON 已校验合法，所有引用的 probe_id 均真实存在且非错误）。
