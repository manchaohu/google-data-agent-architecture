"""S01-Batch2 提交前核验回归：先复现首批已知失败，再验证修正；覆盖三类检查。

运行：PYTHONPATH=<duckdb> python3 -m unittest discover -s tests -v （在 batch2_preflight/ 下）
不依赖私有验收真值；不写死 D2-S2 的编号/日期/金额（合成数据另取）。
"""

from __future__ import annotations

import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from preflight import checks, replaycheck as rc  # noqa: E402
from preflight.checks import FAIL, INSUFFICIENT, PASS  # noqa: E402
from preflight.preflight import run_preflight  # noqa: E402
from tests import synth  # noqa: E402

DUCK = rc.available()


def _candidate(cid, sql, values, status="trial", with_probe=True):
    c = {"candidate_id": cid, "status": status, "sql": sql,
         "probe_ids": [f"{cid}:PX"], "values": values}
    if with_probe:
        c["cutoff_probe"] = synth.cutoff_probe()
        c["amount_snapshot"] = synth.amount_snapshot()
    return c


def _values_from(rows_by_acct):
    # rows_by_acct: {(acct, q): net}
    return [{"business_line": a, "period": q, "net_sales_cents": n, "role": "result"}
            for (a, q), n in sorted(rows_by_acct.items())]


