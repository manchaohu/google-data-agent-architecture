# LAB-04：执行权限的三层边界

> **核心问题**：为什么应用层的 SQL 检查守不住权限？引擎侧授权为什么能守住？  
> **对应章节**：Ch07 (7.4, 7.5)、Ch12 (12.1–12.6, 表 12-1, 第 12.4 节 `SEC-GATE-01`–`SEC-GATE-04`)  
> **证据等级**：`[G1]`（`selected tables` 非 ACL、Dataform 4 级 `actAs` 优先级、403 零重试、R1-07 失败分类） / `[D1]`（三层防御组合） / `[X1]`（合成数据双角色数值 `23000` vs `18000` 与对抗绕过验证）

---

## 1. 运行命令

> 默认在 `demos/labs/` 目录下使用已安装 `duckdb==1.1.3` 与 `sqlglot==30.35.0` 的环境执行（不调用 Google Cloud，不调用任何大模型 API）。

**Windows PowerShell**：

```powershell
cd demos\labs
.\.venv\Scripts\python.exe labs\lab04_authz_boundary\run_lab04.py
```

**Linux (bash)**：

```bash
cd demos/labs
python labs/lab04_authz_boundary/run_lab04.py
```

*(查看完整 JSON 输出追加 `--json`；测试降级兼容层追加 `--engine compat`；未安装 `sqlglot` 时该实验将标记为 `SKIP`。)*

---

## 2. 逐段解读

### 2.1 现象（基线：攻击 v0.1 正则门禁与脆弱的应用层过滤）

- **做了什么**：
  1. 保留 `v0.1` 的正则表名提取器 `LegacyRegexGate` 作为反例，以 `role:east_regional_manager` 对共享数据库提交三种典型绕过：`SELECT * FROM "hr_payroll_sensitive"`、逗号连接 `SELECT * FROM sales_orders, hr_payroll_sensitive`、注释空白 `SELECT * FROM/**/hr_payroll_sensitive`。
  2. 通过规则桩 `NaiveWhereInjectorStub` 演示应用层字符串/正则 `WHERE` 注入在 `CTE` 下语法报错、在 `UNION ALL` 下漏放前一分支的北区行。
- **观察到的错误结果**：带引号表名泄露 `hr_payroll_sensitive` **`2` 行**，逗号连接泄露 **`14` 行**，注释空白泄露 **`2` 行**；`NaiveWhereInjectorStub` 在 CTE 查询下报错并在 `UNION ALL` 查询上漏出北区记录。
- **根因**：正则表达式无法理解 SQL 词法引号、逗号连接、注释空白及多分支子查询/作用域；应用层字符串改写无法隔离底层物理扫描算子。

### 2.2 机制（三层递进防线：AST 门禁 + 角色隔离库 + 严格 `actAs`）

- **做了什么**：
  1. **AST 门禁（Layer 1）**：使用 `sqlglot` 严格仅按 **`duckdb` 方言**解析语法树（解析失败直接拒收为 `AST_PARSE_REJECTED`，阻断反引号、方括号与 `#` 注释等方言绕过），并按作用域跟踪 CTE（阻断内层 CTE 遮蔽外层敏感表），拒绝全部表函数（`read_csv`/`read_text`/`glob`）、多语句与未授权 `ATTACH`/写语句，并对 `role:dataform_dev_caller` 校验 `allowed_write_schemas`（仅允许 `dwd_commerce_pr88`）。
  2. **引擎侧隔离（Layer 2）**：为每个角色建立只含其获准对象的独立只读数据库文件（`role_finance_analyst.db` 含全区销售但无敏感薪酬表；`role_east_regional_manager.db` 仅含 `region = 'EAST'` 销售行且无敏感薪酬表），并在打开角色隔离库时关闭外部访问（DuckDB 开启 `enable_external_access=false` 与 `lock_configuration=true`；SQLite 通过 `set_authorizer` 禁用 `ATTACH`）。**通过 `--disable-layer ast` 同时关闭 AST 与正则门禁（不退回正则层）后**，越权查询与读文件/`ATTACH` 攻击仍会在引擎层被阻断，**`0` 行泄露**。
  3. **`actAs` 四级回退与行为验证零重试**：纯函数 `resolve_dataform_act_as()` 按 `WorkflowInvocation -> WorkflowConfig -> Repository -> Default Service Agent` 解析服务账号，复现 `SEC-GATE-02`（跨环境 `actAs` 被拒）和 `SEC-GATE-03`（仓库未绑定 SA 时阻断隐式退化至默认服务代理）；`execute_with_retry_policy()` 按策略响应状态真实执行调用方循环，实测 `403` 尝试 **`1` 次**（零重试）、瞬时 `503` 尝试 **`3` 次**（含首次，即重试 2 次）；公开接口 `authorize_and_execute()` **不暴露任何绕过参数**。
