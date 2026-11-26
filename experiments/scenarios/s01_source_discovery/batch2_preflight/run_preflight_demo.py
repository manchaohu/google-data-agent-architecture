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
    # 一键合成回归：仅用自带合成数据，干净环境（无首批数仓）即可运行。
    synthetic_steps = [
        ("派发前环境门禁（DuckDB 可用 + 回放用例实际执行 + 退出码分类）", ["preflight_env_gate.py"], 0),
        ("合成回归测试（含误通过回归）", ["-m", "unittest", "discover", "-s", "tests"], 0),
        ("样例 rejected（旧 SQL 纳入截止日后贷项）",
         ["preflight_cli.py", "--request", "examples/request_rejected_after_cutoff.json", "--require-pass"], 1),
        ("样例 accepted（修正后条件试算交付）",
         ["preflight_cli.py", "--request", "examples/request_fixed_conditional_trial.json", "--require-pass"], 0),
        ("样例 formal（正式发布正例）",
         ["preflight_cli.py", "--request", "examples/request_formal_release_positive.json", "--require-pass"], 0),
        # 收口 A/B：证据不足 vs 业务失败，退出码分别为 3（needs_verification）与 1（rejected）
        ("A 仅缺证据 → needs_verification（退出码 3，发布不放行）",
         ["preflight_cli.py", "--request", "examples/request_needs_verification_missing_evidence.json", "--require-pass"], 3),
        ("B 金额错误 → rejected（退出码 1，业务失败）",
         ["preflight_cli.py", "--request", "examples/request_rejected_wrong_amount.json", "--require-pass"], 1),
    ]
    ok = all(run(*s) for s in synthetic_steps)
    print("\n合成回归：" + ("全部符合预期" if ok else "有步骤不符合预期"))

    # 真实 D2-S2 复现单列：需要首批 src_d2 数仓；缺数仓时报不可用（退出码 3），不影响合成回归结论。
    print("\n--- 真实 D2-S2 复现（单列，需首批数仓；缺数仓时退出码 3 为预期）---")
    import subprocess
    pr = subprocess.run([PY, "repro_d2s2.py"], cwd=HERE)
    if pr.returncode == 0:
        print("[OK] D2-S2 真实复现：退出码 0")
    elif pr.returncode == 3:
        print("[跳过] D2-S2 真实复现：首批数仓不可用（退出码 3），合成回归不依赖它")
    else:
        print(f"[不符] D2-S2 真实复现：退出码 {pr.returncode}")
        ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
