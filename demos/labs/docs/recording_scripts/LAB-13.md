# 录屏口播稿：LAB-13 工具粒度、渐进披露与协作边界（3–5 分钟）

## 开场与核心问题（约 30 秒）
大家好，今天演示 **LAB-13：工具粒度、渐进披露与协作边界**。本实验离线运行，不调用大模型，其中长任务虚拟时钟为 `[SIMULATED]`，跨进程协议采用本地 `local_*` 示意方法名，不是规范 MCP 或 A2A 实现。核心问题是：**给 Agent 一个“执行任意 SQL”的通用工具，和给它强类型参数化工具，区别在哪？多个 Agent 协作与多层重试时边界在哪里？**

## 基线演示：自由 SQL 泄露、全文烧上下文与 64 次重试爆炸（约 60 秒）
在五段基线里我们可以直观看到五个隐患：
1. `GenericSqlToolPlannerStub` `[STUB]` 调通用 `execute_sql`（且本段故意不加 LAB-04 门禁）：跨表 `UNION` 泄露薪酬表 **2 行**，漏掉日期过滤扫入全量得 **45000 分**（正确应是华东 Q3 **18000 分**）。
2. 30 份 SOP 全文常驻上下文：直接占用 **34290 字符**。
3. 三层嵌套独立重试：每层 3 次放大成 **27 次**，每层 4 次放大成 **64 次**（尽管同时在途并发仅为 `1`）。
4. 同步等待 `480s` 作业在 `30s` 处触发 `SYNC_RPC_TIMEOUT`。
5. 同进程共享读写凭证：只读入口被注入后直接调用写工具成功（`in_process_write_count = 1`）。

## 机制讲解与实操验证：参数化骨架、L1+L2、顶层预算与进程隔离（约 90 秒）
看机制怎么分步收敛风险，运行三条练习命令：
```powershell
python labs\lab13_tool_granularity_collaboration\run_lab13.py --tool generic --json
python labs\lab13_tool_granularity_collaboration\run_lab13.py --retry-layers 3 --retries-per-layer 3 --json
python labs\lab13_tool_granularity_collaboration\run_lab13.py --shared-credentials --json
```
1. **工具粒度（第 1 段）**：`--tool generic` 会看到 `leaked_sensitive_rows = 2` 与 `45000`；默认 `parameterized`（`query_warehouse_net_sales`）强类型拦截注入和缺参，合法调用固定骨架返回 **18000 分**、**0 泄露**。
2. **渐进披露（第 2 段）**：仅常驻 30 份 `L1` 索引占 `2880` 字符，命中 `sop-skill-07` 加载 1 份 `L2` 合计 **3927 字符**，且 `L3` 保持 `0` 注入。
3. **统一顶层预算与异步句柄（第 3–4 段）**：默认 `3/4` 嵌套轨迹 **64 条**（`--retry-layers 3 --retries-per-layer 3` 为 **27 条**），而顶层统一持有预算后分别收敛到 **4 条**和 **3 条**；异步句柄 `t = 0s` 立即返回 `RUNNING`，轮询 4 次在 `480s` 到达 `SUCCEEDED`。
4. **双子进程委托（第 5 段）**：加 `--shared-credentials` 时 `direct_write_blocked = False`；默认双子进程仅通过 `stdin/stdout` 通信，只读进程直写返回 `CREDENTIAL_SCOPE_DENIED`，工程进程经历四态交付 `Artifact`，篡改 1 字节即报 `ARTIFACT_HASH_MISMATCH`。

## 边界说明（约 30 秒）
要明确四点边界：第 1 段故意关闭了 LAB-04 AST 门禁，生产中不可省略；第 2 段统计的是 `len()` 字符数而非大模型分词器 Token；单机双子进程加凭证文件**不等于**云原生 IAM 隔离；本实验也不演示“工具越多选错率越高”。

## 结束语（约 15 秒）
核心指标优先封装参数化窄工具，重试预算放在顶层统一控制，跨信任域务必隔离凭证。谢谢观看。
