# 《Google Data Agent 架构解析》

> 面向一线软件工程师、数据工程师、全栈与 AI 应用开发工程师、系统架构师及数据治理负责人的工程架构专著（五篇十五章 · 42 幅出版级矢量架构图 · 31 张精简工程对照表）

## 全书说明

- **面向工程师的实战可读性体例**：全书以分布式数据系统与软件工程的第一性原理为骨架，按“生产失效现场 → 数据库表/代码与架构图示 → 协议实现与开源对照 → 真实业务切面案例”的自然节奏展开；每章聚焦唯一主讲权，直接落到表结构、SQL、协议载荷、拦截中间件与可运行配置。
- **Google Cloud 深度解剖与主流开源栈对照**：深度解析 BigQuery、Knowledge Catalog、Conversational Analytics API、Data Engineering Agent、Dataform、Data Agent Kit（DAK v1.3.0）、ADK、MCP 与 A2A，并逐章对照 OpenMetadata、Wren AI / Wren Engine、Vanna.AI、PandasAI、LangGraph、dbt Core、CrewAI / AutoGen、Apache Ranger、Langfuse / OpenCost 与 Apache Iceberg；第 15 章提供面向非 GCP 与多云团队的四步渐进切入路线、`release_guard.yaml` 版本锁及全书工作场景速查表。
- **书前页与图表总索引**：阅读路径、统一术语表与 42 幅插图（书前页 1 幅 + 正文 41 幅）、31 张对照表索引详见 [`front-matter.md`](front-matter.md)。
- **配套离线代码实验**：仓库 `demos/labs/` 目录收录与全书核心原语对齐的合成基准数据与 16 组可运行离线验证脚本（`lab01`–`lab16` 及端到端演示）。

---

## 全书总目录

### [书前页：本书定位、术语表、阅读导航与全书图表索引](front-matter.md)

### [第一篇：Data Agent 的业务内涵、参考架构与 Google 实现](parts/part-01.md)
* [第 1 章 业务负载边界与可控设计基线](chapters/ch01.md)（开源对照：Wren AI + dbt Core）
* [第 2 章 六平面参考架构与 Google 产品实现](chapters/ch02.md)（开源对照：Wren AI + OpenMetadata + dbt Core）

### [第二篇：企业数据上下文](parts/part-02.md)
* [第 3 章 静态目录元模型与并发局部更新](chapters/ch03.md)（开源对照：OpenMetadata）
* [第 4 章 动态上下文供给与完备性校验](chapters/ch04.md)（开源对照：Wren AI 语义检索与剪枝管线）
* [第 5 章 可执行指标定义、可信查询与缓存隔离](chapters/ch05.md)（开源对照：Wren Engine 可编译语义层）

### [第三篇：数据 Agent 的任务与运行时](parts/part-03.md)
* [第 6 章 问题理解、任务建立与执行规划](chapters/ch06.md)（开源对照：Vanna.AI）
* [第 7 章 SQL、Python 与工具执行](chapters/ch07.md)（开源对照：PandasAI / 动态 Python 沙箱）
* [第 8 章 会话、状态和恢复](chapters/ch08.md)（开源对照：LangGraph Checkpointer）
* [第 9 章 结果核验、证据链与可信交付](chapters/ch09.md)（跨平台通用质量治理）

### [第四篇：工程生产、协作与治理](parts/part-04.md)
* [第 10 章 数据工程变更与声明式管道生命周期](chapters/ch10.md)（开源对照：dbt Core + Git CI/CD）
* [第 11 章 协作协议栈：MCP、Agent Skills、ADK 与 A2A](chapters/ch11.md)（开源对照：CrewAI / AutoGen）
* [第 12 章 控制面、身份与安全](chapters/ch12.md)（开源对照：Apache Ranger + `sqlglot` AST 改写网关）
* [第 13 章 可观测性、审计合规与 FinOps 成本归因](chapters/ch13.md)（开源对照：Langfuse / OpenLLMetry + OpenCost）

### [第五篇：演化、结果修订与企业采用](parts/part-05.md)
* [第 14 章 语义演进、迟到数据与版本化结果修订](chapters/ch14.md)（开源对照：Apache Iceberg + Great Expectations / Soda）
* [第 15 章 企业级落地路线图、验收标准与成熟度治理](chapters/ch15.md)（含 15.5 节核心认知与真实工作场景速查表）
