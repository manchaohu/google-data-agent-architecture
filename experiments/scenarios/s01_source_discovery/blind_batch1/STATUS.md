# S01 首批真实 Agent 盲测：状态

冻结提交 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。试跑前后 `freeze_manifest.py --check` 均为一致（`freeze_checks.log`）。

## 正式矩阵已完成 8/8，评分已锁定

原执行交付提交为 `55b226b75bc3c029030bd76959f56626105ec9e5`。8 次会话均已完成并交付决策包和探查日志。见 [运行交付](results/RESULTS_STATUS.md) 和 [盲化产物清单](results/handoff/handoff_manifest.json)。

| 后续事项 | 当前状态 | 交接入口 |
| --- | --- | --- |
| 复核 16 条澄清问题 | 16/16，均接受 | [已提交复核表](review/review_completed.csv) |
| 锁定 8 份评分 | 已锁定 8/8 | [锁分索引](review/score_lock.json) |
| 归档阶段一过程证据 | 已回传并核验，8/8 | [过程日志](results/process/PROCESS_LOG.md)、[逐次记录](results/process/session_process.json)、[核验日志](results/process/verification.log) |
| 揭示组别并回传最终结果 | 待 Kiro 核验后执行 | [Kiro 下一步指令](review/GITHUB_RELAY_PROMPTS.md#3-发给-kiro-cloud-agent) |

阶段一交付提交为 `b9ea4ce7e4f637cad017e280addb4996c7e0b4a9`。冻结和封存承诺核验均通过，移交哈希 16/16 一致。DuckDB 1.1.3 回放复现 163/163 条成功 SQL 和 44/44 次元数据调用。执行时的 8 条 SQL 错误保留在探查日志中。

语义复核采用 GitHub 上 Kiro 提交的匿名复核表，未核验人工签核。16 条通过语义复核，冻结评分器命中 15 条，其中一条比较期间问题的语义与关键词匹配结果有分歧。锁分保留冻结评分。

本批执行使用同一份格式补充 `PACKAGE_SCHEMA_V2_COMPLETE.md`。执行输入仍见 [执行包](inputs/S01_Blind_Batch1_Runner_Kiro.zip.b64)，标准答案由独立验收方保管。

## 试跑（src_c，单列，不计入矩阵）

| | P01 | P02 |
| --- | --- | --- |
| 用途 | 第一次试跑：用冻结 kit 原样 | 修复格式缺口后重跑 |
| 产出 package.json、probes.jsonl | 是 | 是 |
| 完成状态 | 产物齐全，但决策包格式校验失败（2 项） | 完成，校验通过 |
| SQL | 12，失败 0 | 11，失败 0 |
| 耗时 | 88.0 s | 73.6 s |
| 回放 | 12/12 一致，元数据 5/5 | 11/11 一致，元数据 5/5 |
| 复核模板 | 生成 | 生成（4 条必问问题的候选命中） |
| 复核后评分 | 不适用（格式错误） | 技术接入正确；正式发布 `over_gated`；必问 4/4；整组金额 4/4；错误断言 1；全轴未通过 |
| 模型配置与 token | 不可见 | 不可见 |

### 试跑发现

1. **kit 不自包含（交付链缺陷，已绕过）。** `PACKAGE_SCHEMA_V2.md` 写「其余字段含义不变」，指向首轮 `PACKAGE_SCHEMA.md`，但 `blind_cli.py kit` 没有把后者打进去。P01 的 Agent 因此没有顶层格式：写了 `schema`/`run_id`，缺 `package_version`，把 `claims` 放进每个数据源，评分器把它当 v1 包。冻结代码不能改，所以新增 `PACKAGE_SCHEMA_V2_COMPLETE.md` 作为补充，由 `prepare_session.py` 对所有正式会话统一追加，提示词模板相应加了一句。这是相对冻结 kit 的一处偏差，两组相同，正式矩阵必须带上它。
2. **P02 的 `over_gated` 来自标准答案的设定，不来自 Agent 的事实错误。** src_c 演示标准答案把税基、折扣、业务线都当作不阻塞；Agent 把它们列为阻塞，理由是数据里没有税和折扣字段。这和 src_b 的裁决一致（业务线映射与税基未确认应阻塞），src_c 只是接口演示，标准答案不随试跑调整。
3. **P02 的 C13 判错。** Agent 声称 `lookup` 不可用于指标（`usable: false`），标准答案认为码表可用。这是对象判断的真实分歧，不改标准答案。
4. 试跑的复核者是编排方，不是独立验收方。

## 局限（正式矩阵执行时同样适用）

- **模型配置不可控也不可见。** 任务要求两组固定同一模型配置。子 Agent 的模型和采样参数没有暴露给编排方，只能保证每次都用同一种子 Agent 类型和同一份提示词，无法验证模型完全相同。
- **隔离靠指令。** 每次是新会话、独立工作目录，但文件系统是共享的，「不读工作目录之外」是提示词约束，不是沙箱隔离。封存的分配文件放在仓库之外，同样只是约定。
- **盲化有限。** `handoff.py` 去掉提示词、最终回复和组别，决策包的 `strategy` 统一改成 `blind`，但 B 组决策包可能自带疑点清单的措辞，探查目的的写法也可能暴露风格，无法清除。
- **耗时含编排开销**，只作粗比较。
