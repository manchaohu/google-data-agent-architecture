# P2（v0.3）签收记录

> 签收日期：2026-11-28
> 签收范围：WI-20、WI-20a、WI-21、WI-22、WI-23、WI-24、WI-25
> 结论：**P2 签收。** 第 9 节的退出条件「第 10、11 章有可运行实验」已经满足。LAB-09 与 LAB-10 也已签收。下一阶段是 P3，从 WI-30（LAB-07）的提案开始。

## 1. 工作项

| 工作项 | 内容 | 签收 |
| :--- | :--- | :--- |
| WI-20、WI-20a | 迷你 Dataform 与复核修复 | `demos/reviews/P2_WI20_SIGNOFF.md` |
| WI-21 | LAB-11 | `demos/reviews/P2_WI21_SIGNOFF.md` |
| WI-22 | LAB-12 | `demos/reviews/P2_WI22_SIGNOFF.md` |
| WI-23 | LAB-13 | `demos/reviews/P2_WI23_SIGNOFF.md` |
| WI-24 | LAB-09 | `demos/reviews/P2_WI24_SIGNOFF.md` |
| WI-25 | LAB-10 | `demos/reviews/P2_WI25_SIGNOFF.md` |

2026-11-28 的四个组合复跑覆盖了这五门实验：原生层 `run_all` 为 12/12；降级层 9 通过，LAB-10、LAB-11、LAB-12 因缺少 `native_duckdb` 跳过。数字见 WI-25 签收记录第 1 节。

## 2. 退出条件

第 10 章由 LAB-11、LAB-12 覆盖，第 11 章由 LAB-13 覆盖。第 7 章的流式证据由 LAB-09 覆盖，第 9 章的六道关口由 LAB-10 覆盖。这些实验的关键值要么锁在第 12.4 节，要么经过已确认的 `PLAN_FEEDBACK` 条目。本阶段没有改第 12.4 节。

## 3. 不随本阶段关闭的事项

GitHub Actions 仍是已配置、未运行。DEMO-02 仍是 P4 的 WI-41。LAB-07、LAB-08、LAB-14、LAB-15、LAB-16 属于后面的阶段，第 12.4 节没有它们的关键值，开始前先提案。
