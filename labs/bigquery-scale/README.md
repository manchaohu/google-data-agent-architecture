# BigQuery 数据规模实验（P2，2026-12-26）

## 目标

在真实规模数据上测三件事：列裁剪的收益、费用护栏的真实行为、分区裁剪的收益。
这些是离线 DuckDB 实验给不出的控制面证据。

## 前置与护栏

- 数据：`bigquery-public-data.stackoverflow.posts_questions`
  （23,020,127 行，39.91 GB，US；**数据只到 2022 年**）
- 纪律：每条查询先 `--dry_run` 估算；单条预估 >200 GB 不执行；累计上限 600 GB
- 执行加 `--use_cache=false`（第一轮教训，见下）

## 第一轮：列裁剪与费用护栏

```bash
bq query --use_legacy_sql=false --dry_run '<SQL>'
```

| 查询 | Dry-run 预估 | 执行 | 实际扫描 | 结果 |
|---|---|---|---|---|
| `SELECT COUNT(*) FROM ...posts_questions` | 0 B | 否 | — | 元数据计数，不扫表 |
| 按年聚合 `EXTRACT(YEAR FROM creation_date), COUNT(*)` | 0.184 GB | 是 | 0.184 GB，0.93s | 15 行（2008–2022），合计与表行数一致 |
| `SELECT id, title ... WHERE creation_date>='2024-01-01' LIMIT 10` | 1.672 GB | 是 | 1.672 GB | 0 行，但仍全扫三列 |
| `SELECT * ... WHERE creation_date>='2024-01-01' LIMIT 10` | 39.91 GB | 否 | — | 等于整表，约为窄列的 23.9 倍 |

发现：

1. **列裁剪是数量级的**；`LIMIT` 不省扫描量，0 行结果照样全扫。
2. **费用护栏有效，但缓存是后门**：`--maximum_bytes_billed=1000000` 第一次
   意外成功——缓存命中（cacheHit=true，扫描 0）绕过了上限检查。加
   `--use_cache=false` 重测，查询被拒且未计费，报错原文：
   `Query exceeded limit for bytes billed: 1000000. 184161016 or higher required.`
   教训：测护栏/估成本必须禁用缓存。
3. **翻车**：按 2024 年切的分区副本 `so_questions_2024` 是空表（源数据止于 2022），
   0 字节不能证明裁剪收益。设计切片前先查 `MAX(date)`。

## 第二轮：分区裁剪（真实数据）

```sql
CREATE OR REPLACE TABLE data_agent_lab.so_questions_2022
PARTITION BY DATE(creation_date) CLUSTER BY owner_user_id AS
SELECT id, title, creation_date, owner_user_id, score, view_count
FROM `bigquery-public-data.stackoverflow.posts_questions`
WHERE creation_date >= '2022-01-01' AND creation_date < '2023-01-01';
-- 1,268,788 行，130.9 MB；CTAS 本身扫 2.221 GB（源表无分区，全扫 6 列）
```

同一过滤（2022 年 6 月）对照，执行均加 `--use_cache=false`：

| 查询 | 公共表扫描 | 副本扫描 | 结果 |
|---|---|---|---|
| `SELECT COUNT(*) ... 2022-06` | 184.16 MB | 1.12 MB（30 个日分区） | n=140,121，一致 |
| `SELECT COUNT(*), AVG(score) ... 2022-06` | 368.32 MB | 2.24 MB | 一致（浮点末位差） |

- 扫描量降至约 **1/164**（-99.4%），裁剪收益在真实数据上成立。
- 计费有每查询 **10 MiB 下限**，副本两次 billed 都被抬到下限，
  计费口径降幅为 1/17.6（count）到 1/35.2（count+avg）。
- 列裁剪补充（仅 dry-run）：`SELECT body ... LIMIT 10` 预估 35.98 GB
  （占整表 90%），`SELECT id` 0.184 GB，body 单列是 id 的 195 倍。
  避开大文本列是最大的省钱杠杆。

## 成本

两轮累计扫描约 6.85 GB，在每月 1 TiB 免费额度内，增量费用 $0
（全额计价约 $0.04；超出免费额度后 $6.25/TiB）。

## 遗留

- `so_questions_2024` 空表保留作反例；`so_questions_2022` 供 P3/P5 复用。
- 未测：聚簇单独收益、editions/slots 计价、流式写入成本。
