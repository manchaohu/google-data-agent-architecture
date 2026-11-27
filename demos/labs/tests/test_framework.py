"""Unit tests for the shared companion-lab framework (WI-04)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import run_all  # noqa: E402
from data_agent_labs.contracts import mark_simulated, mark_stub  # noqa: E402
from data_agent_labs.engine import (  # noqa: E402
    build_warehouse_db,
    detect_engine,
    format_engine_banner,
)
from data_agent_labs.lab_base import BaseLab, LabContext, ManagedSQLiteConnection  # noqa: E402
from data_agent_labs.registry import LabSpec, list_labs  # noqa: E402


class _PassingDummyLab(BaseLab):
    lab_id = "DUMMY-PASS"
    title = "Dummy Pass"
    folder_name = "dummy_pass"

    def baseline(self, ctx: LabContext):
        return {"val": 1}

    def mechanism(self, ctx: LabContext):
        self.check("ok", 23000, 23000)
        return {"val": 23000}

    def boundaries(self, ctx: LabContext):
        return {"ok": True}


class _FailingDummyLab(BaseLab):
    lab_id = "DUMMY-FAIL"
    title = "Dummy Fail"
    folder_name = "dummy_fail"

    def baseline(self, ctx: LabContext):
        return {"val": 1}

    def mechanism(self, ctx: LabContext):
        self.check("intentionally_wrong", 25000, 23000)
        return {"val": 25000}

    def boundaries(self, ctx: LabContext):
        return {"ok": False}


class _NativeOnlyDummyLab(BaseLab):
    lab_id = "DUMMY-NATIVE"
    title = "Dummy Native Only"
    folder_name = "dummy_native"
    required_capabilities = ("native_duckdb",)

    def baseline(self, ctx: LabContext):
        return {}

    def mechanism(self, ctx: LabContext):
        self.check("native_ok", 1, 1)
        return {}

    def boundaries(self, ctx: LabContext):
        return {}


class TestFrameworkCore(unittest.TestCase):
    def test_01_registry_excludes_example_from_official(self) -> None:
        official_ids = [s.lab_id for s in list_labs(include_example=False)]
        all_ids = [s.lab_id for s in list_labs(include_example=True)]
        self.assertNotIn("LAB-00", official_ids)
        self.assertIn("LAB-00", all_ids)

    def test_02_markers_format_and_stub_naming(self) -> None:
        sim = mark_simulated("bytes", 1550, unit="GB")
        self.assertEqual(sim["marker"], "[SIMULATED]")
        self.assertTrue(sim["label"].startswith("[SIMULATED]"))

        stub = mark_stub("PlannerStub", {"sql": "SELECT 1"})
        self.assertEqual(stub["marker"], "[STUB]")
        self.assertTrue(stub["stub"].startswith("[STUB]"))

        with self.assertRaises(ValueError):
            mark_stub("BadNamePlanner", {})

    def test_03_fetch_dicts_identical_across_engines(self) -> None:
        caps_auto = detect_engine("auto")
        query = (
            "WITH r AS (SELECT line_id, SUM(refund_minor) AS refund_minor "
            "FROM sales_refunds WHERE refund_status = 'settled' GROUP BY line_id) "
            "SELECT s.line_id, s.sale_date, "
            "(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor "
            "FROM sales_orders s LEFT JOIN r ON s.line_id = r.line_id "
            "WHERE s.quarter = '2026Q3' AND s.status = 'paid' "
            "ORDER BY s.line_id"
        )
        with build_warehouse_db(":memory:", snapshot_id="S1", engine="compat") as c_compat:
            rows_compat = c_compat.execute_dicts(query)

        self.assertEqual(
            rows_compat,
            [
                {"line_id": "L3", "sale_date": "2026-07-15", "net_minor": 8000},
                {"line_id": "L4", "sale_date": "2026-09-30", "net_minor": 10000},
                {"line_id": "L5", "sale_date": "2026-08-20", "net_minor": 5000},
            ],
        )

        if caps_auto.engine_mode == "native":
            with build_warehouse_db(":memory:", snapshot_id="S1", engine="native") as c_native:
                rows_native = c_native.execute_dicts(query)
            self.assertEqual(rows_native, rows_compat)

    def test_04_connections_close_cleanly_on_exit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sqlite_path = os.path.join(tmp, "state.sqlite")
            with ManagedSQLiteConnection(sqlite_path) as sconn:
                sconn.execute("CREATE TABLE t (id INT)")
                sconn.execute("INSERT INTO t VALUES (1)")
            # On Windows, an unclosed file handle prevents os.remove
            os.remove(sqlite_path)
            self.assertFalse(os.path.exists(sqlite_path))

            sql_path = os.path.join(tmp, "wh.db")
            with build_warehouse_db(sql_path, snapshot_id="S0", engine="compat") as wconn:
                self.assertEqual(len(wconn.execute_dicts("SELECT line_id FROM sales_orders")), 7)
            os.remove(sql_path)
            self.assertFalse(os.path.exists(sql_path))

    def test_05_degraded_banner_and_skip_behavior(self) -> None:
        compat_caps = detect_engine("compat")
        self.assertTrue(compat_caps.is_degraded)
        self.assertIn("DEGRADED FALLBACK", format_engine_banner(compat_caps))

        with tempfile.TemporaryDirectory() as tmp:
            rep = _NativeOnlyDummyLab().run(output_dir=tmp, engine="compat")
            self.assertEqual(rep["status"], "SKIP")
            self.assertIsNone(rep["all_assertions_passed"])
            self.assertIn("native_duckdb", rep["skip_reason"])

    def test_06_run_all_continues_on_failure_and_returns_nonzero(self) -> None:
        # Register temporary test classes inside current module for load_lab_class
        mod_name = __name__
        specs = [
            LabSpec("DUMMY-FAIL", "Fail", "dummy_fail", mod_name, "_FailingDummyLab", ("T",)),
            LabSpec("DUMMY-PASS", "Pass", "dummy_pass", mod_name, "_PassingDummyLab", ("T",)),
            LabSpec(
                "DUMMY-NATIVE",
                "Native",
                "dummy_native",
                mod_name,
                "_NativeOnlyDummyLab",
                ("T",),
                required_capabilities=("native_duckdb",),
            ),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            out_root = Path(tmp) / "outputs"
            summary, exit_code = run_all.execute_suite(
                specs, output_root=out_root, engine="compat", clean=True
            )
            self.assertEqual(exit_code, 1)
            self.assertEqual(summary["labs_executed"], 3)
            self.assertEqual(summary["labs_passed"], 1)
            self.assertEqual(summary["labs_failed"], 1)
            self.assertEqual(summary["labs_skipped"], 1)
            self.assertEqual(summary["results"]["DUMMY-FAIL"]["status"], "FAIL")
            self.assertEqual(summary["results"]["DUMMY-PASS"]["status"], "PASS")
            self.assertEqual(summary["results"]["DUMMY-NATIVE"]["status"], "SKIP")
            summary_file = out_root / "summary_evidence.json"
            self.assertTrue(summary_file.exists())
            parsed = json.loads(summary_file.read_text(encoding="utf-8"))
            self.assertEqual(parsed["labs_failed"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
