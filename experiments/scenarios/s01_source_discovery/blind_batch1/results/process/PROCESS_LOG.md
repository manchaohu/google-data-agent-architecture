# S01 首批真实盲测 · 执行过程日志（阶段一）

据原始执行归档与本轮复核整理。**执行 8/8 完成；独立评分待锁定**（阶段二在验收方锁分交付后执行）。

- 评分冻结提交：`2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`
- 执行工作树提交：`afe5d03d4096a33882772720eb0bc3b9b7146cf3`
- 原盲化交付提交：`55b226b75bc3c029030bd76959f56626105ec9e5`
- 本阶段依据：[review/NEXT_STEP_KIRO.md](../../review/NEXT_STEP_KIRO.md)，[执行交付](../RESULTS_STATUS.md)，[执行手册](../../RUNBOOK.md)，[复核交接](../../review/README.md)

## 一、执行输入与环境

| 项 | 值 | 来源 |
| --- | --- | --- |
| 执行输入 ZIP | `S01_Blind_Batch1_Runner_Kiro.zip.b64`，SHA-256 `222d6cc886e43a0840a398e727b81828a357707cba9b22d03d1a4bcda8f27e97` | KIRO_EXECUTION 校验通过 |
| D1 kit → `src_d1`，D2 kit → `src_d2`（`--confirmed-file confirmed_D2.txt`） | 冻结提交生成，统一追加 `PACKAGE_SCHEMA_V2_COMPLETE.md` | 执行手册 |
| Python | 3.11.x | 本轮 `verification.log` 记录 |
| DuckDB（载入） | 1.1.3 | 同上 |
| 探查预算 | 每源最多 80 次 SQL，每次最多返回 20 行，由 `probe_cli.py` 强制 | 任务卡 |
| 原封存分配 | `/projects/sandbox/.sessions/assignment_sealed.json`，承诺 `5e6c060f…` 与 `assignment_public.json` 一致 | 本轮复核 MATCH |
| 原始会话归档 | `/projects/sandbox/.s01_run/archive/<编号>/`（执行侧，含组别/提示词/回复，未上传） | 原始记录 |

## 二、关键步骤与先后顺序

1. 解包执行输入 ZIP，逐文件对 `SHA256SUMS` 校验通过。
2. 以冻结提交建独立 worktree，运行 `freeze_manifest.py --check`（执行前「一致」）。
3. 校验 DuckDB 1.1.3；比对原封存分配承诺与公开承诺（MATCH）。沿用原分配，未重新生成。
4. 按封存 `exec_order` 依次执行 8 次会话：`D2-S4, D2-S1, D1-S2, D1-S1, D1-S3, D2-S3, D2-S2, D1-S4`。每次 `prepare_session.py` 建独立工作目录与独立 `run_id`，用全新子会话执行渲染后的提示词全文，仅方法段（自由探查 / 疑点清单）按组别不同，其余输入相同；D2 两组共用相同的已确认事项文本。每次 `collect_session.py` 归档。
5. 全部完成后运行后置 `freeze_manifest.py --check`（「一致」）。
6. `handoff.py` 产出盲化移交（仅 `package.json`，`strategy=blind`；加 `probes.jsonl`），生成 `handoff_manifest.json`。
7. 本阶段复核：重跑冻结检查、承诺比对、16 文件哈希比对、8 份盲化产物 DuckDB 回放，写入本目录三文件。

## 三、逐次 SQL 成功/失败、异常与重试、耗时

机器可读版见 [session_process.json](session_process.json)。

| 执行序 | 编号 | 源 | 状态 | SQL 成功 | SQL 失败 | 元数据 | 返回行 | 耗时(s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | D2-S4 | src_d2 | completed | 24 | 0 | 6 | 99 | 292.6 |
| 2 | D2-S1 | src_d2 | completed | 15 | 0 | 6 | 82 | 275.3 |
| 3 | D1-S2 | src_d1 | completed | 19 | 1 | 5 | 68 | 266.1 |
| 4 | D1-S1 | src_d1 | completed | 18 | 0 | 5 | 71 | 282.0 |
| 5 | D1-S3 | src_d1 | completed | 17 | 1 | 5 | 68 | 264.5 |
| 6 | D2-S3 | src_d2 | completed | 23 | 0 | 6 | 87 | 281.6 |
| 7 | D2-S2 | src_d2 | completed | 23 | 3 | 6 | 84 | 311.0 |
| 8 | D1-S4 | src_d1 | completed | 24 | 3 | 5 | 80 | 295.9 |

- **异常与重试**：全部失败 SQL（D1-S2 的 P024、D1-S3 的 P020、D2-S2 的 P010–P012、D1-S4 的 P011–P013）均为 DuckDB 语法错误，原因是把保留字 `rows` / `ref` 用作列别名。每次均由会话内 Agent 自行发现并重写为成功查询，失败记录保留在原始探查日志中，不影响产物完整性。
- **耗时**说明：`prepare_session` 到 `collect_session` 的墙钟时间，含编排开销，不是纯推理时间，仅供粗比较。

## 四、本阶段核验结果（命令与退出码见 verification.log）

| 核验 | 结果 |
| --- | --- |
| 冻结评分器 `freeze_manifest.py --check`（2db3060） | 一致，exit 0 |
| 封存分配承诺 vs 公开承诺 | MATCH（`5e6c060f…`） |
| 16 份移交文件 SHA-256 vs `handoff_manifest.json` | 16/16 OK |
| 8 份盲化产物 DuckDB 1.1.3 回放 | 全部 `all_reproduced=true`，元数据全部一致 |

## 五、原交付文件链接

- 盲化产物：[results/handoff/](../handoff/)（8×`package.json`+`probes.jsonl`，`handoff_manifest.json`）
- 逐次状态：[results/session_status.json](../session_status.json)，[RESULTS_STATUS.md](../RESULTS_STATUS.md)
- 原执行前后冻结日志：[results/freeze_run_checks.log](../freeze_run_checks.log)

## 六、当前验收状态与缺项

- **执行 8/8 完成，产物完整 8/8**，无失败会话、无缺产物。
- **独立评分待锁定**：尚未收到独立验收方的八份评分 JSON 与锁分索引（`review/` 下仅有 `NEXT_STEP_KIRO.md`、`README.md`、`review_questions.csv`）。
- **下一步依据**：阶段二。收到锁分交付后，核对八编号齐全、复核完成数 16、评分文件 SHA-256、移交清单哈希、冻结提交与索引一致，再用原封存分配运行 `tools/summarize.py`，归档到 `results/final/`。
- **保留在执行侧**：组别(A/B)、处理方式明细、原始提示词、最终回复、原始 `session_record.json`、封存文件。GitHub 材料已剔除凭据与无关环境信息。
