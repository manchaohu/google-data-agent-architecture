#!/usr/bin/env python3
"""派发前执行环境门禁：确认 DuckDB 可用、依赖 SQL 回放的用例实际执行、退出码分类正确。

动机：
- 回归用例用 @skipUnless(DuckDB) 守护；缺 DuckDB 时整组会被跳过，而 `unittest` 仍返回 0。
  盲测执行环境若据此判定「通过」，SQL 回放其实从未运行。本门禁据实执行并在未执行时返回非零。
- 收集脚本须把 CLI 退出码 3 归为「待核验」、1 归为「业务拒绝」。本门禁直接核对该映射。

  PYTHONPATH=<duckdb> python3 preflight_env_gate.py [--min-replay-tests N] [--duckdb-version 1.1.3]

退出码：0 全部通过；2 门禁未通过（DuckDB 不可用 / 回放用例被跳过 / 退出码分类不符）。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
sys.path.insert(0, HERE)


def _duckdb_ok(want_version):
    try:
        import duckdb  # noqa: F401
    except Exception as e:
        return False, f"无法 import duckdb：{e}", None
    ver = getattr(duckdb, "__version__", "?")
    if want_version and ver != want_version:
        return False, f"DuckDB 版本 {ver} 不等于要求的 {want_version}", ver
    return True, f"DuckDB {ver} 可用", ver


def _run_replay_tests(min_tests):
    """实际执行依赖 SQL 回放的测试类，统计运行数与跳过数。跳过或运行数不足即判不通过。"""
    from tests import test_preflight, test_false_passes, test_insufficient_vs_error  # noqa: E402
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    # 这三组用例都带 @skipUnless(DuckDB)，是 SQL 回放的实际执行者
    for mod in (test_preflight, test_false_passes, test_insufficient_vs_error):
        suite.addTests(loader.loadTestsFromModule(mod))
    result = unittest.TextTestRunner(stream=open(os.devnull, "w"), verbosity=0).run(suite)
    total = result.testsRun
    skipped = len(getattr(result, "skipped", []))
    executed = total - skipped
    ok = (result.wasSuccessful() and skipped == 0 and executed >= min_tests)
    detail = {"total": total, "executed": executed, "skipped": skipped,
              "failures": len(result.failures), "errors": len(result.errors), "min_required": min_tests}
    return ok, detail


def _exit_code_mapping():
    """核对 CLI：needs_verification→3，rejected→1，accepted→0。"""
    cases = [
        ("examples/request_needs_verification_missing_evidence.json", 3, "needs_verification"),
        ("examples/request_rejected_wrong_amount.json", 1, "rejected"),
        ("examples/request_fixed_conditional_trial.json", 0, "accepted"),
    ]
    rows = []
    all_ok = True
    for req, want_rc, want_overall in cases:
        pr = subprocess.run([PY, "preflight_cli.py", "--request", req, "--require-pass"],
                            cwd=HERE, capture_output=True, text=True,
                            env={**os.environ})
        # 最后一行是 {"overall":..., "counts":...}
        overall = None
        for line in reversed(pr.stdout.strip().splitlines()):
            line = line.strip()
            if line.startswith("{"):
                try:
                    overall = json.loads(line).get("overall")
                except json.JSONDecodeError:
                    pass
                break
        ok = (pr.returncode == want_rc and overall == want_overall)
        all_ok = all_ok and ok
        rows.append({"request": req, "exit_code": pr.returncode, "expected_exit": want_rc,
                     "overall": overall, "expected_overall": want_overall, "ok": ok})
    return all_ok, rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--duckdb-version", default="1.1.3")
    ap.add_argument("--min-replay-tests", type=int, default=25,
                    help="依赖回放的用例至少应实际执行这么多条（默认 25，低于则判被跳过/缺失）")
    a = ap.parse_args(argv)

    report = {"gate": "s01-batch2-preflight-env", "checks": []}
    ok_all = True

    d_ok, d_msg, d_ver = _duckdb_ok(a.duckdb_version)
    report["checks"].append({"name": "duckdb_available", "ok": d_ok, "detail": d_msg, "version": d_ver})
    ok_all = ok_all and d_ok
    print(f"[{'OK' if d_ok else 'FAIL'}] DuckDB：{d_msg}")

    if d_ok:
        r_ok, r_detail = _run_replay_tests(a.min_replay_tests)
        report["checks"].append({"name": "replay_tests_executed", "ok": r_ok, "detail": r_detail})
        ok_all = ok_all and r_ok
        print(f"[{'OK' if r_ok else 'FAIL'}] SQL 回放用例实际执行：运行 {r_detail['executed']} 条、跳过 {r_detail['skipped']} 条"
              f"（要求 ≥{r_detail['min_required']} 且 0 跳过，失败 {r_detail['failures']}、错误 {r_detail['errors']}）")

        m_ok, m_rows = _exit_code_mapping()
        report["checks"].append({"name": "exit_code_classification", "ok": m_ok, "detail": m_rows})
        ok_all = ok_all and m_ok
        for row in m_rows:
            print(f"[{'OK' if row['ok'] else 'FAIL'}] 退出码分类 {os.path.basename(row['request'])}: "
                  f"exit={row['exit_code']}（期望 {row['expected_exit']}） overall={row['overall']}（期望 {row['expected_overall']}）")
    else:
        print("[FAIL] DuckDB 不可用：SQL 回放用例会被跳过，门禁不放行派发")

    report["overall_ok"] = ok_all
    print("\n环境门禁：" + ("通过，可按冻结计划派发" if ok_all else "未通过，禁止派发"))
    print(json.dumps({"overall_ok": ok_all}, ensure_ascii=False))
    return 0 if ok_all else 2


if __name__ == "__main__":
    sys.exit(main())
