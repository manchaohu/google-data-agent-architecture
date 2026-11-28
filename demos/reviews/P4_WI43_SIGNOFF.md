# WI-43 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-43（总 README、学习路径、录屏脚本），提交 `787f07e`
> 依据：`demos/LAB_PLAN.md` 附录 B 与第 1 节；`demos/EXECUTION_PROMPTS.md` 提示词 WI-43
> 结论：**WI-43 签收。**

## 1. 复核依据

- 规划方核对总 README、三条学习路径和 18 份口播稿。相对链接全部有效。
- 按 D-10 只复跑 Windows 原生一轮（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`，已清除 `DATA_AGENT_ENGINE`）：
  - `run_all.py --clean --engine native`：`total=18, PASS=18, FAIL=0, SKIP=0`（11016.69 ms）。
- 本轮没有跑降级兼容层，也没有跑 WSL。
- 提交 `787f07e` 含 `demos/labs/README.md`、`demos/labs/docs/` 下 19 个文件和 `demos/labs/STATUS.md`，共 21 个文件。实验代码、`fixtures/`、`benchmarks.py`、`registry.py`、案例卡、`ERRATA.md`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。

## 2. 提示词核对

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 安装命令为 `python -m venv .venv` 与 `pip install -e .`，依赖锁定 `duckdb==1.1.3`、`sqlglot==30.35.0` | `demos/labs/README.md` | 一致 |
| 正式总表 18 项，顺序为 LAB-01 至 LAB-06、DEMO-01、LAB-07 至 LAB-16、DEMO-02。LAB-00 不进默认总表 | 总表 | 一致 |
| 默认 auto 在能导入 duckdb 时走原生。`compat` 或缺少 duckdb 时走 sqlite3，并标降级。含 `native_duckdb` 的实验在降级模式下 SKIP | 引擎说明 | 一致 |
| 证据等级 G1、G2、X1、D1、U，以及 `[STUB]`、`[SIMULATED]`、`[SYNTHETIC]` | 第 5 节 | 一致 |
| 三条路径顺序与附录 B 一致，金额用分 | `docs/learning_paths.md` | 一致 |
| 口播稿 18 份，文件名为 LAB-01.md 至 LAB-16.md、DEMO-01.md、DEMO-02.md | `docs/recording_scripts/` | 一致 |

## 3. 仍留在后续阶段

下一工作项是 WI-44（全新环境复跑与勘误汇总）。本记录不放行 WI-44，也不宣告 P4 退出。两名未参与开发的读者试做仍未做。GitHub Actions 仍是已配置、未运行。
