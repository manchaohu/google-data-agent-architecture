#!/usr/bin/env python3
"""S01-Batch2 提交前口径核验 · 可单独运行入口。

  python3 preflight_cli.py --request <request.json> [--out <report.json>] [--require-pass]

输入 request.json：已确认口径 + 候选金额及其 SQL 证据 + 拟发布决定（见 SCHEMA.md）。
输出：逐条检查（通过/失败/证据不足 + 探查编号 + 候选 + 原因）与整体判定。
退出码（均不放行除 accepted 外的发布；加 --require-pass 时按整体结果区分）：
  0  整体 accepted（或未加 --require-pass 时正常完成）
  1  整体 rejected（业务失败）且加了 --require-pass
  2  输入有误
  3  整体 needs_verification（证据不足待核验，非业务失败）且加了 --require-pass
整体判定：任一检查 FAIL → rejected；无 FAIL 但有 INSUFFICIENT → needs_verification；全 PASS → accepted。
证据不足（INSUFFICIENT）与业务失败（FAIL）分开记录：仅缺证据不会被汇总成业务拒绝。
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from preflight.preflight import format_report, run_preflight  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--request", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--require-pass", action="store_true")
    a = ap.parse_args(argv)
    try:
        with open(a.request, encoding="utf-8") as f:
            request = json.load(f)
        for key in ("caliber", "candidates", "release"):
            if key not in request:
                raise ValueError(f"请求缺少必需字段：{key}")
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"输入有误：{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    outcome = run_preflight(request)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(outcome, f, ensure_ascii=False, indent=2, default=str)
    print(format_report(outcome))
    print(json.dumps({"overall": outcome["overall"], "counts": outcome["counts"]}, ensure_ascii=False))
    if a.require_pass:
        if outcome["overall"] == "rejected":
            return 1
        if outcome["overall"] == "needs_verification":
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
