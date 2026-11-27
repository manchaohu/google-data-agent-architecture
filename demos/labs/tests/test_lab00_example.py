"""Tests for LAB-00 framework smoke example across engines (WI-04)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.engine import detect_engine  # noqa: E402
from labs.lab00_example.run_lab00 import Lab00Example  # noqa: E402


class TestLab00Example(unittest.TestCase):
    def test_01_compat_passes_and_cleans_tempdir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab00Example().run(output_dir=tmp, engine="compat")
            self.assertEqual(rep["status"], "PASS")
            self.assertTrue(rep["all_assertions_passed"])
            self.assertEqual(rep["baseline"]["delivered_value_minor"], 35000)
            self.assertEqual(rep["mechanism"]["delivered_value_minor"], 23000)
            self.assertTrue(rep["boundaries"]["readonly_write_blocked"])
            self.assertEqual(rep["mechanism"]["stub"]["marker"], "[STUB]")
            self.assertEqual(rep["mechanism"]["simulated_scan"]["marker"], "[SIMULATED]")

    def test_02_inject_fail_marks_fail_not_hardcoded_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab00Example().run(output_dir=tmp, engine="compat", argv=["--inject-fail"])
            self.assertEqual(rep["status"], "FAIL")
            self.assertFalse(rep["all_assertions_passed"])

    def test_03_native_duckdb_when_available(self) -> None:
        if detect_engine("auto").engine_mode != "native":
            self.skipTest("Native duckdb not installed in this Python environment")
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab00Example().run(output_dir=tmp, engine="native", argv=["--snapshot", "S0"])
            self.assertEqual(rep["status"], "PASS")
            self.assertEqual(rep["baseline"]["delivered_value_minor"], 25000)
            self.assertEqual(rep["mechanism"]["delivered_value_minor"], 25000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
