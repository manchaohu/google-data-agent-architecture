# 录屏口播稿：LAB-02 目录知识与动态上下文（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-02：目录知识与动态上下文**。本实验纯本地离线运行，不访问 Google Cloud，也不调用大模型。我们要回答的核心问题是：**同一个 SQL 规划器，拿到“裸 Schema”和拿到“完整语义上下文”时，生成的 SQL 和结果数字到底有什么不同？**

## 基线演示：只给裸 Schema 算出 40000 分（约 60 秒）
我们先看基线：把规则桩 `ContextDrivenPlannerStub` `[STUB]` 当成规划器，只给它物理表和列名，不给指标公式、有效状态过滤和 1:N 预聚合规则。它严格按收到的上下文行事，于是用 `gross_minor` 求和、没过滤 `status = 'paid'`、并且直接 `LEFT JOIN sales_refunds`，结果算出了 **40000 分**——混进了已取消订单、未扣折扣以及一对多扇出重复累加。

## 机制讲解与实操验证：完备性门禁 + 预算截断 + 11 资源分批（约 90 秒）
现在加上客户端完备性门禁。门禁在交给同一个 `ContextDrivenPlannerStub` 之前，先检查指标公式、状态过滤、关联预聚合和单位四个必选语义锚点：
- 四个锚点全部就位后，同一个规划器生成了先按 `line_id` 预聚合再左连接的 SQL，算得精确的 **23000 分**。
- 接下来用三个练习看门禁怎么按步骤拦截异常上下文：
  ```powershell
  python labs\lab02_catalog_context\run_lab02.py --all-schema-fields --budget 1000
  python labs\lab02_catalog_context\run_lab02.py --drop-anchor join_pre_aggregation
  python labs\lab02_catalog_context\run_lab02.py --drop-anchor status_filter
  ```
  1. 当把全字段打开、字符预算压低到 `--budget 1000` 时，宽表列把尾部的 `join_pre_aggregation` 段落挤出了预算，门禁立刻返回 `STOPPED_BUDGET_TRUNCATED`；如果不拦直接跑就会得到直接 JOIN 的 **35000 分**。
  2. 用 `--drop-anchor join_pre_aggregation` 删掉预聚合锚点，门禁拦下并返回 `STOPPED_MISSING_ANCHOR`（绕过门禁同样是 **35000 分**）。
  3. 用 `--drop-anchor status_filter` 删掉状态过滤，门禁同样拦截（绕过则会混入已取消订单 `L6`，算出 **27000 分**）。
- 实验还展示了超过 `lookupContext` 10 个资源上限时分两批（10 + 1）读取合并，以及跨域冲突（23000 vs 25000）与结构漂移检测。

## 边界说明（约 30 秒）
注意这个机制的边界：完备性门禁只能检查锚点**是否存在**，不能判断锚点里的公式**是否正确**。如果知识库文档自己把 `net_sales_v2` 的公式错写成毛额求和，门禁照样会放行 `READY_GOVERNED_CONTEXT`，算出错误的 **26000 分**。公式正确性必须靠黄金基准回归。

## 结束语（约 15 秒）
总结一句话：没有语义锚点，规划器就会用裸 Schema 猜出错误结果；但存在性门禁只管“有没有”，不管“对不对”。谢谢观看。
