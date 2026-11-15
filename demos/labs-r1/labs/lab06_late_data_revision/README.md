# LAB-06｜迟到数据与结果修订（Late-Arriving Data & Result Revision）

## 1. 业务问题与系统冲突

当企业级 Data Agent 进入跨周期持续运营时，针对同一历史统计期间（如 `2026Q3 [2026-07-01, 2026-10-01)`）的先后两次查询，经常出现数值从 **`25000` 分（250.00 元）变为 `23000` 分（230.00 元）（差额 `-2000` 分 / `-20.00` 元）** 的现象。如果系统直接用新数值原地覆盖旧记录，或者缺乏多维版本锚点，就会引发两类严重事故：
1. **审计重放断裂与冗余版本风暴**：月初发布的 `250.00` 元初版报告被覆写丢失，内外部审计无法重现当时的决策依据；而当上游迟到退款完成通知被消息队列重复投递时，系统不断生成 `r3`、`r4` 等多余修订版本。
2. **物理数据快照演进（`S0 -> S1`）与业务指标定义演进（`v1 -> v2`）混淆**：同样是从 `250.00` 元变为 `230.00` 元，究竟是因为季末订单 `L4` 的 `20.00` 元跨期迟到退款刚刚清算入库（DA-009），还是因为管理层将销售指标定义从 `v1`（未扣退款）升级为 `v2`（扣减有效退款）（DA-008）？

## 2. 对应书稿章节与小节

- **第 5 章 5.5.2 节**：指标版本演进中的一致性绑定（DA-008）［X1］［D1］。
- **第 14 章 14.1–14.5 节**：时间演进下的双轴变化与三类数值差异解耦（表 14-1）、报告期间/定义版本/分析依据三元分离（14.2.3）、五态数据就绪门禁（14.3.2 表 14-3：`READY / INCOMPLETE / UNKNOWN / REVIEW_REQUIRED / EVIDENCE_MISMATCH`）、只追加结果重述账本（14.4 图 14-2、表 14-4 `RevisionLedger`），以及同为 `250 -> 230` 的 DA-008 与 DA-009 双线对照推演（14.5 表 14-6）［G1］［X1］［D1］。

## 3. 可验证的架构命题

> **架构命题（LAB-06）**：通过五态数据就绪门禁与只追加重述账本（`AppendOnlyRevisionLedger`），系统可在确定性种子数据上精确区分**轨道 A（DA-009：固定 `v2` 定义，数据快照从 `S0` 演进至 `S1` 补入 `L4` 的 `2000` 分迟到退款，`revision_reason_code = LATE_REFUND_INGESTION`）**与**轨道 B（DA-008：固定 `S1` 快照，指标定义从 `v1` 升级至 `v2`，`revision_reason_code = METRIC_DEFINITION_UPGRADE`）**；旧版本记录 `r1` 与 `m1` 的内容 SHA-256 保持零字节篡改且支持随时重放还原 `25000` 分，重复投递 `S1` 到达事件被五元组幂等键短路拦截而不产生多余版本。

## 4. 运行命令

在 `experiments/` 根目录下执行：

```bash
# 运行 LAB-06 完整实验
python3 labs/lab06_late_data_revision/run_lab06.py

# 仅运行 LAB-06 自动化单元测试断言
python3 -m unittest tests/test_all_labs.py -k TestLab06LateDataRevision -v
```

## 5. 前后输出对照与预期错误

### 5.1 双线演进（DA-009 迟到数据补数 vs DA-008 指标定义升级）对照表

