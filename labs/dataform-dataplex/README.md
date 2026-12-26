# Dataform 建模 + Dataplex 治理（P3，2026-12-26）

## 目标

验证指标口径能否变成可执行校验（Dataform 断言），以及治理层
（目录、血缘、数据质量）在真实账号上的可用边界。

## Dataform（已验证）

路径：BigQuery → Dataform → Create repository。

- 仓库 `data-agent-lab`（us-central1，独立仓库，未连 GitHub），工作区 `dev`，
  Dataform core 3.1.7。
- `workflow_settings.yaml`：

```yaml
defaultProject: <project>
defaultDataset: data_agent_lab
defaultAssertionDataset: dataform_assertions
defaultLocation: US
dataformCoreVersion: 3.1.7
```

- 模型 `definitions/orders_revenue.sqlx`：

```sql
config {
  type: "table",
  assertions: {
    uniqueKey: ["region"],
    nonNull: ["revenue"]
  }
}
SELECT region, SUM(amount) AS revenue
FROM data_agent_lab.orders
WHERE status = 'completed'
GROUP BY region
```

- 编译成功；执行仅勾选该模型及两个断言（未跑模板 first_view）：
  3/3 操作成功，8 秒，断言全过（nonNull 编译为 rowConditions）。
  输出表 `data_agent_lab.orders_revenue`：west 250 / east 200 / north 90。
- 负断言测试：`definitions/orders_revenue_revenue_gt_1000.sqlx`，
  `config { type: "assertion" }` + `SELECT * FROM orders_revenue WHERE revenue <= 1000`。
  单独执行如期失败，原文：`Assertion failed, expected zero rows.`
  **该文件保留在工作区**——全量执行会因此失败，属教学标本，清理前勿全量跑。
- IAM 细节：界面提示给 Dataform 服务代理授 BigQuery 角色；未授予，
  改用用户凭证执行成功。生产调度则需要服务代理授权，这是两种运行身份的取舍。

![Dataform 执行成功：2026-12-26 14:54，8 秒，3/3 操作成功](images/dataform-execution.png)

## Dataplex / Knowledge Catalog（部分验证）

路径：Dataplex → Knowledge Catalog → 搜索（关键字模式）。

- 目录自动收录：搜 `data_agent_lab` 得数据集 + orders/so_questions_2022/
  so_questions_2024；Dataform 运行后 orders_revenue 与 3 个断言表也已出现。
- 条目展示：系统/平台/类型、创建修改时间、完整架构；标签、说明、联系人为空可编辑；
  未见 owner 字段。
- **血缘未验证**：条目 → 沿袭，提示需启用 Data Lineage API 且涉及结算影响。
  本轮未启用，Dataform 产出与 CTAS 的血缘图均未验证。
- **数据质量未验证**：扫描 `so-questions-2022-dq` 创建成功
  （无需 lake/zone、无付款弹窗；规则：id 非空、id 唯一、score 范围 -100~10000，
  阈值 100%）。坑：用户凭证只支持一次性触发，选「按需」报错
  `User credential only supported for one-time trigger in DataScan.`
  运行约 20 分钟后失败，平台报 `internal error`，扫描 0 条，无通过率。待重跑。

![Knowledge Catalog 中 orders_revenue 条目：架构与属性](images/dataplex-catalog.png)

![DQ 扫描作业失败：internal error，扫描 0 条](images/dataplex-dq.png)

## 成本

全程无付款弹窗、无具体金额；仅血缘启用提示涉及结算。Dataform/DQ 本轮增量约 $0。

## 遗留

- 启用 Data Lineage API 后验证血缘（需人工批准，涉及计费）。
- DQ 扫描重跑，确认 internal error 是偶发还是配置问题。
- 负断言文件清理或改名，避免误伤全量执行。
