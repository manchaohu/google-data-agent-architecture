"""Tests for LAB-02 catalog knowledge, context-driven planner stub, and gates (WI-12)."""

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
from labs.lab02_catalog_context.run_lab02 import Lab02CatalogContext  # noqa: E402


class TestLab02CatalogContext(unittest.TestCase):
    def test_01_section_12_4_key_assertions_and_revisions_across_engines(self) -> None:
        runs = run_lab_across_available_engines(Lab02CatalogContext)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                # LAB_PLAN 12.4: Bare schema + ContextDrivenPlannerStub = 40000
                self.assertEqual(rep["baseline"]["delivered_value_minor"], 40000)
                # LAB_PLAN 12.4: Complete context + same planner = 23000
                self.assertEqual(rep["mechanism"]["governed_context"]["delivered_value_minor"], 23000)
                self.assertEqual(
                    rep["mechanism"]["governed_context"]["context_version"],
                    "finance-ctx-20261108-r2",
                )
                # 11-resource single rejected, batched merged
                self.assertEqual(
                    rep["mechanism"]["eleven_resources_batching"]["single_call"]["status"],
                    "REJECTED_LOOKUP_LIMIT",
                )
                self.assertEqual(
                    rep["mechanism"]["eleven_resources_batching"]["batched_merge"]["batch_count"],
                    2,
                )
                self.assertEqual(
                    rep["mechanism"]["eleven_resources_batching"]["batched_merge"]["merged_resource_count"],
                    11,
                )
                # C3, C4, C5 checks
                self.assertEqual(
                    rep["mechanism"]["c3_cross_domain_conflict"]["status"],
                    "STOPPED_CROSS_DOMAIN_CONFLICT",
                )
                self.assertEqual(
                    rep["mechanism"]["c5_structural_drift"]["status"],
                    "STRUCTURAL_DRIFT",
                )
                self.assertIn(
                    "join_pre_aggregation",
                    rep["mechanism"]["section_truncation_c4"]["truncated_sections"],
                )
                # Boundary: wrong formula passes presence gate -> 26000
                self.assertEqual(rep["boundaries"]["wrong_formula_passed_gate"], "READY_GOVERNED_CONTEXT")
                self.assertEqual(rep["boundaries"]["delivered_value_minor"], 26000)

    def test_02_counterfactual_dropping_anchors_changes_generated_sql_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = Lab02CatalogContext().run(output_dir=tmp, engine="compat")
            gov_val = clean["mechanism"]["governed_context"]["delivered_value_minor"]

            drop_join = Lab02CatalogContext().run(
                output_dir=tmp,
                engine="compat",
                argv=["--drop-anchor", "join_pre_aggregation"],
            )
            assert_report_passed(self, drop_join)
            self.assertEqual(
                drop_join["mechanism"]["interactive_cli_run"]["gate_result"]["status"],
                "STOPPED_MISSING_ANCHOR",
            )
            assert_counterfactual_divergence(
                self,
                governed_value=gov_val,
                counterfactual_value=drop_join["mechanism"]["interactive_cli_run"][
                    "counterfactual_bypass_sql_value_minor"
                ],
                expected_governed=23000,
                expected_counterfactual=35000,
                msg="Dropping join_pre_aggregation anchor causes naive 1:N fanout",
            )

            drop_status = Lab02CatalogContext().run(
                output_dir=tmp,
                engine="compat",
                argv=["--drop-anchor", "status_filter"],
            )
            assert_report_passed(self, drop_status)
            assert_counterfactual_divergence(
                self,
                governed_value=gov_val,
                counterfactual_value=drop_status["mechanism"]["interactive_cli_run"][
                    "counterfactual_bypass_sql_value_minor"
                ],
                expected_governed=23000,
                expected_counterfactual=27000,
                msg="Dropping status_filter anchor includes cancelled L6 (+4000)",
            )

    def test_03_cli_exercise_all_schema_fields_budget_squeeze(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab02CatalogContext().run(
                output_dir=tmp,
                engine="compat",
                argv=["--all-schema-fields", "--budget", "1000"],
            )
            assert_report_passed(self, rep)
            inter = rep["mechanism"]["interactive_cli_run"]
            self.assertEqual(inter["gate_result"]["status"], "STOPPED_BUDGET_TRUNCATED")
            self.assertIn("join_pre_aggregation", inter["gate_result"]["truncated_sections"])
            self.assertEqual(inter["counterfactual_bypass_sql_value_minor"], 35000)

    def test_04_planner_uses_context_cte_no_bare_refund_status_m1(self) -> None:
        """Pre-fix failing test for M-1: planner must derive CTE & formula from context, not hardcode."""
        from data_agent_labs.catalog_context import LocalCatalogContextGateway
        from data_agent_labs.stubs.context_planner import ContextDrivenPlannerStub

        gw = LocalCatalogContextGateway()
        bare = gw.build_bare_schema_context(["sales_orders", "sales_refunds"])
        bare_sql = ContextDrivenPlannerStub.generate_sql(bare["serialized_text"])["decision"]["sql"]
        self.assertNotIn("refund_status", bare_sql)

        gov = gw.lookup_governed_context("finance-cs", [
            "bigquery.tables.getData:sales.orders",
            "bigquery.tables.getData:sales.refunds",
        ])
        modified_ctx = gov["serialized_text"].replace(
            "WITH refund_by_line AS", "WITH custom_ctx_refund_cte AS"
        )
        mod_sql = ContextDrivenPlannerStub.generate_sql(modified_ctx)["decision"]["sql"]
        self.assertIn("custom_ctx_refund_cte", mod_sql)

        # Any single-table SUM formula in context must work without hardcoding gross_minor
        v1_ctx = gw.lookup_governed_context(
            "finance-cs",
            [
                "bigquery.tables.getData:sales.orders",
                "bigquery.tables.getData:sales.refunds",
            ],
            override_formula="SUM(s.discounted_minor) WHERE s.status = 'paid'",
        )
        v1_sql = ContextDrivenPlannerStub.generate_sql(v1_ctx["serialized_text"])["decision"]["sql"]
        self.assertNotIn("sales_refunds", v1_sql)
        self.assertIn("s.discounted_minor", v1_sql)

    def test_05_c3_executes_both_domains_and_c5_reports_single_missing_col_m2_m3(self) -> None:
        """Pre-fix failing test for M-2 (C3 computes 23000 vs 25000) and M-3 (C5 real physical drift)."""
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab02CatalogContext().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            cands = rep["mechanism"]["c3_cross_domain_conflict"]["candidates"]
            vals = {c["context_set"]: c.get("delivered_value_minor") for c in cands}
            self.assertEqual(vals.get("finance-cs"), 23000)
            self.assertEqual(vals.get("ops-cs-v1"), 25000)
            self.assertEqual(
                rep["mechanism"]["c5_structural_drift"]["invalidated_overlays"],
                ["sales_orders:missing_columns=['discounted_minor']"],
            )

    def test_06_r8_r9_r10_v1_exec_readme_and_equal_domains_no_clarify(self) -> None:
        """Pre-fix failing test for R-8/R-9/R-10: v1 result==25000, bm lookup, README rules, equal-domain convergence."""
        import copy
        from data_agent_labs.benchmarks import load_catalog_json
        from data_agent_labs.catalog_context import LocalCatalogContextGateway
        from data_agent_labs.engine import build_warehouse_db
        from data_agent_labs.stubs.context_planner import ContextDrivenPlannerStub
        from labs.lab02_catalog_context.run_lab02 import FULL_PERMS

        # R-8 & R-9 source/README checks
        run_src = (_LABS_ROOT / "labs" / "lab02_catalog_context" / "run_lab02.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn('self.check("boundary_wrong_formula_produces_26000", bad_val, 26000)', run_src)
        self.assertNotIn("11 资源分 2 批合并", run_src)

        readme_text = (_LABS_ROOT / "labs" / "lab02_catalog_context" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("gross_minor", readme_text)
        self.assertIn("settled", readme_text)

        # R-9: Execute v1 single-table SQL and verify 25000 result
        gw = LocalCatalogContextGateway()
        v1_ctx = gw.lookup_governed_context(
            "finance-cs",
            FULL_PERMS,
            override_formula="SUM(s.discounted_minor) WHERE s.status = 'paid'",
        )
        v1_sql = ContextDrivenPlannerStub.generate_sql(v1_ctx["serialized_text"])["decision"]["sql"]
        with build_warehouse_db(":memory:", snapshot_id="S1", engine="compat") as conn:
            v1_val = int(conn.execute_dicts(v1_sql)[0]["value_minor"])
            self.assertEqual(v1_val, 25000)

            # R-10: When two domains produce the SAME formula/computed value, do NOT trigger clarification
            equal_cat = copy.deepcopy(load_catalog_json())
            equal_cat["context_sets"]["ops-cs-v1"] = copy.deepcopy(equal_cat["context_sets"]["finance-cs"])
            equal_cat["context_sets"]["ops-cs-v1"]["context_set_id"] = "projects/demo/locations/us-central1/entryGroups/ops-cs-v1"
            equal_cat["context_sets"]["ops-cs-v1"]["domain_scope"] = "ops_aligned_reporting"
            gw_equal = LocalCatalogContextGateway(equal_cat)
            res_equal = gw_equal.lookup_governed_context(
                None, FULL_PERMS, domain_scope=None, warehouse_conn=conn
            )
            self.assertEqual(res_equal["status"], "READY_GOVERNED_CONTEXT")
            self.assertNotEqual(res_equal["status"], "STOPPED_CROSS_DOMAIN_CONFLICT")
            self.assertEqual(res_equal.get("distinct_formula_count"), 1)

    def test_07_c4_c8_diff_formula_same_result_converges_nonready_clarifies(self) -> None:
        """Pre-fix failing test for C-4 & C-8: diff formulas/same value converge; non-ready candidate clarifies."""
        import copy
        from data_agent_labs.benchmarks import load_catalog_json
        from data_agent_labs.catalog_context import LocalCatalogContextGateway
        from data_agent_labs.contracts import TaskLifecycleStage
        from data_agent_labs.engine import build_warehouse_db
        from labs.lab02_catalog_context.run_lab02 import FULL_PERMS

        run_src = (_LABS_ROOT / "labs" / "lab02_catalog_context" / "run_lab02.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("（虚增）", run_src)

        cat = copy.deepcopy(load_catalog_json())
        # Two domains with DIFFERENT formula strings that evaluate to the exact SAME value (25000) on S1
        cat["context_sets"]["finance-cs"]["metric_version"] = "v1"
        cat["context_sets"]["finance-cs"]["metric_id"] = "discounted_sales_v1_a"
        cat["context_sets"]["finance-cs"]["metric_formula"] = "SUM(s.discounted_minor) WHERE s.status = 'paid'"
        cat["context_sets"]["finance-cs"]["required_tables"] = ["sales_orders"]
        cat["context_sets"]["ops-cs-v1"]["metric_formula"] = (
            "SUM(s.gross_minor - s.discount_minor) WHERE s.status = 'paid'"
        )
        gw = LocalCatalogContextGateway(cat)
        with build_warehouse_db(":memory:", snapshot_id="S1", engine="compat") as conn:
            res_same_val = gw.lookup_governed_context(
                None, FULL_PERMS, domain_scope=None, warehouse_conn=conn
            )
            self.assertEqual(res_same_val["status"], "READY_GOVERNED_CONTEXT")
            self.assertTrue(res_same_val.get("c3_converged"))
            self.assertEqual(res_same_val.get("distinct_formula_count"), 2)
            self.assertEqual(res_same_val.get("distinct_value_count"), 1)

            # When one candidate domain is NOT ready (missing sales.refunds permission), must NOT converge!
            gw_orig = LocalCatalogContextGateway(load_catalog_json())
            res_partial_unready = gw_orig.lookup_governed_context(
                None,
                ["bigquery.tables.getData:sales.orders"],
                domain_scope=None,
                warehouse_conn=conn,
            )
            self.assertEqual(res_partial_unready["status"], "STOPPED_CROSS_DOMAIN_CONFLICT")
            self.assertEqual(
                res_partial_unready["stage"], TaskLifecycleStage.WAITING_CLARIFICATION.value
            )
            self.assertFalse(res_partial_unready.get("c3_converged", False))


if __name__ == "__main__":
    unittest.main(verbosity=2)
