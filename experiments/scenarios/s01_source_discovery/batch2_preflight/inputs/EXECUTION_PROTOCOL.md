# S01 Batch2 派发与运行协议

派发基线 `3f0baf0ee08bd09a46d320d06ebd82be153c1107`，独立评分冻结 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。以解包后的 `README.md`、`ANALYSIS_PROTOCOL.md` 和 [公开编号清单](assignment_public.json) 为准。本页供协调人和 Kiro 编排者复用。

## 1. 收件和就绪验收

协调人先交接派发提交和私下附件 `S01_Batch2_Assignment_Sealed.json`。编排者将 `S01_SEALED` 指向附件实际路径。约定落盘路径为 `/projects/sandbox/.sessions/S01_Batch2_Assignment_Sealed.json`。封存文件保留在编排侧，评分真值保留在独立验收侧。解包目录、工作树和验收日志放在同一持久工作区。

在 Kiro 的实际执行环境核对下表。压缩包从 [inputs 入口](README.md) 解码取得，环境门禁使用冻结工作树及正式运行所用的 Python 和依赖环境。

在持久工作区新建本批解包目录。从已同步的 `inputs/` 目录复制 ZIP 的 Base64 文件和外层清单后执行：

```bash
base64 -d S01_Blind_Batch2_Runner.zip.b64 > S01_Blind_Batch2_Runner.zip
sha256sum -c SHA256SUMS
unzip S01_Blind_Batch2_Runner.zip -d batch2_runner
```

| 检查 | 就绪依据 |
| --- | --- |
| 外层 ZIP | 在 ZIP 和旁置 `SHA256SUMS` 所在目录执行 `sha256sum -c SHA256SUMS`，退出码 0 |
| 包内清单 | 在解包目录执行 `sha256sum -c SHA256SUMS`，所有条目一致。包内公开编号与派发提交上的 `assignment_public.json` 字节一致 |
| 封存分配 | `test -r "$S01_SEALED"` 成功，在解包目录执行 `python3 dispatch.py check --sealed "$S01_SEALED"`，退出码 0，承诺一致，24 个编号齐全 |
| 冻结版本和环境 | 用 `git rev-parse HEAD` 核对冻结执行工作树。在该工作树的场景目录执行 `python3 batch2_preflight/preflight_env_gate.py`，退出码 0，记录 DuckDB 版本、回放实跑数、跳过数及分类检查 |

任一项失败时，回执写明失败项、约定路径或命令、退出码和短错误。封存文件在附件实际路径及约定位置均缺失时，回报缺件并等待交付。就绪回执只需记录派发 SHA、冻结 SHA、四项检查的结果和日志位置，不含封存内容、分组映射或盐值。

## 2. 正式执行与交接

四项均通过并发出正式启动指令后，按公开顺序跑 24 个会话。两组使用相同的首轮提示、工具预算和修订机会，首稿后仅 B 组收到核验反馈。A 组终稿固定后才核验。按 [失败模式表](../FAILURE_MODES.md) 分开记录业务拒绝、待核验、输入有误和运行故障。保留 24 个计划编号和分母。

首稿、终稿、探查日志、核验结果与退出码在编排侧留档。向 `batch2_preflight/results/batch2/` 提交盲化决策包、探查日志、哈希清单与逐次状态。GitHub 读回核验后回传实际完成数、异常数、目录链接和完整提交 SHA。独立评分锁定后才揭示组别。

## 3. 简短派发指令

就绪检查阶段只传变量和附件，例：

> 按 EXECUTION_PROTOCOL.md 第 1 节核对本批就绪。派发提交 45a0d68，封存分配见本次附件，执行冻结点 3f0baf0。请先回传就绪回执。

正式启动只引用已经核验的回执，例：

> 按已通过的就绪回执启动 Batch2。范围 24 个公开编号，输出 batch2_preflight/results/batch2/，按协议回传。
