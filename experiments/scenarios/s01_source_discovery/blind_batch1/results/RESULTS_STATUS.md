# S01 首批真实盲测 · 执行交付

执行工作树提交 `afe5d03d4096a33882772720eb0bc3b9b7146cf3`，评分冻结 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。全部 8 次正式会话完成，产物齐全。本目录只含盲化产物与逐次状态；提示词、最终回复和组别分配留在执行侧，未进入本交付。

## 一、解包与校验（KIRO_EXECUTION 第一、二节）

| 检查 | 结果 |
| --- | --- |
| 执行输入 ZIP SHA-256 | `222d6cc886e43a0840a398e727b81828a357707cba9b22d03d1a4bcda8f27e97`，与 `SHA256SUMS` 逐文件校验通过 |
| 冻结 worktree | `2db3060`，`freeze_manifest.py --check` 运行前「一致」 |
| DuckDB | 1.1.3 |
| 原封存分配 | `/projects/sandbox/.sessions/assignment_sealed.json` 存在；承诺摘要 `5e6c060f14364666e4bd8fb7d73d27fb29b10266ca8a8405339a07a76946a73f` 与 `assignment_public.json` 一致。沿用原分配，未重新生成 |
| 运行后冻结检查 | `freeze_manifest.py --check` 仍「一致」(exit 0) |

详见 [freeze_run_checks.log](freeze_run_checks.log)。

## 二、逐次完成状态

按封存的 `exec_order` 执行，每次新子会话、独立工作目录、独立 run_id 和日志。组别不在本表（留在执行侧）。SQL 次数、失败次数由探查日志统计；耗时含编排开销，仅作粗比较。完整机器可读版见 [session_status.json](session_status.json)。

| 执行序 | 编号 | 数据源 | 完成状态 | SQL 成功 | SQL 失败 | 元数据调用 | 返回行 | 耗时(s) | 模型/Token |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | D2-S4 | src_d2 | completed | 24 | 0 | 6 | 99 | 292.6 | 不可见 |
| 2 | D2-S1 | src_d2 | completed | 15 | 0 | 6 | 82 | 275.3 | 不可见 |
| 3 | D1-S2 | src_d1 | completed | 19 | 1 | 5 | 68 | 266.1 | 不可见 |
| 4 | D1-S1 | src_d1 | completed | 18 | 0 | 5 | 71 | 282.0 | 不可见 |
| 5 | D1-S3 | src_d1 | completed | 17 | 1 | 5 | 68 | 264.5 | 不可见 |
| 6 | D2-S3 | src_d2 | completed | 23 | 0 | 6 | 87 | 281.6 | 不可见 |
| 7 | D2-S2 | src_d2 | completed | 23 | 3 | 6 | 84 | 311.0 | 不可见 |
| 8 | D1-S4 | src_d1 | completed | 24 | 3 | 5 | 80 | 295.9 | 不可见 |

执行完成：8/8。产物完整（`package.json` + `probes.jsonl` 均存在且 JSON 合法、决策包格式校验通过）：8/8。无失败会话、无缺产物。

失败的 SQL 均为会话内 Agent 自行发现并重写的语法错误（多为把保留字 `rows`/`ref` 用作别名），不影响产物完整性；原始失败记录保留在探查日志中。

## 三、盲化移交

[handoff/](handoff/) 下每个编号只含 `package.json`（`strategy` 字段统一改为 `blind`）和 `probes.jsonl`。[handoff_manifest.json](handoff/handoff_manifest.json) 记录各文件 SHA-256。提示词、最终回复、`session_record.json`（含组别）未移交。

已核查：移交文件中没有组别标签（A/B）、`method_A`/`method_B` 文件名或方法段文字。注意残留的局限见第五节。

交付前预检（用冻结工具与 kit 仓库，等同验收方第一步）：8 个编号在 DuckDB 1.1.3 上回放，全部成功 SQL 结果摘要一致、元数据一致（`all_reproduced=true`）。

## 四、验收方后续（本交付不含评分）

按 `RUNBOOK.md`，验收方用独立持有的标准答案：

```bash
# 回放（kit 内含 warehouse）
python3 blind_cli.py replay --warehouse-dir <kit>/warehouse --source <src_d1|src_d2> --probes handoff/<编号>/probes.jsonl
# 生成逐条复核模板，按问题原文填 accepted/rejected
python3 score_cli.py --package handoff/<编号>/package.json --probes handoff/<编号>/probes.jsonl \
  --truth <标准答案> --world <src>=<数据文件> --review-template review_template/<编号>.json
# 复核后评分
python3 score_cli.py ... --review review/<编号>.json --require-review --require-pass --out scores/<编号>.json
python3 freeze_manifest.py --check
```

评分全部锁定后，再用 `blind_batch1/tools/summarize.py` 校验承诺摘要并揭示组别，只在质量向量相同的 A、B 运行之间比较 SQL 次数、失败次数和耗时。

## 五、局限

- **模型配置不可控也不可见。** 每次用同一类子会话和同一份提示词，但子会话的模型与采样参数未暴露给编排方，无法验证两组模型完全相同。Token 不可见。
- **隔离靠指令。** 每次新会话、独立工作目录，但文件系统共享，「不读工作目录之外」是提示词约束，不是沙箱隔离。
- **盲化有限。** `handoff` 去掉了提示词、回复和组别，决策包 `strategy` 改为 `blind`；但 B 组决策包可能自带疑点清单措辞，`probes.jsonl` 的探查目的文本也可能透露探查风格，无法清除。公开随机种子理论上可推断组别，故验收评分应只读盲化产物与独立标准答案，评分锁定后再揭示。
- **耗时含编排开销**，不是纯推理时间，仅供粗比较。
- 相对冻结 kit 的唯一一处偏差是统一追加 `PACKAGE_SCHEMA_V2_COMPLETE.md`（试跑阶段发现 kit 未自带首轮格式说明），对 A/B 两组一致。
