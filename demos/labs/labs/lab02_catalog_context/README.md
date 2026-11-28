# LAB-02：目录知识与动态上下文

> **核心问题**：同一个规划器，拿到不同的上下文，生成的 SQL 和结果有什么不同？  
> **对应章节**：Ch03 (3.2–3.7)、Ch04 (4.1–4.7, 表 4-2)  
> **证据等级**：`[G1]`（`lookupContext` 10 资源上限与软字符预算契约） / `[D1]`（完备性门禁拦截 C1–C5 与客户端分批合并） / `[X1]`（同一 `ContextDrivenPlannerStub` 在裸 Schema 下 `40000` 分 vs 受控上下文 `23000` 分） / `[U]`（服务端真实的截断位置与重排权重）

---

## 1. 运行命令

> 默认在 `demos/labs/` 目录下执行；不调用 Google Cloud，不调用任何大模型 API。支持原生 DuckDB 与兼容降级层双模式运行。

**Windows PowerShell**：

```powershell
cd demos\labs
.\.venv\Scripts\python.exe labs\lab02_catalog_context\run_lab02.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab02_catalog_context/run_lab02.py
```

*(查看完整 JSON 输出追加 `--json`；强制兼容层追加 `--engine compat`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：裸 Schema + `ContextDrivenPlannerStub`）

- **做了什么**：向规则桩 `ContextDrivenPlannerStub` 仅传入物理表与列名（`bare_schema_columns`），不提供指标公式、有效状态枚举和 1:N 预聚合规则。
- **观察到的错误结果**：`ContextDrivenPlannerStub` 退化生成 `SUM(s.gross_minor - COALESCE(r.refund_minor, 0))`、不过滤 `status = 'paid'` 且直接 `LEFT JOIN sales_refunds`，算出 **`40000` 分**（混入已取消 `L6 +4000`、未扣折扣 `L3 +1000`、一对多扇出重复累加 `L4 +12000`）。
- **根因**：SQL 生成规则桩仅依据上下文中实际存在的语义锚点工作，缺少语义契约时必然产生错误 SQL。

### 2.2 机制（完备性门禁 + 分段预算截断 + 11 资源分批 + C3/C5 检测）

- **做了什么**：
  1. **完备性门禁 + 同一规划器**：检查 `metric_formula`、`status_filter`、`join_pre_aggregation`、`unit_minor` 四个必选锚点；全部就位后交由**同一个** `ContextDrivenPlannerStub` 生成 CTE 预聚合 SQL。
  2. **按段落预算截断（第 4.3.2 节）**：序列化上下文按命名段落拼接与截断，显式报告 `included_sections` 与 `truncated_sections`（开启 `--all-schema-fields` 且 `--budget 1000` 时可清楚看到宽表扩展列将尾部的 `join_pre_aggregation` 段落挤出）。
  3. **真实 11 资源请求与分批合并**：构造 11 个资源请求（2 核心表 + 9 扩展表），单次调用被 `REJECTED_LOOKUP_LIMIT`（`11 > 10`）拒收，拆分为 2 批（10 + 1）读取并合并后达到 `READY_GOVERNED_CONTEXT`。
  4. **C3 跨域冲突与 C5 结构漂移**：未锁定 `domain_scope` 时同时召回财务域（`23000`）与运营域（`25000`），门禁返回 `STOPPED_CROSS_DOMAIN_CONFLICT` 转澄清；底层 `discounted_minor` 改名后触发 `STRUCTURAL_DRIFT`；缺 `sales.refunds` 权限返回 `STOPPED_PERMISSION_PRUNED`；缺连接链路返回 `STOPPED_MISSING_JOIN_CONTRACT`。
- **验证结果**：完备上下文下同一规划器精确算出 **`23000` 分**（`finance-ctx-20261108-r2`）。

### 2.3 边界（防不住或会误判的情况）

- **门禁仅检查锚点“存在”，不检查公式“正确”**：当概念文档自身写错公式（例如将 `net_sales_v2` 的公式错写为 `SUM(s.gross_minor) WHERE s.status = 'paid'`）时，完备性门禁仍判定 `READY_GOVERNED_CONTEXT` 放行，规划器据此算出错误的 **`26000` 分**。公式正确性必须依赖第 5/14 章的独立黄金基准回归。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 开启全字段并把字符预算压低到 `1000` | `python labs\lab02_catalog_context\run_lab02.py --all-schema-fields --budget 1000` | `interactive_cli_run.gate_result.status` 变为 **`STOPPED_BUDGET_TRUNCATED`**，`truncated_sections` 包含 `join_pre_aggregation`；若绕过门禁直接送给规划器，将产出直接 JOIN 的 **`35000` 分**。 |
| 练习 2 | 手动删除关联预聚合锚点 `join_pre_aggregation` | `python labs\lab02_catalog_context\run_lab02.py --drop-anchor join_pre_aggregation` | 门禁拦截返回 **`STOPPED_MISSING_ANCHOR`**（`missing_anchors = ["join_pre_aggregation"]`）；反事实绕过门禁将产出 **`35000` 分**。 |
| 练习 3 | 手动删除状态过滤锚点 `status_filter` | `python labs\lab02_catalog_context\run_lab02.py --drop-anchor status_filter` | 门禁拦截返回 **`STOPPED_MISSING_ANCHOR`**（`missing_anchors = ["status_filter"]`）；反事实绕过门禁会混入已取消订单 `L6 (+4000)`，算出 **`27000` 分**。 |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - 同一规划器在“裸 Schema”与“完整语义上下文”下会产生产生完全不同的 SQL 与数值结果（`40000` vs `23000`）；
  - 客户端完备性门禁能确定性拦截软预算截断（C4）、缺少关联契约（C2）、跨域冲突（C3）、结构漂移（C5）与超 10 资源请求（并可通过分批合并恢复）；
  - 存在性门禁无法发现“锚点内容本身写错”。
- **本实验不能证明**：
  - 不证明 Google 托管服务端内部的上下文截断位置、相关性排序算法或隐藏重排权重（`[U]`）；
  - 规则桩 `ContextDrivenPlannerStub` 不代表真实大模型的 SQL 生成准确率。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`ContextDrivenPlannerStub` 用确定性规则严格读取上下文中的 `ANCHOR_*` 标记生成 SQL，用于建立“上下文内容 → 生成 SQL → 结果数字”的可见因果链，不代表真实 LLM 能力。其具体分支规则如下：
  1. 存在 `ANCHOR_METRIC_FORMULA` 时提取指标表达式；仅在解析出有效 `ANCHOR_STATUS_FILTER` 时追加 `s.status = 'paid'`；
  2. 需要 JOIN `sales_refunds` 时，若存在 `ANCHOR_JOIN_PRE_AGG` 则按上下文中的 `cte=...` 使用预聚合 CTE；若缺少预聚合 CTE，则检查上下文中是否包含有效退款状态规则子串 `settled`：存在时按 `s.line_id = r.line_id AND r.refund_status = 'settled'` 直接 JOIN，否则无条件按 `line_id` 直接 `LEFT JOIN`；
  3. **裸 Schema 退化规则**：缺少 `ANCHOR_METRIC_FORMULA`（裸表列清单）时，只要 Schema 列清单中存在 `gross_minor` 就默认选 `gross_minor`（否则退化为 `discounted_minor`），且不做状态过滤与预聚合。
- **模拟量（`[SIMULATED]`）**：`lookupContext` 的字符预算截断、10 资源上限及序列化长度（带 `[SIMULATED]` 标记）均在本地内存中模拟 [G1] REST 契约形状，不调用 Knowledge Catalog 线上服务。
