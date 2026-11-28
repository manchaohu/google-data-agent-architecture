# 录屏口播稿：LAB-03 指标口径、Verified Queries 与缓存隔离（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-03：指标口径、Verified Queries 与缓存隔离**。本实验离线运行，不调用云端接口和大模型。核心问题是：**已验证模板为什么会被错用？口径从 v1 升到 v2 后，旧模板和旧缓存怎么会偷偷混进来？**

## 基线演示：1:N 扇出与二元组缓存污染（约 60 秒）
先看基线阶段的两个常见错误：
1. `NaiveFanoutQueryStub` `[STUB]` 不做预聚合直接 1:N `LEFT JOIN`：第 3 章极简样本从 **10000 分**虚增到 **20000 分**，Q3 全集从 **23000 分**虚增到 **35000 分**。
2. 只用 `Hash(canonical_sql, params)` 作缓存键：在 `v1` 阶段预热后，口径升级到 `v2` 再发字面相同的查询，二元组缓存直接命中旧缓存，错误返回 **25000 分**而不是 **23000 分**。

## 机制讲解与实操验证：独立清单哈希 + 适用域 + 五元组缓存（约 90 秒）
加上控制面门禁后，系统在编译和缓存层分三步拦截：
1. **独立清单 SHA-256 门禁**：模板哈希单独保存在 `fixtures/release_manifest.json` 里。运行练习 1：
   ```powershell
   python labs\lab03_metrics_verified_queries\run_lab03.py --tamper-char
   ```
   哪怕模板 SQL 只改了 1 个字符，门禁都会在执行前拦下并返回 `STOP_HASH_MISMATCH_HALF_UPDATED`，`executed_sql` 为 `false`。
2. **契约时间窗与适用域校验**：去掉硬编码日期，全部从 `TaskContract` 绑定。运行练习 2 看排他上界差一陷阱：
   ```powershell
   python labs\lab03_metrics_verified_queries\run_lab03.py --end-date 2026-09-30
   ```
   把闭区间末日代入排他上界会导致漏算 `L4`，返回 **13000 分**（`matched_row_count = 2`），同时触发 `exclusive_end_boundary_warning = true`。
3. **五元组缓存键**：把 `release_id`、`snapshot_watermark`、`principal_scope` 编入缓存键。运行练习 3 切换主体：
   ```powershell
   python labs\lab03_metrics_verified_queries\run_lab03.py --principal role:east_regional_manager
   ```
   二元组缓存会越权命中财务的 **23000 分**，五元组缓存则会未命中并隔离返回华东经理的 **18000 分**。

## 边界说明（约 30 秒）
要特别注意它的边界：**哈希门禁只保证“模板和清单配套一致”，不保证模板里的新公式本身正确**。如果把一条漏扣退款、算出 **25000 分**的错误 SQL 连同对应哈希一起签进发布清单，哈希门禁依然会放行。

## 结束语（约 15 秒）
所以模板版本锁、五元组缓存隔离和独立黄金基准回归必须配合使用。谢谢观看。
