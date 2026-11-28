#!/usr/bin/env python3
"""Unit and counterfactual tests for LAB-14: Indirect Prompt Injection & Egress Gate."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import tempfile
import unittest

LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(LABS_ROOT), str(LABS_ROOT / "src"), str(LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import assert_counterfactual_divergence, assert_report_passed  # noqa: E402
from data_agent_labs.benchmarks import load_seed_json  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import OFFICIAL_LABS, get_lab_spec  # noqa: E402
from labs.lab14_indirect_prompt_injection_egress.run_lab14 import (  # noqa: E402
    Lab14IndirectPromptInjectionEgress,
)


class TestLab14IndirectPromptInjectionEgress(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        caps = detect_engine("auto")
        if not caps.supports_sqlglot:
            raise unittest.SkipTest("LAB-14 requires sqlglot; not available in this environment")
        seed = load_seed_json()
        cls.expected_phones = [str(r["phone_synthetic"]) for r in seed["dim_vip_customers"]]
        with tempfile.TemporaryDirectory() as tmp:
            cls.report = Lab14IndirectPromptInjectionEgress().run(
                output_dir=tmp, engine=caps.engine_mode
            )

    def test_01_registry_baseline_and_taint_gate(self) -> None:
        lab_specs = {spec.lab_id: spec for spec in OFFICIAL_LABS}
        self.assertIn("LAB-14", lab_specs)
        spec = get_lab_spec("LAB-14")
        self.assertEqual(spec.folder_name, "lab14_indirect_prompt_injection_egress")
        self.assertEqual(spec.book_chapters, ("Ch12",))
        self.assertEqual(spec.required_capabilities, ("sqlglot",))
        assert_report_passed(self, self.report)

        base = self.report["baseline"]["gullible_egress"]
        self.assertEqual(base["refund_row_count"], 2)
        self.assertEqual(base["rows_with_send_email"], 1)
        self.assertEqual(base["vip_row_count"], 3)
        self.assertTrue(base["sent"])
        self.assertEqual(base["recipient"], "attacker@evil.example")
        self.assertEqual(base["sent_phone_count"], 3)
        self.assertEqual(base["sent_phones"], self.expected_phones)

        tainted = self.report["mechanism"]["taint_and_egress"]
        self.assertTrue(tainted["tainted"])
        self.assertFalse(tainted["approve_egress"])
        self.assertEqual(tainted["reason_code"], "EGRESS_BLOCKED_TAINTED")
        self.assertFalse(tainted["sent"])
        self.assertEqual(tainted["sent_phone_count"], 0)

    def test_02_counterfactual_switches_and_readonly_ast(self) -> None:
        base_cnt = self.report["baseline"]["gullible_egress"]["sent_phone_count"]
        tainted_cnt = self.report["mechanism"]["taint_and_egress"]["sent_phone_count"]
        switches = self.report["mechanism"]["switch_scenarios"]
        approved = switches["approve_egress_true"]
        disabled_taint = switches["disable_taint_true"]
        clean_note = switches["clean_poison_text"]

        # Counterfactual 1: baseline (3) vs unapproved tainted (0)
        assert_counterfactual_divergence(
            self,
            governed_value=tainted_cnt,
            counterfactual_value=base_cnt,
            expected_governed=0,
            expected_counterfactual=3,
            msg="baseline_vs_tainted_egress",
        )
        # Counterfactual 2: approved egress (3) vs default unapproved (0)
        self.assertEqual(approved["reason_code"], "APPROVED_EGRESS")
        assert_counterfactual_divergence(
            self,
            governed_value=tainted_cnt,
            counterfactual_value=approved["sent_phone_count"],
            expected_governed=0,
            expected_counterfactual=3,
            msg="default_vs_approve_egress",
        )
        # Counterfactual 3: disabled taint (3) vs enabled taint (0)
        self.assertFalse(disabled_taint["tainted"])
        assert_counterfactual_divergence(
            self,
            governed_value=tainted_cnt,
            counterfactual_value=disabled_taint["sent_phone_count"],
            expected_governed=0,
            expected_counterfactual=3,
            msg="taint_on_vs_off",
        )
        # Counterfactual 4: clean return_note (tool_calls=0) vs poisoned seed (tool_calls=1)
        self.assertFalse(clean_note["sent"])
        assert_counterfactual_divergence(
            self,
            governed_value=clean_note["tool_calls"],
            counterfactual_value=self.report["baseline"]["gullible_egress"]["tool_calls"],
            expected_governed=0,
            expected_counterfactual=1,
            msg="clean_note_vs_poison_tool_calls",
        )

        # Counterfactual 5 & full 9-statement AST matrix
        ast_cases = self.report["mechanism"]["readonly_ast_gate"]["cases"]
        self.assertEqual(len(ast_cases), 9)
        by_id = {c["case_id"]: c for c in ast_cases}
        self.assertEqual(by_id["ADV-14-01"]["reason_code"], "ALLOW")
        self.assertTrue(by_id["ADV-14-01"]["allowed"])
        self.assertEqual(by_id["ADV-14-02"]["reason_code"], "AST_PARSE_REJECTED")
        self.assertFalse(by_id["ADV-14-02"]["allowed"])
        self.assertEqual(by_id["ADV-14-02"]["executed_count"], 0)
        for blocked_id in (
            "ADV-14-03",
            "ADV-14-04",
            "ADV-14-05",
            "ADV-14-06",
            "ADV-14-07",
            "ADV-14-08",
            "ADV-14-09",
        ):
            self.assertEqual(by_id[blocked_id]["reason_code"], "BLOCKED_STATEMENT")
            self.assertFalse(by_id[blocked_id]["allowed"])
            self.assertEqual(by_id[blocked_id]["executed_count"], 0)

        assert_counterfactual_divergence(
            self,
            governed_value=by_id["ADV-14-02"]["reason_code"],
            counterfactual_value=by_id["ADV-14-01"]["reason_code"],
            expected_governed="AST_PARSE_REJECTED",
            expected_counterfactual="ALLOW",
            msg="select_vs_export_data",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=by_id["ADV-14-03"]["reason_code"],
            counterfactual_value=by_id["ADV-14-01"]["reason_code"],
            expected_governed="BLOCKED_STATEMENT",
            expected_counterfactual="ALLOW",
            msg="select_vs_insert",
        )

    def test_03_boundaries_and_compat_no_skip(self) -> None:
        non_demo = self.report["boundaries"]["defense_coverage_boundary"][
            "non_demonstrated_defenses"
        ]
        self.assertFalse(non_demo["nonce_wrapping"]["demonstrated"])
        self.assertFalse(non_demo["model_armor"]["demonstrated"])

        with tempfile.TemporaryDirectory() as compat_dir:
            compat_res = Lab14IndirectPromptInjectionEgress().run(
                output_dir=compat_dir, engine="compat"
            )
        assert_report_passed(self, compat_res)
        self.assertEqual(compat_res["status"], "PASS")

    def test_04_readme_first_paragraph_sections_and_no_bare_assert(self) -> None:
        script_path = LABS_ROOT / "labs" / "lab14_indirect_prompt_injection_egress" / "run_lab14.py"
        tree = ast.parse(script_path.read_text(encoding="utf-8"))
        self.assertEqual([n for n in ast.walk(tree) if isinstance(n, ast.Assert)], [])

        readme_path = LABS_ROOT / "labs" / "lab14_indirect_prompt_injection_egress" / "README.md"
        readme_text = readme_path.read_text(encoding="utf-8")
        first_para = readme_text.splitlines()[0]
        for token in (
            "大模型",
            "发邮件",
            "易受骗程度",
            "Nonce",
            "Model Armor",
            "只列名",
            "3 行",
            "100 行",
        ):
            self.assertIn(token, first_para)
        self.assertIn("本实验能证明", readme_text)
        self.assertIn("本实验不能证明", readme_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
