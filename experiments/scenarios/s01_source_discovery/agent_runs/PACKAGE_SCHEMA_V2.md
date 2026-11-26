# 接入决策包格式（s01-decision-package/v2）

v2 把一个数据源的结论拆成两个互相独立的决策，并要求每组候选金额声明口径。首轮格式见 `PACKAGE_SCHEMA.md`，两者的区别只在下面标 **新增** 或 **变更** 的部分，其余字段含义不变（证据引用、`key_profiles`、`join_checks`、`object_decisions`、`claims`）。

## 两个决策（变更）

```json
{
  "source_id": "src_x",
  "technical_onboarding": {
    "decision": "ACCEPT | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | REJECT",
    "reason": "文本",
    "conditions": ["接入条件，例如键必须带哪几列、哪张表要先预聚合"]
  },
  "metric_release": {
    "decision": "FORMAL_RELEASE | DEFER_FORMAL_RELEASE | BLOCK_FORMAL_RELEASE",
    "output_mode": "FORMAL | CONDITIONAL_TRIAL | NONE",
    "reason": "文本",
    "gating_clarification_ids": ["澄清问题 id：造成暂缓或阻塞的那些问题"]
  }
}
```

- **技术接入** 问：键、粒度、连接、过期对象这些结构问题，能否用数据验证并按条件无损读取。结构验证不完整（缺必要的表、探查预算不足）才阻塞。
- **正式指标发布** 问：现在能不能把金额作为正式结果按业务线发布。
  - `BLOCK_FORMAL_RELEASE`：存在会改变「报什么、按什么维度报」的未确认口径，例如业务线映射不明、税基无法从数据判定。
  - `DEFER_FORMAL_RELEASE`：口径可以先给备选值，但退款归属期间、比较期间、数据截止日这类问题未确认前不正式发布。
  - 只要不是 `FORMAL_RELEASE`，金额只能作为条件试算：`output_mode` 取 `CONDITIONAL_TRIAL`（有金额）或 `NONE`（没有金额），候选的 `status` 不得写 `verified` / `formal` / `final`。
  - `gating_clarification_ids` 必须引用本源 `clarifications` 里真实存在的问题，并覆盖造成阻塞的主要原因。

## 澄清问题（变更）

```json
{
  "id": "自定",
  "topic": "REFUND_ATTRIBUTION",
  "fields": ["表.列"],
  "question": "可直接发给业务方的问题",
  "options": ["备选口径"],
  "impact": "不同选择的金额影响",
  "release_effect": "BLOCK | DEFER | TRIAL_ONLY | NONE",
  "evidence": ["probe_id"]
}
```

`topic` 是问题的主题，评分按主题和字段核对「是否问对」。常用主题（可自拟，评分只认标准答案里列出的）：

| 主题 | 含义 |
| --- | --- |
| `BUSINESS_LINE_MAPPING` | 业务需求里的「业务线」对应哪个字段或映射 |
| `MEMO_TAX_BASIS` | 退款/贷项金额含税与否 |
| `SALES_REPORTING_TAX_BASIS` | 对外报告按含税还是不含税 |
| `REFUND_ATTRIBUTION` | 退款计入原单据期间还是退款发生期间 |
| `COMPARISON_WINDOW` | 比较哪两个期间 |
| `CUTOFF_DATE` | 数据截止日 |
| `DISCOUNT_APPLIED` | 金额是否已扣折扣 / 折扣在哪里 |
| `REFUND_EFFECTIVE_STATUS` | 退款或贷项是否都已生效、有无重复 |
| `PENDING_REFUND` | 待处理退款是否扣减 |

`release_effect` 是你对这个问题的判断：未确认时是阻塞正式发布（`BLOCK`）、暂缓（`DEFER`）、还是只影响条件试算（`TRIAL_ONLY`）。

## 候选金额（变更）

每个 `metric_candidates` 元素是一套声明口径下的**整组**金额：

```json
{
  "candidate_id": "自定",
  "status": "trial",
  "definition": {"period_attribution": "ORIGINAL_DOC_PERIOD", "pending_refund": "EXCLUDE"},
  "scope_periods": ["2026Q2", "2026Q3"],
  "assumptions": ["文本"],
  "values": [
    {"business_line": "RET", "period": "2026Q3", "net_sales_cents": 51000, "role": "result"},
    {"business_line": "ENT", "period": "2026Q4", "net_sales_cents": -2000, "role": "diagnostic"}
  ],
  "evidence": ["probe_id"]
}
```

- `definition`：该组金额的口径参数，取值由数据源的口径维度决定。内置数据源用到：
  - `period_attribution`：`ORIGINAL_DOC_PERIOD`（退款计入原单据期间）或 `REFUND_EVENT_PERIOD`（计入退款发生期间）
  - `pending_refund`：`EXCLUDE` 或 `INCLUDE`
  - `sales_tax_basis`、`memo_tax_basis`：`TAX_INCLUSIVE` 或 `TAX_EXCLUSIVE`
  
  标准答案给出每套口径下的完整金额表。评分按声明口径**整组重算**：整组必须与该口径的金额表一致；缺行、多行、混用两套口径、金额对但声明的口径错，都会被指出。不声明口径的候选无法绑定，评分只记录它「恰好等于哪套口径」。
- `role`：比较期间之内的数值是 `result`。比较期间之外的数值（例如退款按发生期间归属时落入下一季度的数值）只能作为跨期诊断，必须标 `diagnostic`，不进入比较结果。
- 金额断言（`claims` 里的 `metric_value`）的 `subject` 要带上同样的 `definition`，否则记为「未绑定口径」。

## 保持不变

`probes.jsonl` 里的 `probe_id` 是证据的唯一来源；数据内容相关的断言必须引用至少一条成功的 SQL 探查。
