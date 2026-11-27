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
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_lab04"
            proc = _run_cli_subprocess(
                "labs/lab04_authz_boundary/run_lab04.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--role",
                    "role:east_regional_manager",
                    "--disable-layer",
                    "both",
                    "--sql",
                    "SELECT 1 AS ok_probe",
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
            self.assertEqual(custom["final_status"], "ALLOWED")
            self.assertEqual(custom["row_count"], 1)

    def test_06_lab05_subprocess_cli_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out_lab05"
            proc = _run_cli_subprocess(
                "labs/lab05_evidence_observability/run_lab05.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--retries",
                    "2",
                    "--byte-budget",
                    "3000",
                    "--json",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed_stdout = json.loads(proc.stdout)
            self.assertEqual(parsed_stdout["lab_id"], "LAB-05")
            ev_file = out_dir / "lab05_evidence.json"
            self.assertTrue(ev_file.exists(), "LAB-05 subprocess must write evidence to --output-dir")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            ic = ev["mechanism"]["interactive_cli_run"]
            self.assertEqual(ic["args"], {"retries": 2, "byte_budget": 3000})
            self.assertEqual(ic["budget_pack"]["lifecycle_stage"], "ABORTED_BUDGET")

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
            out_dir = Path(tmp) / "out_demo01"
            proc = _run_cli_subprocess(
                "labs/demo01_end_to_end/run_demo01.py",
                [
                    "--output-dir",
                    str(out_dir),
                    "--snapshot",
                    "S0",
                    "--context-budget",
                    "50",
                    "--json",
                ],
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            parsed_stdout = json.loads(proc.stdout)
            self.assertEqual(parsed_stdout["lab_id"], "DEMO-01")
            ev_file = out_dir / "demo01_evidence.json"
            self.assertTrue(ev_file.exists(), "DEMO-01 subprocess must write evidence to --output-dir")
            ev = json.loads(ev_file.read_text(encoding="utf-8"))
            self.assertEqual(
                ev["mechanism"]["interactive_cli_run"]["status"]["lifecycle_stage"],
                "WAITING_CLARIFICATION",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
