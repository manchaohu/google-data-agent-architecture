# 《Google Data Agent 架构解析》配套离线实验工程

> **重要声明**：本工程全部实验**在本地离线运行，不连接 Google Cloud，不调用任何大语言模型（LLM）API**。所有“模型规划/审批/易受骗”行为均由确定性规则桩（`[STUB]`）代替，不评估任何真实大模型的准确率。

跑完任意一个实验后，你应当能说清三件事：
1. **没有这个机制时会出什么错**（在基线阶段看到具体的错误数字或错误状态，例如 `35000` 分而非 `23000` 分）。
2. **加上机制后在哪一步被什么规则拦下**（控制面、AST 门禁、状态机、账本或基准对账如何生效）。
3. **这个机制本身的边界在哪里、防不住什么**（避免把局部防线当成万能方案）。

---

## 1. 快速开始（Windows PowerShell 与 Linux）

依赖锁定在 [pyproject.toml](pyproject.toml)：Python `>= 3.10`、`duckdb==1.1.3`、`sqlglot==30.35.0`。

### Windows PowerShell

```powershell
cd demos\labs
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .

# 运行前清除 DATA_AGENT_ENGINE，确保使用原生 DuckDB
$env:PYTHONIOENCODING = "utf-8"
Remove-Item Env:DATA_AGENT_ENGINE -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe run_all.py --clean --engine native
```

### Linux / macOS (bash)

```bash
cd demos/labs
python -m venv .venv
.venv/bin/python -m pip install -e .

# 运行前清除 DATA_AGENT_ENGINE，再用原生 DuckDB 运行全套实验
unset DATA_AGENT_ENGINE
.venv/bin/python run_all.py --clean --engine native
```

*(提示：若在同一工作区同时使用 Windows 与 WSL Linux，为避免 `.venv` 二进制冲突，可将 Linux 虚拟环境放在仓库外，例如 `~/.venvs/data-agent-labs`。单独运行某个实验时，可执行 `python labs/<实验目录>/<入口脚本>.py`，追加 `--json` 输出完整结构化证据 JSON。)*

---

## 2. 引擎模式与降级行为

引擎探测逻辑位于 [engine.py](src/data_agent_labs/engine.py)：

- **默认 `auto` 模式**：在未设置 `DATA_AGENT_ENGINE` 时，只要当前环境能够导入 `duckdb`，自动走**原生 DuckDB**（`native-duckdb-1.1.3`）。
- **降级兼容层（`compat`）**：当设置 `DATA_AGENT_ENGINE=compat`（或 `--engine compat`）或环境中缺少 `duckdb` 时，自动回退到 Python 标准库 `sqlite3`，并在输出顶部打印醒目的 **`[ENGINE: DEGRADED FALLBACK]`** 警告横幅。
- **`native_duckdb` 能力要求**：凡在注册表中声明 `required_capabilities` 包含 `native_duckdb` 的实验（`LAB-10`、`LAB-11`、`LAB-12`、`DEMO-02`），在降级模式下会明确标记为 **`SKIP`** 并说明原因，绝不静默伪装成通过；需要 `sqlglot` 的实验在缺少 `sqlglot` 时同样标记 `SKIP`。

---

## 3. 实验总表（18 个正式项，按 `registry.py` 顺序）

> 注：[lab00_example](labs/lab00_example/README.md)（`LAB-00`）仅用于框架自检示例（`is_official = False`），不进入默认总表（如需一并执行，向 `run_all.py` 追加 `--include-example`）。

