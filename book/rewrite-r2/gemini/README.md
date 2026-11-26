# 《Google Data Agent 架构解析》R2 改写任务包

这个包包含 R2 全书改写所需的全部材料。请按以下顺序阅读：

1. `TASK.md`：任务书。要做什么、按什么流程做、交付什么、怎么验收。
2. `STYLE.md`：文风规范。本次改写最重要的标准：写成技术图书，而不是技术文档。
3. `BASELINE.md`：术语、枚举、字段与算例数字的唯一来源。
4. `facts/`：事实台账。`key_facts.md`（事实修正）、`dak_fact_sheet.md`（DAK 1.3.0）、`sources.tsv`（来源 URL）、`claims.tsv`（780 条论断）、`references.tsv`（原参考资料与来源的对应）。
5. `ANALYSIS.md`：对原稿的问题分析、单一归属表、DAK 分布方案。
6. `CHECKLIST.md`：每轮自检清单。
7. `book/`：原稿（已完成机械格式修复）。
8. `reference/`：第 9 章试写稿（文风反例）与阶段 0 改写日志。
9. `tools/check_r2.py`：自检脚本。在包的根目录运行 `python tools/check_r2.py` 可以检查原稿，作为对照。

包的生成信息见 `MANIFEST.txt`。
