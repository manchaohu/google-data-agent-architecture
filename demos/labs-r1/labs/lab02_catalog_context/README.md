# LAB-02｜目录知识与动态上下文（Catalog Knowledge & Dynamic Context）

## 1. 业务问题与系统冲突

当企业将大语言模型连接到数据仓库执行“计算 2026 年 Q3 净销售额”时，上下文供给面临双向工程困境：
- **裸物理 Schema 推理失效**：物理 DDL 仅包含列名与数据类型（如 `gross_minor INT64`、`discounted_minor INT64`、`status STRING`），既不包含“仅 `status = 'paid'` 计入有效订单”的业务谓词，也不包含“关联 `sales_refunds` 前必须按 `line_id` 在 CTE 中预聚合以消除 1:N 扇出”的基数契约。
- **全量静态注入的软预算截断与权限盲区**：若开启 `all_schema_fields = true` 把宽表数十个无关扩展列全部塞入 `lookupContext`，有限的软字符预算（`context_budget`）会将位于尾部的关键关联基数说明截断丢弃；或者当调用方缺少 `sales.refunds` 表权限被目录静默裁剪时，模型仅查主表凑出伪净额。

## 2. 对应书稿章节与小节

- **第 3 章 3.2、3.4.3、3.5、3.6.2、3.7.1 节**：Knowledge Catalog 的 `Entry` / `Aspect` / `EntryLink` 元模型、`EntryLink` 单系统 Aspect 限制與 `usage-contract` 表级挂载方案、领域覆盖容器 `Context set`（`finance-cs`）及不可变发布清单 `release_id = "finance-ctx-20261108-r2"`［G1］［D1］。
- **第 4 章 4.1、4.3、4.4.2、4.5、4.7 节**：`lookupContext` REST v1 单次最多 10 个资源的硬上限、`context_budget` 软字符预算性质、跨平面权限边界，以及应用侧完备性门禁拦截 C1–C5 上下文供给异常［G1］［X1］［D1］［U］。

## 3. 可验证的架构命题

> **架构命题（LAB-02）**：针对同一“2026Q3 净销售额”问题，裸物理 Schema 因缺失状态过滤、折扣口径与 1:N 预聚合约束会将结果虚增至 `40000` 分（400.00 元）；而挂载了指标公式、已审定连接键 `line_id` 预聚合规则与版本引用 `finance-ctx-20261108-r2` 的最小受控上下文可精确算出 `23000` 分（230.00 元），并在软预算截断、权限裁剪、缺失必需连接契约或超出 10 资源上限时确定性停下或转入澄清，完整记录缺失原因与上下文版本。

## 4. 运行命令

在 `experiments/` 根目录下执行：

```bash
# 运行 LAB-02 完整实验
python3 labs/lab02_catalog_context/run_lab02.py

# 仅运行 LAB-02 自动化单元测试断言
python3 -m unittest tests/test_all_labs.py -k TestLab02CatalogContext -v
```

## 5. 前后输出对照与预期错误

