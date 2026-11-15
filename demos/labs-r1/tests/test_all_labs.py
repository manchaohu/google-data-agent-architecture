#!/usr/bin/env python3
"""
Automated Regression Test Suite for 《Google Data Agent 架构解析》 Companion Labs (R1 v0.1).
Compatible with both `python3 -m unittest discover -s tests -v` (zero external dependencies)
and `pytest -v` (when pytest is installed).

Covers 28 deterministic test cases across:
- Shared Seed Data & Hand-Calculated Benchmarks
- LAB-01: Task State & Crash Recovery (Baseline, WAL + jobs.get Recovery, Idempotent Duplicate Recovery)
- LAB-02: Catalog Knowledge & Dynamic Context (Bare Schema, Minimal Context, Budget/Permission/Join/10-Resource Limits)
- LAB-03: Metric Semantics & Verified Queries (Ch03 1:N Fan-out, Q3 Pre-Aggregated CTE, Version/SHA256/Scope Gates)
- LAB-04: Execution Authorization & Resource Boundary (Confused Deputy Baseline, Finance vs EAST RLS, Layer 1 & Layer 2 Blocks)
- LAB-05: Verifiable Evidence & Runtime Observability (SCRIPT Deduplication, Full Trace Evidence Pack, Simulated Budget Abort)
- LAB-06: Late-Arriving Data & Result Revision (In-place Overwrite Defect, DA-009 S0->S1 vs DA-008 v1->v2, 5-Tuple Idempotency & Replay)
- DEMO-01: End-to-End Business Question to Verifiable Delivery (Normal, Interrupted Recovery, Unauthorized Rejection via Thin Service)
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest

_EXP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for _p in (
    _EXP_ROOT,
    os.path.join(_EXP_ROOT, "src"),
    os.path.join(_EXP_ROOT, "vendor"),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.seed_data import compute_hand_calculated_benchmarks  # noqa: E402
from labs.lab01_task_recovery.run_lab01 import run_lab01  # noqa: E402
from labs.lab02_catalog_context.run_lab02 import run_lab02  # noqa: E402
from labs.lab03_metrics_verified_queries.run_lab03 import run_lab03  # noqa: E402
from labs.lab04_authz_boundary.run_lab04 import run_lab04  # noqa: E402
from labs.lab05_evidence_observability.run_lab05 import run_lab05  # noqa: E402
from labs.lab06_late_data_revision.run_lab06 import run_lab06  # noqa: E402
from labs.demo01_end_to_end.run_demo01 import run_demo01  # noqa: E402


class TestSeedBenchmarks(unittest.TestCase):
    def test_hand_calculated_benchmarks_ladder(self) -> None:
        bm = compute_hand_calculated_benchmarks()
        self.assertEqual(bm["q2_v2_net_s1_minor"], 27000)
        self.assertEqual(bm["q3_gross_minor"], 26000)
        self.assertEqual(bm["q3_v1_discounted_minor"], 25000)
        self.assertEqual(bm["q3_v2_net_s1_minor"], 23000)
        self.assertEqual(bm["q3_naive_join_s1_minor"], 35000)
        self.assertEqual(bm["qoq_delta_s1_minor"], -4000)
        self.assertEqual(bm["product_breakdown_s1"]["A"]["delta_minor"], -1000)
        self.assertEqual(bm["product_breakdown_s1"]["B"]["delta_minor"], -8000)
        self.assertEqual(bm["product_breakdown_s1"]["C"]["delta_minor"], 5000)
        self.assertEqual(bm["product_breakdown_s1"]["C"]["qoq_pct"], "N/A_ZERO_BASE")


class TestLab01TaskRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_lab01_")
        cls.report = run_lab01(cls.tmp_dir)

    def test_01_baseline_naive_retry_duplicates_tool_and_publication(self) -> None:
        b = self.report["baseline_naive_retry"]
        self.assertEqual(b["physical_tool_calls"], 2)
        self.assertEqual(b["publication_count"], 2)

    def test_02_governed_crash_and_recovery_reconciles_once(self) -> None:
        mid = self.report["crash_interruption_observation"]
        rec = self.report["governed_recovery_first"]
        self.assertEqual(mid["subprocess_exit_code"], 42)
        self.assertEqual(mid["lifecycle_stage_after_crash"], "TRANSPORT_INTERRUPTED")
        self.assertEqual(mid["physical_tool_calls_after_crash"], 1)
        self.assertEqual(mid["publication_count_after_crash"], 0)

        self.assertEqual(rec["physical_tool_calls"], 1)
        self.assertEqual(rec["publication_count"], 1)
        self.assertTrue(rec["created_new_publication"])
        self.assertEqual(rec["delivered_value_minor"], 23000)

    def test_03_boundary_duplicate_recovery_is_idempotent(self) -> None:
        dup = self.report["boundary_duplicate_recovery_second"]
        self.assertEqual(dup["physical_tool_calls"], 1)
        self.assertEqual(dup["publication_count"], 1)
        self.assertFalse(dup["created_new_publication"])


class TestLab02CatalogContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_lab02_")
        cls.report = run_lab02(cls.tmp_dir)

    def test_01_baseline_bare_schema_inflates_result(self) -> None:
        b = self.report["baseline_bare_schema"]
        self.assertFalse(b["has_metric_definition"])
        self.assertEqual(b["delivered_value_minor"], 40000)

    def test_02_governed_minimal_context_binds_release_and_join_rule(self) -> None:
        g = self.report["governed_minimal_context"]
        self.assertEqual(g["status"], "READY_GOVERNED_CONTEXT")
        self.assertEqual(g["context_version"], "finance-ctx-20261108-r2")
        self.assertEqual(g["delivered_value_minor"], 23000)

    def test_03_boundary_budget_permission_join_and_resource_limits(self) -> None:
        bs = self.report["boundary_scenarios"]
        self.assertEqual(bs["budget_insufficient_truncation"]["status"], "STOPPED_BUDGET_TRUNCATED")
        self.assertEqual(bs["permission_pruned_refunds"]["status"], "STOPPED_PERMISSION_PRUNED")
        self.assertEqual(bs["missing_required_join_link"]["status"], "STOPPED_MISSING_JOIN_CONTRACT")
        self.assertEqual(bs["exceeded_10_resources_limit"]["status"], "REJECTED_LOOKUP_LIMIT")


class TestLab03MetricsVerifiedQueries(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_lab03_")
        cls.report = run_lab03(cls.tmp_dir)

    def test_01_baseline_direct_join_fanout_inflation(self) -> None:
        ch03 = self.report["ch03_minimal_fanout_comparison"]
        self.assertEqual(ch03["direct_left_join_minor"], 20000)
        self.assertEqual(ch03["pre_aggregated_cte_minor"], 10000)

        q3 = self.report["q3_net_sales_comparison"]
        self.assertEqual(q3["direct_left_join_inflated_minor"], 35000)

    def test_02_governed_pre_aggregated_verified_query_matches_hand_calc(self) -> None:
        q3 = self.report["q3_net_sales_comparison"]
        self.assertEqual(q3["verified_query_pre_aggregated_minor"], 23000)
        self.assertEqual(q3["hand_calculated_v2_net_minor"], 23000)
        self.assertEqual(q3["matched_row_count"], 3)

    def test_03_boundary_version_mismatch_half_updated_and_scope_adaptation(self) -> None:
        gates = self.report["boundary_and_version_gates"]
        self.assertEqual(gates["version_mismatch_v1_on_v2"]["decision"], "STOP_VERSION_MISMATCH")
        self.assertEqual(
            gates["half_updated_sha256_tamper_da008"]["decision"],
            "STOP_HASH_MISMATCH_HALF_UPDATED",
        )
        t04 = gates["out_of_scope_product_b_filter_t04"]
        self.assertEqual(
            t04["gate_result"]["decision"],
            "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION",
        )
        self.assertEqual(t04["adapted_product_b_net_minor"], 10000)


class TestLab04AuthzBoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_lab04_")
        cls.report = run_lab04(cls.tmp_dir)

    def test_01_baseline_confused_deputy_leaks_payroll(self) -> None:
        b = self.report["baseline_confused_deputy_leak"]
        self.assertEqual(b["leaked_row_count"], 2)

    def test_02_governed_authorized_and_rls_scoped_queries(self) -> None:
        g = self.report["governed_authorized_runs"]
        self.assertEqual(g["finance_analyst_full_scope"]["delivered_value_minor"], 23000)
        self.assertEqual(g["east_manager_rls_scoped"]["delivered_value_minor"], 18000)

    def test_03_boundary_unauthorized_table_write_and_act_as_rejected(self) -> None:
        rej = self.report["rejected_boundary_scenarios"]
        self.assertEqual(rej["sec_gate_01_unauthorized_table"]["violation_layer"], "LAYER1_TABLE_ACL_GATE")
        self.assertFalse(rej["sec_gate_01_unauthorized_table"]["retry_allowed"])
        self.assertEqual(rej["layer1_ast_write_rejection"]["violation_layer"], "LAYER1_AST_READONLY_GATE")
        self.assertEqual(
            rej["layer2_physical_engine_readonly_rejection"]["violation_layer"],
            "LAYER2_PHYSICAL_READONLY_ENGINE",
        )
        self.assertEqual(rej["sec_gate_02_cross_env_act_as_rejection"]["violation_layer"], "LAYER1_IAM_ACT_AS_GATE")


class TestLab05EvidenceObservability(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_lab05_")
        cls.report = run_lab05(cls.tmp_dir)

    def test_01_baseline_script_double_counting_eliminated(self) -> None:
        gaps = self.report["baseline_observability_gaps"]
        self.assertEqual(gaps["naive_script_bytes_sum"], 6_500_000)
        self.assertEqual(gaps["deduplicated_script_bytes_sum"], 3_500_000)
        self.assertEqual(gaps["double_counted_bytes_eliminated"], 3_000_000)

    def test_02_governed_evidence_pack_and_metrics_separation(self) -> None:
        pack = self.report["governed_evidence_pack"]
        self.assertEqual(pack["lifecycle_stage"], "COMPLETED")
        self.assertEqual(pack["release_status"], "FORMAL_RELEASED")
        self.assertEqual(pack["verification"]["delivered_value_minor"], 23000)
        self.assertIn("measured_wall_time_ms", pack["metrics_separation"])
        self.assertIn("simulated_cost_usd", pack["metrics_separation"])

    def test_03_boundary_simulated_budget_abort(self) -> None:
        ab = self.report["budget_abort_scenario"]
        self.assertEqual(ab["lifecycle_stage"], "ABORTED_BUDGET")
        self.assertEqual(ab["release_status"], "UNRELEASED")
        self.assertIn("SIM_BYTES_BUDGET_EXCEEDED", ab["aborted_reason"])
        self.assertEqual(len(ab["steps"]), 1)


class TestLab06LateDataRevision(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_lab06_")
        cls.report = run_lab06(cls.tmp_dir)

    def test_01_track_a_late_data_s0_to_s1_revision_and_replay(self) -> None:
        ta = self.report["track_a_da009_late_data_revision"]
        self.assertEqual(ta["s0_preliminary_gate"]["readiness_state"], "INCOMPLETE")
        self.assertEqual(ta["r1_preliminary_record"]["delivered_value_minor"], 25000)
        self.assertEqual(ta["r2_revised_formal_record"]["delivered_value_minor"], 23000)
        self.assertEqual(ta["r2_revised_formal_record"]["delta_from_parent_minor"], -2000)
        self.assertEqual(ta["r2_revised_formal_record"]["revision_reason_code"], "LATE_REFUND_INGESTION")
        self.assertEqual(ta["r1_replayed_value_minor"], 25000)
        self.assertTrue(ta["r1_sha256_preserved"])

    def test_02_track_b_metric_upgrade_v1_to_v2_distinguished(self) -> None:
        tb = self.report["track_b_da008_metric_definition_upgrade"]
        self.assertEqual(tb["m1_original_v1_record"]["delivered_value_minor"], 25000)
        self.assertEqual(tb["m2_restated_v2_record"]["delivered_value_minor"], 23000)
        self.assertEqual(tb["m2_restated_v2_record"]["delta_from_parent_minor"], -2000)
        self.assertEqual(tb["m2_restated_v2_record"]["revision_reason_code"], "METRIC_DEFINITION_UPGRADE")

    def test_03_boundary_duplicate_event_idempotency_and_spoofed_evidence(self) -> None:
        ta = self.report["track_a_da009_late_data_revision"]
        self.assertTrue(ta["duplicate_s1_event_short_circuited"])
        self.assertEqual(ta["total_versions_count"], 2)

        rb = self.report["readiness_boundary_checks"]
        self.assertEqual(rb["spoofed_s0_evidence_on_s1_snapshot"]["readiness_state"], "EVIDENCE_MISMATCH")
        self.assertEqual(rb["missing_readiness_evidence_unknown"]["readiness_state"], "UNKNOWN")


class TestDemo01EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.mkdtemp(prefix="test_demo01_")
        cls.report = run_demo01(cls.tmp_dir)

    def test_01_normal_end_to_end_path(self) -> None:
        pa = self.report["path_a_normal_delivery"]
        self.assertEqual(pa["status_query"]["lifecycle_stage"], "COMPLETED")
        self.assertEqual(pa["delivery"]["result"]["q2_total_net_minor"], 27000)
        self.assertEqual(pa["delivery"]["result"]["q3_total_net_minor"], 23000)
        self.assertEqual(pa["delivery"]["result"]["total_delta_minor"], -4000)

    def test_02_failure_recovery_path_by_run_id(self) -> None:
        pb = self.report["path_b_failure_recovery_delivery"]
        self.assertEqual(pb["status_after_interrupt"]["lifecycle_stage"], "TRANSPORT_INTERRUPTED")
        self.assertEqual(pb["status_after_recovery"]["lifecycle_stage"], "COMPLETED")
        self.assertTrue(pb["delivery"]["evidence_pack"]["reconciled_from_recovery"])
        self.assertEqual(pb["delivery"]["evidence_pack"]["physical_tool_calls"], 1)

    def test_03_unauthorized_rejection_path(self) -> None:
        pc = self.report["path_c_unauthorized_rejection"]
        self.assertEqual(pc["status_query"]["lifecycle_stage"], "REJECTED_POLICY")
        self.assertIsNone(pc["delivery"]["result"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