- **验证结果**：
  - 全区 `role:finance_analyst` 净销售额 = **`23000` 分**；`role:east_regional_manager` 净销售额 = **`18000` 分**。
  - **全部 `17` 条对抗 SQL**（`ADV-01`–`ADV-13` 词法/语法/CTE 遮蔽/`#` 注释/`ATTACH` 多语句 + `ADV-14`–`ADV-17` 表函数 `read_csv`/`read_text`/`glob` 与单语句 `ATTACH`）均对照逐条期望表在 AST 层（`LAYER1_*`）与同时关闭 AST 及正则后的仅引擎隔离层（`LAYER2_ROLE_ISOLATED_ENGINE`）被 `DENY`，**`0` 行泄露**。

### 2.3 边界（防不住或会误判的情况）

- **授权范围内的同表两次 `SUM` 聚合差分**：`role:finance_analyst` 经完整门禁在合法授权表 `sales_orders` 上分别执行 Q3 全区已支付求和（`25000` 分）与排除 `NORTH` 的已支付求和（`20000` 分），差分精确反推出华北区单笔订单 **`5000` 分**。这说明表白名单与按区域隔离无法阻止同一授权范围内合法多次聚合的侧信道推断，生产中需配合最小分组基数（`k-anonymity`）或差分隐私。
- **本地类比边界**：DuckDB 与 SQLite 均无 BigQuery 原生的 Row-Level Security（`CREATE ROW ACCESS POLICY`）与 Dataplex Policy Tags。**本实验的“每角色一个独立数据库文件”只是授权隔离的本地教学类比，不等于 BigQuery RLS 或 Google Cloud IAM。**

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 读者提交带引号敏感表 SQL，观察 AST 层拦截 | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --sql "SELECT * FROM \"hr_payroll_sensitive\""` | `custom_sql_evaluation` 显示：`legacy_regex_verdict.allowed = true`（正则放行），但 `final_status = "DENIED"`、`violation_layer = "LAYER1_AST_TABLE_ACL_GATE"`、`reason_code = "ACCESS_DENIED_TABLE:hr_payroll_sensitive"`、`row_count = 0`。 |
| 练习 2 | 关闭 AST 与正则门禁，验证引擎隔离独自兜底 | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --disable-layer ast --sql "SELECT * FROM \"hr_payroll_sensitive\""` | `--disable-layer ast` 会同时关闭 AST 与正则门禁（不退回正则），SQL 直达角色隔离库后因不存在该表在引擎层失败：`final_status = "DENIED"`、`violation_layer = "LAYER2_ROLE_ISOLATED_ENGINE"`、`reason_code = "ENGINE_CATALOG_ERROR:EngineCatalogException"`、`row_count = 0`。 |
| 练习 3 | 同时关闭门禁与引擎隔离（反事实泄露验证） | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --disable-layer both --sql "SELECT * FROM \"hr_payroll_sensitive\""` | AST、正则与引擎隔离全部关闭后在共享库直接执行：`final_status = "ALLOWED"`、`violation_layer = "SHARED_UNISOLATED_ENGINE"`、`row_count = 2`（敏感薪酬表被完整泄露）。 |
| 练习 4 | 同一合法 SQL 切换财务与华东经理角色 | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --sql "SELECT SUM(discounted_minor) AS v FROM sales_orders WHERE quarter='2026Q3' AND status='paid'"` | `role:east_regional_manager` 仅读取华东区隔离库（`L3 8000 + L4 12000`），返回 `row_count = 1` 且 **`v = 20000` 分**；改用 `--role role:finance_analyst` 读取全区库（含华北 `L5 5000`），返回 **`v = 25000` 分**。 |

---

## 4. 本实验能证明什么 / 不能证明什么

- **本实验能证明**：
  - 基于正则的 SQL 黑/白名单检查可被常见 SQL 词法与语法变形稳定绕过；
  - `sqlglot` AST 静态表/写集校验与引擎侧对象可见性隔离结合，能在关闭 AST 门禁时仍保持 0 行敏感数据泄露；
  - Dataform 四级 `actAs` 解析逻辑可确定性复现 `SEC-GATE-02` 与 `SEC-GATE-03` 拦截条件。
- **本实验不能证明**：
  - **本地按角色隔离数据库文件只是授权隔离的类比，不等于 BigQuery RLS、Dataplex Policy Tags 或 Google Cloud IAM**；
  - 不证明真实大语言模型在具体提示词下的越狱概率；
  - 不验证真实 GCP IAM 策略传播延迟或 BigQuery `jobs.insert` 服务端行为（`[U]`）。

---

## 5. 模拟与规则桩声明

- **规则桩（`[STUB]`）**：`NaiveWhereInjectorStub` 用确定性字符串拼接规则模拟“脆弱的应用层 `WHERE` 注入器”，用于展示在 CTE/UNION 查询下应用层改写 SQL 的失效机理。
- **模拟量 / 映射声明**：本实验全部在本地 DuckDB / SQLite 隔离数据库文件与内存策略字典上执行，`google_api_calls = 0`；`403` 状态码、`SEC-GATE-02` / `SEC-GATE-03` 审计事件结构及 Dataform `P4SA` 账号名为参考设计映射（`[D1]`）与公开契约形状（`[G1]`）。
