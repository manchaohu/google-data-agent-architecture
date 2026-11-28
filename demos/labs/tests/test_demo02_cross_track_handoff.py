#!/usr/bin/env python3
"""Unit, counterfactual, and boundary tests for DEMO-02: Cross-Track Handoff."""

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

from _helpers import (  # noqa: E402
    assert_counterfactual_divergence,
    assert_report_passed,
    skip_if_native_unavailable,
)
from data_agent_labs.benchmarks import compute_all_benchmarks  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import OFFICIAL_LABS, get_lab_spec  # noqa: E402
from labs.demo02_cross_track_handoff.run_demo02 import Demo02CrossTrackHandoff  # noqa: E402


class TestDemo02CrossTrackHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # DEMO-02 requires native DuckDB + sqlglot; skip the whole class cleanly when unavailable.
        if detect_engine("auto").engine_mode != "native":
            raise unittest.SkipTest(
                "DEMO-02 requires native DuckDB and sqlglot; not available in this environment"
            )
        cls.bm = compute_all_benchmarks()
        with tempfile.TemporaryDirectory() as tmp:
            cls.report = Demo02CrossTrackHandoff().run(output_dir=tmp, engine="native")

    def test_01_registry_baseline_and_mechanism(self) -> None:
        skip_if_native_unavailable(self)
        lab_specs = {spec.lab_id: spec for spec in OFFICIAL_LABS}
        self.assertIn("DEMO-02", lab_specs)
        spec = get_lab_spec("DEMO-02")
        self.assertEqual(spec.folder_name, "demo02_cross_track_handoff")
        self.assertEqual(spec.book_chapters, ("Ch01", "Ch10", "Ch11", "Ch14"))
        self.assertEqual(spec.required_capabilities, ("sqlglot", "native_duckdb"))
        assert_report_passed(self, self.report)

        base = self.report["baseline"]
        self.assertEqual(base["baseline_setup"]["baseline_incremental_rows"], 0)
        self.assertEqual(base["baseline_setup"]["baseline_public_q3_minor"], 25000)
        self.assertEqual(base["ledger_r1"]["delivered_value_minor"], 25000)
        ro = base["readonly_analysis"]
        self.assertTrue(ro["authorized_write_set_empty"])
        self.assertEqual(ro["observed_q3_minor"], 25000)
        self.assertEqual(ro["benchmark_q3_minor"], self.bm["q3_v2_net_s1_minor"])
        self.assertEqual(ro["benchmark_q3_minor"], 23000)
        self.assertTrue(ro["write_blocked"])
        self.assertEqual(ro["exception_type"], "EnginePermissionException")
        self.assertFalse(ro["new_table_created"])
        self.assertEqual(ro["ledger_count_before_handoff"], 1)

        wf = self.report["mechanism"]["cross_track_workflow"]
        handoff = wf["cross_track_handoff"]
        eng = wf["engineering_execution"]
        ledger = wf["ledger"]
        self.assertFalse(handoff["state_machine_refusal"]["allowed"])
        self.assertEqual(
            handoff["engineering_task"]["parent_task_id"],
            wf["readonly_analysis"]["contract"]["task_id"],
        )
        self.assertEqual(handoff["human_gate"]["gate_id"], "HG2_CHANGE_APPROVAL")
        self.assertEqual(handoff["human_gate_count"], 1)
        self.assertTrue(eng["isolated_schemas_distinct"])
        self.assertEqual(eng["write_set_review"]["violations"], [])
        self.assertEqual(eng["incremental_rows"], 2)
        self.assertEqual(eng["assertion_status"], "SUCCEEDED")
        self.assertTrue(eng["wap_publish"]["published"])
        self.assertEqual(wf["final_public_q3_minor"], self.bm["q3_v2_net_s1_minor"])
        self.assertEqual(wf["final_public_q3_minor"], 23000)
        self.assertTrue(ledger["r2_created"])
        self.assertEqual(ledger["r2"]["delivered_value_minor"], 23000)
        self.assertEqual(ledger["r2"]["parent_release_id"], "r1")
        self.assertEqual(ledger["r2"]["delta_from_parent_minor"], -2000)
        self.assertEqual(ledger["r2"]["revision_reason_code"], "LATE_REFUND_INGESTION")
        self.assertEqual(ledger["r2"]["release_lineage_status"], "RESTATED")
        self.assertEqual(ledger["r1"]["delivered_value_minor"], 25000)

    def test_02_counterfactual_pairs(self) -> None:
        skip_if_native_unavailable(self)
        base = self.report["baseline"]
        mech_wf = self.report["mechanism"]["cross_track_workflow"]
        bnd = self.report["boundaries"]
        unapproved = bnd["unapproved_boundary"]
        lb3 = bnd["approved_lookback3_boundary"]

        # 1. Read-only 25000 vs independent benchmark 23000
        ro = base["readonly_analysis"]
        assert_counterfactual_divergence(
            self,
            governed_value=ro["benchmark_q3_minor"],
            counterfactual_value=ro["observed_q3_minor"],
            expected_governed=23000,
            expected_counterfactual=25000,
            msg="readonly_25000_vs_benchmark_23000",
        )

        # 2. Read-only connection write rejected vs approved engineering task published
        assert_counterfactual_divergence(
            self,
            governed_value=(
                mech_wf["engineering_execution"]["wap_publish"]["published"],
                mech_wf["final_public_q3_minor"],
            ),
            counterfactual_value=(
                not ro["write_blocked"],
                ro["observed_q3_minor"],
            ),
            expected_governed=(True, 23000),
            expected_counterfactual=(False, 25000),
            msg="readonly_write_blocked_vs_eng_published",
        )

        # 3. Unapproved (ledger only r1, gate_count=0) vs approved + 30d (r2=23000, r1=25000, gate_count=1)
        assert_counterfactual_divergence(
            self,
            governed_value=(
                mech_wf["ledger"]["release_count"],
                mech_wf["ledger"]["r2"]["delivered_value_minor"],
                mech_wf["ledger"]["r1"]["delivered_value_minor"],
                mech_wf["cross_track_handoff"]["human_gate_count"],
            ),
            counterfactual_value=(
                unapproved["ledger"]["release_count"],
                unapproved["ledger"]["r2"],
                unapproved["ledger"]["r1"]["delivered_value_minor"],
                unapproved["cross_track_handoff"]["human_gate_count"],
            ),
            expected_governed=(2, 23000, 25000, 1),
            expected_counterfactual=(1, None, 25000, 0),
            msg="unapproved_r1_only_vs_approved_30d_r2",
        )

        # 4. Approved + 3d window (25000, 0 rows, no r2) vs approved + 30d window (23000, 2 rows, r2=23000)
        assert_counterfactual_divergence(
            self,
            governed_value=(
                mech_wf["final_public_q3_minor"],
                mech_wf["engineering_execution"]["incremental_rows"],
                mech_wf["ledger"]["r2"]["delivered_value_minor"],
            ),
            counterfactual_value=(
                lb3["final_public_q3_minor"],
                lb3["engineering_execution"]["incremental_rows"],
                lb3["ledger"]["r2"],
            ),
            expected_governed=(23000, 2, 23000),
            expected_counterfactual=(25000, 0, None),
            msg="approved_lookback3_vs_lookback30",
        )

    def test_03_boundaries_and_readme_no_bare_assert(self) -> None:
        non_demo = self.report["boundaries"]["non_demonstrated_items"]
        for key in (
            "hg1_scope_clarification",
            "hg3_egress_approval",
            "hg4_restatement_sign_off",
            "real_git_pr",
            "act_as",
            "cloud_scheduler",
            "llm",
        ):
            self.assertFalse(non_demo[key]["demonstrated"])

        script_path = LABS_ROOT / "labs" / "demo02_cross_track_handoff" / "run_demo02.py"
        tree = ast.parse(script_path.read_text(encoding="utf-8"))
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, ast.Assert)], [])

        readme_path = LABS_ROOT / "labs" / "demo02_cross_track_handoff" / "README.md"
        readme_text = readme_path.read_text(encoding="utf-8")
        first_para = readme_text.splitlines()[0]
        for token in (
            "大模型",
            "真实 Dataform",
            "Google Cloud",
            "25000",
            "3",
            "回刷窗口",
            "S0",
            "一次模拟审批",
            "Git PR",
            "actAs",
            "三道人工门禁",
            "只列名",
            "不演示",
        ):
            self.assertIn(token, first_para)
        self.assertIn("本实验能证明", readme_text)
        self.assertIn("本实验不能证明", readme_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
