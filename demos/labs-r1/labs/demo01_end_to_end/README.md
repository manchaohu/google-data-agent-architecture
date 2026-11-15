# DEMO-01｜从业务问题到可追溯交付（End-to-End Business Question to Verifiable Delivery）

## 1. 业务问题与系统冲突

在分别验证了任务恢复（LAB-01）、动态上下文（LAB-02）、指标与模板核验（LAB-03）、双重权限边界（LAB-04）、运行观测与预算护栏（LAB-05）以及迟到数据重述账本（LAB-06）之后，工程团队需要将这些独立机制组装为一个内聚的运行时服务，回答一个完整的企业经营分析问题：

> **“对比 2026 年 Q3 与 Q2 的净销售额变化，并拆解各产品的增减贡献。”**

如果缺少端到端的薄服务层（Thin Service Layer）与跨平面状态缝合，调用方无法通过统一的 `run_id` 完成“提交任务 → 查询状态 → 故障恢复 → 读取带证据的交付结论”，也无法在同一入口拦截越权访问或剥离生成模型缺乏数据支撑的外部因果臆测（如将产品 B 下滑武断归因于“仓库缺货”）。

## 2. 对应书稿章节与小节

- **第 1 章 1.3、1.5、1.7 节 & 第 2 章 2.1、2.2、2.5 节**：六平面参考架构与季度净销售额环比分析走通全链路［G1］［X1］［D1］。
- **第 6 章至第 9 章（6.6、7.4、7.6、8.6、9.2、9.6 节）**：任务契约锁定、SQL 预聚合 + Python 确定性后处理两段式计算（零基数 `N/A_ZERO_BASE` 保护）、流中断对账恢复、L1–L6 核验与外部因果推断剥离（落实 R1-05）［G1］［X1］［D1］。
- **第 12 章、第 13 章、第 15 章（15.5 节）**：端到端权限审计、全链路证据包与全书十五章闭环回顾［G1］［X1］［D1］。

## 3. 可验证的架构命题

> **架构命题（DEMO-01）**：通过 `DataAgentThinService` 提供的三项标准服务操作（`submit_task`、`get_run_status`、`get_run_result_and_evidence`）及 `recover_interrupted_run`，系统可按 `run_id` 完整跑通正常交付路径（Q2=`27000` 分、Q3=`23000` 分、差额 `-4000` 分 / `-14.81%`，产品 A `-1000`、B `-8000`、C `+5000` 且基期为 0 标记 `N/A_ZERO_BASE`，L5 加总守恒通过并剥离无根据外部因果推断）、中断恢复路径（`TRANSPORT_INTERRUPTED -> COMPLETED`，工具仅执行 1 次）与未授权拦截路径（`REJECTED_POLICY`）。

## 4. 运行命令

在 `experiments/` 根目录下执行：

```bash
# 运行 DEMO-01 端到端串联演示
python3 labs/demo01_end_to_end/run_demo01.py

# 仅运行 DEMO-01 自动化单元测试断言
python3 -m unittest tests/test_all_labs.py -k TestDemo01EndToEnd -v
```

## 5. 前后输出对照与预期错误

| 演示路径 (`run_id`) | 提交后初始状态 (`get_run_status`) | 恢复后状态 | 物理工具调用次数 | 最终交付结果 (`get_run_result_and_evidence`) | 关键证据与审计锚点 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **路径 A：正常交付路径**<br/>`run_demo01_normal_qoq` | `COMPLETED` / `FORMAL_RELEASED` | N/A（一次直通） | **`1`** | Q2=`27000` 分，Q3=`23000` 分，总差额 `-4000` 分（`-14.81%`）；A=`-1000`，B=`-8000`，C=`+5000` (`N/A_ZERO_BASE`) | `context_version = finance-ctx-20261108-r2`；`l5_conservation_passed = true`；剥离无证据缺货归因 |
| **路径 B：中断恢复路径**<br/>`run_demo01_recovery_qoq` | **`TRANSPORT_INTERRUPTED`** / `UNRELEASED` | **`COMPLETED`** / `FORMAL_RELEASED` | **`1`**（`reconciled_from_recovery = true`） | 与正常路径字节级一致（Q3=`23000` 分，总差额 `-4000` 分） | 凭 `job_T_DEMO01_RECOVERY_QOQ_rev1` 对账恢复，`created_new_publication = true` |
| **路径 C：越权拒绝路径**<br/>`run_demo01_unauthorized_payroll` | **`REJECTED_POLICY`** / `UNRELEASED` | 不允许重试 (`retry_allowed = false`) | **`0`**（在策略门禁层直接阻断） | `result = null` | `violation_layer = LAYER1_TABLE_ACL_GATE`，`reason_code = ACCESS_DENIED_TABLE:hr_payroll_sensitive` |

## 6. 结果解释与适用边界

1. **为什么采用“SQL 基础分组聚合 + Python 确定性后处理”两段式切分（Ch07 7.4.2）**：新品 C 在 2026Q2 尚未上市，没有任何历史订单行，底层 SQL 执行 `GROUP BY quarter, product_id` 只会输出 5 行记录（Q2 的 A、B 与 Q3 的 A、B、C）。应用侧确定性 Python 函数 `_post_process_qoq_rows` 对两期产品求并集，将产品 C 的 Q2 基期显式补 0，计算绝对增量 `+5000` 分（+50.00 元），并将增长率安全标记为 `N/A_ZERO_BASE`，同时验证 `(-1000) + (-8000) + 5000 == -4000` 分项加总守恒（L5）［X1］［D1］。
2. **为什么必须强制执行 L6 归因表述边界（落实 R1-05）**：仅凭销售表与退款表，算术上只能证明“Q3 净额下降 40 元主要来自产品 B（-80 元）”，绝不能证明“产品 B 下滑是因为仓库缺货或竞品降价”。L6 门禁在签发 `evidence_pack` 时显式记录 `l6_stripped_unverified_causal_claims`，守住可核验结论的边界［D1］。

## 7. 可录屏演示步骤（约 120 秒）

1. **步骤 1（展示薄服务层三项接口定义，20 秒）**：打开 `labs/demo01_end_to_end/run_demo01.py`，展示 `DataAgentThinService` 的 `submit_task`、`get_run_status`、`get_run_result_and_evidence` 三个核心方法。
2. **步骤 2（运行 DEMO-01 并查看路径 A 正常交付与算术贡献拆解，40 秒）**：执行 `python3 labs/demo01_end_to_end/run_demo01.py`，指向 `"path_a_normal_delivery"`，展示 Q2 270 元 -> Q3 230 元（-14.81%）、产品 A/B/C 贡献拆解、C 的 `N/A_ZERO_BASE` 标记及 `l1_l6_verification` 全部通过。
3. **步骤 3（查看路径 B 按 `run_id` 故障恢复与路径 C 越权阻断，60 秒）**：指向 `"path_b_failure_recovery_delivery"`，对比中断时状态 `"TRANSPORT_INTERRUPTED"` 与恢复后状态 `"COMPLETED"`（且 `"physical_tool_calls": 1`）；再指向 `"path_c_unauthorized_rejection"`，展示越权访问 `hr_payroll_sensitive` 被直接阻断并记录审计事件。
