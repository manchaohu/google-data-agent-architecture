# Data Agent 架构实验

本目录收录《Google Data Agent 架构解析》配套的可复现代码实验，实验版本与图书版本分别维护。

## 配套实验主线：`demos/labs`（当前）

- [查看 16 个机制实验（`LAB-01`–`LAB-16`）与 2 个串联演示（`DEMO-01`/`DEMO-02`）](labs/README.md)
- [统一实验规划 `LAB_PLAN.md`](LAB_PLAN.md) · [状态与已知限制 `STATUS.md`](labs/STATUS.md) · [勘误 `ERRATA.md`](labs/ERRATA.md) · [书稿引用对照表](labs/docs/book_crosswalk.md)
- [6 张案例拆解卡](labs/cases) · [学习路径](labs/docs/learning_paths.md)
- [对应图书](../book/README.md)

运行方式（默认原生 DuckDB，缺依赖时自动降级到 `sqlite3` 并对需原生能力的实验标 `SKIP`）：

```bash
cd demos/labs
python -m venv .venv && .venv/bin/python -m pip install -e .   # Windows 用 .venv\Scripts\python.exe
.venv/bin/python run_all.py --clean --engine native
.venv/bin/python -m unittest discover -s tests
```

全部实验使用合成数据、离线运行，不访问 Google Cloud、不调用大模型 API。仅用于技术教学、机制验证和本地实验；请勿直接视为生产级权限与执行框架。

## 历史归档：`demos/labs-r1`（R1 v0.1）

`demos/labs-r1/` 是最初的 6 实验 + 1 演示基线，已被 `demos/labs` 取代，仅作历史基线保留。

[实验地图](https://docs.google.com/document/d/1hMNKvibHlFjdn-4rg4rEHx9oJhn3z8_MS8nHh7l9vGE/edit) · [原始验收报告](https://docs.google.com/document/d/16Uslv74jFDDeVdPJ0BjhDLKmuIzFYrjGzkl5XTvxv6U/edit) · [云端交付目录](https://drive.google.com/drive/folders/15sUZG441dj_tN2SY0O1examYxtI3mpnY)
