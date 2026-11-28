# 录屏口播稿：LAB-11 Dataform 隔离编译与写集审查（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-11：Dataform 隔离编译与写集审查**。声明一下，本实验使用的是教学用 `mini_dataform` 模拟器，不兼容真实 Dataform，本地 `schemaSuffix` 也不是 BigQuery 数据集隔离或 IAM 权限。核心问题是：**Agent 写好了 SQLX 代码，在真正跑进数据库之前，怎么确定它会写到哪张表？**

## 基线演示：无后缀覆写与硬编码绕过删掉生产哨兵（约 60 秒）
我们在生产表 `dwd_commerce.fct_order_settlement` 里埋了一行哨兵记录 `SENTINEL_PROD = 1`：
1. 基线一不填 `schemaSuffix` 且关闭写集审查直接运行，物理 `schema` 和规范 `schema` 都是 `dwd_commerce`，哨兵记录当场从 **1 变成 0**，生产表被覆盖。
2. 基线二填了 `schemaSuffix = "pr88"`，但 SQL 里硬编码了一条 `DELETE FROM dwd_commerce.fct_order_settlement ...` 且关闭审查，结果虽然主表写进了沙箱 `pr88`，生产哨兵依然被删成了 **0**。
3. 基线三开启 `non_hermetic` 编译读系统时钟，同一份代码两次编译产出不同哈希。

## 机制讲解与实操验证：Hermetic 编译、AST 审查与零执行 `dry_run`（约 90 秒）
现在开启隔离编译与 `inspect_compilation_write_set`，运行三条练习命令：
```powershell
python labs\lab11_dataform_compile_writeset\run_lab11.py --schema-suffix "" --json
python labs\lab11_dataform_compile_writeset\run_lab11.py --schema-suffix pr88 --hardcode-target --json
python labs\lab11_dataform_compile_writeset\run_lab11.py --schema-suffix pr88 --include-dependents --json
```
1. **空后缀拦截**：传 `--schema-suffix ""` 时，审查立即返回 `SANDBOX_TARGET_NOT_ISOLATED`，执行次数 `exec_count = 0`，哨兵稳保 `1`。
2. **硬编码跨库 DML 拦截**：加上 `--hardcode-target` 后，虽然加了 `pr88` 后缀，`sqlglot` AST 扫描展开后的 SQL 依然抓出了跨 Schema 硬编码写目标，返回 `HARDCODED_TARGET_BYPASS`，`exec_count = 0`，哨兵保持 `1`。同时 `declaration` 动作保证读取 `sales_orders`/`sales_refunds` 不会误报。
3. **零执行 `dry_run` 爆炸半径**：从 `fct_refunds_incremental` 出发，不加 `--include-dependents` 预估覆写 **1 张**表；加上 `--include-dependents` 扩展传递下游后，预估覆写 **3 张**表（`executed_sql_count = 0`，不执行任何 SQL）。缺少 `${when(incremental(), ...)}` 还会发出 `INCREMENTAL_DEGENERATED_TO_FULL` 告警。

## 边界说明（约 30 秒）
必须看清两个边界：第一，超过 **24 小时**后 `CompilationResult` 会自动过期（`COMPILATION_EXPIRED`），跨天必须基于 Commit SHA 重新编译；第二，如果 SQL 把生产表名拼在字符串字面量里（动态 SQL），AST 看不到表引用，审查结果只能标为 `DYNAMIC_SQL_NOT_VISIBLE`。

## 结束语（约 15 秒）
把 `schemaSuffix` 和静态 AST 写集审查放在执行前，才能在不动生产表的前提下算清影响面。谢谢观看。
