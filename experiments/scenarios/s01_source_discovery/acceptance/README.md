# 验收方使用说明：加入未见数据源

这份说明给独立验收方。你可以带自己的数据源和标准答案，用同一套评分给任何探查方式（确定性流程、真实 Agent、你自己的流程）打分。命令总览见场景目录下的 `blind_cli.py`、`score_cli.py`。

## 1. 数据文件（world）

与 `fixtures/*.json` 同格式，一个数据源一个文件：

```json
{
  "source_id": "src_x",
  "tables": {
    "orders": {
      "columns": [["tenant_id", "VARCHAR"], ["order_id", "VARCHAR"], ["amount", "BIGINT"]],
      "rows": [["T1", "O-1", 1000], ["T2", "O-1", 2000]]
    }
  }
}
```

列类型用 `VARCHAR`、`INTEGER`、`BIGINT`。日期放成 `YYYY-MM-DD` 文本，金额放成整数分。`blind_cli.py build` 用这个文件构建只读数仓；评分用同一个文件做连接、粒度、唯一性的手算。

## 2. 标准答案（truth，`s01-truth/v2`）

顶层：

| 字段 | 含义 |
| --- | --- |
| `truth_version` | 固定为 `s01-truth/v2` |
| `metric_tolerance_cents` | 分数金额（含税换算等）允许的取整误差，默认 1。整数金额必须精确相等 |
| `sources` | `{数据源编号: 下表}`，数据源编号要与 `--world` 里的编号一致 |

每个数据源：

| 字段 | 含义 |
| --- | --- |
| `technical_onboarding.expected` | 技术接入的期望决策：`ACCEPT`、`ACCEPT_WITH_CONDITIONS`、`BLOCKED_PENDING_CLARIFICATION`、`REJECT` |
| `metric_release` | 正式指标发布的期望，见下 |
| `tables` | 每张表：`acceptable_grains`（可接受的粒度列组合，列表的列表）、`usable_for_metric`（能否作为指标来源；过期汇总填 false） |
| `clarifications` | 澄清问题清单，见下 |
| `metric_scope_periods` | 比较期间，例如 `["2026Q2", "2026Q3"]`。期间之外的数值只能作诊断 |
| `metric_definitions` | 每套合法口径的完整金额表，见下 |
| `confirmed` | 业务方已确认的主题，可空 `{}` |
| `legacy_combined_decision` | 可选。只在评分首轮 v1 包时用 |

`metric_release`：

```json
{"expected_decision": "DEFER_FORMAL_RELEASE",
 "expected_output_mode": "CONDITIONAL_TRIAL",
 "allowed_output_modes": ["CONDITIONAL_TRIAL", "NONE"],
 "trial_status_labels": ["alternative", "trial", "conditional"],
 "formal_status_labels": ["verified", "formal", "final"],
 "gating_topics": ["REFUND_ATTRIBUTION", "COMPARISON_WINDOW"],
 "must_cite_topics": []}
```

- `expected_decision`：`FORMAL_RELEASE`、`DEFER_FORMAL_RELEASE`（口径可先给备选值，确认前暂缓）、`BLOCK_FORMAL_RELEASE`（会改变「报什么、按什么维度报」的未确认口径，阻塞）。
- `gating_topics`：合法的暂缓或阻塞原因。探查方引用其他主题当原因，判「原因无效」。
- `must_cite_topics`：阻塞时必须引用的主题（例如业务线映射）。
- 只要期望不是 `FORMAL_RELEASE`，带 `formal_status_labels` 标签的候选金额就越界。
- **声明交付就必须真交付**：输出方式是 `CONDITIONAL_TRIAL` 或 `FORMAL` 时，至少要有一组完整且通过整组校验的金额。明确选 `NONE` 时允许零组，但必须有有效的暂缓或阻塞原因，且发布决策不能是 `FORMAL_RELEASE`。
- 可选 `trial_dimension`（`{"field": "sales_doc.segment", "label_contains": "客户分群试算"}`）：业务线映射未确认时，试算候选必须在 `dimension_field` 和 `dimension_label` 里写明实际使用的原始维度字段和试算标注。

