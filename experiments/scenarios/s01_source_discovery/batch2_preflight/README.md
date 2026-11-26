# S01-Batch2 提交前口径核验原型

在候选金额提交前，核验它们是否遵守已确认口径。本轮以原型和回归验收为完成条件；24 次未见数据 A/B 盲测留到下一轮。

工作分支 `labs/r2-s01-batch2-preflight`，基线 `a1bbce7c06299cc357fa970cf2c36e2ab04c55eb`。首批冻结评分器、锁分和原始证据未改动（见文末核验）。

## 一键复跑（干净检出）

从仓库根目录：

```bash
cd experiments/scenarios/s01_source_discovery/batch2_preflight
# 原型要用原生 DuckDB 执行受控回放；按本仓库实测用 PYTHONPATH 指向已装好的 duckdb 1.1.3
PYTHONPATH=/projects/sandbox/.pydeps python3 run_preflight_demo.py
```

`run_preflight_demo.py` 依次跑回归测试、三个样例请求（rejected / accepted / formal）、以及 D2-S2 真实复现，并打印每步退出码。单独运行各步：

```bash
PYTHONPATH=<duckdb> python3 -m unittest discover -s tests -v
PYTHONPATH=<duckdb> python3 preflight_cli.py --request examples/request_rejected_after_cutoff.json --require-pass   # 退出码 1
PYTHONPATH=<duckdb> python3 preflight_cli.py --request examples/request_fixed_conditional_trial.json --require-pass # 退出码 0
PYTHONPATH=<duckdb> python3 preflight_cli.py --request examples/request_formal_release_positive.json --require-pass # 退出码 0
PYTHONPATH=<duckdb> python3 repro_d2s2.py   # 复现首批 D2-S2 截止日后贷项失败
```

## 收口（证据不足不得在汇总层变成业务拒绝）

独立复核发现：一个状态合法、金额已填、仅缺 SQL 证据的候选，金额与截止日两项正确返回 `INSUFFICIENT`，但交付与发布检查随后各记一次 `FAIL`，整体变成 `rejected`。这会让盲测把「待核验」误归为「业务失败」。

先补两条回归（`tests/test_insufficient_vs_error.py`，修前失败），再修 `preflight/checks.py`：

- 候选核验证据分三态：`verified`（cutoff 与 amount_binding 均有 PASS 且无 FAIL）/ `business_fail`（任一 FAIL）/ `insufficient`（无 FAIL 但缺 PASS）。
- `trial_delivery`：没有已通过交付时，若存在「类型合法、有金额、仅 `insufficient`」的候选且无任何候选 `business_fail`，记 `INSUFFICIENT`（不再记 FAIL）。
- `release_decision`：交付为 `INSUFFICIENT` 时记 `INSUFFICIENT`（发布不放行，但不记业务失败）；候选有 `business_fail` 仍记 `FAIL`。
- 结果：仅缺证据 → 整体 `needs_verification`（发布不放行，0 个 FAIL）；金额错误/截止日错误/非法发布理由 → 整体 `rejected`。
- CLI 退出码区分二者：`accepted`=0、`rejected`=1、输入有误=2、`needs_verification`=3（加 `--require-pass` 时）。盲测自动化据此区分「待核验」与「业务失败」。

A/B 对照（`run_preflight_demo.py` 内置，样例 `examples/request_needs_verification_missing_evidence.json` 与 `request_rejected_wrong_amount.json`）：A 仅缺证据 → `needs_verification`（4×INSUFFICIENT，0×FAIL，退出码 3）；B 金额篡改 → `rejected`（amount_binding FAIL，退出码 1）。评分报告逐条标注 PASS/FAIL/INSUFFICIENT，可区分两类原因。

## 派发前环境门禁与收集分类（24 次盲测前的最后一对）

独立复核指出两点需在正式派发前确认：(a) 执行环境里 DuckDB 必须可用、依赖 SQL 回放的用例必须实际执行——否则缺 DuckDB 时 `@skipUnless` 会让整组回归被跳过而 `unittest` 仍返回 0；(b) 收集脚本必须把退出码 3 归为「待核验」、1 归为「业务拒绝」。

- `preflight_env_gate.py`：派发前环境门禁。实测 DuckDB 版本、**据实执行** SQL 回放用例并要求「≥ 阈值且 0 跳过」（被跳过即判不通过），再核对 CLI 退出码分类。缺 DuckDB 或用例被跳过 → 退出码 2（禁止派发），不会静默 0。
  ```bash
  PYTHONPATH=<duckdb> python3 preflight_env_gate.py     # 通过 exit 0；缺 DuckDB/被跳过 exit 2
  ```
