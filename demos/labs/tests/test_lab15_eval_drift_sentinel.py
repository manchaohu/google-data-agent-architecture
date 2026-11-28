#!/usr/bin/env python3
"""Unit and counterfactual tests for LAB-15: Evaluation Metrics & Drift Sentinel."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import tempfile
import unittest

LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(LABS_ROOT), str(LABS_ROOT / "src"), str(LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import assert_counterfactual_divergence, assert_report_passed  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import OFFICIAL_LABS, get_lab_spec  # noqa: E402
from labs.lab15_eval_drift_sentinel.run_lab15 import Lab15EvalDriftSentinel  # noqa: E402


class TestLab15EvalDriftSentinel(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # LAB-15 declares no required capabilities; run under whichever engine is available.
        engine_mode = detect_engine("auto").engine_mode
        with tempfile.TemporaryDirectory() as tmp:
            cls.report = Lab15EvalDriftSentinel().run(output_dir=tmp, engine=engine_mode)

    def test_01_registry_and_all_three_segments(self) -> None:
        lab_specs = {spec.lab_id: spec for spec in OFFICIAL_LABS}
        self.assertIn("LAB-15", lab_specs)
        spec = get_lab_spec("LAB-15")
        self.assertEqual(spec.folder_name, "lab15_eval_drift_sentinel")
        self.assertEqual(spec.book_chapters, ("Ch13",))
        self.assertEqual(spec.required_capabilities, ())
        assert_report_passed(self, self.report)

        # Segment 1: session granularity
        base_sess = self.report["baseline"]["session_granularity_baseline"]
        mech_sess = self.report["mechanism"]["session_granularity_mechanism"]
        self.assertEqual(mech_sess["marker"], "[SYNTHETIC]")
        self.assertEqual(mech_sess["row_count"], 5)
        self.assertEqual(base_sess["reported_conversation_count"], 5)
        self.assertEqual(mech_sess["conversation_count"], 2)
        self.assertEqual(mech_sess["task_count"], 3)
        self.assertEqual(mech_sess["attempt_count"], 4)

        # Segment 2: SQL comparison & fanout
        sql_sec = self.report["mechanism"]["sql_equivalence_and_fanout"]
        def_eps = sql_sec["default_epsilon"]
        loose_eps = sql_sec["loose_epsilon_10000"]
        self.assertEqual(def_eps["anti_join"]["string_match_status"], "INCONSISTENT")
        self.assertEqual(def_eps["anti_join"]["result_set_status"], "EQUIVALENT")
        self.assertEqual(def_eps["anti_join"]["left_join_rows"], [["SL-2", 3000]])
        self.assertEqual(def_eps["anti_join"]["not_exists_rows"], [["SL-2", 3000]])
        self.assertEqual(def_eps["net_sales_fanout"]["preagg_net_minor"], 10000)
        self.assertEqual(def_eps["net_sales_fanout"]["fanout_net_minor"], 20000)
        self.assertEqual(def_eps["net_sales_fanout"]["result_set_status"], "RESULT_SET_DIVERGED")
        self.assertEqual(loose_eps["net_sales_fanout"]["result_set_status"], "EQUIVALENT")

        # Segment 3: Enum cardinality sentinel
        enum_sec = self.report["mechanism"]["enum_cardinality_sentinel"]
        uninj = enum_sec["uninjected"]
        part = enum_sec["injected_partial_refunded"]
        unk = enum_sec["injected_unknown_enum"]

        self.assertEqual(uninj["cardinality"], 1)
        self.assertFalse(uninj["alert_triggered"])
        self.assertEqual(uninj["settled_filtered_minor"], 2000)
        self.assertEqual(uninj["full_total_minor"], 2000)

        self.assertFalse(part["execution_error"])
        self.assertEqual(part["settled_filtered_minor"], 2000)
        self.assertEqual(part["full_total_minor"], 2500)
        self.assertEqual(part["under_counted_minor"], 500)
        self.assertEqual(part["cardinality"], 2)
        self.assertEqual(part["reason_code"], "ENUM_CARDINALITY_CHANGED")
        self.assertTrue(part["rerun_golden"])
        self.assertIsNone(part["new_metric_bucket"])
        self.assertEqual(part["adjudication_reason_code"], "HUMAN_ADJUDICATION_REQUIRED")
        self.assertFalse(part["auto_merged_into_settled"])

        self.assertEqual(unk["reason_code"], "UNKNOWN_ENUM_VALUE")
        self.assertEqual(unk["added_rows"], 0)
        self.assertEqual(unk["cardinality"], 1)

    def test_02_counterfactual_pairs(self) -> None:
        base_sess = self.report["baseline"]["session_granularity_baseline"]
        mech_sess = self.report["mechanism"]["session_granularity_mechanism"]
        assert_counterfactual_divergence(
            self,
            governed_value=mech_sess["conversation_count"],
            counterfactual_value=base_sess["reported_conversation_count"],
            expected_governed=2,
            expected_counterfactual=5,
            msg="session_vs_conversation_count",
        )

        sql_sec = self.report["mechanism"]["sql_equivalence_and_fanout"]
        def_eps = sql_sec["default_epsilon"]
        loose_eps = sql_sec["loose_epsilon_10000"]
        assert_counterfactual_divergence(
            self,
            governed_value=def_eps["anti_join"]["result_set_status"],
            counterfactual_value=def_eps["anti_join"]["string_match_status"],
            expected_governed="EQUIVALENT",
            expected_counterfactual="INCONSISTENT",
            msg="antijoin_string_vs_result_set",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=def_eps["net_sales_fanout"]["preagg_net_minor"],
            counterfactual_value=def_eps["net_sales_fanout"]["fanout_net_minor"],
            expected_governed=10000,
            expected_counterfactual=20000,
            msg="preagg_vs_fanout",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=def_eps["net_sales_fanout"]["result_set_status"],
            counterfactual_value=loose_eps["net_sales_fanout"]["result_set_status"],
            expected_governed="RESULT_SET_DIVERGED",
            expected_counterfactual="EQUIVALENT",
            msg="epsilon_1e6_vs_10000",
        )

        enum_sec = self.report["mechanism"]["enum_cardinality_sentinel"]
        uninj = enum_sec["uninjected"]
        part = enum_sec["injected_partial_refunded"]
        unk = enum_sec["injected_unknown_enum"]
        assert_counterfactual_divergence(
            self,
            governed_value=(part["cardinality"], part["settled_filtered_minor"], part["full_total_minor"], part["under_counted_minor"]),
            counterfactual_value=(uninj["cardinality"], uninj["settled_filtered_minor"], uninj["full_total_minor"], uninj["under_counted_minor"]),
            expected_governed=(2, 2000, 2500, 500),
            expected_counterfactual=(1, 2000, 2000, 0),
            msg="enum_uninjected_vs_partial_refunded",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=part["added_rows"],
            counterfactual_value=unk["added_rows"],
            expected_governed=1,
            expected_counterfactual=0,
            msg="partial_refunded_added_vs_unknown_enum",
        )

    def test_03_boundaries_and_readme_no_bare_assert(self) -> None:
        non_demo = self.report["boundaries"]["sentinel_and_scope_boundary"]["non_demonstrated_items"]
        for key in (
            "retrieval_binding",
            "ast_invariants",
            "trajectory_budget",
            "dataplex",
            "cloud_scheduler",
            "looker",
        ):
            self.assertFalse(non_demo[key]["demonstrated"])

        script_path = LABS_ROOT / "labs" / "lab15_eval_drift_sentinel" / "run_lab15.py"
        tree = ast.parse(script_path.read_text(encoding="utf-8"))
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, ast.Assert)], [])

        readme_path = LABS_ROOT / "labs" / "lab15_eval_drift_sentinel" / "README.md"
        readme_text = readme_path.read_text(encoding="utf-8")
        first_para = readme_text.splitlines()[0]
        for token in (
            "大模型",
            "合成数据",
            "BigQuery",
            "字符串",
            "结果等价",
            "不自动归类",
            "Dataplex",
            "Cloud Scheduler",
            "Looker",
            "只列名",
            "LAB-05",
        ):
            self.assertIn(token, first_para)
        self.assertIn("本实验能证明", readme_text)
        self.assertIn("本实验不能证明", readme_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