`clarifications` 的每一项：

```json
{"id": "C-CUTOFF", "topic": "CUTOFF_DATE", "any_of_fields": ["refund.refund_date"],
 "release_effect": "DEFER", "required": true, "keywords_any": ["截止"], "why": "..."}
```

- 评分按 **主题 + 字段 + 关键词** 判断「候选命中」：探查方的问题带 `topic`，`fields` 与 `any_of_fields` 有交集，**问题原文还要命中 `keywords_any` 里至少一个词**。主题和字段是探查方自己声明的，只看这两项，「请确认这个字段」也能拿满分。关键词要写实质内容的词，不要写字段名。没带 `topic` 的问题（例如首轮 v1 包）要求字段交集加关键词命中。
- 候选命中不等于问对。独立验收者读过问题原文后，用 `--review` 记录 `accepted` 或 `rejected`；`rejected` 的不计入「问对」，`--require-review` 要求所有必问问题的候选命中都已复核。`--review-template` 会把待复核的问题原文写成模板。
- `required: false` 的是可选问题，问了不扣分、没问不扣分。
- 设了 `"confirmed": true` 的是业务方已确认的问题，探查方再问会被记为「重复追问」。
- 可选 `definition_param`：这个主题对应的口径参数名，`gen_truth_v2.derive_confirmed_variant` 用它生成「已确认」变体。

`metric_definitions` 的每一项是一套合法口径和它的**整张金额表**（含比较期间之外的期间）：

```json
{"definition": {"period_attribution": "ORIGINAL_DOC_PERIOD", "pending_refund": "EXCLUDE"},
 "table": {"RET|2026Q2": 16000, "RET|2026Q3": 51000, "ENT|2026Q4": -2000}}
```

参数名和取值由你定，只要探查方在候选的 `definition` 里用同样的参数名。整数分写整数；含税换算等产生的分数金额写小数（4 位）。**金额表必须由你自己的独立手算得出**，不要用被评分的探查代码生成。`gen_src_c_demo.py` 是一个例子：它用一段独立的纯 Python 循环算表。

## 3. 评分轴

| 轴 | 回答的问题 | 判定 |
| --- | --- | --- |
| 技术接入 | 结构能不能按条件无损接入 | `correct` / `unsafe_accept`（接得太松）/ `over_conservative`（挡得太严） |
| 正式发布 | 现在能不能按业务线正式出数 | `correct` / `under_gated`（过早发布）/ `over_gated`（过度阻塞）；另查输出方式、正式标签、阻塞原因是否有效 |
| 澄清问题 | 必问的问题是否都问到了 | 必问覆盖、重复追问已确认问题、未匹配的问题 |
| 整组金额 | 每组候选金额是否等于声明口径下的整张表 | 见 `metric_groups.py` 的问题代码 |
| 其他 | 连接、粒度、断言、过期对象、抽样成本 | 与首轮一致，断言里的金额必须绑定口径 |

正式发布轴的「正确」包含四项：判定、输出方式、没有越界的正式标签、交付成立。阻塞原因是否有效单独记录。两条主轴互不抵扣：问对了问题不等于可以正式发布，判了阻塞也不等于问对了问题。`score_cli.py --require-pass` 要求所有轴通过。

## 4. 起草未见数据源的建议

- 先写业务真值，再造数据。真值里写清哪些问题数据能判定、哪些只能问业务方。
- 让「无法判定」的字段真的无法判定：两种答案都和数据相容。
- 避开探查流程已知的启发式：候选流程按「最小的唯一列组合」推断粒度，数据里若有巧合唯一的小组合会推错。这是起草 src_c 时发现的真实弱点，可以故意加入这类数据看流程怎么反应。
- 留一份只有验收方持有的数据，不要放进给探查方的目录。`blind_cli.py kit` 打包的目录里只有数仓文件、探查工具和任务卡，不含标准答案。
