# 录屏口播稿：LAB-12 断言门禁、部分失败与恢复（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-12：断言门禁、部分失败与恢复**。注意本实验复用受限子集模拟器 `mini_dataform`，动作级 `dependOnDependencyAssertions` 不是 `InvocationConfig` 字段，本地视图切换和快照副本只是教学类比。核心问题是：**工作流跑到一半失败了，调用取消能自动回滚吗？断言失败前，下游读到脏数据了吗？**

## 基线演示：并行脏读、INSERT 翻倍与 Cancel 不回滚（约 60 秒）
先看三条基线现象：
1. 关掉 `dependOnDependencyAssertions` 并注入 `2` 条 `order_id` 为空的脏记录（`5000 + 3000`）：虽然断言 `assert_settlement_quality` 报错 `FAILED`（2 条违规），但下游 `dws` 表并行跑完 `SUCCEEDED`，吸收脏数据把 Q3 净额虚增到了 **31000 分**（干净是 `23000`）。
2. 用 `INSERT` 模式在第 3 步失败后直接重跑，退款表翻倍为 **4 行**，Q3 净额错扣成 **21000 分**（对比 `uniqueKey` MERGE 保持 **2 行**、**23000 分**）。
3. 在第 3 步调用 `cancel_at_step = 3` 取消：工作流状态变成 `CANCELLED`，但第 2 步已经写进去的 **2 行**退款永久留在库里——**Cancel 不等于 Rollback**！

## 机制讲解与实操验证：断言门禁、WAP 切换与回刷窗口（约 90 秒）
现在看治理机制如何逐一破解，执行四条动手练习：
```powershell
python labs\lab12_assertion_gate_recovery\run_lab12.py --depend-on-assertions --json
python labs\lab12_assertion_gate_recovery\run_lab12.py --fail-at 3 --json
python labs\lab12_assertion_gate_recovery\run_lab12.py --lookback-days 30 --json
python labs\lab12_assertion_gate_recovery\run_lab12.py --lookback-days 3 --full-refresh --json
```
1. **开启 `--depend-on-assertions`**：断言失败后下游 `dws` 直接被阻断为 `SKIPPED`（影响 `0` 行、表未建）。
2. **`--fail-at 3`**：清晰展示上游第 2 步已 `SUCCEEDED`，第 3 步 `FAILED` 后下游 `SKIPPED` 的现场状态，需靠恢复层按动作快照回滚或按键重算。
3. **迟到退款 `late_arrival_scenario`（run 1 S0 → run 2 迟到 15 天）**：默认 `lookback_days = 3` 窗口漏掉退款，增量表 **0 行**、Q3 为 **25000 分**；改成 `--lookback-days 30` 或加 `--full-refresh` 后，增量表补回 **2 行**，Q3 恢复正确的 **23000 分**，再配合 `WapPublishManager` 原子切换对外视图与支持指针回退。

## 边界说明（约 30 秒）
最后点明边界：**只靠 `dependOnDependencyAssertions = true` 只能保护 Dataform DAG 内部的下游（`dws`），防不住工作流外部直接查物理表 `fct_order_settlement` 的消费者看到那 2 条脏行**。外部消费契约必须靠 WAP 候选表隔离 + 断言通过后再切换对外视图才能守住。

## 结束语（约 15 秒）
记住两句话：Cancel 不会帮你回滚物理写入；DAG 内部靠断言门禁，外部消费靠 WAP。谢谢观看。
