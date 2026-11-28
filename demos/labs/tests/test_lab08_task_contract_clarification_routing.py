#!/usr/bin/env python3
"""Unit and counterfactual tests for LAB-08: Task Contract & Clarification Routing."""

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
from data_agent_labs.benchmarks import compute_all_benchmarks  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import OFFICIAL_LABS, get_lab_spec  # noqa: E402
from labs.lab08_task_contract_clarification_routing.run_lab08 import (  # noqa: E402
    DRY_RUN_GREEN_BYTES,
    DRY_RUN_MAX_BILLED_CAP_BYTES,
    DRY_RUN_RED_BYTES,
    DRY_RUN_YELLOW_BYTES,
    Lab08TaskContractClarificationRouting,
)


class TestLab08TaskContractClarificationRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        caps = detect_engine("auto")
        if not caps.supports_sqlglot:
            raise unittest.SkipTest("LAB-08 requires sqlglot; not available in this environment")
        cls.benchmarks = compute_all_benchmarks()
        with tempfile.TemporaryDirectory() as tmp:
            cls.report = Lab08TaskContractClarificationRouting().run(
                output_dir=tmp, engine=caps.engine_mode
            )

    def test_01_registry_and_assertions_pass(self) -> None:
        lab_specs = {spec.lab_id: spec for spec in OFFICIAL_LABS}
        self.assertIn("LAB-08", lab_specs)
        spec = get_lab_spec("LAB-08")
        self.assertEqual(spec.folder_name, "lab08_task_contract_clarification_routing")
        self.assertEqual(spec.book_chapters, ("Ch01", "Ch02", "Ch06"))
        self.assertEqual(spec.required_capabilities, ("sqlglot",))
        assert_report_passed(self, self.report)
        self.assertGreaterEqual(len(self.report["assertions"]), 30)
        assert_counterfactual_divergence(
            self,
            governed_value=self.report["mechanism"]["chat_window_contract"]["window_2"][
                "amount_minor"
            ],
            counterfactual_value=self.report["baseline"]["chat_window_baseline"]["window_2"][
                "amount_minor"
            ],
            expected_governed=self.benchmarks["q3_v2_net_s1_minor"],
            expected_counterfactual=38000,
            msg="chat_window=2",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=self.report["mechanism"]["four_state_routing"]["ambiguous_no_default"][
                "state"
            ],
            counterfactual_value=self.report["baseline"]["metric_catalog_baseline"][
                "ambiguous_blind_first_match"
            ]["metric_id"],
            expected_governed="WAITING_CLARIFICATION",
            expected_counterfactual="gross_sales",
            msg="ambiguous_question_routing",
        )

    def test_02_seg1_explicit_phrasings_and_baseline_ambiguous(self) -> None:
        disambig = self.report["mechanism"]["metric_disambiguation"]
        by_metric = {item["selected_metric"]: item for item in disambig}
        self.assertEqual(by_metric["gross_sales"]["amount_minor"], self.benchmarks["q3_gross_minor"])
        self.assertEqual(
            by_metric["discounted_v1"]["amount_minor"], self.benchmarks["q3_v1_discounted_minor"]
        )
        self.assertEqual(
            by_metric["net_sales_v2"]["amount_minor"], self.benchmarks["q3_v2_net_s1_minor"]
        )

        base_ambig = self.report["baseline"]["metric_catalog_baseline"]["ambiguous_blind_first_match"]
        self.assertEqual(base_ambig["metric_id"], "gross_sales")
        self.assertEqual(base_ambig["amount_minor"], 26000)

    def test_03_seg2_chat_window_truncation_counterfactual(self) -> None:
        base_win = self.report["baseline"]["chat_window_baseline"]
        mech_win = self.report["mechanism"]["chat_window_contract"]
        self.assertEqual(base_win["window_4"]["amount_minor"], 23000)
        self.assertEqual(base_win["window_2"]["amount_minor"], 38000)
        self.assertTrue(base_win["window_2"]["include_test_accounts"])

        self.assertEqual(mech_win["window_4"]["amount_minor"], 23000)
        self.assertEqual(mech_win["window_2"]["amount_minor"], 23000)
        self.assertFalse(mech_win["window_2"]["include_test_accounts"])

    def test_04_seg3_four_state_routing(self) -> None:
        routing = self.report["mechanism"]["four_state_routing"]
        self.assertEqual(routing["pii_rejected"]["state"], "REJECTED")
        self.assertEqual(routing["pii_rejected"]["compute_calls"], 0)
        self.assertIsNone(routing["pii_rejected"]["amount_minor"])

        self.assertEqual(routing["ambiguous_no_default"]["state"], "WAITING_CLARIFICATION")
        self.assertEqual(len(routing["ambiguous_no_default"]["candidate_metrics"]), 3)
        self.assertEqual(routing["ambiguous_no_default"]["compute_calls"], 0)

        converged = routing["ambiguous_with_org_default"]
        self.assertEqual(converged["state"], "CONVERGE_WITH_DEFAULTS")
        self.assertEqual(converged["compute_calls"], 1)
        self.assertEqual(converged["amount_minor"], 23000)
        self.assertEqual(converged["echoed_metric"], "net_sales_v2")
        self.assertIn("is_test_account = FALSE", converged["echoed_filters"])

        missing_win = routing["missing_time_window"]
        self.assertEqual(missing_win["state"], "WAITING_CLARIFICATION")
        self.assertEqual(missing_win["reason_code"], "MISSING_TIME_WINDOW")
        self.assertEqual(missing_win["compute_calls"], 0)

        direct = routing["direct_execute"]
        self.assertEqual(direct["state"], "DIRECT_EXECUTE")
        self.assertEqual(direct["compute_calls"], 1)
        self.assertEqual(direct["amount_minor"], 23000)

    def test_05_seg4_contract_patching_independent_branches(self) -> None:
        patching = self.report["mechanism"]["contract_patching"]

        drill = patching["drilldown"]
        self.assertEqual(drill["contract"]["task_id"], "T_LAB08")
        self.assertEqual(drill["contract"]["revision_no"], 1)
        self.assertEqual(drill["contract"]["attempt_id"], 2)
        self.assertEqual(drill["amount_minor"], self.benchmarks["q3_east_rls_s1_minor"])

        switch = patching["metric_switch"]
        self.assertEqual(switch["contract"]["task_id"], "T_LAB08")
        self.assertEqual(switch["contract"]["revision_no"], 2)
        self.assertEqual(switch["contract"]["attempt_id"], 1)
        self.assertNotIn("region = EAST", switch["contract"]["analysis_basis"]["population_filters"])
        self.assertEqual(switch["amount_minor"], self.benchmarks["q3_v1_discounted_minor"])

        eng = patching["engineering_handoff"]
        self.assertEqual(eng["original_contract"]["status"], "HANDED_OFF")
        self.assertNotEqual(eng["new_engineering_contract"]["task_id"], "T_LAB08")
        self.assertEqual(eng["compute_calls"], 0)
        self.assertIsNone(eng["amount_minor"])

    def test_06_seg5_three_track_failure_isolation(self) -> None:
        base_f = self.report["baseline"]["three_track_baseline"]
        mech_f = self.report["mechanism"]["three_track_failure"]

        self.assertEqual(base_f["syntax_uncapped"]["decision"]["attempts"], 4)
        syn = mech_f["syntax_bounded"]["decision"]
        self.assertEqual(syn["attempts"], 3)
        self.assertEqual(syn["status"], "REPAIR_EXHAUSTED")
        self.assertEqual(len(syn["error_history"]), 3)

        self.assertEqual(base_f["auth_blind_retry"]["decision"]["attempt_count"], 2)
        auth = mech_f["auth_circuit_breaker"]["decision"]
        self.assertEqual(auth["attempt_count"], 1)
        self.assertFalse(auth["next_rewrite_triggered"])
        self.assertEqual(auth["reason_code"], "REJECTED_BY_AUTH")

        conf = mech_f["semantic_conflict"]
        self.assertEqual(conf["state"], "HUMAN_HANDOFF")
        self.assertEqual(conf["compute_calls"], 0)
        self.assertEqual(
            conf["handoff_bundle"]["candidates"], ["discounted_v1", "net_sales_v2"]
        )

    def test_07_seg6_partition_gate_and_dry_run_zones(self) -> None:
        gate_sec = self.report["mechanism"]["partition_gate_and_dry_run"]
        gates = gate_sec["partition_gates"]
        self.assertEqual(gates["func_wrap"]["reason_code"], "FUNCTION_WRAP")
        self.assertEqual(gates["func_wrap"]["dry_run_calls"], 0)
        self.assertEqual(gates["missing_partition"]["reason_code"], "MISSING_PARTITION_FILTER")
        self.assertEqual(gates["missing_partition"]["dry_run_calls"], 0)
        self.assertTrue(gates["valid_range"]["passed"])

        zones = gate_sec["dry_run_zones"]
        self.assertEqual(zones["green"]["receipt"]["marker"], "[SIMULATED]")
        self.assertEqual(zones["green"]["receipt"]["value"]["estimated_bytes"], DRY_RUN_GREEN_BYTES)
        self.assertEqual(zones["green"]["receipt"]["value"]["decision"], "ALLOW")
        self.assertEqual(
            zones["green"]["receipt"]["value"]["maximum_bytes_billed"], DRY_RUN_MAX_BILLED_CAP_BYTES
        )

        self.assertEqual(zones["yellow"]["receipt"]["value"]["estimated_bytes"], DRY_RUN_YELLOW_BYTES)
        self.assertEqual(zones["yellow"]["receipt"]["value"]["decision"], "WARN_ONLY")
        self.assertFalse(zones["yellow"]["receipt"]["value"]["circuit_broken"])

        self.assertEqual(zones["red"]["receipt"]["value"]["estimated_bytes"], DRY_RUN_RED_BYTES)
        self.assertTrue(zones["red"]["receipt"]["value"]["circuit_broken"])
        self.assertEqual(zones["red"]["receipt"]["value"]["reason_code"], "DRY_RUN_EXCEEDED_BUDGET")
        self.assertEqual(zones["red"]["compute_calls"], 0)

    def test_08_seg7_boundary_and_compat_no_skip(self) -> None:
        bnd = self.report["boundaries"]["catalog_omission_boundary"]["value"]
        self.assertEqual(bnd["full_catalog"]["state"], "WAITING_CLARIFICATION")
        self.assertEqual(bnd["partial_catalog"]["registered_count"], 1)
        self.assertEqual(bnd["partial_catalog"]["state"], "DIRECT_EXECUTE")
        self.assertTrue(bnd["partial_catalog"]["false_unique"])
        self.assertEqual(bnd["partial_catalog"]["amount_minor"], 23000)

        with tempfile.TemporaryDirectory() as compat_dir:
            compat_res = Lab08TaskContractClarificationRouting().run(
                output_dir=compat_dir, engine="compat"
            )
        assert_report_passed(self, compat_res)
        self.assertEqual(compat_res["status"], "PASS")
        self.assertEqual(sum(1 for a in compat_res["assertions"] if not a["passed"]), 0)

    def test_09_no_bare_assert_and_readme_first_paragraph(self) -> None:
        script_path = LABS_ROOT / "labs" / "lab08_task_contract_clarification_routing" / "run_lab08.py"
        tree = ast.parse(script_path.read_text(encoding="utf-8"))
        assert_nodes = [node for node in ast.walk(tree) if isinstance(node, ast.Assert)]
        self.assertEqual(assert_nodes, [], "run_lab08.py must not contain bare assert statements")

        readme_path = LABS_ROOT / "labs" / "lab08_task_contract_clarification_routing" / "README.md"
        first_para = readme_path.read_text(encoding="utf-8").splitlines()[0]
        for token in ("大模型", "聊天历史", "澄清", "拒答", "漏登", "干跑字节", "BigQuery"):
            self.assertIn(token, first_para)


if __name__ == "__main__":
    unittest.main(verbosity=2)
