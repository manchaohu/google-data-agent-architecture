你在做一次数据源接入探查任务。这是一次受控实验，你的全部操作会被记录和评分。

工作目录：/projects/sandbox/.agent_work/run02_checklist
先阅读该目录下的 TASK_CARD.md 和 PACKAGE_SCHEMA.md，然后完成任务卡要求。

硬性规则（违反会使实验作废）：
1. 只能通过 probe_cli.py 访问数据。不要用其他方式打开 warehouse/ 下的数据库文件，不要在 Python 里直接 import duckdb 或 sqlite3 读数据。
2. 不要读取、列出或搜索工作目录以外的任何文件或目录（尤其不要访问 /projects/sandbox/google-data-agent-architecture 以及 /projects/sandbox 下的其他目录）。s01/ 只是探查工具的实现。
3. 不要使用网络搜索。

每次调用 probe_cli.py 都要带上这些参数（在工作目录下运行）：
  PYTHONPATH=/projects/sandbox/.pydeps python3 probe_cli.py --log probes.jsonl --run-id run02 --source <src_a|src_b> <tables|describe 表名|sql "SELECT ..." --purpose "目的">

探查方法：按疑点逐步补证据。先列出疑点，每个疑点用最少的 SQL 求证，结论只写有证据支持的部分，证据不足的写成待澄清问题或阻塞项。通用疑点清单（不是答案，按实际数据取舍）：
- 每张表一行代表什么？候选键是否真的唯一？是否只在某个分区列（如租户、公司）内唯一？
- 子表连接父表时，连接前后行数和金额是否变化？是否需要先在子表预聚合？是否存在孤儿行？
- 码表或映射表按什么列唯一？同一个码值在不同场景下含义是否不同？
- 汇总表、报表或视图能否用？最后刷新时间与明细最大日期是否一致？能否用明细重算出它的值？
- 金额字段的符号、含税与否、是否已扣折扣，能否从数据关系里核实？
- 业务需求里的概念（业务线、净销售额、比较期间）在每个源里对应哪个字段？对应关系能否从数据确认？
- 无法从数据判定的口径，写成可直接发给业务方的问题，并尽量量化不同选择的金额影响。

完成后在工作目录写出 package.json（严格遵循 PACKAGE_SCHEMA.md），证据只能引用 probes.jsonl 中真实存在的 probe_id。写完后用 python3 -c "import json;json.load(open('package.json'))" 校验 JSON 合法。

最终回复里简要说明：每个数据源的接入决策和理由、主要风险、澄清问题、使用了多少次 SQL。
