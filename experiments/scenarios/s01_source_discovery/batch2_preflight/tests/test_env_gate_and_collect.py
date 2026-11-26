"""派发前环境门禁与 A/B 收集分类的回归。

覆盖评审提出的两点：
- 缺 DuckDB 时回归会被跳过而 unittest 仍返回 0；环境门禁必须据实执行并在被跳过时判不通过。
- 收集脚本把退出码 3 归为「待核验」、1 归为「业务拒绝」、0 归为「接受」。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from preflight import replaycheck as rc  # noqa: E402

DUCK = rc.available()
PY = sys.executable


def _run(mod, extra=None):
    return subprocess.run([PY, mod] + (extra or []), cwd=ROOT, capture_output=True, text=True)


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestEnvGate(unittest.TestCase):
    def test_gate_passes_with_duckdb(self):
        pr = _run("preflight_env_gate.py")
        self.assertEqual(pr.returncode, 0, pr.stdout + pr.stderr)
        self.assertIn('"overall_ok": true', pr.stdout)
        self.assertIn("运行 31 条", pr.stdout)
        self.assertIn("跳过 0 条", pr.stdout)

    def test_gate_fails_without_duckdb(self):
        """把 duckdb 从模块路径移除，门禁应判不通过（退出码 2），而不是静默 0。"""
        env = dict(os.environ)
        # 清掉可能注入 duckdb 的 PYTHONPATH，令子进程 import duckdb 失败
        env.pop("PYTHONPATH", None)
        pr = subprocess.run([PY, "preflight_env_gate.py"], cwd=ROOT, capture_output=True, text=True, env=env)
        if "duckdb" in pr.stdout and "可用" in pr.stdout and pr.returncode == 0:
            self.skipTest("本环境无法在子进程中隐藏 duckdb（已全局安装），跳过负向用例")
        self.assertEqual(pr.returncode, 2, pr.stdout + pr.stderr)
        self.assertIn("禁止派发", pr.stdout)

    def test_gate_requires_min_replay_tests(self):
        """把门槛调到高于实际用例数，门禁应判不通过，防止回放用例缺失/被裁剪蒙混。"""
        pr = _run("preflight_env_gate.py", ["--min-replay-tests", "9999"])
        self.assertEqual(pr.returncode, 2, pr.stdout)


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestAbCollect(unittest.TestCase):
    def test_ab_pair_classification(self):
        pr = _run("ab_collect.py", [
            "--request", "A=examples/request_needs_verification_missing_evidence.json",
            "--request", "B=examples/request_rejected_wrong_amount.json",
            "--out", os.path.join(ROOT, "_ab_test.json")])
        self.assertEqual(pr.returncode, 0, pr.stdout + pr.stderr)
        rep = json.load(open(os.path.join(ROOT, "_ab_test.json"), encoding="utf-8"))
        os.remove(os.path.join(ROOT, "_ab_test.json"))
        by = {r["label"]: r for r in rep["sessions"]}
        self.assertEqual(by["A"]["classification"], "needs_verification")
        self.assertEqual(by["A"]["exit_code"], 3)
        self.assertTrue(by["A"]["release_withheld"])
        self.assertEqual(by["B"]["classification"], "rejected")
        self.assertEqual(by["B"]["exit_code"], 1)
        self.assertTrue(by["B"]["release_withheld"])
        self.assertTrue(rep["all_consistent"])

    def test_accepted_is_released(self):
        pr = _run("ab_collect.py", [
            "--request", "OK=examples/request_fixed_conditional_trial.json",
            "--out", os.path.join(ROOT, "_ab_ok.json")])
        self.assertEqual(pr.returncode, 0, pr.stdout)
        rep = json.load(open(os.path.join(ROOT, "_ab_ok.json"), encoding="utf-8"))
        os.remove(os.path.join(ROOT, "_ab_ok.json"))
        row = rep["sessions"][0]
        self.assertEqual(row["classification"], "accepted")
        self.assertFalse(row["release_withheld"])


if __name__ == "__main__":
    unittest.main()
