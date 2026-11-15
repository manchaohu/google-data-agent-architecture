# Data Agent 架构实验

本目录收录《Google Data Agent 架构解析》配套的可复现代码实验，实验版本与图书版本分别维护。

## R1 v0.1

- [查看 6 个核心实验及 1 个串联演示](labs-r1/README.md)
- [查看目前的已知问题和适用边界](labs-r1/STATUS.md)
- [对应图书](../book/README.md)

运行方式：

```bash
cd demos/labs-r1
python3 run_all.py --clean
python3 -m unittest discover -s tests -v
```

首批内容使用合成数据、离线运行，不访问 Google Cloud 托管服务。仅用于技术教学、机制验证和本地实验；请勿直接视为生产级权限与执行框架。

[实验地图](https://docs.google.com/document/d/1hMNKvibHlFjdn-4rg4rEHx9oJhn3z8_MS8nHh7l9vGE/edit) · [原始验收报告](https://docs.google.com/document/d/16Uslv74jFDDeVdPJ0BjhDLKmuIzFYrjGzkl5XTvxv6U/edit) · [云端交付目录](https://drive.google.com/drive/folders/15sUZG441dj_tN2SY0O1examYxtI3mpnY)
