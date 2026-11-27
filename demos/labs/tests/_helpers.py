"""Shared test helpers for counterfactual assertions and dual-engine matrix runs (WI-05)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Type
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.lab_base import BaseLab  # noqa: E402


def skip_if_native_unavailable(testcase: unittest.TestCase) -> None:
    """Skip a native-only test cleanly when native duckdb is absent."""
    if detect_engine("auto").engine_mode != "native":
        testcase.skipTest("Native DuckDB not available in this Python environment")


def assert_counterfactual_divergence(
    testcase: unittest.TestCase,
    *,
    governed_value: Any,
    counterfactual_value: Any,
    expected_governed: Any,
    expected_counterfactual: Any = None,
    msg: str = "",
) -> None:
    """Assert both that the mechanism hits the oracle and disabling it diverges."""
    prefix = f"{msg}: " if msg else ""
    testcase.assertEqual(
        governed_value,
        expected_governed,
        f"{prefix}governed mechanism should equal {expected_governed!r}, got {governed_value!r}",
    )
    testcase.assertNotEqual(
        counterfactual_value,
        expected_governed,
        f"{prefix}counterfactual (mechanism disabled) unexpectedly still equals {expected_governed!r}; "
        "experiment does not prove mechanism necessity",
    )
    if expected_counterfactual is not None:
        testcase.assertEqual(
            counterfactual_value,
            expected_counterfactual,
            f"{prefix}counterfactual value expected {expected_counterfactual!r}, got {counterfactual_value!r}",
        )


def assert_counterfactual_gate_bypass(
    testcase: unittest.TestCase,
    *,
    governed_blocked: bool,
    counterfactual_blocked: bool,
    msg: str = "",
) -> None:
    """Assert a gate blocks when enabled and fails to block when disabled."""
    prefix = f"{msg}: " if msg else ""
    testcase.assertTrue(governed_blocked, f"{prefix}governed gate must block the violation")
    testcase.assertFalse(
        counterfactual_blocked,
        f"{prefix}counterfactual with gate disabled must demonstrate bypass/leak",
    )


def assert_report_passed(testcase: unittest.TestCase, report: Dict[str, Any]) -> None:
    """Verify report PASS status and that every recorded assertion actually passed."""
    testcase.assertEqual(report.get("status"), "PASS")
    testcase.assertTrue(report.get("all_assertions_passed"))
    assertions = report.get("assertions", [])
    testcase.assertGreater(len(assertions), 0)
    for item in assertions:
        testcase.assertTrue(
            item["passed"],
            f"Assertion {item['name']!r} failed: actual={item['actual']!r} expected={item['expected']!r}",
        )


def run_lab_across_available_engines(
    lab_cls: Type[BaseLab],
    *,
    argv: Optional[Sequence[str]] = None,
    modes: Iterable[str] = ("native", "compat"),
) -> List[Tuple[str, Dict[str, Any]]]:
    """Execute a BaseLab subclass under each available mode in the requested list."""
    results: List[Tuple[str, Dict[str, Any]]] = []
    auto_caps = detect_engine("auto")
    for mode in modes:
        if mode == "native" and auto_caps.engine_mode != "native":
            continue
        with tempfile.TemporaryDirectory(prefix=f"{lab_cls.lab_id.lower()}_{mode}_") as tmp:
            rep = lab_cls().run(output_dir=tmp, engine=mode, argv=argv)
            results.append((mode, rep))
    return results
