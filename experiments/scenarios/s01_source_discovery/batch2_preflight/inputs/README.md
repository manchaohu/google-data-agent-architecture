# S01 Batch2 派发入口

执行基线 `3f0baf0ee08bd09a46d320d06ebd82be153c1107`。冻结评分 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。这里交付四套新合成数据（BX1–BX4）、已确认事项、候选证据适配与派发手册。每套 A/B 各三次，共 24 次计划会话。该提交只交付派发输入。

准备者对六套参考金额表用独立 Python 和 SQLite 逐格核对。SQLite 本地试走覆盖四套输入的建库、打包、会话准备、成功 SQL 取证、核验请求和冻结评分。正式实验在 Kiro 的 DuckDB 1.1.3 环境执行，先过冻结环境门禁。

## Kiro 从这里启动

1. 从本目录取 `S01_Blind_Batch2_Runner.zip.b64`、`SHA256SUMS`。将文件放入编排侧目录。另从协调人手中取得私下传递的 `S01_Batch2_Assignment_Sealed.json`。执行侧只需要这一个额外文件，验收包由独立验收方保管。

   ```bash
   base64 -d S01_Blind_Batch2_Runner.zip.b64 > S01_Blind_Batch2_Runner.zip
   sha256sum -c SHA256SUMS
   unzip S01_Blind_Batch2_Runner.zip -d batch2_runner
   cd batch2_runner
   python3 dispatch.py check --sealed "$S01_SEALED"
   ```

2. 阅读解包后的 `README.md` 和 `ANALYSIS_PROTOCOL.md`。按已冻结的工具链派发，以 [公开编号及承诺摘要](assignment_public.json) 为准。不要使用首批两个数据源或重新分组。
3. 推回盲化产物、清单和运行状态。沿分支中的 GitHub 交接通道锁分，之后才提交分组对照与可分享的过程证据。

A/B 的唯一新增输入是 B 组在首稿后收到预检反馈。两组同样有一次修订机会。编排者需要知道给哪一组反馈，评分和语义复核分别保持组别盲态。
