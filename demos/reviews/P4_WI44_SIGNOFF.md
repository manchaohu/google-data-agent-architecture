# WI-44 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-44（全新环境复跑与勘误汇总），提交 `01ea99f`
> 依据：`demos/LAB_PLAN.md` 附录 A、D-11；`demos/EXECUTION_PROMPTS.md` 提示词 WI-44
> 结论：**WI-44 签收。** 验收只认 Windows 原生。

## 1. 复核依据

- 提交 `01ea99f` 只含 `demos/labs/ERRATA.md` 与 `demos/labs/STATUS.md`。实验代码、`fixtures/`、`benchmarks.py`、`registry.py`、案例卡、总 README、学习路径、录屏脚本、`book/`、`demos/labs-r1/` 未改。仓库没有 `v1.0` 标签。
- 规划方在临时克隆 `C:\Users\manchaohu\AppData\Local\Temp\data-agent-labs-wi44-win` 上复跑。该克隆的 `HEAD` 为 `787f07e`。解释器为克隆内 `.venv\Scripts\python.exe`（`Python 3.12.10` / `duckdb 1.1.3` / `sqlglot 30.35.0` / `sqlite 3.49.1`），运行前已清除 `DATA_AGENT_ENGINE`。
  - `run_all.py --clean --engine native`：`total=18, PASS=18, FAIL=0, SKIP=0`（19183.0 ms）。`LAB-04` 为 `186/186 assertions`。
  - `python -m unittest discover -s tests`：`Ran 169 tests in 127.251s`，结果 `OK`。
- `ERRATA.md` 保留 `ERR-01`。`ERR-02` 至 `ERR-11` 与附录 A 其余十条对应。本轮没有新增勘误，也没有改 `book/`。

## 2. 验收范围

2026-11-28 确认：Windows 降级、WSL 原生、WSL 降级不是验收条件。签收不依赖这三组。降级代码保留。

## 3. 仍留在后续阶段

本记录不宣告 P4 退出，不打 `v1.0` 标签。P4 退出仍待两名未参与开发的读者试做，并能说清第 1 节的三件事。GitHub Actions 仍是已配置、未运行。