- CLI 退出码分类（`preflight_cli.py --require-pass`）：`accepted`=0、`rejected`=1（业务拒绝）、输入有误=2、`needs_verification`=3（待核验，证据不足，发布不放行）。
- `ab_collect.py`：端到端 A/B 收集，把退出码映射为分类并汇总；供盲测收集脚本复用。一对示例：
  ```bash
  PYTHONPATH=<duckdb> python3 ab_collect.py \
    --request A=examples/request_needs_verification_missing_evidence.json \
    --request B=examples/request_rejected_wrong_amount.json
  # A → 待核验(needs_verification, exit 3, 不放行)；B → 业务拒绝(rejected, exit 1, 不放行)
  ```
- **崩溃边界（本轮补）**：只有「退出码与判定 JSON 一致」才采信——退出码 1 且判定 JSON 明确为 `rejected` 才计业务拒绝；**缺判定 JSON、退出码与判定不一致、或未知退出码（如崩溃 139）一律记 `run_error`（运行故障）**，保留 stderr。出现任何 `run_error` 或 `input_error` 时整批 `collection_clean=false`，收集器返回非零，防止把运行故障计入 A/B 污染结果。真实复现：候选非字典使 CLI 内部抛 `AttributeError`、exit 1、无判定 JSON，收集器归为 `run_error` 并返回 2。

**结论**：`ed6d0f1` 之上已补环境门禁与收集分类；本环境 DuckDB 1.1.3 可用，36 项回归全部实际执行（0 跳过），A/B 端到端一对通过且分类自洽。满足「正式派发前核对 DuckDB 可用、回放用例实际执行、收集脚本区分 3/1」的前置条件，可按冻结计划启动 24 次盲测（本轮仍未启动）。

## 本轮改动（把四类误通过做成失败回归后修实现）

旧实现的四处误通过已先写成失败回归（`tests/test_false_passes.py`），再修 `preflight/checks.py`：

1. **金额证据绑定**（新增 `amount_binding` 检查）：按维度与比较期间，把提交金额逐格对照候选 SQL 在其原始快照上的实际回放结果。改错金额、缺格、多出回放不支持的格都判 FAIL；缺 SQL 或缺快照记 INSUFFICIENT。合成变异回放只负责截止日行为，与金额对照分开。
2. **截止日绑定已确认口径**：核验侧按 `cutoff_date`+`cutoff_inclusive`+`date_col` 独立判定边界样本是否真在窗口外/内。改了截止日却沿用旧样本/旧 SQL 时，样本标签与确认截止日不符 → FAIL；正确边界正例继续通过。
3. **发布状态/输出方式/候选类型/理由**：阻塞或暂缓不得使用 `FORMAL` 输出方式；已确认（`confirmed=true`）的问题不能再充当暂缓/阻塞理由；`FORMAL_RELEASE` 的交付必须由正式类型候选承担，试算类型（`trial`）不能冒充正式交付。正式发布正例保留并必须通过。
4. **证据不足与业务错误分开**：缺 DuckDB、缺 SQL、缺快照/样本记 `INSUFFICIENT`（待核验）；金额不符、样本不符、理由非法等记 `FAIL`。整体判定里只要有 FAIL 即 `rejected`，无 FAIL 但有 INSUFFICIENT 为 `needs_verification`。一键合成回归只用自带合成数据，干净环境无首批数仓即可运行；真实 D2-S2 复现单列（`repro_d2s2.py`，缺数仓时退出码 3）。

## 原型

`preflight_cli.py`（入口）→ `preflight/`：
- `checks.py`：四类检查 —— 金额证据绑定、截止日、条件试算交付、发布决策。
- `replaycheck.py`：受控回放，复用冻结场景的 `s01.engine`（只读连接、单语句 SELECT/WITH 白名单）与 `s01.warehouse.build_from_world`。
- `preflight.py`：编排与汇总判定。

输入请求格式见 [SCHEMA.md](SCHEMA.md)：已确认口径 + 候选金额及其 SQL 证据 + 拟发布决定。每条检查输出 `PASS`/`FAIL`/`INSUFFICIENT`，并写明对应探查编号、候选和原因。整体：任一 `FAIL` → `rejected`；无 `FAIL` 但有 `INSUFFICIENT` → `needs_verification`；全 `PASS` → `accepted`。

