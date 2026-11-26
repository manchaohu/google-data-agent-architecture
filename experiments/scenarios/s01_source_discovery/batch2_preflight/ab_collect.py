#!/usr/bin/env python3
"""端到端 A/B 收集：对一组请求逐个跑 preflight_cli，把退出码归类后汇总。

分类映射（盲测收集脚本按此归类，务必与 CLI 退出码一致）：
  0 → accepted            接受
  1 → rejected            业务拒绝
  2 → input_error         输入有误
  3 → needs_verification  待核验（证据不足，非业务失败，发布不放行）

  PYTHONPATH=<duckdb> python3 ab_collect.py --request A=examples/... --request B=examples/... [--out report.json]

每个 --request 形如 标签=请求路径，可重复。退出码：0 全部运行成功（无 input_error）；2 有请求 input_error。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

CLASS = {0: "accepted", 1: "rejected", 2: "input_error", 3: "needs_verification"}
CLASS_ZH = {"accepted": "接受", "rejected": "业务拒绝", "input_error": "输入有误", "needs_verification": "待核验"}
RELEASED = {"accepted"}  # 只有 accepted 放行发布


def run_one(label, request):
    pr = subprocess.run([PY, "preflight_cli.py", "--request", request, "--require-pass"],
                        cwd=HERE, capture_output=True, text=True)
    overall = counts = None
    for line in reversed(pr.stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                obj = json.loads(line)
                overall, counts = obj.get("overall"), obj.get("counts")
            except json.JSONDecodeError:
                pass
            break
    classification = CLASS.get(pr.returncode, f"unknown_exit_{pr.returncode}")
    # 自洽校验：CLI 报告的 overall 应与退出码分类一致（input_error 时无 overall）
    consistent = (classification == "input_error") or (overall == classification)
    return {"label": label, "request": os.path.relpath(request, HERE) if os.path.isabs(request) else request,
            "exit_code": pr.returncode, "classification": classification,
            "classification_zh": CLASS_ZH.get(classification, classification),
            "release_withheld": classification not in RELEASED,
            "cli_overall": overall, "counts": counts,
            "exit_matches_overall": consistent, "stderr_tail": pr.stderr.strip().splitlines()[-1:] }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--request", action="append", required=True, metavar="LABEL=PATH")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    rows = []
    for item in a.request:
        if "=" not in item:
            print(f"--request 需 LABEL=PATH：{item}", file=sys.stderr)
            return 2
        label, path = item.split("=", 1)
        rows.append(run_one(label, path))
    summary = {CLASS_ZH[c]: sum(1 for r in rows if r["classification"] == c) for c in set(CLASS.values())}
    report = {"harness": "s01-batch2 A/B collect", "sessions": rows,
              "by_classification": {k: v for k, v in summary.items() if v},
              "all_consistent": all(r["exit_matches_overall"] for r in rows)}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print("标签  退出码  分类            放行?  CLI整体判定")
    for r in rows:
        print(f"  {r['label']:4} {r['exit_code']:>3}    {r['classification_zh']:<6}({r['classification']:<18}) "
              f"{'不放行' if r['release_withheld'] else '放行  '}  {r['cli_overall']}")
    print(f"\n分类汇总：{report['by_classification']}  退出码与判定自洽：{report['all_consistent']}")
    return 0 if all(r["classification"] != "input_error" for r in rows) else 2


if __name__ == "__main__":
    sys.exit(main())
