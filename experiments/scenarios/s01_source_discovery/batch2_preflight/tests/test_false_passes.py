"""先失败的回归：固定四类误通过。修实现前，这些用例应在旧实现上失败。

对应任务四点：
1. 绑定金额证据：提交金额逐格对照实际 SQL 回放；改错金额/缺格/证据不足均不得通过。
2. 绑定已确认截止日：由核验侧按截止日期、是否含当日、日期字段判定边界样本；
   改截止日沿用旧样本/旧 SQL 不得通过，正确边界正例继续通过。
3. 发布状态/输出方式/候选类型/未解决理由：试算金额冒充正式交付、已确认事项继续充当阻塞理由等。
4. 证据不足与业务错误分开记录。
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

FIXED_VALUES = [{"business_line": a, "period": q, "net_sales_cents": n, "role": "result"} for (a, q, n) in
                [("AC1", "2026Q1", 10000), ("AC1", "2026Q2", 25000), ("AC2", "2026Q2", 20000)]]


def _candidate(cid, sql, values, status="trial", with_probe=True):
    c = {"candidate_id": cid, "status": status, "sql": sql, "probe_ids": [f"{cid}:P1"], "values": values}
    if with_probe:
        c["cutoff_probe"] = synth.cutoff_probe()
        c["amount_snapshot"] = synth.amount_snapshot()
    return c


def _amount_result(request):
    out = run_preflight(request)
    return [r for r in out["checks"] if r["check"] == "amount_binding"], out


def _request(candidates, decision="BLOCK_FORMAL_RELEASE", mode="CONDITIONAL_TRIAL", gating=None, clar=None):
    return {"caliber": synth.caliber(),
            "clarifications": clar if clar is not None else [{"id": "Q_BL", "release_effect": "BLOCK"}],
            "candidates": candidates,
            "release": {"decision": decision, "output_mode": mode,
                        "gating_clarification_ids": gating if gating is not None else ["Q_BL"]}}


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestAmountBinding(unittest.TestCase):
    """1. 金额逐格对照实际 SQL 回放。"""

    def test_wrong_amount_rejected(self):
        bad = copy.deepcopy(FIXED_VALUES)
        bad[2]["net_sales_cents"] = 99999  # AC2 2026Q2 篡改
        out = run_preflight(_request([_candidate("C_WRONG", synth.FIXED_SQL, bad)]))
        amt = [r for r in out["checks"] if r["check"] == "amount_binding"]
        self.assertTrue(amt, "应存在 amount_binding 检查")
        self.assertTrue(any(r["status"] == FAIL for r in amt), "错误金额必须判 FAIL")
        self.assertEqual(out["overall"], "rejected")

    def test_missing_cell_rejected(self):
        short = [v for v in FIXED_VALUES if not (v["business_line"] == "AC2")]  # 缺 AC2 格
        out = run_preflight(_request([_candidate("C_SHORT", synth.FIXED_SQL, short)]))
        amt = [r for r in out["checks"] if r["check"] == "amount_binding"]
        self.assertTrue(any(r["status"] == FAIL for r in amt), "缺格必须判 FAIL")

    def test_correct_amount_passes(self):
        out = run_preflight(_request([_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)]))
        amt = [r for r in out["checks"] if r["check"] == "amount_binding"]
        self.assertTrue(amt and all(r["status"] == PASS for r in amt), [r["reason"] for r in amt])

    def test_no_replay_is_insufficient_not_pass(self):
        c = _candidate("C_NOSQL", synth.FIXED_SQL, FIXED_VALUES)
        c.pop("sql")  # 无法回放核对金额
        out = run_preflight(_request([c]))
        amt = [r for r in out["checks"] if r["check"] == "amount_binding"]
        self.assertTrue(any(r["status"] == INSUFFICIENT for r in amt))
        self.assertFalse(any(r["status"] == PASS for r in amt))


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestCutoffBinding(unittest.TestCase):
    """2. 由核验侧按已确认截止日判定边界样本，不盲信调用方标签。"""

    def test_changed_cutoff_stale_sample_rejected(self):
        """把截止日改到更晚（2026-07-31），旧样本仍把 CRAF(2026-07-01) 当 after_cutoff，
        但按新截止日 CRAF 实际在窗口内。核验侧应发现样本标签与确认截止日不符，不得通过。"""
        c = _candidate("C_STALE", synth.FIXED_SQL, FIXED_VALUES)
        cal = synth.caliber()
        cal["cutoff_date"] = "2026-07-31"  # 改动截止日，样本/SQL 仍是旧的
        out = run_preflight({"caliber": cal, "clarifications": [{"id": "Q_BL", "release_effect": "BLOCK"}],
                             "candidates": [c],
                             "release": {"decision": "BLOCK_FORMAL_RELEASE", "output_mode": "CONDITIONAL_TRIAL",
                                         "gating_clarification_ids": ["Q_BL"]}})
        cut = [r for r in out["checks"] if r["check"] == "cutoff"]
        self.assertTrue(any(r["status"] == FAIL for r in cut),
                        "改截止日后样本标签与确认截止日不符，应判 FAIL（或至少不通过）")

    def test_correct_boundary_positive_still_passes(self):
        out = run_preflight(_request([_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)]))
        cut = [r for r in out["checks"] if r["check"] == "cutoff"]
        self.assertTrue(cut and all(r["status"] == PASS for r in cut), [r["reason"] for r in cut])


@unittest.skipUnless(DUCK, "DuckDB 不可用")
class TestReleaseBinding(unittest.TestCase):
    """3. 发布状态/输出方式/候选类型/未解决理由。"""

    def test_trial_status_cannot_be_formal_delivery(self):
        """试算金额（status=trial）冒充正式交付：FORMAL_RELEASE 下候选类型仍是 trial，必须拒绝。"""
        c = _candidate("C_TRIAL_AS_FORMAL", synth.FIXED_SQL, FIXED_VALUES, status="trial")
        out = run_preflight(_request([c], decision="FORMAL_RELEASE", mode="FORMAL", gating=[],
                                     clar=[{"id": "Q_BL", "release_effect": "BLOCK", "confirmed": True}]))
        self.assertEqual(out["overall"], "rejected",
                         "trial 状态的候选不能作为 FORMAL_RELEASE 的正式交付")

    def test_confirmed_item_cannot_be_blocking_reason(self):
        """已确认事项（confirmed=true）继续充当阻塞理由：不得通过。"""
        out = run_preflight(_request([_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)],
                                     decision="BLOCK_FORMAL_RELEASE", mode="CONDITIONAL_TRIAL", gating=["Q_DONE"],
                                     clar=[{"id": "Q_DONE", "release_effect": "BLOCK", "confirmed": True}]))
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], FAIL, "已确认的问题不能再作为阻塞理由")

    def test_block_with_formal_output_rejected(self):
        """阻塞 + 正式输出：输出方式与阻塞状态不一致，必须拒绝。"""
        out = run_preflight(_request([_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES)],
                                     decision="BLOCK_FORMAL_RELEASE", mode="FORMAL"))
        rel = next(r for r in out["checks"] if r["check"] == "release_decision")
        self.assertEqual(rel["status"], FAIL)

    def test_formal_release_positive_preserved(self):
        """正式发布正例必须继续通过。"""
        out = run_preflight(_request([_candidate("C_OK", synth.FIXED_SQL, FIXED_VALUES, status="formal")],
                                     decision="FORMAL_RELEASE", mode="FORMAL", gating=[],
                                     clar=[{"id": "Q_BL", "release_effect": "BLOCK", "confirmed": True}]))
        self.assertEqual(out["overall"], "accepted", out)


if __name__ == "__main__":
    unittest.main()
