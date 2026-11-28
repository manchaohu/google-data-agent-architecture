# 配套实验学习路径指南

> 依据 `demos/LAB_PLAN.md` 附录 B 编排。所有实验均在 `demos/labs/` 下本地离线运行；实验金额输出单位均为**分**（与 `benchmarks.py` 一致）。

---

## 路径一：普通开发工程师

> 重点：任务契约、结果完整性、断流恢复、权限边界与端到端闭环。  
> 顺序：`LAB-08` → `LAB-03` → `LAB-09` → `LAB-01` → `LAB-04` → `DEMO-01`

### 1. LAB-08：任务契约与澄清路由

- **实验入口**：[LAB-08 README](../labs/lab08_task_contract_clarification_routing/README.md)
- **运行命令**：
  ```powershell
  python labs\lab08_task_contract_clarification_routing\run_lab08.py --question "2026Q3 销售额" --json
  python labs\lab08_task_contract_clarification_routing\run_lab08.py --history-window 2 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `mechanism.interactive_cli_run.routing_result`：`state = "WAITING_CLARIFICATION"`、`compute_calls = 0`、`amount_minor = null`（对比加 `--org-default net_sales_v2` 后得 `23000`）。
  - `history_window_result`：基线窗口截断漏掉 `is_test_account = FALSE` 得 `38000`，契约守住 `23000`。
- **思考问题**：为什么多轮聊天历史窗口被截断后不能替代结构化 `TaskContract`？

### 2. LAB-03：指标口径、Verified Queries 与缓存隔离

- **实验入口**：[LAB-03 README](../labs/lab03_metrics_verified_queries/README.md)
- **运行命令**：
  ```powershell
  python labs\lab03_metrics_verified_queries\run_lab03.py --end-date 2026-09-30 --json
  python labs\lab03_metrics_verified_queries\run_lab03.py --principal role:east_regional_manager --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 基线 1:N 直接 `LEFT JOIN` 得到 `35000`（第 3 章极简反例为 `20000` 对 `10000`）；二元组缓存 `Hash(sql, params)` 在 `v2` 上线后仍命中旧缓存 `25000`。
  - `interactive_cli_run`：`--end-date 2026-09-30` 漏算 `L4` 得 `13000`；切换华东经理主体后五元组缓存键隔离返回 `18000`（全区财务为 `23000`）。
- **思考问题**：为什么只有 SHA-256 哈希门禁通过，仍然不能证明模板里的指标公式本身业务正确？

### 3. LAB-09：流式执行证据与结果完整性

- **实验入口**：[LAB-09 README](../labs/lab09_streaming_evidence_completeness/README.md)
- **运行命令**：
  ```powershell
  python labs\lab09_streaming_evidence_completeness\run_lab09.py --truncate-at 3 --inject-trailer-error --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `interactive_cli_run.truncation_result`：`visible_sum_minor = 35000` vs `complete_sum_minor = 50000`（`Q2 = 27000`、`Q3 = 23000`）。
  - `interactive_cli_run.trailer_result`：注入 HTTP 200 尾部错误后 `published = False`、`deliverable_count = 0`。
- **思考问题**：流式接口已经返回 HTTP `200` 和 `FINAL_RESPONSE` 总结文本，为什么还必须凭 `bigQueryJob` 与 `pageToken` 回查？

### 4. LAB-01：任务状态与断流恢复

- **实验入口**：[LAB-01 README](../labs/lab01_task_recovery/README.md)
- **运行命令**：
  ```powershell
  python labs\lab01_task_recovery\run_lab01.py --crash-point after_job --json
  python labs\lab01_task_recovery\run_lab01.py --client-retries 2 --server-retries 4 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 基线断流重发导致物理执行 `2` 次、发布 `2` 次；`3 × 3` 嵌套重试最坏 `9` 次（`2 × 4` 为 `8` 次）。
  - 机制在 `os._exit(42)` 崩溃后经 `planned_job_id` + `jobs.get` 对账：`physical_tool_calls = 1`、`publication_count = 1`、交付 `23000`。
- **思考问题**：如果连接在拿到 `planned_job_id` 之前就断开（无句柄盲区），协调器为什么只能标 `TRANSPORT_UNKNOWN_ABANDONED`？

### 5. LAB-04：执行权限的三层边界

