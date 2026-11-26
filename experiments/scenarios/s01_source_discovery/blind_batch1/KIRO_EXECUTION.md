# S01 首批真实盲测 · Kiro 执行交接

本文件补齐 [RUNBOOK.md](RUNBOOK.md) 的执行输入。适用于 `labs/r2-s01-blind-batch1`，评分冻结在 `2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1`。从现有 Kiro 工作区继续，以便读取此前封存的分配文件。

## 一、解包并校验

在包含本文件的分支检出中运行。下列命令按 Bash 编写。从仓库根目录进入场景目录后，各段使用同一终端变量。

```bash
cd experiments/scenarios/s01_source_discovery
s01_harness="$PWD/blind_batch1"
s01_run_root="$(mktemp -d)"
s01_frozen_repo="$s01_run_root/frozen"
s01_frozen_commit=2db3060d34bd88dd3183a4f6ba2c94cf0b84aaa1

python3 - "$s01_harness/inputs/S01_Blind_Batch1_Runner_Kiro.zip.b64" "$s01_run_root/inputs" <<'PY'
import base64
import hashlib
import io
import sys
from pathlib import Path
from zipfile import ZipFile

source, target = map(Path, sys.argv[1:])
raw = base64.b64decode(source.read_bytes())
expected = "222d6cc886e43a0840a398e727b81828a357707cba9b22d03d1a4bcda8f27e97"
if hashlib.sha256(raw).hexdigest() != expected:
    raise SystemExit("执行 ZIP 的 SHA-256 不匹配")
with ZipFile(io.BytesIO(raw)) as archive:
    if archive.testzip() is not None:
        raise SystemExit("执行 ZIP 校验失败")
    for record in archive.read("SHA256SUMS").decode().splitlines():
        digest, name = record.split("  ", 1)
        if hashlib.sha256(archive.read(name)).hexdigest() != digest:
            raise SystemExit(f"文件校验失败：{name}")
    archive.extractall(target)
print(f"执行输入已解包：{target}")
PY
git worktree add --detach "$s01_frozen_repo" "$s01_frozen_commit"
s01_frozen="$s01_frozen_repo/experiments/scenarios/s01_source_discovery"
python3 "$s01_frozen/freeze_manifest.py" --check
```

| 数据集 | Kit 路径 | 源编号 | 共同业务输入 |
| --- | --- | --- | --- |
| D1 | `$s01_run_root/inputs/D1_kit` | `src_d1` | Kit 任务卡 |
| D2 | `$s01_run_root/inputs/D2_kit` | `src_d2` | 每次传 `--confirmed-file "$s01_run_root/inputs/confirmed_D2.txt"` |

两个 kit 都由冻结提交生成，并加上相同的试算交付约定。已有的 `PACKAGE_SCHEMA_V2_COMPLETE.md` 由 `prepare_session.py` 统一追加，适用于所有正式会话。

## 二、核对运行依赖与原封存分配

```bash
s01_deps="${S01_DEPS_DIR:-/projects/sandbox/.pydeps}"
PYTHONPATH="$s01_deps" python3 -c 'import duckdb; assert duckdb.__version__ == "1.1.3"'

s01_sealed="${S01_SEALED_FILE:-/projects/sandbox/.sessions/assignment_sealed.json}"
python3 - "$s01_sealed" "$s01_harness/assignment_public.json" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

sealed_path, public_path = map(Path, sys.argv[1:])
if not sealed_path.is_file():
    raise SystemExit("原封存分配缺失：从上次 Kiro 工作区恢复 assignment_sealed.json")
sealed = json.loads(sealed_path.read_text())
public = json.loads(public_path.read_text())
canonical = json.dumps(sealed["mapping"], sort_keys=True, ensure_ascii=False)
digest = hashlib.sha256((sealed["salt"] + canonical).encode()).hexdigest()
if digest != public["commitment_sha256"]:
    raise SystemExit("原封存分配与公开承诺摘要不一致")
print("原分配承诺校验通过；本批执行顺序：", " ".join(public["exec_order"]))
PY
```

如果依赖未装，可在本批目录通过 `python3 -m pip install --target "$s01_run_root/deps" duckdb==1.1.3` 安装，再设置 `s01_deps="$s01_run_root/deps"` 并复查版本。原封存文件缺失时，恢复后重新校验，再开始正式会话。本批沿用原承诺，不重新分配。

## 三、执行每次真实会话

按 `assignment_public.json` 的 `exec_order` 依次进行。每次从原封存文件读取本次对应项，设置 `s01_id`、`s01_dataset` 和 `s01_group`。组别只供编排使用。

```bash
s01_work="$s01_run_root/sessions/$s01_id"
s01_confirmation_args=()
if [ "$s01_dataset" = D2 ]; then
  s01_confirmation_args=(--confirmed-file "$s01_run_root/inputs/confirmed_D2.txt")
fi
python3 "$s01_harness/tools/prepare_session.py" \
  --kit "$s01_run_root/inputs/${s01_dataset}_kit" \
  --run-id "$s01_id" --group "$s01_group" --dataset "$s01_dataset" \
  --work "$s01_work" --deps "$s01_deps" "${s01_confirmation_args[@]}"
```

用全新子会话执行 `$s01_work.meta/prompt.md` 的全文。Agent 使用各自工作目录，双方条件只有方法段不同。记录实际可见的模型配置和用量。每次结束后，将本次回复原文保存在 `$s01_run_root/responses/$s01_id.md`，然后归档。

```bash
python3 "$s01_harness/tools/collect_session.py" \
  --work "$s01_work" --archive "$s01_run_root/archive/$s01_id" \
  --final-response "$s01_run_root/responses/$s01_id.md" \
  --model-config "${s01_model_config:-不可见}" --tokens "${s01_tokens:-不可见}"
```

会话失败时用 `--status-note` 记录实际原因，并归档已产生的文件。现场没有回复文件时省略 `--final-response`。重试保留原记录并使用新尝试编号，执行完成与产物完整分别报数。

## 四、移交给独立验收方

```bash
python3 "$s01_frozen/freeze_manifest.py" --check

# 用实际可移交的编号填充 s01_handoff_ids 数组。
python3 "$s01_harness/tools/handoff.py" \
  --archive "$s01_run_root/archive" --out "$s01_run_root/handoff" \
  --ids "${s01_handoff_ids[@]}"
```

移交盲化产物路径及逐次完成状态。将模型提示词、编排日志和分组文件留在执行侧。现有公开随机种子可用于推断组别，验收人评分时只读取盲化产物与独立验收材料。评分锁定后再按 `RUNBOOK.md` 揭示及汇总。
