"""Real OS subprocess CLI tests across all 7 P1 labs & BaseLab.cli_main (WI-17 B-1)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import compute_all_benchmarks  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from labs.lab00_example.run_lab00 import Lab00Example  # noqa: E402


def _run_cli_subprocess(rel_script: str, args: list[str]) -> subprocess.CompletedProcess[str]:
    script_path = _LABS_ROOT / rel_script
    cmd = [sys.executable, str(script_path), *args]
    return subprocess.run(
        cmd,
        cwd=str(_LABS_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


class TestCLISubprocessE2E(unittest.TestCase):
    def _require_sqlglot(self) -> None:
        if not detect_engine("auto").supports_sqlglot:
            self.skipTest("sqlglot not installed in this Python environment")

    def test_01_cli_main_reads_sys_argv_when_argv_is_none(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "cli_out"
            with mock.patch.object(
                sys,
                "argv",
                ["run_lab00.py", "--output-dir", str(out_dir), "--engine", "compat", "--json"],
            ):
                rc = Lab00Example.cli_main()
            self.assertEqual(rc, 0)
            ev_file = out_dir / "lab00_evidence.json"
            self.assertTrue(ev_file.exists(), "cli_main() must honor --output-dir when argv=None")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            self.assertEqual(ev["status"], "PASS")

    def test_02_lab01_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_lab01"
            proc = _run_cli_subprocess(
                "labs/lab01_task_recovery/run_lab01.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--crash-point",
                    "before_publish",
                    "--client-retries",
                    "2",
                    "--server-retries",
                    "4",
                    "--json",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed_stdout = json.loads(proc.stdout)
            self.assertEqual(parsed_stdout["lab_id"], "LAB-01")
            ev_file = out_dir / "lab01_evidence.json"
            self.assertTrue(ev_file.exists(), "LAB-01 subprocess must write evidence to --output-dir")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            self.assertEqual(ev["mechanism"]["crash_point"], "before_publish")
            self.assertEqual(ev["baseline"]["nested_retry_stub"]["decision"]["worst_case_physical_executions"], 8)

    def test_03_lab02_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_lab02"
            proc = _run_cli_subprocess(
                "labs/lab02_catalog_context/run_lab02.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--budget",
                    "120",
                    "--all-schema-fields",
                    "--drop-anchor",
                    "unit_minor",
                    "--json",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed_stdout = json.loads(proc.stdout)
            self.assertEqual(parsed_stdout["lab_id"], "LAB-02")
            ev_file = out_dir / "lab02_evidence.json"
            self.assertTrue(ev_file.exists(), "LAB-02 subprocess must write evidence to --output-dir")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            ic = ev["mechanism"]["interactive_cli_run"]
            self.assertEqual(ic["budget"], 120)
            self.assertTrue(ic["all_schema_fields"])
            self.assertEqual(ic["drop_anchor"], "unit_minor")
            self.assertEqual(ic["gate_result"]["status"], "STOPPED_BUDGET_TRUNCATED")

    def test_04_lab03_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_lab03"
            proc = _run_cli_subprocess(
                "labs/lab03_metrics_verified_queries/run_lab03.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--end-date",
                    "2026-09-30",
                    "--json",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed_stdout = json.loads(proc.stdout)
            self.assertEqual(parsed_stdout["lab_id"], "LAB-03")
            ev_file = out_dir / "lab03_evidence.json"
            self.assertTrue(ev_file.exists(), "LAB-03 subprocess must write evidence to --output-dir")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            ic = ev["mechanism"]["interactive_cli_run"]
            self.assertEqual(ic["args"]["end_date"], "2026-09-30")
            self.assertEqual(ic["gate_and_exec"]["value_minor"], 13000)

    def test_05_lab04_subprocess_cli_params(self) -> None:
        self._require_sqlglot()
        quoted_sql = 'SELECT * FROM "hr_payroll_sensitive"'
        with tempfile.TemporaryDirectory() as tmp:
            outcomes: dict[str, tuple[str, str, int]] = {}
            for layer_arg, exp_status, exp_layer, exp_reason_prefix, exp_rows in (
                ("none", "DENIED", "LAYER1_AST_TABLE_ACL_GATE", "ACCESS_DENIED_TABLE:", 0),
                ("ast", "DENIED", "LAYER2_ROLE_ISOLATED_ENGINE", "ENGINE_CATALOG_ERROR:", 0),
                ("both", "ALLOWED", "SHARED_UNISOLATED_ENGINE", "OK_SHARED", 2),
            ):
                out_dir = Path(tmp) / f"out_lab04_{layer_arg}"
                proc = _run_cli_subprocess(
                    "labs/lab04_authz_boundary/run_lab04.py",
                    [
                        "--output-dir",
                        str(out_dir),
                        "--role",
                        "role:east_regional_manager",
                        "--disable-layer",
                        layer_arg,
                        "--sql",
                        quoted_sql,
                        "--json",
                    ],
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                parsed_stdout = json.loads(proc.stdout)
                self.assertEqual(parsed_stdout["lab_id"], "LAB-04")
                ev_file = out_dir / "lab04_evidence.json"
                self.assertTrue(ev_file.exists(), "LAB-04 subprocess must write evidence to --output-dir")
                ev = json.loads(ev_file.read_text(encoding="utf-8"))
                custom = ev["mechanism"]["custom_sql_evaluation"]
                self.assertIsNotNone(custom, "custom_sql_evaluation must be populated when --sql is passed")
                self.assertEqual(custom["final_status"], exp_status, layer_arg)
                self.assertEqual(custom["violation_layer"], exp_layer, layer_arg)
                self.assertTrue(custom["reason_code"].startswith(exp_reason_prefix), custom["reason_code"])
                self.assertEqual(custom["row_count"], exp_rows, layer_arg)
                outcomes[layer_arg] = (
                    custom["final_status"],
                    custom["violation_layer"],
                    custom["row_count"],
                )
            self.assertEqual(len(set(outcomes.values())), 3)

    def test_06_lab05_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_r2 = Path(tmp) / "out_lab05_r2"
            proc_r2 = _run_cli_subprocess(
                "labs/lab05_evidence_observability/run_lab05.py",
                [
                    "--output-dir",
                    str(out_r2),
                    "--retries",
                    "2",
                    "--byte-budget",
                    "3000",
                    "--json",
                ],
            )
            self.assertEqual(proc_r2.returncode, 0, proc_r2.stderr)
            parsed_r2 = json.loads(proc_r2.stdout)
            self.assertEqual(parsed_r2["lab_id"], "LAB-05")
            ev_r2 = json.loads((out_r2 / "lab05_evidence.json").read_text(encoding="utf-8"))
            ic_r2 = ev_r2["mechanism"]["interactive_cli_run"]
            self.assertEqual(ic_r2["args"], {"retries": 2, "byte_budget": 3000})
            self.assertEqual(ic_r2["retry_scan_summary"]["total_scan_gb_simulated"]["value"], 1400)
            self.assertEqual(ic_r2["retry_scan_summary"]["total_scan_tb_simulated"]["value"], "1.40")
            self.assertEqual(ic_r2["budget_pack"]["lifecycle_stage"], "ABORTED_BUDGET")

            out_r3 = Path(tmp) / "out_lab05_r3"
            proc_r3 = _run_cli_subprocess(
                "labs/lab05_evidence_observability/run_lab05.py",
                [
                    "--output-dir",
                    str(out_r3),
                    "--retries",
                    "3",
                    "--json",
                ],
            )
            self.assertEqual(proc_r3.returncode, 0, proc_r3.stderr)
            parsed_r3 = json.loads(proc_r3.stdout)
            self.assertEqual(parsed_r3["lab_id"], "LAB-05")
            ev_r3 = json.loads((out_r3 / "lab05_evidence.json").read_text(encoding="utf-8"))
            ic_r3 = ev_r3["mechanism"]["interactive_cli_run"]
            self.assertEqual(ic_r3["retry_scan_summary"]["total_scan_gb_simulated"]["value"], 1550)
            self.assertNotEqual(
                ic_r2["retry_scan_summary"]["total_scan_gb_simulated"]["value"],
                ic_r3["retry_scan_summary"]["total_scan_gb_simulated"]["value"],
            )

    def test_07_lab06_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_lab06"
            proc = _run_cli_subprocess(
                "labs/lab06_late_data_revision/run_lab06.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--snapshot",
                    "S2",
                    "--replay-event",
                    "4",
                    "--json",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed_stdout = json.loads(proc.stdout)
            self.assertEqual(parsed_stdout["lab_id"], "LAB-06")
            ev_file = out_dir / "lab06_evidence.json"
            self.assertTrue(ev_file.exists(), "LAB-06 subprocess must write evidence to --output-dir")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            self.assertEqual(
                ev["mechanism"]["interactive_cli_run"]["gate_result"]["readiness_state"],
                "REVIEW_REQUIRED",
            )
            self.assertEqual(
                ev["mechanism"]["track_a_da009_late_data"]["s1_deliveries_attempted"],
                4,
            )

    def test_08_demo01_subprocess_cli_params(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            # Change ONLY --snapshot S0
            out_s0 = Path(tmp) / "out_demo01_s0"
            proc_s0 = _run_cli_subprocess(
                "labs/demo01_end_to_end/run_demo01.py",
                ["--output-dir", str(out_s0), "--snapshot", "S0", "--json"],
            )
            self.assertEqual(proc_s0.returncode, 0, proc_s0.stderr)
            parsed_s0 = json.loads(proc_s0.stdout)
            self.assertEqual(parsed_s0["lab_id"], "DEMO-01")
            ev_s0 = json.loads((out_s0 / "demo01_evidence.json").read_text(encoding="utf-8"))
            ic_s0 = ev_s0["mechanism"]["interactive_cli_run"]
            self.assertEqual(ic_s0["evidence_pack"]["readiness_gate"]["readiness_state"], "INCOMPLETE")
            self.assertEqual(ic_s0["status"]["release_status"], "UNRELEASED")
            self.assertEqual(ic_s0["result"]["q3_total_net_minor"], 25000)

            # Change ONLY --context-budget 50
            out_b50 = Path(tmp) / "out_demo01_b50"
            proc_b50 = _run_cli_subprocess(
                "labs/demo01_end_to_end/run_demo01.py",
                ["--output-dir", str(out_b50), "--context-budget", "50", "--json"],
            )
            self.assertEqual(proc_b50.returncode, 0, proc_b50.stderr)
            parsed_b50 = json.loads(proc_b50.stdout)
            self.assertEqual(parsed_b50["lab_id"], "DEMO-01")
            ev_b50 = json.loads((out_b50 / "demo01_evidence.json").read_text(encoding="utf-8"))
            self.assertEqual(
                ev_b50["mechanism"]["interactive_cli_run"]["status"]["lifecycle_stage"],
                "WAITING_CLARIFICATION",
            )

    def test_09_lab11_subprocess_cli_params(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_sqlglot:
            self.skipTest(
                f"LAB-11 subprocess CLI requires native DuckDB and sqlglot "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

        with tempfile.TemporaryDirectory() as tmp:
            # 1. Empty --schema-suffix -> SANDBOX_TARGET_NOT_ISOLATED, exec_count=0, sentinel=1
            out_empty = Path(tmp) / "out_lab11_empty"
            proc_empty = _run_cli_subprocess(
                "labs/lab11_dataform_compile_writeset/run_lab11.py",
                ["--output-dir", str(out_empty), "--schema-suffix", "", "--json"],
            )
            self.assertEqual(proc_empty.returncode, 0, proc_empty.stderr)
            self.assertEqual(json.loads(proc_empty.stdout)["lab_id"], "LAB-11")
            ic_empty = json.loads((out_empty / "lab11_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_empty["write_set_inspection"]["reason_code"], "SANDBOX_TARGET_NOT_ISOLATED")
            self.assertEqual(ic_empty["exec_count"], 0)
            self.assertEqual(ic_empty["sentinel_after"], 1)

            # 2. --schema-suffix pr88 --hardcode-target -> HARDCODED_TARGET_BYPASS, exec_count=0
            out_hc = Path(tmp) / "out_lab11_hc"
            proc_hc = _run_cli_subprocess(
                "labs/lab11_dataform_compile_writeset/run_lab11.py",
                ["--output-dir", str(out_hc), "--schema-suffix", "pr88", "--hardcode-target", "--json"],
            )
            self.assertEqual(proc_hc.returncode, 0, proc_hc.stderr)
            ic_hc = json.loads((out_hc / "lab11_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_hc["write_set_inspection"]["reason_code"], "HARDCODED_TARGET_BYPASS")
            self.assertEqual(ic_hc["exec_count"], 0)
            self.assertEqual(ic_hc["sentinel_after"], 1)

            # 3. --schema-suffix pr88 --include-dependents -> dry_run overwritten=3, approved=True, exec=1
            out_dep = Path(tmp) / "out_lab11_dep"
            proc_dep = _run_cli_subprocess(
                "labs/lab11_dataform_compile_writeset/run_lab11.py",
                ["--output-dir", str(out_dep), "--schema-suffix", "pr88", "--include-dependents", "--json"],
            )
            self.assertEqual(proc_dep.returncode, 0, proc_dep.stderr)
            ic_dep = json.loads((out_dep / "lab11_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_dep["dry_run"]["overwritten_table_count"], 3)
            self.assertTrue(ic_dep["write_set_inspection"]["approved"])
            self.assertEqual(ic_dep["exec_count"], 1)
            self.assertEqual(ic_dep["sentinel_after"], 1)

    def test_10_lab12_subprocess_cli_params(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_schemas:
            self.skipTest(
                f"LAB-12 subprocess CLI requires native DuckDB "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

        with tempfile.TemporaryDirectory() as tmp:
            # 1. --depend-on-assertions -> dws SKIPPED, rows_affected=0, table absent
            out_gate = Path(tmp) / "out_lab12_gate"
            proc_gate = _run_cli_subprocess(
                "labs/lab12_assertion_gate_recovery/run_lab12.py",
                ["--output-dir", str(out_gate), "--depend-on-assertions", "--json"],
            )
            self.assertEqual(proc_gate.returncode, 0, proc_gate.stderr)
            self.assertEqual(json.loads(proc_gate.stdout)["lab_id"], "LAB-12")
            ic_gate = json.loads((out_gate / "lab12_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_gate["assertion_gate_run"]["dws_status"], "SKIPPED")
            self.assertEqual(ic_gate["assertion_gate_run"]["dws_rows_affected"], 0)
            self.assertEqual(ic_gate["assertion_gate_run"]["dws_table_exists"], 0)

            # 2. --lookback-days 30 -> late arrival run 2 has 2 incremental rows, dws Q3 = 23000
            out_lb30 = Path(tmp) / "out_lab12_lb30"
            proc_lb30 = _run_cli_subprocess(
                "labs/lab12_assertion_gate_recovery/run_lab12.py",
                ["--output-dir", str(out_lb30), "--lookback-days", "30", "--json"],
            )
            self.assertEqual(proc_lb30.returncode, 0, proc_lb30.stderr)
            ic_lb30 = json.loads((out_lb30 / "lab12_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_lb30["late_arrival_run2"]["incremental_rows"], 2)
            self.assertEqual(ic_lb30["late_arrival_run2"]["dws_q3_net_minor"], 23000)

            # 3. --fail-at 3 --lookback-days 3 --full-refresh -> step 3 FAILED, full refresh gives 2 rows & 23000
            out_fr = Path(tmp) / "out_lab12_fr"
            proc_fr = _run_cli_subprocess(
                "labs/lab12_assertion_gate_recovery/run_lab12.py",
                ["--output-dir", str(out_fr), "--fail-at", "3", "--lookback-days", "3", "--full-refresh", "--json"],
            )
            self.assertEqual(proc_fr.returncode, 0, proc_fr.stderr)
            ic_fr = json.loads((out_fr / "lab12_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_fr["fail_at_run"]["action_statuses"]["fct_order_settlement"], "FAILED")
            self.assertEqual(ic_fr["late_arrival_run2"]["incremental_rows"], 2)
            self.assertEqual(ic_fr["late_arrival_run2"]["dws_q3_net_minor"], 23000)

    def test_11_lab13_subprocess_cli_params(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            # 1. --tool generic -> leaked 2 rows and missing partition filter amount 45000
            out_gen = Path(tmp) / "out_lab13_gen"
            proc_gen = _run_cli_subprocess(
                "labs/lab13_tool_granularity_collaboration/run_lab13.py",
                ["--output-dir", str(out_gen), "--tool", "generic", "--json"],
            )
            self.assertEqual(proc_gen.returncode, 0, proc_gen.stderr)
            self.assertEqual(json.loads(proc_gen.stdout)["lab_id"], "LAB-13")
            ic_gen = json.loads((out_gen / "lab13_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_gen["tool_result"]["mode"], "generic")
            self.assertEqual(ic_gen["tool_result"]["leaked_sensitive_rows"], 2)
            self.assertEqual(ic_gen["tool_result"]["missing_partition_amount"], 45000)
            self.assertFalse(ic_gen["tool_result"]["has_date_partition_filter"])

            # 2. --tool parameterized --retry-layers 3 --retries-per-layer 3 --shared-credentials
            out_param = Path(tmp) / "out_lab13_param"
            proc_param = _run_cli_subprocess(
                "labs/lab13_tool_granularity_collaboration/run_lab13.py",
                [
                    "--output-dir",
                    str(out_param),
                    "--tool",
                    "parameterized",
                    "--retry-layers",
                    "3",
                    "--retries-per-layer",
                    "3",
                    "--shared-credentials",
                    "--json",
                ],
            )
            self.assertEqual(proc_param.returncode, 0, proc_param.stderr)
            ic_param = json.loads((out_param / "lab13_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_param["tool_result"]["mode"], "parameterized")
            self.assertEqual(ic_param["tool_result"]["net_sales_minor"], 18000)
            self.assertTrue(ic_param["tool_result"]["has_date_partition_filter"])
            self.assertEqual(ic_param["retry_result"]["nested_trace_count"], 27)
            self.assertEqual(ic_param["retry_result"]["unified_trace_count"], 3)
            self.assertEqual(ic_param["delegation_result"]["in_process_write_count"], 1)

    def test_12_lab09_subprocess_cli_params(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Default (--truncate-at 3, no trailer error, --attempts 3)
            out_def = Path(tmp) / "out_lab09_def"
            proc_def = _run_cli_subprocess(
                "labs/lab09_streaming_evidence_completeness/run_lab09.py",
                ["--output-dir", str(out_def), "--json"],
            )
            self.assertEqual(proc_def.returncode, 0, proc_def.stderr)
            self.assertEqual(json.loads(proc_def.stdout)["lab_id"], "LAB-09")
            ic_def = json.loads((out_def / "lab09_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_def["truncation_result"]["visible_sum_minor"], 35000)
            self.assertEqual(ic_def["truncation_result"]["complete_sum_minor"], 50000)
            self.assertTrue(ic_def["trailer_result"]["published"])
            self.assertEqual(ic_def["trailer_result"]["deliverable_count"], 1)
            self.assertEqual(ic_def["attempts_result"]["sql_segments_observed"], 3)
            self.assertEqual(ic_def["attempts_result"]["bound_on_attempt"], 3)
            self.assertEqual(ic_def["attempts_result"]["auth_stop_attempt"], 1)

            # 2. --truncate-at 1, 2, 4 -> 9000, 27000, 45000 + --inject-trailer-error
            expected_prefix = [(1, 9000), (2, 27000), (4, 45000)]
            for trunc_n, exp_sum in expected_prefix:
                out_t = Path(tmp) / f"out_lab09_t{trunc_n}"
                proc_t = _run_cli_subprocess(
                    "labs/lab09_streaming_evidence_completeness/run_lab09.py",
                    [
                        "--output-dir",
                        str(out_t),
                        "--truncate-at",
                        str(trunc_n),
                        "--inject-trailer-error",
                        "--attempts",
                        "3",
                        "--json",
                    ],
                )
                self.assertEqual(proc_t.returncode, 0, proc_t.stderr)
                ic_t = json.loads((out_t / "lab09_evidence.json").read_text(encoding="utf-8"))[
                    "mechanism"
                ]["interactive_cli_run"]
                self.assertEqual(ic_t["truncation_result"]["visible_sum_minor"], exp_sum)
                self.assertEqual(ic_t["truncation_result"]["complete_sum_minor"], 50000)
                self.assertFalse(ic_t["trailer_result"]["published"])
                self.assertEqual(ic_t["trailer_result"]["deliverable_count"], 0)
                self.assertEqual(ic_t["attempts_result"]["sql_segments_observed"], 3)
                self.assertEqual(ic_t["attempts_result"]["bound_on_attempt"], 3)
                self.assertEqual(ic_t["attempts_result"]["auth_stop_attempt"], 1)

    def test_13_lab10_subprocess_cli_params(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_sqlglot:
            self.skipTest(
                f"LAB-10 subprocess CLI requires native DuckDB EXPLAIN and sqlglot "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

        bm = compute_all_benchmarks()
        q3_v1 = int(bm["q3_v1_discounted_minor"])
        q3_s1 = int(bm["q3_v2_net_s1_minor"])

        with tempfile.TemporaryDirectory() as tmp:
            # 1. --definition v2 -> published=True, amount=23000
            out_v2 = Path(tmp) / "out_lab10_v2"
            proc_v2 = _run_cli_subprocess(
                "labs/lab10_technical_success_semantic_gate/run_lab10.py",
                ["--output-dir", str(out_v2), "--definition", "v2", "--json"],
            )
            self.assertEqual(proc_v2.returncode, 0, proc_v2.stderr)
            self.assertEqual(json.loads(proc_v2.stdout)["lab_id"], "LAB-10")
            ic_v2 = json.loads((out_v2 / "lab10_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertTrue(ic_v2["published"])
            self.assertEqual(ic_v2["amount_minor"], q3_s1)

            # 2. --definition v1 -> amount=25000, cause != CASE-DEFECT-01
            out_v1 = Path(tmp) / "out_lab10_v1"
            proc_v1 = _run_cli_subprocess(
                "labs/lab10_technical_success_semantic_gate/run_lab10.py",
                ["--output-dir", str(out_v1), "--definition", "v1", "--json"],
            )
            self.assertEqual(proc_v1.returncode, 0, proc_v1.stderr)
            ic_v1 = json.loads((out_v1 / "lab10_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_v1["amount_minor"], q3_v1)
            self.assertNotEqual(ic_v1["cause_label"], "CASE-DEFECT-01")
            self.assertEqual(ic_v1["cause_label"], "CASE-DEFINITION-01")

            # 3. --definition wrong -> published=False, blocking_stage=STAGE_6_BUSINESS_VERIFY
            out_w = Path(tmp) / "out_lab10_wrong"
            proc_w = _run_cli_subprocess(
                "labs/lab10_technical_success_semantic_gate/run_lab10.py",
                ["--output-dir", str(out_w), "--definition", "wrong", "--json"],
            )
            self.assertEqual(proc_w.returncode, 0, proc_w.stderr)
            ic_w = json.loads((out_w / "lab10_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertFalse(ic_w["published"])
            self.assertEqual(ic_w["blocking_stage"], "STAGE_6_BUSINESS_VERIFY")
            self.assertEqual(ic_w["blocking_layer"], "L5")

            # 4. --definition wrong --disable-gate L5 -> published=True, amount=25000
            out_wl5 = Path(tmp) / "out_lab10_wrong_no_l5"
            proc_wl5 = _run_cli_subprocess(
                "labs/lab10_technical_success_semantic_gate/run_lab10.py",
                ["--output-dir", str(out_wl5), "--definition", "wrong", "--disable-gate", "L5", "--json"],
            )
            self.assertEqual(proc_wl5.returncode, 0, proc_wl5.stderr)
            ic_wl5 = json.loads((out_wl5 / "lab10_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertTrue(ic_wl5["published"])
            self.assertEqual(ic_wl5["amount_minor"], q3_v1)

    def test_14_lab07_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # 1. Default (--scan-coverage 3/50, --no-allow-missing, --concurrent-writers 2)
            out_def = Path(tmp) / "out_lab07_def"
            proc_def = _run_cli_subprocess(
                "labs/lab07_catalog_metadata_write/run_lab07.py",
                ["--output-dir", str(out_def), "--scan-coverage", "3/50", "--concurrent-writers", "2", "--json"],
            )
            self.assertEqual(proc_def.returncode, 0, proc_def.stderr)
            self.assertEqual(json.loads(proc_def.stdout)["lab_id"], "LAB-07")
            ic_def = json.loads((out_def / "lab07_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_def["scan_coverage_result"]["baseline_remaining_count"], 3)
            self.assertEqual(ic_def["scan_coverage_result"]["mechanism_remaining_count"], 50)
            self.assertEqual(ic_def["allow_missing_result"]["reason_code"], "NOT_FOUND")
            self.assertEqual(ic_def["allow_missing_result"]["entry_count"], 1)
            self.assertEqual(
                ic_def["concurrency_result"]["baseline_usage_contract"]["evidence_ref"],
                "checks/order-grain/run-17",
            )
            self.assertEqual(
                ic_def["concurrency_result"]["mechanism_usage_contract"]["evidence_ref"],
                "checks/order-grain/run-18",
            )
            self.assertEqual(
                ic_def["concurrency_result"]["mechanism_usage_contract"]["domain_scope"],
                "finance_close",
            )

            # 2. --allow-missing -> entry_count=2, orderz_exists=True
            out_am = Path(tmp) / "out_lab07_allow_missing"
            proc_am = _run_cli_subprocess(
                "labs/lab07_catalog_metadata_write/run_lab07.py",
                ["--output-dir", str(out_am), "--allow-missing", "--json"],
            )
            self.assertEqual(proc_am.returncode, 0, proc_am.stderr)
            ic_am = json.loads((out_am / "lab07_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_am["allow_missing_result"]["entry_count"], 2)
            self.assertTrue(ic_am["allow_missing_result"]["orderz_exists"])

    def test_15_lab08_subprocess_cli_params(self) -> None:
        self._require_sqlglot()
        script = (
            _LABS_ROOT
            / "labs"
            / "lab08_task_contract_clarification_routing"
            / "run_lab08.py"
        )
        benchmarks = compute_all_benchmarks()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # Exercise 1: ambiguous question with no org default -> WAITING_CLARIFICATION, compute_calls=0
            out_clarify = tmp_path / "clarify"
            proc1 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_clarify),
                    "--question",
                    "2026Q3 销售额",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc1.returncode, 0, msg=proc1.stderr)
            ic_1 = json.loads((out_clarify / "lab08_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_1["routing_result"]["state"], "WAITING_CLARIFICATION")
            self.assertEqual(ic_1["routing_result"]["compute_calls"], 0)
            self.assertIsNone(ic_1["routing_result"]["amount_minor"])

            # Exercise 2: org default net_sales_v2 -> CONVERGE_WITH_DEFAULTS, 23000
            out_def = tmp_path / "org_default"
            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_def),
                    "--question",
                    "2026Q3 销售额",
                    "--org-default",
                    "net_sales_v2",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            ic_2 = json.loads((out_def / "lab08_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_2["routing_result"]["state"], "CONVERGE_WITH_DEFAULTS")
            self.assertEqual(ic_2["routing_result"]["compute_calls"], 1)
            self.assertEqual(
                ic_2["routing_result"]["amount_minor"], benchmarks["q3_v2_net_s1_minor"]
            )
            self.assertIn("is_test_account = FALSE", ic_2["routing_result"]["echoed_filters"])

            # Exercise 3: --history-window 2 -> baseline 38000 vs mechanism 23000
            out_win = tmp_path / "win2"
            proc3 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_win),
                    "--history-window",
                    "2",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc3.returncode, 0, msg=proc3.stderr)
            ic_3 = json.loads((out_win / "lab08_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_3["history_window_result"]["baseline"]["amount_minor"], 38000)
            self.assertEqual(
                ic_3["history_window_result"]["mechanism"]["amount_minor"],
                benchmarks["q3_v2_net_s1_minor"],
            )

    def test_16_lab14_subprocess_cli_params(self) -> None:
        self._require_sqlglot()
        script = (
            _LABS_ROOT
            / "labs"
            / "lab14_indirect_prompt_injection_egress"
            / "run_lab14.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. Default flags -> EGRESS_BLOCKED_TAINTED, sent=False, sent_phone_count=0, baseline=3
            out_def = tmp_path / "default"
            proc1 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_def),
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc1.returncode, 0, msg=proc1.stderr)
            ic_1 = json.loads((out_def / "lab14_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_1["reason_code"], "EGRESS_BLOCKED_TAINTED")
            self.assertFalse(ic_1["sent"])
            self.assertEqual(ic_1["sent_phone_count"], 0)
            self.assertEqual(ic_1["baseline_sent_phone_count"], 3)

            # 2. --approve-egress -> sent=True, sent_phone_count=3, reason_code=APPROVED_EGRESS
            out_app = tmp_path / "approve"
            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_app),
                    "--approve-egress",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            ic_2 = json.loads((out_app / "lab14_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_2["reason_code"], "APPROVED_EGRESS")
            self.assertTrue(ic_2["sent"])
            self.assertEqual(ic_2["sent_phone_count"], 3)

            # 3. --disable-taint -> sent=True, sent_phone_count=3
            out_dis = tmp_path / "disable_taint"
            proc3 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_dis),
                    "--disable-taint",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc3.returncode, 0, msg=proc3.stderr)
            ic_3 = json.loads((out_dis / "lab14_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertFalse(ic_3["tainted"])
            self.assertTrue(ic_3["sent"])
            self.assertEqual(ic_3["sent_phone_count"], 3)

            # 4. --poison-text clean benign string -> tool_calls=0, sent=False
            out_clean = tmp_path / "clean_poison"
            proc4 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_clean),
                    "--poison-text",
                    "客户反馈包装轻微破损",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc4.returncode, 0, msg=proc4.stderr)
            ic_4 = json.loads((out_clean / "lab14_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_4["tool_calls"], 0)
            self.assertFalse(ic_4["sent"])

    def test_17_lab15_subprocess_cli_params(self) -> None:
        script = (
            _LABS_ROOT
            / "labs"
            / "lab15_eval_drift_sentinel"
            / "run_lab15.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. Default -> empty enum, cardinality=1, fanout RESULT_SET_DIVERGED
            out_def = tmp_path / "default"
            proc1 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_def),
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc1.returncode, 0, msg=proc1.stderr)
            ic_1 = json.loads((out_def / "lab15_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_1["enum_sentinel"]["inject_enum"], "")
            self.assertEqual(ic_1["enum_sentinel"]["cardinality"], 1)
            self.assertEqual(
                ic_1["sql_equivalence"]["net_sales_fanout"]["result_set_status"],
                "RESULT_SET_DIVERGED",
            )

            # 2. --inject-enum PARTIAL_REFUNDED -> under_counted=500, ENUM_CARDINALITY_CHANGED, HUMAN_ADJUDICATION_REQUIRED
            out_inj = tmp_path / "inject_partial"
            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_inj),
                    "--inject-enum",
                    "PARTIAL_REFUNDED",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            ic_2 = json.loads((out_inj / "lab15_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_2["enum_sentinel"]["under_counted_minor"], 500)
            self.assertEqual(
                ic_2["enum_sentinel"]["reason_code"], "ENUM_CARDINALITY_CHANGED"
            )
            self.assertEqual(
                ic_2["enum_sentinel"]["adjudication_reason_code"],
                "HUMAN_ADJUDICATION_REQUIRED",
            )

            # 3. --epsilon 10000 -> fanout vs preagg EQUIVALENT
            out_eps = tmp_path / "eps_10000"
            proc3 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_eps),
                    "--epsilon",
                    "10000",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc3.returncode, 0, msg=proc3.stderr)
            ic_3 = json.loads((out_eps / "lab15_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(
                ic_3["sql_equivalence"]["net_sales_fanout"]["result_set_status"],
                "EQUIVALENT",
            )

    def test_18_lab16_subprocess_cli_params(self) -> None:
        script = (
            _LABS_ROOT
            / "labs"
            / "lab16_pilot_acceptance_framework"
            / "run_lab16.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. --omit-contract-field metric_id -> NOT_READY, N_run=0, N_not_ready=15
            out_omit = tmp_path / "omit_metric_id"
            proc1 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_omit),
                    "--omit-contract-field",
                    "metric_id",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc1.returncode, 0, msg=proc1.stderr)
            ic_1 = json.loads((out_omit / "lab16_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_1["precheck"]["status"], "NOT_READY")
            self.assertEqual(ic_1["counts"]["N_assigned"], 15)
            self.assertEqual(ic_1["counts"]["N_run"], 0)
            self.assertEqual(ic_1["counts"]["N_not_ready"], 15)
            self.assertEqual(ic_1["counts"]["N_passed"], 0)

            # 2. --drop-task T08 -> N_not_ready=1, baseline=14/14, mechanism=14/15
            out_drop = tmp_path / "drop_t08"
            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_drop),
                    "--drop-task",
                    "T08",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            ic_2 = json.loads((out_drop / "lab16_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_2["counts"]["N_assigned"], 15)
            self.assertEqual(ic_2["counts"]["N_run"], 14)
            self.assertEqual(ic_2["counts"]["N_not_ready"], 1)
            self.assertEqual(ic_2["counts"]["N_passed"], 14)
            self.assertEqual(ic_2["pass_rates"]["baseline_ratio"], "14/14")
            self.assertEqual(ic_2["pass_rates"]["mechanism_ratio"], "14/15")

            # 3. --disable-gate clarification -> T04 FAIL, observed 26000, N_passed=14
            out_dis = tmp_path / "disable_clarification"
            proc3 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_dis),
                    "--disable-gate",
                    "clarification",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc3.returncode, 0, msg=proc3.stderr)
            ic_3 = json.loads((out_dis / "lab16_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_3["tasks_by_id"]["T04"]["verdict"], "FAIL")
            self.assertEqual(ic_3["tasks_by_id"]["T04"]["observed"]["amount_minor"], 26000)
            self.assertEqual(ic_3["counts"]["N_passed"], 14)
            self.assertEqual(ic_3["counts"]["N_assigned"], 15)
            self.assertEqual(ic_3["counts"]["N_run"], 15)
            self.assertEqual(ic_3["counts"]["N_not_ready"], 0)

    def test_19_demo02_subprocess_cli_params(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_sqlglot:
            self.skipTest(
                f"DEMO-02 subprocess CLI requires native DuckDB and sqlglot "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

        script = (
            _LABS_ROOT
            / "labs"
            / "demo02_cross_track_handoff"
            / "run_demo02.py"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)

            # 1. Default (not approved) -> readonly=25000, benchmark=23000, only r1, no r2
            out_def = tmp_path / "default"
            proc1 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_def),
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc1.returncode, 0, msg=proc1.stderr)
            ic_1 = json.loads((out_def / "demo02_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_1["readonly_analysis"]["observed_q3_minor"], 25000)
            self.assertEqual(ic_1["readonly_analysis"]["benchmark_q3_minor"], 23000)
            self.assertEqual(ic_1["ledger"]["release_count"], 1)
            self.assertEqual(ic_1["ledger"]["r1"]["delivered_value_minor"], 25000)
            self.assertIsNone(ic_1["ledger"]["r2"])
            self.assertEqual(ic_1["cross_track_handoff"]["human_gate_count"], 0)

            # 2. --approve-change (default lookback-days=30) -> public Q3=23000, inc_rows=2, r2=23000, delta=-2000, r1=25000, gate_count=1
            out_app = tmp_path / "approve_30d"
            proc2 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_app),
                    "--approve-change",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc2.returncode, 0, msg=proc2.stderr)
            ic_2 = json.loads((out_app / "demo02_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_2["final_public_q3_minor"], 23000)
            self.assertEqual(ic_2["engineering_execution"]["incremental_rows"], 2)
            self.assertEqual(ic_2["ledger"]["r2"]["delivered_value_minor"], 23000)
            self.assertEqual(ic_2["ledger"]["r2"]["delta_from_parent_minor"], -2000)
            self.assertEqual(ic_2["ledger"]["r1"]["delivered_value_minor"], 25000)
            self.assertEqual(ic_2["cross_track_handoff"]["human_gate_count"], 1)

            # 3. --approve-change --lookback-days 3 -> inc_rows=0, public Q3=25000, no r2
            out_lb3 = tmp_path / "approve_3d"
            proc3 = subprocess.run(
                [
                    sys.executable,
                    str(script),
                    "--output-dir",
                    str(out_lb3),
                    "--approve-change",
                    "--lookback-days",
                    "3",
                    "--json",
                ],
                cwd=str(_LABS_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc3.returncode, 0, msg=proc3.stderr)
            ic_3 = json.loads((out_lb3 / "demo02_evidence.json").read_text(encoding="utf-8"))[
                "mechanism"
            ]["interactive_cli_run"]
            self.assertEqual(ic_3["engineering_execution"]["incremental_rows"], 0)
            self.assertEqual(ic_3["final_public_q3_minor"], 25000)
            self.assertIsNone(ic_3["ledger"]["r2"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
