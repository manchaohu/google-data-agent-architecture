#!/usr/bin/env python3
"""端到端 A/B 收集：对一组请求逐个跑 preflight_cli，把退出码归类后汇总。

分类（只有「退出码与判定 JSON 一致」才采信；否则记运行故障）：
  退出码 0 且 JSON overall=accepted            → accepted            接受
  退出码 1 且 JSON overall=rejected            → rejected            业务拒绝
  退出码 3 且 JSON overall=needs_verification  → needs_verification  待核验（发布不放行）
  退出码 2                                     → input_error         输入有误
  缺判定 JSON / 退出码与判定不一致 / 未知退出码 → run_error           运行故障（保留 stderr）

  PYTHONPATH=<duckdb> python3 ab_collect.py --request A=examples/... --request B=examples/... [--out report.json]

每个 --request 形如 标签=请求路径，可重复。
收集器退出码：0 整批干净（无 run_error、无 input_error）；2 出现运行故障或输入有误。
运行故障不得计入 A/B 业务结果——批处理应据收集器退出码判断收集是否成功。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable

# 退出码 → 期望判定（input_error 无判定 JSON）
EXIT_TO_OVERALL = {0: "accepted", 1: "rejected", 3: "needs_verification"}
CLASS_ZH = {"accepted": "接受", "rejected": "业务拒绝", "input_error": "输入有误",
            "needs_verification": "待核验", "run_error": "运行故障"}
RELEASED = {"accepted"}  # 只有 accepted 放行发布
# 正常分类（可计入 A/B 结果）；run_error 是运行故障，必须排除在结果之外
VALID_CLASSES = {"accepted", "rejected", "needs_verification", "input_error"}


def classify(returncode, overall):
    """只有退出码与判定 JSON 一致时才采信：
      2            → input_error（预期无判定 JSON）
      0/1/3 且 JSON 判定与之一致 → accepted/rejected/needs_verification
      缺判定 JSON / 退出码与判定不一致 / 未知退出码 → run_error（运行故障）
    """
    if returncode == 2:
        return "input_error"
    expected = EXIT_TO_OVERALL.get(returncode)
    if expected is None:
        return "run_error"            # 未知退出码（如崩溃信号 139）
    if overall is None:
        return "run_error"            # 退出码声称有判定，却没有判定 JSON
    if overall != expected:
        return "run_error"            # 退出码与判定不一致
    return expected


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
    classification = classify(pr.returncode, overall)
    consistent = classification != "run_error"
    return {"label": label, "request": os.path.relpath(request, HERE) if os.path.isabs(request) else request,
            "exit_code": pr.returncode, "classification": classification,
            "classification_zh": CLASS_ZH.get(classification, classification),
            "release_withheld": classification not in RELEASED,
            "cli_overall": overall, "counts": counts,
            "exit_matches_overall": consistent, "stderr_tail": pr.stderr.strip().splitlines()[-3:]}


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
    all_classes = set(CLASS_ZH)
    summary = {CLASS_ZH[c]: sum(1 for r in rows if r["classification"] == c) for c in all_classes}
    run_errors = [r["label"] for r in rows if r["classification"] == "run_error"]
    input_errors = [r["label"] for r in rows if r["classification"] == "input_error"]
    report = {"harness": "s01-batch2 A/B collect", "sessions": rows,
              "by_classification": {k: v for k, v in summary.items() if v},
              "run_errors": run_errors, "input_errors": input_errors,
              # 运行故障与输入有误都不是有效 A/B 结果；只有都没有时整批收集才算干净
              "collection_clean": not run_errors and not input_errors,
              "all_consistent": all(r["exit_matches_overall"] for r in rows)}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print("标签  退出码  分类            放行?  CLI整体判定")
    for r in rows:
        print(f"  {r['label']:4} {r['exit_code']:>3}    {r['classification_zh']:<6}({r['classification']:<18}) "
              f"{'不放行' if r['release_withheld'] else '放行  '}  {r['cli_overall']}")
    print(f"\n分类汇总：{report['by_classification']}")
    if run_errors:
        print(f"运行故障（不计入 A/B，须排查）：{run_errors}")
    print(f"退出码与判定自洽：{report['all_consistent']}  收集干净：{report['collection_clean']}")
    # 有运行故障或输入有误 → 收集未干净，返回非零，批处理不得据此计入业务结果
    return 0 if report["collection_clean"] else 2


if __name__ == "__main__":
    sys.exit(main())
