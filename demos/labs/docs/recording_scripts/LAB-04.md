# 录屏口播稿：LAB-04 执行权限的三层边界（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-04：执行权限的三层边界**。本实验离线运行，不访问网络也不调用大模型。核心问题是：**为什么应用层的正则 SQL 检查守不住权限？把权限下沉到数据库引擎层后，为什么能守住？**

## 基线演示：绕过正则门禁与脆弱 WHERE 注入（约 60 秒）
先看基线反例：保留 v0.1 的正则表名门禁，以华东经理角色访问共享数据库。只要把敏感表名写成双引号 `"hr_payroll_sensitive"`、逗号连接或注释 `FROM/**/hr_payroll_sensitive`，正则全部失效，直接泄露敏感薪酬表 **2 行**或 **14 行**；同时应用层字符串拼接 `WHERE` 在 `CTE` 下报错、在 `UNION ALL` 下漏放北区行。

## 机制讲解与实操验证：AST 门禁 + 角色隔离库 + 严格 `actAs`（约 90 秒）
现在看三层递进防御是如何一步步拦住越权访问的，我们直接用四条练习命令对照：
1. **第一层：`sqlglot` `duckdb` 方言 AST 门禁**：
   ```powershell
   python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --sql "SELECT * FROM \"hr_payroll_sensitive\""
   ```
   在 `custom_sql_evaluation` 里可以看到：老正则判定 `allowed = true`，但 AST 门禁在 `LAYER1_AST_TABLE_ACL_GATE` 拦下，`reason_code = ACCESS_DENIED_TABLE:hr_payroll_sensitive`，`row_count = 0`。全套 17 条对抗 SQL（含 `read_csv`、`ATTACH`、CTE 遮蔽、`#` 注释）全部被拦，且 403 只尝试 **1 次**（零重试）。
2. **第二层：关闭 AST 与正则，验证引擎隔离独自兜底**：
   ```powershell
   python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --disable-layer ast --sql "SELECT * FROM \"hr_payroll_sensitive\""
   ```
   注意 `--disable-layer ast` 会同时关闭 AST 与正则层。SQL 直达只含授权表的角色隔离库（且关闭了外部访问），因为库里根本没有薪酬表，引擎层直接报 `LAYER2_ROLE_ISOLATED_ENGINE`，同样 **0 行泄露**。
3. **对照反事实与双角色金额**：如果用 `--disable-layer both` 关掉全部防线，就会在共享库泄露 **2 行**；而同一条合法求和 SQL，华东经理 `--role role:east_regional_manager` 算出 **20000 分**（折后），财务 `--role role:finance_analyst` 算出 **25000 分**（含华北）；全量净额分别是 **18000 分**与 **23000 分**。

## 边界说明（约 30 秒）
本实验有两个重要边界：第一，DuckDB 的“每角色一个独立数据库文件”只是教学类比，**不等同于 BigQuery 原生 RLS 或 Cloud IAM**；第二，表级隔离拦不住授权表内的两次 `SUM` 差分侧信道——财务对全区求 `25000` 再对非北区求 `20000`，依然能反推出华北订单的 **5000 分**。

## 结束语（约 15 秒）
应用层 AST 只能作前置防线，真正的安全底线必须下沉到执行身份与引擎层对象隔离。谢谢观看。
