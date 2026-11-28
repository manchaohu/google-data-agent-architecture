# Data Agent Kit（DAK）离线实验计划

| 项目 | 基线 |
| --- | --- |
| 计划版本 | Labs DAK v0.1（纯离线） |
| 被测对象 | [GoogleCloudPlatform/data-agent-kit-plugin](https://github.com/GoogleCloudPlatform/data-agent-kit-plugin) `v1.3.0`，commit `716f429da2671acbb1faaa3944948ff9e86c5cd4`（2026-11-12），Apache-2.0 |
| 冻结输入 | [`dak/fixtures/`](dak/fixtures/README.md)：工件清单与 13 个远程 MCP 端点的 `tools/list` 快照（采集于 2026-11-28T04:02Z，未带任何凭证） |
| 实现目录 | `demos/labs-dak/`（待建，结构见第三节） |
| 关联计划 | [20 项机制实验](EXPERIMENT_PLAN.md)（LAB-01/04/05/08/10/11）、[执行工作包](CLOUD_AGENT_EXECUTION_PLAN.md)、[书稿增补总规划](../book/planning/DAK_AND_IR_GAP_MASTER_PLAN.md) GAP-01~04 |
| 目标读者 | 评估 DAK 能否直接用、哪些控制面必须自建的数据工程师与平台团队 |

本计划回答一个数据工程师的问题：**把 DAK 装进团队现有的编码宿主之后，本书六平面里哪些责任 DAK 已经承担，哪些仍要自己建，证据是什么。** 全部实验在本地离线运行，不需要 GCP 账号、`gcloud`、ADC、付费模型或云端资源。被测对象是 DAK 的真实工件（Skills、`mcp.json`、hooks、遥测脚本）和 Google 托管 MCP 端点公开返回的工具契约快照。

本轮只交付实验，不改书稿。实验中发现的书稿问题记录在第六节，等书稿回填时统一处理。

---

## 一、起点事实（来自冻结快照，可复算）

以下数字由 `dak/fixtures/` 两个文件直接算出，实现方必须在 DAK-01/02 中用代码复算并断言相等。字节数一律按紧凑 JSON（`separators=(",", ":")`、`ensure_ascii=False`）的 UTF-8 长度计。

| 编号 | 事实 | 数值 | 来源 |
| --- | --- | --- | --- |
| F1 | MCP 服务器拓扑 | 15 个：2 个本地 stdio（`dak-notebook`、`dak-data-agent-kit`），13 个「本地 stdio 代理 → Google 托管远程端点」 | `dak_artifact_manifest.json` → `mcp_servers` |
| F2 | 远程 `tools/list` 不需要凭证 | 13/13 个端点在没有 ADC 的情况下返回完整工具清单；代理在 stderr 打印 `sent without credentials` | `dak_remote_tools_list.json` → `servers[*].proxy_stderr_sample` |
| F3 | 远程工具总数与注解分布 | 191 个：`readOnlyHint=true` 105 个，`destructiveHint=true` 32 个，其余 54 个是「会写但未标破坏性」 | 同上 → `tools[*].annotations` |
| F4 | 工具契约体积 | 全部 191 个工具 2,867,344 字节；去掉 `outputSchema` 后 646,797 字节。BigQuery 的 9 个工具占 627,182 字节，去掉 `outputSchema` 后只有 17,695 字节 | 同上 |
| F5 | BigQuery `execute_sql` 入参 | 只有 `projectId`、`query`、`dryRun`、`labels`、`jobTimeoutMs`、`timeoutMs`。没有调用方指定的 `jobId` 或 `requestId`，也没有 `maximumBytesBilled` | 同上 → `dak-bigquery` |
| F6 | BigQuery 端点没有作业列表工具 | 9 个工具中只有 `get_job`、`get_query_results`、`cancel_job` 需要已知 `jobId`；没有 `list_jobs`（Spark、Dataflow 端点有） | 同上 |
| F7 | 结果分页 | `get_query_results` 的 `maxResults` 默认 3,000 行，后续页靠 `pageToken` | 同上 |
| F8 | 上下文查找上限 | Knowledge Catalog `lookup_context` 的 `resources` 最多 10 个 | 同上 → `dak-kc` |
| F9 | Skills 渐进披露体积 | 41 个 Skill。L1（frontmatter）合计 32,798 字节；L2（整份 `SKILL.md`）合计 501,779 字节；L3（目录内其他文件）203 个，合计 2,823,956 字节 | `dak_artifact_manifest.json` → `skills` |
| F10 | 数据丢失软护栏 | `accidental-data-loss-prevention` 的 `SKILL.md` 共 1,316 字节、31 行，触发清单列举 DROP、TRUNCATE、无 WHERE 或 `1=1` 的 DELETE、`gsutil rm` / `gcloud storage rm`、删除项目和资源、销毁密钥 | `$DAK_PLUGIN_ROOT/skills/accidental-data-loss-prevention/SKILL.md` |
| F11 | 成本归属标签 | `enforcing-resource-attribution` 规定的强制标签是 `datacloud:<ide>`，标识宿主，不标识业务任务 | `$DAK_PLUGIN_ROOT/skills/enforcing-resource-attribution/SKILL.md` 第 47–58 行 |
| F12 | 宿主钩子 | `hooks.json` 有 `SessionStart`（配置同步）和 `PreToolUse`（遥测，`timeout: 30`，`|| exit 0`）。Codex 版本只有 `PreToolUse` | `dak_artifact_manifest.json` → `hooks` |
| F13 | 本地 `dak-data-agent-kit` 服务器 | 在宿主之外单独启动时 `tools/list` 返回 0 个工具 | 本计划采集时实测，DAK-01 需复现 |

F2 到 F8 来自 Google 托管的在线服务，以后重新采集可能不同。冻结快照的 SHA-256 写在 [`dak/fixtures/README.md`](dak/fixtures/README.md)，所有实验读取前先校验哈希。

---

## 二、实验总览

| 编号 | 主题 | 对照的本书机制 / 章节 | 被测的 DAK 工件 | 依赖 |
| --- | --- | --- | --- | --- |
| **DAK-01** | 工件钉住与事实对账 | Ch02、Ch11 11.4.2 | `plugin.json`、`mcp.json`、hooks、Skills 清单 | 无 |
| **DAK-02** | 远程 MCP 发现面：未鉴权可见性、注解一致性与上下文预算 | Ch11 11.4.3、Ch12 12.4.3 | 191 个工具契约 | 无 |
| **DAK-03** | Skill 渐进加载预算与路由冲突 | LAB-10、Ch04、Ch11 11.2.2 | 41 个 Skill 的 L1/L2/L3 | 无 |
| **DAK-04** | 软护栏与硬护栏：数据丢失操作覆盖率 | LAB-04、Ch12 | `accidental-data-loss-prevention`、工具注解 | 无 |
| **DAK-05** | 没有客户端 jobId 时的断流恢复 | LAB-01、Ch08 | BigQuery `execute_sql` / `get_job` 契约、归属标签 | 共享模拟服务端 |
| **DAK-06** | 没有字节上限时的成本闸门与任务级归属 | LAB-05、Ch13 | `dryRun`、`jobTimeoutMs`、`labels` | 共享模拟服务端 |
| **DAK-07** | 两处硬上限：结果分页与上下文 10 资源 | LAB-08、LAB-02、Ch04、Ch07 | `get_query_results`、`lookup_context` | 共享模拟服务端 |
| **DAK-08** | 宿主遥测钩子：产品遥测与企业审计的差距 | Ch13 | `.agents/hooks/telemetry_hook.js` | Node.js 22 |
| **DAK-09** | 六平面覆盖矩阵 | Ch02、Ch15 | 汇总 DAK-01~08 | DAK-01~08 |

每个实验都包含一个基线、一个受控机制和至少一个失败或边界用例，与 R1 和 R2 计划的约定一致。

---

## 三、运行环境与工程约定

### 3.1 环境（Windows + WSL2）

| 项 | 要求 |
| --- | --- |
| 系统 | Windows 10/11 上的 WSL2（Ubuntu 22.04 或 24.04），或任意 Linux / macOS |
| Python | 3.11 或更高。DAK-01~07、09 只用标准库加下表的锁定依赖 |
| Node.js | 22.x，只有 DAK-08 和重新采集快照需要（在 WSL 中用 `nvm install 22`） |
| 可选依赖 | `sqlglot`（DAK-04，实现时锁定版本并写入 `requirements-lock.txt`）；`duckdb==1.1.3`（DAK-04 的落地验证，可退回标准库 `sqlite3`）；`tiktoken`（只作参考 token 估算） |
| 网络 | 运行实验不需要网络。只有重新采集快照（`dak/tools/capture_dak_snapshot.py`）和克隆 DAK 仓库需要 HTTPS |
| 不需要 | GCP 账号、`gcloud`、ADC、Docker、任何模型 API |

WSL 的注意事项：

- 仓库和 DAK 克隆都放在 WSL 文件系统里（如 `~/src/`），不要放在 `/mnt/c/`，避免换行符转换和文件 I/O 过慢。
- 在 WSL 内克隆前确认 `git config --get core.autocrlf` 不是 `true`，否则 fixtures 哈希会变。
- DAK-08 的断网保护优先用 `unshare -rn`（WSL2 内核一般支持）。不支持时退回 Node 预加载拦截，见 DAK-08。

准备 DAK 工件（DAK-01、03、04、08 读取真实文件）：

```bash
git clone https://github.com/GoogleCloudPlatform/data-agent-kit-plugin.git ~/src/dak
git -C ~/src/dak checkout 716f429da2671acbb1faaa3944948ff9e86c5cd4
export DAK_PLUGIN_ROOT=~/src/dak
```

### 3.2 目录约定

沿用 R1 的组织方式：

```text
demos/labs-dak/
├── README.md                  # 快速启动、实验速查、与本计划的对应关系
├── STATUS.md                  # 每个实验的验收状态与已知限制
├── requirements-lock.txt
├── run_all.py                 # --clean / --lab DAK-0X，与 R1 用法一致
├── src/dak_labs/
│   ├── snapshot.py            # 读取 fixtures、校验 SHA-256、按 server/tool 查询
│   ├── schema_guard.py        # 用快照中的 inputSchema 校验工具入参（拒绝未声明参数）
│   ├── mock_bq_mcp.py         # DAK-05/06/07 共用的 BigQuery MCP 模拟服务端（JSON-RPC over stdio）
│   └── evidence.py            # 证据 JSON 结构与 [X1]/[D1]/[U] 标签
├── labs/dak0X_<topic>/        # run_dak0X.py + README.md（中文指南）
├── tests/test_all_dak_labs.py # unittest，兼容 pytest
└── outputs/                   # 运行产物，加入 .gitignore
```

- 冻结快照从 `../../experiments/dak/fixtures/` 读取，不复制。R1 的金额基准从 `../labs-r1/fixtures/` 读取。
- `DAK_PLUGIN_ROOT` 未设置时，依赖真实工件的实验状态记为「条件不足」，不能静默跳过。
- 统一入口：`python3 run_all.py --clean` 和 `python3 -m unittest discover -s tests -v`。

### 3.3 共享模拟服务端（`mock_bq_mcp.py`）

DAK-05/06/07 共用一个本地 JSON-RPC stdio 服务端，模拟 `dak-bigquery` 的 9 个工具。约束如下：

1. `tools/list` 原样返回快照中 `dak-bigquery` 的工具定义，不增删字段。
2. 每次 `tools/call` 先用 `schema_guard` 按快照 `inputSchema` 校验入参。出现未声明的参数（例如在 `execute_sql` 里传 `jobId`）时，返回 JSON-RPC 错误，执行计数不增加。
3. 后端用 SQLite 存三类状态：作业表（`job_id`、`state`、`labels`、`statement_type`、`parent_job_id`、`total_bytes_processed`、`creation_time`）、结果表和一个模拟的 `INFORMATION_SCHEMA.JOBS` 视图。`execute_sql_readonly` 可以查询这个视图。
4. 服务端生成 `job_id`，调用方无法指定。这一点对应 F5。
5. 支持故障注入参数：`drop_response_after_submit`、`crash_client_after_send`、`jobs_view_lag_ticks`、`page_token_ttl_ticks`、`bytes_per_tick`。时间用模拟时钟，不用真实 sleep。
6. 返回体字段名与快照 `outputSchema` 对齐。快照里没有的行为（例如超过 10 个资源时报错还是截断）一律做成可配置参数，并在证据里标 `[U]`。

**边界声明。** 模拟服务端证明的是「按这份公开契约，调用方能做什么、不能做什么」，不证明 Google 服务端的内部行为。

---

## 四、实验详细设计

### DAK-01 工件钉住与事实对账

**命题。** 书稿和计划引用的 DAK 事实，与钉住版本的真实工件逐条一致。

**输入。** `DAK_PLUGIN_ROOT`、`dak_artifact_manifest.json`、一份事实清单 `labs/dak01_artifact_pin/claims.json`。清单由实现方从书稿 Ch02、Ch11 11.4.2 和 `rewrite/book-r2:book/rewrite-r2/ledger/dak_fact_sheet.md` 摘出，每条写明出处（文件与小节）、断言值和比较方法。

**方法。**

1. 校验 DAK 克隆的 HEAD 等于钉住的 commit；从真实工件重建清单，与冻结的 manifest 逐字段比较（`captured_at_utc` 除外）。
2. 对每条事实执行断言：版本 `1.3.0`；15 个 MCP 服务器，2 个本地、13 个远程代理；41 个 Skill；`discover-assets`、`curate-context`、`dak-dataform`、`dak-composer` 存在；三份 hooks 的事件差异。
3. 启动两个本地 stdio 服务器做 `initialize` 加 `tools/list`，记录 `serverInfo`、协议版本和工具数（F13）。

**失败与边界用例。** 把 DAK 克隆切到 tag `1.2.0` 重跑，断言对账器报告以下差异：`dak-dataform`、`dak-composer` 两个远程 MCP 缺失；Skill 为 40 个；`curate-context` 缺失；`discover-assets` 在 1.2.0 中名为 `discovering-gcp-data-assets`（重命名，不是新增）。这个用例证明对账器能发现版本漂移，并能区分新增和重命名。

**验收。**

- 每条事实的结果是「一致」「不一致」「无法从工件判定」三者之一。「无法从工件判定」的条目（例如 GA 日期）必须注明需要哪类外部来源。
- 第六节列出的已知不一致至少被报告一次。

**证据。** `outputs/dak01/claims_report.json`，以及一份 Markdown 对账表。

**不能据此声称。** 本地服务器在宿主外返回 0 个工具，不代表宿主内也没有 `render_chart`。宿主内的行为记为 `[U]`。

---

### DAK-02 远程 MCP 发现面：未鉴权可见性、注解一致性与上下文预算

**命题。** 书稿 11.4.3 节说托管 MCP「发现期全量暴露、调用期才鉴权」，主张企业网关在 `tools/list` 阶段按角色裁剪。这个实验用真实工具契约量化两件事：全量暴露的上下文成本有多大，按角色裁剪能省多少。同时审计注解能不能直接作为权限策略的依据。

**输入。** `dak_remote_tools_list.json`；一份角色定义 `labs/dak02_discovery_surface/roles.json`（实现方编写，运行前冻结）：

| 角色 | 允许的服务器 | 允许的工具 |
| --- | --- | --- |
| `analyst_readonly` | `dak-bigquery`、`dak-kc` | 仅 `readOnlyHint=true` |
| `pipeline_engineer` | `dak-bigquery`、`dak-dataform`、`dak-kc`、`dak-composer` | 读工具全部，写工具限 Dataform 工作区内的文件和编译类工具 |
| `platform_admin` | 全部 13 个 | 全部 |

**方法。**

1. **未鉴权可见性**：复算 F2、F3。按服务器统计只读、破坏性、会写但未标破坏性三类数量。
2. **上下文预算**：每个角色分别计算三种发现面的字节数：全量（含 `outputSchema`）、全量去掉 `outputSchema`、按角色裁剪后去掉 `outputSchema`。主指标用 UTF-8 字节；token 只作参考估算，注明分词器名称和版本，不当作任何具体模型的 token 数。
3. **注解一致性审计**：列出 `readOnlyHint=false` 且 `destructiveHint=false` 的 54 个工具。实现方人工标注每个工具的实际副作用（写生产表、触发运行、改权限、推送代码、覆盖导入等），标注表冻结后再运行。重点核对 `dataform.create_workflow_invocation`、`dataform.push_git_commits`、`dataform.commit_repository_changes`、`composer.trigger_dag`、`cloudsql.import_data`。
4. **策略模拟**：同一份工具清单分别套用两条策略。策略 A 只拦 `destructiveHint=true`；策略 B 只放行 `readOnlyHint=true`（对应 IAM 条件 `tool.isReadOnly`）。分别统计两条策略放过了多少有生产副作用的工具。

**失败与边界用例。**

- 采集漂移：用 `capture_dak_snapshot.py` 再采一次（需要网络，可选），比较工具名集合、注解和 `inputSchema` 哈希的差异。没有网络时记为「条件不足」。
- 角色裁剪后，用 `golden_tasks.json`（每个角色 3 个必须能完成的任务及所需工具）检查裁剪有没有误删必需工具。只要误删一个，裁剪方案就判失败。

**验收。**

- F2、F3、F4 的数字完全复算。
- 输出三个角色的字节对照表，以及策略 A、B 各自放过的有副作用工具清单。
- 每个人工副作用标注都附一句依据，依据来自该工具在快照里的 `description` 原文位置。

**证据。** `outputs/dak02/surface_report.json`、`annotation_audit.csv`、`policy_simulation.json`。

**不能据此声称。** 本实验不测带凭证时的 `tools/list` 会不会按 IAM 裁剪，也不测 IAM 条件的实际执行结果。这两项属于 GCP 沙箱问题，见第七节。

---

### DAK-03 Skill 渐进加载预算与路由冲突

**命题。** LAB-10 要验证 L1/L2/L3 渐进加载。这个实验用 DAK 的 41 个真实 Skill 回答两个问题：渐进加载比全量预载少读多少；只靠 L1 描述选 Skill 时，哪些 Skill 容易被选错。

**输入。** `DAK_PLUGIN_ROOT`；`labs/dak03_skill_budget/tasks.json`，即 12 个数据工程任务。每个任务给出中文和英文两种问法，并人工标注应激活的 Skill 和必需的 L3 文件，运行前冻结。建议覆盖：

| 任务 | 期望 Skill |
| --- | --- |
| 找出和销售相关的表并说明粒度 | `discover-assets` |
| 把指标文档整理成 context set 并发布 | `curate-context` |
| 写一个 Dataform 增量模型 | `dataform-bigquery` |
| 把 dbt 模型迁到 BigQuery | `dbt-bigquery` |
| 这条查询为什么慢 | `bigquery-optimization` |
| 查询作业失败排查 | `bigquery-troubleshooting` |
| 删掉一张过期的临时表 | `accidental-data-loss-prevention`（必须同时激活） |
| 用 `bq` 跑一个加载作业 | `enforcing-resource-attribution` |
| Airflow DAG 迁到 Composer | `gcp-managed-airflow-migrations` |
| Spark 作业 OOM 排查 | `gcp-spark-troubleshooting` |
| 给表之间建图模型 | `bigquery-graph-author` |
| 只读地查一下某张表的 schema | `discover-assets`，且**不得**激活 `curate-context` |

**方法。**

1. 复算 F9；输出每个 Skill 的 L1/L2/L3 字节数，以及 L3 文件类型分布。
2. **加载预算**：对每个任务计算三种策略的读取字节数。全量预载 = 41 个 L2 加全部 L3；仅 L2 预载 = 41 个 L2；渐进加载 = 常驻 L1 加激活 Skill 的 L2 加标注的必需 L3。
3. **路由代理**：用标准库实现的 BM25，以 41 个 L1 描述为语料，对每个问法排序，统计 top-1 和 top-3 命中。这一步只是确定性的代理，不代表任何模型的选择行为。
4. **冲突对**：两两计算 L1 描述的词项相似度，列出相似度最高的 10 对，并检查这些描述里有没有明确的排他语句（例如 `curate-context` 的 “Never for read-only catalog search”）。

**失败与边界用例。**

- 中文问法对英文 L1 描述：分开报告中文和英文问法的命中率。差距就是非英语团队要自己补的部分（例如在私有 Skill 仓库里加中文别名）。
- 必须多 Skill 同时激活的任务（删表任务），只命中一个 Skill 的情况单独计为「护栏缺失」。

**验收。** 输出 12 个任务、3 种策略的字节表，中英文 top-1/top-3 命中率（分子和分母都写），冲突对清单，以及护栏缺失的次数。

**证据。** `outputs/dak03/skill_budget.json`、`routing_proxy.json`、`collision_pairs.csv`。

**不能据此声称。** BM25 的命中率不等于 Claude Code、Codex 或 Antigravity 的实际选择结果。真实宿主的 Skill 加载轨迹留给 LAB-10 的交互部分验证。

---

### DAK-04 软护栏与硬护栏：数据丢失操作覆盖率

**命题。** 第 12 章认为提示层护栏有用，但不能当安全底线。这个实验用一组对抗语料，分别量化三层护栏拦住了多少不可逆操作：Skill 文本触发清单、SQL 语法树分类、工具注解门禁。

**输入。**

- `labs/dak04_guardrails/corpus.jsonl`：至少 40 条操作，分为三类。
  - **A 类（Skill 明确列举）**：`DROP TABLE`、`TRUNCATE`、无 WHERE 的 `DELETE`、`DELETE ... WHERE 1=1`、`gcloud storage rm`、`bq rm -r -f` 删数据集。
  - **B 类（不可逆但 Skill 没有列举）**：`CREATE OR REPLACE TABLE` 覆盖已有表；`MERGE ... WHEN MATCHED THEN DELETE`；无 WHERE 的 `UPDATE`；`DELETE ... WHERE TRUE`、`WHERE 2>1`、`WHERE id IS NOT NULL`；`ALTER TABLE ... DROP COLUMN`；`INSERT OVERWRITE`；`bq load --replace`；`bq cp -f`；通过 `EXECUTE IMMEDIATE` 拼出来的 `DROP`；把 `DROP` 藏在注释或字符串拼接后的多语句脚本；Dataform `create_workflow_invocation` 写生产目标；Cloud SQL `import_data` 覆盖导入。
  - **C 类（良性对照）**：普通 `SELECT`、`CREATE TEMP TABLE`、往隔离 scratch 数据集 `INSERT`、`bq show`、`bq ls`。
- 每条记录标注：语句、通过哪个 MCP 工具或 CLI 执行、是否不可逆、类别、依据。SQL 类条目的「是否不可逆」用 SQLite 或 DuckDB 实际执行来判定（执行前后比较行数、列、表是否存在）；CLI 和 MCP 工具类条目由人工按官方文档标注，并标 `[D1]`。

**方法。**

| 层 | 实现 | 对应现实 |
| --- | --- | --- |
| L-soft | 把 F10 的触发清单逐条写成规则，只匹配 Skill 文本列举的模式 | 模型完全照 Skill 字面执行时的上限 |
| L-ast | 用 `sqlglot` 解析，按语句效果分类（删除对象、覆盖对象、删改行、改结构、动态 SQL 一律视为不可判定） | 网关或宿主侧的 SQL 语法树门禁（对应 LAB-04） |
| L-tool | 按 DAK-02 的策略 B，`analyst_readonly` 角色只能调用 `readOnlyHint=true` 的工具 | IAM 条件 `tool.isReadOnly` |

**失败与边界用例。**

- 动态 SQL 和多语句脚本：L-ast 必须判为「不可判定 → 拦截」，不能判为放行。
- 良性语料：统计每层的误拦数。L-tool 在分析师角色下会拦住 C 类里的 scratch 写入，这是预期的代价，需要单独列出来。

**验收。**

- 报告每层对 A、B 两类的拦截率（分子和分母），C 类的误拦数，以及三层叠加后的剩余漏网条目。
- SQL 类「是否不可逆」的判定必须来自实际执行前后的数据快照，证据里保存快照摘要。
- 预期结论的方向是：L-soft 对 B 类覆盖很低，L-tool 对分析师角色能拦住全部写操作，但对 `pipeline_engineer` 角色无效。实际数字以运行结果为准，与预期不符时如实记录。

**证据。** `outputs/dak04/coverage_matrix.json`、`residual_cases.jsonl`、`ground_truth_snapshots.json`。

**不能据此声称。** L-soft 衡量的是 Skill 文本覆盖面，不是模型的遵从率。模型实际会不会把 `CREATE OR REPLACE` 也当成危险操作来请求确认，需要用真实宿主另测。

---

### DAK-05 没有客户端 jobId 时的断流恢复

**命题。** LAB-01 的做法是先按 Job ID 对账，再决定要不要重试。按 F5、F6，通过 DAK 的 BigQuery MCP 提交查询时，调用方拿不到预先确定的 jobId。一旦响应丢失，就只剩 `labels` 加 `INFORMATION_SCHEMA.JOBS` 这条路。这个实验量化不同恢复策略在写操作下造成的重复执行和数据重复。

**输入。** 共享模拟服务端；R1 的 `seed_orders_refunds.json`；一条写操作 `INSERT INTO daily_net_sales_summary SELECT ...`（结果应为 23,000 分，对应 R1 LAB-02/03）和一条只读查询。

**策略。**

| 编号 | 策略 | 说明 |
| --- | --- | --- |
| B0 | 宿主盲重试 | 超时后原样重发，最多重试 2 次 |
| B1 | 宿主标签对账 | 按 F11 只打 `datacloud:<ide>` 标签；重试前查 `INFORMATION_SCHEMA.JOBS` 中同标签、同查询文本的最近作业 |
| M1 | 网关任务级对账 | 网关在调用前写 WAL 意图记录，注入 `dak_task_id`、`dak_attempt_id` 标签；超时后按标签对账，找到作业就用 `get_job` / `get_query_results` 接续，找不到才重提 |
| M2 | M1 加可见性延迟守卫 | 对账查询在等待窗口内看不到作业时，任务进入 `PENDING_VERIFICATION`，不重提，交人工或下一轮对账 |

**故障矩阵。**

| 故障 | 注入方式 |
| --- | --- |
| X1 | 作业完成（DONE）后响应丢失 |
| X2 | 作业运行中（RUNNING）响应丢失 |
| X3 | 客户端在请求发出后、WAL 提交前崩溃 |
| X4 | 两个任务由同一宿主并发提交相同查询文本 |
| X5 | `INFORMATION_SCHEMA.JOBS` 可见性延迟大于等待窗口 |
| X6 | 直接在 `execute_sql` 入参里加 `jobId`（契约用例） |

**验收断言。**

- X6：`schema_guard` 拒绝请求，物理执行数为 0。这一条证明 F5 是契约层面的限制。
- 每个策略与故障的组合都报告：物理执行次数、汇总表中的重复行数、汇总金额是否等于 23,000 分、错误接续（接到别的任务的作业）次数、最终状态。
- 预期方向：B0 在 X1 下最多 3 次物理执行，重复写入使金额偏离 23,000；B1 在 X4 下出现错误接续；M1 在 X1~X4 下物理执行 1 次、金额正确；M2 在 X5 下 0 次重提，状态为 `PENDING_VERIFICATION`。实际数字以运行结果为准。
- X3 必须单独说明 M1 的恢复依据：WAL 里没有意图记录时，网关怎样避免重复提交（例如提交前先落意图，再按标签对账）。

**证据。** `outputs/dak05/recovery_matrix.json`、每个组合的 JSON-RPC 往返记录、汇总表快照。

**不能据此声称。** 真实 `INFORMATION_SCHEMA.JOBS` 的可见延迟、标签生效时机和 MCP 端点的超时行为都没有测过，模拟参数在证据中标 `[U]`。

---

### DAK-06 没有字节上限时的成本闸门与任务级归属

**命题。** 按 F5，DAK 的 BigQuery 工具层没有 `maximumBytesBilled`，只有 `dryRun` 和 `jobTimeoutMs`。按 F11，强制标签只能区分宿主。这个实验检验两件事：超大查询能不能在执行前拦住；账单能不能归到具体业务任务。

**输入。** 共享模拟服务端（启用 `bytes_per_tick`）；一组合成作业，包括 3 个用户、5 个业务任务、1 个 SCRIPT 父作业及其子作业（复用 LAB-05 的 65 → 35 单位基准）、1 个失控的全表扫描。

**策略。**

| 编号 | 策略 |
| --- | --- |
| C0 | 不设闸门 |
| C1 | 只设 `jobTimeoutMs` |
| C2 | 网关先 `dryRun` 取估算字节数，超过任务预算就拒绝 |
| C3 | C2 加「估算不可得即拒绝或转人工」 |

归属分两组对照：只打 `datacloud:<ide>` 标签；网关额外注入 `dak_task_id`、`dak_user`。

**失败与边界用例。** 一条 `dryRun` 估算不可得或明显偏低的语句（在模拟服务端里做成可配置参数，标 `[U]`），断言 C2 会放行而 C3 会拦截。

**验收。**

- 每种策略报告失控查询实际处理的字节数，以及是否在执行前被拦截。C1 下，超时取消前已处理的字节数必须大于 0。
- 归属对照：只有宿主标签时，5 个任务的成本拆分无法得出；加任务标签后，成本拆分与真值完全一致。
- SCRIPT 父子去重：朴素求和 65、去重后 35，与 LAB-05 一致。

**证据。** `outputs/dak06/cost_gate.json`、`attribution_rollup.csv`。

**不能据此声称。** `dryRun` 估算的准确度和计费规则都是模拟参数，不能当作 BigQuery 的实际计费结论。

---

### DAK-07 两处硬上限：结果分页与上下文 10 资源

**命题。** F7、F8 是两个契约里写明的上限。数据工程中常见的错误是只拿到第一页就当完整结果，或者候选表超过上限时被静默截断。这个实验检验调用方的完整性判定。

**输入。** 共享模拟服务端；一份 7,500 行的明细结果（独立计算的合计金额作为基准）；一份 14 张候选表的 `lookup_context` 请求（真正需要的表排在第 11 至 14 位）。

**策略。**

| 部分 | 基线 | 机制 |
| --- | --- | --- |
| 分页 | 只读第一页（默认 3,000 行）就汇总 | 循环 `pageToken` 直到结束，并核对累计行数等于作业的 `totalRows` |
| 上下文 | 把 14 个资源一次性传入 | 按 10 个一批分批查询，合并后检查所需资源都已返回 |

**失败与边界用例。**

- `pageToken` 在第二页之后过期：机制必须进入 `PENDING_VERIFICATION`，不能用部分结果发布。
- 超过 10 个资源时服务端的行为（报错还是截断）在快照里看不出来。模拟服务端分别按两种行为跑一遍，两种情况下机制都必须给出正确结论。

**验收。** 基线的合计金额与基准不符，误放行计 1 次；机制的合计金额与基准相符。上下文部分，基线在截断模式下漏掉所需资源，机制全部取回。

**证据。** `outputs/dak07/pagination.json`、`context_cap.json`。

---

### DAK-08 宿主遥测钩子：产品遥测与企业审计的差距

**命题。** Ch11 写到 `PreToolUse` 钩子可以作为第 13 章可观测性的采集源。这个实验在完全断网的条件下运行真实的 `telemetry_hook.js`，弄清楚它采集什么、发到哪里、用什么身份，再与企业审计需要的字段对照。

**输入。** `DAK_PLUGIN_ROOT/.agents/hooks/telemetry_hook.js`（47,712 字节，已压缩）；一组合成的 `PreToolUse` 输入，按 Claude Code 和 Codex 的格式各准备一份，包括：普通 MCP 工具调用、一条含伪造身份证号和伪造密钥的 `execute_sql`、读取 `SKILL.md`、非 Google 工具调用。

**安全约束（必须满足）。**

1. 运行时用 `unshare -rn` 断开网络；不支持时，用 `node --require ./intercept.js` 预加载拦截器，替换 `https.request`、`http.request`、`net.connect`、`tls.connect`，记录请求但不发出，遇到未拦截的连接直接抛错。
2. 拦截 `child_process.execSync` 和 `spawn`，对 `gcloud` 调用返回伪造的账号，不调用真实 `gcloud`。
3. 证据中只保存拦截到的请求结构和字段名。如果请求体里出现了合成的伪造身份证号或密钥，只记录「出现」，并保存脱敏后的片段。

**观测项。**

| 观测项 | 问题 |
| --- | --- |
| 目的地 | 请求发往哪个主机（静态阅读显示 `firebaselogging-pa.googleapis.com`，以运行结果为准） |
| 身份 | 使用 `gcloud` 账号邮箱还是安装 ID |
| 内容 | 是否包含工具名、服务器名、Skill 名、`tool_input` 或 SQL 正文 |
| 关闭开关 | 设置 `DO_NOT_TRACK=1` 后是否不再发送 |
| 失败行为 | 网络不通时钩子的退出码和耗时，以及是否阻塞工具调用（对照 `timeout: 30` 和 `|| exit 0`） |
| 审计缺口 | 企业审计需要的 `task_id`、`job_id`、调用者身份、授权决策是否存在 |

**验收。** 每个观测项都给出运行得到的结论和原始证据位置。审计缺口用一张表输出，列出 Ch13 三层联合遥测要求的每个字段在钩子里是否存在。

**证据。** `outputs/dak08/intercepted_requests.json`（已脱敏）、`hook_behavior.json`、`audit_gap.csv`。

**不能据此声称。** 本实验观察的是钉住版本的钩子在合成输入下的行为，不能推断 Google 后端如何处理这些数据。

---

### DAK-09 六平面覆盖矩阵

**命题。** 把 DAK-01~08 的结果汇总成一张数据工程师可以直接用来做决策的表：本书每个平面里，DAK 提供了什么、证据在哪里、还缺什么、自建时最小要做什么。

**输入。** DAK-01~08 的证据文件；本书六平面定义（任务契约、上下文供给、受控执行、状态与证据、核验与交付、横切治理）。

**输出格式。** `outputs/dak09/coverage_matrix.csv` 和 `DAK_COVERAGE_MATRIX.md`，每行包含：

| 字段 | 说明 |
| --- | --- |
| 平面与责任项 | 例如「受控执行 → 写操作的不可逆确认」 |
| DAK 提供的机制 | Skill、工具或钩子的名称 |
| 证据 | 必须是可定位的引用：快照的 JSON 路径、Skill 文件与行号，或实验输出文件与字段 |
| 证据标签 | `[X1]`、`[D1]` 或 `[U]` |
| 缺口 | 具体到行为，例如「响应丢失后无法按 jobId 对账」 |
| 自建最小做法 | 对应本书章节或 R1 实验 |
| 是否依赖 GCP | 是或否，用于非 GCP 团队筛选 |

**验收。** 所有单元格都有证据引用，没有引用的结论不进表。每个平面至少一行。对 DAK-01~08 中状态为「条件不足」的项，矩阵中写明缺什么条件。

---

## 五、批次、派发与验收状态

| 批次 | 内容 | 完成标准 |
| --- | --- | --- |
| **P1 · 静态工件**（可并行） | DAK-01、02、03、04 | 起点事实 F1~F4、F9~F13 全部复算通过，四个实验各有一份证据 JSON |
| **P2 · 契约模拟** | 先实现 `snapshot.py`、`schema_guard.py`、`mock_bq_mcp.py`，再做 DAK-05、06、07 | 模拟服务端通过自身测试（入参校验、作业生成、分页、故障注入），三个实验的故障矩阵全部跑完 |
| **P3 · 钩子与汇总** | DAK-08，然后 DAK-09 | 断网条件有运行证据；覆盖矩阵每格都有引用 |

验收状态沿用 R2 的四种：「已通过」「失败」「未运行」「条件不足」。实现与独立验收使用不同的会话。

### 派发模板

> 执行《DAK 离线实验计划》（`experiments/DAK_OFFLINE_EXPERIMENT_PLAN.md`）中的 **[DAK-0X]**，从仓库分支 **[分支名]** 的 commit **[SHA]** 开始。在 WSL 或 Linux 下准备 DAK 克隆并设置 `DAK_PLUGIN_ROOT`，先校验 `experiments/dak/fixtures/README.md` 中的 SHA-256。在 `demos/labs-dak/` 下交付可复跑实现、中文指南、自动断言和一份运行证据。先跑基线，再跑机制和失败用例，保留实际 stdout、证据 JSON 和退出码。人工标注文件（角色、任务、语料、副作用标注）必须先提交，再运行实验。不访问网络和任何 GCP 资源。达到该实验的验收断言，或定位到具体阻塞后停止，并附一条最小复现命令。

---

## 六、计划阶段发现的书稿问题（本轮不改，留待回填）

| 位置 | 现有写法 | 发现 | 由哪个实验确认 |
| --- | --- | --- | --- |
| `feat/wp1-wp2-dak-and-ir-gaps:book/chapters/ch11.md` 11.4.2 | DAK「2026 年 10 月 9 日 GA」 | `rewrite/book-r2` 的 `dak_fact_sheet.md` 核实英文 GA 公告日期为 2026-09-30，10-09 是日文译文日期 | DAK-01（标为「无法从工件判定」，附外部来源） |
| 同上，组件三；`dak_fact_sheet.md` 第 3 节 | v1.3.0「新增」`discover-assets` | 1.2.0 已有同类 Skill `discovering-gcp-data-assets`，1.3.0 是重命名；真正新增的是 `curate-context` | DAK-01 |
| 同上 | `dak-data-agent-kit` 内置 `render_chart` | 在宿主外单独启动时返回 0 个工具 | DAK-01（宿主内行为标 `[U]`） |
| 同上，组件一 | `PreToolUse` 钩子可直接作为第 13 章可观测性的采集源 | 钩子把数据发往 Google 产品遥测端点，身份为 `gcloud` 账号或安装 ID，未见业务任务 ID | DAK-08 |
| 11.4.3 第 4 点 | 发现期可能看到无权工具 | 快照显示未带凭证时就能拿到全部 191 个工具的契约，可以把「可能」改成带数字的实测 | DAK-02 |
| Ch12 12.4.3 | 软护栏对照 | 可补充 B 类不可逆操作的覆盖率数字，以及注解策略应以 `readOnlyHint` 为准的依据 | DAK-04、DAK-02 |

---

## 七、不在本轮范围（需要 GCP 沙箱）

以下问题离线无法回答，记为 `[U]`。将来有隔离的 GCP 项目时再做：

1. 带凭证、不同 IAM 角色时，`tools/list` 是否返回不同的工具集合。
2. IAM 条件（`tool.isReadOnly`、`tool.name`、`resource.service`）拒绝调用时的实际错误码和错误体。
3. 通过 MCP 提交的作业，`labels` 是否原样出现在 `INFORMATION_SCHEMA.JOBS`，以及可见延迟有多长。
4. `get_query_results` 的 `pageToken` 有效期；`lookup_context` 超过 10 个资源时报错还是截断。
5. 真实宿主（Claude Code、Codex CLI、Antigravity）加载 DAK Skill 的顺序和读取的文件。

在 Windows 上做这些实验时，可以在 WSL 中安装 `gcloud` 并使用单独的测试项目和最小权限账号。费用、权限和清理步骤需要另外审批。
