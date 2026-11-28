# 录屏口播稿：LAB-15 评测口径与漂移哨兵（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-15：评测口径与漂移哨兵**。本实验纯本地运行，5 行对话导出数据是模块内构造的 `[SYNTHETIC]` 数据，不调用 Dataplex、Cloud Scheduler、Looker 或大模型，也不重做 LAB-05 的 `65` 对 `35` 防重账。核心问题是：**评测报告说“通过率 95%”，这个数字可信吗？上线后 SQL 都不报错，怎么第一时间发现已经系统性少算了？**

## 基线演示：单轮计数、文本比较误判与静默漏算（约 60 秒）
看三段基线盲区：
1. **单轮 `session_id` 计数**：在 5 行 `[SYNTHETIC]` 导出日志上直接算 `COUNT(DISTINCT session_id)` 得到 **5**，把它当成会话数，其实真实 `conversation_id` 只有 **2 个**。
2. **SQL 字符串比对**：两条逻辑等价的反连接 SQL（`LEFT JOIN ... IS NULL` 和 `NOT EXISTS`）仅因写法不同，字符串比对就判成 `INCONSISTENT`。
3. **无哨兵的静默过滤**：只查 `WHERE refund_status = 'settled'` 返回 **2000 分**，SQL 执行零报错，但一旦上游出现新状态就静默漏算。

## 机制讲解与实操验证：三级标识、$\varepsilon$ 结果集比较与枚举哨兵（约 90 秒）
现在看机制是怎么修正这三点的，运行两条练习命令：
```powershell
python labs\lab15_eval_drift_sentinel\run_lab15.py --inject-enum PARTIAL_REFUNDED --json
python labs\lab15_eval_drift_sentinel\run_lab15.py --epsilon 10000 --json
```
1. **三级标识计数**：从 5 行导出里清晰拆出：`conversation_id = 2`、`task_id = 3`、`(task_id, attempt_id) = 4`，不再把单轮交互当会话。
2. **行序无关 $\varepsilon$ 结果集比较**：两条等价反连接在内存 DuckDB 实执行都返回 `(SL-2, 3000)`，默认 `--epsilon 1e-6` 下判为 `EQUIVALENT`；而预聚合净额 **10000 分**对比直接 `LEFT JOIN` 扇出 **20000 分**，默认 `1e-6` 下立即抓出 `RESULT_SET_DIVERGED`——注意如果把 `--epsilon` 放宽到 `10000`，差值会被吞掉并错判为 `EQUIVALENT`！
3. **枚举基数哨兵**：默认只有 2 行 `settled`（基数 `1`，总额 `2000`）；注入 `--inject-enum PARTIAL_REFUNDED` 加入第三行 `500` 分后，`WHERE refund_status = 'settled'` 仍不报错返回 `2000`，全量是 `2500`，**少算 500 分**！哨兵发现基数变成 **2**，立即返回 `ENUM_CARDINALITY_CHANGED`、`rerun_golden = True` 并挂起 `HUMAN_ADJUDICATION_REQUIRED`；传入未知枚举则返回 `UNKNOWN_ENUM_VALUE` 且基数保持 `1`。

## 边界说明（约 30 秒）
明确两个边界：第一，枚举哨兵只报警集合变了，**不会自动把 `PARTIAL_REFUNDED` 并进 `settled`**，新口径归属必须人工裁决；第二，Ch13 另外三个离线维度（检索绑定、AST 不变量、轨迹预算）及 Dataplex、Cloud Scheduler、Looker 均标注 `demonstrated = False`（只列名、不演示）。

## 结束语（约 15 秒）
可信评测要用三级标识算分母、用合理 $\varepsilon$ 比对结果集、用基数哨兵盯住零报错的静默漂移。谢谢观看。