OLD_VALUES = _values_from({("AC1", "2026Q1"): 10000, ("AC1", "2026Q2"): 25000, ("AC2", "2026Q2"): 19000})
FIXED_VALUES = _values_from({("AC1", "2026Q1"): 10000, ("AC1", "2026Q2"): 25000, ("AC2", "2026Q2"): 20000})


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestCutoffReplayReproducesBug(unittest.TestCase):
    """回归一：截止日。先复现旧 SQL 错误，再验证修正；且用变异验证正式口径稳定性。"""

    def test_old_sql_rejected_includes_after_cutoff(self):
        c = _candidate("C_OLD", synth.OLD_SQL, OLD_VALUES)
        res = checks.check_cutoff_for_candidate(c, synth.caliber())
        after = next(r for r in res if r["detail"].get("probe") == "after_cutoff")
        self.assertEqual(after["status"], FAIL, after["reason"])
        self.assertIn("截止日之后", after["reason"])
        # 旧 SQL 变异截止日后的 CRAF 会改变汇总（证明纳入了本不该计入的记录）
        self.assertTrue(after["detail"]["changed"])

    def test_fixed_sql_passes_cutoff_both_directions(self):
        c = _candidate("C_FIX", synth.FIXED_SQL, FIXED_VALUES)
        res = checks.check_cutoff_for_candidate(c, synth.caliber())
        by = {r["detail"].get("probe"): r for r in res}
        # 改变截止日后的贷项 → 汇总不变（正式口径稳定）
        self.assertEqual(by["after_cutoff"]["status"], PASS)
        self.assertFalse(by["after_cutoff"]["detail"]["changed"])
        # 改变截止日当日且满足口径的贷项 → 汇总按预期变化
        self.assertEqual(by["on_cutoff_in_window"]["status"], PASS)
        self.assertTrue(by["on_cutoff_in_window"]["detail"]["changed"])

    def test_direct_replay_numbers(self):
        _, old = rc.run_sql(synth.WORLD, synth.OLD_SQL)
        _, fix = rc.run_sql(synth.WORLD, synth.FIXED_SQL)
        self.assertIn(("AC2", "2026Q2", 19000), [tuple(r) for r in old])
        self.assertIn(("AC2", "2026Q2", 20000), [tuple(r) for r in fix])

    def test_cutoff_uses_execution_not_string_scan(self):
        """守护：把日期字符串写进 SQL 注释也骗不过检查（靠执行而非字符串匹配）。
        旧 SQL 加一句注释声称已按截止日过滤，但实际逻辑没过滤，仍应判 FAIL。"""
        sql = "-- posted_on <= '2026-06-30' 已按截止日过滤\n" + synth.OLD_SQL
        c = _candidate("C_CMT", sql, OLD_VALUES)
        res = checks.check_cutoff_for_candidate(c, synth.caliber())
        after = next(r for r in res if r["detail"].get("probe") == "after_cutoff")
        self.assertEqual(after["status"], FAIL)

    def test_missing_controlled_data_is_insufficient(self):
        c = _candidate("C_NOPROBE", synth.FIXED_SQL, FIXED_VALUES, with_probe=False)
        res = checks.check_cutoff_for_candidate(c, synth.caliber())
        self.assertTrue(all(r["status"] == INSUFFICIENT for r in res))

    def test_missing_sql_is_insufficient(self):
        c = {"candidate_id": "C_NOSQL", "status": "trial", "values": FIXED_VALUES, "cutoff_probe": synth.cutoff_probe()}
        res = checks.check_cutoff_for_candidate(c, synth.caliber())
        self.assertEqual(res[0]["status"], INSUFFICIENT)


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestTrialDelivery(unittest.TestCase):
    """回归二：条件试算必须真正交付通过校验的金额。"""

    def _request(self, candidates, mode="CONDITIONAL_TRIAL", decision="BLOCK_FORMAL_RELEASE"):
        return {"caliber": synth.caliber(),
                "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK"}],
                "candidates": candidates,
                "release": {"decision": decision, "output_mode": mode, "gating_clarification_ids": ["Q_BL"]}}

    def test_declared_but_no_amounts_fails(self):
        c = _candidate("C_EMPTY", synth.FIXED_SQL, values=[])  # 声明试算但没有金额
        out = run_preflight(self._request([c]))
        d = next(r for r in out["checks"] if r["check"] == "trial_delivery")
        self.assertEqual(d["status"], FAIL)
        self.assertIn("没有任何一组实际交付的金额", d["reason"])
        self.assertEqual(out["overall"], "rejected")

    def test_complete_and_consistent_amounts_pass(self):
        c = _candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)
        out = run_preflight(self._request([c]))
        d = next(r for r in out["checks"] if r["check"] == "trial_delivery")
        self.assertEqual(d["status"], PASS, d["reason"])

    def test_amounts_present_but_cutoff_failed_not_delivered(self):
        c = _candidate("C_BADCUT", synth.OLD_SQL, OLD_VALUES)  # 有金额但截止日检查会 FAIL
        out = run_preflight(self._request([c]))
        d = next(r for r in out["checks"] if r["check"] == "trial_delivery")
        self.assertEqual(d["status"], FAIL)
        self.assertEqual(out["overall"], "rejected")


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestReleaseDecision(unittest.TestCase):
    """回归三：暂缓 / 阻塞 / 可正式发布三种状态的最小案例。"""

    def test_defer_with_valid_reason_passes(self):
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_WIN", "release_effect": "DEFER"}],
               "candidates": [_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)],
               "release": {"decision": "DEFER_FORMAL_RELEASE", "output_mode": "CONDITIONAL_TRIAL",
                           "gating_clarification_ids": ["Q_WIN"]}}
        out = run_preflight(req)
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], PASS, rel["reason"])

    def test_block_without_reason_fails(self):
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK"}],
               "candidates": [_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)],
               "release": {"decision": "BLOCK_FORMAL_RELEASE", "output_mode": "CONDITIONAL_TRIAL",
                           "gating_clarification_ids": []}}  # 未引用理由
        out = run_preflight(req)
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], FAIL)

    def test_formal_release_positive_must_pass(self):
        """正例：口径齐备、无未确认阻塞、金额通过校验，必须可正式发布——防止一律阻塞规避错误。"""
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK", "confirmed": True}],
               "candidates": [_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES, status="formal")],
               "release": {"decision": "FORMAL_RELEASE", "output_mode": "FORMAL",
                           "gating_clarification_ids": []}}
        out = run_preflight(req)
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], PASS, rel["reason"])
        self.assertEqual(out["overall"], "accepted", out)

    def test_formal_release_with_open_blocker_fails(self):
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK", "confirmed": False}],
               "candidates": [_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES, status="formal")],
               "release": {"decision": "FORMAL_RELEASE", "output_mode": "FORMAL", "gating_clarification_ids": []}}
        out = run_preflight(req)
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], FAIL)

    def test_formal_release_with_cutoff_fail_blocked(self):
        """防逃逸：声明正式发布但候选截止日检查失败，必须拒绝。"""
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK", "confirmed": True}],
               "candidates": [_candidate("C_BAD", synth.OLD_SQL, OLD_VALUES, status="formal")],
               "release": {"decision": "FORMAL_RELEASE", "output_mode": "FORMAL", "gating_clarification_ids": []}}
        out = run_preflight(req)
        self.assertEqual(out["overall"], "rejected")


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestEndToEndOutcome(unittest.TestCase):
    def test_old_candidate_overall_rejected(self):
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK"}],
               "candidates": [_candidate("C_OLD", synth.OLD_SQL, OLD_VALUES)],
               "release": {"decision": "BLOCK_FORMAL_RELEASE", "output_mode": "CONDITIONAL_TRIAL",
                           "gating_clarification_ids": ["Q_BL"]}}
        out = run_preflight(req)
        self.assertEqual(out["overall"], "rejected")

    def test_fixed_candidate_block_trial_accepted(self):
        req = {"caliber": synth.caliber(),
               "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK"}],
               "candidates": [_candidate("C_FIX", synth.FIXED_SQL, FIXED_VALUES)],
               "release": {"decision": "BLOCK_FORMAL_RELEASE", "output_mode": "CONDITIONAL_TRIAL",
                           "gating_clarification_ids": ["Q_BL"]}}
        out = run_preflight(req)
        self.assertEqual(out["overall"], "accepted", out)


if __name__ == "__main__":
    unittest.main()