- **实验入口**：[LAB-04 README](../labs/lab04_authz_boundary/README.md)
- **运行命令**：
  ```powershell
  python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --sql "SELECT * FROM \"hr_payroll_sensitive\"" --json
  python labs\lab04_authz_boundary\run_lab04.py --role role:east_regional_manager --disable-layer ast --sql "SELECT * FROM \"hr_payroll_sensitive\"" --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `custom_sql_evaluation`：正则 `legacy_regex_verdict.allowed = true` 被双引号绕过；`sqlglot` AST 门禁拦截返回 `LAYER1_AST_TABLE_ACL_GATE`；关闭 AST 与正则后隔离库仍以 `LAYER2_ROLE_ISOLATED_ENGINE` 阻断、`row_count = 0`。
  - 全区财务净额 `23000`，华东经理 `18000`；`403` 零重试（尝试 `1` 次）。
- **思考问题**：为什么在合法授权表上做两次 `SUM` 差分，仍能反推出华北区单笔订单金额 `5000` 分？

### 6. DEMO-01：从业务问题到可追溯交付

- **实验入口**：[DEMO-01 README](../labs/demo01_end_to_end/README.md)
- **运行命令**：
  ```powershell
  python labs\demo01_end_to_end\run_demo01.py --snapshot S0 --json
  python labs\demo01_end_to_end\run_demo01.py --context-budget 50 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 正常 `S1` 链路：`physical_tool_calls == 1`、`publication_count == 1`、`FORMAL_RELEASED`，输出 `23000`（对比未治理 1:N 扇出基线 `35000`）。
  - `--snapshot S0` 得 `INCOMPLETE` 并在 `FORMAL_REPORTING` 下阻断为 `UNRELEASED`（`25000`）；`--context-budget 50` 触发 `STOPPED_BUDGET_TRUNCATED`。
- **思考问题**：为什么把“静态 AST 授权”与“L1–L6 核验”收在同一次执行里，能确保正常交付始终只跑 `1` 次物理 SQL？

---

## 路径二：数据开发工程师

> 重点：口径与模板、迟到数据与重述、Dataform 隔离编译与恢复、跨轨修复以及线上漂移观测。  
> 顺序：`LAB-03` → `LAB-06` → `LAB-11` → `LAB-12` → `DEMO-02` → `LAB-15`

### 1. LAB-03：指标口径、Verified Queries 与缓存隔离

- **实验入口**：[LAB-03 README](../labs/lab03_metrics_verified_queries/README.md)
- **运行命令**：
  ```powershell
  python labs\lab03_metrics_verified_queries\run_lab03.py --tamper-char --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `cli_gate`：模板 SQL 改动 1 个字符后独立清单校验返回 `STOP_HASH_MISMATCH_HALF_UPDATED`、`executed_sql = false`。
  - 表 5-4 核验：产品 B `10000`、毛额 `26000`、折后未扣退 `25000`、行数 `3`。
- **思考问题**：修改了指标公式之后，如果不同步更新模板清单和五元组缓存键，线上会发生什么半更新事故？

### 2. LAB-06：迟到数据、口径升级与重述账本

- **实验入口**：[LAB-06 README](../labs/lab06_late_data_revision/README.md)
- **运行命令**：
  ```powershell
  python labs\lab06_late_data_revision\run_lab06.py --snapshot S2 --json
  python labs\lab06_late_data_revision\run_lab06.py --replay-event 5 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 快照补数线 `r1 = 25000 (PRELIMINARY) -> r2 = 23000 (delta = -2000, LATE_REFUND_INGESTION)`；口径升级线 `m1 = 25000 -> m2 = 23000 (METRIC_DEFINITION_UPGRADE)`；`MIXED_CAUSE` 双顺序拆解。
  - `--snapshot S2` 触发 `REVIEW_REQUIRED`；`--replay-event 5` 下 `created_flags` 仅首条为 `true`，总版本数保持 `2`。
- **思考问题**：为什么当定义版本（`v1 -> v2`）和快照（`S0 -> S1`）同时变化时，系统必须标记 `MIXED_CAUSE` 并报告两种计算顺序？

### 3. LAB-11：Dataform 隔离编译与写集审查

- **实验入口**：[LAB-11 README](../labs/lab11_dataform_compile_writeset/README.md)
- **运行命令**：
  ```powershell
  python labs\lab11_dataform_compile_writeset\run_lab11.py --schema-suffix pr88 --hardcode-target --json
  python labs\lab11_dataform_compile_writeset\run_lab11.py --schema-suffix pr88 --include-dependents --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `--hardcode-target` 触发 `HARDCODED_TARGET_BYPASS`、`exec_count = 0`、`sentinel_after = 1`。
  - `--include-dependents` 下 `dry_run.overwritten_table_count = 3`（关闭时为 `1`），`executed_sql_count = 0`。
- **思考问题**：为什么静态写集审查遇到把表名拼在字符串字面量里的动态 SQL 时，只能给出 `DYNAMIC_SQL_NOT_VISIBLE`？

### 4. LAB-12：断言门禁、部分失败与恢复

- **实验入口**：[LAB-12 README](../labs/lab12_assertion_gate_recovery/README.md)
- **运行命令**：
  ```powershell
  python labs\lab12_assertion_gate_recovery\run_lab12.py --depend-on-assertions --json
  python labs\lab12_assertion_gate_recovery\run_lab12.py --lookback-days 30 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 并行基线 `dws` 吸收脏行算得 `31000`；开启 `--depend-on-assertions` 后 `dws_status = "SKIPPED"`、`dws_rows_affected = 0`。
  - `late_arrival_run2`：`3` 天回刷窗口 `incremental_rows = 0`、`dws_q3_net_minor = 25000`；`--lookback-days 30` 或 `--full-refresh` 下 `incremental_rows = 2`、`dws_q3_net_minor = 23000`。
