"""Tests for LAB-03 metric semantics, Verified Queries, and 5-tuple cache isolation (WI-13)."""

from __future__ import annotations

import json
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
from data_agent_labs.benchmarks import load_catalog_json, load_release_manifest  # noqa: E402
from data_agent_labs.contracts import TaskContract  # noqa: E402
from data_agent_labs.verified_queries import VerifiedQueryGateway  # noqa: E402
from labs.lab03_metrics_verified_queries.run_lab03 import Lab03MetricsVerifiedQueries  # noqa: E402


class TestLab03MetricsVerifiedQueries(unittest.TestCase):
    def test_01_section_12_4_key_assertions_across_available_engines(self) -> None:
        runs = run_lab_across_available_engines(Lab03MetricsVerifiedQueries)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                base = rep["baseline"]
                mech = rep["mechanism"]
                bnd = rep["boundaries"]

                # LAB_PLAN 12.4: Ch03 minimal 20000 vs 10000
                self.assertEqual(base["ch03_minimal_naive_minor"], 20000)
                self.assertEqual(mech["ch03_minimal_preagg_minor"], 10000)

                # LAB_PLAN 12.4: Q3 direct JOIN 35000 vs preagg template 23000, matched_row_count=3
                self.assertEqual(base["q3_direct_join_minor"], 35000)
                self.assertEqual(mech["vq_net_sales_total_v2"]["value_minor"], 23000)
                self.assertEqual(mech["vq_net_sales_total_v2"]["matched_row_count"], 3)

                # Common QoQ assertions: Q2=27000, Q3=23000, delta=-4000 (-14.81%), C=N/A_ZERO_BASE
                qoq = mech["vq_net_sales_qoq_v2"]
                self.assertEqual(qoq["q2_net_minor"], 27000)
                self.assertEqual(qoq["q3_net_minor"], 23000)
                self.assertEqual(qoq["delta_minor"], -4000)
                self.assertEqual(qoq["qoq_pct"], "-14.81%")
                self.assertEqual(qoq["products"]["A"]["q3_net_minor"], 8000)
                self.assertEqual(qoq["products"]["B"]["q3_net_minor"], 10000)
                self.assertEqual(qoq["products"]["C"]["q2_net_minor"], 0)
                self.assertEqual(qoq["products"]["C"]["q3_net_minor"], 5000)
                self.assertEqual(qoq["products"]["C"]["qoq_pct"], "N/A_ZERO_BASE")

                # LAB_PLAN 12.4: T04 product B = 10000; T05 gross = 26000; T08 discounted = 25000; T06 count = 3
                t54 = mech["table_5_4_decisions"]
                self.assertEqual(
                    t54["T04_product_b"]["decision"],
                    "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION",
                )
                self.assertEqual(t54["T04_product_b"]["value_minor"], 10000)
                self.assertEqual(
                    t54["T05_gross_sales"]["rejected_net"]["decision"],
                    "REJECT_TEMPLATE_METRIC_MISMATCH",
                )
                self.assertEqual(t54["T05_gross_sales"]["routed_gross"]["value_minor"], 26000)
                self.assertEqual(
                    t54["T08_discounted_sales"]["rejected_net"]["decision"],
                    "REJECT_TEMPLATE_METRIC_MISMATCH",
                )
                self.assertEqual(
                    t54["T08_discounted_sales"]["routed_discounted"]["value_minor"], 25000
                )
                self.assertEqual(
                    t54["T06_row_count"]["rejected_monetary"]["decision"],
                    "REJECT_TEMPLATE_UNIT_MISMATCH",
                )
                self.assertEqual(t54["T06_row_count"]["matched_row_count"], 3)

                # LAB_PLAN 12.4: Cache Hash(sql, params) hits stale 25000; 5-tuple misses -> 23000
                assert_counterfactual_divergence(
                    self,
                    governed_value=mech["isolated_5tuple_cache"]["v2_entry"]["value_minor"],
                    counterfactual_value=base["naive_2tuple_cache"]["v2_after_upgrade_hit"]["value_minor"],
                    expected_governed=23000,
                    expected_counterfactual=25000,
                    msg=f"{mode}: 2-tuple cache poisons v2 query with v1 25000",
                )
                self.assertFalse(mech["isolated_5tuple_cache"]["v2_entry"]["cache_hit"])
                self.assertTrue(base["naive_2tuple_cache"]["v2_after_upgrade_hit"]["cache_hit"])

                # LAB_PLAN 12.4: 2026-09-30 exclusive end trap -> 13000; empty window -> 0 / None
                self.assertEqual(bnd["exclusive_end_0930_trap"]["value_minor"], 13000)
                self.assertEqual(bnd["empty_window_null_guard"]["matched_row_count"], 0)
                self.assertIsNone(bnd["empty_window_null_guard"]["value_minor"])

                # Mechanism blind spot: signed buggy v2 passes hash gate, only oracle catches 25000 != 23000
                self.assertEqual(
                    bnd["hash_gate_blind_spot_signed_wrong_formula"]["gate_decision"],
                    "REUSE_VERIFIED_TEMPLATE",
                )
                self.assertEqual(
                    bnd["hash_gate_blind_spot_signed_wrong_formula"]["delivered_wrong_minor"],
                    25000,
                )
                self.assertTrue(
                    bnd["hash_gate_blind_spot_signed_wrong_formula"]["caught_by_independent_oracle"]
                )

    def test_02_counterfactual_manifest_tamper_on_disk_and_sql_binding(self) -> None:
        # 1. Modifying 1 char in an external catalog fixture file must be caught against release_manifest.json
        catalog = load_catalog_json()
        tampered_catalog = json.loads(json.dumps(catalog))
        orig_sql = tampered_catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"]
        tampered_catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"] = (
            orig_sql.replace("COALESCE(r.refund_minor, 0)", "COALESCE(r.refund_minor, 1)")
        )

        with tempfile.TemporaryDirectory() as tmp:
            tampered_path = Path(tmp) / "tampered_catalog.json"
            tampered_path.write_text(json.dumps(tampered_catalog), encoding="utf-8")

            gw_clean = VerifiedQueryGateway(catalog, load_release_manifest())
            gw_tampered = VerifiedQueryGateway(
                json.loads(tampered_path.read_text(encoding="utf-8")),
                load_release_manifest(),
            )
            contract = TaskContract(
                task_id="T_DISK_TAMPER",
                question="Check disk tamper",
                start_date="2026-07-01",
                end_date="2026-10-01",
            )
            clean_res = gw_clean.validate_and_compile(contract, "vq_net_sales_total_v2")
            tampered_res = gw_tampered.validate_and_compile(contract, "vq_net_sales_total_v2")
            self.assertEqual(clean_res["decision"], "REUSE_VERIFIED_TEMPLATE")
            self.assertEqual(tampered_res["decision"], "STOP_HASH_MISMATCH_HALF_UPDATED")

            # Also verify run_lab03 detects disk tamper via --catalog-file and fails mechanism check
            rep_tampered = Lab03MetricsVerifiedQueries().run(
                output_dir=tmp,
                engine="compat",
                argv=["--catalog-file", str(tampered_path)],
            )
            self.assertEqual(rep_tampered["status"], "FAIL")
            self.assertFalse(rep_tampered["all_assertions_passed"])
            self.assertEqual(
                rep_tampered["mechanism"]["vq_net_sales_total_v2"]["decision"],
                "STOP_HASH_MISMATCH_HALF_UPDATED",
            )

        # 2. Verify parameter binding (? placeholders, no SQL literal concatenation) and no hardcoded QoQ dates
        contract_b = TaskContract(
            task_id="T_PARAM_CHECK",
            question="Product B net sales",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        t04 = gw_clean.validate_and_compile(
            contract_b,
            "vq_net_sales_total_v2",
            requested_dimension_filter={"product_id": "B'; DROP TABLE sales_orders;--"},
        )
        self.assertEqual(t04["decision"], "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION")
        self.assertIn("s.product_id = ?", t04["compiled_sql"])
        self.assertNotIn("DROP TABLE", t04["compiled_sql"])

        # Missing QoQ parameters must fail instead of falling back to hardcoded dates;
        # supplying explicit contract_params succeeds (real counterfactual without literal False)
        missing_qoq = gw_clean.validate_and_compile(contract_b, "vq_net_sales_qoq_v2")
        explicit_qoq = gw_clean.validate_and_compile(
            contract_b,
            "vq_net_sales_qoq_v2",
            contract_params={
                "base_start": "2026-04-01",
                "split_date": "2026-07-01",
                "curr_end": "2026-10-01",
            },
        )
        assert_counterfactual_gate_bypass(
            self,
            governed_blocked=(missing_qoq["decision"] == "STOP_MISSING_CONTRACT_PARAM"),
            counterfactual_blocked=(explicit_qoq["decision"] != "REUSE_VERIFIED_TEMPLATE"),
            msg="QoQ template must require explicit contract dates instead of hardcoding",
        )

    def test_03_cli_exercises_match_readme_expectations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Exercise 1: --tamper-char
            rep_tamper = Lab03MetricsVerifiedQueries().run(
                output_dir=tmp, engine="compat", argv=["--tamper-char"]
            )
            assert_report_passed(self, rep_tamper)
            self.assertEqual(
                rep_tamper["mechanism"]["interactive_cli_run"]["gate_and_exec"]["decision"],
                "STOP_HASH_MISMATCH_HALF_UPDATED",
            )
            self.assertFalse(
                rep_tamper["mechanism"]["interactive_cli_run"]["gate_and_exec"]["executed_sql"]
            )

            # Exercise 2: --end-date 2026-09-30 -> 13000, count=2, warning=True
            rep_0930 = Lab03MetricsVerifiedQueries().run(
                output_dir=tmp, engine="compat", argv=["--end-date", "2026-09-30"]
            )
            assert_report_passed(self, rep_0930)
            cli_0930 = rep_0930["mechanism"]["interactive_cli_run"]["gate_and_exec"]
            self.assertTrue(cli_0930["exclusive_end_boundary_warning"])
            self.assertEqual(cli_0930["value_minor"], 13000)
            self.assertEqual(cli_0930["matched_row_count"], 2)

            # Exercise 3: --principal role:east_regional_manager -> 2-tuple leaks 23000 vs 5-tuple 18000
            rep_east = Lab03MetricsVerifiedQueries().run(
                output_dir=tmp,
                engine="compat",
                argv=["--principal", "role:east_regional_manager"],
            )
            assert_report_passed(self, rep_east)
            inter_east = rep_east["mechanism"]["interactive_cli_run"]
            assert_counterfactual_divergence(
                self,
                governed_value=inter_east["isolated_5tuple_cache"]["value_minor"],
                counterfactual_value=inter_east["naive_2tuple_cache"]["value_minor"],
                expected_governed=18000,
                expected_counterfactual=23000,
                msg="Switching --principal isolates cache in 5-tuple vs leaking 23000 in 2-tuple",
            )

    def test_04_r4_tampered_template_bypass_hash_gate_delivers_22998(self) -> None:
        """Pre-fix failing test for R-4: test-only hash-gate bypass executes tampered template -> 22998."""
        from data_agent_labs.benchmarks import load_seed_json
        from data_agent_labs.engine import build_warehouse_db

        catalog = load_catalog_json()
        manifest = load_release_manifest()
        gw = VerifiedQueryGateway(catalog, manifest)
        orig_sql = catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"]
        tampered_sql = orig_sql.replace("COALESCE(r.refund_minor, 0)", "COALESCE(r.refund_minor, 1)")

        # Independently compute expected tampered value from seed dataset:
        # Q3 paid lines without settled refunds (L3, L5) each get 1 minor subtracted by COALESCE(..., 1).
        seed = load_seed_json()
        settled_by_line: dict[str, int] = {}
        for rf in seed["refund_events_s1"]:
            if rf["refund_status"] == "settled":
                settled_by_line[rf["line_id"]] = settled_by_line.get(rf["line_id"], 0) + int(
                    rf["refund_minor"]
                )
        expected_tampered_minor = sum(
            int(o["discounted_minor"]) - settled_by_line.get(o["line_id"], 1)
            for o in seed["sales_orders"]
            if o["status"] == "paid" and "2026-07-01" <= o["sale_date"] < "2026-10-01"
        )
        self.assertEqual(expected_tampered_minor, 22998)

        contract = TaskContract(
            task_id="T_R4_BYPASS_HASH",
            question="Counterfactual bypass hash gate",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        default_gate = gw.validate_and_compile(
            contract, "vq_net_sales_total_v2", tampered_sql_override=tampered_sql
        )
        self.assertEqual(default_gate["decision"], "STOP_HASH_MISMATCH_HALF_UPDATED")
        self.assertFalse(default_gate["executed_sql"])

        # Test-only switch disables hash gate and lets tampered template compile & execute wrong value 22998
        bypass_gate = gw._test_only_validate_and_compile_without_hash_gate(
            contract, "vq_net_sales_total_v2", tampered_sql_override=tampered_sql
        )
        with build_warehouse_db(":memory:", snapshot_id="S1", engine="compat") as conn:
            bypass_exec = gw.execute_compiled(conn, bypass_gate)
            clean_gate = gw.validate_and_compile(contract, "vq_net_sales_total_v2")
            clean_exec = gw.execute_compiled(conn, clean_gate)

        assert_counterfactual_divergence(
            self,
            governed_value=clean_exec["value_minor"],
            counterfactual_value=bypass_exec["value_minor"],
            expected_governed=23000,
            expected_counterfactual=expected_tampered_minor,
            msg="Disabling hash gate lets tampered COALESCE(..., 1) template deliver 22998",
        )

    def test_05_r8_lab03_summary_uses_runtime_vars(self) -> None:
        """Pre-fix failing test for R-8: LAB-03 boundary summary must interpolate runtime results."""
        src = (_LABS_ROOT / "labs" / "lab03_metrics_verified_queries" / "run_lab03.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("排他上界 2026-09-30 漏算 L4 得 13000；空窗口严格返回 NULL 而非 0", src)

    def test_06_c4_fb07_no_bypass_call_in_run_lab03_and_dynamic_summary(self) -> None:
        """Pre-fix failing test for FB-07 (no bypass in run_lab03) and C-4 dynamic summary."""
        src = (_LABS_ROOT / "labs" / "lab03_metrics_verified_queries" / "run_lab03.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("_test_only_validate_and_compile_without_hash_gate", src)
        self.assertNotIn("漏算 L4", src)
        self.assertNotIn("（NULL）", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
