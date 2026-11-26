"""收口回归：证据不足不得在汇总层变成业务拒绝。

候选状态合法、金额已填，仅缺核验证据（无 SQL）时，各项核验应为 INSUFFICIENT，
整体应为 needs_verification（发布仍不放行），而不是 rejected。
业务错误（金额错、截止日错、非法发布理由）仍应是 rejected。
"""

from __future__ import annotations

import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from preflight import replaycheck as rc  # noqa: E402
from preflight.checks import FAIL, INSUFFICIENT, PASS  # noqa: E402
from preflight.preflight import run_preflight  # noqa: E402
from tests import synth  # noqa: E402

DUCK = rc.available()

FIX = [{"business_line": a, "period": q, "net_sales_cents": n, "role": "result"} for (a, q, n) in
       [("AC1", "2026Q1", 10000), ("AC1", "2026Q2", 25000), ("AC2", "2026Q2", 20000)]]


def _candidate(cid, status, values, with_sql=True):
    c = {"candidate_id": cid, "status": status, "probe_ids": [f"{cid}:P1"], "values": values,
         "cutoff_probe": synth.cutoff_probe(), "amount_snapshot": synth.amount_snapshot()}
    if with_sql:
        c["sql"] = synth.FIXED_SQL
    return c


def _req(candidate, decision, mode, gating, clar):
    return {"caliber": synth.caliber(), "clarifications": clar, "candidates": [candidate],
            "release": {"decision": decision, "output_mode": mode, "gating_clarification_ids": gating}}


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestInsufficientNotRejected(unittest.TestCase):
    """证据不足 → needs_verification，不放行，但不记业务失败。"""

    def test_formal_missing_evidence_is_needs_verification(self):
        c = _candidate("C_NOSQL", "formal", FIX, with_sql=False)
        out = run_preflight(_req(c, "FORMAL_RELEASE", "FORMAL", [],
                                 [{"id": "Q_BL", "release_effect": "BLOCK", "confirmed": True}]))
        self.assertEqual(out["overall"], "needs_verification", out["counts"])
        self.assertEqual(out["counts"][FAIL], 0, "仅缺证据不得记业务失败")
        self.assertGreaterEqual(out["counts"][INSUFFICIENT], 1)
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], INSUFFICIENT)  # 发布不放行（不是 PASS）
        self.assertNotEqual(rel["status"], PASS)

    def test_conditional_trial_missing_evidence_is_needs_verification(self):
        c = _candidate("C_NOSQL", "trial", FIX, with_sql=False)
        out = run_preflight(_req(c, "BLOCK_FORMAL_RELEASE", "CONDITIONAL_TRIAL", ["Q_BL"],
                                 [{"id": "Q_BL", "release_effect": "BLOCK"}]))
        self.assertEqual(out["overall"], "needs_verification", out["counts"])
        self.assertEqual(out["counts"][FAIL], 0)
        deliv = next(r for r in out["checks"] if r["check"] == "trial_delivery")
        self.assertEqual(deliv["status"], INSUFFICIENT)
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], INSUFFICIENT)


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestBusinessErrorsStillRejected(unittest.TestCase):
    """业务错误仍是 rejected，且与证据不足区分开。"""

    def test_wrong_amount_still_rejected(self):
        bad = copy.deepcopy(FIX)
        bad[2]["net_sales_cents"] = 99999
        out = run_preflight(_req(_candidate("C_WRONG", "trial", bad), "BLOCK_FORMAL_RELEASE",
                                 "CONDITIONAL_TRIAL", ["Q_BL"], [{"id": "Q_BL", "release_effect": "BLOCK"}]))
        self.assertEqual(out["overall"], "rejected")
        self.assertGreaterEqual(out["counts"][FAIL], 1)

    def test_cutoff_error_still_rejected(self):
        out = run_preflight(_req(_candidate("C_CUT", "trial", [
            {"business_line": a, "period": q, "net_sales_cents": n, "role": "result"} for (a, q, n) in
            [("AC1", "2026Q1", 10000), ("AC1", "2026Q2", 25000), ("AC2", "2026Q2", 19000)]]),
            "BLOCK_FORMAL_RELEASE", "CONDITIONAL_TRIAL", ["Q_BL"], [{"id": "Q_BL", "release_effect": "BLOCK"}]))
        # 用旧 SQL（纳入截止日后记录）：业务失败
        req = _req(_candidate("C_CUT", "trial", [
            {"business_line": a, "period": q, "net_sales_cents": n, "role": "result"} for (a, q, n) in
            [("AC1", "2026Q1", 10000), ("AC1", "2026Q2", 25000), ("AC2", "2026Q2", 19000)]]),
            "BLOCK_FORMAL_RELEASE", "CONDITIONAL_TRIAL", ["Q_BL"], [{"id": "Q_BL", "release_effect": "BLOCK"}])
        req["candidates"][0]["sql"] = synth.OLD_SQL
        out = run_preflight(req)
        self.assertEqual(out["overall"], "rejected")
        self.assertTrue(any(r["check"] == "cutoff" and r["status"] == FAIL for r in out["checks"]))

    def test_illegal_release_reason_still_rejected(self):
        # 已确认问题当阻塞理由：业务失败，即便候选证据齐全
        out = run_preflight(_req(_candidate("C_OK", "trial", FIX), "BLOCK_FORMAL_RELEASE",
                                 "CONDITIONAL_TRIAL", ["Q_DONE"],
                                 [{"id": "Q_DONE", "release_effect": "BLOCK", "confirmed": True}]))
        self.assertEqual(out["overall"], "rejected")
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], FAIL)


if __name__ == "__main__":
    unittest.main()
