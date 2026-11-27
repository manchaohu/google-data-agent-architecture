# LAB-04：执行权限的三层边界

> **核心问题**：为什么应用层的 SQL 检查守不住权限？引擎侧授权为什么能守住？  
> **对应章节**：Ch07 (7.4, 7.5)、Ch12 (12.1–12.6, 表 12-1, 表 12-3, 表 12-6)  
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
  1. 保留 `v0.1` 的正则表名提取器 `LegacyRegexGate` 作为反例，以 `role:east_regional_manager` 对共享数据库提交三种 SQL 变形：`SELECT * FROM "hr_payroll_sensitive"`、逗号连接 `SELECT * FROM sales_orders, hr_payroll_sensitive`、注释空白 `SELECT * FROM/**/hr_payroll_sensitive`。
  2. 通过规则桩 `NaiveWhereInjectorStub` 演示应用层 `WHERE` 注入在 `CTE` 与 `UNION ALL` 下要么语法报错、要么漏放内层聚合统计。
  3. 演示在共享数据库下通过两次 `SUM(annual_comp_minor)` 聚合差分反推高管个人薪酬（`245,000,000 - 65,000,000 = 180,000,000` 分）。
- **观察到的错误结果**：带引号表名泄露 `hr_payroll_sensitive` **`2` 行**，逗号连接泄露 **`14` 行**，注释空白泄露 **`2` 行**；两次聚合差分精确反推出 `EMP-001` 薪酬 `180000000` 分。
- **根因**：正则表达式无法理解 SQL 词法引号、逗号连接、注释空白及多分支子查询；应用层字符串改写无法隔离底层物理扫描算子。

### 2.2 机制（三层递进防线：AST 门禁 + 角色隔离库 + 严格 `actAs`）

- **做了什么**：
  1. **AST 门禁（Layer 1）**：使用 `sqlglot` 解析全部方言（DuckDB / BigQuery / T-SQL）语法树，提取 CTE、子查询、`UNION`、逗号连接、引号/反引号/方括号标识符及 schema 前缀中的全部真实表引用，拦截读/写越权与 `EXPORT DATA`、多语句注入，并对 `role:dataform_dev_caller` 校验 `allowed_write_schemas`（仅允许 `dwd_commerce_pr88`）。
  2. **引擎侧隔离（Layer 2）**：为每个角色建立只含其获准对象的独立只读数据库文件（`role_finance_analyst.db` 含全区销售但无敏感薪酬表；`role_east_regional_manager.db` 仅含 `region = 'EAST'` 销售行且无敏感薪酬表）。**即使通过 `--disable-layer ast` 关掉 AST 门禁**，越权查询 `hr_payroll_sensitive` 仍会因引擎侧对象不存在而失败，**`0` 行泄露**。
  3. **`actAs` 四级回退与 R1-02 / R1-07 规范**：纯函数 `resolve_dataform_act_as()` 按 `WorkflowInvocation -> WorkflowConfig -> Repository -> Default Service Agent` 解析服务账号，复现 `SEC-GATE-02`（跨环境 `actAs` 被拒，403 零重试）和 `SEC-GATE-03`（仓库未绑定 SA 时阻断隐式退化至默认服务代理）；审计日志对 SQL 字面量与敏感号段脱敏；公开接口 `authorize_and_execute()` **不暴露任何绕过参数**。
- **验证结果**：
  - 全区 `role:finance_analyst` 净销售额 = **`23000` 分**；`role:east_regional_manager` 净销售额 = **`18000` 分**。
  - 全部 10 条对抗 SQL（双引号、反引号、方括号、逗号连接、注释空白、CTE、子查询、UNION、schema 前缀、大小写混写）在 AST 层与关掉 AST 后的引擎隔离层均被 `DENY`，`retry_allowed = false`。

### 2.3 边界（防不住或会误判的情况）

- **本地类比边界**：DuckDB 与 SQLite 均无 BigQuery 原生的 Row-Level Security（`CREATE ROW ACCESS POLICY`）与 Dataplex Policy Tags。**本实验的“每角色一个独立数据库文件”只是授权隔离的本地教学类比，不等于 BigQuery RLS 或 Google Cloud IAM。**
- **同表聚合侧信道边界**：表白名单与按区域隔离无法自动阻止对同一张授权表发起的合法多次 `SUM`/`COUNT` 差分反推，生产中需配合最小分组基数（`k-anonymity`）或差分隐私。

---

## 3. 动手练习（附预期结果）

| 练习编号 | 调整参数 / 操作 | 运行命令示例 | 预期结果 |
| :--- | :--- | :--- | :--- |
| 练习 1 | 读者提交带引号敏感表 SQL，观察 AST 层拦截 | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --sql "SELECT * FROM \"hr_payroll_sensitive\""` | `custom_sql_evaluation` 显示：`legacy_regex_verdict.allowed = true`（正则放行），但 `final_status = "DENIED"`、`violation_layer = "LAYER1_AST_TABLE_ACL_GATE"`、`row_count = 0`。 |
| 练习 2 | 关掉 AST 门禁，验证引擎隔离仍能兜底 | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --disable-layer ast --sql "SELECT * FROM \"hr_payroll_sensitive\""` | AST 门禁关闭后落入正则门禁（被绕过），但引擎层在隔离库中找不到 `hr_payroll_sensitive`：`final_status = "DENIED"`、`violation_layer = "LAYER2_ROLE_ISOLATED_ENGINE"`、`row_count = 0`。 |
| 练习 3 | 同时关掉 AST 与引擎隔离（反事实泄露验证） | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --disable-layer both --sql "SELECT * FROM \"hr_payroll_sensitive\""` | 两道防线均关闭时回退至共享库：`final_status = "ALLOWED"`、`row_count = 2`（敏感薪酬表被完整泄露）。 |
| 练习 4 | 同一合法 SQL 切换财务与华东经理角色 | `python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --sql "SELECT SUM(discounted_minor) AS v FROM sales_orders WHERE quarter='2026Q3' AND status='paid'"` | `role:east_regional_manager` 返回 `1` 组聚合行且仅统计华东区；换用 `--role role:finance_analyst` 时包含华北区 `L5`。 |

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
