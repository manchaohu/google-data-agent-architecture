# Data Agent Kit 事实底稿

> 整理日期：2026-11-15。以下内容只来自 Google 官方公开来源，均已改写，未大段摘录。
> R2 改写中，凡是本底稿之外的 DAK 能力描述，必须先联网核实并补入本底稿，才能写成 G1/G2。

## 1. 产品定义 ［G1］

- Data Agent Kit（DAK）是一套免费的 MCP 工具加 Agent Skills，让开发者已经在用的编码代理直接操作 Google Cloud 数据产品。
- 它不是一个托管的 Data Agent 服务。它运行在开发者的宿主里，用开发者自己的 IAM 身份执行每一步。
- GA 时间：2026-09-30（英文 GA 博客发布日期；日文译文发布于 2026-10-09）。书稿第 2 章表 2-3 的写法正确。
- 官方文档入口：[Data Agent Kit overview](https://docs.cloud.google.com/data-agent-kit/overview)
- 来源：[Data Agent Kit GA 公告](https://cloud.google.com/blog/topics/developers-practitioners/data-agent-kit-is-now-ga-bring-google-data-cloud-to-any-coding-agent)

## 2. 运行形态 ［G1］［G2］

| 形态 | 宿主 |
| :--- | :--- |
| IDE 扩展 | VS Code、Antigravity IDE、Cursor 等 VS Code 兼容编辑器；扩展内带一个轻量的 Cloud Console 视图 |
| 插件 | Antigravity CLI、Claude Code、Codex CLI，以及任何兼容 Agent Plugins 规范的客户端 |
| 预装 | Cloud Shell、Cloud Workstations |

- 前置条件：Node.js，以及已经登录的 `gcloud` 和 Application Default Credentials。
- 来源：[data-agent-kit-plugin README](https://github.com/GoogleCloudPlatform/data-agent-kit-plugin)

## 3. 版本 ［G2］

| 版本 | 发布 | 与本书相关的变化 |
| :--- | :--- | :--- |
| 1.2.0 | 2026-10-29 | 新增 cloud-databases-onboarding、bigquery-observability/optimization/troubleshooting、gcp-spark-observability 等 skills；新增 Firestore MCP；`render_chart` 合并进 data-agent-kit MCP server |
| **1.3.0** | **2026-11-11（tag 2026-11-13）** | 新增 **Dataform 远程 MCP**、**Cloud Composer 远程 MCP**；新增 **discover-assets**、**curate-context**（Knowledge Catalog）skills；MCP 代理支持 **2026-07-28 版 MCP 规范**；Spark 升级和排障 skills 增强 |

- **书稿目前引用的是 `plugin.json` 1.2.0，冻结前两天已经发布 1.3.0。** 1.3.0 新增的 Dataform MCP 和 curate-context 正好落在第 3、4、10 章的主题上。
- 来源：[CHANGELOG](https://github.com/GoogleCloudPlatform/data-agent-kit-plugin/blob/main/CHANGELOG.md)、`plugin.json`

## 4. MCP 服务器（`mcp.json`，1.3.0，共 15 个）［G2］

| 名称 | 类型 | 后端 |
| :--- | :--- | :--- |
| dak-notebook | 本地 stdio | 本地 notebook MCP |
| dak-data-agent-kit | 本地 stdio | DAK 自带 CLI MCP（含 `render_chart`） |
| dak-bigquery | stdio 代理 → 远程 | bigquery.googleapis.com/mcp |
| dak-spark | stdio 代理 → 远程 | dataproc.googleapis.com/mcp（Managed Service for Apache Spark） |
| dak-dataflow | stdio 代理 → 远程 | dataflow.{region}.rep.googleapis.com/mcp |
| dak-dataform | stdio 代理 → 远程 | dataform.{region}.rep.googleapis.com/mcp |
| dak-composer | stdio 代理 → 远程 | composer.{region}.rep.googleapis.com/mcp |
| dak-kc | stdio 代理 → 远程 | dataplex.googleapis.com/mcp（Knowledge Catalog） |
| dak-bigtable / dak-bigtable-data | stdio 代理 → 远程 | bigtableadmin / bigtable.googleapis.com/mcp |
| dak-spanner | stdio 代理 → 远程 | spanner.googleapis.com/mcp |
| dak-alloydb | stdio 代理 → 远程 | alloydb.googleapis.com/mcp |
| dak-cloudsql | stdio 代理 → 远程 | sqladmin.googleapis.com/mcp |
| dak-firestore | stdio 代理 → 远程 | firestore.googleapis.com/mcp |
| dak-gcs | stdio 代理 → 远程 | storage.googleapis.com/storage/mcp |

架构要点（可直接用于书稿）：除 notebook 和 data-agent-kit 两个本地服务器外，其余都是"本地 stdio 代理 + Google 托管远程 MCP 端点"的结构。所以真正的工具边界在 Google 托管的远程 MCP 端点上，宿主侧只负责代理和凭证。

## 5. Skills（41 个，按领域分组）［G2］

| 领域 | Skills |
| :--- | :--- |
| BigQuery | bigquery-ai-ml、bigquery-bigframes、bigquery-data-transfer-service、bigquery-observability、bigquery-optimization、bigquery-troubleshooting |
| BigQuery Graph | bigquery-graph-author、bigquery-graph-query |
| Spark | gcp-spark、gcp-spark-observability、gcp-spark-troubleshooting、gcp-managed-spark-upgrades |
| Dataflow / 管道 | gcp-dataflow、gcp-data-pipelines、gcp-pipeline-orchestration、gcp-pipeline-resource-provisioning |
| 转换 | dbt-bigquery、dataform-bigquery |
| Airflow / Composer | gcp-managed-airflow-dag-authoring、gcp-managed-airflow-migrations、gcp-managed-airflow-recommendations、gcp-composer-troubleshooting |
| 数据库 | bigtable-basics、cloud-databases-onboarding |
| Knowledge Catalog / 上下文 | discover-assets、curate-context、federate-lakehouse-catalog、schema-mapping |
| 存储 | google-cloud-storage-basics、google-cloud-storage-bucket-architect、google-cloud-storage-fuse、gcs-security-assessment |
| 安全与治理 | **accidental-data-loss-prevention**、enforcing-resource-attribution |
| 数据科学 / 应用 | notebook-guidance、ml-best-practices、managing-python-dependencies、building-data-apps、data-autocleaning |
| 配置 | dak-setup、resolving-mcp-region-configs |

## 6. 与本书论点直接相关的设计事实 ［G2］

1. **`accidental-data-loss-prevention` skill**：要求代理在执行 DROP、TRUNCATE、无 WHERE 的 DELETE、删除存储桶或项目、销毁 KMS 密钥等不可逆操作前，先取得用户明确同意。这是 Google 官方用 Skill（即提示层）实现的安全护栏。它可以直接作为第 12 章论点"提示层不是安全边界"的正面样本：护栏有用，但不能替代 IAM。
2. **`bigquery-graph-author` skill**：先把表映射成节点和边，用实际数据核对每条关系，再给出计划等用户批准，批准后才创建图。这和第 1 章、第 10 章的"计划审查门禁"是同一种设计。
3. **`hooks.json`**：SessionStart 钩子负责同步配置；PreToolUse 钩子对所有工具调用做遥测。这可以作为第 13 章"宿主侧可观测性"的样本。
4. **每一步都以用户自己的 IAM 身份执行**（GA 公告）。这可以作为第 12 章身份传播的样本，也说明 DAK 场景里没有"Agent 服务账号"这一层。

## 7. 相关仓库

- [GoogleCloudPlatform/data-agent-kit-plugin](https://github.com/GoogleCloudPlatform/data-agent-kit-plugin)：插件本体，Apache-2.0
- [GoogleCloudPlatform/data-cloud-plugins](https://github.com/GoogleCloudPlatform/data-cloud-plugins)（原 data-agent-kit）：Data Cloud 各产品插件的索引
- [gemini-cli-extensions/data-agent-kit-starter-pack](https://github.com/gemini-cli-extensions/data-agent-kit-starter-pack)：早期 Gemini CLI 扩展形态
