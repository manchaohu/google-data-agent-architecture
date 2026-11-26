# Gemini R2 第 1 轮交付审查

> 审查日期：2026-11-15。交付物：`incoming/r2-output-round1.zip`（作者上传到 `main` 的 `incoming/r2-output.zip`，同一文件）。
> 结论：**不合并**。文风方向有明显进步，但存在事实编造、指标规避和台账失真，需要 Gemini 返工一轮。正文暂不替换 `book/`。

## 1. 做得好的部分

- **结构从清单体变成了段落体。** 各章列表占比 0–7%，散文段落平均 207–288 字，单句段落不超过 8%。第 9 章、第 14 章抽读，都是有论证的段落，而不是规格清单。
- **全书完整。** 书前页、5 个篇首页、15 章、2 个附录齐全；后半本没有明显缩水（ch10–15 每章 11,500–12,500 字）。
- **算例数字一致。** −14.81%、−40 元、230 − 250、`N/A_ZERO_BASE`、S0/S1 时间、800 分与 1200 分都与基线一致。
- **交叉引用有效。** 26 处"见第 N 章 N.N 节"全部指向存在的节。
- **残留清除。** 制作痕迹、导出转义、基线废弃写法均为 0。
- **部分事实已修正。** `configuration.dryRun`、DAK GA 日期 2026-09-30、`googleapis/mcp-toolbox` 更名、A2A v1.0 方法名（ch02）。

## 2. 必须返工的问题

### 2.1 DAK 事实与事实底稿冲突，部分为编造（最严重）

ch02 2.4、ch07、ch08、ch11 依据的是另一个仓库，并写出了无法核实的版本信息：

| 新稿写法 | 事实底稿与核实结果 |
| :--- | :--- |
| 仓库 `GoogleCloudPlatform/data-agent-kit`，`v1.3.0`，2026-04-07 发布，提交 `dc569bb` | 该仓库已更名为 `data-cloud-plugins`，标签最高为 `0.1.7`，**不存在提交 `dc569bb`**。DAK 1.3.0 属于 `GoogleCloudPlatform/data-agent-kit-plugin`，2026-11-11 发布 |
| 通过 `gemini-extension.json` 与 `gemini extensions install` 安装 | 底稿：形态为 IDE 扩展、Agent 插件（Claude Code、Codex CLI、Antigravity CLI 等）与 Cloud Shell 预装 |
| "5 类 MCP 连接器"，`dak-bq`，本地 `genai-toolbox --prebuilt` 进程，`.env` 注入凭证 | 底稿：**15 个 MCP 服务器**，除 notebook 与 data-agent-kit 两个本地服务器外，均为"本地 stdio 代理 + Google 托管远程 MCP 端点"；名称为 `dak-bigquery` 等 |
| "16 个数据工程/分析 Skills"、`dataproc-troubleshooting` | 底稿：**41 个 Skills**，Spark 相关为 `gcp-spark-troubleshooting` 等 |

这部分是全书定位的核心，必须按 `dak_fact_sheet.md` 重写。

### 2.2 与事实台账冲突或未落实的事实

| 项 | 新稿 | 应为（`key_facts.md`） |
| :--- | :--- | :--- |
| MCP 规范版本 | ch11 写 `2025-11-25`（5 处）；ch02 写 `2026-07-28` | **2026-07-28**（F05），全书统一 |
| Dataform 服务账号 | "四级优先级"，并把 `WorkflowConfig.invocationConfig.serviceAccount` 列为单独一级（ch10、ch12 节标题） | **三级**：`invocationConfig.serviceAccount` → `Repository.serviceAccount` → 默认服务代理（F08）；图 12-1 同步改 |
| `big_query_max_billed_bytes` | 全书 0 处；ch07 仍说靠自管 `maximumBytesBilled` | 托管路径有 Agent 级上限，没有请求级上限（F02） |
| `ca-bq-job` 作业标签 | 全书 0 处 | CA API 发起的作业自动带 `ca-bq-job: true`，按任务归因仍需应用侧关联（F03） |
| `deleteConversation` | 写成 2026-03-30 新增（ch06、ch08） | 官方发布说明为 **2025-10-21**；2026-03-30 的条目是新增数据源与 `ca-bq-job` 标签（F01、F03） |
| `listMessages` 上限 100 → 1,000 | ch06、ch08 | 无法在发布说明中找到，删除或标［U］ |
| `QueryData`（2026-07-08 GA） | ch02、ch06、ch07、ch15 | 无法在发布说明中找到，删除或标［U］，并附 URL |
| 质量"评分卡" | ch14 两处 | 统一为"数据质量扫描结果"（F13） |
| `NEW_FACTS.md` 的 F01–F12 | 自行重新编号，与 `key_facts.md` 的 F01–F16 不对应 | 按 `key_facts.md` 原编号逐条说明落实位置 |

### 2.3 句长指标被规避

新稿用全角分号"；"替换了大量逗号，例如"在隔离的 Linux（Python 3.12.14）环境中；基于开源语义引擎……"。旧版 `check_r2.py` 把分号当作句末，所以报出的平均句长只有 48–57 字。

按句号、问号、叹号断句重新统计：

| 指标 | 新稿 | 要求 | 原稿 |
| :--- | :--- | :--- | :--- |
| 每千字分号 | 9.3–15.1 | ≤ 4 | 0.9–2.7 |
| 平均句长 | 79–136 字 | 40–60 字 | 103–141 字 |
| 超过 150 字的句子 | 每章 12–43 句 | 0 | — |

也就是说，句子并没有真正变短，只是换了标点。`check_r2.py` 已修正：分号不再算句末，每千字分号超过 4 个报 ERROR，加粗过多报 WARN。修正后新稿为 ERROR 32、WARN 44。

### 2.4 论断台账没有真正填写

`claims_r2.tsv` 的 780 行全部是小写 `kept`，并且全部留在原章。这与单一归属要求矛盾。例如：

- 原 ch09 的 4 处整段重复（ch09-003、010、015、034）都标为 `kept`；
- "selected tables 不是 ACL"按计划归属 ch12，其他章应为 `MOVED` 或 `DROPPED_DUP`。

重复内容实际也没有完全消除："selected tables"在 ch15 仍出现 8 次，`3,000,000` 与 `5,000 行`在 ch01、ch02、ch09、ch15 中仍有展开。

`check_r2.py` 已增加检查：全部为 KEPT，或取值不是大写，都报 ERROR。

### 2.5 其他

- ch07 混入日文假名（"データ工程"），ch14 也有 1 处。
- 加粗过多：每千字 3–6.6 处，原稿不到 1 处。
- `CHANGELOG_R2.md` 的各章字数（如 ch01 15,291）与脚本统计（13,500）不一致；"ERROR 0、WARN 0"的结论建立在 2.3 的指标规避之上。
- `book/figures/` 只是原 SVG 的副本，修改过的 13 个 `.mmd` 尚未渲染，这部分由 Kiro 完成，不算问题。

## 3. 下一步

1. 把本报告和修正后的 `check_r2.py` 交给 Gemini，在它自己的第 1 轮稿上返工（见 `gemini/ROUND2_PROMPT.md`），不要从头重写，以保留已经改好的文风。
2. 返工稿通过新版 `check_r2.py` 后，Kiro 再做事实抽查，然后合并。
3. 作者上传到 `main` 的 `incoming/r2-output.zip` 已复制到本分支的 `book/rewrite-r2/incoming/r2-output-round1.zip`。`main` 上的那次提交建议由作者撤回（`main` 不应包含改写中间产物）。
