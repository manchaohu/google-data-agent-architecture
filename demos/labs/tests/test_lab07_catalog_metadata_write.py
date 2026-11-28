"""Tests for LAB-07: catalog metadata write traps (WI-30)."""

from __future__ import annotations

import ast
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import assert_counterfactual_divergence, assert_report_passed  # noqa: E402
from data_agent_labs.engine import detect_engine  # noqa: E402
from data_agent_labs.registry import get_lab_spec  # noqa: E402
from labs.lab07_catalog_metadata_write.run_lab07 import Lab07CatalogMetadataWrite  # noqa: E402
from run_all import execute_suite  # noqa: E402


class TestLab07CatalogMetadataWrite(unittest.TestCase):
    def test_01_registry_and_all_five_segments_native_and_compat(self) -> None:
        spec = get_lab_spec("LAB-07")
        self.assertEqual(spec.folder_name, "lab07_catalog_metadata_write")
        self.assertEqual(spec.required_capabilities, ())
        self.assertIn("Ch03", spec.book_chapters[0])

        engine_modes = ["compat"]
        if detect_engine("auto").engine_mode == "native":
            engine_modes.insert(0, "native")
        for engine_mode in engine_modes:
            with tempfile.TemporaryDirectory() as tmp:
                rep = Lab07CatalogMetadataWrite().run(output_dir=tmp, engine=engine_mode)
            assert_report_passed(self, rep)
            self.assertLess(rep["elapsed_ms"], 5000.0)

            # Segment 1: partial replacement vs read-merge-write
            b1 = rep["baseline"]["partial_field_replacement"]["value"]
            m1 = rep["mechanism"]["read_merge_write"]["value"]
            self.assertEqual(b1["usage_contract_key_count"], 1)
            self.assertEqual(list(b1["usage_contract"].keys()), ["evidence_ref"])
            self.assertEqual(b1["unit_spec_count"], 1)
            self.assertEqual(m1["usage_contract_key_count"], 4)
            self.assertEqual(m1["usage_contract"]["grain"], "one_row_per_sales_line")
            self.assertEqual(m1["usage_contract"]["domain_scope"], "finance_reporting")
            self.assertEqual(m1["usage_contract"]["rule_ref"], "rules/net-sales/v2")
            self.assertEqual(m1["usage_contract"]["evidence_ref"], "checks/order-grain/run-18")
            self.assertEqual(m1["unit_spec_count"], 1)
            self.assertEqual(m1["unit_spec"]["unit"], "CNY_MINOR_CENTS")

            # Segment 2: range deletion (3/47 vs 50) + ownership rejection
            b2 = rep["baseline"]["range_deletion_unsafe"]["value"]
            m2 = rep["mechanism"]["safe_range_and_ownership"]["value"]
            self.assertEqual(b2["remaining_classification_count"], 3)
            self.assertEqual(b2["restricted_count"], 3)
            self.assertEqual(b2["deleted_count"], 47)
            self.assertFalse(m2["downgraded_delete_missing"])
            self.assertEqual(m2["remaining_classification_count"], 50)
            self.assertEqual(m2["restricted_count"], 3)
            self.assertEqual(m2["internal_count"], 47)
            self.assertEqual(m2["ownership_rejection"]["reason_code"], "WRITE_SET_OUTSIDE_OWNERSHIP")
            self.assertEqual(m2["ownership_rejection"]["deleted_count"], 0)
            self.assertEqual(m2["ownership_internal_count"], 50)
            self.assertEqual(
                m2["ownership_usage_contract"]["evidence_ref"],
                "checks/order-grain/run-17",
            )

            # Segment 3: ghost entry (allowMissing true -> 2 vs false -> NOT_FOUND, 1)
            b3 = rep["baseline"]["ghost_entry_created"]["value"]
            m3 = rep["mechanism"]["allow_missing_false"]["value"]
            self.assertNotEqual(b3["reason_code"], "NOT_FOUND")
            self.assertEqual(b3["entry_count"], 2)
            self.assertTrue(b3["orderz_exists"])
            self.assertEqual(m3["reason_code"], "NOT_FOUND")
            self.assertEqual(m3["entry_count"], 1)
            self.assertFalse(m3["orderz_exists"])

            # Segment 4: concurrent read-modify-write
            b4 = rep["baseline"]["concurrent_lost_update"]["value"]["final_usage_contract"]
            m4 = rep["mechanism"]["single_writer_delta_queue"]["value"]["final_usage_contract"]
            self.assertEqual(b4["domain_scope"], "finance_close")
            self.assertEqual(b4["evidence_ref"], "checks/order-grain/run-17")
            self.assertEqual(m4["domain_scope"], "finance_close")
            self.assertEqual(m4["evidence_ref"], "checks/order-grain/run-18")
            self.assertEqual(m4["grain"], "one_row_per_sales_line")
            self.assertEqual(m4["rule_ref"], "rules/net-sales/v2")

            # Segment 5: single object boundary
            bnd = rep["boundaries"]["single_object_patch_boundary"]["value"]
            self.assertTrue(bnd["concept_hash_unchanged"])
            self.assertTrue(bnd["template_hash_unchanged"])
            self.assertEqual(bnd["changed_object_count"], 1)
            self.assertFalse(bnd["companion_consistent"])

    def test_02_counterfactuals_and_compat_suite_no_skip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab07CatalogMetadataWrite().run(output_dir=tmp)
            spec = get_lab_spec("LAB-07")
            suite_summary, rc = execute_suite(
                [spec],
                output_root=Path(tmp) / "suite_compat",
                engine="compat",
                clean=True,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(suite_summary["labs_passed"], 1)
            self.assertEqual(suite_summary["labs_skipped"], 0)
            self.assertEqual(suite_summary["results"]["LAB-07"]["status"], "PASS")

        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["read_merge_write"]["value"]["usage_contract_key_count"],
            counterfactual_value=rep["baseline"]["partial_field_replacement"]["value"]["usage_contract_key_count"],
            expected_governed=4,
            expected_counterfactual=1,
            msg="read-merge-write keys vs full replacement key",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["safe_range_and_ownership"]["value"]["remaining_classification_count"],
            counterfactual_value=rep["baseline"]["range_deletion_unsafe"]["value"]["remaining_classification_count"],
            expected_governed=50,
            expected_counterfactual=3,
            msg="downgraded deleteMissing vs unsafe range deletion",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["allow_missing_false"]["value"]["entry_count"],
            counterfactual_value=rep["baseline"]["ghost_entry_created"]["value"]["entry_count"],
            expected_governed=1,
            expected_counterfactual=2,
            msg="allowMissing=false NOT_FOUND vs ghost entry creation",
        )
        assert_counterfactual_divergence(
            self,
            governed_value=rep["mechanism"]["single_writer_delta_queue"]["value"]["final_usage_contract"]["evidence_ref"],
            counterfactual_value=rep["baseline"]["concurrent_lost_update"]["value"]["final_usage_contract"]["evidence_ref"],
            expected_governed="checks/order-grain/run-18",
            expected_counterfactual="checks/order-grain/run-17",
            msg="single-writer delta queue vs concurrent lost update",
        )

    def test_03_readme_disclaimers_exercises_and_no_bare_assert(self) -> None:
        readme_path = _LABS_ROOT / "labs" / "lab07_catalog_metadata_write" / "README.md"
        self.assertTrue(readme_path.exists())
        text = readme_path.read_text(encoding="utf-8")
        first_para = text.splitlines()[0]
        self.assertIn("本地模拟", first_para)
        self.assertIn("Knowledge Catalog", first_para)
        self.assertIn("etag", first_para)
        self.assertIn("概念条目", first_para)
        self.assertIn("查询模板", first_para)
        self.assertIn("本实验能证明", text)
        self.assertIn("本实验不能证明", text)
        for flag in ("--scan-coverage", "--allow-missing", "--concurrent-writers"):
            self.assertIn(flag, text)

        src = (_LABS_ROOT / "labs" / "lab07_catalog_metadata_write" / "run_lab07.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(src)
        self.assertFalse(any(isinstance(node, ast.Assert) for node in ast.walk(tree)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
