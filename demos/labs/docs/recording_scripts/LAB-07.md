# 录屏口播稿：LAB-07 目录元数据写入的陷阱（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-07：目录元数据写入的陷阱**。本实验不访问 Google Cloud 也不调用大模型，目录状态为实验模块内的内存 `[SIMULATED]` 对象。我们要回答的问题是：**一次看起来很普通的目录 `PATCH`，为什么会悄悄清空同级字段、删掉 47 列的标签、造出幽灵条目，甚至覆盖掉别人的并发写入？**

## 基线演示：REST PATCH 的四个陷阱（约 60 秒）
在基线里我们按公开的 `entries.patch` 语义构造了四类事故：
1. **部分字段替换**：只发送 `evidence_ref`，结果 `Aspect.data` 被整份替换，原本的 `grain`、`domain_scope`、`rule_ref` 全丢，只剩 **1 个键**。
2. **局部扫描配合范围删除**：`ScanCoverageScannerStub` `[STUB]` 只扫描了 **3/50** 列，却带着 `deleteMissingAspects=true` 提交全范围同步，分类标签从 **50 条**暴跌到 **3 条**，其余 **47 条**被静默删除。
3. **容错新建造出幽灵**：表名拼错成 `orderz` 时打开 `allowMissing=true`，结果不报错而是静默建出第 **2 个条目**。
4. **无锁并发覆盖**：Entry 没有 `etag`，A 和 B 并发读改写，后到的 B 覆盖掉 A 的 `evidence_ref`。

## 机制讲解与实操验证：读合并、降级、所有权与单写者队列（约 90 秒）
现在看机制是怎么逐个修补这四个陷阱的，直接用三条动手练习演示：
```powershell
python labs\lab07_catalog_metadata_write\run_lab07.py --scan-coverage 3/50 --json
python labs\lab07_catalog_metadata_write\run_lab07.py --allow-missing --json
python labs\lab07_catalog_metadata_write\run_lab07.py --concurrent-writers 2 --json
```
1. **先读全量再合并**：保留全部 4 个键并只更新 `evidence_ref` 为 `run-18`。
2. **覆盖降级 + 写集所有权**：跑 `--scan-coverage 3/50` 时，网关检测到没有全范围确认，自动把 `deleteMissingAspects` 降为 `false`——基线剩 **3 条**，机制保住全部 **50 条**；如果请求还夹带了所有权外的 `usage-contract` 路径，直接报 `WRITE_SET_OUTSIDE_OWNERSHIP` 拒绝。
3. **关闭缺省新建**：对比 `--allow-missing`（建出 `orderz`、`entry_count = 2`），默认关闭时拼错立即返回 `NOT_FOUND`，`entry_count = 1`。
4. **单写者增量队列**：跑 `--concurrent-writers 2`，基线 `evidence_ref` 退回 `run-17`，机制走同键单写者增量合并，同时保住 `run-18` 和 `domain_scope = finance_close`。

## 边界说明（约 30 秒）
最后看边界：单对象 `PATCH` 写入正确，**不代表跨条目配套一致**。我们只对 `orders` 表条目打补丁成功，关联的概念条目 `net_sales_v2` 和查询模板 `vq_net_sales_qoq` 哈希纹丝不动（`companion_consistent = false`）。跨条目一致性必须靠 `LAB-03` 的外部发布清单保证。

## 结束语（约 15 秒）
写目录元数据记住四件事：先读合并、范围受限不许删、关闭 `allowMissing`、同键走单写者队列。谢谢观看。
