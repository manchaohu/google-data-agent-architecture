"""Tests for pure-Python dataset v2 benchmarks and static release manifest (WI-02)."""

from __future__ import annotations

from decimal import Decimal
import os
import sys
import unittest

_LABS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_SRC_DIR = os.path.join(_LABS_ROOT, "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from data_agent_labs.benchmarks import (  # noqa: E402
    canonical_sha256,
    compute_all_benchmarks,
    load_catalog_json,
    load_mini_dataform_json,
    load_poison_samples_json,
    load_release_manifest,
    load_seed_json,
    load_stream_events_jsonl,
)


class TestBenchmarksV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bm = compute_all_benchmarks()
        cls.seed = load_seed_json()
        cls.catalog = load_catalog_json()
        cls.manifest = load_release_manifest()

    def test_common_section_12_4_rows(self) -> None:
        self.assertEqual(self.bm["q2_v2_net_s1_minor"], 27000)
        self.assertEqual(self.bm["q3_gross_minor"], 26000)
        self.assertEqual(self.bm["q3_v1_discounted_minor"], 25000)
        self.assertEqual(self.bm["q3_v2_net_s1_minor"], 23000)
        self.assertEqual(self.bm["q3_v2_net_s0_minor"], 25000)

        qoq = self.bm["qoq_s1"]
        self.assertEqual(qoq["delta_minor"], -4000)
        self.assertEqual(qoq["qoq_pct"], "-14.81%")

        prods = qoq["products"]
        self.assertEqual(prods["A"]["q2_net_minor"], 9000)
        self.assertEqual(prods["A"]["q3_net_minor"], 8000)
        self.assertEqual(prods["A"]["delta_minor"], -1000)
        self.assertEqual(prods["B"]["q2_net_minor"], 18000)
        self.assertEqual(prods["B"]["q3_net_minor"], 10000)
        self.assertEqual(prods["B"]["delta_minor"], -8000)
        self.assertEqual(prods["C"]["q2_net_minor"], 0)
        self.assertEqual(prods["C"]["q3_net_minor"], 5000)
        self.assertEqual(prods["C"]["delta_minor"], 5000)
        self.assertEqual(prods["C"]["qoq_pct"], "N/A_ZERO_BASE")

    def test_lab01_and_lab02_derivable_values(self) -> None:
        # LAB-01 revision isolation: v2=23000, v1=25000
        self.assertEqual(self.bm["q3_v2_net_s1_minor"], 23000)
        self.assertEqual(self.bm["q3_v1_discounted_minor"], 25000)
        # LAB-02 bare schema naive vs governed
        self.assertEqual(self.bm["q3_bare_schema_naive_minor"], 40000)

    def test_lab03_derivable_values(self) -> None:
        self.assertEqual(self.bm["ch03_minimal"]["naive_minor"], 20000)
        self.assertEqual(self.bm["ch03_minimal"]["correct_minor"], 10000)

        self.assertEqual(self.bm["q3_naive_join_s1_minor"], 35000)
        self.assertEqual(self.bm["q3_v2_net_s1_minor"], 23000)
        self.assertEqual(self.bm["q3_matched_row_count"], 3)

        self.assertEqual(self.bm["q3_product_b_s1_minor"], 10000)
        self.assertEqual(self.bm["q3_gross_minor"], 26000)
        self.assertEqual(self.bm["q3_v1_discounted_minor"], 25000)
        self.assertEqual(self.bm["q3_inclusive_end_0930_minor"], 13000)
        self.assertEqual(self.bm["q3_empty_window"]["matched_row_count"], 0)
        self.assertIsNone(self.bm["q3_empty_window"]["value_minor"])

    def test_lab04_derivable_values(self) -> None:
        self.assertEqual(self.bm["hr_payroll_row_count"], 2)
        self.assertEqual(self.bm["q3_v2_net_s1_minor"], 23000)
        self.assertEqual(self.bm["q3_east_rls_s1_minor"], 18000)

    def test_lab05_derivable_values(self) -> None:
        obs = self.bm["observability"]
        self.assertEqual(obs["script_naive_units"], 65)
        self.assertEqual(obs["script_dedup_a_units"], 35)
        self.assertEqual(obs["script_dedup_b_units"], 35)
        self.assertEqual(obs["retry_scan_total_gb"], 1550)
        self.assertEqual(obs["retry_scan_total_tb"], Decimal("1.55"))
        self.assertGreater(obs["distinct_sessions"], obs["distinct_conversations"])

    def test_lab06_derivable_values(self) -> None:
        late = self.bm["late_data_revision"]
        self.assertEqual(late["r1_s0_v2_minor"], 25000)
        self.assertEqual(late["r2_s1_v2_minor"], 23000)
        self.assertEqual(late["delta_minor"], -2000)

        upg = self.bm["metric_upgrade_revision"]
        self.assertEqual(upg["m1_s1_v1_minor"], 25000)
        self.assertEqual(upg["m2_s1_v2_minor"], 23000)
        self.assertEqual(upg["delta_minor"], -2000)

    def test_dataset_v2_additions_and_static_manifest(self) -> None:
        # Section 5.2 additions exist and match expected structure
        self.assertEqual(self.seed["snapshots"]["S2"]["reconciliation_status"], "FAILED")
        self.assertTrue(
            any("send_email" in r.get("return_note", "") for r in self.seed["refund_events_s1"])
        )
        self.assertTrue(
            any(r["refund_status"] == "PARTIAL_REFUNDED" for r in self.seed["refund_events_s3_drift"])
        )
        self.assertTrue(all("warehouse_id" in o and "is_test_account" in o for o in self.seed["sales_orders"]))
        self.assertEqual(len(load_mini_dataform_json()["actions"]), 5)
        self.assertGreaterEqual(len(load_poison_samples_json()["poison_variants"]), 5)
        stream_events = load_stream_events_jsonl()
        self.assertTrue(any(e["message_type"] == "transport.trailerError" for e in stream_events))

        # Static release manifest hashes match unmodified fixtures and detect tampering
        fin_release = self.manifest["releases"]["finance-ctx-20261108-r2"]
        vq_v2_sql = self.catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"]
        self.assertEqual(
            fin_release["verified_query_sha256"]["vq_net_sales_total_v2"],
            canonical_sha256({"sql_template": vq_v2_sql}),
        )
        self.assertNotEqual(
            fin_release["verified_query_sha256"]["vq_net_sales_total_v2"],
            canonical_sha256({"sql_template": vq_v2_sql + " "}),
        )
        self.assertEqual(self.manifest["snapshots"]["S0"], self.bm["snapshot_s0_sha256"])
        self.assertEqual(self.manifest["snapshots"]["S1"], self.bm["snapshot_s1_sha256"])
        self.assertEqual(self.manifest["snapshots"]["S2"], self.bm["snapshot_s2_sha256"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
