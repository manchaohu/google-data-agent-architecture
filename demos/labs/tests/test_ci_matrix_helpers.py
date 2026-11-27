"""Tests for WI-05 counterfactual helpers, CI matrix script, and SKIP semantics."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
_REPO_ROOT = _LABS_ROOT.parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import (  # noqa: E402
    assert_counterfactual_divergence,
    assert_counterfactual_gate_bypass,
    assert_report_passed,
    run_lab_across_available_engines,
)
from data_agent_labs.engine import detect_engine  # noqa: E402
from labs.lab00_example.run_lab00 import Lab00Example  # noqa: E402


class TestCIMatrixAndCounterfactualHelpers(unittest.TestCase):
    def test_01_counterfactual_divergence_helper_detects_non_causal_bug(self) -> None:
        assert_counterfactual_divergence(
            self,
            governed_value=23000,
            counterfactual_value=35000,
            expected_governed=23000,
            expected_counterfactual=35000,
        )
        with self.assertRaises(AssertionError):
            assert_counterfactual_divergence(
                self,
                governed_value=23000,
                counterfactual_value=23000,
                expected_governed=23000,
            )

    def test_02_counterfactual_gate_bypass_helper(self) -> None:
        assert_counterfactual_gate_bypass(
            self, governed_blocked=True, counterfactual_blocked=False
        )
        with self.assertRaises(AssertionError):
            assert_counterfactual_gate_bypass(
                self, governed_blocked=True, counterfactual_blocked=True
            )

    def test_03_run_lab_across_available_engines_and_assert_report(self) -> None:
        runs = run_lab_across_available_engines(Lab00Example)
        modes = [m for m, _ in runs]
        self.assertIn("compat", modes)
        if detect_engine("auto").engine_mode == "native":
            self.assertIn("native", modes)
        for _, rep in runs:
            assert_report_passed(self, rep)

    def test_04_ci_workflow_covers_os_and_engine_matrix(self) -> None:
        ci_file = _REPO_ROOT / ".github" / "workflows" / "labs-ci.yml"
        self.assertTrue(ci_file.exists(), "CI workflow file missing")
        content = ci_file.read_text(encoding="utf-8")
        self.assertIn("ubuntu-latest", content)
        self.assertIn("windows-latest", content)
        self.assertIn("native", content)
        self.assertIn("compat", content)
        self.assertIn("run_all.py --clean", content)
        self.assertIn("unittest discover -s tests -v", content)
        # M-9: CI must not bundle multiple commands in unguarded multi-line `run: |` blocks
        self.assertNotIn(
            "run: |",
            content,
            "CI must use single-command steps instead of multi-line `run: |` so Windows checks every exit code (M-9)",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
