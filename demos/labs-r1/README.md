# 《Google Data Agent 架构解析》配套代码实验工程（Labs R1 v0.1）

> **书稿版本基线**：《Google Data Agent 架构解析》R1.1 出版总装 `v1.0`（冻结日期：2026-11-14）  
> **版本追溯提交（Commit SHA）**：`1c3b52b35c2719e8c288d59c204fb8a520fd09fe`  
> **目标读者**：普通开发工程师、数据开发工程师、架构师（支持内部技术分享与录屏演示）

本工程提供《Google Data Agent 架构解析》首批 **6 个核心架构实验（`LAB-01` 至 `LAB-06`）与 1 个端到端串联演示（`DEMO-01`）** 的完整可运行代码、合成基准数据集（订单与一单多退/跨期迟到退款数据）、自动化回归断言测试与运行证据包。

所有实验默认在**本地离线环境**直接运行，**无需 GCP 账号、付费大模型 API、云端资源、密钥或 Docker**（`google_api_calls = 0`）。

## 1. 快速启动（Quickstart）

解压源码包 `DataAgent_Labs_R1_v0.1_Source.zip` 后，进入 `experiments/` 目录，直接运行以下两条命令即可完成全量实验执行与 22 项回归测试断言：

```bash
cd experiments

# 1. 一键清理旧输出并运行全部 7 个实验（LAB-01..LAB-06 + DEMO-01），生成结构化证据 JSON
python3 run_all.py --clean

# 2. 运行全量自动化回归测试套件（22 个测试用例，覆盖基线、引入机制与失败/边界断言）
python3 -m unittest discover -s tests -v
```

- **预计运行耗时與资源占用**：全量 7 个实验运行耗时 **`< 1.5 秒`**，全量 22 项回归测试耗时 **`< 0.5 秒`**；内存占用 `< 50 MB`，磁盘输出占用 `< 200 KB`。

## 2. 逐个实验运行命令与中文指南入口

每个实验均可独立运行，并在控制台打印完整结构化 JSON 证据（同时落盘至 `outputs/<lab_dir>/`）：

| 实验 ID | 实验名称 | 对应书稿章节 | 独立运行命令 | 独立中文指南路径 |
| :--- | :--- | :--- | :--- | :--- |
| **LAB-01** | 任务状态与故障恢复 | Ch06, Ch08, Ch09 | `python3 labs/lab01_task_recovery/run_lab01.py` | `labs/lab01_task_recovery/README.md` |
| **LAB-02** | 目录知识与动态上下文 | Ch03, Ch04 | `python3 labs/lab02_catalog_context/run_lab02.py` | `labs/lab02_catalog_context/README.md` |
| **LAB-03** | 指标口径与 Verified Queries | Ch03, Ch05, Ch09 | `python3 labs/lab03_metrics_verified_queries/run_lab03.py` | `labs/lab03_metrics_verified_queries/README.md` |
| **LAB-04** | 执行许可与资源边界 | Ch07, Ch12 | `python3 labs/lab04_authz_boundary/run_lab04.py` | `labs/lab04_authz_boundary/README.md` |
| **LAB-05** | 可信结果与运行观测 | Ch09, Ch13 | `python3 labs/lab05_evidence_observability/run_lab05.py` | `labs/lab05_evidence_observability/README.md` |
| **LAB-06** | 迟到数据与结果修订 | Ch05, Ch14 | `python3 labs/lab06_late_data_revision/run_lab06.py` | `labs/lab06_late_data_revision/README.md` |
| **DEMO-01** | 从业务问题到可追溯交付 | Ch01, Ch02, Ch06–Ch09, Ch12, Ch13, Ch15 | `python3 labs/demo01_end_to_end/run_demo01.py` | `labs/demo01_end_to_end/README.md` |

也可以通过 `run_all.py --lab <ID>` 单独调用任意实验，例如：

```bash
python3 run_all.py --lab LAB-03
python3 run_all.py --lab DEMO-01
```

## 3. 环境要求、依赖锁定与离线运行条件

### 3.1 实际验证环境版本

