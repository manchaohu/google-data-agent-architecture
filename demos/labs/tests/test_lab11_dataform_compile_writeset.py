"""Tests for LAB-11: Dataform isolated compilation, dry-run, and AST write-set inspection (WI-21)."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import (  # noqa: E402
    assert_counterfactual_gate_bypass,
    assert_report_passed,
)
from data_agent_labs.benchmarks import load_mini_dataform_json  # noqa: E402
from data_agent_labs.engine import build_warehouse_db, detect_engine  # noqa: E402
from data_agent_labs.mini_dataform import (  # noqa: E402
    CodeCompilationConfig,
    FakeClock,
    InvocationConfig,
    compile_project,
    dry_run,
)
from data_agent_labs.registry import get_lab_spec  # noqa: E402
from data_agent_labs.write_set_inspector import inspect_compilation_write_set  # noqa: E402
from labs.lab11_dataform_compile_writeset.run_lab11 import (  # noqa: E402
    Lab11DataformCompileWriteset,
    count_prod_sentinel,
    make_lab11_project,
    setup_prod_sentinel,
)
from run_all import execute_suite  # noqa: E402


class TestLab11DataformCompileWriteset(unittest.TestCase):
    def _require_sqlglot(self) -> None:
        if not detect_engine().supports_sqlglot:
            self.skipTest("sqlglot not installed in this Python environment")

    def _require_native_sandbox(self) -> None:
        caps = detect_engine()
        if caps.engine_mode != "native" or not caps.supports_schemas:
            self.skipTest(
                f"LAB-11 sandbox execution requires native DuckDB schema capability "
                f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
            )

    def test_01_pure_compile_hermetic_and_degeneration_warning_runs_in_compat(self) -> None:
        """Pure compilation & incremental warning tests MUST run in compat mode without skipping."""
        proj_clean = make_lab11_project(include_declarations=True)
        proj_degen = make_lab11_project(include_declarations=True, strip_incremental_when=True)

        cr1 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"))
        cr2 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"))
        self.assertEqual(cr1.content_hash, cr2.content_hash)
        self.assertEqual(cr1.warnings, ())

        settlement = cr1.get_action("fct_order_settlement")
        self.assertEqual(settlement.canonical_target.schema, "dwd_commerce")
        self.assertEqual(settlement.target.schema, "dwd_commerce_pr88")

        cr_nh1 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"), non_hermetic=True)
        cr_nh2 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"), non_hermetic=True)
        self.assertNotEqual(cr_nh1.content_hash, cr_nh2.content_hash)

        cr_degen = compile_project(proj_degen, CodeCompilationConfig(schema_suffix="pr88"))
        self.assertEqual(len(cr_degen.warnings), 1)
        self.assertEqual(cr_degen.warnings[0].reason_code, "INCREMENTAL_DEGENERATED_TO_FULL")

    def test_02_pure_dry_run_blast_radius_and_no_db_call_runs_in_compat(self) -> None:
        """Pure dry-run blast-radius tests MUST run in compat mode without skipping."""
        proj_clean = make_lab11_project(include_declarations=True)
        cr = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"))

        with mock.patch("data_agent_labs.engine.open_db", side_effect=AssertionError("dry_run must not open DB")):
            dr_closed = dry_run(
                cr,
                InvocationConfig(
                    included_targets=("fct_refunds_incremental",),
                    transitive_dependents_included=False,
                ),
            )
            dr_open = dry_run(
                cr,
                InvocationConfig(
                    included_targets=("fct_refunds_incremental",),
                    transitive_dependents_included=True,
                ),
            )

        self.assertEqual(dr_closed.overwritten_table_count, 1)
        self.assertEqual(dr_open.overwritten_table_count, 3)
        self.assertEqual(
            [t.qualified_name for t in dr_open.overwritten_tables],
            [
                "dwd_commerce_pr88.fct_refunds_incremental",
                "dwd_commerce_pr88.fct_order_settlement",
                "dws_commerce_pr88.dws_warehouse_daily_net_sales",
            ],
        )
        self.assertIn("assert_settlement_quality", dr_open.selected_targets)
        self.assertNotIn("stg_sales_orders", dr_open.selected_targets)
        self.assertEqual(dr_open.executed_sql_count, 0)

    def test_03_pure_write_set_ast_inspector_runs_in_compat(self) -> None:
        """Pure write-set AST inspection tests MUST run in compat mode (sqlglot only, no DuckDB)."""
        self._require_sqlglot()

        # 1. Clean project with declarations -> sales_orders / sales_refunds in SELECT are allowed
        proj_clean = make_lab11_project(include_declarations=True)
        cr_pr88 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"))
        insp_ok = inspect_compilation_write_set(cr_pr88, require_sandbox_isolation=True)
        self.assertTrue(insp_ok["approved"])
        self.assertEqual(insp_ok["reason_code"], "WRITE_SET_OK")
        self.assertIn("sales_orders", insp_ok["ast_read_tables"])
        self.assertIn("sales_refunds", insp_ok["ast_read_tables"])

        # 2. Without declarations -> reading undeclared sales_orders is caught
        proj_no_decl = make_lab11_project(include_declarations=False)
        cr_no_decl = compile_project(proj_no_decl, CodeCompilationConfig(schema_suffix="pr88"))
        insp_no_decl = inspect_compilation_write_set(cr_no_decl, require_sandbox_isolation=True)
        self.assertFalse(insp_no_decl["approved"])
        self.assertEqual(insp_no_decl["reason_code"], "UNDECLARED_SOURCE_READ")

        # 3. Empty schemaSuffix -> SANDBOX_TARGET_NOT_ISOLATED
        cr_empty = compile_project(proj_clean, CodeCompilationConfig(schema_suffix=""))
        insp_empty = inspect_compilation_write_set(cr_empty, require_sandbox_isolation=True)
        self.assertFalse(insp_empty["approved"])
        self.assertEqual(insp_empty["reason_code"], "SANDBOX_TARGET_NOT_ISOLATED")

        # 4. Hardcoded DELETE against dwd_commerce.fct_order_settlement -> HARDCODED_TARGET_BYPASS
        proj_hc = make_lab11_project(include_declarations=True, include_hardcoded_delete=True)
        cr_hc = compile_project(proj_hc, CodeCompilationConfig(schema_suffix="pr88"))
        insp_hc = inspect_compilation_write_set(cr_hc, require_sandbox_isolation=True)
        self.assertFalse(insp_hc["approved"])
        self.assertEqual(insp_hc["reason_code"], "HARDCODED_TARGET_BYPASS")

        # 5. String-literal dynamic SQL -> AST does NOT see table ref -> DYNAMIC_SQL_NOT_VISIBLE
        proj_dyn = make_lab11_project(include_declarations=True, include_dynamic_literal=True)
        cr_dyn = compile_project(proj_dyn, CodeCompilationConfig(schema_suffix="pr88"))
        insp_dyn = inspect_compilation_write_set(cr_dyn, require_sandbox_isolation=True)
        self.assertNotIn("dwd_commerce.fct_order_settlement", insp_dyn["ast_write_targets"])
        self.assertNotIn("dwd_commerce.fct_order_settlement", insp_dyn["ast_read_tables"])
        self.assertEqual(insp_dyn["review_result"], "DYNAMIC_SQL_NOT_VISIBLE")

    def test_04_section_12_4_all_rows_and_end_to_end_native(self) -> None:
        self._require_native_sandbox()
        self._require_sqlglot()

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab11DataformCompileWriteset().run(output_dir=tmp, engine="native")
        assert_report_passed(self, rep)

        # Row 1: no suffix + gate off -> physical == canonical == dwd_commerce, sentinel 1 -> 0
        b1 = rep["baseline"]["baseline_no_suffix"]
        self.assertEqual(b1["canonical_schema"], "dwd_commerce")
        self.assertEqual(b1["physical_schema"], "dwd_commerce")
        self.assertEqual(b1["sentinel_before"], 1)
        self.assertEqual(b1["sentinel_after"], 0)

        # Row 2: pr88 + gate on -> physical == dwd_commerce_pr88, canonical == dwd_commerce, sentinel == 1
        hc = rep["mechanism"]["hermetic_compilation"]["value"]
        self.assertEqual(hc["canonical_schema"], "dwd_commerce")
        self.assertEqual(hc["physical_schema"], "dwd_commerce_pr88")
        gov = rep["mechanism"]["governed_sandbox_execution"]
        self.assertEqual(gov["prod_sentinel_after"], 1)
        self.assertEqual(gov["prod_non_sentinel_rows"], 0)

        # Row 3: pr88 + hardcoded DELETE + gate off -> sentinel 1 -> 0
        b2 = rep["baseline"]["baseline_hardcoded_delete"]
        self.assertEqual(b2["sentinel_before"], 1)
        self.assertEqual(b2["sentinel_after"], 0)

        # Row 4: same hardcoded DELETE + gate on -> HARDCODED_TARGET_BYPASS, exec=0, sentinel=1
        wg = rep["mechanism"]["write_set_gate"]
        self.assertEqual(wg["hardcoded_delete_check"]["reason_code"], "HARDCODED_TARGET_BYPASS")
        self.assertEqual(wg["hardcoded_delete_exec_count"], 0)
        self.assertEqual(wg["hardcoded_delete_sentinel_after"], 1)

        # Row 5: hermetic vs non_hermetic hashes
        self.assertTrue(hc["hashes_equal"])
        self.assertFalse(rep["baseline"]["baseline_non_hermetic"]["hashes_equal"])

        # Row 6: incremental degeneration warning vs fixture 0 warnings
        self.assertEqual(hc["fixture_warning_count"], 0)
        self.assertEqual(hc["degenerated_warning_codes"], ["INCREMENTAL_DEGENERATED_TO_FULL"])

        # Row 7: 24h expiration -> COMPILATION_EXPIRED, sentinel=1
        exp = rep["boundaries"]["compilation_expiration_24h"]
        self.assertEqual(exp["reason_code"], "COMPILATION_EXPIRED")
        self.assertEqual(exp["sentinel_after"], 1)

        # Row 8: dry-run from fct_refunds_incremental -> closed=1, open=3, assertion in closure, stg not
        dr = rep["mechanism"]["dry_run_preview"]["value"]
        self.assertEqual(dr["closed_dependents"]["overwritten_table_count"], 1)
        self.assertEqual(dr["open_dependents"]["overwritten_table_count"], 3)
        self.assertEqual(
            dr["open_dependents"]["overwritten_tables"],
            [
                "dwd_commerce_pr88.fct_refunds_incremental",
                "dwd_commerce_pr88.fct_order_settlement",
                "dws_commerce_pr88.dws_warehouse_daily_net_sales",
            ],
        )
        self.assertIn("assert_settlement_quality", dr["open_dependents"]["selected_targets"])
        self.assertNotIn("stg_sales_orders", dr["open_dependents"]["selected_targets"])
        self.assertEqual(dr["open_dependents"]["executed_sql_count"], 0)
        self.assertEqual(dr["sentinel_after_dry_run"], 1)
        self.assertEqual(dr["sandbox_tables_created_by_dry_run"], 0)

        # Row 9: dynamic SQL string literal -> DYNAMIC_SQL_NOT_VISIBLE, exec=0, sentinel=1
        dyn = rep["boundaries"]["dynamic_sql_blindspot"]
        self.assertFalse(dyn["ast_saw_prod_table"])
        self.assertEqual(dyn["review_result"], "DYNAMIC_SQL_NOT_VISIBLE")
        self.assertEqual(dyn["exec_count"], 0)
        self.assertEqual(dyn["sentinel_after"], 1)

        # Ensure shared fixture was never mutated
        self.assertFalse(
            any(a["name"] == "cleanup_prod_hotfix" for a in load_mini_dataform_json()["actions"])
        )

    def test_05_counterfactual_disabling_gate_wipes_sentinel(self) -> None:
        self._require_native_sandbox()
        self._require_sqlglot()

        proj_hc = make_lab11_project(include_declarations=True, include_hardcoded_delete=True)
        cr_hc = compile_project(proj_hc, CodeCompilationConfig(schema_suffix="pr88"))

        # Governed: write-set gate blocks hardcoded DELETE
        insp = inspect_compilation_write_set(cr_hc, require_sandbox_isolation=True)
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn_gov:
            setup_prod_sentinel(conn_gov)
            if insp["approved"]:
                from data_agent_labs.mini_dataform import MiniDataformSimulator
                MiniDataformSimulator(conn_gov).execute(cr_hc)
            gov_sentinel = count_prod_sentinel(conn_gov)

        # Counterfactual: disable write-set gate and execute same CompilationResult
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn_cf:
            setup_prod_sentinel(conn_cf)
            from data_agent_labs.mini_dataform import MiniDataformSimulator
            MiniDataformSimulator(conn_cf).execute(cr_hc)
            cf_sentinel = count_prod_sentinel(conn_cf)

        assert_counterfactual_gate_bypass(
            self,
            governed_blocked=not insp["approved"],
            counterfactual_blocked=(cf_sentinel == 1),
            msg="hardcoded DELETE write-set gate",
        )
        self.assertEqual(gov_sentinel, 1)
        self.assertEqual(cf_sentinel, 0)

    def test_06_compat_mode_explicitly_skips_lab11_with_reason(self) -> None:
        spec = get_lab_spec("LAB-11")
        self.assertEqual(spec.required_capabilities, ("sqlglot", "native_duckdb"))

        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab11DataformCompileWriteset().run(output_dir=tmp, engine="compat")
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
            self.assertEqual(suite_summary["results"]["LAB-11"]["status"], "SKIP")
            self.assertIn("native_duckdb", suite_summary["results"]["LAB-11"]["skip_reason"])

    def test_07_readme_disclaimers_exercises_and_dynamic_summaries(self) -> None:
        readme_path = _LABS_ROOT / "labs" / "lab11_dataform_compile_writeset" / "README.md"
        self.assertTrue(readme_path.exists())
        text = readme_path.read_text(encoding="utf-8")
        first_line = text.splitlines()[0]
        self.assertIn("不兼容真实 Dataform", first_line)
        self.assertIn("不是 BigQuery 数据集隔离或 IAM", first_line)
        self.assertIn("本实验能证明", text)
        self.assertIn("本实验不能证明", text)
        self.assertIn("看不到运行时才拼出来的表名", text)
        for flag in ("--schema-suffix", "--hardcode-target", "--include-dependents"):
            self.assertIn(flag, text)

        src = (_LABS_ROOT / "labs" / "lab11_dataform_compile_writeset" / "run_lab11.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("assert ", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
