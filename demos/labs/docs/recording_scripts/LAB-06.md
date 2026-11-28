# 录屏口播稿：LAB-06 迟到数据、口径升级与重述账本（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-06：迟到数据、口径升级与重述账本**。本实验本地运行，不接 Wren 也不调用大模型。核心问题是：**同样是从 25000 分变成 23000 分，背后可能是迟到数据补齐，也可能是指标定义升级。系统怎么把两件事区分开，怎么保留历史原报？**

## 基线演示：原地 UPDATE 毁掉历史可复现性（约 60 秒）
先看基线反例：`NaiveOverwriteStorageStub` `[STUB]` 直接在可变库里把迟到退款 `INSERT` 进去，然后对报表表执行真实的 SQL `UPDATE`，把原报的 **25000 分**原地覆写成 **23000 分**。后果是：事后想重放初版 `r1` 时，底层数据和报表都已经变了，重放只算出错误的 **23000 分**，原来的 `25000` 彻底丢失、无法审计复现。

## 机制讲解与实操验证：五态水位、只追加账本与 MIXED_CAUSE（约 90 秒）
加上控制机制后，系统用三条防线守住历史与归因：
1. **五态就绪门禁**：动态解析血缘依赖表，把 `S0` 判为 `INCOMPLETE`、`S1` 判为 `READY`、`S2`（对账失败）判为 `REVIEW_REQUIRED`。来试两个练习：
   ```powershell
   python labs\lab06_late_data_revision\run_lab06.py --snapshot S2
   python labs\lab06_late_data_revision\run_lab06.py --strip-evidence
   ```
   `--snapshot S2` 触发 `REVIEW_REQUIRED` 阻断；`--strip-evidence` 人为剥离就绪证据后，即使底层能算出 **23000 分**，也会判定为 `UNKNOWN` 拒绝放行。
2. **只追加账本 + 幂等折叠**：`AppendOnlyRevisionLedger` 用 SQLite `BEFORE UPDATE / DELETE` 触发器硬禁止修改历史，把**快照补数线（DA-009：`r1=25000 -> r2=23000`, `LATE_REFUND_INGESTION`）**和**口径升级线（DA-008：`m1=25000 -> m2=23000`, `METRIC_DEFINITION_UPGRADE`）**两条线分开。跑一下重复投递练习：
   ```powershell
   python labs\lab06_late_data_revision\run_lab06.py --replay-event 5
   ```
   可以看到 `created_flags` 只有第 1 次为 `true`，五元组幂等键保证总版本数稳稳保持在 **2**。重放 `r1` 对照冻结快照 `S0` 精确还原 **25000 分**且 `SHA-256` 一致。
3. **`MIXED_CAUSE` 双顺序拆解**：当 `v1 -> v2` 和 `S0 -> S1` 同时变化时，四个格点为 `25000 / 25000 / 25000 / 23000`。先换定义得 `(0, -2000)`，先换快照得 `(0, -2000)`，把同一个 `-2000` 归给了不同原因，因此系统标记 `MIXED_CAUSE` 并同时给出两种分解。

## 边界说明（约 30 秒）
要说明的边界是：如果物理快照 `S0` 按保留策略过期清理了，系统只能返回 `NON_RECOMPUTABLE_SNAPSHOT_EXPIRED` 和账本归档值 **25000 分**，不能用最新的 `S1` 算出的 `23000` 冒充历史重放。

## 结束语（约 15 秒）
不要原地覆写历史交付，用五态门禁挡住未齐数据，用只追加账本记录每一次重述的原因。谢谢观看。
