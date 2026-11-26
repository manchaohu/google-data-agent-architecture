#!/usr/bin/env python3
"""评分冻结清单：记录评分相关文件的 SHA-256，盲测期间用来确认评分没有被改动。

  python3 freeze_manifest.py            # 生成 scoring_freeze.json
  python3 freeze_manifest.py --check    # 与现有清单比对，不一致时退出码 1
独立验收方在开始盲测前运行 --check，并把冻结时的提交 SHA 一并记录。
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ["acceptance/score.py", "acceptance/metric_groups.py", "acceptance/hand_calc.py", "acceptance/truth_s01_v2.json",
         "acceptance/gen_truth_v2.py", "score_cli.py", "s01/probe.py", "s01/engine.py", "s01/replay.py"]
PATH = os.path.join(HERE, "scoring_freeze.json")


def current():
    return {f: hashlib.sha256(open(os.path.join(HERE, f), "rb").read()).hexdigest() for f in FILES}


if __name__ == "__main__":
    cur = current()
    if "--check" in sys.argv:
        old = json.load(open(PATH, encoding="utf-8"))["files"]
        bad = [f for f in FILES if old.get(f) != cur[f]]
        for f in bad:
            print("评分文件已变化:", f)
        print("评分冻结检查：" + ("一致" if not bad else f"{len(bad)} 个文件不一致"))
        sys.exit(1 if bad else 0)
    json.dump({"note": "评分相关文件的 SHA-256。改动评分后需重新生成，并记录新的提交 SHA。", "files": cur},
              open(PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("写入 scoring_freeze.json", len(cur), "个文件")