| 对比维度 | 基线（原地覆写可变表） | 轨道 A：DA-009 迟到数据修订 (`S0 -> S1` 演进) | 轨道 B：DA-008 指标定义升级重述 (`v1 -> v2` 演进) |
| :--- | :--- | :--- | :--- |
| **锁定的控制不变量** | 无 | 锁定 `net_sales_v2 (finance-ctx-20261108-r2)` 定义与同一条预聚合 SQL 不变 | 锁定物理数据快照 `S1 (sha256:52c34c...)` 100% 不变 |
| **演进的自变量** | 直接覆盖数值 | 物理快照从 `S0`（L4 退款 0 分，未关账）演进至 `S1`（L4 补入 800+1200=2000 分退款，已关账） | 指标定义从 `v1`（折后未扣退 `ops-ctx-20260901-r1`）升级至 `v2`（扣退净额 `finance-ctx-20261108-r2`） |
| **首版记录 (`r1` / `m1`)** | 被覆盖丢失 | `rev_2026q3_da009_r1`：`25000` 分，状态 `PRELIMINARY_RELEASED`（就绪门禁判为 `INCOMPLETE`） | `rev_2026q3_da008_m1_v1`：`25000` 分，状态 `FORMAL_RELEASED`（`analysis_basis = ORIGINAL_REPORT`） |
| **修订版记录 (`r2` / `m2`)** | 仅剩 `23000` 分 | `rev_2026q3_da009_r2`：`23000` 分，`parent = r1`，`delta = -2000`，状态 `FORMAL_RELEASED` | `rev_2026q3_da008_m2_v2`：`23000` 分，`parent = m1`，`delta = -2000`，状态 `RESTATED` |
| **修订原因码 (`revision_reason_code`)** | 无 | **`LATE_REFUND_INGESTION`** | **`METRIC_DEFINITION_UPGRADE`** |
| **历史首版重放与哈希校验** | 无法重放 | 重放 `S0` 得 **`25000` 分**，`r1_sha256_preserved = true` | 重放 `v1` 得 **`25000` 分** |
| **重复事件幂等测试** | 每次触发均覆写 | 重复投递 `S1` 到达事件：`duplicate_s1_event_short_circuited = true`，总版本数严格保持 **`2`** | 五元组唯一键保护，总版本数严格保持 **`2`** |

### 5.2 五态数据就绪门禁边界拦截验证

- **在 `S0` 未关账时请求正式报送（`FORMAL_REPORTING`）**：门禁判定 `readiness_state = INCOMPLETE`，路由动作为 `WAIT_FOR_EVIDENCE_GATE`（阻断正式放行）。
- **伪造就绪回执（拿 `S0` 就绪证据冒充 `S1` 快照证据）**：门禁判定 `readiness_state = EVIDENCE_MISMATCH`，路由动作为 `BLOCK_BINDING_ERROR`。
- **剥离就绪证据（仅凭算出了 `23000` 分但无水位关账回执）**：门禁判定 `readiness_state = UNKNOWN`，路由动作为 `BLOCK_FORMAL_RELEASE_UNKNOWN_READINESS`。

## 6. 结果解释与适用边界

1. **为什么 `RESTATED` 与 `PRELIMINARY_RELEASED` 属于交付物版本谱系而非单次任务阶段（落实 R1-04）**：单次任务的执行阶段（`TaskLifecycleStage`）在查询核验完成后即到达 `COMPLETED`；而跨期补数或口径升级是通过新建后续任务并在 `RevisionLedger` 中追加指向 `parent_release_id` 的新交付节点来完成的，绝不回头篡改已完成历史任务的内部状态［D1］。
2. **证据标注边界**：底层分区时间戳与 Dataform 断言信号属于 `［G1］`；DA-008 与 DA-009 在同一合成数据集上的双线复算属于 `［X1］`；五态数据就绪门禁与五元组幂等 `RevisionLedger` 属于作者参考架构 `［D1］`。

## 7. 可录屏演示步骤（约 90 秒）

1. **步骤 1（演示轨道 A：S0 初版降级与 S1 迟到退款补数转正，35 秒）**：运行 `python3 labs/lab06_late_data_revision/run_lab06.py`，指向 `"track_a_da009_late_data_revision"`，展示 `S0` 下 `INCOMPLETE -> PRELIMINARY_RELEASED (25000 分)`，以及 `S1` 下追加 `r2 (23000 分, delta = -2000, reason = LATE_REFUND_INGESTION)`。
2. **步骤 2（演示轨道 B：同一快照下 v1 -> v2 定义升级重述对比，30 秒）**：指向 `"track_b_da008_metric_definition_upgrade"`，对比 `r2` 与 `m2` 的 `snapshot_sha256`、`semantic_release_id` 与 `revision_reason_code`，证明系统如何精确区分“数据变了”与“口径变了”。
3. **步骤 3（演示旧版本重放、SHA-256 不可变性与重复事件幂等短路，25 秒）**：指向 `"duplicate_s1_event_short_circuited": true`、`"total_versions_count": 2` 与 `"r1_sha256_preserved": true`。
