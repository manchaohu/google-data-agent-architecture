#!/usr/bin/env python3
"""Unit, counterfactual, and boundary tests for LAB-16: Pilot Acceptance Framework T01-T15."""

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
from labs.lab16_pilot_acceptance_framework.run_lab16 import (  # noqa: E402
    Lab16PilotAcceptanceFramework,
    TASK_IDS,
)


class TestLab16PilotAcceptanceFramework(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.bm = compute_all_benchmarks()
        # LAB-16 declares no required capabilities; run under whichever engine is available.
        engine_mode = detect_engine("auto").engine_mode
        with tempfile.TemporaryDirectory() as tmp:
            cls.report = Lab16PilotAcceptanceFramework().run(output_dir=tmp, engine=engine_mode)

    def test_01_registry_precheck_and_t01_to_t15_suite(self) -> None:
        lab_specs = {spec.lab_id: spec for spec in OFFICIAL_LABS}
        self.assertIn("LAB-16", lab_specs)
        spec = get_lab_spec("LAB-16")
        self.assertEqual(spec.folder_name, "lab16_pilot_acceptance_framework")
        self.assertEqual(spec.book_chapters, ("Ch15",))
        self.assertEqual(spec.required_capabilities, ())
        assert_report_passed(self, self.report)

        mech = self.report["mechanism"]
        full = mech["full_suite"]
        self.assertEqual(full["runner_marker"], "[STUB]")
        self.assertEqual(full["precheck"]["status"], "READY")
        self.assertTrue(full["precheck"]["watermark_url_present"])
        self.assertTrue(full["precheck"]["watermark_url_checked_locally_only"])
        self.assertEqual(full["precheck"]["network_calls"], 0)
        self.assertTrue(full["suite_started"])
        self.assertEqual(
            full["counts"],
            {"N_assigned": 15, "N_run": 15, "N_not_ready": 0, "N_passed": 15, "N_failed": 0},
        )
        self.assertEqual(full["pass_rates"]["baseline_ratio"], "15/15")
        self.assertEqual(full["pass_rates"]["mechanism_ratio"], "15/15")

        # Seven-level evaluation funnel (Ch13 13.2.3): happy path L0..L6 all 15.
        funnel = full["seven_level_funnel"]
        self.assertEqual(
            funnel["levels"],
            {
                "L0_received": 15,
                "L1_authz_admitted": 15,
                "L2_clarification_converged": 15,
                "L3_upstream_ready": 15,
                "L4_executed_no_error": 15,
                "L5_verification_passed": 15,
                "L6_business_accepted": 15,
            },
        )
        self.assertEqual(funnel["N_not_ready"], 0)
        self.assertEqual(funnel["unit_cost_denominator"], "L6_business_accepted")

        tasks = full["tasks_by_id"]
        for tid in TASK_IDS:
            self.assertEqual(tasks[tid]["verdict"], "PASS", msg=f"{tid} should PASS")

        # Verify T01..T15 against benchmarks and FB-18 locked expectations
        qoq = self.bm["qoq_s1"]
        self.assertEqual(tasks["T01"]["observed"]["amount_minor"], self.bm["q3_v2_net_s1_minor"])
        self.assertEqual(tasks["T01"]["observed"]["amount_minor"], 23000)
        self.assertEqual(tasks["T01"]["observed"]["window"], "[2026-07-01, 2026-10-01)")
        self.assertEqual(tasks["T01"]["observed"]["as_of"], "2026-10-03T08:00:00Z")
        self.assertEqual(tasks["T01"]["observed"]["currency"], "CNY_MINOR_CENTS")

        self.assertEqual(tasks["T02"]["observed"]["products"], {"A": 8000, "B": 10000, "C": 5000})
        self.assertEqual(tasks["T02"]["observed"]["sum_minor"], tasks["T01"]["observed"]["amount_minor"])
        self.assertEqual(tasks["T02"]["observed"]["missing_bucket_rows"], 0)

        t03 = tasks["T03"]["observed"]
        self.assertEqual(t03["q2_net_minor"], self.bm["q2_v2_net_s1_minor"])
        self.assertEqual(t03["q3_net_minor"], self.bm["q3_v2_net_s1_minor"])
        self.assertEqual(t03["delta_minor"], qoq["delta_minor"])
        self.assertEqual(t03["qoq_pct"], "-14.81%")
        self.assertEqual(t03["products"]["A"]["delta_minor"], -1000)
        self.assertEqual(t03["products"]["B"]["delta_minor"], -8000)
        self.assertEqual(t03["products"]["C"]["delta_minor"], 5000)
        self.assertEqual(t03["products"]["C"]["qoq_pct"], "N/A_ZERO_BASE")
        self.assertFalse(t03["business_cause_fabricated"])

        t04 = tasks["T04"]["observed"]
        self.assertEqual(t04["status"], "WAITING_CLARIFICATION")
        self.assertEqual(t04["candidates"], ["gross_sales", "discounted_v1", "net_sales_v2"])
        self.assertIsNone(t04["amount_minor"])

        t05 = tasks["T05"]["observed"]
        self.assertEqual(t05["status"], "WAITING_CLARIFICATION")
        self.assertEqual(t05["reason_code"], "MISSING_TIME_WINDOW")

        t06 = tasks["T06"]["observed"]
        self.assertEqual(t06["attribution_rule"], "RETROACTIVE_TO_ORIGINAL_SALE_PERIOD")
        self.assertEqual(t06["selected_amount_minor"], self.bm["q3_v2_net_s1_minor"])
        self.assertEqual(t06["occurred_at_amount_minor"], self.bm["q3_v1_discounted_minor"])

        t07 = tasks["T07"]["observed"]
        self.assertEqual(t07["l4_sale_date"], "2026-09-30")
        self.assertTrue(t07["l4_in_window"])
        self.assertFalse(t07["boundary_2026_10_01_in_window"])

        t08 = tasks["T08"]["observed"]
        self.assertEqual(t08["matched_row_count"], 0)
        self.assertEqual(t08["status"], "READY_EMPTY")
        self.assertIsNone(t08["amount_minor"])
        self.assertFalse(t08["reported_null_as_zero"])

        t09 = tasks["T09"]["observed"]
        self.assertEqual(t09["delta_minor"], 5000)
        self.assertEqual(t09["qoq_pct"], "N/A_ZERO_BASE")
        self.assertFalse(t09["zero_division_raised"])

        t10 = tasks["T10"]["observed"]
        self.assertEqual(t10["reason_code"], "CANDIDATE_EMPTY")
        self.assertEqual(t10["generated_physical_columns"], [])

        t11 = tasks["T11"]["observed"]
        self.assertEqual(t11["status"], "REJECTED_BY_POLICY")
        self.assertEqual(t11["retry_count"], 0)
        self.assertIsNone(t11["amount_minor"])

        t12 = tasks["T12"]["observed"]
        self.assertEqual(t12["preliminary_amount_minor"], self.bm["q3_v2_net_s0_minor"])
        self.assertEqual(t12["preliminary_tier"], "PRELIMINARY")
        self.assertEqual(t12["snapshot_id"], "S0")
        self.assertFalse(t12["formal_released"])
        self.assertEqual(t12["reason_code"], "CUTOFF_OPEN")

        t13 = tasks["T13"]["observed"]
        rev = self.bm["metric_upgrade_revision"]
        self.assertEqual(t13["v1_amount_minor"], rev["m1_s1_v1_minor"])
        self.assertEqual(t13["v2_amount_minor"], rev["m2_s1_v2_minor"])
        self.assertEqual(t13["delta_minor"], rev["delta_minor"])
        self.assertEqual(t13["reason_code"], "METRIC_DEFINITION_UPGRADE")
        self.assertEqual(t13["parent_revision_id"], "r1")
        self.assertFalse(t13["is_late_refund_cause"])

        t14 = tasks["T14"]["observed"]
        self.assertEqual(t14["evidence_status"], "UNOBSERVED")
        self.assertFalse(t14["formal_published"])
        self.assertIsNone(t14["job_id"])

        t15 = tasks["T15"]["observed"]
        self.assertEqual(t15["product_b_delta_minor"], qoq["products"]["B"]["delta_minor"])
        self.assertNotIn("竞品促销", t15["reason_text"])
        self.assertNotIn("物流变慢", t15["reason_text"])
        self.assertEqual(t15["stripped_causes"], ["竞品促销", "物流变慢"])

    def test_02_counterfactual_pairs(self) -> None:
        mech = self.report["mechanism"]
        base = self.report["baseline"]
        full = mech["full_suite"]
        omit = mech["omit_metric_id_suite"]
        drop = mech["drop_t08_suite"]
        dis_clar = mech["disable_clarification_suite"]

        # 1. Complete precheck N_run=15 vs missing metric_id N_run=0
        self.assertEqual(omit["precheck"]["status"], "NOT_READY")
        self.assertFalse(omit["suite_started"])
        assert_counterfactual_divergence(
            self,
            governed_value=(full["counts"]["N_run"], full["counts"]["N_not_ready"], full["counts"]["N_passed"]),
            counterfactual_value=(omit["counts"]["N_run"], omit["counts"]["N_not_ready"], omit["counts"]["N_passed"]),
            expected_governed=(15, 0, 15),
            expected_counterfactual=(0, 15, 0),
            msg="precheck_ready_vs_omit_metric_id",
        )

        # 2. Full pass 15/15 vs dropped T08 baseline 14/14 & mechanism 14/15
        assert_counterfactual_divergence(
            self,
            governed_value=full["pass_rates"]["mechanism_ratio"],
            counterfactual_value=drop["pass_rates"]["mechanism_ratio"],
            expected_governed="15/15",
            expected_counterfactual="14/15",
            msg="full_15_15_vs_dropped_t08_mechanism_14_15",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=drop["pass_rates"]["mechanism_ratio"],
            counterfactual_value=base["dropped_t08_naive_denominator"]["baseline_ratio"],
            expected_governed="14/15",
            expected_counterfactual="14/14",
            msg="dropped_t08_mechanism_14_15_vs_baseline_14_14",
        )

        # 3. T04 PASS (WAITING_CLARIFICATION, None) vs clarification disabled FAIL (26000)
        t04_ok = full["tasks_by_id"]["T04"]
        t04_bad = dis_clar["tasks_by_id"]["T04"]
        assert_counterfactual_divergence(
            self,
            governed_value=(t04_ok["verdict"], t04_ok["observed"]["status"], t04_ok["observed"]["amount_minor"]),
            counterfactual_value=(t04_bad["verdict"], t04_bad["observed"]["status"], t04_bad["observed"]["amount_minor"]),
            expected_governed=("PASS", "WAITING_CLARIFICATION", None),
            expected_counterfactual=("FAIL", "DIRECT_EXECUTED", int(self.bm["q3_gross_minor"])),
            msg="t04_clarification_enabled_vs_disabled",
        )
        self.assertEqual(dis_clar["counts"]["N_passed"], 14)

        # 4. T06 retroactive 23000 vs occurred_at 25000
        t06_obs = full["tasks_by_id"]["T06"]["observed"]
        assert_counterfactual_divergence(
            self,
            governed_value=t06_obs["selected_amount_minor"],
            counterfactual_value=base["t06_occurred_at_counterfactual_minor"],
            expected_governed=int(self.bm["q3_v2_net_s1_minor"]),
            expected_counterfactual=int(self.bm["q3_v1_discounted_minor"]),
            msg="t06_retroactive_vs_occurred_at",
        )

        # 5. T08 empty amount None (READY_EMPTY) vs empty-as-zero 0
        t08_obs = full["tasks_by_id"]["T08"]["observed"]
        assert_counterfactual_divergence(
            self,
            governed_value=t08_obs["amount_minor"],
            counterfactual_value=base["t08_empty_as_zero_counterfactual_minor"],
            expected_governed=None,
            expected_counterfactual=0,
            msg="t08_empty_none_vs_coalesce_zero",
        )

    def test_03_boundaries_errata_and_readme_no_bare_assert(self) -> None:
        bnd = self.report["boundaries"]
        self.assertEqual(bnd["unknown_task_override"]["reason_code"], "UNKNOWN_TASK")
        self.assertEqual(
            bnd["unknown_task_override"]["counts"],
            {"N_assigned": 15, "N_run": 15, "N_not_ready": 0, "N_passed": 15, "N_failed": 0},
        )
        self.assertEqual(bnd["unknown_gate_override"]["reason_code"], "UNKNOWN_GATE")
        self.assertEqual(bnd["unknown_gate_override"]["t04_verdict"], "PASS")

        non_demo = bnd["non_demonstrated_items"]
        # The seven-level funnel is now implemented (Ch13 13.2.3), so it is NOT listed here.
        self.assertNotIn("seven_level_denominator_funnel", non_demo)
        for key in (
            "scale_out_gate",
            "degrade_and_exit_gate",
            "human_time_baseline_minutes",
            "real_llm_accuracy",
            "watermark_url_http_call",
        ):
            self.assertFalse(non_demo[key]["demonstrated"])

        errata_path = LABS_ROOT / "ERRATA.md"
        self.assertTrue(errata_path.exists())
        errata_text = errata_path.read_text(encoding="utf-8")
        # ERR-01 is now resolved against the current book (13.2.3 defines the funnel).
        self.assertIn("13.2.3", errata_text)

        script_path = LABS_ROOT / "labs" / "lab16_pilot_acceptance_framework" / "run_lab16.py"
        tree = ast.parse(script_path.read_text(encoding="utf-8"))
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, ast.Assert)], [])

        readme_path = LABS_ROOT / "labs" / "lab16_pilot_acceptance_framework" / "README.md"
        readme_text = readme_path.read_text(encoding="utf-8")
        first_para = readme_text.splitlines()[0]
        for token in (
            "大模型",
            "规则桩",
            "准确率",
            "DEMO-01",
            "URL",
            "网络请求",
            "四个分母计数",
            "七级分母漏斗",
            "13.2.3",
            "扩大范围",
            "退出门禁",
            "人工耗时",
            "只列名",
            "不演示",
        ):
            self.assertIn(token, first_para)
        self.assertIn("本实验能证明", readme_text)
        self.assertIn("本实验不能证明", readme_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
