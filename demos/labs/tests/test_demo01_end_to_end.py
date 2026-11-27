"""Comprehensive tests for DEMO-01 end-to-end Thin Service & L1-L6 pipeline (WI-16)."""

from __future__ import annotations

import copy
import inspect
import json
from pathlib import Path
import sys
import tempfile
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from _helpers import (  # noqa: E402
    assert_counterfactual_divergence,
    assert_counterfactual_gate_bypass,
    assert_report_passed,
    run_lab_across_available_engines,
)
from data_agent_labs.benchmarks import load_seed_json  # noqa: E402
from data_agent_labs.contracts import TaskContract  # noqa: E402
from data_agent_labs.demo_service import (  # noqa: E402
    AstPolicyGate,
    DataAgentThinService,
    verify_l1_contract_alignment,
    verify_l2_pre_agg_and_precision,
    verify_l3_job_and_completeness,
    verify_l6_narrative,
)
from data_agent_labs.engine import build_warehouse_db, detect_engine  # noqa: E402
from labs.demo01_end_to_end.run_demo01 import (  # noqa: E402
    DEFAULT_PERMISSIONS,
    NAIVE_UNPREAGGREGATED_JOIN_SQL,
    Demo01EndToEnd,
)


class TestDemo01EndToEnd(unittest.TestCase):
    def _require_sqlglot(self) -> None:
        if not detect_engine("auto").supports_sqlglot:
            self.skipTest("sqlglot not installed in this Python environment")

    def test_01_end_to_end_r1_across_available_engines(self) -> None:
        self._require_sqlglot()
        runs = run_lab_across_available_engines(Demo01EndToEnd)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                base = rep["baseline"]
                mech = rep["mechanism"]
                bnd = rep["boundaries"]

                # Baseline fan-out inflation vs governed 23000 (L4=12000 duplicated -> 35000)
                assert_counterfactual_divergence(
                    self,
                    governed_value=mech["normal_run"]["result"]["q3_total_net_minor"],
                    counterfactual_value=base["naive_derived"]["q3_total_net_minor"],
                    expected_governed=23000,
                    expected_counterfactual=35000,
                    msg=f"{mode}: pre-aggregated query gives 23000 while naive join inflates to 35000",
                )

                # Single physical execution (no duplicate SQL from authz!) & formal release
                ev = mech["normal_run"]["evidence_pack"]
                res = mech["normal_run"]["result"]
                self.assertEqual(ev["physical_tool_calls"], 1)
                self.assertEqual(ev["publication_count"], 1)
                self.assertEqual(res["q2_total_net_minor"], 27000)
                self.assertEqual(res["total_delta_minor"], -4000)
                self.assertEqual(res["total_qoq_pct"], "-14.81%")
                self.assertIn("230.00 元（23000 分）", res["l6_verified_narrative"])
                self.assertGreaterEqual(len(res["l6_stripped_unverified_causal_claims"]), 1)
                self.assertNotIn("仓库缺货", res["l6_verified_narrative"])
                self.assertNotIn("竞品降价", res["l6_verified_narrative"])

                # Cross-process crash (os._exit(42)) & WAL recovery (0 SQL re-runs)
                rec = mech["cross_process_recovery"]
                self.assertEqual(rec["crash_exit_code"], 42)
                self.assertEqual(rec["pre_recovery_summary"]["stage"], "RUNNING")
                self.assertEqual(rec["pre_recovery_summary"]["publication_count"], 0)
                self.assertEqual(rec["recovered_status"]["release_status"], "FORMAL_RELEASED")
                self.assertTrue(rec["recovered_evidence_pack"]["reconciled_from_recovery"])
                self.assertEqual(rec["recovered_evidence_pack"]["physical_tool_calls"], 1)
                self.assertEqual(rec["recovered_evidence_pack"]["publication_count"], 1)

                # Budget separation: char budget vs [SIMULATED] token budget
                bsep = ev["budget_separation"]
                self.assertEqual(bsep["context_budget_chars"], 4000)
                self.assertEqual(bsep["sim_budget_tokens"]["value"], 4000)
                self.assertEqual(bsep["sim_budget_tokens"]["marker"], "[SIMULATED]")
                self.assertEqual(
                    mech["budget_separation_probe"]["tight_budget_status"],
                    "STOPPED_BUDGET_TRUNCATED",
                )

                # Real L1-L3 & L6 negative boundaries
                self.assertFalse(bnd["l1_negative_checks"]["bad_table"]["l1_passed"])
                self.assertFalse(bnd["l1_negative_checks"]["missing_paid_filter"]["l1_passed"])
                self.assertFalse(bnd["l1_negative_checks"]["missing_date_window"]["l1_passed"])
                self.assertFalse(bnd["l2_negative_checks"]["naive_fanout"]["l2_passed"])
                self.assertFalse(bnd["l2_negative_checks"]["missing_minor_unit"]["l2_passed"])
                self.assertFalse(bnd["l3_negative_check"]["l3_passed"])
                self.assertFalse(bnd["l6_negative_check"]["l6_passed"])

    def test_02_dataset_replacement_recomputes_everything_dynamically(self) -> None:
        self._require_sqlglot()
        # EXECUTION_PROMPTS P1-C acceptance test:
        # Modify refund amounts so L4 total settled refund becomes 3000 minor (800 + 2200)
        custom_seed = copy.deepcopy(load_seed_json())
        for rf in custom_seed["refund_events_s1"]:
            if rf["refund_id"] == "RF-2026Q3-L4-01":
                rf["refund_minor"] = 800
            elif rf["refund_id"] == "RF-2026Q3-L4-02":
                rf["refund_minor"] = 2200
        # Paid Q3 discounted = 8000 (A) + 12000 (B) + 5000 (C) = 25000; L4 refund = 3000 ->
        # B Q3 net = 9000, total Q3 = 22000, delta = -5000, QoQ = -18.52%
        with tempfile.TemporaryDirectory() as tmp:
            seed_file = Path(tmp) / "custom_seed_l4_3000.json"
            seed_file.write_text(json.dumps(custom_seed, ensure_ascii=False), encoding="utf-8")

            # Run via CLI --seed-file path as well as constructor
            rep = Demo01EndToEnd().run(
                output_dir=tmp,
                engine=detect_engine("auto").engine_mode,
                argv=["--seed-file", str(seed_file)],
            )
            assert_report_passed(self, rep)

            res = rep["mechanism"]["normal_run"]["result"]
            self.assertEqual(res["q2_total_net_minor"], 27000)
            self.assertEqual(res["q3_total_net_minor"], 22000)
            self.assertEqual(res["total_delta_minor"], -5000)
            self.assertEqual(res["total_qoq_pct"], "-18.52%")
            self.assertEqual(res["product_contributions"]["B"]["q3_net_minor"], 9000)
            self.assertIn("220.00 元（22000 分）", res["l6_verified_narrative"])
            self.assertIn("-18.52%", res["l6_verified_narrative"])
            self.assertNotIn("23000", res["l6_verified_narrative"])

            # Cross-process recovery must also match the swapped dataset (22000)
            rec_res = rep["mechanism"]["cross_process_recovery"]["recovered_result"]
            self.assertEqual(rec_res["q3_total_net_minor"], 22000)
            self.assertEqual(
                rep["mechanism"]["cross_process_recovery"]["recovered_evidence_pack"]["physical_tool_calls"],
                1,
            )

    def test_03_l1_l2_l3_static_authz_counterfactuals_no_hardcoded_true(self) -> None:
        self._require_sqlglot()
        # Ensure L1/L2/L3 functions are genuine checks (source inspection + counterfactual behavior)
        for fn in (
            verify_l1_contract_alignment,
            verify_l2_pre_agg_and_precision,
            verify_l3_job_and_completeness,
            verify_l6_narrative,
        ):
            src = inspect.getsource(fn)
            self.assertNotIn("return True", src)
            self.assertNotIn("or True", src)

        # AstPolicyGate has no SQL execution method
        self.assertFalse(hasattr(AstPolicyGate, "execute"))

        # Counterfactual: naive join SQL blocked at L2 while governed VQ runs once and passes
        with tempfile.TemporaryDirectory() as tmp:
            mode = detect_engine("auto").engine_mode
            wh = str(Path(tmp) / "wh.db")
            st = str(Path(tmp) / "st.db")
            build_warehouse_db(wh, snapshot_id="S1", engine=mode).close()
            svc = DataAgentThinService(st, wh, engine=mode)

            bad_res = svc.submit_task(
                run_id="r_bad",
                contract=TaskContract(task_id="t_bad", question="bad sql"),
                caller_permissions=DEFAULT_PERMISSIONS,
                override_sql=NAIVE_UNPREAGGREGATED_JOIN_SQL,
            )
            good_res = svc.submit_task(
                run_id="r_good",
                contract=TaskContract(task_id="t_good", question="good sql"),
                caller_permissions=DEFAULT_PERMISSIONS,
            )
            # Counterfactual without L2 pre-agg gate: executing naive join directly inflates Q3 to 35000
            from data_agent_labs.demo_service import post_process_qoq_l5
            from data_agent_labs.engine import open_db

            with open_db(wh, read_only=True, engine=mode) as raw_conn:
                p_vals = (
                    ["2026-04-01", "2026-07-01", "2026-04-01", "2026-10-01"]
                    if mode == "compat"
                    else [
                        __import__("datetime").date(2026, 4, 1),
                        __import__("datetime").date(2026, 7, 1),
                        __import__("datetime").date(2026, 4, 1),
                        __import__("datetime").date(2026, 10, 1),
                    ]
                )
                bypass_rows = raw_conn.execute_dicts(NAIVE_UNPREAGGREGATED_JOIN_SQL, p_vals)
            bypass_q3 = post_process_qoq_l5(bypass_rows)["q3_total_net_minor"]
            self.assertEqual(bypass_q3, 35000)

            assert_counterfactual_gate_bypass(
                self,
                governed_blocked=(bad_res["lifecycle_stage"] == "FAILED_SEMANTICS"),
                counterfactual_blocked=(len(bypass_rows) == 0),
                msg="L2 must block naive un-preaggregated JOIN before execution",
            )
            self.assertEqual(svc.job_cp.count_physical_executions("t_bad"), 0)
            self.assertEqual(good_res["release_status"], "FORMAL_RELEASED")
            self.assertEqual(svc.job_cp.count_physical_executions("t_good"), 1)

    def test_04_cli_exercises_snapshot_budget_and_principal(self) -> None:
        self._require_sqlglot()
        with tempfile.TemporaryDirectory() as tmp:
            # S0 -> INCOMPLETE & UNRELEASED under FORMAL_REPORTING
            rep_s0 = Demo01EndToEnd().run(
                output_dir=tmp, engine="compat", argv=["--snapshot", "S0"]
            )
            assert_report_passed(self, rep_s0)
            self.assertEqual(
                rep_s0["mechanism"]["interactive_cli_run"]["evidence_pack"]["readiness_gate"][
                    "readiness_state"
                ],
                "INCOMPLETE",
            )
            self.assertEqual(
                rep_s0["mechanism"]["interactive_cli_run"]["status"]["release_status"],
                "UNRELEASED",
            )
            self.assertEqual(
                rep_s0["mechanism"]["interactive_cli_run"]["result"]["q3_total_net_minor"],
                25000,
            )

            # S2 -> UNRELEASED (REVIEW_REQUIRED)
            rep_s2 = Demo01EndToEnd().run(
                output_dir=tmp, engine="compat", argv=["--snapshot", "S2"]
            )
            assert_report_passed(self, rep_s2)
            self.assertEqual(
                rep_s2["mechanism"]["interactive_cli_run"]["status"]["release_status"],
                "UNRELEASED",
            )

            # --context-budget 50 -> WAITING_CLARIFICATION
            rep_b50 = Demo01EndToEnd().run(
                output_dir=tmp, engine="compat", argv=["--context-budget", "50"]
            )
            assert_report_passed(self, rep_b50)
            self.assertEqual(
                rep_b50["mechanism"]["interactive_cli_run"]["status"]["lifecycle_stage"],
                "WAITING_CLARIFICATION",
            )

            # --principal role:east_regional_manager -> 18000 (RLS scoped)
            rep_east = Demo01EndToEnd().run(
                output_dir=tmp, engine="compat", argv=["--principal", "role:east_regional_manager"]
            )
            assert_report_passed(self, rep_east)
            self.assertEqual(
                rep_east["mechanism"]["interactive_cli_run"]["result"]["q3_total_net_minor"],
                18000,
            )

    def test_05_m7_l3_truncation_reason_and_recovery_order(self) -> None:
        """Pre-fix failing test for M-7: L3 must hit truncation branch, no hardcoded context_version, check DONE before reconciling."""
        self._require_sqlglot()
        sig = inspect.signature(DataAgentThinService.recover_interrupted_run)
        self.assertIsNone(
            sig.parameters["context_version"].default,
            "recover_interrupted_run must not hardcode default context_version",
        )
        rep = Demo01EndToEnd().run(engine=detect_engine("auto").engine_mode)
        assert_report_passed(self, rep)
        self.assertEqual(
            rep["boundaries"]["l3_negative_check"]["reason"],
            "L3_RESULT_TRUNCATED:returned=2!=total=10",
        )
        # Verify recover_interrupted_run inspects job DONE BEFORE marking RECONCILED_FROM_BACKEND_DONE
        with tempfile.TemporaryDirectory() as tmp:
            wh = str(Path(tmp) / "wh.db")
            st = str(Path(tmp) / "st.db")
            build_warehouse_db(wh, snapshot_id="S1", engine="compat").close()
            svc = DataAgentThinService(st, wh, engine="compat")
            c = TaskContract(task_id="t_not_done", question="failed job recovery check")
            svc.task_store.save_task_plan(c, [{"step": 1}], __import__("data_agent_labs.contracts", fromlist=["TaskLifecycleStage"]).TaskLifecycleStage.RUNNING, active_attempt_id="r_fail")
            svc.task_store.register_attempt_wal("r_fail", c.task_id, 1, "job_fail_m7", "WAL_REGISTERED")
            svc.job_cp.submit_or_execute_job(
                job_id="job_fail_m7",
                task_id=c.task_id,
                attempt_id="r_fail",
                sql_text="SELECT 1",
                inject_job_failed=True,
            )
            st_out = svc.recover_interrupted_run(
                "r_fail",
                c,
                expected_sql="SELECT 1",
                context_version="finance-ctx-20261108-r2",
            )
            self.assertEqual(st_out["lifecycle_stage"], "FAILED_SEMANTICS")
            attempts = svc.task_store.get_task_summary(c.task_id, revision_no=1)["attempts"]
            self.assertEqual(attempts[0]["status"], "RECOVERY_JOB_NOT_DONE")
            self.assertFalse(attempts[0]["reconciled_from_job"])

    def test_06_r11_missing_job_recovery_fb03_chapters_and_r8_summary(self) -> None:
        """Pre-fix failing test for R-11 (missing job), FB-03 (DEMO-01 book_chapters), and R-8 summary."""
        self._require_sqlglot()
        from data_agent_labs.contracts import TaskLifecycleStage
        from data_agent_labs.registry import get_lab_spec

        # FB-03: DEMO-01 chapters must match LAB_PLAN Section 6.1 (Ch01, Ch06-09, Ch12, Ch13)
        expected_chapters = ("Ch01", "Ch06-Ch09", "Ch12", "Ch13")
        self.assertEqual(Demo01EndToEnd.book_chapters, expected_chapters)
        self.assertEqual(get_lab_spec("DEMO-01").book_chapters, expected_chapters)

        # R-8: boundaries summary should not hardcode literal "(0 泄漏)"
        run_src = (_LABS_ROOT / "labs" / "demo01_end_to_end" / "run_demo01.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("（0 泄漏）", run_src)

        # R-11: Recovery when WAL references a planned_job_id that does NOT exist in jobs_get
        with tempfile.TemporaryDirectory() as tmp:
            wh = str(Path(tmp) / "wh.db")
            st = str(Path(tmp) / "st.db")
            build_warehouse_db(wh, snapshot_id="S1", engine="compat").close()
            svc = DataAgentThinService(st, wh, engine="compat")
            c = TaskContract(task_id="t_missing_job", question="Missing backend job recovery check")
            svc.task_store.save_task_plan(
                c, [{"step": 1}], TaskLifecycleStage.RUNNING, active_attempt_id="r_missing"
            )
            svc.task_store.register_attempt_wal(
                "r_missing", c.task_id, 1, "job_does_not_exist", "WAL_REGISTERED"
            )
            st_out = svc.recover_interrupted_run(
                "r_missing",
                c,
                expected_sql="SELECT 1",
                context_version="finance-ctx-20261108-r2",
            )
            self.assertEqual(st_out["lifecycle_stage"], "FAILED_SEMANTICS")
            self.assertEqual(st_out["release_status"], "UNRELEASED")
            self.assertEqual(svc.job_cp.count_physical_executions(c.task_id), 0)
            attempts = svc.task_store.get_task_summary(c.task_id, revision_no=1)["attempts"]
            self.assertEqual(attempts[0]["status"], "RECOVERY_JOB_NOT_DONE")
            self.assertEqual(attempts[0]["error_detail"], "backend_state=MISSING")
            self.assertFalse(attempts[0]["reconciled_from_job"])

    def test_07_c4_dynamic_summaries_no_hardcoded_conclusions(self) -> None:
        """Pre-fix failing test for C-4: DEMO-01 summaries must interpolate runtime metrics/statuses."""
        run_src = (_LABS_ROOT / "labs" / "demo01_end_to_end" / "run_demo01.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("以 1 次 SQL 物理执行", run_src)
        self.assertNotIn("零重跑恢复为 FORMAL_RELEASED", run_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
