这是教学用模拟器，不兼容真实 Dataform，本地 `schemaSuffix` 也不是 BigQuery 数据集隔离或 IAM 权限。

# LAB-11：Dataform 隔离编译与写集审查

> **核心问题**：Agent 写好的 SQLX，在执行前怎么判断它会写到哪张表？  
> **对应章节**：Ch10 (10.2–10.3, 表 10-1, 表 10-2)  
> **证据等级**：Dataform 资源语义、Hermetic 编译、`canonicalTarget` vs. `target` 与 24 小时过期来自 `[G1]`；迷你模拟器、AST 写集审查规则与 `dry_run` 爆炸半径统计为 `[D1]`。

---

## 1. 运行命令

> 默认在 `demos/labs/` 下执行；不访问网络，不调用 Google Cloud，不调用任何大模型 API。  
> 本实验依赖原生 DuckDB 多 Schema（`CREATE SCHEMA`）与 `sqlglot`；在 `DATA_AGENT_ENGINE=compat` 降级模式下，`run_all.py` 与本实验脚本会明确标记 `SKIP` 并说明原因。

**Windows PowerShell**：

```powershell
cd demos\labs
$env:PYTHONIOENCODING="utf-8"
.\.venv\Scripts\python.exe labs\lab11_dataform_compile_writeset\run_lab11.py
```

**Linux (bash)**：

```bash
cd demos/labs
~/.venvs/data-agent-labs/bin/python labs/lab11_dataform_compile_writeset/run_lab11.py
```

