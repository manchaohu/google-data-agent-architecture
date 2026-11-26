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


class TestAbCollectCrashHandling(unittest.TestCase):
    """崩溃边界：CLI 异常退出、无判定 JSON 时，不得计为业务拒绝，收集器须返回非零。"""

    def _row(self, returncode, stdout, stderr):
        import ab_collect
        import subprocess as sp
        orig = sp.run

        def fake(cmd, **kw):
            class R:
                pass
            r = R(); r.returncode = returncode; r.stdout = stdout; r.stderr = stderr
            return r
        sp.run = fake
        try:
            return ab_collect.run_one("X", "examples/request_rejected_wrong_amount.json")
        finally:
            sp.run = orig

    def test_crash_exit1_no_json_is_run_error_not_rejected(self):
        row = self._row(1, "", "Traceback ...\nRuntimeError: boom")
        self.assertEqual(row["classification"], "run_error")
        self.assertNotEqual(row["classification"], "rejected")
        self.assertTrue(row["stderr_tail"])  # 保留 stderr

    def test_exit1_with_rejected_json_is_rejected(self):
        row = self._row(1, '{"overall": "rejected", "counts": {}}', "")
        self.assertEqual(row["classification"], "rejected")

    def test_exit3_without_json_is_run_error(self):
        row = self._row(3, "", "")
        self.assertEqual(row["classification"], "run_error")

    def test_exit_overall_mismatch_is_run_error(self):
        # 退出码 3 但 JSON 说 rejected：不一致 → 运行故障
        row = self._row(3, '{"overall": "rejected", "counts": {}}', "")
        self.assertEqual(row["classification"], "run_error")

    def test_unknown_exit_code_is_run_error(self):
        row = self._row(139, "", "Segmentation fault")
        self.assertEqual(row["classification"], "run_error")

    @unittest.skipUnless(DUCK, "DuckDB 不可用")
    def test_end_to_end_cli_crash_is_run_error(self):
        """真实 CLI 崩溃（候选非字典 → 内部 AttributeError，exit 1，无判定 JSON）：
        收集器归为 run_error，保留 stderr，整批返回非零。"""
        import json as _json
        req = os.path.join(ROOT, "_crash_req.json")
        out = os.path.join(ROOT, "_crash_out.json")
        _json.dump({"caliber": {"cutoff_date": "2026-06-30"}, "candidates": ["not-a-dict"],
                    "release": {"decision": "BLOCK_FORMAL_RELEASE", "output_mode": "CONDITIONAL_TRIAL",
                                "gating_clarification_ids": []}}, open(req, "w"))
        try:
            pr = _run("ab_collect.py", ["--request", f"X={req}", "--out", out])
            self.assertEqual(pr.returncode, 2, pr.stdout + pr.stderr)
            rep = _json.load(open(out, encoding="utf-8"))
            s = rep["sessions"][0]
            self.assertEqual(s["classification"], "run_error")
            self.assertEqual(s["exit_code"], 1)
            self.assertTrue(s["stderr_tail"])
            self.assertFalse(rep["collection_clean"])
            self.assertIn("X", rep["run_errors"])
        finally:
            for p in (req, out):
                if os.path.exists(p):
                    os.remove(p)

    def test_collector_returns_nonzero_on_run_error(self):
        import json as _json
        import subprocess as sp
        out = os.path.join(ROOT, "_ab_crash.json")
        # 用一个会崩溃的假 CLI：把 preflight_cli 临时替换不可行，改为直接调用 main 并打桩 run_one
        import ab_collect
        orig = ab_collect.run_one
        ab_collect.run_one = lambda label, req: {
            "label": label, "request": req, "exit_code": 1, "classification": "run_error",
            "classification_zh": "运行故障", "release_withheld": True, "cli_overall": None,
            "counts": None, "exit_matches_overall": False, "stderr_tail": ["boom"]}
        try:
            rc = ab_collect.main(["--request", "A=examples/request_rejected_wrong_amount.json", "--out", out])
        finally:
            ab_collect.run_one = orig
        self.assertEqual(rc, 2, "出现运行故障时收集器必须返回非零")
        rep = _json.load(open(out, encoding="utf-8")); os.remove(out)
        self.assertEqual(rep["sessions"][0]["classification"], "run_error")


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
