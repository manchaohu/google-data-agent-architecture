"""Tests for LAB-06 five-state readiness, trigger-protected ledger, and dual evolution (WI-15)."""

from __future__ import annotations

import copy
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import (  # noqa: E402
    assert_counterfactual_divergence,
    assert_counterfactual_gate_bypass,
    assert_report_passed,
    run_lab_across_available_engines,
)
from data_agent_labs.benchmarks import load_catalog_json, load_seed_json  # noqa: E402
from data_agent_labs.contracts import ReadinessState, ReleaseLineageStatus, TaskContract  # noqa: E402
from data_agent_labs.lab_base import ManagedSQLiteConnection  # noqa: E402
from data_agent_labs.revision_ledger import (  # noqa: E402
    AppendOnlyRevisionLedger,
    FiveStateDataReadinessGate,
    replay_release_from_ledger,
)
from labs.lab06_late_data_revision.run_lab06 import Lab06LateDataRevision  # noqa: E402


class TestLab06LateDataRevision(unittest.TestCase):
    def test_01_section_12_4_key_assertions_across_available_engines(self) -> None:
        runs = run_lab_across_available_engines(Lab06LateDataRevision)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                base = rep["baseline"]
                mech = rep["mechanism"]
                bnd = rep["boundaries"]

                # LAB_PLAN 12.4: Baseline inplace overwrite loses r1 (returns 23000) vs ledger replay 25000
                track_a = mech["track_a_da009_late_data"]
                assert_counterfactual_divergence(
                    self,
                    governed_value=track_a["r1_replay"]["replayed_value_minor"],
                    counterfactual_value=base["replayed_r1_after_inplace_update_minor"],
                    expected_governed=25000,
                    expected_counterfactual=23000,
                    msg=f"{mode}: ledger replay preserves 25000 while inplace UPDATE corrupts r1 to 23000",
                )
                self.assertTrue(track_a["r1_replay"]["record_sha256_matches_ledger"])
                self.assertTrue(track_a["r1_replay"]["result_digest_matches_ledger"])

                # Track A (DA-009): r1=25000 PRELIMINARY, r2=23000, delta=-2000, LATE_REFUND_INGESTION
                self.assertEqual(track_a["r1_record"]["delivered_value_minor"], 25000)
                self.assertEqual(
                    track_a["r1_record"]["release_lineage_status"],
                    ReleaseLineageStatus.PRELIMINARY_RELEASED.value,
                )
                self.assertEqual(track_a["r2_record"]["delivered_value_minor"], 23000)
                self.assertEqual(track_a["r2_record"]["delta_from_parent_minor"], -2000)
                self.assertEqual(track_a["r2_record"]["revision_reason_code"], "LATE_REFUND_INGESTION")
                self.assertEqual(track_a["total_versions_count"], 2)

                # Track B (DA-008): m1=25000, m2=23000, delta=-2000, METRIC_DEFINITION_UPGRADE
                track_b = mech["track_b_da008_metric_upgrade"]
                self.assertEqual(track_b["m1_record"]["delivered_value_minor"], 25000)
                self.assertEqual(track_b["m2_record"]["delivered_value_minor"], 23000)
                self.assertEqual(track_b["m2_record"]["delta_from_parent_minor"], -2000)
                self.assertEqual(track_b["m2_record"]["revision_reason_code"], "METRIC_DEFINITION_UPGRADE")

                # Five readiness states (S0/S1/S2/UNKNOWN/EVIDENCE_MISMATCH)
                states = mech["five_readiness_states"]
                self.assertEqual(states["S0_INCOMPLETE"]["readiness_state"], "INCOMPLETE")
                self.assertEqual(states["S1_READY"]["readiness_state"], "READY")
                self.assertEqual(states["S2_REVIEW_REQUIRED"]["readiness_state"], "REVIEW_REQUIRED")
                self.assertEqual(states["STRIPPED_UNKNOWN"]["readiness_state"], "UNKNOWN")
                self.assertEqual(
                    states["SPOOFED_EVIDENCE_MISMATCH"]["readiness_state"], "EVIDENCE_MISMATCH"
                )

                # Triggers block UPDATE and DELETE
                self.assertTrue(mech["append_only_trigger_guards"]["update_blocked"]["blocked"])
                self.assertTrue(mech["append_only_trigger_guards"]["delete_blocked"]["blocked"])

                # MIXED_CAUSE (D-6): (v1,S0)->(v2,S1) 4 grid points & both orders
                mix = mech["mixed_cause_decomposition"]["decomposition"]
                self.assertEqual(mix["reason_code"], "MIXED_CAUSE")
                self.assertEqual(mix["total_delta_minor"], -2000)
                self.assertEqual(mix["order_1_definition_first"]["definition_delta_minor"], 0)
                self.assertEqual(mix["order_1_definition_first"]["snapshot_delta_minor"], -2000)
                self.assertEqual(mix["order_2_snapshot_first"]["snapshot_delta_minor"], 0)
                self.assertEqual(mix["order_2_snapshot_first"]["definition_delta_minor"], -2000)
                self.assertTrue(mix["order_dependent_attribution"])

                # Boundary: expired snapshot returns NON_RECOMPUTABLE_SNAPSHOT_EXPIRED
                self.assertEqual(
                    bnd["expired_snapshot_replay"]["replay_status"],
                    "NON_RECOMPUTABLE_SNAPSHOT_EXPIRED",
                )
                self.assertEqual(bnd["expired_snapshot_replay"]["archived_value_minor"], 25000)

    def test_02_counterfactual_lineage_resolution_and_trigger_protection(self) -> None:
        seed = load_seed_json()
        catalog = load_catalog_json()
        s0_meta = seed["snapshots"]["S0"]

        # 1. Counterfactual metric lineage: net_sales_v2 depends on sales_refunds -> S0 INCOMPLETE;
        # changing catalog lineage to drop sales_refunds makes S0 READY (proves no net_sales_v2 hardcode)
        contract_v2 = TaskContract(
            task_id="T_CF_LINEAGE",
            question="Lineage check",
            metric_id="net_sales_v2",
            definition_version="v2",
            delivery_tier="FORMAL_REPORTING",
        )
        cat_no_refund_dep = copy.deepcopy(catalog)
        cat_no_refund_dep["context_sets"]["finance-cs"]["required_tables"] = ["sales_orders"]

        gov_gate = FiveStateDataReadinessGate.evaluate(contract_v2, "S0", s0_meta, catalog_data=catalog)
        cf_gate = FiveStateDataReadinessGate.evaluate(
            contract_v2, "S0", s0_meta, catalog_data=cat_no_refund_dep
        )
        self.assertEqual(gov_gate["readiness_state"], ReadinessState.INCOMPLETE.value)
        self.assertEqual(cf_gate["readiness_state"], ReadinessState.READY.value)

        # 2. Counterfactual trigger guard: with triggers active, UPDATE fails and SHA-256 holds;
        # dropping triggers lets raw SQLite UPDATE corrupt value and fails verify_record_integrity()
        with tempfile.TemporaryDirectory() as tmp:
            ledger = AppendOnlyRevisionLedger(Path(tmp) / "ledger.sqlite")
            ledger.append_release(
                release_record_id="r1",
                task_id="T1",
                attempt_id="att_1",
                report_period="[2026-07-01, 2026-10-01)",
                analysis_basis="PRELIMINARY_VIEW",
                semantic_release_id="finance-ctx-20261108-r2",
                definition_version="v2",
                metric_id="net_sales_v2",
                snapshot_id="S0",
                snapshot_sha256="sha_s0",
                as_of_timestamp="2026-10-02T08:00:00Z",
                readiness_evidence_id="ev_s0",
                verification_status="PASSED_PRELIMINARY",
                release_lineage_status=ReleaseLineageStatus.PRELIMINARY_RELEASED.value,
                delivered_value_minor=25000,
                result_digest="dig_s0",
                revision_reason_code="INITIAL_PRELIMINARY_S0",
                diff_evidence_ref="ref",
            )
            upd_gov = ledger.attempt_forbidden_update("r1", 23000)

            with ManagedSQLiteConnection(ledger.db_path) as raw_conn:
                raw_conn.execute("DROP TRIGGER prevent_revision_ledger_update")
            upd_cf = ledger.attempt_forbidden_update("r1", 23000)
            assert_counterfactual_gate_bypass(
                self,
                governed_blocked=upd_gov["blocked"],
                counterfactual_blocked=upd_cf["blocked"],
                msg="Dropping SQLite trigger allows UPDATE tampering on ledger",
            )
            self.assertFalse(ledger.verify_record_integrity("r1")["sha256_matches"])

    def test_03_cli_exercises_match_readme_expectations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Exercise 1: --snapshot S0 / S1 / S2
            for snap, exp_state in (
                ("S0", "INCOMPLETE"),
                ("S1", "READY"),
                ("S2", "REVIEW_REQUIRED"),
            ):
                rep = Lab06LateDataRevision().run(
                    output_dir=tmp, engine="compat", argv=["--snapshot", snap]
                )
                assert_report_passed(self, rep)
                self.assertEqual(
                    rep["mechanism"]["interactive_cli_run"]["gate_result"]["readiness_state"],
                    exp_state,
                )

            # Exercise 2: --strip-evidence -> UNKNOWN
            rep_strip = Lab06LateDataRevision().run(
                output_dir=tmp, engine="compat", argv=["--snapshot", "S1", "--strip-evidence"]
            )
            assert_report_passed(self, rep_strip)
            self.assertEqual(
                rep_strip["mechanism"]["interactive_cli_run"]["gate_result"]["readiness_state"],
                "UNKNOWN",
            )

            # Exercise 3: --replay-event 5 -> still exactly 2 versions
            rep_rep5 = Lab06LateDataRevision().run(
                output_dir=tmp, engine="compat", argv=["--replay-event", "5"]
            )
            assert_report_passed(self, rep_rep5)
            track_a = rep_rep5["mechanism"]["track_a_da009_late_data"]
            self.assertEqual(track_a["s1_deliveries_attempted"], 5)
            self.assertEqual(track_a["created_flags"], [True, False, False, False, False])
            self.assertEqual(track_a["total_versions_count"], 2)

    def test_04_mixed_cause_v1_v2_dual_orders_m4_d6(self) -> None:
        """Pre-fix failing test for M-4 & D-6: MIXED_CAUSE uses (v1,S0)->(v2,S1) and reports both orders."""
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab06LateDataRevision().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            mix = rep["mechanism"]["mixed_cause_decomposition"]["decomposition"]
            self.assertEqual(mix["grid_points"]["v1_s0_minor"], 25000)
            self.assertEqual(mix["grid_points"]["v2_s0_minor"], 25000)
            self.assertEqual(mix["grid_points"]["v1_s1_minor"], 25000)
            self.assertEqual(mix["grid_points"]["v2_s1_minor"], 23000)
            o1 = mix["order_1_definition_first"]
            o2 = mix["order_2_snapshot_first"]
            self.assertEqual((o1["definition_delta_minor"], o1["snapshot_delta_minor"]), (0, -2000))
            self.assertEqual((o2["snapshot_delta_minor"], o2["definition_delta_minor"]), (0, -2000))

    def test_05_r7_r8_no_tautology_no_v0_dynamic_note_and_summary(self) -> None:
        """Pre-fix failing test for R-7 & R-8: remove tautology check, remove v0 view, dynamic note/summary."""
        from data_agent_labs.engine import build_warehouse_db
        from data_agent_labs.revision_ledger import (
            decompose_mixed_cause,
            install_semantic_metric_views,
        )

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab06LateDataRevision().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            assertion_names = {a["name"] for a in rep["assertions"]}
            self.assertNotIn("mechanism_mixed_o1_residual_zero", assertion_names)
            self.assertNotIn("mechanism_mixed_o2_residual_zero", assertion_names)

        # teaching_note must derive its numbers from computed deltas
        custom_mix = decompose_mixed_cause(
            v1_s0_minor=26000, v2_s0_minor=25000, v1_s1_minor=25500, v2_s1_minor=23000
        )
        self.assertIn("-1000", custom_mix["teaching_note"])
        self.assertIn("-500", custom_mix["teaching_note"])
        self.assertIn("-2500", custom_mix["teaching_note"])

        # v_sem_gross_sales_v0 & gross_sales_v0 mapping must be removed from revision_ledger.py
        ledger_src = (_LABS_ROOT / "src" / "data_agent_labs" / "revision_ledger.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("v_sem_gross_sales_v0", ledger_src)
        self.assertNotIn("gross_sales_v0", ledger_src)

        with build_warehouse_db(":memory:", snapshot_id="S1", engine="compat") as conn:
            install_semantic_metric_views(conn)
            views = {
                r["name"]
                for r in conn.execute_dicts(
                    "SELECT name FROM sqlite_master WHERE type = 'view'"
                )
            }
            self.assertNotIn("v_sem_gross_sales_v0", views)

        run_src = (_LABS_ROOT / "labs" / "lab06_late_data_revision" / "run_lab06.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("账本归档值 25000 分", run_src)

    def test_06_c4_dynamic_summary_no_hardcoded_all_5_states(self) -> None:
        """Pre-fix failing test for C-4: LAB-06 mechanism summary derives state count dynamically."""
        run_src = (_LABS_ROOT / "labs" / "lab06_late_data_revision" / "run_lab06.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("覆盖全 5 态", run_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
