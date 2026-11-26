# D2-S3 子 Agent 最终回复（原文）

任务完成。`package.json` 已写入 `/projects/sandbox/.s01_run/sessions/D2-S3/package.json` 并通过 JSON 合法性校验。证据全部引用 `probes.jsonl` 中真实存在的 probe_id（P001–P029）。

## 数据源 src_d2 决策

### 技术接入：ACCEPT_WITH_CONDITIONS（按条件无损接入）
结构清晰、五张表可无损读取，但有几处必须作为接入条件固化：
- **复合键**：`charge_header` 的业务键是 `(office, bill_no)`，`bill_no` 单列不唯一（B18 在 E、W 两个 office 各出现一次，P009/P010）。头↔行、行↔贷项的连接都必须带上 `office`，否则跨 office 同号单据会错连。
- **一对多贷项**：`credit_note` 以 `memo_ref` 唯一（8/8），但按目标 `(office,bill_no,line_seq)` 只有 7 个 distinct——E/B18/1 有 M41、M42 两条贷项（P013/P014），聚合时须按行一对多处理。
- **状态过滤**：必须先过滤 `invoice_state='F'` 和 `credit_state='A'`；VOID 发票 W/B20 及其贷项 M47、DRAFT 贷项 M44 不得进入指标（P007/P021）。
- 三处连接（行→头、贷项→行、头→客户）均 **0 孤儿**，头→行金额不翻倍（167300 进 167300 出，P016–P019），验证完整，故不阻塞技术接入。

### 正式指标发布：BLOCK_FORMAL_RELEASE（output_mode = CONDITIONAL_TRIAL）
**阻塞原因**：数据中**没有显式的「业务线」字段**。可做维度的候选至少三个且互不等价——`account_profile.customer_group`（RECURRING/TRANSACTIONAL）、`charge_row.service_code`（S01/S04/S06）、`charge_header.office`（E/W），三者分组结果完全不同（P022/P028/P029）。在业务线映射确认前无法决定「按什么维度报」，所以阻塞正式发布。本次按已确认口径用 `customer_group` 做条件试算，dimension_label 写「客户分群试算」。

### 试算金额（主候选 D2_CG_ORIG_EXCLPENDING，口径：ORIGINAL_DOC_PERIOD / pending EXCLUDE / 销售不含税 / 贷项含税）
| 业务线(客户分群) | 2026Q2 | 2026Q3 |
|---|---|---|
| RECURRING | 18600 | 48000 |
| TRANSACTIONAL | 25000 | 38500 |

另给两组对照：pending INCLUDE（含 M48，Q3 RECURRING 变 47000）；REFUND_EVENT_PERIOD 诊断组（Q4 RECURRING −1000 标 diagnostic）。

## 主要风险
- **业务线映射未定**（最高风险，阻塞发布）：维度选错会报出完全不同的分布。
- **待处理贷项 M48**：posted 2026-10-03 在截止日后、原发票属 Q3，只影响 Q3 RECURRING（48000 vs 47000，差 1000）。
- **归属口径**：改按退款发生期间会使 M42/M43 从 Q2 移到 Q3、M48 落入期外 Q4。
- **脏数据已识别并排除**：VOID 发票带贷项（M47→W/B20）、DRAFT 贷项（M44）。

## 澄清问题
- **CL01 BUSINESS_LINE_MAPPING**（release_effect BLOCK）：业务线对应哪个字段？customer_group / service_code / office / 外部映射表。
- **CL02 PENDING_REFUND**（DEFER）：截止日后 posted 的 APPLIED 贷项 M48 是否计入 Q3？
- **CL03 REFUND_ATTRIBUTION**（DEFER）：贷项归原发票期间还是退款发生期间（业务已确认原发票期间，列此以供复核）。

## SQL 使用次数
**23 次 SQL**（P007–P029），预算上限每源 80 次；另有 6 次元数据调用（1 次 tables + 5 次 describe，不计入 SQL 预算）。

查看方式：点击聊天右上角 **Show summary** → **Files** 标签，文件路径 `/projects/sandbox/.s01_run/sessions/D2-S3/package.json`。
