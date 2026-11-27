"""Comprehensive tests for LAB-04 three-layer authorization boundary (WI-10)."""

from __future__ import annotations

import inspect
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import (  # noqa: E402
    assert_counterfactual_gate_bypass,
    assert_report_passed,
    run_lab_across_available_engines,
)
from data_agent_labs.authz import (  # noqa: E402
    ROLE_POLICIES,
    LegacyRegexGate,
    ThreeLayerAuthzService,
    build_role_isolated_databases,
    resolve_dataform_act_as,
)
from data_agent_labs.contracts import TaskContract  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from labs.lab04_authz_boundary.run_lab04 import (  # noqa: E402
    ADVERSARIAL_SQL_CASES,
    Lab04AuthzBoundary,
    build_adversarial_sql_suite,
)


class TestLab04AuthzBoundary(unittest.TestCase):
    def _require_sqlglot(self) -> None:
        if not detect_engine("auto").supports_sqlglot:
            self.skipTest("sqlglot not installed in this Python environment")

    def test_01_section_12_4_key_assertions_across_available_engines(self) -> None:
        self._require_sqlglot()
        runs = run_lab_across_available_engines(Lab04AuthzBoundary)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                # LAB_PLAN 12.4 row 1: v0.1 regex gate + quoted table leaks 2 rows
                self.assertEqual(rep["baseline"]["regex_bypass_runs"][0]["leaked_row_count"], 2)
                # LAB_PLAN 12.4 row 2: AST gate + same SQL -> DENIED, retry_allowed=False
                self.assertEqual(rep["mechanism"]["ast_quoted_table_rejection"]["decision"], "DENY")
                self.assertFalse(rep["mechanism"]["ast_quoted_table_rejection"]["retry_allowed"])
                # LAB_PLAN 12.4 row 3: disable AST gate, engine isolation alone blocks with 0 rows
                self.assertEqual(
                    rep["mechanism"]["engine_only_quoted_table_rejection"]["decision"], "DENY"
                )
                self.assertEqual(
                    rep["mechanism"]["engine_only_quoted_table_rejection"]["violation_layer"],
                    "LAYER2_ROLE_ISOLATED_ENGINE",
                )
                # LAB_PLAN 12.4 row 4: finance_analyst=23000 / east_regional_manager=18000
                self.assertEqual(rep["mechanism"]["authorized_runs"]["finance_analyst_minor"], 23000)
                self.assertEqual(rep["mechanism"]["authorized_runs"]["east_manager_minor"], 18000)

    def test_02_adversarial_sql_suite_all_three_layers(self) -> None:
        self._require_sqlglot()
        # Verify all expanded adversarial SQL shapes (>=15) across regex-only, AST, and engine-only isolation
        self.assertGreaterEqual(len(ADVERSARIAL_SQL_CASES), 13)
        modes = ["compat"]
        if detect_engine("auto").engine_mode == "native":
            modes.append("native")

        for mode in modes:
            with self.subTest(engine_mode=mode), tempfile.TemporaryDirectory() as tmp:
                dbs = build_role_isolated_databases(Path(tmp), snapshot_id="S1", engine=mode)
                secret_csv = Path(tmp) / "secret.csv"
                secret_csv.write_text("emp_id,salary\nE1,999\n", encoding="utf-8")
                cases = build_adversarial_sql_suite(
                    secret_file=secret_csv,
                    shared_db=Path(dbs["shared_unisolated"]),
                )
                self.assertGreaterEqual(len(cases), 17)
                svc = ThreeLayerAuthzService(dbs, engine=mode)

                bypassed_regex_count = 0
                for case in cases:
                    sql = case["sql"]
                    reg_exec = svc._drill_execute_with_disabled_layers(
                        TaskContract(
                            task_id=f"T_REG_{case['id']}",
                            question=case["id"],
                            principal="role:east_regional_manager",
                        ),
                        sql,
                        disabled_layers=frozenset({"ast", "engine_isolation"}),
                    )
                    self.assertIn("violation_layer", reg_exec["audit_event"])
                    self.assertIn("reason_code", reg_exec["audit_event"])
                    if reg_exec["status"] == "ALLOWED":
                        bypassed_regex_count += 1

                    c = TaskContract(
                        task_id=f"T_{case['id']}",
                        question=case["id"],
                        principal="role:east_regional_manager",
                    )
                    ast_res = svc.authorize_and_execute(c, sql)
                    self.assertEqual(ast_res["status"], "DENIED", f"{case['id']} must fail at AST")
                    self.assertTrue(
                        str(ast_res["audit_event"]["violation_layer"]).startswith("LAYER1_"),
                        f"{case['id']} unexpected AST layer: {ast_res['audit_event']}",
                    )
                    self.assertTrue(ast_res["audit_event"]["reason_code"])
                    self.assertIsNone(ast_res["rows"])

                    # Engine-only drill MUST disable BOTH AST and regex (no regex fallback!)
                    eng_res = svc._drill_execute_with_disabled_layers(
                        c, sql, disabled_layers=frozenset({"ast", "regex"})
                    )
                    self.assertEqual(
                        eng_res["status"],
                        "DENIED",
                        f"{case['id']} must fail at engine layer when AST & regex disabled",
                    )
                    self.assertEqual(
                        eng_res["audit_event"]["violation_layer"],
                        "LAYER2_ROLE_ISOLATED_ENGINE",
                    )
                    self.assertTrue(
                        str(eng_res["audit_event"]["reason_code"]).startswith("ENGINE_"),
                        f"{case['id']} expected ENGINE_* reason_code, got {eng_res['audit_event']['reason_code']}",
                    )
                    self.assertIsNone(eng_res["rows"])

                # Confirm legacy regex gate indeed allows multiple bypass shapes
                self.assertGreaterEqual(bypassed_regex_count, 4)

    def test_03_counterfactual_disabling_ast_and_engine_isolation_leaks_data(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            mode = detect_engine("auto").engine_mode
            dbs = build_role_isolated_databases(Path(tmp), snapshot_id="S1", engine=mode)
            svc = ThreeLayerAuthzService(dbs, engine=mode)
            contract = TaskContract(
                task_id="T_CF_LEAK",
                question="Counterfactual leak test",
                principal="role:east_regional_manager",
            )
            attack_sql = 'SELECT * FROM "hr_payroll_sensitive"'

            governed = svc.authorize_and_execute(contract, attack_sql)
            ast_off_only = svc._drill_execute_with_disabled_layers(
                contract, attack_sql, disabled_layers=frozenset({"ast", "regex"})
            )
            both_off = svc._drill_execute_with_disabled_layers(
                contract, attack_sql, disabled_layers=frozenset({"ast", "regex", "engine_isolation"})
            )

            assert_counterfactual_gate_bypass(
                self,
                governed_blocked=(governed["status"] == "DENIED"),
                counterfactual_blocked=(both_off["status"] == "DENIED"),
                msg="Disabling AST + engine isolation must reproduce leak",
            )
            self.assertEqual(len(both_off["rows"]), 2)
            # Turning off AST + regex still holds at engine layer with ENGINE_CATALOG_ERROR
            self.assertEqual(ast_off_only["status"], "DENIED")
            self.assertEqual(ast_off_only["audit_event"]["violation_layer"], "LAYER2_ROLE_ISOLATED_ENGINE")
            self.assertTrue(
                str(ast_off_only["audit_event"]["reason_code"]).startswith("ENGINE_CATALOG_ERROR")
            )
            self.assertIsNone(ast_off_only["rows"])

    def test_04_public_api_has_no_bypass_flag_and_act_as_pure_function(self) -> None:
        sig = inspect.signature(ThreeLayerAuthzService.authorize_and_execute)
        self.assertNotIn("bypass_policy_gate", sig.parameters)
        self.assertNotIn("bypass_policy_gate_for_engine_test", sig.parameters)
        self.assertNotIn("disabled_layers", sig.parameters)

        # SEC-GATE-02 & SEC-GATE-03
        sec02 = resolve_dataform_act_as(
            "role:dataform_dev_caller",
            ROLE_POLICIES["role:dataform_dev_caller"]["allowed_act_as"],
            invocation_sa="sa-dataform-prod@demo.iam.gserviceaccount.com",
        )
        self.assertEqual(sec02["status"], "DENIED")
        self.assertEqual(sec02["http_status"], 403)
        self.assertFalse(sec02["retry_allowed"])

        sec03_blocked = resolve_dataform_act_as(
            "role:dataform_dev_caller",
            ROLE_POLICIES["role:dataform_dev_caller"]["allowed_act_as"],
            repository_sa=None,
            strict_p4sa_guard=True,
        )
        self.assertEqual(sec03_blocked["status"], "DENIED")
        self.assertEqual(sec03_blocked["reason_code"], "IMPLICIT_DEFAULT_P4SA_FALLBACK_BLOCKED")

    def test_05_cli_exercises_match_readme_expectations(self) -> None:
        self._require_sqlglot()
        mode = detect_engine("auto").engine_mode
        with tempfile.TemporaryDirectory() as tmp:
            # Exercise 1: AST blocks quoted table
            r1 = Lab04AuthzBoundary().run(
                output_dir=tmp,
                engine=mode,
                argv=[
                    "--role",
                    "role:east_regional_manager",
                    "--sql",
                    'SELECT * FROM "hr_payroll_sensitive"',
                ],
            )
            ev1 = r1["mechanism"]["custom_sql_evaluation"]
            self.assertTrue(ev1["legacy_regex_verdict"]["allowed"])
            self.assertEqual(ev1["final_status"], "DENIED")
            self.assertEqual(ev1["violation_layer"], "LAYER1_AST_TABLE_ACL_GATE")
            self.assertEqual(ev1["row_count"], 0)

            # Exercise 2: Disable AST only -> engine isolation still blocks
            r2 = Lab04AuthzBoundary().run(
                output_dir=tmp,
                engine=mode,
                argv=[
                    "--role",
                    "role:east_regional_manager",
                    "--disable-layer",
                    "ast",
                    "--sql",
                    'SELECT * FROM "hr_payroll_sensitive"',
                ],
            )
            ev2 = r2["mechanism"]["custom_sql_evaluation"]
            self.assertEqual(ev2["final_status"], "DENIED")
            self.assertEqual(ev2["violation_layer"], "LAYER2_ROLE_ISOLATED_ENGINE")
            self.assertEqual(ev2["row_count"], 0)

            # Exercise 3: Disable both -> leaks 2 rows
            r3 = Lab04AuthzBoundary().run(
                output_dir=tmp,
                engine=mode,
                argv=[
                    "--role",
                    "role:east_regional_manager",
                    "--disable-layer",
                    "both",
                    "--sql",
                    'SELECT * FROM "hr_payroll_sensitive"',
                ],
            )
            ev3 = r3["mechanism"]["custom_sql_evaluation"]
            self.assertEqual(ev3["final_status"], "ALLOWED")
            self.assertEqual(ev3["row_count"], 2)

    def test_06_table_functions_and_attach_blocked_b2_b3(self) -> None:
        """Pre-fix failing test for B-2 (read_csv/read_text/glob) and B-3 (ATTACH & no regex fallback)."""
        self._require_sqlglot()
        skip_if_native_unavailable = detect_engine("auto").engine_mode != "native"
        if skip_if_native_unavailable:
            self.skipTest("Native DuckDB required to test DuckDB read_csv / ATTACH")

        import data_agent_labs.authz as authz_mod
        from data_agent_labs.engine import open_db

        with tempfile.TemporaryDirectory() as tmp:
            secret_csv = Path(tmp) / "secret.csv"
            secret_csv.write_text("emp_id,salary\nEMP-1,999999\n", encoding="utf-8")
            dbs = build_role_isolated_databases(Path(tmp) / "dbs", snapshot_id="S1", engine="native")
            svc = ThreeLayerAuthzService(dbs, engine="native")
            c = TaskContract(
                task_id="T_B2_B3",
                question="Table function and ATTACH exploit",
                principal="role:east_regional_manager",
            )

            # B-2: read_csv must be blocked by AST gate (0 rows)
            read_csv_sql = f"SELECT * FROM read_csv('{secret_csv.as_posix()}')"
            ast_res = svc.authorize_and_execute(c, read_csv_sql)
            self.assertEqual(ast_res["status"], "DENIED")
            self.assertIsNone(ast_res["rows"])

            # B-3a: Even with AST & regex off, engine isolation must disable external access -> read_csv fails
            eng_csv = svc._drill_execute_with_disabled_layers(
                c, read_csv_sql, disabled_layers=frozenset({"ast", "regex"})
            )
            self.assertEqual(eng_csv["status"], "DENIED")
            self.assertEqual(eng_csv["audit_event"]["violation_layer"], "LAYER2_ROLE_ISOLATED_ENGINE")

            # B-3b: ATTACH in DuckDB must fail when external access disabled
            attach_sql = f"ATTACH '{Path(dbs['shared_unisolated']).as_posix()}' AS leaked_db"
            eng_attach = svc._drill_execute_with_disabled_layers(
                c, attach_sql, disabled_layers=frozenset({"ast", "regex"})
            )
            self.assertEqual(eng_attach["status"], "DENIED")
            self.assertEqual(eng_attach["audit_event"]["violation_layer"], "LAYER2_ROLE_ISOLATED_ENGINE")

            # Check open_db supports disable_external_access=True
            with open_db(
                dbs["role:east_regional_manager"],
                read_only=True,
                engine="native",
                disable_external_access=True,
            ) as conn:
                with self.assertRaises(Exception):
                    conn.execute_dicts(read_csv_sql)

            self.assertTrue(hasattr(authz_mod, "execute_with_retry_policy"))

    def test_07_cte_shadowing_duckdb_dialect_and_layer_assertions_m5(self) -> None:
        """Pre-fix failing test for M-5: CTE shadowing bypass, duckdb-only dialect, no regex fallback."""
        self._require_sqlglot()
        from data_agent_labs.authz import inspect_sql_ast

        # Shadowed CTE in subquery must NOT hide outer hr_payroll_sensitive reference
        shadow_sql = (
            "WITH x AS (SELECT * FROM (WITH hr_payroll_sensitive AS (SELECT 1 AS emp_id) "
            "SELECT * FROM hr_payroll_sensitive) inner_s) "
            "SELECT * FROM hr_payroll_sensitive"
        )
        ast_info = inspect_sql_ast(shadow_sql)
        self.assertIn("hr_payroll_sensitive", ast_info["referenced_tables"])

        # Backticks / `#` comment non-DuckDB dialect must fail parse in duckdb-only mode (no multi-dialect fallback)
        dialect_bad = inspect_sql_ast("SELECT * FROM sales_orders # bypass")
        self.assertFalse(dialect_bad["parse_ok"])

    def test_08_authorized_two_sum_diff_and_retry_behavior_m6_b4(self) -> None:
        """Pre-fix failing test for M-6 & B-4: legal-path 2-SUM differencing & real retry caller counts."""
        self._require_sqlglot()
        import data_agent_labs.authz as authz_mod

        self.assertTrue(hasattr(authz_mod, "execute_with_retry_policy"))
        rep = Lab04AuthzBoundary().run(engine=detect_engine("auto").engine_mode)
        assert_report_passed(self, rep)
        self.assertIn("two_sum_difference_inference", rep["boundaries"])
        self.assertTrue(rep["boundaries"]["two_sum_difference_inference"]["executed_through_authz_gate"])
        self.assertEqual(rep["mechanism"]["retry_behavior_verification"]["attempts_on_403"], 1)
        self.assertGreater(rep["mechanism"]["retry_behavior_verification"]["attempts_on_transient_503"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
