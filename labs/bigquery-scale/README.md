# BigQuery scale experiment (P2, 2026-12-26)

Real-account measurements on `bigquery-public-data.stackoverflow.posts_questions`
(23,020,127 rows, 39.91 GB, data ends 2022). All queries dry-run first;
executions used `--use_cache=false` after round 1 showed cache hits bypass
the bytes-billed guard.

## Findings

1. **Column pruning is the biggest lever.** Same filter: `id,title` scans
   1.67 GB, `SELECT *` scans 39.91 GB (23.9x). `body` alone is 35.98 GB
   (~90% of table), 195x the `id` column. `LIMIT 10` does not reduce scan.
2. **Cost guard works, cache is a backdoor.** `maximumBytesBilled=1MB`
   rejected a 184 MB query with no billing — but only with cache disabled;
   a cache hit returned success with 0 bytes and skipped the limit check.
   Lesson: disable cache when testing guards or estimating cost.
3. **Partition pruning proven on real data.** 2022 slice copied to
   `data_agent_lab.so_questions_2022` (1,268,788 rows, 130.9 MB,
   DAY partition + cluster by owner_user_id). June-2022 filter:
   public table scans 184.16 MB, copy scans 1.12 MB (30 partitions,
   ~1/164, -99.4%). Billing floor is 10 MiB/query, so billed reduction
   is ~1/17.6 (count) to ~1/35.2 (count+avg). Results identical.
4. **COUNT(*) is metadata**: 0 bytes dry-run on the public table.
5. **Public data freshness trap**: table ends 2022; a 2024 slice is empty
   and proves nothing. Check max(date) before designing slices.

## Cost

Two rounds scanned ~6.85 GB total, inside the 1 TiB/month free tier;
incremental cost $0 (full-price equivalent ~$0.04).
