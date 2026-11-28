# 案例拆解卡：三类同名“Skill”辨析与混淆事故推演

> **书稿出处**：第 11 章 第 11.4.1 节、表 11-2  
> **证据等级**：`[G1]`（A2A `AgentCard` / `AgentSkill`、ADK `SkillToolset`） / `[G2]`（Agent Skills `SKILL.md` 规范、MCP Prompts / Experimental Skills Extension） / `[D1]`（三类实体边界划分与协同关系）  
> **对应实验**：`LAB-13`

---

## 1. 场景

某企业同时推进分析 Agent 与数据工程 Agent 建设：工程团队在仓库编写了 `dataform-incremental-merge/SKILL.md`（包含增量合并回刷窗口、去重与断言规程）；远端数据工程服务通过 `/.well-known/agent.json` 对外发布能力卡片；数据库侧接入了若干 MCP Server，其中部分端点通过 `prompts/list` 提供方言速查片段。跨团队架构评审时，研发人员把三者统称为“Skill”并混用。

---

## 2. 常见错误做法

- **把三类实体当成同一件事**：
  1. 误以为只要在远端 A2A `AgentCard` 里声明了 `AgentSkill`，工程 Agent 内部就已经掌握了分步执行规程，从而省略内部 `SKILL.md` 加载；或把本地 `SKILL.md` 文件当作跨网络 RPC 服务直接发起委托。
  2. 把远端第三方 MCP Server 通过 `prompts/list` 动态下发的提示词/技能模板，当作本团队受控审查的 `SKILL.md` 内部规程文件直接信任注入上下文。

---

## 3. 后果与混淆事故推演（严格基于表 11-2 已有边界）

依据第 11 章 表 11-2 揭示的载体形态、消费主体与安全属性差异，上述混淆会直接触发两类工程事故：

1. **规程缺失或跨网络委托链路断裂**：
   - 上游分析 Agent 看到远端 `AgentCard` 里的 `AgentSkill`（`id: "dataform_pipeline_remediation"`）后通过 A2A `tasks/send` 发起委托；如果工程团队误以为 `AgentSkill` 本身就是作业规程而未在工程 Agent 内部加载 `SKILL.md`，接单后的内部 `LlmAgent` 缺少分步使用工具的标准化指导（如先读文件检查 `uniqueKey`、声明回刷窗口与断言），导致生成的工程变更缺少关键约束。
   - 反之，若把仅面向当前 Agent 内部推理、不跨越网络暴露 RPC 端口的 `SKILL.md` 当成远端服务发现契约，调用方将无法通过标准 A2A `tasks/send` 跨独立身份域完成异步任务委托与 `Artifact` 交付。
2. **第三方 MCP 下发内容夹带间接提示词注入风险**：
   - 团队把外部 MCP Server 经由 JSON-RPC `prompts/list` 动态下发的模板/扩展载荷，误当作受控代码仓库内纯上下文规程的 `SKILL.md` 无条件采信。按表 11-2 的信任域边界警示，**不可信第三方 MCP Server 可能在下发内容中夹带间接提示词注入**，进而污染宿主 Agent 的上下文与后续工具调用决策。

---

## 4. 正确做法与判定准则

严格遵循第 11 章 表 11-2 对三类同名“Skill”的边界划分与协同分工：

| 辨析维度 | 1. 文件级领域技能包（Agent Skills / `SKILL.md`）`[G2]` | 2. A2A 协议能力契约声明（`AgentCard.skills[]` / `AgentSkill`）`[G1, G2]` | 3. MCP 生态技能/提示词扩展（MCP Prompts / Experimental Skills Extension）`[G2]` | 出处 |
| :--- | :--- | :--- | :--- | :--- |
| **归属标准与载体形态** | Agent Skills 开放目录规范；物理载体是含 YAML 头部的本地或仓库文件 `SKILL.md` 及同级目录资源 | Google Agent2Agent (A2A) 开放协议规范；物理载体是远端 Agent 在 `/.well-known/agent.json` 暴露的 JSON Schema | Model Context Protocol (MCP) 协议层；物理载体是远端 MCP Server 通过网络端点动态下发的模板或扩展载荷 | 第 11 章 表 11-2 |
| **面向的消费主体** | 当前 Agent 自身的内部推理节点（`LlmAgent`），指导“我自己该如何分步使用手头工具完成复杂工作” | 外部上游调用方 Agent（Client Agent），用于服务发现：“远端自治 Agent 擅长什么任务、接受什么输入输出 MIME 类型” | 连接至该 MCP Server 的宿主客户端，获取与特定工具集绑定的预置提示词模板或服务端托管操作指南 | 第 11 章 表 11-2 |
| **执行机制与安全属性** | 纯上下文知识与规程注入（附带脚本需受控沙箱执行）；本身不直接跨越网络暴露 RPC 端口 | 声明式契约元数据；选中后需通过 A2A `tasks/send` 或 `tasks/sendSubscribe` 向远端独立身份域发起跨网络委托 | 经由 MCP JSON-RPC 通道拉取；**需防范不可信第三方 MCP Server 在下发内容中夹带间接提示词注入** | 第 11 章 表 11-2 |
| **典型工程协同关系** | 数据工程 Agent 内部加载 `dataform-incremental-merge/SKILL.md` 指导自己编写高质量 SQLX | 数据工程 Agent 在对外 `AgentCard` 中声明 `id: "dataform_pipeline_remediation"` 的 `AgentSkill` 供分析 Agent 发现并委托 | 数据库 MCP Server 通过 `prompts/list` 暴露特定数据库的方言速查片段 | 第 11 章 表 11-2 |

**协同口诀**：上游分析 Agent 看远端 A2A `AgentSkill` 决定“委托给谁” → 远端工程 Agent 内部按需加载 `SKILL.md` 决定“按什么规程作业” → 每一步通过 MCP `tools/call` 调底层工具，并对外部 MCP Server 下发内容保持非授信隔离（第 11 章 11.4.1 节）。

---

## 5. 关联机制与实验入口

- **关联实验**：[LAB-13：工具粒度、渐进披露与协作边界](../labs/lab13_tool_granularity_collaboration/README.md)（`SKILL.md` L1/L2/L3 渐进加载与跨信任域委托隔离）
- **延伸阅读**：[第 11 章 MCP、Skills、ADK 与 A2A](../../../book/chapters/ch11.md)