| 场景名称 | 上下文模式与参数 | 门禁状态 (`status`) | 任务状态机路由 (`stage`) | 记录的上下文版本 (`context_version`) | 计算结果 / 缺失原因记录 (`missing_reasons`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. 基线：裸 Schema** | 仅物理列名，无指标定义与连接基数约束 | 未拦截（直通执行） | `COMPLETED`（静默算错） | `unversioned_raw_ddl` | 算得 **`40000` 分（400.00 元）**：混入已取消订单 L6（+4000）、漏扣 L3 折扣（+1000）、L4 一对多关联本金重复累加（+12000） |
| **2. 受控最小上下文** | `finance-cs`, `all_schema_fields=False`, `budget=4000` | **`READY_GOVERNED_CONTEXT`** | **`READY`** | **`finance-ctx-20261108-r2`** | 算得 **`23000` 分（230.00 元）**，序列化长度 961 字符 <= 4000 预算 |
| **3a. 边界：软预算截断** | `all_schema_fields=True`, `budget=400` | **`STOPPED_BUDGET_TRUNCATED`** | **`WAITING_CLARIFICATION`** | `finance-ctx-20261108-r2` | `SOFT_BUDGET_TRUNCATED_CRITICAL_JOIN_ANCHOR:budget=400<required=4211 (all_schema_fields=True)` |
| **3b. 边界：权限裁剪** | 调用方缺失 `sales.refunds` 读取权限 | **`STOPPED_PERMISSION_PRUNED`** | **`REJECTED_POLICY`** | `finance-ctx-20261108-r2` | `PERMISSION_PRUNED:sales_refunds(requires bigquery.tables.getData:sales.refunds)` |
| **3c. 边界：缺少必需连接** | `include_join_links=False` | **`STOPPED_MISSING_JOIN_CONTRACT`** | **`WAITING_CLARIFICATION`** | `finance-ctx-20261108-r2` | `MISSING_REQUIRED_JOIN_LINK:link_orders_refunds(1:N pre-aggregation rule absent)` |
| **3d. 边界：超 10 资源上限** | 请求 11 个资源（> `lookupContext` 10 上限） | **`REJECTED_LOOKUP_LIMIT`** | **`WAITING_CLARIFICATION`** | `finance-ctx-20261108-r2` | `LOOKUP_CONTEXT_MAX_RESOURCES_EXCEEDED:11>10 [G1]` |

## 6. 结果解释与适用边界

1. **为什么 `all_schema_fields=False` 是生产必选项**：开启全字段返回后，45 个宽表扩展列将上下文膨胀至 `4211` 字符，在 `400` 字符软预算下直接把位于尾部的 `approved_join_link` 与 `PRE_AGGREGATE_REQUIRED` 契约截断［G1］［D1］。应用侧完备性门禁在提交模型前检查必选锚点，发现截断立即停止并报错，防止残缺上下文退化为裸 Schema 盲猜。
2. **为什么权限裁剪必须熔断而非降级算主表**：当用户无权读取 `sales_refunds` 时，若任由系统仅对可见的 `sales_orders` 求和，将静默输出未扣退款的 `25000` 分（250.00 元）伪净额。完备性门禁对比 `finance-cs` 的 `required_tables` 清单，发现缺失 `sales_refunds` 立即触发 `STOPPED_PERMISSION_PRUNED`［D1］。
3. **适用边界与证据标注**：`lookupContext` 单次 10 资源硬上限与 `context_budget` 软字符预算属于官方公开契约 `［G1］`；完备性门禁与 `release_id` 清单属于作者参考架构 `［D1］`；云端托管对话服务内部如何对目录返回的文本片段做相关性重排属于未公开机制 `［U］`。

## 7. 可录屏演示步骤（约 90 秒）

1. **步骤 1（对比裸 Schema 与受控最小上下文，30 秒）**：运行 `python3 labs/lab02_catalog_context/run_lab02.py`，对比 `"baseline_bare_schema"`（`40000` 分 / 无版本）与 `"governed_minimal_context"`（`23000` 分 / 版本 `finance-ctx-20261108-r2` / 关联键 `["line_id"]`）。
2. **步骤 2（演示软预算截断与缺少连接契约拦截，30 秒）**：指向 `"budget_insufficient_truncation"` 与 `"missing_required_join_link"`，展示当宽表字段挤占预算（`4211 > 400`）或缺失 `link_orders_refunds` 时，门禁如何精准停在 `WAITING_CLARIFICATION` 并输出缺失原因。
3. **步骤 3（演示权限裁剪熔断与 10 资源硬上限，30 秒）**：指向 `"permission_pruned_refunds"` 与 `"exceeded_10_resources_limit"`，说明为何缺失 `sales.refunds` 权限时必须阻断执行（`REJECTED_POLICY`）而绝不能偷算单表金额。
