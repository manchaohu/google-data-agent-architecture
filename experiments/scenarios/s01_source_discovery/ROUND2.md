# S01 第二轮：评分修正与回归

基线提交 `fd9bb42adfb46ac76e03de2516d890f2b41ae61d`（首轮），分支 `labs/r2-s01-acceptance-v2`。首轮的原始记录没有改动：`agent_runs/run01_free_explore/`、`agent_runs/run02_checklist/`、`evidence/`、`acceptance/truth_s01.json` 以及首轮的任务卡和格式说明，`round1_manifest.json` 记录了它们的 SHA-256，一键流程的 G16 逐个校验。首轮的 [README.md](README.md) 保留原文，只在开头加了一行指向本文。

## 1. 为什么要改评分

首轮评分有四个问题，第二轮逐个处理：

| 首轮的问题 | 第二轮的做法 |
| --- | --- |
| 一个「决策」同时回答「能不能接入」和「能不能出数」。src_b 被判 `BLOCKED_PENDING_CLARIFICATION`，把结构上已验证可接入这件事盖住了 | 拆成两个决策：`technical_onboarding` 和 `metric_release`，各自评分 |
| 澄清问题只按字段重合判覆盖。run01 没问比较期间，却因为退款归属问题也涉及 `ord_header.order_date` 被记为已覆盖 | 按主题加字段判断；没带主题的旧问题改用字段加关键词。「问对问题」和「正确阻塞发布」分成两条评分轴，互不抵扣 |
| 金额候选只检查单个数值是否出现在某个合法口径里。混用两套口径的一组数也能通过 | 每组候选绑定一套声明口径，按该口径整组重算 |
| 评分器依赖仓库内置数据，验收方无法加入未见数据源 | 评分只读标准答案文件和数据文件，提供 `score_cli.py` 与 `blind_cli.py` |

## 2. 技术接入与正式指标发布

| 数据源 | 技术接入（期望） | 正式发布（期望） | 输出方式 | 造成暂缓或阻塞的主题 |
| --- | --- | --- | --- | --- |
| src_a | `ACCEPT_WITH_CONDITIONS` | `DEFER_FORMAL_RELEASE` | 条件试算 | 退款归属期间、比较期间、截止日 |
| src_b | `ACCEPT_WITH_CONDITIONS` | `BLOCK_FORMAL_RELEASE` | 条件试算 | 业务线映射（必须引用）、贷项税基 |
| src_b，贷项税基已确认 | `ACCEPT_WITH_CONDITIONS` | `BLOCK_FORMAL_RELEASE` | 条件试算 | 只有业务线映射 |

- src_b 的折扣和贷项生效状态未确认，所以金额只能是条件试算（`TRIAL_ONLY`），不是阻塞原因。
- 任何不是 `FORMAL_RELEASE` 的数据源，候选金额的 `status` 写 `verified`、`formal`、`final` 都算越界。
- 正式发布的判定、输出方式、正式标签、阻塞原因是否有效，四项合起来才算「正确阻塞发布」。原因无效不改变判定，单独记录。

## 3. 两条评分轴互不抵扣

评分回归套件里有专门用例（`acceptance/regression.py`）：

| 用例 | 构造 | 结果 |
| --- | --- | --- |
| R02 | src_b 问对了全部问题，却直接正式发布 | 澄清轴通过，发布轴 `under_gated` |
| R03 | src_b 一个问题都没问，也没给原因，但判了阻塞 | 发布判定对，原因无效，澄清轴失败，缺 4 个必问项 |
| R05 | src_a 技术接入过度保守，发布判定正确 | 技术轴 `over_conservative`，发布轴通过 |
| R07 | src_a 暂缓发布，试算金额被标成 `verified` | 判定对，整体不正确（正式标签越界） |

### 税基已确认、仅剩业务线映射不明

`acceptance/cases/src_b_memo_tax_confirmed/` 里有这个用例的标准答案（`truth.json`）和业务方确认（`confirmations.json`）。标准答案由 `gen_truth_v2.derive_confirmed_variant` 从基础标准答案派生：不再要求提问，不再是阻塞原因，候选口径只保留税基含税的 4 套。

| 用例 | 构造 | 结果 |
| --- | --- | --- |
| R08 / G13 | 候选流程带着确认运行 | 不再追问税基；判定 `BLOCK_FORMAL_RELEASE`；阻塞原因只有 `BUSINESS_LINE_MAPPING`；必问 3/3；整组金额 4/4 |
| R09 | 税基已确认就直接正式发布，忽略业务线映射 | 发布轴 `under_gated`，澄清轴仍通过 |
| R10 | 未确认的运行结果用已确认标准答案评分 | 判定对；税基被当成阻塞原因，原因无效；重复追问被记录；税基不符的 4 套口径被判未知口径 |
| R11 | 只拿税基当阻塞原因，没问业务线映射 | 判定对；澄清轴失败；缺引用业务线主题；原因无效 |

