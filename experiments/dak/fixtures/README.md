# DAK 冻结快照

这两个文件是 [DAK 离线实验计划](../../DAK_OFFLINE_EXPERIMENT_PLAN.md) 的共同输入。实验读取前必须校验 SHA-256，不一致时停止运行，不要自动重新采集。

| 文件 | 内容 | SHA-256 |
| --- | --- | --- |
| `dak_artifact_manifest.json` | DAK 插件版本、git commit、15 个 MCP 服务器拓扑、3 份 hooks、41 个 Skill 的 L1/L2/L3 字节数与 `SKILL.md` 哈希 | `026a9a9a134e7981d3dc162eddf1bbd99c08453d815073eb27ef4ce7ad5b6f15` |
| `dak_remote_tools_list.json` | 13 个 Google 托管远程 MCP 端点在**未带凭证**时返回的 `initialize` 与 `tools/list` 结果，共 191 个工具（每个服务器一行） | `1aa70a500ac883c775b8be5b2daf7be8add853935004035dae91c065092ef1df` |

## 采集条件

| 项 | 值 |
| --- | --- |
| 采集时间（UTC） | 2026-11-28T04:02:47Z |
| DAK 来源 | [GoogleCloudPlatform/data-agent-kit-plugin](https://github.com/GoogleCloudPlatform/data-agent-kit-plugin)，commit `716f429da2671acbb1faaa3944948ff9e86c5cd4`（即 tag `1.3.0` 指向的提交），Apache-2.0 |
| 区域模板 | `$GCP_REGION` 替换为 `us-central1` |
| 客户端协议版本 | `2025-06-18`（13 个服务器均按此版本应答） |
| 凭证 | 无。未设置 ADC 和 `GOOGLE_APPLICATION_CREDENTIALS`，DAK 代理在 stderr 打印 `sent without credentials` |
| 采集环境 | Linux x86_64，Node.js v22，Python 3.11 |
| 采集脚本 | [`../tools/capture_dak_snapshot.py`](../tools/capture_dak_snapshot.py) |

## 重新采集

远程端点是在线服务，重新采集的结果可能与冻结快照不同。重新采集只用于 DAK-02 的漂移对照，输出到别的目录，不要覆盖这里的文件。

```bash
# 在 WSL 或 Linux 中执行
git clone https://github.com/GoogleCloudPlatform/data-agent-kit-plugin.git ~/src/dak
git -C ~/src/dak checkout 716f429da2671acbb1faaa3944948ff9e86c5cd4
python3 experiments/dak/tools/capture_dak_snapshot.py --plugin ~/src/dak --out /tmp/dak-recapture

# 只重建工件清单（完全离线）
python3 experiments/dak/tools/capture_dak_snapshot.py --plugin ~/src/dak --out /tmp/dak-recapture --skip-remote
```

## 使用边界

- 快照记录的是公开工具契约（名称、描述、入参与出参 Schema、注解），不含任何项目数据或凭证。
- 快照能证明「未鉴权时能看到什么契约」，不能证明带凭证时的工具集合，也不能证明调用期的权限行为。
