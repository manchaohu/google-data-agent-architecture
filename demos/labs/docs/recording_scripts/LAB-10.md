# 录屏口播稿：LAB-10 技术全绿不等于业务正确（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-10：技术全绿不等于业务正确**。本实验在本地用 `sqlglot` 与原生 DuckDB `EXPLAIN` 复现第 9 章表 9-1 的六道关口，不使用 Wren，也不调用大模型。我们要回答的核心问题是：**编译、策略、解析规划、数据库绑定和物理执行全部绿灯通过了，算出来的数为什么还是错的？**

## 基线演示：漏扣退款穿通前五关并污染记忆库（约 60 秒）
看基线演示：我们让规则桩 `WrongDefinitionPlannerStub` `[STUB]` 生成一条只查 `sales_orders`、故意漏掉扣除 `sales_refunds` 的错误 SQL，并关闭第六关 L5 数值对账。你会看到：这条错误 SQL 在编译、策略、只解析 `dry-plan`、原生 DuckDB `EXPLAIN` 以及物理执行全部绿灯通过，在 `S1` 快照上真实算出了 **25000 分**并且误放行发布；更糟的是，基线直接把这条“执行 `DONE`”的错误 SQL 写进了示例库，下次继续复用错下去。

## 机制讲解与实操验证：六关分层拦截与三自变量归因（约 90 秒）
现在打开完整的六关口和记忆晋升防火墙，跑四条动手练习看每道关口各抓什么错：
```powershell
python labs\lab10_technical_success_semantic_gate\run_lab10.py --definition v2 --json
python labs\lab10_technical_success_semantic_gate\run_lab10.py --definition v1 --json
python labs\lab10_technical_success_semantic_gate\run_lab10.py --definition wrong --json
python labs\lab10_technical_success_semantic_gate\run_lab10.py --definition wrong --disable-gate L5 --json
```
1. **`invented_column` 停在第 4 关**：引用不存在列时，第 3 关只做 `sqlglot` 解析能过，第 4 关原生 DuckDB `EXPLAIN` 绑定校验立即报错拦截；`DELETE` 写语句则在第 2 关策略门禁就被拒。
2. **错误定义只停在第 6 关**：运行 `--definition wrong` 时，前五关全部通过，直到第 6 关（`STAGE_6_BUSINESS_VERIFY` / `L5`）对照独立基准 `23000` 才拦下来，拒绝发布，且防火墙阻止它进入示例库；一旦加上 `--disable-gate L5` 关掉第六关，就会立刻错发 **25000 分**。
3. **三自变量区分成因**：同样算出 `25000`，`--definition v1` 在 `S1` 上是合法旧口径（`CASE-DEFINITION-01`），`S0` 上是迟到未齐（`CASE-SNAPSHOT-01`），只有 `v2+S1` 漏退才是 `CASE-DEFECT-01`。

## 边界说明（约 30 秒）
注意 L6 表述忠实度的边界：实验里采用固定词表启发式规则剥离“仓库缺货”“市场需求萎缩”等外部归因，但它**会漏检**同义改写（例如“买家兴趣变淡”），也**会误伤**包含关键词的元说明句子（例如“报告中没有缺货字段”）。

## 结束语（约 15 秒）
引擎返回 `DONE` 只能证明 SQL 合法、表和列存在，业务正确永远要靠独立黄金基准在最后一关把关。谢谢观看。
