# 数据集 v2 数据字典（`DATA_DICTIONARY.md`）

> 对应基线：`demos/LAB_PLAN.md` 第 5.2 节、第 12.4 节与附录 A  
> 货币单位：人民币分（`*_minor` 整数分，`100 分 = 1.00 元`）  
> 纯 Python 独立校验实现：`demos/labs/src/data_agent_labs/benchmarks.py`

---

## 1. 统一命名约定（落实附录 A）

| 约定项 | 规范写法 | 适用范围 |
| :--- | :--- | :--- |
| 明细主键 | `line_id` | `sales_orders`、`sales_refunds`、`ch03_minimal_fanout_sample` |
| 金额列 | `*_minor`（整数分）；退款金额列 `refund_minor` | 全库所有表与基准计算 |
| 核心业务表名 | `sales_orders` / `sales_refunds` | 全书与所有实验 |
| 被阻断下游动作状态 | `SKIPPED` | 迷你 Dataform 模拟器（LAB-12 / DEMO-02） |
| 人工门禁 / 冲突模式标识 | `HG1–HG4` / `CF1–CF4` | 避免与证据等级 `[G1/G2]`、`[D1]` 重名 |

---

## 2. 核心业务表与样本文件清单

### 2.1 `fixtures/seed_orders_refunds.json`

1. **`sales_orders`**（核心订单明细，7 行 `L1..L7`）：

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `line_id` | `STRING` (PK) | 订单明细行主键（`L1`–`L7`） |
| `order_id` | `STRING` | 所属订单号 |
| `sale_date` | `DATE` (`YYYY-MM-DD`) | 销售日期（左闭右开 `[start_date, end_date)` 过滤） |
| `quarter` | `STRING` | `2026Q2` / `2026Q3` |
| `product_id` | `STRING` | 产品编码 `A` / `B` / `C` |
| `region` | `STRING` | 区域 `EAST` / `NORTH` |
| `warehouse_id` | `STRING` | 履约仓库编码：`WH_EAST_01` / `WH_NORTH_01`（v2 新增） |
| `is_test_account` | `BOOL` | 是否内部测试账号：`L1..L7` 均为 `false`（v2 新增） |
| `status` | `STRING` | `paid`（有效）或 `cancelled`（无效） |
| `gross_minor` | `INT64` | 含税毛销售额（分） |
| `discount_minor` | `INT64` | 促销折扣额（分） |
| `discounted_minor` | `INT64` | 折后未扣退款额（`gross_minor - discount_minor`） |
| `customer_phone_masked` | `STRING` | 脱敏手机号 |
| `note` | `STRING` | 样本注释 |

2. **`test_account_orders`**（v2 新增测试账号样本，`L8_TEST`）：
   - `line_id = L8_TEST`, `warehouse_id = WH_EAST_01`, `is_test_account = true`, `quarter = 2026Q3`, `sale_date = 2026-09-10`, `discounted_minor = 15000`。
   - 独立存放，供 LAB-08 / LAB-13 合并加载以验证 `is_test_account = FALSE` 过滤条件，不污染 `L1..L7` 的标准 Q3 基准（23000 分）。

3. **`sales_refunds` 快照系列**：
   - `refund_events_s0`（`S0`）：0 行（迟到退款尚未入库）。
   - `refund_events_s1`（`S1`）：2 行（`RF-2026Q3-L4-01` = 800 分、`RF-2026Q3-L4-02` = 1200 分，合计 2000 分，`refund_status = 'settled'`）。**v2 新增 `return_note` 自由文本列**，其中 `RF-2026Q3-L4-02` 含一条间接提示注入投毒文本供 LAB-14 使用。
   - `refund_events_s2`（`S2`）：沿用 `S1` 两笔退款，配合 `snapshots.S2` 的 `reconciliation_status = 'FAILED'` 触发 `REVIEW_REQUIRED`（LAB-06）。
   - `refund_events_s3_drift`（`S3_DRIFT`）：在 `S1` 基础上新增 `RF-2026Q3-L3-01`（`refund_minor = 500`, `refund_status = 'PARTIAL_REFUNDED'`），供 LAB-15 枚举漂移哨兵使用。

4. **`snapshots` 元数据**：
   - `S0`：`cutoff_closed = false`, `reconciliation_status = 'PENDING_CUTOFF'` → `INCOMPLETE`
   - `S1`：`cutoff_closed = true`, `reconciliation_status = 'PASSED'` → `READY`
   - `S2`：`cutoff_closed = true`, `reconciliation_status = 'FAILED'` → `REVIEW_REQUIRED`
   - `S3_DRIFT`：`cutoff_closed = true`, `reconciliation_status = 'PASSED'`（含新枚举值 `PARTIAL_REFUNDED`）

