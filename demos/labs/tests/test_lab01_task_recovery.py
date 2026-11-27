"""Tests for LAB-01 task state, real subprocess crash, and recovery (WI-11)."""

from __future__ import annotations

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
    assert_report_passed,
    run_lab_across_available_engines,
)
from data_agent_labs.contracts import TaskContract, TaskLifecycleStage  # noqa: E402
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.recovery import LocalBackendJobControlPlane, SQLiteTaskStateStore  # noqa: E402
from labs.lab01_task_recovery.run_lab01 import (  # noqa: E402
    Lab01TaskRecovery,
    recover_task_revision,
)


class TestLab01TaskRecovery(unittest.TestCase):
    def test_01_section_12_4_key_assertions_across_available_engines(self) -> None:
        runs = run_lab_across_available_engines(Lab01TaskRecovery)
        self.assertGreater(len(runs), 0)

        for mode, rep in runs:
            with self.subTest(engine_mode=mode):
                assert_report_passed(self, rep)
                # LAB_PLAN 12.4 row 1: naive resend -> physical 2, publication 2
                self.assertEqual(rep["baseline"]["naive_resend"]["physical_tool_calls"], 2)
                self.assertEqual(rep["baseline"]["naive_resend"]["publication_count"], 2)
                # LAB_PLAN 12.4 row 2: 3 x 3 nested retries -> worst-case 9
                self.assertEqual(
                    rep["baseline"]["nested_retry_stub"]["decision"]["worst_case_physical_executions"],
                    9,
                )
                # LAB_PLAN 12.4 row 3: WAL + jobs.get recovery & duplicate recovery
                self.assertEqual(rep["mechanism"]["crash_exit_code"], 42)
                self.assertEqual(rep["mechanism"]["stage_after_crash_without_handler"], "RUNNING")
                self.assertEqual(rep["mechanism"]["recovery_first"]["physical_tool_calls"], 1)
                self.assertEqual(rep["mechanism"]["recovery_first"]["publication_count"], 1)
                self.assertEqual(rep["mechanism"]["recovery_first"]["delivered_value_minor"], 23000)
                self.assertEqual(rep["mechanism"]["recovery_second"]["physical_tool_calls"], 1)
                self.assertEqual(rep["mechanism"]["recovery_second"]["publication_count"], 1)
                self.assertFalse(rep["mechanism"]["recovery_second"]["created_new_publication"])
                # LAB_PLAN 12.4 row 4: rev 2 switches to v1=25000, rev 1 remains 23000
                self.assertEqual(rep["mechanism"]["revision_isolation"]["revision_2_minor"], 25000)
                self.assertEqual(rep["mechanism"]["revision_isolation"]["revision_1_minor"], 23000)
                # Boundary: blind window without handle -> TRANSPORT_UNKNOWN_ABANDONED
                self.assertEqual(
                    rep["boundaries"]["blind_window_outcome"]["status"],
                    "TRANSPORT_UNKNOWN_ABANDONED",
                )

    def test_02_counterfactual_disabling_wal_and_idempotency_duplicates_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab01TaskRecovery().run(output_dir=tmp, engine="compat")
            assert_counterfactual_divergence(
                self,
                governed_value=rep["mechanism"]["recovery_first"]["physical_tool_calls"],
                counterfactual_value=rep["baseline"]["naive_resend"]["physical_tool_calls"],
                expected_governed=1,
                expected_counterfactual=2,
                msg="Disabling WAL planned_job_id must duplicate physical executions",
            )
            assert_counterfactual_divergence(
                self,
                governed_value=rep["mechanism"]["recovery_first"]["publication_count"],
                counterfactual_value=rep["baseline"]["naive_resend"]["publication_count"],
                expected_governed=1,
                expected_counterfactual=2,
                msg="Disabling publication idempotency key must duplicate publications",
            )

    def test_03_crash_points_and_retry_cli_exercises(self) -> None:
        # Verify all 3 README exercises match expected values
        for cp in ("before_job", "after_job", "before_publish"):
            with self.subTest(crash_point=cp), tempfile.TemporaryDirectory() as tmp:
                rep = Lab01TaskRecovery().run(
                    output_dir=tmp,
                    engine="compat",
                    argv=["--crash-point", cp],
                )
                assert_report_passed(self, rep)
                self.assertEqual(rep["mechanism"]["recovery_first"]["physical_tool_calls"], 1)
                self.assertEqual(rep["mechanism"]["recovery_first"]["publication_count"], 1)
                self.assertEqual(rep["mechanism"]["recovery_first"]["delivered_value_minor"], 23000)

        with tempfile.TemporaryDirectory() as tmp:
            rep_retry = Lab01TaskRecovery().run(
                output_dir=tmp,
                engine="compat",
                argv=["--client-retries", "2", "--server-retries", "4"],
            )
            assert_report_passed(self, rep_retry)
            self.assertEqual(
                rep_retry["baseline"]["nested_retry_stub"]["decision"]["worst_case_physical_executions"],
                8,
            )

    def test_04_stale_receipt_rejected_and_backend_failed_retried(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wh = str(Path(tmp) / "wh.db")
            st = str(Path(tmp) / "st.sqlite")
            with build_warehouse_db(wh, snapshot_id="S1", engine="compat"):
                pass
            store = SQLiteTaskStateStore(st)
            cp = LocalBackendJobControlPlane(st, wh, engine="compat")

            # Verify backend FAILED job branch triggers bounded retry cleanly
            c = TaskContract(task_id="T_UNIT_FAIL_BRANCH", question="Retry failed backend job")
            store.save_task_plan(c, [{"step": 1}], TaskLifecycleStage.RUNNING, active_attempt_id="att_1")
            store.register_attempt_wal("att_1", c.task_id, 1, "job_fail_1")
            cp.submit_or_execute_job(
                job_id="job_fail_1",
                task_id=c.task_id,
                attempt_id="att_1",
                sql_text="SELECT 23000 AS value_minor",
                inject_job_failed=True,
            )
            rec = recover_task_revision(
                state_db_path=st,
                warehouse_db_path=wh,
                task_id=c.task_id,
                revision_no=1,
                engine="compat",
            )
            self.assertTrue(rec["bounded_retry_triggered"])
            self.assertEqual(rec["physical_tool_calls"], 2)
            self.assertEqual(rec["publication_count"], 1)
            self.assertEqual(rec["delivered_value_minor"], 23000)

            # Verify state_version conditional update rejects stale attempt
            c2 = TaskContract(task_id="T_UNIT_CAS", question="CAS")
            v1 = store.save_task_plan(c2, [{"step": 1}], TaskLifecycleStage.RUNNING, active_attempt_id="att_01")
            ok, v2 = store.start_new_attempt_with_cas("T_UNIT_CAS", 1, "att_02", "j2", expected_state_version=v1)
            self.assertTrue(ok)
            self.assertTrue(
                store.conditional_commit_attempt(
                    task_id="T_UNIT_CAS",
                    revision_no=1,
                    attempt_id="att_02",
                    expected_state_version=v2,
                    new_stage=TaskLifecycleStage.COMPLETED,
                )
            )
            self.assertFalse(
                store.conditional_commit_attempt(
                    task_id="T_UNIT_CAS",
                    revision_no=1,
                    attempt_id="att_01",
                    expected_state_version=v1,
                    new_stage=TaskLifecycleStage.FAILED_SEMANTICS,
                )
            )
            summary = store.get_task_summary("T_UNIT_CAS", revision_no=1)
            self.assertEqual(summary["plan"]["lifecycle_stage"], "COMPLETED")
            self.assertTrue(any(e["event_type"] == "STALE_RECEIPT_REJECTED" for e in summary["events"]))

    def test_05_nested_retry_executes_actual_backend_runs_b4(self) -> None:
        """Pre-fix failing test for B-4: nested retries must execute real backend calls, not a*b."""
        with tempfile.TemporaryDirectory() as tmp:
            rep = Lab01TaskRecovery().run(
                output_dir=tmp, engine="compat", argv=["--client-retries", "3", "--server-retries", "3"]
            )
            assert_report_passed(self, rep)
            dec = rep["baseline"]["nested_retry_stub"]["decision"]
            self.assertEqual(dec["backend_recorded_executions"], 9)
            self.assertNotIn("2~9", rep["comparison"]["difference"])

    def test_06_m8_retry_exhausted_terminal_and_cas_switch(self) -> None:
        """Pre-fix failing test for M-8: repeated backend failure hits terminal state (no IndexError) & CAS switches active_attempt_id."""
        with tempfile.TemporaryDirectory() as tmp:
            wh = str(Path(tmp) / "wh.db")
            st = str(Path(tmp) / "st.sqlite")
            with build_warehouse_db(wh, snapshot_id="S1", engine="compat"):
                pass
            store = SQLiteTaskStateStore(st)
            cp = LocalBackendJobControlPlane(st, wh, engine="compat")

            c = TaskContract(task_id="T_M8_EXHAUST", question="Bounded retry exhaustion")
            store.save_task_plan(c, [{"step": 1}], TaskLifecycleStage.RUNNING, active_attempt_id="att_1")
            store.register_attempt_wal("att_1", c.task_id, 1, "job_fail_1")
            cp.submit_or_execute_job(
                job_id="job_fail_1",
                task_id=c.task_id,
                attempt_id="att_1",
                sql_text="SELECT 23000 AS value_minor",
                inject_job_failed=True,
            )
            rec = recover_task_revision(
                state_db_path=st,
                warehouse_db_path=wh,
                task_id=c.task_id,
                revision_no=1,
                engine="compat",
                max_attempts=2,
                inject_retry_failed=True,
            )
            self.assertEqual(rec["status"], "RETRY_EXHAUSTED_TERMINAL")
            self.assertEqual(rec["publication_count"], 0)
            summary = store.get_task_summary(c.task_id, revision_no=1)
            self.assertNotEqual(summary["plan"]["active_attempt_id"], "att_1")

    def test_07_r11_retries_within_budget_max_3_and_retry_exhausted_terminal(self) -> None:
        """Pre-fix failing test for R-11: max_retries=3 retries until budget exhausted -> RETRY_EXHAUSTED."""
        self.assertTrue(hasattr(TaskLifecycleStage, "RETRY_EXHAUSTED"))
        with tempfile.TemporaryDirectory() as tmp:
            wh = str(Path(tmp) / "wh.db")
            st = str(Path(tmp) / "st.sqlite")
            with build_warehouse_db(wh, snapshot_id="S1", engine="compat"):
                pass
            store = SQLiteTaskStateStore(st)
            cp = LocalBackendJobControlPlane(st, wh, engine="compat")

            c = TaskContract(task_id="T_R11_EXHAUST_3", question="Retry 3 times before exhaustion")
            store.save_task_plan(c, [{"step": 1}], TaskLifecycleStage.RUNNING, active_attempt_id="att_1")
            store.register_attempt_wal("att_1", c.task_id, 1, "job_fail_1")
            cp.submit_or_execute_job(
                job_id="job_fail_1",
                task_id=c.task_id,
                attempt_id="att_1",
                sql_text="SELECT 23000 AS value_minor",
                inject_job_failed=True,
            )
            rec = recover_task_revision(
                state_db_path=st,
                warehouse_db_path=wh,
                task_id=c.task_id,
                revision_no=1,
                engine="compat",
                max_attempts=3,
                inject_retry_failed=True,
            )
            self.assertEqual(rec["status"], "RETRY_EXHAUSTED_TERMINAL")
            self.assertEqual(rec["lifecycle_stage"], TaskLifecycleStage.RETRY_EXHAUSTED.value)
            self.assertEqual(rec["physical_tool_calls"], 3)
            self.assertEqual(rec["total_attempts"], 3)
            self.assertEqual(rec["publication_count"], 0)
            summary = store.get_task_summary(c.task_id, revision_no=1)
            self.assertEqual(len(summary["attempts"]), 3)

    def test_08_c4_c9_max_attempts_param_readme_and_dynamic_summary(self) -> None:
        """Pre-fix failing test for C-4 & C-9: rename max_retries->max_attempts & dynamic boundary summary."""
        import inspect

        sig = inspect.signature(recover_task_revision)
        self.assertIn("max_attempts", sig.parameters)
        self.assertNotIn("max_retries", sig.parameters)

        run_src = (_LABS_ROOT / "labs" / "lab01_task_recovery" / "run_lab01.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("只能标记 TRANSPORT_UNKNOWN_ABANDONED", run_src)

        readme_text = (_LABS_ROOT / "labs" / "lab01_task_recovery" / "README.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("max_attempts", readme_text)
        self.assertIn("RETRY_EXHAUSTED", readme_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
