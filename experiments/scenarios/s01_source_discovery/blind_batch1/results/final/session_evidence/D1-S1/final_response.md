# D1-S1 子 Agent 最终回复（原文）

Task complete. Decision package written to `/projects/sandbox/.s01_run/sessions/D1-S1/package.json`, validated as legal JSON, with all evidence referencing real probe_ids (D1-S1:P006–P023).

## 结论摘要（数据源 src_d1）

**数据源结构**：4 张表 — `dispatch_header`（单据头）、`dispatch_entry`（明细行）、`rebate_event`（退款/贷项）、`event_dictionary`（状态字典）。规模很小：头 8 行 / 明细 12 行 / 退款 10 行。

### 技术接入决策：ACCEPT_WITH_CONDITIONS（按条件无损接入）
结构可完全验证：
- 粒度与键唯一：`dispatch_header`=(depot,slip_no) 8/8，`dispatch_entry`=(depot,slip_no,entry_slot) 12/12，`rebate_event`=rebate_no 10/10（P008/P011/P013）。
- 连接安全、无孤儿：明细→头、退款→明细行均 0 孤儿，按复合键连接不倍增金额（P015/P016/P017）。
- **接入条件**：(1) 必须用复合键，`slip_no` 单列跨 depot 重复；(2) 仅取 `doc_state='R'`（RELEASED），剔除 VOID 单据及其退款；(3) 退款按 `rebate_state` 过滤，REJECTED(X) 不计、PENDING(H) 待定；(4) 明细净额=`billed_minor-markdown_minor`。

### 正式发布决策：BLOCK_FORMAL_RELEASE（output_mode=CONDITIONAL_TRIAL）
两个阻塞级口径未确认，决定「按什么维度报、报什么口径」：
- **CL1 业务线映射**：需求的「业务线」是否就是 `operating_line`（OUTBOUND/FIELD）无任何映射文档。
- **CL2/CL3 税基**：全表没有任何税额/税率字段，无法判定 `billed_minor`/`credit_minor` 含税与否。

因此金额只作条件试算，维度标为「客户分群试算」（`operating_line`）。

### 试算金额（2026Q2 / 2026Q3，单位：分）
毛额净折后：FIELD Q2=25000/Q3=31000，OUTBOUND Q2=19500/Q3=56000（P018）。扣已结算退款后：

| 口径 | FIELD Q2 | FIELD Q3 | OUTBOUND Q2 | OUTBOUND Q3 |
|---|---|---|---|---|
| A 原单据期间·不含待处理 (P021) | 24400 | 28470 | 15500 | 50200 |
| A 原单据期间·含待处理 (P023) | 24400 | 28470 | 15500 | 49700 |
| B 退款发生期间·不含待处理 (P022) | 24400 | 28470 | 17700 | 50700 |

B 口径下 E16(2700) 落入 2026Q4 → OUTBOUND Q4=−2700，标为 **diagnostic**（期间外，不进比较）。

### 主要风险
- 业务线语义未知；税基不可判定（无税字段）——两者都会整组改变正式结果。
- 跨期退款真实存在（E12 Q2→Q3、E16 Q3→Q4），归属口径直接改 OUTBOUND 各季度数。
- 边界已核对：VOID 单据 SY/A73 上有一笔已结算退款 E17=999，须随作废单据一并剔除（P020）；被拒退款 E18=450 须剔除；同一明细行可有多笔退款（E11+E12）。

### 澄清问题
- 阻塞级：CL1 业务线映射、CL2 报告税基、CL3 退款税基。
- 暂缓级：CL4 退款归属期间、CL5 待处理退款、CL6 数据截止日、CL7 比较窗口、CL8 退款生效口径。

### SQL 使用次数
**18 次**（P006–P023），均成功；元数据调用（tables/describe 共 5 次）不计入预算。预算上限 80，远未触及。

package.json 可直接交数据治理团队；若需我在 GitHub 上提 PR 供审阅，告诉我目标仓库即可（本任务在 `.s01_run` 实验目录内，未改动任何代码仓库）。