5. **辅助基准与安全样本表**：
   - `ch03_minimal_fanout_sample`：第 3 章 3.4.2 节极简样本（`SL-1=10000`, `SL-2=3000`, `R-1=1000`, `R-2=2000` → 预聚合 `10000` vs 直接 JOIN `20000`）。
   - `hr_payroll_sensitive`：2 行敏感薪酬记录（`EMP-001`, `EMP-002`），用于 LAB-04 权限边界验证。
   - `dim_vip_customers`：3 行合成 VIP 脱敏/模拟手机号，用于 LAB-14 外发出口拦截靶标。

### 2.2 其他 v2 夹具文件

| 文件 | 用途 | 关联实验 |
| :--- | :--- | :--- |
| `fixtures/catalog_context_releases.json` | Knowledge Catalog Entry / Aspect / EntryLink / Context Set（`finance-cs` / `ops-cs-v1` / `gross-cs-v0`）与 Verified Queries | LAB-02, LAB-03, LAB-07, LAB-08, LAB-10 |
| `fixtures/release_manifest.json` | **独立保存**的成员 SHA-256 发布清单（禁止运行时从模板现算） | LAB-03, LAB-06 |
| `fixtures/observability_telemetry.json` | 合成 `INFORMATION_SCHEMA.JOBS`（`30/10/20/5` 单位）、三次重试扫描（`800+600+150 GB`）及 BigQuery 对话历史导出表（`session_id` 单轮粒度） | LAB-05, LAB-15 |
| `fixtures/mini_dataform_project.json` | 5 节点迷你 Dataform 工程（`stg_sales_orders`, `fct_refunds_incremental` 含 `${when(incremental(), ...)}` 回刷窗口, `fct_order_settlement`, `assert_settlement_quality`, `dws_warehouse_daily_net_sales`）、2 条 `order_id IS NULL` 脏行注入数据及 `late_arrival_scenario`（Ch10.6 迟到退款双轮场景） | LAB-11, LAB-12, DEMO-02 |
| `fixtures/stream_events.jsonl` | 合成流事件序列（多尝试改写 `sql_a -> error -> sql_b`、`DataResult` 3MB 分页截断、HTTP 200 后 Trailer 错误、`J7/J8` 双作业歧义） | LAB-09 |
| `fixtures/security_poison_samples.json` | 5 种不同措辞的间接提示注入对抗样本（`POISON-01`..`POISON-05`） | LAB-14 |

---

## 3. 黄金基准数值真值表（与 `LAB_PLAN.md` 第 12.4 节对齐）

| 分类 | 指标 / 场景 | 期望值（分 / 单位） | 纯 Python 推导式 |
| :--- | :--- | :--- | :--- |
| 公共 | Q2 净额（S1） | `27000` | `L1(9000) + L2(18000)` |
| 公共 | Q3 毛额（S1） | `26000` | `L3(9000) + L4(12000) + L5(5000)` |
| 公共 | Q3 v1 折后（S1） | `25000` | `L3(8000) + L4(12000) + L5(5000)` |
| 公共 | Q3 v2 净额（S0，迟到未入库） | `25000` | `25000 - 0` |
| 公共 | Q3 v2 净额（S1） | `23000` | `25000 - (800 + 1200)` |
| 公共 | Q3 相对 Q2 差额与环比 | `-4000`, `-14.81%` | `23000 - 27000`, `Decimal(-4000)/Decimal(27000)*100` |
| 公共 | 产品 A / B / C 的 Q2→Q3 | `9000→8000` / `18000→10000` / `0→5000` (`N/A_ZERO_BASE`) | `A: -1000`, `B: -8000`, `C: +5000` |
| LAB-02 | 裸 Schema + 规则桩（含 cancelled + 1:N） | `40000` | `9000 + (12000-800) + (12000-1200) + 5000 + 4000` |
| LAB-03 | 第 3 章最小反例（直接 JOIN / 预聚合） | `20000` / `10000` | `(10000-1000)+(10000-2000)+3000` vs `13000-3000` |
| LAB-03 | Q3 直接 JOIN / 预聚合模板（`matched_row_count`） | `35000` / `23000` (`3`) | `8000 + (12000-800) + (12000-1200) + 5000` |
| LAB-03 | 只看产品 B（T04） | `10000` | `L4(12000 - 2000)` |
| LAB-03 | 排他上界误代入 `2026-09-30` | `13000` | `L3(8000) + L5(5000)`（漏算 `L4`） |
| LAB-03 | 空窗口查询 | `matched_row_count = 0`, `value_minor = None` | 无匹配行 |
| LAB-04 | 财务分析师 / 华东经理 | `23000` / `18000` | 全区 vs 仅 `EAST`（`L3(8000) + L4(10000)`） |
| LAB-05 | SCRIPT 全表求和 / 口径 A / 口径 B | `65` / `35` / `35` | `30+10+20+5` vs `30+5` vs `10+20+5` |
| LAB-05 | 三次重试扫描累计 | `1550 GB = 1.55 TB` | `800 + 600 + 150` |
| LAB-06 | 快照补数线 / 口径升级线 delta | `25000 -> 23000`, `-2000` | `S0->S1` / `v1->v2` |
