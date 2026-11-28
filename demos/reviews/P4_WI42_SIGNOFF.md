# WI-42 签收记录

> 签收日期：2026-11-28
> 签收范围：WI-42（6 张案例卡），提交 `93ac14c`
> 依据：`demos/LAB_PLAN.md` 第 8 节；`demos/labs/templates/CASE_CARD.md`；`demos/EXECUTION_PROMPTS.md` 提示词 WI-42
> 结论：**WI-42 签收。**

## 1. 复核依据

- 规划方核对 6 张卡的判定行与书稿表格一致，金额保持书中的元。相对链接全部有效。
- 按 D-10 只复跑 Windows 原生一轮（`demos/labs/.venv`，`Python 3.12.10` / `duckdb==1.1.3` / `sqlglot==30.35.0`，已清除 `DATA_AGENT_ENGINE`）：
  - `run_all.py --clean --engine native`：`total=18, PASS=18, FAIL=0, SKIP=0`（16338.83 ms）。
- 本轮没有跑降级兼容层，也没有跑 WSL。
- 提交 `93ac14c` 只含 `demos/labs/cases/` 下 6 个文件和 `demos/labs/STATUS.md`。实验代码、`fixtures/`、`benchmarks.py`、`registry.py`、`book/`、`demos/labs-r1/`、`demos/reviews/`、`demos/LAB_PLAN.md` 未改。

## 2. 提示词核对

| 确认项 | 报告落点 | 结论 |
| :--- | :--- | :--- |
| 表 1-2 的 5 个任务样本，关联 LAB-08 与 DEMO-01 | `01_four_dimension_matrix.md` | 一致 |
| 表 2-3 的八类组件，三条路径落点，关联 LAB-01 与 LAB-08 | `02_six_planes_three_paths.md` | 一致 |
| 表 11-3 的四个辨析维度，事故推演只用表内混淆，关联 LAB-13 | `03_three_homonymous_skills.md` | 一致 |
| 表 11-5 的三条集成路径与三道选择题，关联 LAB-13 | `04_tool_integration_choice.md` | 一致 |
| 表 12-2、表 12-5 的 4 类主体，以及 `SEC-GATE-01` 至 `SEC-GATE-05`，关联 LAB-04 与 LAB-14 | `05_iam_least_privilege.md` | 一致 |
| 表 15-1 的六平面与表 15-2 的四种形态，关联 LAB-16 | `06_adopt_build_four_forms.md` | 一致 |

## 3. 不阻断的观察

表 1-2 没有单独的变化频率列。样本 3 的变化频率写成「视需求而定」，责任上界和门禁与该行一致。三条路径对照是第 2.3 节和表 2-4 的压缩，八类组件与表 2-3 一致。

## 4. 仍留在后续阶段

下一工作项是 WI-43（总 README、学习路径、录屏脚本）。本记录不放行 WI-43、WI-44，也不宣告 P4 退出。GitHub Actions 仍是已配置、未运行。
