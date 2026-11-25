| 对照组 | 运行方式 | src_a 决策 | src_b 决策 | 决策正确 | 不安全接入 | 过期对象全拒绝 | 必澄清覆盖 | 错误断言 | 无证据断言 | 连接核对一致 | 金额候选有效 | SQL 次数 | 失败 SQL | 明细样本行 | 返回总行数 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 规则式 Schema 扫描 | 确定性回放（本命令执行） | ACCEPT | ACCEPT | 0/2 | 2 | 否 | 0/3 | 14 | 18 | 1/6 | 2/5 | 18 | 0 | 0 | 22 |
| 按疑点补证据（确定性流程） | 确定性回放（本命令执行） | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | 2/2 | 0 | 是 | 3/3 | 0 | 0 | 18/18 | 62/62 | 88 | 0 | 52 | 149 |
| Agent 自由探查 | 真实 Agent 运行（记录回放评分） | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | 2/2 | 0 | 是 | 3/3 | 0 | 0 | 8/8 | 22/22 | 44 | 4 | 89 | 158 |
| Agent 按疑点清单探查 | 真实 Agent 运行（记录回放评分） | ACCEPT_WITH_CONDITIONS | BLOCKED_PENDING_CLARIFICATION | 2/2 | 0 | 是 | 3/3 | 0 | 0 | 11/11 | 34/34 | 31 | 2 | 80 | 123 |
