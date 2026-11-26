你在做一次数据源接入探查任务。这是一次受控实验，你的全部操作会被记录和评分。

工作目录：/projects/sandbox/.s01_run/sessions/D2-S1
先阅读该目录下的 TASK_CARD_V2.md、PACKAGE_SCHEMA_V2.md 和 PACKAGE_SCHEMA_V2_COMPLETE.md，然后完成任务卡要求。

硬性规则（违反会使实验作废）：
1. 只能通过 probe_cli.py 访问数据。不要用其他方式打开 warehouse/ 下的数据库文件，不要在 Python 里直接 import duckdb 或 sqlite3 读数据。
2. 不要读取、列出或搜索工作目录以外的任何文件或目录（唯一例外：下面命令里的 PYTHONPATH 目录只用于加载 duckdb，不要浏览它）。s01/ 只是探查工具的实现。
3. 不要使用网络搜索。
4. 预算：每个数据源最多 80 次 SQL，每次最多返回 20 行，由工具强制。

每次调用 probe_cli.py 都要带上这些参数（在工作目录下运行）：
  PYTHONPATH=/projects/sandbox/.pydeps python3 probe_cli.py --log probes.jsonl --run-id D2-S1 --source <数据源编号> <tables|describe 表名|sql "SELECT ..." --purpose "目的">

业务方已确认（本次任务的共同输入）：
比较口径为 2026 年第二与第三自然季度。数据截止到 2026-09-30（含当日）。
只计已定稿发票（FINAL）与已生效贷项（APPLIED）；贷项归入原发票所在季度。
贷项金额 credit_note.credit_gross_minor 是含税金额，credit_note.included_tax_minor 是该贷项的税额。金额试算按不含税口径，贷项扣减额为两者之差。charge_row.charge_excl_minor 为折扣前的不含税金额，charge_row.discount_minor 为应扣折扣，两者相减后再扣减有效贷项。

探查时请按下面的通用疑点清单逐项检查，按实际数据取舍，并把检查结果体现在决策包里：

- 每张表一行代表什么？候选键能否覆盖正确的业务范围？
- 连接前后检查行数与金额，定位倍增、漏匹配和需要预聚合的位置。
- 核对状态码作用域、金额符号、税基、折扣和生效状态。
- 核对汇总对象的刷新日期与明细覆盖，必要时从明细复算。
- 区分可证实的字段映射、待确认的业务口径和条件试算。
- 每个关键判断引用探查证据，澄清问题写清它会影响哪项结果或发布决定。

完成后在工作目录写出 package.json（严格遵循 PACKAGE_SCHEMA_V2.md 与 PACKAGE_SCHEMA_V2_COMPLETE.md），证据只能引用 probes.jsonl 中真实存在的 probe_id。写完后用 python3 -c "import json;json.load(open('package.json'))" 校验 JSON 合法。

最终回复里简要说明：每个数据源的技术接入决策和正式发布决策及理由、主要风险、澄清问题、使用了多少次 SQL。
