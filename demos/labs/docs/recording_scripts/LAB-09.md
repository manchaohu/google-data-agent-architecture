# 录屏口播稿：LAB-09 流式执行证据与结果完整性（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-09：流式执行证据与结果完整性**。本实验全部流事件为本地合成数据 `[SYNTHETIC_STREAM]`，`LocalBigQueryJobStub` `[STUB]` 模拟控制面回查，不调用真实 Google API。我们要回答两个关键问题：**流里先后出现了几条 SQL 和几个作业，怎么知道哪条对应哪个结果？流正常结束或 HTTP 200，结果就完整可发了吗？**

## 基线演示：按位置误绑、截断求和与 Trailer 盲发（约 60 秒）
先看四段基线错误：
1. **按位置配对**：流里第 1 条是报错作废的 `sql_a`，第 2 条才是执行的 `sql_b`，基线按位置把 `sql_a` 错绑到了 `bq_job_J7`。
2. **截断直接求和**：流内 `DataResult` 受 3 MB 限制截断只返了前 3 行，基线直接求和算出 **35000 分**（漏掉了第 2 页的 `15000`）。
3. **见文本就发布**：HTTP `200` 发出 `FINAL_RESPONSE` 后，Trailer 才报 `INTERNAL` 错误，基线却已经发布了（`published = True`）。
4. **字符串比较与裸除法**：按字符串比较 `"9000" > "18000"` 判为 `True`，产品 C 基期为 0 时直接除零崩溃。

## 机制讲解与实操验证：AST 对账、分页拉齐与两阶段门禁（约 90 秒）
现在看机制是怎么分步拦下的，用三条练习命令观察：
```powershell
python labs\lab09_streaming_evidence_completeness\run_lab09.py --truncate-at 3 --json
python labs\lab09_streaming_evidence_completeness\run_lab09.py --inject-trailer-error --json
python labs\lab09_streaming_evidence_completeness\run_lab09.py --attempts 3 --json
```
1. **`sqlglot` 规范化 AST 对账**：先用 AST 对比 `LocalBigQueryJobStub.jobs_get("bq_job_J7")` 查回的实际 SQL，确认绑定 `sql_b`（`VERIFIED`），而作废的 `sql_a` 保持 `DISCARDED_CANDIDATE`。同 SQL 对应 `J7`/`J8` 两个作业时标 `AMBIGUOUS` 并采信最后完结的 `J8`。
2. **`pageToken` 分页拉齐**：`--truncate-at 3` 时可见前缀是 **35000 分**（设为 `1`/`2`/`4` 分别是 `9000`/`27000`/`45000`），而沿着 `tok_page_2` 拉齐全部 **5 行**（等于 `totalRows`）后完整总额是 **50000 分**（`Q2 = 27000`、`Q3 = 23000`）。
3. **两阶段门禁与纯函数计算**：加 `--inject-trailer-error` 后，尾部报错使传输态变为 `TRANSPORT_FAILED`，`published = False`、`deliverable_count = 0`；无错流重复发布两次保持 `deliverable_count = 1`，观察节点只追加不删改。纯函数整数比较 `9000 < 18000`，产品 C 标记 `N/A_ZERO_BASE` 不除零。

## 边界说明（约 30 秒）
最后看边界：对于不返回 `bigQueryJob` 的 Looker 或数据库连接器，系统拿不到后端句柄，必须老实标记为 `job_metadata_unobserved` 并降级为 `STREAM_VISIBLE_ONLY`（`jobs_get_calls = 0`），绝不伪造关联；权限拒绝则停在第 **1 次**不再改写。

## 结束语（约 15 秒）
别被流式接口的 HTTP 200 和表面文本骗了，先用句柄拉齐分页与确认无尾部错，再谈发布。谢谢观看。
