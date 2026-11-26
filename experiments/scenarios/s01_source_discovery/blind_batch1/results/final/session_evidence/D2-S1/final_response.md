# D2-S1 子 Agent 最终回复（原文）

任务完成。`package.json` 已写入 `/projects/sandbox/.s01_run/sessions/D2-S1/package.json`，JSON 校验通过。全部数据访问都通过 `probe_cli.py`（日志 `probes.jsonl`，run-id D2-S1）。

## 数据源 src_d2

**SQL 使用次数：15 次**（P007–P021；P001–P006 是 `tables`/`describe` 元数据，不计入预算，也未作为内容证据引用）。预算每源 80，充裕。

### 技术接入决策：ACCEPT_WITH_CONDITIONS
结构清晰、参照完整性无缺口（P014：明细全部有头、发票客户全部命中 account_profile、贷项全部对上明细行与发票头）。但有两点必须按条件处理，否则会算错：
- **键必须带 office**：`charge_header` 的业务键是 `(office, bill_no)`，`bill_no` 单列不唯一（8 行只有 5 个不同值，B18/B20/B22 在 E、W 两个办事处都出现，P013/P010）。整条连接链都要带 office。
- **贷项必须先预聚合再连接**：一张明细行可挂多张贷项（E/B18 第1行有 M41、M42），`credit_note` 的 `(office,bill_no,line_seq)` 不唯一。直接把 `charge_row` 连 `credit_note` 会倍增明细——行数 10→11、折前不含税金额 167300→184000（P015）。

### 正式发布决策：BLOCK_FORMAL_RELEASE（output_mode = CONDITIONAL_TRIAL）
数据里**根本没有「业务线」字段**。只有三个候选分群：`customer_group`（RECURRING/TRANSACTIONAL）、`office`（E/W）、`service_code`（S01/S04/S06）。选哪个直接改变「按什么维度报」，业务未确认（CL01），因此不能正式发布。本次用 `customer_group` 做**客户分群试算**。

### 试算金额（CAND_A，主口径：FINAL 发票 + APPLIED 贷项、贷项归原发票季度、不含税、尊重 2026-09-30 截止）
| 分群 | 2026Q2 | 2026Q3 |
|---|---|---|
| RECURRING | 18600 分 | 48000 分 |
| TRANSACTIONAL | 25000 分 | 38500 分 |

净销售额 =（折后不含税 `charge_excl_minor − discount_minor`）−（贷项不含税 `credit_gross_minor − included_tax_minor`），证据 P018/P019/P020/P021。另给 CAND_B 变体展示截止日口径对金额的影响（RECURRING Q3 48000↔47000）。

### 主要风险 / 边界项
- **业务线映射缺失**（CL01，阻塞）——最高风险，维度未定则整表无法定稿。
- **VOID 发票上的 APPLIED 贷项 M47**（W/B20，800 分）：发票作废却仍有一张已生效贷项挂着，本次随 VOID 一并排除（CL02）。
- **截止日后过账的贷项 M48**（1000 分）：归属到窗口内 Q3 发票 E/B22，但过账日 2026-10-03 晚于截止日 2026-09-30，本次按过账日排除（CL03）。
- DRAFT 贷项 M44（1000 分）按「只计 APPLIED」排除。

### 澄清问题
- **CL01 BUSINESS_LINE_MAPPING（BLOCK）**：「业务线」对应 customer_group / office / service_code 哪一个？决定报什么维度。
- **CL02 REFUND_EFFECTIVE_STATUS（DEFER）**：挂在 VOID 发票上的 APPLIED 贷项是否扣减？影响 ±800 分。
- **CL03 CUTOFF_DATE（DEFER）**：截止日按贷项过账日还是原发票期间判定？影响 RECURRING Q3 在 48000/47000 之间。
- **CL04 SALES_REPORTING_TAX_BASIS（TRIAL_ONLY）**：对外按不含税还是含税；本次按业务确认的不含税口径。

所有候选金额 `status=trial`，并声明了 `definition` 口径和 `dimension_label=客户分群试算`。
