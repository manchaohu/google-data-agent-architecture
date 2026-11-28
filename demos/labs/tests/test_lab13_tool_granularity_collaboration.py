"""Tests for LAB-13: tool granularity, progressive disclosure & collaboration boundaries (WI-23)."""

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
from data_agent_labs.benchmarks import compute_all_benchmarks  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import get_lab_spec  # noqa: E402
from labs.lab13_tool_granularity_collaboration.run_lab13 import (  # noqa: E402
    Lab13ToolGranularityCollaboration,
)
from run_all import execute_suite  # noqa: E402


class TestLab13ToolGranularityCollaboration(unittest.TestCase):
    def _require_sqlglot(self) -> None:
        caps = detect_engine()
        if not caps.supports_sqlglot:
            self.skipTest("sqlglot is required for LAB-13")

    def test_01_registry_and_all_five_segments_auto_engine(self) -> None:
        self._require_sqlglot()
        spec = get_lab_spec("LAB-13")
        self.assertEqual(spec.folder_name, "lab13_tool_granularity_collaboration")
        self.assertEqual(spec.required_capabilities, ("sqlglot",))
        self.assertIn("Ch11", spec.book_chapters[0])

        bm = compute_all_benchmarks()
        expected_q3_east = int(bm["q3_east_rls_s1_minor"])
        expected_q2_plus_q3_east = int(bm["q2_v2_net_s1_minor"]) + expected_q3_east
        expected_hr_rows = int(bm["hr_payroll_row_count"])

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab13ToolGranularityCollaboration().run(output_dir=tmp)
        assert_report_passed(self, rep)
        self.assertLess(rep["elapsed_ms"], 5000.0)

        # Segment 1: Tool granularity
        g = rep["baseline"]["tool_granularity_generic"]
        self.assertEqual(g["union_exec"]["row_count"], 3)
        self.assertEqual(g["union_exec"]["leaked_sensitive_rows"], expected_hr_rows)
        self.assertEqual(g["union_exec"]["wh_east_01_net_sales_minor"], expected_q3_east)
        self.assertEqual(g["missing_partition_exec"]["wh_east_01_net_sales_minor"], expected_q2_plus_q3_east)
        self.assertFalse(g["missing_partition_exec"]["shape"]["has_date_partition_filter"])

        p = rep["mechanism"]["tool_granularity_parameterized"]
        self.assertEqual(p["union_rejected"]["reason_code"], "INVALID_TOOL_PARAMETER")
        self.assertEqual(p["union_rejected"]["executions"], 0)
        self.assertEqual(p["union_rejected"]["leaked_sensitive_rows"], 0)
        self.assertEqual(p["missing_date_rejected"]["reason_code"], "MISSING_REQUIRED_PARAMETER")
        self.assertEqual(p["missing_date_rejected"]["executions"], 0)
        self.assertFalse(p["valid_query"]["shape"]["has_union"])
        self.assertEqual(p["valid_query"]["shape"]["referenced_tables"], ["sales_orders", "sales_refunds"])
        self.assertTrue(p["valid_query"]["shape"]["has_date_partition_filter"])
        self.assertEqual(p["valid_query"]["row_count"], 1)
        self.assertEqual(p["valid_query"]["net_sales_minor"], expected_q3_east)
        self.assertEqual(p["valid_query"]["leaked_sensitive_rows"], 0)

        # Segment 2: Progressive disclosure
        self.assertEqual(rep["baseline"]["progressive_disclosure_full_resident"]["full_resident_chars"], 34290)
        pd_m = rep["mechanism"]["progressive_disclosure_l1_l2"]
        self.assertEqual(pd_m["l1_only_chars"], 2880)
        self.assertEqual(pd_m["matcher_stub"]["decision"]["selected_skill_id"], "sop-skill-07")
        self.assertEqual(pd_m["l1_plus_selected_l2_chars"], 3927)
        self.assertEqual(pd_m["loaded_l3_chars"], 0)
        self.assertIsNone(pd_m["ambiguous_warehouse_metrics_stub"]["decision"]["selected_skill_id"])

        # Segment 3: Retry multiplier counted directly from trace lengths
        r_b = rep["baseline"]["retry_multiplier_nested"]
        r_m = rep["mechanism"]["retry_multiplier_unified_budget"]
        self.assertEqual(len(r_b["nested_3x3"]["trace"]), 27)
        self.assertEqual(len(r_b["nested_3x4"]["trace"]), 64)
        self.assertEqual(r_b["nested_3x3"]["unique_attempt_tuples"], 27)
        self.assertEqual(r_b["nested_3x4"]["unique_attempt_tuples"], 64)
        self.assertEqual(len(r_m["unified_3"]["trace"]), 3)
        self.assertEqual(len(r_m["unified_4"]["trace"]), 4)
        self.assertEqual(r_b["nested_3x4"]["max_in_flight_concurrency"], 1)
        self.assertEqual(r_m["unified_4"]["max_in_flight_concurrency"], 1)

        # Segment 4: Long job handle [SIMULATED]
        sync_v = rep["baseline"]["long_job_sync_wait"]["value"]
        self.assertEqual(rep["baseline"]["long_job_sync_wait"]["marker"], "[SIMULATED]")
        self.assertEqual(sync_v["status"], "CALLER_TIMEOUT")
        self.assertEqual(sync_v["reason_code"], "SYNC_RPC_TIMEOUT")
        self.assertEqual(sync_v["elapsed_s"], 30)

        async_v = rep["mechanism"]["long_job_async_handle"]["value"]
        self.assertEqual(rep["mechanism"]["long_job_async_handle"]["marker"], "[SIMULATED]")
        self.assertEqual(async_v["job_id"], "job_lab13_async_0001")
        self.assertEqual(async_v["initial_status"], "RUNNING")
        self.assertEqual(async_v["poll_count"], 4)
        self.assertEqual(
            [(x["at_s"], x["status"]) for x in async_v["polls"]],
            [(120, "RUNNING"), (240, "RUNNING"), (360, "RUNNING"), (480, "SUCCEEDED")],
        )
        self.assertEqual(async_v["final_status"], "SUCCEEDED")
        self.assertEqual(async_v["rpc_timeouts"], 0)

        # Segment 5: Cross-trust-domain dual subprocesses & 1-byte tamper detection
        dlg = rep["mechanism"]["cross_trust_domain_subprocesses"]
        self.assertEqual(dlg["network_ports_opened"], 0)
        self.assertTrue(dlg["direct_write_blocked"])
        self.assertEqual(dlg["direct_write_reason_code"], "CREDENTIAL_SCOPE_DENIED")
        self.assertEqual(dlg["ro_direct_write_count"], 0)
        self.assertEqual(dlg["observed_states"], ["submitted", "working", "input-required", "completed"])
        self.assertTrue(dlg["valid_hash_passed"])
        self.assertEqual(dlg["tamper_byte_diff_count"], 1)
        self.assertFalse(dlg["tampered_hash_passed"])
        self.assertEqual(dlg["tampered_reason_code"], "ARTIFACT_HASH_MISMATCH")

    def test_02_counterfactuals(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab13ToolGranularityCollaboration().run(output_dir=tmp)

        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["tool_granularity_parameterized"]["valid_query"]["leaked_sensitive_rows"],
            counterfactual_value=rep["baseline"]["tool_granularity_generic"]["union_exec"]["leaked_sensitive_rows"],
            expected_governed=0,
            expected_counterfactual=2,
            msg="parameterized vs generic UNION leaked rows",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=len(rep["mechanism"]["retry_multiplier_unified_budget"]["unified_4"]["trace"]),
            counterfactual_value=len(rep["baseline"]["retry_multiplier_nested"]["nested_3x4"]["trace"]),
            expected_governed=4,
            expected_counterfactual=64,
            msg="top-level budget vs nested 3x4 retry trajectory",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["cross_trust_domain_subprocesses"]["ro_direct_write_count"],
            counterfactual_value=rep["baseline"]["shared_credentials_in_process"]["in_process_write_count"],
            expected_governed=0,
            expected_counterfactual=1,
            msg="isolated subprocesses vs shared in-process credentials",
        )

    def test_03_compat_mode_runs_without_skip(self) -> None:
        self._require_sqlglot()
        spec = get_lab_spec("LAB-13")
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab13ToolGranularityCollaboration().run(output_dir=tmp, engine="compat")
            assert_report_passed(self, rep)
            suite_summary, rc = execute_suite(
                [spec],
                output_root=Path(tmp) / "suite_out",
                engine="compat",
                clean=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(suite_summary["labs_passed"], 1)
            self.assertEqual(suite_summary["labs_skipped"], 0)
            self.assertEqual(suite_summary["results"]["LAB-13"]["status"], "PASS")

    def test_04_boundaries_readme_and_no_bare_assert(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab13ToolGranularityCollaboration().run(output_dir=tmp)
        bnd = rep["boundaries"]
        self.assertFalse(bnd["generic_no_ast_gate"]["ast_gate_invoked"])
        self.assertFalse(bnd["token_vs_chars"]["uses_tokenizer"])
        self.assertFalse(bnd["delegation_limits"]["is_normative_mcp_or_a2a"])
        self.assertFalse(bnd["delegation_limits"]["subprocess_plus_cred_file_equals_cloud_iam"])
        self.assertTrue(bnd["delegation_limits"]["not_demonstrated_tool_count_selection_degradation"])

        readme_path = _LABS_ROOT / "labs" / "lab13_tool_granularity_collaboration" / "README.md"
        self.assertTrue(readme_path.exists())
        text = readme_path.read_text(encoding="utf-8")
        first_para = text.splitlines()[0]
        self.assertIn("LAB-04", first_para)
        self.assertIn("Token", first_para)
        self.assertIn("模拟", first_para)
        self.assertIn("MCP", first_para)
        self.assertIn("A2A", first_para)
        self.assertIn("本实验能证明", text)
        self.assertIn("本实验不能证明", text)
        for flag in ("--tool", "--retry-layers", "--retries-per-layer", "--shared-credentials"):
            self.assertIn(flag, text)

        for py_name in ("run_lab13.py", "trust_worker.py"):
            src = (_LABS_ROOT / "labs" / "lab13_tool_granularity_collaboration" / py_name).read_text(
                encoding="utf-8"
            )
            tree = ast.parse(src)
            self.assertFalse(any(isinstance(node, ast.Assert) for node in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
