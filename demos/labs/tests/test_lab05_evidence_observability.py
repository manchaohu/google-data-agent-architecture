"""Tests for LAB-05 runtime observability, SCRIPT deduplication, and dynamic byte budgets (WI-14)."""

from __future__ import annotations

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
    assert_report_passed,
    run_lab_across_available_engines,
)
from data_agent_labs.contracts import ReleaseLineageStatus, TaskContract, TaskLifecycleStage  # noqa: E402
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.observability import (  # noqa: E402
    ObservableExecutionRunner,
    estimate_query_scanned_bytes,
)
from labs.lab05_evidence_observability.run_lab05 import Lab05EvidenceObservability  # noqa: E402


class TestLab05EvidenceObservability(unittest.TestCase):
    def test_01_section_12_4_key_assertions_across_available_engines(self) -> None:
        runs = run_lab_across_available_engines(Lab05EvidenceObservability)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                base = rep["baseline"]
                mech = rep["mechanism"]
                bnd = rep["boundaries"]

                # Baseline unlinked turn lacks job_id
                self.assertIsNone(base["unlinked_turn_stub"]["decision"]["job_id"])
                self.assertFalse(base["unlinked_turn_stub"]["decision"]["traceable_to_warehouse_job"])

                # LAB_PLAN 12.4: SCRIPT naive 65 vs Mode A 35 vs Mode B 35
                jobs = mech["script_dedup_comparison"]
                assert_counterfactual_divergence(
                    self,
                    governed_value=jobs["rollup_mode_a_top_level"]["units"],
                    counterfactual_value=jobs["naive_all_rows"]["units"],
                    expected_governed=35,
                    expected_counterfactual=65,
                    msg=f"{mode}: SCRIPT Rollup A vs naive sum",
                )
                self.assertEqual(jobs["rollup_mode_b_leaf_statements"]["units"], 35)

                # LAB_PLAN 12.4: 3 retries = 800 + 600 + 150 GB = 1.55 TB [SIMULATED]
                retry_std = mech["retry_scan_vs_tokens_3_retries"]
                self.assertEqual(retry_std["scan_gb_series"], [800, 600, 150])
                self.assertEqual(retry_std["total_scan_gb_simulated"]["value"], 1550)
                self.assertEqual(retry_std["total_scan_gb_simulated"]["marker"], "[SIMULATED]")
                self.assertEqual(retry_std["total_scan_tb_simulated"]["value"], "1.55")

                # Evidence pack lineage and metrics separation
                pack = mech["governed_evidence_pack"]
                self.assertEqual(pack["lifecycle_stage"], TaskLifecycleStage.COMPLETED.value)
                self.assertEqual(pack["release_status"], ReleaseLineageStatus.FORMAL_RELEASED.value)
                self.assertEqual(pack["verification"]["delivered_value_minor"], 23000)
                self.assertIsInstance(pack["metrics_separation"]["measured_wall_time_ms"], float)
                self.assertEqual(
                    pack["metrics_separation"]["cumulative_scanned_bytes_simulated"]["marker"],
                    "[SIMULATED]",
                )

                # Boundaries: budget abort & telemetry != billing
                self.assertEqual(
                    bnd["budget_abort_scenario"]["lifecycle_stage"],
                    TaskLifecycleStage.ABORTED_BUDGET.value,
                )
                self.assertEqual(
                    bnd["budget_abort_scenario"]["release_status"],
                    ReleaseLineageStatus.UNRELEASED.value,
                )
                self.assertFalse(bnd["telemetry_vs_billing_boundary"]["telemetry_equals_invoice"])

    def test_02_counterfactual_budget_disable_and_dynamic_row_width_estimation(self) -> None:
        # 1. Byte estimation must scale with actual database row counts (not hardcoded constants)
        sql = "SELECT SUM(s.discounted_minor) AS value_minor FROM sales_orders AS s WHERE s.status = 'paid'"
        with build_warehouse_db(":memory:", snapshot_id="S1", engine="compat") as conn:
            est_before = estimate_query_scanned_bytes(conn, sql)
            conn.execute(
                "INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    "L99_EXTRA",
                    "ORD-EXTRA",
                    "2026-08-01",
                    "2026Q3",
                    "A",
                    "EAST",
                    "WH_EAST_01",
                    False,
                    "paid",
                    1000,
                    0,
                    1000,
                    "138****0000",
                    "extra row to verify dynamic estimation",
                ),
            )
            est_after = estimate_query_scanned_bytes(conn, sql)
            self.assertGreater(est_after["scanned_rows"], est_before["scanned_rows"])
            self.assertGreater(est_after["estimated_bytes"], est_before["estimated_bytes"])

            # 2. Disabling enforce_budget=False lets wide scan execute instead of aborting
            runner = ObservableExecutionRunner(conn)
            contract = TaskContract(
                task_id="T_CF_BUDGET",
                question="Counterfactual budget check",
                sim_budget_bytes=1000,
            )
            steps = [{"step_id": "step_wide", "sql": sql, "force_wide_schema": True}]
            governed = runner.execute_with_evidence(
                contract, "att_gov", steps, enforce_budget=True
            )
            bypassed = runner.execute_with_evidence(
                contract, "att_cf", steps, enforce_budget=False
            )
            assert_counterfactual_divergence(
                self,
                governed_value=governed["lifecycle_stage"],
                counterfactual_value=bypassed["lifecycle_stage"],
                expected_governed=TaskLifecycleStage.ABORTED_BUDGET.value,
                expected_counterfactual=TaskLifecycleStage.COMPLETED.value,
                msg="Disabling byte budget guard removes ABORTED_BUDGET protection",
            )

    def test_03_cli_exercises_match_readme_expectations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Exercise 1: --retries 2 -> 800 + 600 = 1400 GB = 1.40 TB
            rep_r2 = Lab05EvidenceObservability().run(
                output_dir=tmp, engine="compat", argv=["--retries", "2"]
            )
            assert_report_passed(self, rep_r2)
            r2_summary = rep_r2["mechanism"]["interactive_cli_run"]["retry_scan_summary"]
            self.assertEqual(r2_summary["total_scan_gb_simulated"]["value"], 1400)
            self.assertEqual(r2_summary["total_scan_tb_simulated"]["value"], "1.40")

            # Exercise 2: --byte-budget 4000 -> step 1 runs, step 2 aborts -> ABORTED_BUDGET / UNRELEASED
            rep_b4k = Lab05EvidenceObservability().run(
                output_dir=tmp, engine="compat", argv=["--byte-budget", "4000"]
            )
            assert_report_passed(self, rep_b4k)
            cli_b4k = rep_b4k["mechanism"]["interactive_cli_run"]["budget_pack"]
            self.assertEqual(cli_b4k["lifecycle_stage"], TaskLifecycleStage.ABORTED_BUDGET.value)
            self.assertEqual(cli_b4k["release_status"], ReleaseLineageStatus.UNRELEASED.value)
            self.assertEqual(len(cli_b4k["steps"]), 1)

            # Exercise 3: --byte-budget 10000 -> passes -> COMPLETED / FORMAL_RELEASED
            rep_b10k = Lab05EvidenceObservability().run(
                output_dir=tmp, engine="compat", argv=["--byte-budget", "10000"]
            )
            assert_report_passed(self, rep_b10k)
            cli_b10k = rep_b10k["mechanism"]["interactive_cli_run"]["budget_pack"]
            self.assertEqual(cli_b10k["lifecycle_stage"], TaskLifecycleStage.COMPLETED.value)
            self.assertEqual(cli_b10k["release_status"], ReleaseLineageStatus.FORMAL_RELEASED.value)
            self.assertEqual(len(cli_b10k["steps"]), 2)

    def test_04_baseline_runs_real_sql_and_invoice_derived_not_hardcoded_b4(self) -> None:
        """Pre-fix failing test for B-4: LAB-05 baseline executes real SQL & derives billing mismatch."""
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab05EvidenceObservability().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            unlinked = rep["baseline"]["unlinked_sql_execution"]
            self.assertEqual(unlinked["delivered_value_minor"], 23000)
            self.assertEqual(unlinked["telemetry_rows_matched_in_jobs"], 0)
            tvb = rep["boundaries"]["telemetry_vs_billing_boundary"]
            self.assertIn("simulated_invoice_billable_bytes", tvb)
            self.assertGreaterEqual(tvb["simulated_invoice_billable_bytes"]["value"], 10 * 1024 * 1024)
            self.assertFalse(tvb["telemetry_equals_invoice"])

    def test_05_r5_jobs_table_task_id_correlation_mechanism_vs_baseline(self) -> None:
        """Pre-fix failing test for R-5: runner writes JOBS rows by task_id; baseline & mechanism run same SQL."""
        from data_agent_labs.observability import query_jobs_by_task_id

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab05EvidenceObservability().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            corr = rep["mechanism"]["jobs_table_correlation"]
            pack = rep["mechanism"]["governed_evidence_pack"]
            self.assertEqual(corr["task_id"], pack["task_id"])
            self.assertEqual(corr["job_count"], len(pack["steps"]))
            self.assertEqual(
                corr["total_scanned_bytes_simulated"],
                pack["metrics_separation"]["cumulative_scanned_bytes_simulated"]["value"],
            )
            self.assertEqual(rep["baseline"]["unlinked_sql_execution"]["telemetry_rows_matched_in_jobs"], 0)
            src = (_LABS_ROOT / "labs" / "lab05_evidence_observability" / "run_lab05.py").read_text(
                encoding="utf-8"
            )
            self.assertNotIn("%UNLINKED%", src)

    def test_06_c2_c4_baseline_unlinked_runtime_exec_row_and_dynamic_summary(self) -> None:
        """Pre-fix failing test for C-2 & C-4: baseline writes unlinked runtime_exec row (>=1) & dynamic boundary summary."""
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab05EvidenceObservability().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            unlinked = rep["baseline"]["unlinked_sql_execution"]
            self.assertGreaterEqual(unlinked["runtime_exec_total_rows"], 1)
            self.assertEqual(unlinked["telemetry_rows_matched_in_jobs"], 0)
        src = (_LABS_ROOT / "labs" / "lab05_evidence_observability" / "run_lab05.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("宽表越界步在执行前中止并置为 UNRELEASED", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
