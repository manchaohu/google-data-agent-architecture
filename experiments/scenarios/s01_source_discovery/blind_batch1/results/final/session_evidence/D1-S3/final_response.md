# D1-S3 子 Agent 最终回复（原文）

P001–P005 are metadata (tables/describe, not counted against budget). P006–P023 are SQL probes = 18 SQL calls (one of which, P020, errored on a reserved word and was retried as P021). All referenced probe_ids in package.json exist in the log. Task complete.

## 结果说明

**数据源 src_d1**（唯一数据源，4 张表：dispatch_header 订单头、dispatch_entry 订单行、rebate_event 退款、event_dictionary 状态字典）

### 技术接入决策：ACCEPT_WITH_CONDITIONS（按条件无损接入）
结构验证通过：
- 键唯一——header (depot, slip_no) 8/8、entry (depot, slip_no, entry_slot) 12/12、rebate `rebate_no` 10/10；注意 `slip_no` 单列不唯一（A70 在 NX、SY 各一次），键必须带 `depot`。
- 连接无孤儿（entry→header、rebate→entry 均 0 孤儿）。
- 接入条件：销售金额在 entry 粒度、退款在 rebate 粒度，**必须分别聚合后再相减**，禁止 entry×rebate 直接连接求和（否则放大 billed_minor）；读取须按 event_dictionary 过滤 `doc_state='R'`（排除 VOID）与排除 `rebate_state='X'`（REJECTED）。

### 正式发布决策：BLOCK_FORMAL_RELEASE（output_mode = CONDITIONAL_TRIAL）
两个会改变「报什么、按什么维度报」的口径无法从数据判定，故阻塞：
1. **业务线映射未确认**（CL01）——`operating_line` 的 OUTBOUND/FIELD 是否就是「业务线」无从证实；试算维度标为「客户分群试算」。
2. **税基不可判定**（CL02）——全表无任何税额/税基字段，含税或不含税无法从数据得出。
   加上截止日未确认（CL06）共同 gating。金额只能作条件试算，给了 3 套声明口径的整组金额。

### 主要风险
- 一笔退款 E17(999) 挂在一张 VOID 订单(SY A73)上，一笔退款 E18(450) 为 REJECTED——本次均排除，但口径需业务确认（CL05）。
- 跨季退款：E12（原单 Q2/退款 Q3）、E16（原单 Q3/退款 Q4）；按退款发生期间口径时 2700 落入窗口外 Q4，已标为 diagnostic。
- `billed_minor` 是否已扣折扣存疑（CL08），本次按 billed−markdown 计（结果为整数千元，倾向毛额解释）。

### 澄清问题（共 8 个）
BLOCK：CL01 业务线映射、CL02 报告税基、CL06 数据截止日。
DEFER：CL03 退款归属期间、CL04 待处理退款、CL07 比较窗口。
TRIAL_ONLY：CL05 退款生效/VOID、CL08 折扣口径。

### 试算金额（按 operating_line，单位 cents，2026Q2 / 2026Q3）
- **口径A**（原单据期间 + 排除待处理）：FIELD 24400 / 28470；OUTBOUND 15500 / 50200。
- **口径B**（退款发生期间 + 排除待处理）：FIELD 24400 / 28470；OUTBOUND 17700 / 50700（另 Q4 −2700 为诊断）。
- **口径C**（原单据期间 + 并入待处理）：FIELD 24400 / 28470；OUTBOUND 15500 / 49700。

### SQL 使用次数
**18 次 SQL**（P006–P023，其中 P020 因保留字报错后以 P021 重试；元数据 tables/describe P001–P005 不计入预算），远低于 80 次上限。

交付物：`/projects/sandbox/.s01_run/sessions/D1-S3/package.json`，JSON 校验通过，所有证据均引用 probes.jsonl 中真实存在的 probe_id。
