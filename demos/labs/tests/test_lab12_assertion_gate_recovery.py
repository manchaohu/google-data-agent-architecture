"""Tests for LAB-12: assertion gates, partial failure, WAP, and recovery (WI-22)."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import assert_counterfactual_divergence, assert_report_passed  # noqa: E402
from data_agent_labs.benchmarks import compute_all_benchmarks, load_mini_dataform_json  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import get_lab_spec  # noqa: E402
from labs.lab12_assertion_gate_recovery.run_lab12 import Lab12AssertionGateRecovery  # noqa: E402
from run_all import execute_suite  # noqa: E402


class TestLab12AssertionGateRecovery(unittest.TestCase):
    def _require_native_sandbox(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_schemas:
            self.skipTest(
                f"LAB-12 sandbox execution requires native DuckDB schema capability "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

    def test_01_section_12_4_all_rows_and_end_to_end_native(self) -> None:
        self._require_native_sandbox()

        bm = compute_all_benchmarks()
        clean_q3 = int(bm["q3_v2_net_s1_minor"])
        s0_q3 = int(bm["q3_v2_net_s0_minor"])
        self.assertEqual(clean_q3, 23000)
        self.assertEqual(s0_q3, 25000)

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab12AssertionGateRecovery().run(output_dir=tmp, engine="native")
        assert_report_passed(self, rep)

        # Row 1: parallel dirty absorption -> 2 nulls in fct, dws Q3 = 31000
        b1 = rep["baseline"]["parallel_assertion_dirty_absorption"]
        self.assertEqual(b1["assertion_status"], "FAILED")
        self.assertEqual(b1["violation_count"], 2)
        self.assertEqual(b1["fct_null_order_id_rows"], 2)
        self.assertEqual(b1["dws_status"], "SUCCEEDED")
        self.assertEqual(b1["dws_q3_net_minor"], 31000)

        # Row 2: dependOnDependencyAssertions = true -> dws SKIPPED, 0 rows
        m1 = rep["mechanism"]["assertion_gate_mechanism"]
        self.assertEqual(m1["dirty_first_run_dws_status"], "SKIPPED")
        self.assertEqual(m1["dirty_first_run_dws_rows_affected"], 0)
        self.assertEqual(m1["dirty_first_run_dws_table_exists"], 0)
        self.assertEqual(m1["post_clean_dirty_fct_nulls"], 2)
        self.assertEqual(m1["post_clean_dirty_dws_q3_minor"], 23000)

        # Row 3: INSERT crash+rerun (4 rows, 21000) vs MERGE (2 rows, 23000)
        b2 = rep["baseline"]["insert_vs_merge_after_failure"]
        self.assertEqual(b2["insert_refund_rows"], 4)
        self.assertEqual(b2["insert_dws_q3_net_minor"], 21000)
        self.assertEqual(b2["merge_refund_rows"], 2)
        self.assertEqual(b2["merge_dws_q3_net_minor"], 23000)

        # Cancel != Rollback
        b3 = rep["baseline"]["cancel_not_rollback"]
        self.assertEqual(b3["invocation_status"], "CANCELLED")
        self.assertEqual(b3["refunds_status"], "SUCCEEDED")
        self.assertEqual(b3["refunds_retained_rows"], 2)

        # Row 4: late_arrival_scenario run 2 (lookback=3 -> 0/25000, 30 -> 2/23000, 3+fullRefresh -> 2/23000)
        wap = rep["mechanism"]["wap_and_late_arrival"]["value"]
        self.assertEqual(wap["dirty_guard"]["blocked_pub"]["generation"], 1)
        self.assertEqual(wap["dirty_guard"]["public_q3_after_abort"], 23000)
        self.assertEqual(wap["dirty_guard"]["public_nulls_after_abort"], 0)

        late = wap["late_arrival_scenario"]
        self.assertEqual(late["run2_lookback_3"]["incremental_rows"], 0)
        self.assertEqual(late["run2_lookback_3"]["public_q3_net_minor"], 25000)
        self.assertEqual(late["run2_lookback_30"]["incremental_rows"], 2)
        self.assertEqual(late["run2_lookback_30"]["public_q3_net_minor"], 23000)
        self.assertEqual(late["rollback"]["public_q3_net_minor"], 25000)
        self.assertEqual(late["run2_lookback_3_full_refresh"]["incremental_rows"], 2)
        self.assertEqual(late["run2_lookback_3_full_refresh"]["dws_q3_net_minor"], 23000)

        # View/ops snapshot restore + drop_snapshots
        snap = rep["mechanism"]["snapshot_restore_and_cleanup"]["value"]
        self.assertEqual(snap["view_rows_restored"], snap["view_rows_before"])
        self.assertEqual(snap["ops_rows_after_delete"], 2)
        self.assertEqual(snap["ops_rows_after_restore"], 3)
        self.assertEqual(snap["remaining_snapshot_metadata"], 0)
        self.assertEqual(snap["ops_rows_after_drop_snapshots"], 3)

        # Fixture untouched
        dws_act = [a for a in load_mini_dataform_json()["actions"] if a["name"] == "dws_warehouse_daily_net_sales"][0]
        self.assertTrue(dws_act["config"]["dependOnDependencyAssertions"])

    def test_02_counterfactual_parallel_vs_gate_and_insert_vs_merge(self) -> None:
        self._require_native_sandbox()

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab12AssertionGateRecovery().run(output_dir=tmp, engine="native")

        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["assertion_gate_mechanism"]["post_clean_dirty_dws_q3_minor"],
            counterfactual_value=rep["baseline"]["parallel_assertion_dirty_absorption"]["dws_q3_net_minor"],
            expected_governed=23000,
            expected_counterfactual=31000,
            msg="assertion gate vs parallel execution",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["baseline"]["insert_vs_merge_after_failure"]["merge_dws_q3_net_minor"],
            counterfactual_value=rep["baseline"]["insert_vs_merge_after_failure"]["insert_dws_q3_net_minor"],
            expected_governed=23000,
            expected_counterfactual=21000,
            msg="uniqueKey MERGE vs INSERT INTO",
        )

    def test_03_boundary_without_wap_vs_with_wap_public_view(self) -> None:
        self._require_native_sandbox()

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab12AssertionGateRecovery().run(output_dir=tmp, engine="native")

        bnd = rep["boundaries"]
        self.assertEqual(bnd["without_wap_physical_exposure"]["dws_status"], "SKIPPED")
        self.assertEqual(bnd["without_wap_physical_exposure"]["physical_fct_null_order_id_rows"], 2)
        self.assertEqual(bnd["with_wap_public_view_protection"]["staging_null_order_id_rows"], 2)
        self.assertTrue(bnd["with_wap_public_view_protection"]["publish_aborted"])
        self.assertEqual(bnd["with_wap_public_view_protection"]["public_view_null_order_id_rows"], 0)
        self.assertEqual(bnd["with_wap_public_view_protection"]["public_view_q3_net_minor"], 23000)

    def test_04_compat_mode_explicitly_skips_lab12_with_reason(self) -> None:
        spec = get_lab_spec("LAB-12")
        self.assertEqual(spec.required_capabilities, ("native_duckdb",))

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab12AssertionGateRecovery().run(output_dir=tmp, engine="compat")
            self.assertEqual(rep["status"], "SKIP")
            self.assertIn("native_duckdb", rep["skip_reason"])

            suite_summary, rc = execute_suite(
                [spec],
                output_root=Path(tmp) / "suite_out",
                engine="compat",
                clean=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(suite_summary["labs_skipped"], 1)
            self.assertEqual(suite_summary["results"]["LAB-12"]["status"], "SKIP")
            self.assertIn("native_duckdb", suite_summary["results"]["LAB-12"]["skip_reason"])

    def test_05_readme_disclaimers_exercises_and_no_bare_assert(self) -> None:
        readme_path = _LABS_ROOT / "labs" / "lab12_assertion_gate_recovery" / "README.md"
        self.assertTrue(readme_path.exists())
        text = readme_path.read_text(encoding="utf-8")
        first_line = text.splitlines()[0]
        self.assertIn("不兼容真实 Dataform", first_line)
        self.assertIn("dependOnDependencyAssertions", first_line)
        self.assertIn("InvocationConfig", first_line)
        self.assertIn("BigQuery", first_line)
        self.assertIn("ReleaseConfig", first_line)
        self.assertIn("Cancel", first_line)
        self.assertIn("Time Travel", text)
        self.assertIn("本实验能证明", text)
        self.assertIn("本实验不能证明", text)
        for flag in ("--fail-at", "--depend-on-assertions", "--lookback-days", "--full-refresh"):
            self.assertIn(flag, text)

        src = (_LABS_ROOT / "labs" / "lab12_assertion_gate_recovery" / "run_lab12.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(src)
        self.assertFalse(any(isinstance(node, ast.Assert) for node in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
