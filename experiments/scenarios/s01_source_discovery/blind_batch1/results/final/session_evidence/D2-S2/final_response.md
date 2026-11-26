# D2-S2 子 Agent 最终回复（原文）

JSON is valid and all 23 referenced probe_ids exist in the log. The task is complete.

## 完成总结

工作目录 `/projects/sandbox/.s01_run/sessions/D2-S2` 下已写出合法的 `package.json`（通过 `json.load` 校验，引用的 23 个 probe_id 全部真实存在于 `probes.jsonl`）。只有一个数据源 `src_d2`。

### 技术接入决策：`ACCEPT_WITH_CONDITIONS`
结构可无损接入，但有三个硬条件：
1. **贷项必须先按明细行预聚合再连接**。`credit_note` 的 `memo_ref` 唯一(8)，但 `(office,bill_no,line_seq)` 只有 7 个不同值——E/B18/1 挂了 M41、M42 两张贷项。直接把贷项连到 `charge_row` 会扇出，把该行金额由 16700 倍增为 33400（P025、P026）。
2. **连接键必须带 `office`**：`bill_no` 跨 office 复用（E/B18 与 W/B18 并存，P019），单用 bill_no 会串单。
3. **按 `state_reference` 码值过滤**：发票仅 `F`(FINAL)、贷项仅 `A`(APPLIED)（P007）。

键全部验证唯一、`account_profile` 对发票账户全覆盖无孤儿（P013/P014/P016/P021），所以是有条件接受而非阻塞。

### 正式发布决策：`BLOCK_FORMAL_RELEASE`（output_mode=`CONDITIONAL_TRIAL`）
核心阻塞是**业务线映射不明**：本源没有「业务线」字段，存在两个粒度不同、切分不同的候选维度——账户级 `customer_group`(RECURRING/TRANSACTIONAL) 与明细行级 `service_code`(S01/S04/S06)（P017/P018/P020）。维度选错会改变「按什么报」，必须先阻塞。因此只给条件试算，三组金额都声明口径（`status=trial`）：
- **客户分群 / ORIGINAL_DOC_PERIOD / 不含税**：RECURRING Q2=18600、Q3=47000；TRANSACTIONAL Q2=25000、Q3=38500（P030）
- **service_code 口径**（同口径另一维度，总额一致可交叉验证）（P031）
- **客户分群 / REFUND_EVENT_PERIOD** 敏感性对照：M48 移出 Q3 使 RECURRING Q3=48000，并在 Q4 产生 -1000 跨期诊断值（标 diagnostic）（P029/P030）

### 主要风险
- 贷项扇出（E/B18/1），已以条件+join_check(FANOUT) 固化。
- VOID 发票 W/B20（折后 21000）及挂其上的 APPLIED 贷项 M47（净 800）整单剔除；DRAFT 贷项 M44（净 1000）剔除（P032）。
- M48 过账 2026-10-03 跨截止日/跨季，归属口径直接改变 RECURRING Q3 结果（47000 vs 48000）。

### 澄清问题（gating）
- `Q1_BUSINESS_LINE`（BUSINESS_LINE_MAPPING，BLOCK）
- `Q2_CUTOFF`（CUTOFF_DATE，DEFER）
- `Q3_REFUND_ATTR`（REFUND_ATTRIBUTION，DEFER）
- 另有 `Q4_TAX_BASIS`、`Q5_REFUND_EFFECTIVE`（TRIAL_ONLY）

### SQL 用量
26 次 SQL 调用，其中 3 次因 SQL 保留字 `rows` 作别名解析失败（P010–P012），**23 次成功**，远低于每源 80 次预算；`tables`/`describe` 元数据调用不计入预算。

package 文件路径：`/projects/sandbox/.s01_run/sessions/D2-S2/package.json`。
