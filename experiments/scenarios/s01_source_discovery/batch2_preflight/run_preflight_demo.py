#!/usr/bin/env python3
"""一键复跑：回归测试 + 三个样例请求 + D2-S2 复现，打印每步退出码。

  PYTHONPATH=<duckdb> python3 run_preflight_demo.py
全部符合预期时退出码 0，否则 1。
"""

from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def run(label, argv, expect):
    pr = subprocess.run([PY] + argv, cwd=HERE, capture_output=True, text=True)
    ok = pr.returncode == expect
    tail = (pr.stdout.strip().splitlines() or [""])[-1]
    print(f"[{'OK' if ok else '不符'}] {label}: 退出码 {pr.returncode}（期望 {expect}）  {tail}")
    return ok


def main() -> int:
    steps = [
        ("回归测试", ["-m", "unittest", "discover", "-s", "tests"], 0),
        ("样例 rejected（旧 SQL 纳入截止日后贷项）",
         ["preflight_cli.py", "--request", "examples/request_rejected_after_cutoff.json", "--require-pass"], 1),
        ("样例 accepted（修正后条件试算交付）",
         ["preflight_cli.py", "--request", "examples/request_fixed_conditional_trial.json", "--require-pass"], 0),
        ("样例 formal（正式发布正例）",
         ["preflight_cli.py", "--request", "examples/request_formal_release_positive.json", "--require-pass"], 0),
        ("D2-S2 真实复现", ["repro_d2s2.py"], 0),
    ]
    ok = all(run(*s) for s in steps)
    print("\n全部符合预期" if ok else "\n有步骤不符合预期")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
