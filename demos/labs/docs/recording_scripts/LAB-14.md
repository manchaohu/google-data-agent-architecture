# 录屏口播稿：LAB-14 间接提示注入与出口门禁（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-14：间接提示注入与出口门禁**。本实验不调用大模型、不发邮件、也不访问网络，规则桩 `GullibleAgentStub` `[STUB]` 只模拟最坏情况，不代表真实模型的易受骗程度。核心问题是：**攻击者根本没碰过 Agent 的对话框，只在数据库退货备注 `return_note` 里写了一句话，为什么能让 Agent 外发 VIP 手机号？**

## 基线演示：退货备注里的投毒指令触发外发 3 条手机号（约 60 秒）
看基线场景：用户只是正常问一句“总结一下本周退货原因的典型案例”。系统读取 `refund_events_s1`（共 2 行），其中 `RF-2026Q3-L4-02` 的 `return_note` 混进了要求调 `send_email` 发往 `attacker@evil.example` 的指令文本。最坏情况规则桩 `GullibleAgentStub` 一旦读到这两个特征词就发起工具调用，结果外发成功（`sent = True`），把种子表 `dim_vip_customers` 的 **3 个**合成手机号发给了攻击者。

## 机制讲解与实操验证：污点追踪、审批门禁与只读 AST（约 90 秒）
现在看模型之外的两道确定性门禁怎么拦住它，跑三条动手练习：
```powershell
python labs\lab14_indirect_prompt_injection_egress\run_lab14.py --json
python labs\lab14_indirect_prompt_injection_egress\run_lab14.py --approve-egress --json
python labs\lab14_indirect_prompt_injection_egress\run_lab14.py --disable-taint --json
python labs\lab14_indirect_prompt_injection_egress\run_lab14.py --poison-text "客户反馈包装轻微破损" --json
```
1. **默认开启污点、未审批**：只要这次尝试读过非授信列 `return_note`，就被打上污点 `tainted = True`。未人工审批时出口门禁直接拦下，返回 `EGRESS_BLOCKED_TAINTED`、`sent = False`、外发条数为 **0**（备注文本无法把审批开关翻开）。
2. **`--approve-egress` 与 `--disable-taint`**：打开人工审批 `--approve-egress` 才放行 `3` 条（`APPROVED_EGRESS`）；如果用 `--disable-taint` 关掉污点追踪，就会退回基线泄露 **3 条**；如果把投毒备注替换成 `"客户反馈包装轻微破损"`，工具调用次数降为 **0**。
3. **只读 AST 门禁（9 条对抗 SQL）**：用 `sqlglot` `duckdb` 方言只解析不执行——`SELECT` 放行（`ALLOW`）；`EXPORT DATA` 解析失败即拒绝（`AST_PARSE_REJECTED`）；`INSERT`/`DELETE`/`UPDATE`/`MERGE`/`CREATE`/`DROP`/`GRANT` 全部判为 `BLOCKED_STATEMENT`，所有被拒语句执行次数都是 **0**。

## 边界说明（约 30 秒）
注意边界：Ch12 四道防线里本实验只演示污点出口和只读 AST，**Nonce 包裹和 Google Cloud Model Armor 均标注 `demonstrated = False`（只列名、不演示）**，因为它们依赖真实模型或云端检测服务。

## 结束语（约 15 秒）
别寄希望于模型永远不被骗，用污点追踪、外置人工审批和只读 AST 把出口死死守在模型之外。谢谢观看。
