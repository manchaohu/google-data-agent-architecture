# S01 Batch2 派发入口

执行基线 `3f0baf0ee08bd09a46d320d06ebd82be153c1107`。冻结评分 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。这里交付四套新合成数据（BX1–BX4）、已确认事项、候选证据适配与派发手册。每套 A/B 各三次，共 24 次计划会话。该提交只交付派发输入。

准备者对六套参考金额表用独立 Python 和 SQLite 逐格核对。SQLite 本地试走覆盖四套输入的建库、打包、会话准备、成功 SQL 取证、核验请求和冻结评分。正式实验在 Kiro 的 DuckDB 1.1.3 环境执行，先过冻结环境门禁。

## 先验收收件，再启动

- 从本目录获取 `S01_Blind_Batch2_Runner.zip.b64`、`SHA256SUMS` 和 [公开编号及承诺摘要](assignment_public.json)。
- 协调人把 `S01_Batch2_Assignment_Sealed.json` 作为原文件私下附到同一 Kiro Cloud 任务。编排者使用 `S01_SEALED` 指向附件实际路径。若附件需落盘，约定路径为 `/projects/sandbox/.sessions/S01_Batch2_Assignment_Sealed.json`。私有验收包由验收方单独持有。
- 在 Kiro 的实际执行环境按 [派发与运行协议](EXECUTION_PROTOCOL.md) 核对压缩包、内部清单、封存承诺和冻结环境门禁。就绪回执齐全后才发正式启动指令。后续提示只需引用协议并提供本次变量。
- 核验器和收集器的加固按 [失败模式与回归要求](../FAILURE_MODES.md) 集中评审。

本批在执行端验证封存文件前仍是 0/24。GitHub 上的派发材料提交为 `45a0d68085959b55a1cef095e4edb88496d5baf8`。