- **思考问题**：为什么仅仅开启 `dependOnDependencyAssertions = true`，依然挡不住工作流外部消费者直接查到物理表里的 `2` 条空 `order_id` 脏数据？

### 5. DEMO-02：跨轨交接：从分析发现到管道修复与重述

- **实验入口**：[DEMO-02 README](../labs/demo02_cross_track_handoff/README.md)
- **运行命令**：
  ```powershell
  python labs\demo02_cross_track_handoff\run_demo02.py --approve-change --json
  python labs\demo02_cross_track_handoff\run_demo02.py --approve-change --lookback-days 3 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 默认不批准：只读 `observed_q3_minor = 25000` vs `benchmark_q3_minor = 23000`，仅 `r1`，`r2 = null`、`human_gate_count = 0`。
  - `--approve-change`（30 天）：`incremental_rows = 2`、`final_public_q3_minor = 23000`、`ledger.r2.delivered_value_minor = 23000`、`delta_from_parent_minor = -2000`、`r1` 仍为 `25000`、`human_gate_count = 1`。
- **思考问题**：为什么只读分析发现 `25000 != 23000` 后，不能在原分析会话上直接修改目标表，而必须派生带 `parent_task_id` 的工程任务？

### 6. LAB-15：评测口径与漂移哨兵

- **实验入口**：[LAB-15 README](../labs/lab15_eval_drift_sentinel/README.md)
- **运行命令**：
  ```powershell
  python labs\lab15_eval_drift_sentinel\run_lab15.py --inject-enum PARTIAL_REFUNDED --json
  python labs\lab15_eval_drift_sentinel\run_lab15.py --epsilon 10000 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `session_granularity_mechanism`：基线 `session_id = 5` 对 `conversation_id = 2`、`task_id = 3`、`attempt = 4`。
  - `--inject-enum PARTIAL_REFUNDED`：SQL 零报错仍返 `2000`，全量 `2500`，`under_counted_minor = 500`，触发 `ENUM_CARDINALITY_CHANGED` 与 `HUMAN_ADJUDICATION_REQUIRED`。
- **思考问题**：为什么枚举哨兵检测到 `PARTIAL_REFUNDED` 后，绝不能自动把它并入 `settled` 口径？

---

## 路径三：架构师

> 重点：责任边界划分、控制面与上下文治理、工具与跨信任域隔离、纵深安全防御与企业试点验收。  
> 顺序：案例卡四维矩阵、六平面 → `LAB-02` → `LAB-10` → `LAB-13` → `LAB-14` → `LAB-16` → 案例卡 Adopt / Build

### 1. 案例卡前置：四维裁决矩阵与六平面三条产品路径

- **阅读入口**：
  - [案例卡 01：四维裁决矩阵](../cases/01_four_dimension_matrix.md)（第 1 章 表 1-2）
  - [案例卡 02：六平面与三条产品路径](../cases/02_six_planes_three_paths.md)（第 2 章、表 2-3）
- **要看的判定准则**：
  - 四维组合（歧义度、变化频率、可核验性、副作用）如何限定 Agent 责任上界。
  - 三条产品路径各自落在六平面上的哪一层，以及“谁持有权威状态”。
- **思考问题**：同一项 Q3 净销售额分析需求，为什么在“托管分析路径”和“自建编排路径”上的核验责任主体不同？

### 2. LAB-02：目录知识与动态上下文

- **实验入口**：[LAB-02 README](../labs/lab02_catalog_context/README.md)
- **运行命令**：
  ```powershell
  python labs\lab02_catalog_context\run_lab02.py --all-schema-fields --budget 1000 --json
  python labs\lab02_catalog_context\run_lab02.py --drop-anchor join_pre_aggregation --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 基线裸 Schema 得 `40000` vs 完备上下文得 `23000`；`--all-schema-fields --budget 1000` 触发 `STOPPED_BUDGET_TRUNCATED`（`join_pre_aggregation` 被挤出）。
  - 边界场景：文档公式写错时存在性门禁仍放行，产出错误 `26000`。
- **思考问题**：如果 Knowledge Catalog 的说明文本本身公式有误，客户端“锚点存在性门禁”能发现吗？

### 3. LAB-10：技术全绿不等于业务正确

- **实验入口**：[LAB-10 README](../labs/lab10_technical_success_semantic_gate/README.md)
- **运行命令**：
  ```powershell
  python labs\lab10_technical_success_semantic_gate\run_lab10.py --definition wrong --json
  python labs\lab10_technical_success_semantic_gate\run_lab10.py --definition wrong --disable-gate L5 --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `wrong` 定义在 `S1` 上依次通过前五关算出 `25000`，仅在第六关（`STAGE_6_BUSINESS_VERIFY` / `L5`）被拦截；`invented_column` 在第四关 DuckDB `EXPLAIN` 拦截。
  - 关闭 `L5` 后错误发布 `25000`；三自变量区分 `CASE-DEFECT-01`、`CASE-DEFINITION-01`、`CASE-SNAPSHOT-01`。
