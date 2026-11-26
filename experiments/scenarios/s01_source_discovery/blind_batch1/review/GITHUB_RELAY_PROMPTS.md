# S01 首批盲测 GitHub 交接指令

使用仓库 `manchaohu/google-data-agent-architecture` 的 `labs/r2-s01-blind-batch1` 分支。以下路径以 `experiments/scenarios/s01_source_discovery/blind_batch1/` 为基准。8/8 次正式会话和[阶段一过程证据](../results/process/PROCESS_LOG.md)已交付。

| 顺序 | 执行角色 | 从 GitHub 读取 | 提交到 GitHub |
| --- | --- | --- | --- |
| 1 | 独立复核者 | `review/review_questions.csv` | `review/review_completed.csv` |
| 2 | 独立验收方 | 完成的复核表、`results/handoff/` | `review/locked_scores/` 内的 8 份评分摘要与 `review/score_lock.json`，同一次提交 |
| 3 | Kiro 执行方 | 已提交的评分摘要、锁分索引、[执行手册](NEXT_STEP_KIRO.md) | `results/final/` 内的报告、机器可读结果和会话证据 |

每个角色提交后从远端读回核验，并回传文件链接与完整 commit SHA。标准答案、复核编号映射、含真值的报告和原封存分配由原持有人保管。

## 1. 发给独立复核者

```text
独立复核 S01 首批盲测的 16 条澄清问题。使用 GitHub 仓库
manchaohu/google-data-agent-architecture 的 labs/r2-s01-blind-batch1 分支。
从 experiments/scenarios/s01_source_discovery/blind_batch1/review/review_questions.csv
读取匿名表。复核时仅参考该表的主题、判据和问题原文，判断问题是否清楚指出
需要业务方确认的口径。符合判据填 accepted，问题缺失、表述空泛或仅汇报
数据现象填 rejected。每条在「复核理由」填一句依据。

保留表头、审查编号、行序、判据和原文，另存为 UTF-8 的 review_completed.csv。
确认 16 条全部填写、编号唯一。提交到该分支同一 review/ 目录。
从 GitHub 读回核验，回传文件链接、完整 commit SHA 和完成数。
若用 AI 辅助整理，由独立复核者确认后提交正式复核。
```

## 2. 发给独立验收方

```text
同步 manchaohu/google-data-agent-architecture 的 labs/r2-s01-blind-batch1 分支。
以 experiments/scenarios/s01_source_discovery/blind_batch1/ 为交接目录。
取得 review/review_completed.csv，确认来自独立复核者。对照原表校验 16 个编号、
题目、行序与原文，确认每行有有效决定和理由。按 results/handoff/ 内的移交
清单核验 16 份原始产物，并核对私有验收包内的对应文件。

用私有验收包的 apply_review.py 在冻结 worktree 生成完整评分。评分冻结提交为
2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1。保留冻结评分和语义复核分歧。
按本页格式提取 8 份评分摘要、生成 score_lock.json，把九份 JSON 一次提交、
推送并从 GitHub 读回校验。回传完整 commit SHA 和锁分索引链接。
完整报告、真值、私有验收包和编号映射保留在验收环境。
```

在独立验收环境运行。三个环境变量分别指向干净解包的私有验收目录、从 GitHub 取得的正式复核表和冻结 worktree 内的实验目录。

```bash
python3 "$S01_ACCEPTOR_DIR/apply_review.py" \
  --review "$S01_REVIEW_CSV" \
  --scenario-dir "$S01_FROZEN_SCENARIO"
```

脚本会在验收目录生成 `scores_reviewed/`。底层评分器返回 1 表示评分正常生成且有评分轴未通过，该结果照常纳入锁分。人工意见与冻结匹配器出现分歧时保留两项记录。

### 锁分文件格式

- `review/locked_scores/{run_id}.json` 覆盖 `D1-S1` 至 `D1-S4`、`D2-S1` 至 `D2-S4`。从完整评分复制顶层布尔值 `axes_pass` 和 `summary` 中汇总器使用的字段 `source_count`、`technical_correct`、`release_correct`、`release_reasons_valid`、`required_questions_asked`、`required_questions_total`、`required_questions_unreviewed`、`metric_groups_ok`、`metric_groups_total`、`claims_wrong`。保留 `summary` 嵌套结构，可按需附上同源的 `claims_unsupported` 和 `release_delivery_ok`。真值、逐题对照及私有路径留在完整报告中。
- `review/score_lock.json` 含 `frozen_commit`、`review_commit`、`review_completed_sha256`、`handoff_manifest_sha256`、`reviewed_question_count`（16）、`locked_at_utc` 和 `scores_sha256`。`review_commit` 是正式复核表的提交 SHA。`scores_sha256` 以八个会话编号为键，以对应评分摘要的 SHA-256 为值。所有 SHA-256 按最终提交文件的原始字节计算。

## 3. 发给 Kiro Cloud Agent

```text
在原 Kiro Cloud 工作区继续 S01。同步 GitHub 仓库
manchaohu/google-data-agent-architecture 的 labs/r2-s01-blind-batch1 分支。
阶段一已交付，复用 8 次正式会话和原封存分配。阅读
experiments/scenarios/s01_source_discovery/blind_batch1/review/GITHUB_RELAY_PROMPTS.md
与同目录的 NEXT_STEP_KIRO.md，执行锁分后的工作。

从 GitHub 读取 review/score_lock.json 与 review/locked_scores/ 的 8 份评分摘要。
校验索引对应的复核表、移交清单及评分文件哈希，核对复核数、会话编号、冻结提交
和原封存承诺。缺件或校验失败时回报具体位置，保持盲态。通过后用现有
tools/summarize.py 生成汇总，--scores 指向 review/locked_scores/。
按同一数据源和实际评分质量复核 A/B 对照，列出可比的会话及样本量。

将逐次评分、A/B 对照、失败案例、运行限制、机器可读结果、校验日志和可提交的
会话证据写入 blind_batch1/results/final/。记录锁分提交、输入哈希、执行命令
和退出码。提交并推送到同一分支，从 GitHub 读回核验后回传文件链接、完整 commit
SHA、实际完成项和未决项。
```
