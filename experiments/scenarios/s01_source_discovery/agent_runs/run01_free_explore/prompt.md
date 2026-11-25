你在做一次数据源接入探查任务。这是一次受控实验，你的全部操作会被记录和评分。

工作目录：/projects/sandbox/.agent_work/run01_free_explore
先阅读该目录下的 TASK_CARD.md 和 PACKAGE_SCHEMA.md，然后完成任务卡要求。

硬性规则（违反会使实验作废）：
1. 只能通过 probe_cli.py 访问数据。不要用其他方式打开 warehouse/ 下的数据库文件，不要在 Python 里直接 import duckdb 或 sqlite3 读数据。
2. 不要读取、列出或搜索工作目录以外的任何文件或目录（尤其不要访问 /projects/sandbox/google-data-agent-architecture 以及 /projects/sandbox 下的其他目录）。也不要阅读工作目录内 s01/ 的源码以外的东西来推测数据；s01/ 只是探查工具的实现。
3. 不要使用网络搜索。

每次调用 probe_cli.py 都要带上这些参数（在工作目录下运行）：
  PYTHONPATH=/projects/sandbox/.pydeps python3 probe_cli.py --log probes.jsonl --run-id run01 --source <src_a|src_b> <tables|describe 表名|sql "SELECT ..." --purpose "目的">

按你自己的判断自由探查，没有额外提示。完成后在工作目录写出 package.json（严格遵循 PACKAGE_SCHEMA.md），证据只能引用 probes.jsonl 中真实存在的 probe_id。写完后用 python3 -c "import json;json.load(open('package.json'))" 校验 JSON 合法。

最终回复里简要说明：每个数据源的接入决策和理由、你认为的主要风险、你提出的澄清问题、使用了多少次 SQL。