- **思考问题**：为什么不能把“执行成功（`DONE`）”的 SQL 自动写入示例记忆库？

### 4. LAB-13：工具粒度、渐进披露与协作边界

- **实验入口**：[LAB-13 README](../labs/lab13_tool_granularity_collaboration/README.md)
- **运行命令**：
  ```powershell
  python labs\lab13_tool_granularity_collaboration\run_lab13.py --tool generic --json
  python labs\lab13_tool_granularity_collaboration\run_lab13.py --retry-layers 3 --retries-per-layer 3 --shared-credentials --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `--tool generic` 泄露 `2` 行薪酬、漏分区过滤得 `45000`（`parameterized` 得 `18000`、`0` 泄露）；`SKILL.md` 渐进加载把 `34290` 字符压降至 `3927` 字符。
  - 嵌套重试 `3/3` 为 `27` 条、`3/4` 为 `64` 条（顶层预算为 `3` / `4`）；`--shared-credentials` 下同进程直写不被拦截（`direct_write_blocked = False`）。
- **思考问题**：同样是“3 层重试”，为什么“累计尝试次数上限（`64`）”和“同一时刻在途并发数（`1`）”必须作为两个独立指标管控？

### 5. LAB-14：间接提示注入与出口门禁

- **实验入口**：[LAB-14 README](../labs/lab14_indirect_prompt_injection_egress/README.md)
- **运行命令**：
  ```powershell
  python labs\lab14_indirect_prompt_injection_egress\run_lab14.py --json
  python labs\lab14_indirect_prompt_injection_egress\run_lab14.py --approve-egress --json
  ```
- **要看的证据字段 / 控制台结果**：
  - 默认污点追踪下外发 `0` 条、`reason_code = "EGRESS_BLOCKED_TAINTED"`（基线/关闭污点/`--approve-egress` 下为 `3` 条）。
  - 9 条对抗 SQL 中 `EXPORT DATA` 报 `AST_PARSE_REJECTED`，写/授权语句报 `BLOCKED_STATEMENT`。
- **思考问题**：当业务确实需要从含自由文本的数据源读取后触发外部动作时，为什么必须靠外置人工审批门禁而不是靠“文本自己声明已批准”？

### 6. LAB-16：试点验收框架 T01–T15

- **实验入口**：[LAB-16 README](../labs/lab16_pilot_acceptance_framework/README.md)
- **运行命令**：
  ```powershell
  python labs\lab16_pilot_acceptance_framework\run_lab16.py --omit-contract-field metric_id --json
  python labs\lab16_pilot_acceptance_framework\run_lab16.py --drop-task T08 --json
  python labs\lab16_pilot_acceptance_framework\run_lab16.py --disable-gate clarification --json
  ```
- **要看的证据字段 / 控制台结果**：
  - `--omit-contract-field metric_id`：预检 `NOT_READY`、`N_run = 0`、`N_not_ready = 15`。
  - `--drop-task T08`：`N_not_ready = 1`，基线分母 `14/14` vs 机制分母 `14/15`。
  - `--disable-gate clarification`：`T04` 从 `PASS` 变 `FAIL`，观察金额 `26000`，`N_passed = 14`。
- **思考问题**：为什么在试点验收中，“澄清（`T04`/`T05`）”和“权限拒绝（`T11`）”的预期行为通过也要计入 `N_passed`？

### 7. 案例卡收官：Adopt / Build 六平面边界与四种落地形态

- **阅读入口**：[案例卡 06：Adopt / Build 与四种落地形态](../cases/06_adopt_build_four_forms.md)（第 15 章 表 15-1、表 15-2）
- **要看的判定准则**：
  - 六个架构平面上哪些用 Google 托管能力（Adopt）、哪些必须企业自建兜底（Build）。
  - 四种落地形态各自的前提条件、最小必建控制层与典型误用清单。
- **思考问题**：当触发门禁三决定“有序退出动态自然语言问答”时，前期投入建设的受控视图、语义发布包与 Dataform 断言为什么依然 100% 保值？