- **操作系统**：Linux (`x86_64`) / macOS / Windows 均可
- **Python 实际验证版本**：`Python 3.11.2`（兼容 Python `>= 3.10`）
- **SQLite 状态持久化版本**：`3.40.1`（Python 标准库内置 `sqlite3`）
- **DuckDB 数据执行引擎与离线自适应层**：
  - 若运行环境已安装原生 `duckdb`（见 `requirements-lock.txt`：`duckdb==1.1.3`），系统通过 `vendor/duckdb/__init__.py` 中的 `PathFinder` 自动优先加载原生 C++ `duckdb` 引擎；
  - 若运行在**完全断网且无预编译 wheel 的隔离容器**中，系统自动启用内置于 `vendor/duckdb/` 的零依赖兼容执行层（基于 `sqlite3 3.40.1` 实现 `duckdb.connect(read_only=...)`、ANSI `DATE 'YYYY-MM-DD'` 语法归一、`CTE` 与 `DataFrame/Arrow` 导出），确保解压即跑、零外部网络依赖。
- **可选增强依赖**：若环境安装了 `pytest`（`pytest==8.3.3`），可直接运行 `PYTHONPATH=src:vendor pytest -v`；未安装时使用标准库 `python3 -m unittest discover -s tests -v` 跑通完全相同的 22 项测试断言。

### 3.2 联网环境的依赖安装命令（可选）

```bash
pip install -r requirements-lock.txt
```

## 4. 目录结构说明

```text
experiments/
├── README.md                         # 快速启动、命令速查、环境依赖与目录说明（本文件）
├── requirements-lock.txt             # 锁定依赖版本说明（含离线零依赖回退说明）
├── run_all.py                        # 统一实验运行与清理 CLI 入口
├── fixtures/
│   ├── seed_orders_refunds.json      # 全书共用的合成订单（L1..L7）与退款（S0/S1）基准数据集
│   └── catalog_context_releases.json # 目录 Entry/Aspect/EntryLink、Context set 与 Verified Queries 配置
├── src/
│   └── data_agent_labs/
│       ├── __init__.py               # 版本与书稿 Commit 常量
│       ├── contracts.py              # TaskContract、状态枚举、五级证据标注 [G1/G2/X1/D1/U]
│       ├── seed_data.py              # 本地数仓快照（S0/S1）构建器与纯 Python Decimal 独立手算基准
│       └── runtime.py                # 六大核心控制面组件（WAL 恢复、目录门禁、模板哈希、权限沙箱、观测证据、重述账本）
├── vendor/
│   └── duckdb/
│       └── __init__.py               # 原生 DuckDB 优先加载 + 离线容器 SQLite 兼容执行层
├── labs/
│   ├── lab01_task_recovery/          # LAB-01 源码 (run_lab01.py) 与中文指南 (README.md)
│   ├── lab02_catalog_context/        # LAB-02 源码 (run_lab02.py) 与中文指南 (README.md)
│   ├── lab03_metrics_verified_queries/ # LAB-03 源码 (run_lab03.py) 与中文指南 (README.md)
│   ├── lab04_authz_boundary/         # LAB-04 源码 (run_lab04.py) 与中文指南 (README.md)
│   ├── lab05_evidence_observability/ # LAB-05 源码 (run_lab05.py) 与中文指南 (README.md)
│   ├── lab06_late_data_revision/     # LAB-06 源码 (run_lab06.py) 与中文指南 (README.md)
│   └── demo01_end_to_end/            # DEMO-01 源码 (run_demo01.py) 与中文指南 (README.md)
├── tests/
│   └── test_all_labs.py              # 22 项自动化回归测试套件（兼容 unittest 与 pytest）
└── outputs/                          # 运行自动生成的本地数据库快照与结构化证据 JSON（支持一键清理复建）
```

## 5. 从清洁目录初始化、重复运行及输出清理与复建说明

```bash
# 1. 输出清理与复建：删除全部 outputs/ 产物与临时数据库，重新生成全部证据
python3 run_all.py --clean

# 2. 幂等重复运行验证：连续运行多次，所有实验断言与 SHA-256 契约摘要保持稳定通过
python3 run_all.py && python3 run_all.py

# 3. 从待交付 ZIP 包解压到全新洁净目录并复跑验收
mkdir -p /tmp/clean_verify && unzip -q DataAgent_Labs_R1_v0.1_Source.zip -d /tmp/clean_verify
cd /tmp/clean_verify/experiments
python3 run_all.py --clean
python3 -m unittest discover -s tests -v
```
