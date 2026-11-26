#!/usr/bin/env python3
"""把已归档的会话盲化移交给验收方：只含 package.json 和 probes.jsonl，去掉能暴露组别的内容。

  python3 handoff.py --archive archive --out handoff --ids D1-S1 D1-S2 ...
去掉的内容：提示词、最终回复、session_record（含组别）。决策包里的 strategy 字段统一改成 "blind"。
probes.jsonl 原样保留（它是回放依据），但探查目的的写法可能透露探查风格，这一点无法清除。
"""
import argparse, hashlib, json, os, shutil

ap = argparse.ArgumentParser()
ap.add_argument("--archive", required=True); ap.add_argument("--out", required=True); ap.add_argument("--ids", nargs="+", required=True)
a = ap.parse_args()
man = {}
for rid in a.ids:
    src = os.path.join(a.archive, rid)
    dst = os.path.join(a.out, rid)
    os.makedirs(dst, exist_ok=True)
    pkg = json.load(open(os.path.join(src, "package.json"), encoding="utf-8"))
    pkg["strategy"] = "blind"
    json.dump(pkg, open(os.path.join(dst, "package.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    shutil.copy(os.path.join(src, "probes.jsonl"), dst)
    man[rid] = {f: hashlib.sha256(open(os.path.join(dst, f), "rb").read()).hexdigest() for f in ("package.json", "probes.jsonl")}
json.dump(man, open(os.path.join(a.out, "handoff_manifest.json"), "w", encoding="utf-8"), indent=2)
print(f"移交 {len(a.ids)} 次会话到 {a.out}")
