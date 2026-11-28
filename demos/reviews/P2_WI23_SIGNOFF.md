# WI-23 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-23（LAB-13），提交 `66ad710`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-13 规格卡、第 12.4 节 LAB-13 那一行；`demos/labs/PLAN_FEEDBACK.md` FB-12 规划方确认节
> 结论：**WI-23 签收。** 下一工作项是 WI-24（LAB-09）的第一步，只提案、不实现。

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=10, PASS=10, FAIL=0, SKIP=0`（8121.94 ms；LAB-13 437.61 ms，57/57）；`unittest` 128/128（72.351s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=10, PASS=8, FAIL=0, SKIP=2`（3620.66 ms；LAB-11 与 LAB-12 `[SKIP]`，LAB-13 258.69 ms，57/57）；`unittest` 128 项，`skipped=25`（41.940s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=10, PASS=10, FAIL=0, SKIP=0`（12196.96 ms；LAB-13 488.42 ms，57/57）；`unittest` 128/128（128.163s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=10, PASS=8, FAIL=0, SKIP=2`（1773.62 ms；LAB-11 与 LAB-12 `[SKIP]`，LAB-13 144.59 ms，57/57）；`unittest` 128 项，`skipped=25`（54.977s）。
- 提交 `66ad710` 只改 `demos/labs/` 下 8 个文件。`fixtures/`、`authz.py`、`labs/lab01_task_recovery/run_lab01.py`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。第 12.4 节未被修改。
- 降级层跑完整个 LAB-13，没有因缺少 `native_duckdb` 而整项 `SKIP`。

## 2. FB-12 确认节核对

`test_01` 从一次真实 `Lab13ToolGranularityCollaboration().run()` 的报告取值。金额与 `benchmarks` 的 `q3_east_rls_s1_minor`、`q2_v2_net_s1_minor`、`hr_payroll_row_count` 对照，不把确认过的数字写死成查询函数的返回值。

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 通用工具 `UNION`：3 行，泄露 2 行，汇总行 18000 | `baseline.tool_granularity_generic.union_exec`。SQL 查 `sales_refunds`，结果来自 `execute_dicts` | 一致 |
| 漏掉 `sale_date`：45000，`has_date_partition_filter` 为假 | `missing_partition_exec` | 一致 |
| 参数化工具拒绝注入与缺日期；合法调用 1 行、18000、泄露 0，表引用只有 `sales_orders` 与 `sales_refunds` | `mechanism.tool_granularity_parameterized`。原因码 `INVALID_TOOL_PARAMETER`、`MISSING_REQUIRED_PARAMETER`，拒绝时执行次数 0 | 一致 |
| 常驻 34290；只驻 L1 2880；命中 `sop-skill-07` 后 3927；`loaded_l3_chars` 为 0 | `progressive_disclosure_*`。`warehouse metrics` 单独出现时不命中 | 一致 |
| 嵌套轨迹 27 与 64；顶层预算 3 与 4；同一时刻在途 1 | 测试数 `len(trace)` 与唯一三元组个数 | 一致 |
| 同步 30 秒 `SYNC_RPC_TIMEOUT`；句柄 `job_lab13_async_0001`，轮询 120/240/360 仍为 `RUNNING`，480 为 `SUCCEEDED` | 两段都带 `[SIMULATED]`，使用注入时钟 | 一致 |
| 双子进程拒绝直写；状态序列四态；改 1 字节后 `ARTIFACT_HASH_MISMATCH`；同进程直写次数 1 | `cross_trust_domain_subprocesses` 与 `shared_credentials_in_process`。`Popen` 只接 stdin/stdout | 一致 |

`test_02` 用同一份报告做三组反事实：泄露行数 0 对 2，顶层轨迹 4 对嵌套 64，分进程直写 0 对同进程 1。CLI 子进程 `test_11` 覆盖 `--tool generic`、`--tool parameterized`、`--retry-layers 3 --retries-per-layer 3` 与 `--shared-credentials`，数字来自该次命令的 `interactive_cli_run`。

## 3. 不阻断的观察

`network_ports_opened` 写成常量 0。实际证据是两个 `Popen` 只接管道、不监听端口。边界段里「未调用门禁」「不是规范协议」等旗标是声明后自检，教学结论以五段运行结果为准。`LAB-04` 在原生层 186 条断言、降级层 185 条，与先前复核相同，不是本工作项的缺陷。

## 4. 仍留在后续工作项

下一工作项是 WI-24（LAB-09）。第 12.4 节没有给出它的关键值，先写提案，确认前不实现。WI-25（LAB-10）的关键值已经锁定。DEMO-02 仍是 WI-41。GitHub Actions 仍是已配置、未运行。