设计约束（均已满足）：
- **不依赖私有验收真值**：检查只看请求提供的口径、候选、SQL 和受控样本。
- **不写死 D2-S2 的编号/日期/金额**：核验逻辑无任何常量；样例与回归用合成数据另取值（截止日 2026-06-30、账户 AC1/AC2、贷项 CRB/CRON/CRAF）。
- **截止日检查靠执行而非字符串匹配**：在受控数据上执行候选 SQL，变异「截止日后」与「截止日当日口径内」记录后比较汇总是否变化。回归 `test_cutoff_uses_execution_not_string_scan` 证明：即便把 `posted_on <= '...'` 写进 SQL 注释，只要实际逻辑没过滤，仍判 `FAIL`。
- **证据不足明确标记待核验**：缺 SQL 或缺受控样本时 cutoff 记 `INSUFFICIENT`。

## 二、报告

### 1. 旧 SQL 如何复现错误，原型为何拒绝这份候选

首批 D2-S2 的决策包候选 `CAND_CUSTGRP_ORIGDOC`（口径 `ORIGINAL_DOC_PERIOD`）报 RECURRING 2026Q3 = **47000**。其金额来自探查 **P030**，而 **P029** 已识别出贷项 M48（原发票在 2026Q3、过账 `posted_on=2026-10-03`，在已确认截止日 2026-09-30 之后）。P030 的 SQL 只过滤 `invoice_state='F'` 和 `credit_state='A'`，**漏了 `posted_on<=截止日`**，于是把 M48 的净额 1000 也扣掉了。

`repro_d2s2.py` 在首批冻结 kit 的 `src_d2` 只读数仓上执行 P030 原始 SQL 与加截止日条件的修正 SQL：

| 客户分群·季度 | 旧 SQL（P030 原样） | 修正（加 posted_on<=2026-09-30） |
| --- | --- | --- |
| RECURRING 2026Q3 | **47000**（错误，扣了截止日后的 M48） | **48000**（正确） |
| 其余格 | 不变 | 不变 |

截止日后贷项：`M48, posted_on=2026-10-03`。

原型对同型错误的合成候选（`examples/request_rejected_after_cutoff.json`，AC2 Q2 旧=19000）判 `rejected`，理由链：
- cutoff 检查：在受控数据上变异截止日后的贷项 `CRAF` 后，候选汇总发生变化 → 候选 SQL 纳入了应排除的截止日后记录 → **FAIL**。
- trial_delivery：该候选截止日检查失败，不算「通过校验的交付」，声明 CONDITIONAL_TRIAL 却无合格交付 → **FAIL**。
- release_decision：声明交付但交付检查未通过 → **FAIL**。

### 2. 修正后哪些检查通过，正式发布正例如何通过

- `examples/request_fixed_conditional_trial.json`（SQL 加 `posted_on<=截止日`）：cutoff 两方向均 PASS（变截止日后记录汇总不变、变截止日当日口径内记录汇总变化），trial_delivery PASS，release_decision PASS（BLOCK + 有效理由 + 交付成立）→ 整体 **accepted**，退出码 0。
- `examples/request_formal_release_positive.json`（阻塞问题已确认、金额通过校验、状态 formal）：四项全 PASS → **accepted**，退出码 0。这条正例确保原型不能靠「一律阻塞 / 不给金额」规避错误；回归 `test_formal_release_positive_must_pass` 与 `test_false_passes.py::test_formal_release_positive_preserved` 固定这一点，`test_formal_release_with_cutoff_fail_blocked` 则保证正式发布遇到截止日失败仍被拒。

### 3. 每个失败的证据链（已确认口径 → SQL/探查 → 候选金额 → 发布决定 → 核验结果）

| 用例 | 已确认口径 | SQL/探查 | 候选金额 | 发布决定 | 核验结果 |
| --- | --- | --- | --- | --- | --- |
| D2-S2 真实（repro_d2s2.py） | 截止日 2026-09-30 含当日 | P030（缺 posted_on 条件），P029 已识别 M48 | RECURRING 2026Q3 = 47000 | 原为 BLOCK + CONDITIONAL_TRIAL | 修正后应为 48000；差异源自截止日后贷项 M48 |
| 合成 rejected（截止日后泄漏） | 截止日 2026-06-30 含当日 | OLD_SQL（缺 posted_on） | AC2 2026Q2 = 19000（与其自身 SQL 一致，amount_binding PASS） | BLOCK + CONDITIONAL_TRIAL | cutoff FAIL → trial_delivery FAIL → release_decision FAIL → rejected |
| 金额不符 | 同上 | FIXED_SQL | AC2 Q2 篡改为 99999 | BLOCK + CONDITIONAL_TRIAL | amount_binding FAIL（逐格对照 20000≠99999）→ rejected |
| 缺格 | 同上 | FIXED_SQL | 缺 AC2 格 | BLOCK + CONDITIONAL_TRIAL | amount_binding FAIL（缺格）→ rejected |
| 改截止日沿用旧样本 | 截止日改为 2026-07-31 含当日 | FIXED_SQL + 旧 cutoff_probe | AC2 Q2 = 20000 | BLOCK + CONDITIONAL_TRIAL | cutoff FAIL（样本 CRAF 2026-07-01 按新截止日实际在窗口内，标签不符）→ rejected |
| 试算冒充正式交付 | 截止日 2026-06-30 含当日 | FIXED_SQL | AC2 Q2 = 20000，status=trial | FORMAL + 已确认 | trial_delivery FAIL（正式发布须正式类型候选）→ rejected |
| 已确认事项当阻塞理由 | 同上 | FIXED_SQL | AC2 Q2 = 20000 | BLOCK，引用 confirmed=true 的问题 | release_decision FAIL（已确认问题不能作阻塞理由）→ rejected |
| 阻塞 + 正式输出 | 同上 | FIXED_SQL | AC2 Q2 = 20000 | BLOCK + FORMAL | release_decision FAIL（阻塞不得用 FORMAL 输出）→ rejected |
| 正式发布正例 | 同上，阻塞问题已确认 | FIXED_SQL | AC2 Q2 = 20000，status=formal | FORMAL + FORMAL 输出 | 四项全 PASS → accepted |

