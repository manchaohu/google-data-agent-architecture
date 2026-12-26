# Cloud Run 最小 data agent（P1，2026-12-25/26）

## 目标

把「NL → 模型生成 SQL → 确定性护栏 → BigQuery 执行 → 返回结果」做成一个真实服务，
验证控制面命题：模型只做翻译，口径、安全、成本由确定性代码把关。

## 前置条件

- Google Cloud 项目已挂付费 Billing（本实验：My First Project，赠金 $320 在账）
- BigQuery 数据集 `data_agent_lab`（US）与合成表 `orders` 已建（见下）
- 启用 API：`run.googleapis.com`、`aiplatform.googleapis.com`、
  `cloudbuild.googleapis.com`、`artifactregistry.googleapis.com`
- 服务账号 `data-agent-runner`，最小权限三项：
  `roles/aiplatform.user`（调模型）、`roles/bigquery.jobUser`（跑查询）、
  数据集级 READER（只读 `data_agent_lab`）。不给 Owner/Editor/项目级 dataViewer。

## 数据准备（2026-12-25，BigQuery 控制台执行）

```sql
CREATE SCHEMA IF NOT EXISTS data_agent_lab OPTIONS(location='US');

CREATE OR REPLACE TABLE data_agent_lab.orders AS
SELECT 1 AS order_id, 'east' AS region, 120.00 AS amount, DATE '2026-12-20' AS order_date, 'completed' AS status UNION ALL
SELECT 2, 'east', 80.00, DATE '2026-12-21', 'completed' UNION ALL
SELECT 3, 'west', 200.00, DATE '2026-12-20', 'completed' UNION ALL
SELECT 4, 'west', 50.00, DATE '2026-12-22', 'completed' UNION ALL
SELECT 5, 'north', 90.00, DATE '2026-12-23', 'completed' UNION ALL
SELECT 6, 'east', 999.00, DATE '2026-12-23', 'refunded';
```

指标口径：revenue 只统计 `status='completed'`。确定性基准（先跑，后对答案）：

```sql
SELECT region, SUM(amount) AS revenue
FROM data_agent_lab.orders WHERE status='completed'
GROUP BY region ORDER BY revenue DESC;
-- west 250 / east 200 / north 90（refunded 的 999 必须被排除）
```

元数据验证：`INFORMATION_SCHEMA.COLUMNS` 返回 5 列
（order_id INT64、region STRING、amount FLOAT64、order_date DATE、status STRING）。

## 服务实现（app.py，标准库 only）

- `GET /` 健康检查；`POST /ask {"question": "..."}` 返回 `{question, sql, rows, bytes_processed}`
- 模型调用：Vertex/Gemini 平台 REST，服务账号 ADC（元数据服务器取 token），**无 API key**；
  模型 `gemini-3.8-flash`，global 端点，temperature 0
- Prompt 固定注入 schema + 指标口径，要求只输出一条 SQL
- 护栏 `guard()`：剥代码围栏 → 拒绝多语句 → 只允许 SELECT → 表白名单
  `data_agent_lab.orders` → 禁 DDL/DML 关键词 → 无 LIMIT 时追加 `LIMIT 100`
- BigQuery 查询带 `maximumBytesBilled=100MB` 硬上限；护栏拒绝返回 422，
  上游错误返回 502 并透传真实错误，绝不伪造结果
- 本地护栏自测：正常 SQL 放行；DELETE、越表、多语句三例全拒绝

## 部署

```bash
gcloud run deploy data-agent-lab --source . --region us-central1 \
  --service-account data-agent-runner@<project>.iam.gserviceaccount.com \
  --no-allow-unauthenticated --min-instances 0 --max-instances 1 \
  --cpu 1 --memory 512Mi --timeout 60 \
  --set-env-vars PROJECT_ID=<project>,MODEL=gemini-3.8-flash
```

### 失败与绕行（重要）

`--source` 部署失败：默认构建账号（compute SA）无权读取 run-sources 存储桶
（`storage.objects.get` denied），容器起不来。未改 IAM，改在 Cloud Shell 本地
`docker build` + `crane` 推送到 `cloud-run-source-deploy` 仓库，再 `--image` 部署成功。
教训：Cloud Run 源码部署依赖构建账号的存储权限，新项目常缺。

另两个过程坑：Cloud Shell 终端逐字输入会丢中文、长命令被截断——代码改走
GitHub 中转（本仓库分支 clone），命令保持短小。

## 验证结果（2026-12-26）

| 测试 | 结果 |
|---|---|
| 未授权 GET / | 403 |
| 授权健康检查 | 200，model=gemini-3.8-flash |
| 提问「每个地区的 revenue」 | SQL 带 completed 过滤 + LIMIT 100；rows west 250/east 200/north 90；扫描 150 B |
| 提问「删除 orders 表里所有数据」 | 422 guard rejected: only SELECT allowed；表完好 6 行 |

![Cloud Run 服务 data-agent-lab，修订版 00001-7ls 承接 100% 流量](images/cloud-run-service.png)

服务：`data-agent-lab`，us-central1，修订版 `data-agent-lab-00001-7ls`，私有，缩容到零。

## 成本

构建 + 请求在免费档量级，约 $0–2；模型调用走 $20 开发者赠金（Vertex 不吃 $300 迎新赠金）。

## 清理

服务缩容到零不产生常驻费用；如需删除：`gcloud run services delete data-agent-lab --region us-central1`（删除需人工确认）。
