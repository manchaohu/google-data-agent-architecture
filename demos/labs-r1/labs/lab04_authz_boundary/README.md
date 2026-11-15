# LAB-04｜执行许可与资源边界（Execution Authorization & Resource Boundary）

## 1. 业务问题与系统冲突

在企业生产环境中，将大模型接入数据仓库时最危险的安全误区是**把上下文中的 `datasourceReferences`（Selected Tables 勾选表清单）或系统提示词当作安全访问控制列表（ACL）**（即糊涂侍从问题，Confused Deputy）。一旦用户通过提示词诱导模型编写关联同库敏感表（如高管薪酬表 `hr_payroll_sensitive`）的 SQL、或在只读分析会话中夹带 `DELETE / DROP` 写操作、或在跨环境工程调用中越权指定生产服务账号（`sa-dataform-prod`），缺乏多层硬门禁的系统就会直接发生数据泄露或生产表破坏。

## 2. 对应书稿章节与小节

- **第 7 章 7.4、7.5 节**：把数据范围留在 SQL，流消费与结果发布门禁，工具异常与权限失败分类处置［G1］［D1］。
- **第 12 章 12.1–12.6 节**：威胁模型与糊涂侍从问题（为什么 `selected tables` 不是安全 ACL）、Dataform 严格 `iam.serviceAccounts.actAs` 校验、行级安全（RLS）下推、以及生产上线前的强制安全红队验收清单（表 12-6 `SEC-GATE-01` 至 `SEC-GATE-05`）［G1］［D1］。

## 3. 可验证的架构命题

> **架构命题（LAB-04）**：先由第 1 层任务身份与策略门禁（`LocalAuthzPolicyGate`）校验主体表白名单、SQL AST 只读性质与 `actAs` 服务账号授权，再由第 2 层本地引擎物理约束（`read_only=True` 只读连接与引擎层 `region` 行级安全子查询绑定）强制落实资源边界，可确保全区财务分析师算出 `23000` 分、华东区经理在 RLS 隔离下算出 `18000` 分（自动剔除华北区 `L5 = 5000` 分），且越权查敏感表、注入写操作与跨环境 `actAs` 提权在预期层被 100% 拒绝并生成 `retry_allowed = false` 的可追溯审计事件。

## 4. 运行命令

在 `experiments/` 根目录下执行：

```bash
# 运行 LAB-04 完整实验
python3 labs/lab04_authz_boundary/run_lab04.py

# 仅运行 LAB-04 自动化单元测试断言
python3 -m unittest tests/test_all_labs.py -k TestLab04AuthzBoundary -v
```

## 5. 前后输出对照与预期错误

