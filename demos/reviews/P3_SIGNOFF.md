# P3（v0.4）签收记录

> 签收日期：2026-11-28
> 签收范围：WI-30、WI-31、WI-32、WI-33
> 结论：**P3 签收。** 第 9 节的退出条件「十五章中除 Ch15 外都有实验覆盖」已经满足。下一阶段是 P4，从 WI-40（LAB-16）的提案开始。

## 1. 工作项

| 工作项 | 内容 | 签收 |
| :--- | :--- | :--- |
| WI-30 | LAB-07 | `demos/reviews/P3_WI30_SIGNOFF.md` |
| WI-31 | LAB-08 | `demos/reviews/P3_WI31_SIGNOFF.md` |
| WI-32 | LAB-14 | `demos/reviews/P3_WI32_SIGNOFF.md` |
| WI-33 | LAB-15 | `demos/reviews/P3_WI33_SIGNOFF.md` |

WI-30 至 WI-32 的四组合记录保持原样。WI-33 按 D-10 只复跑了 Windows 原生一轮：`run_all` 16/16，LAB-15 40/40。数字见 WI-33 签收记录第 1 节。

## 2. 退出条件

第 7.2 节的章节对照里，Ch01 至 Ch14 都已有可运行实验。Ch15 留给 LAB-16。本阶段四门实验的关键值都在已确认的 FB-14、FB-15、FB-16、FB-17，没有改第 12.4 节。

## 3. 不随本阶段关闭的事项

GitHub Actions 仍是已配置、未运行。降级层与 WSL 的全矩阵留到 WI-44。LAB-16 与 DEMO-02 属于 P4，LAB-16 在第 12.4 节没有关键值，开始前先提案。