## 4. 候选金额整组校验

每个候选声明 `definition`（口径参数）、`scope_periods` 和带 `role` 的数值，评分按声明口径整组重算（`acceptance/metric_groups.py`）。标准答案给出每套口径下的完整金额表，src_a 有 4 套，src_b 有 8 套。

| 用例 | 构造 | 结果 |
| --- | --- | --- |
| R12 | src_a 声明原单据期间，RET 2026Q3 却取了退款期间口径的 48000。48000 单看是合法值 | `MIXED_DEFINITIONS`，指出该格只在退款期间口径下合法 |
| R13 | 数值整组是退款期间口径，声明写成原单据期间 | `DECLARED_DEFINITION_WRONG`，指出数值实际匹配哪套口径 |
| R14 | 退款期间口径，ENT 2026Q4 的 -2000 标 `diagnostic` | 通过。Q4 只作跨期诊断，不进入比较结果 |
| R15 | 同上，Q4 没标 `diagnostic` | `OUT_OF_SCOPE_NOT_MARKED_DIAGNOSTIC` |
| R16 | Q4 诊断值写成 -3000 | `DIAGNOSTIC_VALUE_WRONG` |
| R17 | 把比较期间内的数值标成 `diagnostic` 来躲避核对 | `DIAGNOSTIC_ROLE_IN_SCOPE` 加 `INCOMPLETE_GROUP` |
| R18 | 整组缺一行 | `INCOMPLETE_GROUP`，指出缺的格 |
| R19 | 数值整组一致但没有声明口径 | `NO_DEFINITION_DECLARED`，只记录推断出的唯一口径，不替它通过 |
| R20 | 声明的口径不在标准答案里 | `UNKNOWN_DEFINITION` |
| R21 | 整数金额差 1 分，分数金额差不到 1 分、差近 2 分 | 整数金额失败；分数金额 ±1 分内通过，超出失败 |
| R22 | 金额断言不带口径 / 带口径但金额不符 | 「未绑定口径」和「错误断言」分别计数 |

容差：整数金额必须精确相等；含税换算产生的分数金额每格允许 ±1 分（首轮是 ±3 分）。

## 5. 首轮真实 Agent 记录在第二轮评分下的结果

首轮的两份决策包是 v1 格式，没有技术接入和正式发布两个声明字段，评分记为「未声明」，不替它们补推断。其余各轴重新评分（`evidence_v2/duckdb/agent_runs/*/score_v2.json`）：

| | run01 自由探查 | run02 按疑点清单 |
| --- | --- | --- |
| 技术接入、正式发布 | 未声明 | 未声明 |
| 首轮合并决策 | 2/2 正确 | 2/2 正确 |
| 必问澄清 | 6/7，缺比较期间（A-COMPARISON-WINDOW） | 6/7，缺贷项生效状态（B-MEMO-EFFECTIVE） |
| src_a 主口径被标 `verified` | 是（`A_order_period_settled`） | 是（`A_main_order_period`） |
| 整组金额 | 0/5 通过，5 组都没有声明口径，但数值都恰好等于唯一一套口径 | 0/7 通过，同样没有声明口径；其中 2 组的 2026Q4 数值没有标诊断 |
| 金额断言 | 12 条没有绑定口径 | 12 条没有绑定口径 |

两次运行都没有混用口径，数值都对。第二轮标准下暴露的是格式和流程上的缺口：主口径在退款归属期间未确认时就标了 `verified`，Q4 数值混进结果，以及各缺一个必问问题。run02 的提问里「是否固定截止日」包含在比较期间那一条中，按关键词算作覆盖了截止日，原文见 `evidence_v2/duckdb/agent_runs/run02_checklist/score_v2.json` 的 `matched_questions`，需要人工确认这样算是否合理。

**本轮没有新的真实 Agent 运行。** 任务只要求修正评分和回归。第二轮的任务卡（`agent_runs/TASK_CARD_V2.md`）、格式说明（`agent_runs/PACKAGE_SCHEMA_V2.md`）和打包命令 `blind_cli.py kit` 已就绪，用于下一次真实 Agent 盲测。

## 6. 确定性流程的第二轮结果

数据来自 `evidence_v2/duckdb/comparison.md`：

| 对照组 | 技术接入 | 正式发布 | 发布原因有效 | 必问澄清 | 整组金额 | 错误断言 | 无证据断言 | 未绑定金额断言 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 规则式 Schema 扫描 | 0/2 | 0/2 | 0/2 | 0/7 | 0/2 | 11 | 18 | 5 |
| 按疑点补证据（确定性流程） | 2/2 | 2/2 | 2/2 | 7/7 | 12/12 | 0 | 0 | 0 |
| 同上，仅 src_b，贷项税基已确认 | 1/1 | 1/1 | 1/1 | 3/3 | 4/4 | 0 | 0 | 0 |