| 编号 | 名称 | 对应章节 | 必需能力 | 实验说明入口 |
| :--- | :--- | :--- | :--- | :--- |
| `LAB-01` | 任务状态与断流恢复 | Ch02, Ch06 (6.2), Ch08 (8.1.2, 8.3.1–8.3.3), Ch09 (9.3.1) | `()` | [README](labs/lab01_task_recovery/README.md) |
| `LAB-02` | 目录知识与动态上下文 | Ch03 (3.2–3.7), Ch04 (4.1–4.7, 表 4-2) | `()` | [README](labs/lab02_catalog_context/README.md) |
| `LAB-03` | 指标口径、Verified Queries 与缓存隔离 | Ch03 (3.4.2), Ch05 (5.1–5.5, 表 5-1, 第 5.3.2 节, 图 5-1) | `()` | [README](labs/lab03_metrics_verified_queries/README.md) |
| `LAB-04` | 执行权限的三层边界 | Ch07 (7.4, 7.5), Ch12 (12.1–12.6, 表 12-1, SEC-GATE-01–04) | `sqlglot` | [README](labs/lab04_authz_boundary/README.md) |
| `LAB-05` | 运行观测与成本防重账 | Ch09 (9.1–9.4), Ch13 (13.1–13.5, 第 13.2.2 节, 图 13-2) | `()` | [README](labs/lab05_evidence_observability/README.md) |
| `LAB-06` | 迟到数据、口径升级与重述账本 | Ch05 (5.5.2), Ch14 (14.1–14.5, 表 14-1/14-2, 第 14.2.3 节) | `()` | [README](labs/lab06_late_data_revision/README.md) |
| `DEMO-01` | 从业务问题到可追溯交付 | Ch01, Ch06–Ch09, Ch12, Ch13 | `sqlglot` | [README](labs/demo01_end_to_end/README.md) |
| `LAB-07` | 目录元数据写入的陷阱 | Ch03 | `()` | [README](labs/lab07_catalog_metadata_write/README.md) |
| `LAB-08` | 任务契约与澄清路由 | Ch01, Ch02, Ch06 | `sqlglot` | [README](labs/lab08_task_contract_clarification_routing/README.md) |
| `LAB-09` | 流式执行证据与结果完整性 | Ch07 | `sqlglot` | [README](labs/lab09_streaming_evidence_completeness/README.md) |
| `LAB-10` | 技术全绿不等于业务正确 | Ch09 | `sqlglot`, `native_duckdb` | [README](labs/lab10_technical_success_semantic_gate/README.md) |
| `LAB-11` | Dataform 隔离编译与写集审查 | Ch10 (10.2–10.3, 表 10-2) | `sqlglot`, `native_duckdb` | [README](labs/lab11_dataform_compile_writeset/README.md) |
| `LAB-12` | 断言门禁、部分失败与恢复 | Ch08 (8.4), Ch10 (10.4–10.6) | `native_duckdb` | [README](labs/lab12_assertion_gate_recovery/README.md) |
| `LAB-13` | 工具粒度、渐进披露与协作边界 | Ch11 (11.3–11.5) | `sqlglot` | [README](labs/lab13_tool_granularity_collaboration/README.md) |
| `LAB-14` | 间接提示注入与出口门禁 | Ch12 | `sqlglot` | [README](labs/lab14_indirect_prompt_injection_egress/README.md) |
| `LAB-15` | 评测口径与漂移哨兵 | Ch13 | `()` | [README](labs/lab15_eval_drift_sentinel/README.md) |
| `LAB-16` | 试点验收框架 T01–T15 | Ch15 | `()` | [README](labs/lab16_pilot_acceptance_framework/README.md) |
| `DEMO-02` | 跨轨交接：从分析发现到管道修复与重述 | Ch01, Ch10, Ch11, Ch14 | `sqlglot`, `native_duckdb` | [README](labs/demo02_cross_track_handoff/README.md) |

---

## 4. 案例拆解卡与学习路径

- **学习路径**：[docs/learning_paths.md](docs/learning_paths.md)（按普通开发工程师、数据开发工程师、架构师三类角色编排）
- **录屏口播稿**：`docs/recording_scripts/`（`LAB-01.md` 至 `LAB-16.md`、`DEMO-01.md`、`DEMO-02.md`）
- **案例拆解卡（[cases/](cases/)）**：
  1. [01_four_dimension_matrix.md](cases/01_four_dimension_matrix.md) — 第 1 章 表 1-2（1.3.1/1.4.1）四维裁决矩阵
  2. [02_six_planes_three_paths.md](cases/02_six_planes_three_paths.md) — 第 2 章 表 2-1 / 表 2-3 六平面与三条产品路径
  3. [03_three_homonymous_skills.md](cases/03_three_homonymous_skills.md) — 第 11 章 表 11-2（11.4.1）三类同名 Skill 辨析
  4. [04_tool_integration_choice.md](cases/04_tool_integration_choice.md) — 第 11 章 表 11-1 / 表 11-3 工具集成选型
  5. [05_iam_least_privilege.md](cases/05_iam_least_privilege.md) — 第 12 章 表 12-1 与 SEC-GATE-01–04 IAM 最小权限清单
  6. [06_adopt_build_four_forms.md](cases/06_adopt_build_four_forms.md) — 第 15 章 表 15-1（15.2）Adopt / Build 与四种落地形态

---

## 5. 证据等级与模拟标记说明

### 五级证据分类

- **`[G1]`**：Google Cloud 官方公开产品文档、REST/gRPC/API 契约与已知限制。
- **`[G2]`**：官方发布说明、开源工具/协议规范（如 MCP、Agent Skills、`plugin.json`）。
- **`[X1]`**：本地冻结合成数据与本地语义引擎/SQL 引擎实证对照。
- **`[D1]`**：本书参考架构设计（如 `TaskContract`、L1–L6 核验、五态水位门禁、只追加重述账本、三层防御组合）。
- **`[U]`**：Google 托管服务内部未公开的实现细节或未实测项（如服务端重排权重、真实计费发票金额、大模型准确率），实验不作虚构模拟。

### 模拟与合成标记

- **`[STUB]`**：确定性规则桩（类名均以 `*Stub` 结尾），用来替代大模型规划、审批或报错序列，保证结果可复现并演示门禁因果链。
- **`[SIMULATED]`**：本地模拟量或本地载荷形状（如字符预算、模拟扫描字节数、延迟/虚拟时钟、API 回执形状、迷你 Dataform 编译器），不代表真实云服务配额、延迟或计费。
- **`[SYNTHETIC]`**（含 **`[SYNTHETIC_STREAM]`**）：模块内构造的合成样本数据（如合成流事件序列、5 行对话导出日志），不是真实线上导出或 API 录制。