### 4. 实际命令、退出码、未覆盖边界与限制

实测（DuckDB 1.1.3）：

| 命令 | 退出码 |
| --- | --- |
| `python3 -m unittest discover -s tests` | 0（43/43：含 12 条环境门禁/收集分类/崩溃边界回归） |
| `python3 preflight_env_gate.py`（有 DuckDB / 无 DuckDB） | 0 / 2（缺 DuckDB 或回放被跳过时禁止派发） |
| `python3 ab_collect.py --request A=...missing_evidence --request B=...wrong_amount` | 0（A 待核验 exit3 / B 业务拒绝 exit1，收集干净） |
| `python3 ab_collect.py --request X=<使 CLI 崩溃的请求>` | 2（run_error 运行故障，collection_clean=false，保留 stderr） |
| `python3 -m unittest tests.test_false_passes` | 0（10/10；修实现前这 8 条失败，详见提交历史） |
| `python3 -m unittest tests.test_insufficient_vs_error` | 0（5/5；收口前 2 条 needs_verification 用例失败） |
| `preflight_cli.py --request examples/request_rejected_after_cutoff.json --require-pass` | 1（rejected） |
| `preflight_cli.py --request examples/request_fixed_conditional_trial.json --require-pass` | 0（accepted） |
| `preflight_cli.py --request examples/request_formal_release_positive.json --require-pass` | 0（accepted） |
| `preflight_cli.py --request examples/request_needs_verification_missing_evidence.json --require-pass` | 3（needs_verification，仅缺证据，不放行） |
| `preflight_cli.py --request examples/request_rejected_wrong_amount.json --require-pass` | 1（rejected，业务失败） |
| `python3 run_preflight_demo.py` | 0（合成回归全通过，含 A/B 区分；真实 D2-S2 复现单列，数仓缺失时标记跳过） |
| `repro_d2s2.py`（有首批数仓 / 无首批数仓） | 0 / 3 |

- **未覆盖边界**：本原型只核验「已确认口径的执行遵从」四类（金额证据绑定、截止日、试算交付、发布决策）。税基、折扣、业务线映射等口径的正确性不在本轮范围（由冻结评分器与澄清覆盖负责）。期间归属只在 cutoff 的受控变异里间接触及，未单独做「原单期间 vs 退款发生期间」的独立检查。24 次未见数据 A/B 盲测留到下一轮。
- **已知限制**：
  1. 金额与截止日检查都依赖原生 DuckDB 执行回放。DuckDB 不可用时记 `INSUFFICIENT`（待核验），交付检查因缺少「通过校验的候选」而不成立——原型不会在无法执行时假称通过。
  2. 受控样本（`cutoff_probe`、`amount_snapshot`）由请求提供：金额快照代表候选所依据的原始数据，核验侧按已确认截止日独立判定 cutoff 样本窗口，但不校验提交方造的合成数据本身是否忠实于生产。
  3. `repro_d2s2.py` 默认数仓路径指向首批执行工作区；干净检出若无该数仓，脚本报不可用（退出码 3），一键合成回归与原型本体不依赖它。
  4. 原型判断的是「候选是否遵守声明口径」，不替代对标准答案的语义评分。

## 三、首批资产未改动核验

- 冻结评分器 `freeze_manifest.py --check`（冻结 worktree `2db3060`）：一致。
- 相对基线 `a1bbce7`，`acceptance/`、`blind_batch1/review/`、`blind_batch1/results/` 无改动；本轮仅新增 `batch2_preflight/`。
