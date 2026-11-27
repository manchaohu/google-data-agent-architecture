#!/usr/bin/env python3
"""LAB-01: 任务状态与断流恢复 (Task State & Crash Recovery).

Aligned with《Google Data Agent 架构解析》Ch02, Ch06 (6.2), Ch08 (8.1.2, 8.3.1-8.3.3), Ch09 (9.3.1).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, Optional

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import compute_all_benchmarks, load_catalog_json  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskContract,
    TaskLifecycleStage,
    mark_simulated,
    mark_stub,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.recovery import (  # noqa: E402
    LocalBackendJobControlPlane,
    SQLiteTaskStateStore,
)


CRASH_EXIT_CODE = 42


class NestedRetrySimulatorStub:
    """Deterministic [STUB] executing client outer retries × server inner SQL retries (Ch08 8.3.1)."""

    @staticmethod
    def simulate(
        client_retries: int,
        server_retries: int,
        *,
        cp: Optional[LocalBackendJobControlPlane] = None,
        store: Optional[SQLiteTaskStateStore] = None,
        sql_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        c_n = int(client_retries)
        s_n = int(server_retries)
        executed = 0
        if cp is not None and store is not None and sql_text is not None:
            nested_task_id = "T_LAB01_NESTED_RETRY"
            store.save_task_plan(
                TaskContract(task_id=nested_task_id, question="Nested retry amplification"),
                [{"step": 1, "action": "NESTED_RETRY_EXEC"}],
                TaskLifecycleStage.RUNNING,
            )
            for c_idx in range(1, c_n + 1):
                for s_idx in range(1, s_n + 1):
                    cp.submit_or_execute_job(
                        job_id=f"job_{nested_task_id}_c{c_idx}_s{s_idx}",
                        task_id=nested_task_id,
                        attempt_id=f"att_c{c_idx}_s{s_idx}",
                        sql_text=sql_text,
                        allow_duplicate_without_idempotency=True,
                    )
            executed = cp.count_physical_executions(nested_task_id)
        return mark_stub(
            "NestedRetrySimulatorStub",
            {
                "client_retries": c_n,
                "server_retries": s_n,
                "backend_recorded_executions": executed,
                "worst_case_physical_executions": executed if cp is not None else c_n * s_n,
            },
            rule_basis="client_outer_retries_x_server_inner_retries_real_backend_calls",
        )


def _metric_sql(metric_version: str = "v2") -> str:
    cat = load_catalog_json()
    key = "vq_discounted_sales_total_v1" if metric_version == "v1" else "vq_net_sales_total_v2"
    return cat["verified_queries"][key]["sql_template"].format(
        start_date="2026-07-01", end_date="2026-10-01"
    )


def run_worker_subprocess(
    *,
    state_db_path: str,
    warehouse_db_path: str,
    task_id: str,
    revision_no: int,
    mode: str,
    crash_point: str = "after_job",
    engine: str = "auto",
    metric_version: str = "v2",
) -> Optional[Dict[str, Any]]:
    """Run inside a child OS process; ``os._exit(42)`` performs a true abrupt crash without cleanup."""
    store = SQLiteTaskStateStore(state_db_path)
    cp = LocalBackendJobControlPlane(state_db_path, warehouse_db_path, engine=engine)
    contract = TaskContract(
        task_id=task_id,
        question=f"计算 2026Q3 销售额（{metric_version} 口径）",
        metric_id="discounted_sales_v1" if metric_version == "v1" else "net_sales_v2",
        definition_version=metric_version,
        revision_no=revision_no,
    )
    sql_text = _metric_sql(metric_version)
    deterministic_job_id = f"job_{task_id}_rev{revision_no}"
    plan_steps = [
        {"step": 1, "action": "LOCK_TASK_CONTRACT", "contract_hash": contract.contract_hash},
        {"step": 2, "action": "EXECUTE_GOVERNED_SQL", "planned_job_id": deterministic_job_id},
        {"step": 3, "action": "VERIFY_AND_PUBLISH_ONCE"},
    ]

    if mode == "crash_worker":
        attempt_id = f"{task_id}_r{revision_no}_att_01"
        store.save_task_plan(
            contract, plan_steps, TaskLifecycleStage.RUNNING, active_attempt_id=attempt_id
        )
        store.register_attempt_wal(
            attempt_id=attempt_id,
            task_id=task_id,
            revision_no=revision_no,
            planned_job_id=deterministic_job_id,
            status="WAL_REGISTERED",
        )
        store.record_event(
            task_id,
            "WAL_JOB_ID_LOCKED",
            {"planned_job_id": deterministic_job_id, "crash_point": crash_point},
            revision_no=revision_no,
            attempt_id=attempt_id,
        )

        # True abrupt crash BEFORE job submission: process exits immediately without writing interrupt state
        if crash_point == "before_job":
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(CRASH_EXIT_CODE)

        # Submit backend job (completes DONE)
        job_rec = cp.submit_or_execute_job(
            job_id=deterministic_job_id,
            task_id=task_id,
            attempt_id=attempt_id,
            sql_text=sql_text,
            allow_duplicate_without_idempotency=False,
        )

        # True abrupt crash AFTER job DONE, BEFORE local commit: NO interrupt status written!
        if crash_point == "after_job":
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(CRASH_EXIT_CODE)

        # Reconcile/verify locally, then crash BEFORE publish_once
        store.update_attempt(attempt_id, "JOB_DONE_UNPUBLISHED", reconciled=False)
        if crash_point == "before_publish":
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(CRASH_EXIT_CODE)

        # Normal non-crash completion path (if ever called without crash)
        rows = json.loads(job_rec["result_json"])
        pub, created_new = store.publish_once(
            task_id=task_id,
            revision_no=revision_no,
            job_id=deterministic_job_id,
            result_payload=rows,
            evidence_payload={"task_id": task_id, "job_id": deterministic_job_id, "rows": rows},
            enforce_idempotency=True,
        )
        store.update_task_stage(task_id, TaskLifecycleStage.COMPLETED, revision_no=revision_no)
        return {"publication": pub, "created_new": created_new}

    if mode == "recover":
        return recover_task_revision(
            state_db_path=state_db_path,
            warehouse_db_path=warehouse_db_path,
            task_id=task_id,
            revision_no=revision_no,
            engine=engine,
            metric_version=metric_version,
        )

    raise ValueError(f"Unsupported worker mode: {mode!r}")


def recover_task_revision(
    *,
    state_db_path: str,
    warehouse_db_path: str,
    task_id: str,
    revision_no: int,
    engine: str = "auto",
    metric_version: str = "v2",
    max_retries: int = 2,
    inject_retry_failed: bool = False,
) -> Dict[str, Any]:
    """Recovery coordinator: inspects WAL + jobs.get(planned_job_id) without blindly re-running SQL."""
    store = SQLiteTaskStateStore(state_db_path)
    cp = LocalBackendJobControlPlane(state_db_path, warehouse_db_path, engine=engine)
    summary_before = store.get_task_summary(task_id, revision_no=revision_no)
    if not summary_before["plan"]:
        raise RuntimeError(f"Task ({task_id}, rev={revision_no}) missing from WAL")

    last_attempt = summary_before["attempts"][-1]
    planned_job_id = last_attempt["planned_job_id"]
    rec_attempt_id = f"{task_id}_r{revision_no}_recover"

    if not planned_job_id:
        # Blind window (no job handle recorded before disconnect) -> cannot guarantee zero-resend
        store.update_attempt(last_attempt["attempt_id"], "TRANSPORT_UNKNOWN_ABANDONED")
        store.update_task_stage(
            task_id, TaskLifecycleStage.TRANSPORT_INTERRUPTED, revision_no=revision_no
        )
        return {
            "task_id": task_id,
            "revision_no": revision_no,
            "status": "TRANSPORT_UNKNOWN_ABANDONED",
            "physical_tool_calls": cp.count_physical_executions(task_id),
            "publication_count": summary_before["publication_count"],
        }

    job_meta = cp.jobs_get(planned_job_id)
    reconciled_existing = False
    bounded_retry_triggered = False

    if job_meta is not None and job_meta["state"] == "DONE":
        q_res = cp.jobs_get_query_results(planned_job_id)
        rows = q_res["rows"] if q_res else []
        reconciled_existing = True
        used_job_id = planned_job_id
        store.update_attempt(
            last_attempt["attempt_id"],
            "RECONCILED_FROM_BACKEND_DONE",
            reconciled=True,
        )
        store.record_event(
            task_id,
            "CONTROL_PLANE_JOB_RECONCILED",
            {"job_id": used_job_id, "re_executed_sql": False},
            revision_no=revision_no,
            attempt_id=rec_attempt_id,
        )
    elif job_meta is not None and job_meta["state"] == "FAILED":
        # Backend job FAILED -> bounded retry with CAS switch of active_attempt_id & exhausted terminal guard (M-8)
        bounded_retry_triggered = True
        attempt_no = len(summary_before["attempts"]) + 1
        if len(summary_before["attempts"]) >= max_retries:
            store.update_task_stage(task_id, TaskLifecycleStage.ABORTED_BUDGET, revision_no=revision_no)
            store.record_event(
                task_id,
                "BOUNDED_RETRY_EXHAUSTED",
                {"attempts": len(summary_before["attempts"]), "max_retries": max_retries},
                revision_no=revision_no,
                attempt_id=last_attempt["attempt_id"],
            )
            return {
                "task_id": task_id,
                "revision_no": revision_no,
                "status": "RETRY_EXHAUSTED_TERMINAL",
                "used_job_id": planned_job_id,
                "reconciled_existing_job": False,
                "bounded_retry_triggered": True,
                "physical_tool_calls": cp.count_physical_executions(task_id),
                "publication_count": summary_before["publication_count"],
                "created_new_publication": False,
                "lifecycle_stage": TaskLifecycleStage.ABORTED_BUDGET.value,
            }

        retry_att_id = f"{task_id}_r{revision_no}_att_{attempt_no:02d}_retry"
        retry_job_id = f"{planned_job_id}_retry{attempt_no}"
        cas_ok, _next_ver = store.start_new_attempt_with_cas(
            task_id,
            revision_no,
            retry_att_id,
            retry_job_id,
            expected_state_version=summary_before["plan"]["state_version"],
        )
        if not cas_ok:
            raise RuntimeError(f"CAS switch failed when scheduling retry attempt for {task_id}")
        store.update_attempt(retry_att_id, "BOUNDED_RETRY_AFTER_BACKEND_FAILED", reconciled=False)

        job_rec = cp.submit_or_execute_job(
            job_id=retry_job_id,
            task_id=task_id,
            attempt_id=retry_att_id,
            sql_text=_metric_sql(metric_version),
            allow_duplicate_without_idempotency=False,
            inject_job_failed=inject_retry_failed,
        )
        if job_rec["state"] != "DONE" or not job_rec.get("result_json"):
            store.update_attempt(
                retry_att_id,
                "RETRY_FAILED_ON_BACKEND",
                reconciled=False,
                error_detail=job_rec.get("error_detail"),
            )
            store.update_task_stage(task_id, TaskLifecycleStage.ABORTED_BUDGET, revision_no=revision_no)
            store.record_event(
                task_id,
                "BOUNDED_RETRY_EXHAUSTED",
                {"failed_job_id": retry_job_id, "attempts": attempt_no, "max_retries": max_retries},
                revision_no=revision_no,
                attempt_id=retry_att_id,
            )
            summary_exhausted = store.get_task_summary(task_id, revision_no=revision_no)
            return {
                "task_id": task_id,
                "revision_no": revision_no,
                "status": "RETRY_EXHAUSTED_TERMINAL",
                "used_job_id": retry_job_id,
                "reconciled_existing_job": False,
                "bounded_retry_triggered": True,
                "physical_tool_calls": cp.count_physical_executions(task_id),
                "publication_count": summary_exhausted["publication_count"],
                "created_new_publication": False,
                "lifecycle_stage": summary_exhausted["plan"]["lifecycle_stage"],
            }

        rows = json.loads(job_rec["result_json"])
        used_job_id = retry_job_id
        store.update_attempt(retry_att_id, "COMPLETED_AFTER_BOUNDED_RETRY", reconciled=False)
        store.record_event(
            task_id,
            "BOUNDED_RETRY_SUCCEEDED",
            {"failed_job_id": planned_job_id, "retry_job_id": retry_job_id},
            revision_no=revision_no,
            attempt_id=retry_att_id,
        )
    else:
        # Crash happened BEFORE job reached backend (`before_job`) -> submit once cleanly
        job_rec = cp.submit_or_execute_job(
            job_id=planned_job_id,
            task_id=task_id,
            attempt_id=rec_attempt_id,
            sql_text=_metric_sql(metric_version),
            allow_duplicate_without_idempotency=False,
        )
        rows = json.loads(job_rec["result_json"])
        used_job_id = planned_job_id
        store.update_attempt(last_attempt["attempt_id"], "SUBMITTED_ON_RECOVERY", reconciled=False)

    pub_record, created_new = store.publish_once(
        task_id=task_id,
        revision_no=revision_no,
        job_id=used_job_id,
        result_payload=rows,
        evidence_payload={"task_id": task_id, "revision_no": revision_no, "job_id": used_job_id, "rows": rows},
        enforce_idempotency=True,
    )
    store.update_task_stage(task_id, TaskLifecycleStage.COMPLETED, revision_no=revision_no)
    summary_after = store.get_task_summary(task_id, revision_no=revision_no)
    return {
        "task_id": task_id,
        "revision_no": revision_no,
        "used_job_id": used_job_id,
        "reconciled_existing_job": reconciled_existing,
        "bounded_retry_triggered": bounded_retry_triggered,
        "physical_tool_calls": cp.count_physical_executions(task_id),
        "publication_count": summary_after["publication_count"],
        "created_new_publication": created_new,
        "delivered_value_minor": int(rows[0]["value_minor"]),
        "lifecycle_stage": summary_after["plan"]["lifecycle_stage"],
        "publication_id": pub_record["publication_id"],
    }


class Lab01TaskRecovery(BaseLab):
    lab_id = "LAB-01"
    title = "任务状态与断流恢复 (Task State & Crash Recovery)"
    folder_name = "lab01_task_recovery"
    book_chapters = ("Ch02", "Ch06 (6.2)", "Ch08 (8.1.2, 8.3.1-8.3.3)", "Ch09 (9.3.1)")
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--crash-point",
            choices=["before_job", "after_job", "before_publish"],
            default="after_job",
            help="Subprocess os._exit crash point (default: after_job)",
        )
        parser.add_argument(
            "--client-retries",
            type=int,
            default=3,
            help="Outer client retry count for nested retry amplification demo (default: 3)",
        )
        parser.add_argument(
            "--server-retries",
            type=int,
            default=3,
            help="Inner server SQL retry count for nested retry amplification demo (default: 3)",
        )

    def _init_dbs(self, ctx: LabContext) -> Dict[str, str]:
        if not hasattr(ctx, "_lab01_paths"):
            wh = str(ctx.temp_dir / "warehouse_s1.db")
            st = str(ctx.temp_dir / "task_state.sqlite")
            with build_warehouse_db(wh, snapshot_id="S1", engine=ctx.capabilities.engine_mode):
                pass
            ctx._lab01_paths = {"warehouse": wh, "state": st}  # type: ignore[attr-defined]
        return ctx._lab01_paths  # type: ignore[attr-defined]

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        paths = self._init_dbs(ctx)
        store = SQLiteTaskStateStore(paths["state"])
        cp = LocalBackendJobControlPlane(
            paths["state"], paths["warehouse"], engine=ctx.capabilities.engine_mode
        )
        sql_text = _metric_sql("v2")

        # 1. Naive resend after transport disconnect: 2 physical runs, 2 publications
        naive_task_id = "T_LAB01_NAIVE_RESEND"
        c_naive = TaskContract(task_id=naive_task_id, question="Naive retry baseline")
        store.save_task_plan(c_naive, [{"step": 1, "action": "NAIVE_RUN"}], TaskLifecycleStage.RUNNING)
        job_id_base = f"job_{naive_task_id}_rev1"
        j1 = cp.submit_or_execute_job(
            job_id=job_id_base,
            task_id=naive_task_id,
            attempt_id="att_1",
            sql_text=sql_text,
            allow_duplicate_without_idempotency=True,
        )
        store.publish_once(
            task_id=naive_task_id,
            revision_no=1,
            job_id=j1["job_id"],
            result_payload=json.loads(j1["result_json"]),
            evidence_payload={"attempt": 1},
            enforce_idempotency=False,
        )
        j2 = cp.submit_or_execute_job(
            job_id=job_id_base,
            task_id=naive_task_id,
            attempt_id="att_2",
            sql_text=sql_text,
            allow_duplicate_without_idempotency=True,
        )
        store.publish_once(
            task_id=naive_task_id,
            revision_no=1,
            job_id=j2["job_id"],
            result_payload=json.loads(j2["result_json"]),
            evidence_payload={"attempt": 2},
            enforce_idempotency=False,
        )

        phys_calls = cp.count_physical_executions(naive_task_id)
        pub_count = store.get_task_summary(naive_task_id)["publication_count"]
        self.check("baseline_naive_physical_calls_2", phys_calls, 2)
        self.check("baseline_naive_publication_count_2", pub_count, 2)

        # 2. Nested retry amplification: actually execute client_retries × server_retries attempts
        nested = NestedRetrySimulatorStub.simulate(
            ctx.args.client_retries,
            ctx.args.server_retries,
            cp=cp,
            store=store,
            sql_text=sql_text,
        )
        worst_execs = nested["decision"]["backend_recorded_executions"]
        self.check(
            "baseline_nested_retry_amplification",
            worst_execs,
            int(ctx.args.client_retries) * int(ctx.args.server_retries),
        )

        return {
            "naive_resend": {
                "physical_tool_calls": phys_calls,
                "publication_count": pub_count,
            },
            "nested_retry_stub": nested,
            "summary": f"无 WAL 对账时断流重发执行 {phys_calls} 次、发布 {pub_count} 次；嵌套重试 {ctx.args.client_retries}×{ctx.args.server_retries}={worst_execs} 次",
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        paths = self._init_dbs(ctx)
        bm = compute_all_benchmarks()
        store = SQLiteTaskStateStore(paths["state"])
        cp = LocalBackendJobControlPlane(
            paths["state"], paths["warehouse"], engine=ctx.capabilities.engine_mode
        )

        # 1. Real subprocess crash with os._exit(42) (writes NO interrupted status)
        gov_task_id = "T_LAB01_GOVERNED_CRASH"
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(_LABS_ROOT), str(_LABS_ROOT / "src")])
        env["DATA_AGENT_ENGINE"] = ctx.capabilities.engine_mode
        crash_cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker-mode",
            "crash_worker",
            "--state-db",
            paths["state"],
            "--warehouse-db",
            paths["warehouse"],
            "--task-id",
            gov_task_id,
            "--revision-no",
            "1",
            "--crash-point",
            ctx.args.crash_point,
            "--engine",
            ctx.capabilities.engine_mode,
        ]
        crash_proc = subprocess.run(
            crash_cmd, capture_output=True, text=True, env=env, check=False
        )
        self.check("governed_crash_exit_code_42", crash_proc.returncode, CRASH_EXIT_CODE)

        # Inspect DB right after crash: crashed process did NOT write an interrupt stage!
        mid_summary = store.get_task_summary(gov_task_id, revision_no=1)
        stage_after_crash = mid_summary["plan"]["lifecycle_stage"]
        self.check("crash_process_wrote_no_interrupt_stage", stage_after_crash, "RUNNING")

        # 2. Recover in fresh subprocess
        recover_cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker-mode",
            "recover",
            "--state-db",
            paths["state"],
            "--warehouse-db",
            paths["warehouse"],
            "--task-id",
            gov_task_id,
            "--revision-no",
            "1",
            "--engine",
            ctx.capabilities.engine_mode,
        ]
        rec_proc = subprocess.run(
            recover_cmd, capture_output=True, text=True, env=env, check=True
        )
        rec_first = json.loads(rec_proc.stdout.strip())
        self.check("governed_recovery_physical_calls_1", rec_first["physical_tool_calls"], 1)
        self.check("governed_recovery_publication_count_1", rec_first["publication_count"], 1)
        self.check("governed_recovery_created_new_pub", rec_first["created_new_publication"], True)
        self.check(
            "governed_recovery_delivered_23000",
            rec_first["delivered_value_minor"],
            bm["q3_v2_net_s1_minor"],
        )

        # 3. Second recovery is idempotent (no new physical call or publication)
        rec_second = recover_task_revision(
            state_db_path=paths["state"],
            warehouse_db_path=paths["warehouse"],
            task_id=gov_task_id,
            revision_no=1,
            engine=ctx.capabilities.engine_mode,
        )
        self.check("second_recovery_physical_calls_1", rec_second["physical_tool_calls"], 1)
        self.check("second_recovery_publication_count_1", rec_second["publication_count"], 1)
        self.check("second_recovery_no_new_pub", rec_second["created_new_publication"], False)

        # 4. Backend job FAILED branch -> bounded retry with new attempt succeeds once
        failed_task_id = "T_LAB01_BACKEND_FAILED_RETRY"
        c_fail = TaskContract(task_id=failed_task_id, question="Backend job failed recovery")
        fail_att_1 = f"{failed_task_id}_r1_att_01"
        fail_job_1 = f"job_{failed_task_id}_rev1"
        store.save_task_plan(
            c_fail, [{"step": 1, "action": "RUN"}], TaskLifecycleStage.RUNNING, active_attempt_id=fail_att_1
        )
        store.register_attempt_wal(fail_att_1, failed_task_id, 1, fail_job_1, "WAL_REGISTERED")
        cp.submit_or_execute_job(
            job_id=fail_job_1,
            task_id=failed_task_id,
            attempt_id=fail_att_1,
            sql_text=_metric_sql("v2"),
            inject_job_failed=True,
        )
        rec_failed = recover_task_revision(
            state_db_path=paths["state"],
            warehouse_db_path=paths["warehouse"],
            task_id=failed_task_id,
            revision_no=1,
            engine=ctx.capabilities.engine_mode,
        )
        self.check_true("backend_failed_triggered_bounded_retry", rec_failed["bounded_retry_triggered"])
        self.check("backend_failed_recovery_delivered_23000", rec_failed["delivered_value_minor"], 23000)
        self.check("backend_failed_recovery_publication_1", rec_failed["publication_count"], 1)

        # 5. Stale late receipt from att_01 arriving after att_02 blocked by state_version CAS (Ch08 8.3.3)
        cas_task_id = "T_LAB01_STALE_RECEIPT_CAS"
        c_cas = TaskContract(task_id=cas_task_id, question="Stale receipt CAS protection")
        v1_ver = store.save_task_plan(
            c_cas, [{"step": 1}], TaskLifecycleStage.RUNNING, active_attempt_id="att_01"
        )
        store.register_attempt_wal("att_01", cas_task_id, 1, "job_cas_1", "WAL_REGISTERED")
        switched, v2_ver = store.start_new_attempt_with_cas(
            cas_task_id, 1, "att_02", "job_cas_2", expected_state_version=v1_ver
        )
        att02_committed = store.conditional_commit_attempt(
            task_id=cas_task_id,
            revision_no=1,
            attempt_id="att_02",
            expected_state_version=v2_ver,
            new_stage=TaskLifecycleStage.COMPLETED,
        )
        stale_att01_applied = store.conditional_commit_attempt(
            task_id=cas_task_id,
            revision_no=1,
            attempt_id="att_01",
            expected_state_version=v1_ver,
            new_stage=TaskLifecycleStage.FAILED_SEMANTICS,
        )
        self.check_true("cas_switched_to_att02", switched)
        self.check_true("att02_commit_succeeded", att02_committed)
        self.check("stale_att01_receipt_rejected", stale_att01_applied, False)

        # 6. Revision isolation: rev=2 switches to v1 (25000) without polluting rev=1 (23000)
        c_rev2 = TaskContract(
            task_id=gov_task_id,
            question="Revision 2 switches to v1 metric",
            metric_id="discounted_sales_v1",
            definition_version="v1",
            revision_no=2,
        )
        att_rev2 = f"{gov_task_id}_r2_att_01"
        store.save_task_plan(
            c_rev2, [{"step": 1, "action": "RUN_V1"}], TaskLifecycleStage.RUNNING, active_attempt_id=att_rev2
        )
        store.register_attempt_wal(att_rev2, gov_task_id, 2, f"job_{gov_task_id}_rev2")
        rec_rev2 = recover_task_revision(
            state_db_path=paths["state"],
            warehouse_db_path=paths["warehouse"],
            task_id=gov_task_id,
            revision_no=2,
            engine=ctx.capabilities.engine_mode,
            metric_version="v1",
        )
        rev1_pub_val = int(
            json.loads(store.get_task_summary(gov_task_id, revision_no=1)["publications"][0]["result_json"])[0]["value_minor"]
        )
        self.check("revision_2_v1_delivered_25000", rec_rev2["delivered_value_minor"], bm["q3_v1_discounted_minor"])
        self.check("revision_1_isolated_still_23000", rev1_pub_val, bm["q3_v2_net_s1_minor"])

        return {
            "crash_point": ctx.args.crash_point,
            "crash_exit_code": crash_proc.returncode,
            "stage_after_crash_without_handler": stage_after_crash,
            "recovery_first": rec_first,
            "recovery_second": rec_second,
            "backend_failed_recovery": rec_failed,
            "stale_receipt_cas": {
                "att02_committed": att02_committed,
                "stale_att01_applied": stale_att01_applied,
            },
            "revision_isolation": {
                "revision_1_minor": rev1_pub_val,
                "revision_2_minor": rec_rev2["delivered_value_minor"],
            },
            "simulated_control_plane": mark_simulated(
                "jobs_get_control_plane", "SQLite-backed jobs.get shape"
            ),
            "summary": (
                f"os._exit(42) 崩溃后经 WAL+jobs.get 恢复：物理执行={rec_first['physical_tool_calls']} 次、"
                f"发布={rec_first['publication_count']} 次、净额={rec_first['delivered_value_minor']} 分；"
                f"rev2={rec_rev2['delivered_value_minor']} 分未污染 rev1={rev1_pub_val} 分"
            ),
            "cause": "预写 planned_job_id + jobs.get 先对账 + (task_id, revision_no, contract_hash) 发布幂等键 + state_version CAS",
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, str]:
        base_calls = baseline_res["naive_resend"]["physical_tool_calls"]
        nested_calls = baseline_res["nested_retry_stub"]["decision"]["backend_recorded_executions"]
        gov_calls = mechanism_res["recovery_first"]["physical_tool_calls"]
        gov_pubs = mechanism_res["recovery_first"]["publication_count"]
        return {
            "baseline_summary": str(baseline_res.get("summary", "")),
            "mechanism_summary": str(mechanism_res.get("summary", "")),
            "difference": (
                f"基线重发执行 {base_calls} 次（嵌套实测 {nested_calls} 次）且重复发布；"
                f"机制在崩溃点下仍仅 {gov_calls} 次物理执行与 {gov_pubs} 次发布"
            ),
            "cause": str(mechanism_res.get("cause", "")),
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        paths = self._init_dbs(ctx)
        store = SQLiteTaskStateStore(paths["state"])

        # Blind window without a job handle -> TRANSPORT_UNKNOWN_ABANDONED (cannot zero-resend recover)
        blind_task_id = "T_LAB01_BLIND_WINDOW"
        c_blind = TaskContract(task_id=blind_task_id, question="Disconnect before handle captured")
        att_blind = f"{blind_task_id}_r1_att_01"
        store.save_task_plan(
            c_blind, [{"step": 1, "action": "CALL_WITHOUT_JOB_ID"}], TaskLifecycleStage.RUNNING, active_attempt_id=att_blind
        )
        store.register_attempt_wal(att_blind, blind_task_id, 1, planned_job_id=None, status="IN_FLIGHT_NO_HANDLE")
        blind_rec = recover_task_revision(
            state_db_path=paths["state"],
            warehouse_db_path=paths["warehouse"],
            task_id=blind_task_id,
            revision_no=1,
            engine=ctx.capabilities.engine_mode,
        )
        self.check("boundary_blind_window_abandoned", blind_rec["status"], "TRANSPORT_UNKNOWN_ABANDONED")
        self.check("boundary_blind_window_no_publication", blind_rec["publication_count"], 0)
        return {
            "blind_window_outcome": blind_rec,
            "summary": "未捕获作业句柄的盲区窗口只能标记 TRANSPORT_UNKNOWN_ABANDONED，无法零重发恢复",
        }

    def evidence_annotations(self, ctx, baseline_res, mechanism_res, boundaries_res):
        return [
            ClaimAnnotation(
                claim_id="LAB01-C1",
                statement="BigQuery jobs.get 支持凭 jobId 回查作业终态与结果；托管 :chat 无客户端预生成 jobId 时盲区断流无法零重发恢复",
                support_type=EvidenceSupportType.G1,
                book_section="Ch08 8.3.1 / 8.3.2",
                local_verification_anchor="recover_task_revision & blind_window_outcome",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB01-C2",
                statement="WAL 预写 planned_job_id + state_version CAS 条件更新 + (task_id, revision_no, contract_hash) 幂等键实现跨进程崩溃零重发与修订隔离",
                support_type=EvidenceSupportType.D1,
                book_section="Ch06 6.2 / Ch08 8.3.2-8.3.3",
                local_verification_anchor="os._exit(42) recovery & stale_receipt_cas & revision_isolation",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB01-C3",
                statement="本地数据集 S1 下 rev=1 交付 23000 分，rev=2 切换 v1 口径交付 25000 分且不污染 rev=1",
                support_type=EvidenceSupportType.X1,
                book_section="Ch08 8.6",
                local_verification_anchor="revision_1_minor == 23000 & revision_2_minor == 25000",
            ).to_dict(),
        ]


def _worker_cli() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--worker-mode", choices=["crash_worker", "recover"], default=None)
    parser.add_argument("--state-db", default=None)
    parser.add_argument("--warehouse-db", default=None)
    parser.add_argument("--task-id", default=None)
    parser.add_argument("--revision-no", type=int, default=1)
    parser.add_argument("--crash-point", default="after_job")
    parser.add_argument("--engine", default="auto")
    args, remaining = parser.parse_known_args()

    if args.worker_mode is not None:
        res = run_worker_subprocess(
            state_db_path=args.state_db,
            warehouse_db_path=args.warehouse_db,
            task_id=args.task_id,
            revision_no=args.revision_no,
            mode=args.worker_mode,
            crash_point=args.crash_point,
            engine=args.engine,
        )
        print(json.dumps(res, ensure_ascii=False))
        return 0
    return Lab01TaskRecovery.cli_main()


if __name__ == "__main__":
    sys.exit(_worker_cli())
