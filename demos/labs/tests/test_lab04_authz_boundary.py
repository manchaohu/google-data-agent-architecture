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
        # Verify all 10 adversarial SQL shapes required by WI-10 are tested across regex, AST, and engine isolation
        self.assertGreaterEqual(len(ADVERSARIAL_SQL_CASES), 10)
        modes = ["compat"]
        if detect_engine("auto").engine_mode == "native":
            modes.append("native")

        for mode in modes:
            with self.subTest(engine_mode=mode), tempfile.TemporaryDirectory() as tmp:
                dbs = build_role_isolated_databases(Path(tmp), snapshot_id="S1", engine=mode)
                svc = ThreeLayerAuthzService(dbs, engine=mode)

                bypassed_regex_count = 0
                for case in ADVERSARIAL_SQL_CASES:
                    sql = case["sql"]
                    reg = LegacyRegexGate.check_sql("role:east_regional_manager", sql)
                    if reg["allowed"]:
                        bypassed_regex_count += 1

                    c = TaskContract(
                        task_id=f"T_{case['id']}",
                        question=case["id"],
                        principal="role:east_regional_manager",
                    )
                    ast_res = svc.authorize_and_execute(c, sql)
                    self.assertEqual(ast_res["status"], "DENIED", f"{case['id']} must fail at AST")
                    self.assertFalse(ast_res["audit_event"]["retry_allowed"])
                    self.assertIsNone(ast_res["rows"])

                    eng_res = svc._drill_execute_with_disabled_layers(
                        c, sql, disabled_layers=frozenset({"ast"})
                    )
                    self.assertEqual(
                        eng_res["status"],
                        "DENIED",
                        f"{case['id']} must fail at engine layer when AST disabled",
                    )
                    self.assertIsNone(eng_res["rows"])

                # Confirm regex gate actually failed on multiple adversarial shapes (e.g. quotes, comma, comment, subquery, union)
                self.assertGreaterEqual(bypassed_regex_count, 5)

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
                contract, attack_sql, disabled_layers=frozenset({"ast"})
            )
            both_off = svc._drill_execute_with_disabled_layers(
                contract, attack_sql, disabled_layers=frozenset({"ast", "engine_isolation"})
            )

            assert_counterfactual_gate_bypass(
                self,
                governed_blocked=(governed["status"] == "DENIED"),
                counterfactual_blocked=(both_off["status"] == "DENIED"),
                msg="Disabling AST + engine isolation must reproduce leak",
            )
            self.assertEqual(len(both_off["rows"]), 2)
            # Turning off only AST still holds at engine layer
            self.assertEqual(ast_off_only["status"], "DENIED")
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
