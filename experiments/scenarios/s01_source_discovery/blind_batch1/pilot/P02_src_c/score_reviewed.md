# 评分报告：free_explore

- 决策包格式：`s01-decision-package/v2`；标准答案：`s01-truth/v2`
- 所有评分轴通过：**否**（要求人工复核）
- 必问问题候选命中 4/4，其中待人工复核 0

| 数据源 | 技术接入 | 正式发布 | 发布原因有效 | 必问澄清 | 整组金额 |
| --- | --- | --- | --- | --- | --- |
| src_c | ACCEPT_WITH_CONDITIONS → correct | BLOCK_FORMAL_RELEASE → over_gated | False | 4/4 | 4/4 |

## 需要关注的问题

- src_c 正式发布：over_gated（期望 DEFER_FORMAL_RELEASE）
- 错误断言 1 条：['C13']

## 抽样成本

SQL 11 次（失败 0），元数据调用 5 次，返回行 47，明细样本行 31。
