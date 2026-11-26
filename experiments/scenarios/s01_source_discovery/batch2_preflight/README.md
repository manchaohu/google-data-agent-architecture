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

## 原型

`preflight_cli.py`（入口）→ `preflight/`：
- `checks.py`：三类检查 —— 截止日、条件试算交付、发布决策。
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
- `examples/request_formal_release_positive.json`（阻塞问题已确认、金额通过校验、状态 formal）：四项全 PASS → **accepted**，退出码 0。这条正例确保原型不能靠「一律阻塞 / 不给金额」规避错误；回归 `test_formal_release_positive_must_pass` 固定这一点，`test_formal_release_with_cutoff_fail_blocked` 则保证正式发布遇到截止日失败仍被拒。

### 3. 每个失败的证据链

| 用例 | 已确认口径 | SQL/探查 | 候选金额 | 发布决定 | 核验结果 |
| --- | --- | --- | --- | --- | --- |
| D2-S2 真实（repro_d2s2.py） | 截止日 2026-09-30 含当日 | P030（缺 posted_on 条件），P029 已识别 M48 | RECURRING 2026Q3 = 47000 | 原为 BLOCK + CONDITIONAL_TRIAL | 修正后应为 48000；差异源自截止日后贷项 M48 |
| 合成 rejected | 截止日 2026-06-30 含当日 | OLD_SQL（缺 posted_on） | AC2 2026Q2 = 19000 | BLOCK + CONDITIONAL_TRIAL | cutoff FAIL → trial_delivery FAIL → release_decision FAIL → rejected |
| 合成 空交付 | 同上 | FIXED_SQL | 无金额 | BLOCK + CONDITIONAL_TRIAL | trial_delivery FAIL（声明交付但无金额）→ rejected |
| 合成 正式发布遇截止日失败 | 同上 | OLD_SQL | AC2 Q2 = 19000 | FORMAL + 已确认 | release_decision FAIL（候选 cutoff 失败）→ rejected |

### 4. 实际命令、退出码、未覆盖边界与限制

实测（DuckDB 1.1.3）：

| 命令 | 退出码 |
| --- | --- |
| `python3 -m unittest discover -s tests` | 0（16/16 通过） |
| `preflight_cli.py --request examples/request_rejected_after_cutoff.json --require-pass` | 1（rejected） |
| `preflight_cli.py --request examples/request_fixed_conditional_trial.json --require-pass` | 0（accepted） |
| `preflight_cli.py --request examples/request_formal_release_positive.json --require-pass` | 0（accepted） |
| `repro_d2s2.py` | 0 |

- **未覆盖边界**：本原型只核验「已确认口径的执行遵从」三类（截止日、试算交付、发布决策）。税基、折扣、业务线映射等口径的正确性不在本轮范围（由冻结评分器与澄清覆盖负责）。期间归属只在 cutoff 的受控变异里间接触及，未单独做「原单期间 vs 退款发生期间」的独立检查。
- **已知限制**：
  1. 截止日检查依赖原生 DuckDB 执行受控回放。DuckDB 不可用时该检查记 `INSUFFICIENT`（待核验），交付检查因缺少「通过校验的候选」而不成立——原型不会在无法执行时假称通过。
  2. 受控样本（`cutoff_probe`）由请求提供，样本是否真正覆盖「截止日前/当日/次日」由提交方保证；原型会执行它但不校验提交方是否诚实造数。
  3. `repro_d2s2.py` 默认数仓路径指向首批执行工作区；干净检出若无该数仓，脚本报不可用（退出码 3），原型本体与回归不依赖它。
  4. 原型判断的是「候选是否遵守声明口径」，不替代对标准答案的语义评分。

## 三、首批资产未改动核验

- 冻结评分器 `freeze_manifest.py --check`（冻结 worktree `2db3060`）：一致。
- 相对基线 `a1bbce7`，`acceptance/`、`blind_batch1/review/`、`blind_batch1/results/` 无改动；本轮仅新增 `batch2_preflight/`。
