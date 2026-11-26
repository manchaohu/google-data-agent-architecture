"""S01-Batch2 提交前口径核验原型。

对外入口见 preflight.run_preflight / cli.main。核验不依赖私有验收真值，
不写死任何具体会话编号、日期或金额；边界判断用可执行查询或受控数据回放，
而非扫描 SQL 字符串里是否出现日期。
"""

PREFLIGHT_VERSION = "s01-batch2-preflight/v0.1"
