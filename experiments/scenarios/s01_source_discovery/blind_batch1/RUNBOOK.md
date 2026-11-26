# 正式矩阵执行手册（8 次会话）

**Kiro 从 [KIRO_EXECUTION.md](KIRO_EXECUTION.md) 开始。** 按该文件从本分支解包并校验 D1、D2 和 `confirmed_D2.txt`。原工作区封存的分配文件通过承诺校验后，按既定顺序执行 8 次正式会话。标准答案由独立验收方保管，在盲化移交后用于评分。

## 固定条件
- 代码：冻结提交 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`，用 `git worktree add --detach <目录> 2db3060` 取一份干净工作树；开始前和结束后各运行 `python3 freeze_manifest.py --check`。
- 引擎：DuckDB 1.1.3（`PYTHONPATH=/projects/sandbox/.pydeps`）。预算：每源最多 80 次 SQL，每次最多返回 20 行，由 `probe_cli.py` 强制。
- 任务卡、格式说明、补充格式说明（`PACKAGE_SCHEMA_V2_COMPLETE.md`）、提示词模板两组完全相同，只有「方法」一段不同：A 为 `method_A.md`，B 为 `method_B.md`（通用疑点清单）。
- D2 已确认的贷项税基写进 `confirmed_D2.txt`，两组共用，作为任务输入出现在提示词里。

## 每次会话（按 `assignment_public.json` 的 `exec_order` 依次执行，每次新会话、新目录）
```bash
cd experiments/scenarios/s01_source_discovery
python3 blind_batch1/tools/prepare_session.py --kit <该数据的 kit> --run-id <盲化编号> --group <A|B，查封存文件> \
    --dataset <D1|D2> --work /projects/sandbox/.sessions/<盲化编号> [--confirmed-file confirmed_D2.txt]
# 把 /projects/sandbox/.sessions/<编号>.meta/prompt.md 的全文作为新会话唯一的输入
python3 blind_batch1/tools/collect_session.py --work /projects/sandbox/.sessions/<编号> --archive blind_batch1/archive/<编号> \
    --final-response <最终回复文件> --model-config "<可见的模型配置，不可见写不可见>" --tokens "<可见则写，否则不可见>"
```
会话失败、缺产物或校验失败时，`collect_session.py` 保留原始原因，不重跑掩盖。

## 移交与验收
```bash
python3 blind_batch1/tools/handoff.py --archive blind_batch1/archive --out handoff --ids <全部已完成编号>
# 验收方，对每个编号：
python3 blind_cli.py replay --warehouse-dir <wh> --source <源> --probes handoff/<编号>/probes.jsonl
python3 score_cli.py --package handoff/<编号>/package.json --probes handoff/<编号>/probes.jsonl --truth <验收方标准答案> \
    --world <源>=<数据文件> --review-template review_template/<编号>.json
# 填 accepted / rejected 后：
python3 score_cli.py ... --review review/<编号>.json --require-review --require-pass --out scores/<编号>.json
python3 freeze_manifest.py --check
# 评分全部锁定后揭示：
python3 blind_batch1/tools/summarize.py --sealed <封存文件> --public blind_batch1/assignment_public.json \
    --archive blind_batch1/archive --scores scores --out blind_batch1/RESULTS.md
```
`summarize.py` 先校验分配的承诺摘要，再逐次汇总，只在质量向量完全相同的 A、B 运行之间比较 SQL 次数、失败次数和耗时。
