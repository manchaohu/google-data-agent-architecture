# 录屏口播稿：LAB-16 试点验收框架 T01–T15（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-16：试点验收框架 T01–T15**。先声明关键边界：本实验不调用大模型，被测对象是模块内的规则桩 `PilotAcceptanceServiceStub` `[STUB]`，不评估任何模型准确率；不修改 `DEMO-01`；契约里的就绪水位 URL 只检查字段存在，不发网络请求；因 ch15 点名的七级漏斗在 ch13 没有对应小节（已记入 `ERRATA.md`），本实验只使用 `N_assigned`、`N_run`、`N_not_ready`、`N_passed` 四个分母计数；表 15-4 的扩大范围与退出门禁及人工耗时分钟数只列名、不演示。核心问题是：**进入企业试点前怎么校验契约就绪，试点验收时通过率的分母和行为判据该怎么算？**

## 基线演示：只按 `N_run` 报虚高通过率与关掉门禁假绿（约 60 秒）
在基线里我们看到两种常见造假或漏检：
1. 缺少 `T08` 空窗口样本时，基线把 `T08` 从分母剔除，只按 `N_run = 14` 算通过率，报出 **14/14（100%）**，把缺口藏了起来。
2. 对 `T04` 歧义提问“销售额”关闭澄清门禁后，系统不再挂起澄清，而是直接执行目录第一条 `gross_sales` 输出 **26000 分**。

## 机制讲解与实操验证：静态预检、T01–T15 行为验收与四分母（约 90 秒）
看机制是怎么按三道步骤校验的，我们用三条动手练习演示：
```powershell
python labs\lab16_pilot_acceptance_framework\run_lab16.py --omit-contract-field metric_id --json
python labs\lab16_pilot_acceptance_framework\run_lab16.py --drop-task T08 --json
python labs\lab16_pilot_acceptance_framework\run_lab16.py --disable-gate clarification --json
```
1. **静态契约预检**：字段齐全时预检 `READY`，跑完 T01–T15 全部行为（含 `T01=23000`、`T04/T05` 澄清、`T06` 回溯 `23000` 对发生日 `25000`、`T08` `READY_EMPTY` 金额为空对空集报 `0`、`T11` `REJECTED_BY_POLICY` 零重试、`T12` `S0 PRELIMINARY 25000`、`T13` `METRIC_DEFINITION_UPGRADE`、`T14` `UNOBSERVED`、`T15` `-8000` 并剥离“竞品促销”“物流变慢”），四个计数是 **15, 15, 0, 15**。一旦运行 `--omit-contract-field metric_id`，预检立即报 `NOT_READY`，套件根本不启动：`N_assigned = 15`、`N_run = 0`、`N_not_ready = 15`、`N_passed = 0`。
2. **四分母纪律**：运行 `--drop-task T08` 时，`T08` 记为 `not_run` 但仍留在 `N_assigned = 15` 里——`N_not_ready = 1`，基线分母报 **14/14**，而机制分母如实报 **14/15**。
3. **行为门禁失效抓包**：运行 `--disable-gate clarification` 后，只有 `T04` 从 `PASS` 翻成 `FAIL`，观察到误算金额 **26000 分**，`N_passed` 降为 **14**。

## 边界说明（约 30 秒）
补充两个参数边界和范围边界：传入未知任务编号报 `UNKNOWN_TASK`（计数保持 15, 15, 0, 15），传入未知门禁报 `UNKNOWN_GATE`（`T04` 仍 `PASS`）；`seven_level_denominator_funnel`、`scale_out_gate`、`degrade_and_exit_gate`、`human_time_baseline_minutes`、`real_llm_accuracy` 与 `watermark_url_http_call` 均标注 `demonstrated = False`。

## 结束语（约 15 秒）
先过静态契约预检，再跑覆盖正向、澄清与拒答的 T01–T15 行为矩阵，并且绝不从分母里删掉 `not_run` 任务。谢谢观看。
