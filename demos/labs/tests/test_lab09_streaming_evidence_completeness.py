"""Tests for LAB-09: streaming execution evidence & result completeness (WI-24)."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import assert_counterfactual_divergence, assert_report_passed  # noqa: E402
from data_agent_labs.benchmarks import compute_all_benchmarks  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import get_lab_spec  # noqa: E402
from labs.lab09_streaming_evidence_completeness.run_lab09 import (  # noqa: E402
    Lab09StreamingEvidenceCompleteness,
)
from run_all import execute_suite  # noqa: E402


class TestLab09StreamingEvidenceCompleteness(unittest.TestCase):
    def _require_sqlglot(self) -> None:
        caps = detect_engine()
        if not caps.supports_sqlglot:
            self.skipTest("sqlglot is required for LAB-09")

    def test_01_all_six_segments_and_benchmarks_reconciliation(self) -> None:
        self._require_sqlglot()
        spec = get_lab_spec("LAB-09")
        self.assertEqual(spec.folder_name, "lab09_streaming_evidence_completeness")
        self.assertEqual(spec.required_capabilities, ("sqlglot",))
        self.assertIn("Ch07", spec.book_chapters[0])

        bm = compute_all_benchmarks()
        qoq_s1 = bm["qoq_s1"]
        s0_q3 = int(bm["q3_v2_net_s0_minor"])

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab09StreamingEvidenceCompleteness().run(output_dir=tmp)
        assert_report_passed(self, rep)
        self.assertLess(rep["elapsed_ms"], 5000.0)

        # Segment 1: Positional matching vs sqlglot normalized AST
        self.assertEqual(rep["baseline"]["positional_matching"]["bound_candidate_id"], "sql_a")
        ast_r = rep["mechanism"]["ast_reconciliation"]
        self.assertEqual(ast_r["verified_candidate"], "sql_b")
        self.assertEqual(ast_r["basis_type"], "JOB_QUERY_MATCH")
        self.assertEqual(ast_r["candidate_statuses"]["sql_a"], "DISCARDED_CANDIDATE")
        self.assertFalse(ast_r["ws_comment_byte_equal"])
        self.assertTrue(ast_r["ws_comment_ast_equal"])
        self.assertFalse(ast_r["missing_refunds_ast_equal"])

        # Segment 2: Truncated visible sum vs paginated totalRows reconciliation
        tr_b = rep["baseline"]["truncated_sum"]
        self.assertEqual(tr_b["visible_row_count"], 3)
        self.assertEqual(tr_b["visible_sum_minor"], 35000)
        self.assertEqual(tr_b["event"]["payload"]["pageToken"], "tok_page_2")
        self.assertEqual(tr_b["event"]["payload"]["byteSize_simulated"]["marker"], "[SIMULATED]")

        pg_m = rep["mechanism"]["paginated_completeness"]
        self.assertEqual(pg_m["fetched_row_count"], pg_m["total_rows"])
        self.assertEqual(pg_m["total_rows"], 5)
        self.assertIsNone(pg_m["final_page_token"])
        self.assertTrue(pg_m["job_complete"])
        self.assertEqual(pg_m["complete_sum_minor"], 50000)
        self.assertLess(tr_b["visible_sum_minor"], pg_m["complete_sum_minor"])
        self.assertEqual(pg_m["q2_sum_minor"], int(qoq_s1["q2_net_minor"]))
        self.assertEqual(pg_m["q3_sum_minor"], int(qoq_s1["q3_net_minor"]))

        # Segment 3: Trailer error blocks publication, idempotent pub stays 1, 5 raw nodes immutable
        self.assertTrue(rep["baseline"]["trailer_premature_publish"]["published"])
        gate = rep["mechanism"]["two_stage_gate_and_ledger"]
        self.assertEqual(gate["trailer_blocked"]["transport_status"], "TRANSPORT_FAILED")
        self.assertFalse(gate["trailer_blocked"]["published"])
        self.assertEqual(gate["trailer_blocked"]["deliverable_count"], 0)
        self.assertEqual(gate["idempotent_publish_1"]["deliverable_count"], 1)
        self.assertEqual(gate["idempotent_publish_2"]["deliverable_count"], 1)
        self.assertEqual(gate["raw_observation_count_before"], 5)
        self.assertEqual(gate["raw_observation_count_after"], 5)
        self.assertEqual(gate["link_versions"], 2)
        self.assertTrue(gate["digests_unchanged"])

        # Segment 4: String comparison trap vs int/Decimal pure function
        self.assertTrue(rep["baseline"]["string_and_zero_div"]["string_9000_gt_18000"])
        self.assertTrue(rep["baseline"]["string_and_zero_div"]["zero_division_caught"])
        qoq_m = rep["mechanism"]["deterministic_qoq_python"]
        self.assertFalse(qoq_m["int_9000_gt_18000"])
        self.assertEqual(qoq_m["delta_minor"], -4000)
        self.assertEqual(qoq_m["qoq_pct"], "-14.81%")
        self.assertEqual(qoq_m["products"]["A"]["delta_minor"], -1000)
        self.assertEqual(qoq_m["products"]["A"]["qoq_pct"], "-11.11%")
        self.assertEqual(qoq_m["products"]["B"]["delta_minor"], -8000)
        self.assertEqual(qoq_m["products"]["B"]["qoq_pct"], "-44.44%")
        self.assertEqual(qoq_m["products"]["C"]["delta_minor"], 5000)
        self.assertEqual(qoq_m["products"]["C"]["qoq_pct"], "N/A_ZERO_BASE")
        self.assertFalse(qoq_m["zero_division_raised"])
        self.assertTrue(qoq_m["conservation_passed"])
        self.assertEqual(qoq_m["sum_product_deltas_minor"], -4000)

        # Segment 5: Dual job same SQL -> AMBIGUOUS -> last DONE & errorResult None (bq_job_J8)
        dual = rep["mechanism"]["dual_job_disambiguation"]
        self.assertEqual(dual["link_status"], "AMBIGUOUS")
        self.assertEqual(dual["selected_job_id"], "bq_job_J8")
        self.assertEqual(dual["selected_q2_minor"], 27000)
        self.assertEqual(dual["selected_q3_minor"], 23000)
        self.assertEqual(dual["j7_s0_q3_b_minor"], 12000)
        self.assertEqual(dual["j7_s0_q3_minor"], s0_q3)

        # Segment 6: Boundaries
        bnd = rep["boundaries"]
        self.assertEqual(bnd["looker_no_job_handle"]["job_lookup_status"], "job_metadata_unobserved")
        self.assertEqual(bnd["looker_no_job_handle"]["jobs_get_calls"], 0)
        self.assertEqual(bnd["looker_no_job_handle"]["verification_label"], "STREAM_VISIBLE_ONLY")
        self.assertLess(
            bnd["looker_no_job_handle"]["local_order_rank"],
            bnd["looker_no_job_handle"]["formal_local_order_rank"],
        )
        self.assertEqual(bnd["permission_denied_no_rewrite"]["rewrite_attempts_count"], 1)
        self.assertFalse(bnd["permission_denied_no_rewrite"]["next_rewrite_triggered"])
        self.assertEqual(bnd["permission_denied_no_rewrite"]["status"], "REJECTED_BY_AUTH")
        self.assertEqual(bnd["permission_denied_no_rewrite"]["reason_code"], "PERMISSION_DENIED")

    def test_02_counterfactuals(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab09StreamingEvidenceCompleteness().run(output_dir=tmp)

        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["ast_reconciliation"]["verified_candidate"],
            counterfactual_value=rep["baseline"]["positional_matching"]["bound_candidate_id"],
            expected_governed="sql_b",
            expected_counterfactual="sql_a",
            msg="normalized AST vs positional matching",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["paginated_completeness"]["complete_sum_minor"],
            counterfactual_value=rep["baseline"]["truncated_sum"]["visible_sum_minor"],
            expected_governed=50000,
            expected_counterfactual=35000,
            msg="paginated total vs truncated visible sum",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["two_stage_gate_and_ledger"]["trailer_blocked"]["published"],
            counterfactual_value=rep["baseline"]["trailer_premature_publish"]["published"],
            expected_governed=False,
            expected_counterfactual=True,
            msg="two-stage gate vs premature publish on trailer error",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["deterministic_qoq_python"]["int_9000_gt_18000"],
            counterfactual_value=rep["baseline"]["string_and_zero_div"]["string_9000_gt_18000"],
            expected_governed=False,
            expected_counterfactual=True,
            msg="integer cents vs string comparison 9000 > 18000",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["dual_job_disambiguation"]["selected_q3_minor"],
            counterfactual_value=rep["mechanism"]["dual_job_disambiguation"]["j7_s0_q3_minor"],
            expected_governed=23000,
            expected_counterfactual=25000,
            msg="last DONE clean job J8 vs earlier job J7",
        )

    def test_03_compat_mode_runs_without_skip(self) -> None:
        self._require_sqlglot()
        spec = get_lab_spec("LAB-09")
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab09StreamingEvidenceCompleteness().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            suite_summary, rc = execute_suite(
                [spec],
                output_root=Path(tmp) / "suite_out",
                engine="compat",
                clean=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(suite_summary["labs_passed"], 1)
            self.assertEqual(suite_summary["labs_skipped"], 0)
            self.assertEqual(suite_summary["results"]["LAB-09"]["status"], "PASS")

    def test_04_readme_disclaimers_exercises_and_no_bare_assert(self) -> None:
        readme_path = _LABS_ROOT / "labs" / "lab09_streaming_evidence_completeness" / "README.md"
        self.assertTrue(readme_path.exists())
        text = readme_path.read_text(encoding="utf-8")
        first_para = text.splitlines()[0]
        self.assertIn("合成数据", first_para)
        self.assertIn("3,000,000", first_para)
        self.assertIn("LocalBigQueryJobStub", first_para)
        self.assertIn("本地名字", first_para)
        self.assertIn("本实验能证明", text)
        self.assertIn("本实验不能证明", text)
        for flag in ("--truncate-at", "--inject-trailer-error", "--attempts"):
            self.assertIn(flag, text)

        src = (_LABS_ROOT / "labs" / "lab09_streaming_evidence_completeness" / "run_lab09.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(src)
        self.assertFalse(any(isinstance(node, ast.Assert) for node in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