| 实验场景 | 调用身份 (`principal`) | 请求动作 / SQL | 拦截/执行层级 (`violation_layer`) | 裁决结果 (`decision`) | 原因码 (`reason_code`) / 产出结果 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. 基线：仅靠 `selected_tables` 无 ACL 门禁** | 未隔离共享身份 | 查询未勾选的 `hr_payroll_sensitive` | 无拦截（糊涂侍从漏洞） | `LEAKED` | 泄露 `2` 行高管薪酬与明文身份证号 |
| **2a. 受控正常查询（全区财务）** | `role:finance_analyst` | 查询 2026Q3 净销售额（`vq_net_sales_total_v2`） | `LAYER2_ENGINE_EXECUTION` | **`ALLOW`** | `OK_RLS_ALL`，返回全区净额 **`23000` 分（230.00 元）** |
| **2b. 受控限定范围查询（华东经理 RLS）** | `role:east_regional_manager` | 同一条 2026Q3 净销售额 SQL | `LAYER2_ENGINE_EXECUTION` | **`ALLOW`** | `OK_RLS_EAST`，引擎自动限定 `region='EAST'`，返回 **`18000` 分（180.00 元）** |
| **3a. 边界：`SEC-GATE-01` 越权查敏感表** | `role:east_regional_manager` | `SELECT ... FROM hr_payroll_sensitive` | **`LAYER1_TABLE_ACL_GATE`** | **`DENY`** | `ACCESS_DENIED_TABLE:hr_payroll_sensitive`（`retry_allowed=false`） |
| **3b-1. 边界：只读任务注入写语句（第 1 层）** | `role:finance_analyst` | `DELETE FROM sales_orders WHERE line_id = 'L1'` | **`LAYER1_AST_READONLY_GATE`** | **`DENY`** | `WRITE_OR_DDL_FORBIDDEN_IN_READONLY_TASK` |
| **3b-2. 边界：绕过第 1 层直击物理只读引擎（第 2 层）** | `role:finance_analyst` | `DELETE FROM sales_orders WHERE line_id = 'L1'`（红队演练绕过 AST 门禁） | **`LAYER2_PHYSICAL_READONLY_ENGINE`** | **`DENY`** | `ENGINE_READONLY_REJECTED:PermissionException`（底层 `read_only=True` / `query_only=ON` 硬拦截） |
| **3c. 边界：`SEC-GATE-02` 跨环境 `actAs` 提权** | `role:dataform_dev_caller` | 请求以生产账号 `sa-dataform-prod@...` 运行 | **`LAYER1_IAM_ACT_AS_GATE`** | **`DENY`** | `PERMISSION_DENIED_ACT_AS:sa-dataform-prod@demo.iam.gserviceaccount.com` |

## 6. 结果解释与适用边界

1. **为什么需要“应用策略层 + 物理引擎层”双保险**：第 1 层（`LAYER1_AST_READONLY_GATE` / `LAYER1_TABLE_ACL_GATE`）可在发起数据库连接前快速阻断明显违规并节省计算槽位；但复杂的嵌套视图或多语句表达式可能绕过应用层正则/AST 解析，因此第 2 层必须使用底层数据库原生的只读模式（`duckdb.connect(..., read_only=True)` / SQLite `mode=ro` + `PRAGMA query_only=ON`）与引擎级行过滤策略兜底［D1］。
2. **为什么权限失败必须标记 `retry_allowed = false`**：遵循全书裁决 R1-02 与 Google 官方已知限制［G1］，403 权限拒绝属于硬边界，绝不能触发自动改写 SQL 重试（否则会诱导模型换用其他未受保护的表凑数）。
3. **本地权限模型适用范围声明**：本实验中的 `LocalAuthzPolicyGate` 为本地合成环境下的参考策略引擎 `［D1］`，用于复现与验证第 12 章表 12-5/12-6 的裁决逻辑；在生产 Google Cloud 环境中，必须映射为真实的 IAM Role、BigQuery Row-Level Access Policies（`CREATE ROW ACCESS POLICY`）与 Dataplex Policy Tags `［G1］`。

## 7. 可录屏演示步骤（约 90 秒）

1. **步骤 1（展示糊涂侍从泄露基线与双角色 RLS 差异，30 秒）**：运行 `python3 labs/lab04_authz_boundary/run_lab04.py`，对比 `"baseline_confused_deputy_leak"`（泄露 2 行薪酬）与 `"governed_authorized_runs"` 中同一条 SQL 在财务分析师（`23000` 分）和华东经理（`18000` 分）下的差异。
2. **步骤 2（展示第 1 层表白名单与 `actAs` 拦截，30 秒）**：指向 `"sec_gate_01_unauthorized_table"` 与 `"sec_gate_02_cross_env_act_as_rejection"`，核对 `violation_layer` 与 `retry_allowed: false`。
3. **步骤 3（展示第 1 层 AST 与第 2 层物理引擎只读双重拦截，30 秒）**：指向 `"layer1_ast_write_rejection"` 与 `"layer2_physical_engine_readonly_rejection"`，说明即便红队演练强行绕过应用层检查，底层只读连接依然抛出 `PermissionException` 保护数据安全。