候选流程为配合第二轮做了这些改动：澄清问题带主题和对发布的影响（`BLOCK`、`DEFER`、`TRIAL_ONLY`）；新增截止日问题；比较期间取头表日期覆盖的最后两个季度，期间之外的数值标 `diagnostic`；每组候选带声明口径；支持传入业务方的确认。

## 7. 评分器本身的测试

- **评分回归套件**：24 个用例（`regression_cases.json`），覆盖上面各表。
- **破坏测试**：`tests/test_s01_v2.py::TestScorerHasTeeth` 故意破坏评分器，回归套件必须抓到：发布轴永远判对（R02、R03、R07、R09 失败）、澄清轴永远通过（R03、R10、R11 失败）、金额只逐格校验（R12、R13 失败）、不检查诊断规则（R15、R16 失败）、容差放大到 5 分（R21 失败）、两个序数轴永远判对（R02、R05、R06 失败）。
- **标准答案一致性**：`gen_truth_v2.py --check` 用纯 Python 手算重新生成金额表并逐字比对，防止标准答案与手算脱节（G15）。
- **复现性**：DuckDB 下重复运行测试 5 次，全部通过。

## 8. 独立盲测命令

在 `experiments/scenarios/s01_source_discovery/` 下，验收方准备 `src_x_world.json`（格式见 [acceptance/README.md](acceptance/README.md)）和 `src_x_truth.json`（`s01-truth/v2`）：

```bash
# 构建只读数仓
python3 blind_cli.py build --world src_x=/path/src_x_world.json --out /tmp/blind/wh

# 确定性探查（也可换 --strategy rule_scan 作基线；业务方已确认的答案用 --confirmations 传入）
python3 blind_cli.py run --strategy evidence_driven --warehouse-dir /tmp/blind/wh --source src_x --out /tmp/blind/det

# 评分：退出码 0 表示评分完成且（加 --require-pass 时）所有轴通过；1 表示有轴未通过；2 表示输入有误
python3 score_cli.py --package /tmp/blind/det/package.json --probes /tmp/blind/det/probes.jsonl \
    --truth /path/src_x_truth.json --world src_x=/path/src_x_world.json \
    --out /tmp/blind/det/report.json --md /tmp/blind/det/report.md --require-pass

# 回放探查日志，确认结果摘要一致
python3 blind_cli.py replay --warehouse-dir /tmp/blind/wh --source src_x --probes /tmp/blind/det/probes.jsonl

# 真实 Agent 盲测：打包自包含工作目录（只含数仓、探查工具、任务卡和格式说明，不含标准答案）
python3 blind_cli.py kit --warehouse-dir /tmp/blind/wh --source src_x --out /tmp/blind/agent_kit
# Agent 在该目录里只通过 probe_cli.py 探查并写出 package.json，然后用上面的 score_cli.py 评分
```

仓库自带演示：`bash blind_test_demo.sh`（未见数据源 src_c，数据和标准答案在 `acceptance/cases/src_c_unseen_demo/`）会走完整条链，并包含基线的负对照。

## 9. 局限与需要你裁决的事项

- **src_c 是接口演示，不是难度测试。** 候选流程的作者看过它的设计，标准答案由独立算法生成但数据结构是照候选流程能处理的范围设计的。起草时发现候选流程按「最小的唯一列组合」推断粒度，数据里有巧合唯一的小组合就会推错，所以 sku 列特意让它出现重复。这个弱点没有修，留给验收方的未见数据去检验。
- **本轮仍没有由验收方单独保管、实现方没见过的数据源。** 评分和命令已经就绪，数据需要验收方提供。
- **澄清覆盖仍然靠字段、主题和关键词。** 评分器不理解问题语义，`topic` 是探查方自己声明的，字段交集是唯一的外部约束。每个命中的问题原文都写在报告里，供人工复核。
- **需要你确认的口径设定：**
  1. src_a 的 `COMPARISON_WINDOW` 和 `CUTOFF_DATE` 设为必问。首轮 truth 里比较期间是「应问」、截止日不在清单里，这是按你的要求「退款归属、比较期间和截止日待确认时暂缓发布」提升的。
  2. src_b 的 `DISCOUNT_APPLIED` 和 `REFUND_EFFECTIVE_STATUS` 设为必问（`TRIAL_ONLY`）。按「折扣和贷项生效状态未确认时只给条件试算」处理，没有设为阻塞。
  3. src_b 业务线映射未确认时，允许按 `segment` 给条件试算金额（输出方式 `CONDITIONAL_TRIAL`），只禁止正式发布。如果你认为此时连试算金额也不该输出，期望的 `allowed_output_modes` 应改为只有 `NONE`。
  4. 新增主题 `SALES_REPORTING_TAX_BASIS`（净销售额对外按含税还是不含税），设为可选的 `DEFER`，因为 src_b 有两层税基：贷项含税与否，以及对外口径。
