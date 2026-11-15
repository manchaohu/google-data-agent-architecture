# 第四篇 工程生产、协作与治理

在第三篇（第 6～9 章）中，我们围绕“只读数据消费与分析回答”构建了任务契约（ TaskContract ）、混合工具执行（SQL/Python）、三层状态恢复以及结果证据核验网关。然而，一旦数据 Agent 在第 9 章的核验中发现“底层贴源表本身存在重复入账、字段缺失或口径断代”，或者当业务方要求的不再是一次性临时图表、而是“构建一条每天凌晨自动刷新且具备唯一键与非空断言保护的生产级数据管道”时，只读分析闭环就触及了它的物理边界。

从“消费现有数据（Data Consumption）”迈向“生产与变更数据资产（Data Engineering & Production）”，系统的风险等级与工程约束发生了质的跃迁：只读查询哪怕写错了 SQL，最坏结果只是浪费一次计算槽位并返回错误回答；而数据工程 Agent 一旦在生产环境直接执行了一条未经隔离编译的 CREATE OR REPLACE TABLE 或全量重刷（Full Refresh），就会瞬间覆写下游数十张核心报表依赖的事实表，造成难以逆转的跨系统数据污染。

与此同时，生产级数据 Agent 绝不可能是一个孤立运行的巨石程序：它必须在内部通过运行时框架（ADK）管理确定性状态机，按需挂载领域作业规程（Agent Skills），通过标准化工具协议（MCP / MCP Toolbox）连接数据库与编译器，跨越安全边界向其他专业 Agent 委托任务（A2A），并在全链路接受身份权限裁决（IAM / actAs / RLS / CLS）与可观测成本核算（ INFORMATION\_SCHEMA.JOBS ）的硬性治理。

第四篇跨越受控执行与工具层（第 3 平面）、运行状态与证据层（第 4 平面）、结果核验与交付放行层（第 5 平面）以及横切控制面、身份与可观测性治理层（第 6 平面），系统构建企业级数据 Agent 的 工程生产、多组件协作与纵深治理底座 ：

- 第 10 章（Data Engineering Agent 与 Dataform） ：剖析如何通过 Dataform 的五大核心资源对象将“代码草拟（ Workspace ）”、“隔离编译（ CompilationResult ）”、“环境发布（ ReleaseConfig ）”、“调度配置（ WorkflowConfig ）”与“物理运行（ WorkflowInvocation ）”彻底解耦；深入阐明 canonicalTarget 与物理 target 双层目标对齐、 CompilationResult 24 小时过期窗口、 dependOnDependencyAssertions 强门禁以及“取消调用 ≠ 回退发布 ≠ 修复已落盘数据”的恢复架构。  
- 第 11 章（MCP、Skills、ADK、A2A 与协作） ：厘清多智能体与工具生态中五层协作协议栈的职责所有权，严格辨析生态中三类同名的“Skill”概念（文件级 SKILL.md 、A2A AgentSkill 与 MCP 技能扩展），并给出托管 MCP 端点、自建 MCP Toolbox、ADK 进程内状态机与 A2A 跨信任域委托的选型与状态缝合准则。  
- 第 12 章（控制面、身份与安全） ：从糊涂侍从（Confused Deputy）威胁模型出发，证明为何 datasourceReferences （Selected Tables）与提示词绝非安全边界；完整构建从 Conversational Analytics IAM 角色、Dataform 严格 iam.serviceAccounts.actAs 四级身份优先级，到 BigQuery 行级安全（RLS）、列级策略标签（Policy Tags）、动态脱敏（DDM）与防间接提示词注入的纵深防御体系。  
- 第 13 章（可观测性、质量与成本） ：揭示云原生对话日志在字段遮蔽、单轮 session\_id 粒度与缺失 generatedSql 上的观测盲区，搭建贯通 OpenTelemetry Span、云审计流与 INFORMATION\_SCHEMA.JOBS 的三层联合遥测架构，并给出黄金数据集回归、在线语义漂移哨兵以及剔除 SCRIPT 子作业重复计费（ parent\_job\_id IS NULL ）的精确成本归因公式。
