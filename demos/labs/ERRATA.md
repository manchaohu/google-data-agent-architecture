# 书稿与配套实验勘误记录（ERRATA）

> 记录配套实验实现过程中发现的书稿不一致或留白，供后续书稿修订参考；本文件不修改 `book/` 原文。

| 编号 | 书稿位置 | 差异说明 | 实验采用口径 |
| :--- | :--- | :--- | :--- |
| ERR-01 | `book/chapters/ch15.md` 第 15.3.2 节（引用 `ch13` 第 13.3.2 节“七级分母漏斗”） | `ch15` 点名遵守 `ch13` 第 13.3.2 节的七级分母漏斗，但 `book/chapters/ch13.md` 中并不存在该小节及七级漏斗定义 | `LAB-16` 仅实现 `ch15` 自己点名的四个分母计数（`N_assigned`、`N_run`、`N_not_ready`、`N_passed`），不实现七级漏斗 |
| ERR-02 | `book/chapters/ch03.md`、`ch05.md`、`ch07.md` | 明细主键有 `line_id` 和 `sales_line_id` 两种写法；退款金额列有 `refund_amount` 和 `refund_minor` 两种写法 | 统一采用 `line_id`、`refund_minor` |
| ERR-03 | `book/chapters/ch06.md` L178–179 对比 `ch01.md`、`ch02.md`、`ch07.md` | BigQuery 数据源停用 Python 分析的日期出现 `2026-02-11` 与 `2026-03-30` 两种表述 | 实验不依赖此日期，仅记入勘误 |
| ERR-04 | `book/chapters/ch09.md` 图 9-1 与第 9.2 节正文 | 图 9-1 的 L1–L6 命名与第 9.2 节正文命名不一致 | 采用第 9.2 节正文命名 |
| ERR-05 | `book/chapters/ch08.md` 与 `ch10.md` | 下游被阻断的动作状态在第 10 章写 `DISABLED`，在第 8 章写 `SKIPPED` | 统一采用 `SKIPPED` |
| ERR-06 | `book/chapters/ch10.md` L328 起 | SQLX `config` 块中用 `--` 写注释，而 `config` 是 JS 对象语法，应为 `//` | 迷你 Dataform 使用 JSON 配置，不涉及 |
| ERR-07 | `book/chapters/ch01.md`、`ch05.md` | 人工门禁 `G1`–`G4` 与证据等级 `G1`/`G2` 同名；冲突模式 `D1`–`D4` 与证据等级 `D1` 同名 | 实验中写作 `HG1`–`HG4`、`CF1`–`CF4` |
| ERR-08 | `book/chapters/ch14.md` 表 14-4、`ch15.md` | Ch15 引用“五级运行关联账本”，而 Ch13 只定义了三级标识加 `job_id` | 按 Ch13 实际定义实现 |
| ERR-09 | `book/chapters/ch11.md` 表 11-3 与图 11-1、11-2 | A2A 方法名在表 11-3 与图 11-1、11-2 中不一致；`AgentSkill` id 有两种写法 | 协议示意不采用具体方法名 |
| ERR-10 | `book/chapters/ch03.md` L287–289、`ch09.md` | 第 3.6.2 节、第 9 章多处段落重复 | 不影响实验，记入勘误 |
| ERR-11 | `book/chapters/ch05.md` 图 5-1 与正文 | 图 5-1 写“主表 `order_id` 粒度”，正文为明细粒度 | 统一采用明细粒度 |
