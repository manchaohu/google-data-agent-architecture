"""Tests for LAB-10: technical green vs business correctness (WI-25)."""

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
from labs.lab10_technical_success_semantic_gate.run_lab10 import (  # noqa: E402
    Lab10TechnicalSuccessSemanticGate,
)
from run_all import execute_suite  # noqa: E402


class TestLab10TechnicalSuccessSemanticGate(unittest.TestCase):
    def _require_native_and_sqlglot(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_sqlglot:
            self.skipTest(
                f"LAB-10 requires native DuckDB EXPLAIN and sqlglot "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

    def test_01_section_12_4_and_all_five_segments_native(self) -> None:
        self._require_native_and_sqlglot()
        spec = get_lab_spec("LAB-10")
        self.assertEqual(spec.folder_name, "lab10_technical_success_semantic_gate")
        self.assertEqual(spec.required_capabilities, ("sqlglot", "native_duckdb"))
        self.assertIn("Ch09", spec.book_chapters[0])

        bm = compute_all_benchmarks()
        q3_v1 = int(bm["q3_v1_discounted_minor"])
        q3_s0 = int(bm["q3_v2_net_s0_minor"])
        q3_s1 = int(bm["q3_v2_net_s1_minor"])

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab10TechnicalSuccessSemanticGate().run(output_dir=tmp, engine="native")
        assert_report_passed(self, rep)
        self.assertLess(rep["elapsed_ms"], 5000.0)

        # Segment 1: 6 gates
        gates = rep["mechanism"]["six_gates"]
        wrong = gates["wrong_definition_blocked"]
        for s_key in ("STAGE_1_COMPILE", "STAGE_2_POLICY", "STAGE_3_DRY_PLAN", "STAGE_4_EXPLAIN"):
            self.assertEqual(wrong["stages"][s_key]["status"], "PASS")
        self.assertEqual(wrong["stages"]["STAGE_5_EXECUTE"]["status"], "DONE")
        self.assertEqual(wrong["amount_minor"], q3_v1)
        self.assertEqual(wrong["stages"]["STAGE_6_BUSINESS_VERIFY"]["status"], "FAIL")
        self.assertEqual(wrong["status"], "FAILED_SEMANTICS")
        self.assertFalse(wrong["published"])

        v2_ok = gates["v2_passed"]
        self.assertTrue(v2_ok["published"])
        self.assertEqual(v2_ok["amount_minor"], q3_s1)

        inv = gates["invented_column"]
        self.assertEqual(inv["stages"]["STAGE_3_DRY_PLAN"]["status"], "PASS")
        self.assertEqual(inv["stages"]["STAGE_4_EXPLAIN"]["status"], "FAIL")
        self.assertIsNone(inv["amount_minor"])

        del_blk = gates["delete_blocked"]
        self.assertEqual(del_blk["stages"]["STAGE_2_POLICY"]["status"], "FAIL")
        self.assertEqual(del_blk["reason_code"], "BLOCKED_STATEMENT")
        self.assertFalse(del_blk["stages"]["STAGE_4_EXPLAIN"]["explain_invoked"])

        # Segment 2: Three orthogonal causes
        causes = rep["mechanism"]["three_orthogonal_causes"]
        c_def = causes["case_defect_01"]
        c_ver = causes["case_definition_01"]
        c_s0 = causes["case_snapshot_01_s0"]
        c_s1 = causes["case_snapshot_01_s1"]

        self.assertEqual(c_def["cause_label"], "CASE-DEFECT-01")
        self.assertEqual(c_def["status"], "FAILED_SEMANTICS")
        self.assertEqual(c_ver["cause_label"], "CASE-DEFINITION-01")
        self.assertEqual(c_ver["amount_minor"], q3_v1)
        self.assertFalse(c_ver["is_defect"])
        self.assertEqual(c_ver["reason_code"], "METRIC_DEFINITION_UPGRADE")
        self.assertEqual(c_s0["cause_label"], "CASE-SNAPSHOT-01")
        self.assertEqual(c_s0["amount_minor"], q3_s0)
        self.assertEqual(c_s0["release_tier"], "PRELIMINARY")
        self.assertEqual(c_s0["reason_code"], "LATE_REFUND_INGESTION")
        self.assertEqual(c_s1["amount_minor"], q3_s1)
        self.assertEqual(c_s1["release_tier"], "FORMAL")
        self.assertEqual(len({c_def["cause_label"], c_ver["cause_label"], c_s0["cause_label"]}), 3)

        # Segment 3: Memory promotion firewall
        self.assertEqual(rep["baseline"]["memory_promotion_polluted"]["memory_entry_count"], 1)
        self.assertEqual(rep["baseline"]["memory_promotion_polluted"]["reused_amount_minor"], q3_v1)
        self.assertEqual(rep["mechanism"]["memory_promotion_firewall"]["memory_count_after_wrong_blocked"], 0)
        self.assertEqual(rep["mechanism"]["memory_promotion_firewall"]["fallback_approved_v2_amount"], q3_s1)

        # Segment 4 & 5: L6 heuristic (strip + miss + false positive) & L3 local completeness
        l6 = rep["boundaries"]["l6_narrative_heuristic"]
        self.assertEqual(l6["stripped_case"]["stripped_count"], 1)
        self.assertIn("产品B（-8000分）", l6["stripped_case"]["formal_text"])
        self.assertNotIn("仓库缺货", l6["stripped_case"]["formal_text"])
        self.assertIn("买家兴趣变淡", l6["false_negative_paraphrase"]["formal_text"])
        self.assertEqual(l6["false_positive_meta_sentence"]["stripped_count"], 1)
        self.assertNotIn("报告中没有缺货字段", l6["false_positive_meta_sentence"]["formal_text"])

        l3 = rep["boundaries"]["l3_local_completeness"]
        self.assertEqual(l3["reported_rows"], l3["actual_query_row_count"])
        self.assertFalse(l3["truncated"])
        self.assertFalse(l3["jobs_get_called"])
        self.assertFalse(l3["allocated_3mb_buffer"])

    def test_02_counterfactuals(self) -> None:
        self._require_native_and_sqlglot()
        bm = compute_all_benchmarks()
        q3_v1 = int(bm["q3_v1_discounted_minor"])
        q3_s1 = int(bm["q3_v2_net_s1_minor"])

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab10TechnicalSuccessSemanticGate().run(output_dir=tmp, engine="native")

        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["six_gates"]["v2_passed"]["amount_minor"],
            counterfactual_value=rep["mechanism"]["six_gates"]["wrong_definition_blocked"]["amount_minor"],
            expected_governed=q3_s1,
            expected_counterfactual=q3_v1,
            msg="v2 passed amount vs wrong definition amount",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["six_gates"]["v2_passed"]["published"],
            counterfactual_value=rep["mechanism"]["six_gates"]["wrong_definition_blocked"]["published"],
            expected_governed=True,
            expected_counterfactual=False,
            msg="v2 published vs wrong blocked at Stage 6",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["memory_promotion_firewall"]["memory_count_after_wrong_blocked"],
            counterfactual_value=rep["baseline"]["memory_promotion_polluted"]["memory_entry_count"],
            expected_governed=0,
            expected_counterfactual=1,
            msg="governed memory firewall vs polluted baseline memory",
        )

    def test_03_compat_mode_explicitly_skips_lab10_with_reason(self) -> None:
        spec = get_lab_spec("LAB-10")
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab10TechnicalSuccessSemanticGate().run(output_dir=tmp, engine="compat")
            self.assertEqual(rep["status"], "SKIP")
            self.assertIn("native_duckdb", rep["skip_reason"])

            suite_summary, rc = execute_suite(
                [spec],
                output_root=Path(tmp) / "suite_out",
                engine="compat",
                clean=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(suite_summary["labs_skipped"], 1)
            self.assertEqual(suite_summary["results"]["LAB-10"]["status"], "SKIP")
            self.assertIn("native_duckdb", suite_summary["results"]["LAB-10"]["skip_reason"])

    def test_04_readme_disclaimers_exercises_and_no_bare_assert(self) -> None:
        readme_path = _LABS_ROOT / "labs" / "lab10_technical_success_semantic_gate" / "README.md"
        self.assertTrue(readme_path.exists())
        text = readme_path.read_text(encoding="utf-8")
        first_para = text.splitlines()[0]
        self.assertIn("sqlglot", first_para)
        self.assertIn("DuckDB", first_para)
        self.assertIn("EXPLAIN", first_para)
        self.assertIn("Wren", first_para)
        self.assertIn("DA-006", first_para)
        self.assertIn("[D1]", first_para)
        self.assertIn("收窄", first_para)
        self.assertIn("漏检", first_para)
        self.assertIn("误伤", first_para)
        self.assertIn("本实验能证明", text)
        self.assertIn("本实验不能证明", text)
        self.assertIn("BigQuery", text)
        for flag in ("--definition", "--disable-gate"):
            self.assertIn(flag, text)

        src = (_LABS_ROOT / "labs" / "lab10_technical_success_semantic_gate" / "run_lab10.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(src)
        self.assertFalse(any(isinstance(node, ast.Assert) for node in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
