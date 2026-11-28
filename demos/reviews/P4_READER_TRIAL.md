# P4 读者试做

> 日期：2026-11-28
> 依据：`demos/LAB_PLAN.md` 第 1 节、第 9 节 P4、附录 B、D-11
> 状态：试做单已给出。两份记录交回前，不写 P4 签收，不打 `v1.0` 标签。

代码与文档工作项已到 WI-44。这一步交给两名没有改过 `demos/labs/` 的人。规划方和实现实验的工具不能代填。

## 环境

按 `demos/labs/README.md` 的 Windows 快速开始安装。运行前清除 `DATA_AGENT_ENGINE`，使用原生 DuckDB。不要求降级模式，也不要求 WSL。不连接 Google Cloud，不调用大模型。金额单位是分。

## 要做的 18 项

按各实验 README 里的动手练习自己改参数跑一遍，再对照该 README 里的预期结果。建议顺序见 `demos/labs/docs/learning_paths.md`。退出条件覆盖全部正式项，不含框架示例 LAB-00：

LAB-01、LAB-02、LAB-03、LAB-04、LAB-05、LAB-06、DEMO-01、LAB-07、LAB-08、LAB-09、LAB-10、LAB-11、LAB-12、LAB-13、LAB-14、LAB-15、LAB-16、DEMO-02。

## 每项交回的三句话

用自己的话写，不要抄 README：

1. 没有这个机制时，看到的错误数字或错误状态是什么。
2. 加上机制后，错误在哪一步、被什么规则拦下。
3. 这个机制防不住什么。

两人各交一份。两份都交回后，规划方再对照第 1 节决定能否签收 P4。
