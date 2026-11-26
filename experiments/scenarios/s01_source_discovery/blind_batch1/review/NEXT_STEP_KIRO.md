# Kiro 下一步任务 · S01 首批盲测的过程归档与结果回传

在原 Kiro Cloud 执行工作区继续。目标仓库为 `manchaohu/google-data-agent-architecture`，目标分支为 `labs/r2-s01-blind-batch1`。同步分支最新提交。正式执行已完成 8/8，原交付提交为 `55b226b75bc3c029030bd76959f56626105ec9e5`，评分冻结提交为 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。先读 [执行交付](../results/RESULTS_STATUS.md)、[原执行手册](../RUNBOOK.md) 和 [独立复核交接](README.md)。本轮复用八次正式会话，保持原盲化交付、原分配和冻结评分器。

## 一、锁分前回传执行过程

1. 找回原始会话归档和原封存分配。上一轮记录的位置为 `/projects/sandbox/.s01_run/archive` 和 `/projects/sandbox/.sessions/assignment_sealed.json`。路径有变化就查找原件。用冻结 worktree 重新运行 `python3 freeze_manifest.py --check`，核对原封存分配与公开承诺摘要，用 `results/handoff/handoff_manifest.json` 核对 8 份决策包和 8 份探查日志的 SHA-256。记录运行环境、实际命令、退出码和证据来源。缺文件时记录缺项，保留已核实的记录。
2. 将以下文件写入当前目录的 `../results/process/`，据原始日志记录真实过程：

   | 文件 | 内容 |
   | --- | --- |
   | `PROCESS_LOG.md` | 执行输入、环境、关键步骤和先后顺序，异常、重试及修复，原交付文件链接，当前验收状态 |
   | `session_process.json` | 8 条逐次记录，含会话编号、完成状态、可核实的执行时间或耗时、SQL 成功与失败次数、元数据调用、错误及重试、产物路径和哈希。模型、采样参数、token 等无法取得的字段写「不可见」 |
   | `verification.log` | 冻结、封存承诺、移交完整性校验的命令及退出码，明确标识原始记录与本轮复核。可复用冻结回放，有缺项逐项注明 |

3. 核对过程产物后提交到目标分支并推送，在远端读回确认三个文件、实际状态和 commit SHA。锁分前使用原盲化会话编号，组别、处理方式明细、原始提示词、最终回复、原始 `session_record.json` 和封存文件留在执行侧。盲化原件继续放在 `results/handoff/`。GitHub 材料须剔除凭据和无关环境信息。
4. 尚未收到独立验收方的锁分交付时，阶段一照常提交。过程日志和最终回复写清“执行 8/8，独立评分待锁定”，列出缺件和下一步依据。评分由独立验收方完成。

## 二、锁分后揭示并回传实验结果

1. 收到独立验收方的八份评分 JSON 与锁分索引后，核对八个会话编号齐全、复核完成数为 16、评分文件 SHA-256、盲化移交清单哈希和冻结提交与索引一致。索引缺失或校验不通过时保留盲态，在 `PROCESS_LOG.md` 记录具体问题。
2. 校验通过后，用原封存分配、真实会话归档和锁定评分运行现有汇总脚本。下面命令从仓库根目录执行，三项环境变量指向本轮找到的实际原件与验收方评分目录。

   ```bash
   batch_dir=experiments/scenarios/s01_source_discovery/blind_batch1
   mkdir -p "$batch_dir/results/final"
   python3 "$batch_dir/tools/summarize.py" \
     --sealed "${S01_SEALED_ASSIGNMENT:?set the original sealed assignment path}" \
     --public "$batch_dir/assignment_public.json" \
     --archive "${S01_BATCH_ARCHIVE:?set the original batch archive path}" \
     --scores "${S01_LOCKED_SCORES:?set the independently locked scores directory}" \
     --out "$batch_dir/results/final/RESULTS.md"
   ```

3. 在 `results/final/` 回传汇总报告、机器可读结果及证据索引 `result_manifest.json`、揭示与冻结复核日志 `REVEAL_CHECK.log`。报告逐次列出分组、各评分轴与失败原因、SQL 和耗时。仅比较同一数据源且实际评分质量一致的 A/B 会话，列出参与比较的会话、匹配依据和成本。按发布原因、必问覆盖、金额组、错误断言和全轴通过等明细复查脚本得到的候选比较，说明可比较样本数及重复匹配情况。无满足条件的比较时明确报告。记录样本量、计时范围、不可见的模型配置和隔离限制。
4. 在 `results/final/session_evidence/` 回传八次原始提示词、最终回复和会话过程记录的可提交版本，保留原归档摘要。有脱敏或缺项时逐项注明。探查日志链接既有移交文件。标准答案、人工审查编号映射、封存原件和密钥材料由原持有人保管。评分报告可能携带验收真值引用，在 GitHub 只公布必要评分摘要和锁分索引中的安全字段。
5. 提交并推送到同一分支，远端读回核对报告、索引和证据。最后回复两阶段的 GitHub 链接与完整 SHA、各阶段完成数、校验结果、缺项或阻塞。GitHub 交付是完成条件。
