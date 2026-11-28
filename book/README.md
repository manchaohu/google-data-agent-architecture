# 《Google Data Agent 架构解析》

> 面向一线开发工程师、数据工程师与系统架构师的深度工程架构专著（采用“通用工程原理 → Google Cloud 产品设计与技术实现剖析 → 开源竞品深度对照 → 章末统一实战演练”递进结构）

## 全书结构与阅读说明

* **通用原理与厂商实现解耦**：全书共五篇十五章。各章前半部分专注阐述与具体云平台无关的第一性工程原理、状态机不变量与架构权衡（零厂商术语、零分散举例）；涉及具体云产品契约的 13 个核心章节单设独立章节深入剖析 **Google Cloud 产品设计哲学与核心技术实现**，并与主流开源竞品（**Wren AI / Wren Engine、OpenMetadata、dbt Core、Vanna.AI、LangGraph、CrewAI / AutoGen、Apache Ranger、Langfuse、Apache Iceberg**）开展全方位深度对照；第 9 章（结果核验与证据链）与第 15 章（落地路线图与成熟度治理）则保持跨平台普适的纯通用工程治理纯度。
* **配套离线代码实验**：仓库 `demos/labs-r1/` 目录收录与全书核心架构原语完全对齐的 6 个离线实验（`LAB-01` 至 `LAB-06`）与 1 个端到端串联演示（`DEMO-01`），可直接运行验证。
* **全书事实审计报告**：参见 [`AUDIT_REPORT.md`](AUDIT_REPORT.md)，完整记录对协议字段名、状态枚举与跨章一致性的核查与修正明细。

---

## 全书总目录

### [第一篇：Data Agent 的业务内涵、参考架构与 Google 实现](parts/part-01.md)
* [第 1 章 业务负载边界与可控设计基线](chapters/ch01.md)（对标开源：Wren AI + dbt Core）
* [第 2 章 六平面参考架构与 Google 产品实现](chapters/ch02.md)（对标开源：Wren AI + OpenMetadata + dbt Core）

### [第二篇：企业数据上下文](parts/part-02.md)
* [第 3 章 静态目录元模型与并发写集治理](chapters/ch03.md)（对标开源：OpenMetadata）
* [第 4 章 动态上下文供给与完备性门禁](chapters/ch04.md)（对标开源：Wren AI 语义检索与剪枝管线）
* [第 5 章 可执行指标定义、可信查询与缓存隔离](chapters/ch05.md)（对标开源：Wren Engine 可编译语义层）

### [第三篇：数据 Agent 的任务与运行时](parts/part-03.md)
* [第 6 章 问题理解、任务建立与执行规划](chapters/ch06.md)（对标开源：Vanna.AI）
* [第 7 章 SQL、Python 与工具执行](chapters/ch07.md)（对标开源：PandasAI / 自由 Code Interpreter）
* [第 8 章 会话、状态和恢复](chapters/ch08.md)（对标开源：LangGraph Checkpointer）
* [第 9 章 结果核验、证据链与可信交付](chapters/ch09.md)（纯通用质量治理章）

### [第四篇：工程生产、协作与治理](parts/part-04.md)
* [第 10 章 数据工程变更与声明式管道生命周期](chapters/ch10.md)（对标开源：dbt Core）
* [第 11 章 协作协议栈：MCP、Agent Skills、ADK 与 A2A](chapters/ch11.md)（对标开源：CrewAI / AutoGen）
* [第 12 章 控制面、身份与安全](chapters/ch12.md)（对标开源：Apache Ranger + `sqlglot` AST 改写网关）
* [第 13 章 可观测性、审计合规与 FinOps 成本归因](chapters/ch13.md)（对标开源：Langfuse / OpenLLMetry + OpenCost）

### [第五篇：演化、结果修订与企业采用](parts/part-05.md)
* [第 14 章 语义演进、迟到数据与受控结果修订](chapters/ch14.md)（对标开源：Apache Iceberg + Great Expectations / Soda）
* [第 15 章 企业级落地路线图、准入门禁与成熟度治理](chapters/ch15.md)（纯通用治理路线图章）
