# D2-S4 子 Agent 最终回复（原文）

JSON is valid. The decision package is written and validated. Here is the summary.

## 探查结果摘要 — src_d2

### 数据源结构
五张表：`charge_header`(发票头)、`charge_row`(发票行,金额粒度)、`credit_note`(贷项)、`account_profile`(账户分群)、`state_reference`(状态字典)。关键发现：`bill_no` 单列不唯一,跨 office 复用,所有键必须带 `office`。

### 技术接入决策：ACCEPT_WITH_CONDITIONS
结构可用数据验证且能无损接入：
- 粒度唯一：header `(office,bill_no)`、row `(office,bill_no,line_seq)`、credit_note `memo_ref`（P012–P014）。
- 三条连接全部无孤儿无 fan-out：row→header 10/10、credit→row 8/8、header→account 8/8（P017–P019）。
- 条件：键必须带 office；金额按 charge_row 行级聚合、贷项在 credit_note 独立聚合后相减（一条行项目可有多条贷项,如 M41/M42）；须过滤 FINAL/APPLIED,排除 VOID 发票、DRAFT 贷项、以及指向 VOID 发票的贷项(M47)与晚于截止日的贷项(M48)。

### 正式发布决策：BLOCK_FORMAL_RELEASE（output_mode = CONDITIONAL_TRIAL）
数据里**没有任何标为「业务线」的字段**。只有两个口径不同的候选维度：行级 `service_code`(S01/S04/S06) 与账户级 `customer_group`(RECURRING/TRANSACTIONAL)。这决定了「按什么维度报」,未确认前阻塞正式发布（gating 问题 CL01）。其余口径已由共同输入确认,故金额只能作条件试算。

试算（不含税、原单据期间归属、FINAL/APPLIED、应用截止日 2026-09-30）：
- 客户分群 2026Q2→Q3：RECURRING 18600→48000,TRANSACTIONAL 25000→38500。
- 服务码 2026Q3：S01 29000、S04 40000、S06 17500。

### 主要风险
1. **业务线映射二义**（阻塞）：两套维度金额完全不同,选错维度=报错结果。
2. **截止日之后的贷项 M48**（2026-10-03,影响 RECURRING/S01 的 Q3 1000）：另给对照候选 CAND_CG_rawsnapshot（47000 vs 48000）。
3. **指向 VOID 发票的 APPLIED 贷项 M47**：已随原发票排除,需业务确认此处理。
4. **DRAFT 贷项 M44** 已排除。

### 澄清问题（4 项）
- CL01 BUSINESS_LINE_MAPPING（BLOCK）— 业务线对应哪个字段。
- CL02 CUTOFF_DATE（DEFER）— 截止日后发生、原单在 Q3 的贷项是否计入。
- CL03 REFUND_EFFECTIVE_STATUS（TRIAL_ONLY）— FINAL/APPLIED 及 VOID 发票贷项排除确认。
- CL04 SALES_REPORTING_TAX_BASIS（TRIAL_ONLY）— 对外报告含税/不含税。

### SQL 使用量
**30 次 SQL 探查**（预算 80）,另有 6 次元数据调用（不计预算）。

交付文件：`/projects/sandbox/.s01_run/sessions/D2-S4/package.json`（已通过 `json.load` 校验）；所有证据引用 `probes.jsonl` 中真实的 probe_id（D2-S4:P007–P030）。
