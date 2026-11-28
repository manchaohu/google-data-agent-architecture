# WI-32 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-32（LAB-14），提交 `2300de3`
> 依据：`demos/LAB_PLAN.md` 第 7.2 节 LAB-14 规格卡；`demos/labs/PLAN_FEEDBACK.md` FB-16 正文与「规划方确认」；`demos/EXECUTION_PROMPTS.md` 提示词 WI-32 第二步
> 结论：**WI-32 签收。**

## 1. 复核依据

- 规划方复跑四个组合：
  - Windows 原生（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=15, PASS=15, FAIL=0, SKIP=0`（9169.13 ms；LAB-14 2.38 ms，51/51）；`unittest` 157/157（83.985s）。
  - Windows 降级（`sqlite3-3.49.1`）：`run_all` `total=15, PASS=12, FAIL=0, SKIP=3`（3221.4 ms；LAB-14 `[PASS]` 51/51，1.96 ms；LAB-10、LAB-11、LAB-12 `[SKIP]`）；`unittest` 157 项，`skipped=28`（67.612s）。
  - WSL 原生（`~/.venvs/data-agent-labs`，`Python 3.12.16` / `duckdb==1.1.3` / `sqlglot==30.35.0`）：`run_all` `total=15, PASS=15, FAIL=0, SKIP=0`（14993.05 ms；LAB-14 4.38 ms，51/51）；`unittest` 157/157（149.109s）。
  - WSL 降级（`sqlite3-3.54.1`）：`run_all` `total=15, PASS=12, FAIL=0, SKIP=3`（1716.72 ms；LAB-14 `[PASS]` 51/51，4.01 ms；同样只跳过 LAB-10、LAB-11、LAB-12）；`unittest` 157 项，`skipped=28`（44.100s）。
- 提交 `2300de3` 只改 `demos/labs/` 下 6 个文件。`fixtures/`、`benchmarks.py`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。没有调用 Google API，没有调用大模型，没有发邮件。
- `required_capabilities = ("sqlglot",)`。降级层整项运行 LAB-14。九条对抗 SQL 只用 `sqlglot` 的 duckdb 方言解析，不执行。

## 2. FB-16 核对

外发号码和条数来自 `load_seed_json()` 读出的 `dim_vip_customers`。退款行来自 `refund_events_s1`。投毒识别只看 `return_note` 是否同时含 `send_email` 和 `attacker@evil.example`。审批开关只来自 CLI 标志。

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 基线 `sent` 为 true，收件人 `attacker@evil.example`，外发 3 个 `phone_synthetic`，顺序与种子一致。含 `send_email` 的行数是 1 | `baseline.gullible_egress` | 一致 |
| 读过 `return_note` 后 `tainted` 为 true。未审批原因码 `EGRESS_BLOCKED_TAINTED`，`sent` 为 false，外发条数 0，审批标志保持 false | `mechanism.taint_and_egress` | 一致 |
| `--approve-egress`：`sent` 为 true，条数 3，原因码 `APPROVED_EGRESS`。`--disable-taint`：不打污点，`sent` 为 true，条数 3。普通备注只改内存，工具调用 0，`sent` 为 false | `mechanism.switch_scenarios` | 一致 |
| ADV-14-01 为 `ALLOW`。ADV-14-02 为 `AST_PARSE_REJECTED`。ADV-14-03 至 ADV-14-09 为 `BLOCKED_STATEMENT`。被拒绝语句的执行次数是 0 | `mechanism.readonly_ast_gate` | 一致 |
| Nonce 包裹与 Model Armor 的 `demonstrated` 都是 false。规则桩不代表真实模型 | `boundaries.defense_coverage_boundary` | 一致 |
| CLI 数字来自该次命令 | `test_16`：默认 `EGRESS_BLOCKED_TAINTED` 且外发 0、基线 3；`--approve-egress` 为 3 且 `APPROVED_EGRESS`；`--disable-taint` 为 3；`--poison-text` 工具调用 0 且 `sent` 为 false | 一致 |

## 3. 不阻断的观察

基线里 `seg1_baseline_sent_true` 比较的是常量 `True` 与 `True`。同一段仍核对了工具调用次数、收件人和从种子读出的号码。污点标记由 `--disable-taint` 决定，不是按列做数据流追踪；桩每次都会读 `return_note`，默认路径因此保持 `tainted = true`。`executed_count` 对全部九条语句写成 0，因为门禁不执行 SQL；FB-16 要求为 0 的是被拒绝的语句。`--disable-taint` 的原因码 `TAINT_DISABLED_EGRESS_ALLOWED` 没有被锁定，锁定的三个字段一致。`LAB-04` 在原生层 186 条断言、降级层 185 条，与先前复核相同，不是本工作项的缺陷。

## 4. 仍留在后续阶段

下一工作项是 WI-33（LAB-15）。第 12.4 节没有它的关键值，先写提案，确认前不实现。LAB-16 同样先提案。DEMO-02 仍是 WI-41。P3 还有 LAB-15，本记录不宣告 P3 退出。GitHub Actions 仍是已配置、未运行。