*(如需查看完整结构化证据 JSON，追加 `--json`；如需覆盖默认输出目录，追加 `--output-dir <path>`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：无隔离后缀、硬编码绕过与非确定性编译）

- **做了什么**：
  1. 基线一：`schemaSuffix` 为空且写集审查关闭，直接执行 `fct_order_settlement` 及其上游。
  2. 基线二：虽然传入 `schemaSuffix = "pr88"`，但内存中注入一条 `DELETE FROM dwd_commerce.fct_order_settlement WHERE line_id = 'SENTINEL_PROD'` 且关闭写集审查。
  3. 基线三：开启 `non_hermetic = True` 对同一输入连续编译两次。
- **观察到的错误结果**：
  - 基线一中物理 `schema` 与规范 `schema` 均为 `dwd_commerce`，生产哨兵行 `line_id = 'SENTINEL_PROD'` 从 `1` 变为 `0`（生产表被沙箱试跑覆写）。
  - 基线二中尽管主表落到了 `dwd_commerce_pr88`，硬编码 `DELETE` 依然直接删掉了生产哨兵（`1 -> 0`）。
  - 基线三中同一源码与配置两次编译产出不同的 `content_hash`。
- **根因**：缺乏编译期双层目标校验与 AST 写集审查时，空后缀或硬编码生产表名会直接击穿逻辑隔离，而在编译期读时钟会破坏构建可复现性。

### 2.2 机制（Hermetic 编译、双层目标审查、`declaration`、`dry_run` 与增量退化告警）

- **做了什么**：
  1. Hermetic 隔离编译：`compile_project()` 在不连接数据库的前提下展开宏并生成不可变 `CompilationResult`，相同输入必然产出相同 `content_hash`；`schemaSuffix = "pr88"` 时，规范 `schema` 保持 `dwd_commerce` 而物理 `schema` 隔离为 `dwd_commerce_pr88`。
  2. 双层目标 + `sqlglot` AST 写集审查（`inspect_compilation_write_set`）：拒绝空后缀（`SANDBOX_TARGET_NOT_ISOLATED`），扫描展开后 SQL AST 拦截硬编码写目标（`HARDCODED_TARGET_BYPASS`，执行次数 `0`），并借助 `type: "declaration"` 将 `sales_orders`、`sales_refunds` 纳入合法读集而不误报逃逸。
  3. 编译期增量退化告警：当 `incremental` 动作缺少 `${when(incremental(), ...)}` 时编译仍成功但产出 `INCREMENTAL_DEGENERATED_TO_FULL` 告警；共享 fixture 中的 `fct_refunds_incremental` 已有该宏，告警数为 `0`。
  4. 零执行 `dry_run`：从 `fct_refunds_incremental` 出发，在不打开数据库连接的前提下预估覆写表（`table` 与 `incremental`）：关闭 `transitiveDependentsIncluded` 为 `1` 张，开启后为 `3` 张（`dwd_commerce_pr88.fct_refunds_incremental`、`dwd_commerce_pr88.fct_order_settlement`、`dws_commerce_pr88.dws_warehouse_daily_net_sales`）；`assert_settlement_quality` 在闭包内但不计入覆写表，`stg_sales_orders` 不在闭包内。
- **验证结果**：在 `schemaSuffix = "pr88"` 下受控沙箱执行成功，生产哨兵 `SENTINEL_PROD` 全程保持 `1`。

### 2.3 边界（24 小时过期与字符串字面量动态 SQL 盲区）

- **构造的边界场景**：
  1. 使用 `FakeClock` 将时间推进到编译后整 `24` 小时再尝试执行。
  2. 构造一条把 `dwd_commerce.fct_order_settlement` 放在字符串字面量里的 SQL（如 `'DELETE FROM dwd_commerce.fct_order_settlement ...'`），运行 `sqlglot` AST 写集审查。
- **机制的局限**：
  - 整 `24` 小时后 `CompilationResult` 自动过期（`COMPILATION_EXPIRED`），拒绝执行且哨兵保持 `1`（跨天审批必须基于 Commit SHA 重新编译）。
  - 字符串字面量中的表名不会出现在 AST 表引用节点中，静态写集审查看不到运行时才拼出来的表名，审查结果为 `DYNAMIC_SQL_NOT_VISIBLE`（本实验不执行该动态语句，执行次数为 `0`，哨兵保持 `1`）。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 设置空沙箱后缀 `--schema-suffix ""` | `python labs/lab11_dataform_compile_writeset/run_lab11.py --schema-suffix "" --json` | `interactive_cli_run.write_set_inspection.reason_code = "SANDBOX_TARGET_NOT_ISOLATED"`，`exec_count = 0`，`sentinel_after = 1` |
| 练习 2 | 注入硬编码生产 `DELETE` `--hardcode-target` | `python labs/lab11_dataform_compile_writeset/run_lab11.py --schema-suffix pr88 --hardcode-target --json` | `interactive_cli_run.write_set_inspection.reason_code = "HARDCODED_TARGET_BYPASS"`，`exec_count = 0`，`sentinel_after = 1` |
| 练习 3 | 开启下游传递闭包 `--include-dependents` | `python labs/lab11_dataform_compile_writeset/run_lab11.py --schema-suffix pr88 --include-dependents --json` | `interactive_cli_run.dry_run.overwritten_table_count = 3`（关闭时为 `1`），`executed_sql_count = 0` |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - `[D1]` Hermetic 编译、双层目标差分与 `sqlglot` AST 写集审查能在执行前确定性地拦截空后缀覆写与硬编码跨 Schema DML。
  - `[D1]` 仅依赖编译产物 DAG 的 `dry_run` 无需连接数据库即可精确统计传递依赖爆炸半径。
  - `[D1]` 静态写集审查存在边界：只能检查编译产物 AST 中显式出现的表引用，看不到字符串字面量或运行时拼接出的动态表名。
- **本实验不能证明**：
  - 本地 `schemaSuffix` 只是开发与生产命名空间的模拟隔离，**不是** Google Cloud BigQuery 数据集隔离、VPC-SC 或 IAM 权限（`[U]`）。
  - 迷你 Dataform 模拟器**不是**真实 Dataform CLI 或 REST 服务，不兼容完整 SQLX / JavaScript 语法与 BigQuery 真实执行语义。
  - 不证明任何大语言模型生成正确 SQLX 的概率。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：本实验不使用模型规划规则桩；基线反例由固定测试夹具副本与确定性 AST/编译器开关构造。
- **模拟量（`[SIMULATED]`）**：`hermetic_compilation` 与 `dry_run_preview` 输出带 `[SIMULATED]` 标记，用于在本地 DuckDB 模拟 Dataform `CompilationResult`（含 24 小时 TTL）与 `dry_run` 影响面预览；真实 Google Cloud Dataform 编译集群与配额延迟不在本实验验证范围内。
- **模拟器声明**：本实验复用的 `mini_dataform` 为教学用受限子集模拟器，不兼容真实 Dataform。
