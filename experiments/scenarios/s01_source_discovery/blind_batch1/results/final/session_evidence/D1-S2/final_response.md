# D1-S2 子 Agent 最终回复（原文）

All referenced probe_ids exist in the log. Task complete.

## 探查结论

**数据源 src_d1**（电商/分拨销售系统，4 张表：dispatch_header、dispatch_entry、rebate_event、event_dictionary）

### 技术接入决策：ACCEPT_WITH_CONDITIONS（按条件无损接入）
结构已用数据验证且可无损读取：
- `dispatch_header` 主键 `(depot, slip_no)` 唯一（8/8）；`slip_no` 单列跨 depot 重复，必须用复合键。
- `dispatch_entry` 粒度 `(depot, slip_no, entry_slot)` 唯一（12/12）。
- 两条连接链均无孤儿：entry→header 12/12、rebate→entry 10/10。

接入条件：
1. 用复合键 `(depot, slip_no)`，不可单用 slip_no。
2. `rebate_event` 对同一明细行存在**多条退款**（NX/A70/1、NX/A74/1 各 2 条），`header→entry→rebate` 直连求销售额会**扇出重复计数**，必须先把退款预聚合到单据/行粒度再连。
3. 读取销售须用字典过滤 `doc_state='R'`（排除 VOID 单据）；退款须按 `rebate_state` 区分 R=SETTLED / H=PENDING / X=REJECTED。

### 正式发布决策：BLOCK_FORMAL_RELEASE（output_mode=CONDITIONAL_TRIAL）
两个**阻塞**项会改变「报什么、按什么维度报」，未确认前不能正式发布：
- **Q1 业务线映射**：需求的「业务线」是否等于 `operating_line`(OUTBOUND/FIELD) 无任何文档证实，也可能是 depot。
- **Q2/Q3 税基**：全表无任何税字段，`billed_minor`/`credit_minor` 含税与否无从判定，对外含税/不含税口径会系统性改变全部金额。

另有 5 个暂缓（DEFER）项：退款归属期间（原单据期 vs 退款发生期，P021/P022）、待处理退款是否扣减（P023）、VOID 单据上的生效退款 E17（P017）、数据截止日、比较窗口。

### 条件试算金额（单位 cents，维度=operating_line，标注「客户分群试算」）
口径 A（ORIGINAL_DOC_PERIOD / EXCLUDE pending）：
- FIELD Q2=24400、Q3=28470
- OUTBOUND Q2=15500、Q3=50200

另给出口径 B（REFUND_EVENT_PERIOD，OUTBOUND Q2=17700/Q3=50700，Q4=-2700 标 diagnostic）和口径 C（含待处理退款，OUTBOUND Q3=49700）。

### 主要风险
- 退款对单据一对多的**扇出**（会虚增销售额）。
- SETTLED 退款 E17(999) 挂在 VOID 单据 SY/A73 上的数据质量异常。
- 无税字段导致口径不可从数据判定。

### 澄清问题（8 个）
BUSINESS_LINE_MAPPING、SALES_REPORTING_TAX_BASIS、MEMO_TAX_BASIS（以上为阻塞），REFUND_ATTRIBUTION、PENDING_REFUND、REFUND_EFFECTIVE_STATUS、CUTOFF_DATE、COMPARISON_WINDOW（暂缓）。

### SQL 用量
共 **20 次** SQL 查询（预算 80），其中 1 次（P024）因别名 `ref` 为保留字报错，已改写为 P025 成功；元数据（1 次 tables + 4 次 describe）不计入预算。

交付物：`/projects/sandbox/.s01_run/sessions/D1-S2/package.json`（JSON 校验通过，全部证据 probe_id 均真实存在于 probes.jsonl）。
