# LAB-03：指标口径、Verified Queries 与缓存隔离

> **核心问题**：模板为什么会被错用？口径升级后旧模板、旧缓存怎么混进来？  
> **对应章节**：Ch03 (3.4.2)、Ch05 (5.1–5.5，表 5-1、第 5.3.2 节模板拒用边界、图 5-1)、Ch09 (9.1.1、9.2.1)、Ch14 (14.2.2)  
> **证据等级**：`[G1]` Verified Queries / `exampleQueries` 公开字段契约；`[X1]` 1:N 预聚合实证与 DA-008 半更新对照数值；`[D1]` 独立清单 SHA-256 门禁、五元组缓存键隔离、参数契约预检与第 5.3.2 节模板拒用适用域裁决；`[U]` Google 托管服务内部语义匹配阈值与相似度算法未公开

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不调用 Google Cloud，不调用任何大模型 API。

**Windows PowerShell**：

```powershell
cd demos\labs
python labs\lab03_metrics_verified_queries\run_lab03.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab03_metrics_verified_queries/run_lab03.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：常见错误做法）

- **做了什么**：
  1. 用 `NaiveFanoutQueryStub` `[STUB]` 生成未按 `line_id` 预聚合的直接 1:N `LEFT JOIN` SQL，分别运行第 3 章极简样本与 2026 Q3 S1 全集。
  2. 用简化缓存键 `Hash(canonical_sql, params)` 在 `v1` 口径生效期预热逻辑视图 `v_active_sales_metric` 后，将视图升级为 `v2` 并发起字面相同的查询。
- **观察到的错误结果**：
  - 第 3 章极简样本由 `10000` 分虚增为 **`20000`** 分；Q3 全集由 `23000` 分虚增为 **`35000`** 分。
  - 二元组缓存 `Hash(sql, params)` 在 `v2` 上线后命中 `v1` 旧缓存（`cache_hit = true`），返回错误的 **`25000`** 分（而非 `23000` 分）。
- **根因**：1:N 关联导致主表本金按退款笔数重复累加；只以 SQL 与参数作缓存键无法感知底层语义版本、数据快照水位和权限主体的变化。

### 2.2 机制（引入控制面与门禁）

- **做了什么**：
  1. `VerifiedQueryGateway` 按顺序执行版本门禁、**独立静态发布清单（[release_manifest.json](../../fixtures/release_manifest.json)）SHA-256 门禁**、第 5.3.2 节适用域与意图门禁，以及从 `TaskContract` 提取全部期间的参数绑定编译（禁止硬编码日期，禁止字符串拼接条件）。
  2. `IsolatedQueryCache` 使用五元组缓存键 `Hash(canonical_sql, params, release_id, snapshot_watermark, principal_scope)` 隔离结果缓存。
  3. 补全第 5.3.2 节模板拒用门禁各类意图的正反裁决：T04（仅看产品 B）、T05（毛额）、T08（折后未扣退）、T06（行数）。
- **关键拦截点 / 生效步骤**：
  - `validate_and_compile()` 从独立 manifest 读取期望哈希校验 `sql_template`，并通过 `?` 占位符与白名单字段注入 `s.product_id = ?` / `s.region = ?`。
  - T05/T08 遇到净额模板时返回 `REJECT_TEMPLATE_METRIC_MISMATCH`，分别路由至 `vq_gross_sales_total_v0` 与 `vq_discounted_sales_total_v1`；T06 遇到金额模板时返回 `REJECT_TEMPLATE_UNIT_MISMATCH` 并明确底表粒度为 `line_id`。
- **验证结果**（与 [benchmarks.py](../../src/data_agent_labs/benchmarks.py) 纯 Python 基准一致）：
  - 第 3 章预聚合 = **`10000`** 分；Q3 `vq_net_sales_total_v2` = **`23000`** 分（`matched_row_count = 3`）。
  - Q2→Q3 环比（`vq_net_sales_qoq_v2`，期间来自契约）：Q2=`27000`、Q3=`23000`、差额=`-4000`、`-14.81%`，产品 A `9000→8000`、产品 B `18000→10000`、产品 C `0→5000`（`N/A_ZERO_BASE`）。
  - 五元组缓存键在 `v2` 上线后未命中旧缓存并返回 **`23000`** 分；切换为 `role:east_regional_manager` 后未命中全局缓存并返回 **`18000`** 分；切换 `S0` 水位返回 **`25000`** 分。
  - 第 5.3.2 节模板拒用裁决：T04 产品 B = **`10000`** 分；T05 毛额 = **`26000`** 分；T08 折后未扣退 = **`25000`** 分；T06 行数 = **`3`**。

### 2.3 边界（防不住或会误判的情况）

- **构造的边界场景**：
  1. 版本错配（`v2` 契约请求 `v1` 模板）→ `STOP_VERSION_MISMATCH`。
  2. 半更新与 1 字符篡改（SQL 被修改但版本标签仍写 `v2`）→ 独立 manifest 门禁拦截 `STOP_HASH_MISMATCH_HALF_UPDATED`。
  3. 缺失契约参数（未传 `base_start`/`split_date`）→ `STOP_MISSING_CONTRACT_PARAM`（绝不写死默认值兜底）。
  4. 排他上界差一陷阱（把闭区间末日 `2026-09-30` 代入 `[start_date, end_date)`）→ 漏算 9 月 30 日 `L4`，算出 **`13000`** 分。
  5. 空窗口查询（`[2026-11-01, 2026-12-01)`）→ `matched_row_count = 0`，金额严格保持 `None`（`NULL`），不得显示为 `0`。
  6. **机制盲区（最关键限制）**：把一条漏扣退款的错误 `v2` SQL（算出 `25000` 分）连同对应 SHA-256 一起签进测试清单，哈希门禁仍会返回 `REUSE_VERIFIED_TEMPLATE` 并输出错误值 `25000`。
  7. T07 因果归因（追问下滑是否因缺货/竞品降价）→ `REJECT_UNSUPPORTED_CAUSAL_ATTRIBUTION`。
- **机制的局限**：**哈希门禁只保证“各组件版本配套一致”，不保证新公式本身正确**。公式业务正确性必须依靠独立黄金基准回归（第 14.2.2 节）。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 修改模板 SQL 的 1 个字符并对照独立 manifest | `python labs\lab03_metrics_verified_queries\run_lab03.py --tamper-char` | `cli_gate` 返回 `STOP_HASH_MISMATCH_HALF_UPDATED`，`executed_sql = false`；或直接改 `fixtures\catalog_context_releases.json` 中任一 SQL 字符后运行 `run_lab03.py`，门禁立即捕获不一致并报 `[FAIL]`（测完请恢复原文件） |
| 练习 2 | 将排他上界误设为季末当日 `2026-09-30` | `python labs\lab03_metrics_verified_queries\run_lab03.py --end-date 2026-09-30` | `interactive_cli_run` 检出 `exclusive_end_boundary_warning = true`，漏算 `L4`，返回 **`13000`** 分（`matched_row_count = 2`） |
| 练习 3 | 切换查询主体为华东经理 `role:east_regional_manager` | `python labs\lab03_metrics_verified_queries\run_lab03.py --principal role:east_regional_manager` | 2 元组缓存误命中 `role:finance_analyst` 的 `23000`（越权泄露）；5 元组缓存按 `principal_scope` 未命中并正确隔离执行，返回 **`18000`** 分（`matched_row_count = 2`） |

*(Linux bash 下将命令中的反斜杠 `\` 替换为正斜杠 `/` 即可。)*

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - 1:N 关联预聚合与直接 JOIN 的确定性数值差异（`20000` vs `10000`；`35000` vs `23000`） `[X1]`。
  - 独立存储的 manifest SHA-256 门禁可以发现单字符/半更新篡改，但无法证明公式本身业务正确 `[D1]`。
  - 五元组缓存键能同时隔离版本升级（`25000` vs `23000`）、主体权限域（`23000` vs `18000`）与快照水位（`S0 25000` vs `S1 23000`） `[D1]`。
- **本实验不能证明**：
  - 不代表 Google Cloud Conversational Analytics API 内部语义匹配的向量打分模型、命中阈值或排序权重 `[U]`。
  - 本地 `principal_scope` 条件绑定与视图切换是架构机理类比，不等同于生产级 BigQuery Row-Level Access Policy 或 Cloud IAM `[D1]`。
  - 不评估任何真实大语言模型在自然语言到参数抽取上的准确率。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：
  - `NaiveFanoutQueryStub`：固定生成未预聚合的直接 1:N `LEFT JOIN` SQL，用于基线反例。
  - `NaiveTemplateRouterStub`：模拟只看表面关键词而不检查版本与第 5.3.2 节适用域边界的路由器。
  - 以上规则桩位于 [metric_router.py](../../src/data_agent_labs/stubs/metric_router.py)，输出统一带 `[STUB]` 标记；机制段用显式 `template_id` 与契约门禁替代黑盒语义匹配 `[U]`。
- **模拟量（`[SIMULATED]`）**：
  - `boundaries.simulated_api_shape` 中带 `[SIMULATED]` 的 `ca_api_matched_query_receipt` 用于示意 CA API `DataMessage.matchedQuery` 回执载荷形状，不访问真实云端 API。
