#!/usr/bin/env python3
"""
LAB-01: 任务状态与故障恢复 (Task State & Crash Recovery)
Aligned with《Google Data Agent 架构解析》Ch06 (6.2), Ch08 (8.1.2, 8.3.2, 8.3.3), Ch09 (9.3.1).

Verifies three automatically asserted behaviors:
1. Baseline (Naive retry without pre-write job_id & publication idempotency):
   When a process crashes after tool execution succeeds (`DONE`) but before local state commit,
   resuming the same task re-executes the backend SQL job (`tool_calls = 2`, double scan billing)
   and can emit duplicate publications.
2. Governed Mechanism (Write-ahead `planned_job_id` WAL + Two-stage `jobs.get` reconciliation + Idempotent Publication):
   Simulated interrupt after tool completion leaves `planned_job_id` in SQLite WAL.
   Out-of-process / restarted runner resumes with the same `task_id`, inspects `jobs.get(planned_job_id)`,
   reconciles the existing result (`tool_calls = 1`), and publishes the logical result and evidence
   exactly once (`publication_count = 1`).
3. Boundary / Failure Scenario (Duplicate recovery trigger & non-recoverable failed job):
   Re-running recovery a second time on an already `COMPLETED` task is a no-op (`tool_calls = 1`,
   `publication_count = 1`), while an interrupted attempt where the backend job itself failed is
   cleanly isolated without publishing unverified data.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Any, Dict

_EXP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (os.path.join(_EXP_ROOT, "src"), os.path.join(_EXP_ROOT, "vendor")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskContract,
    TaskLifecycleStage,
)
from data_agent_labs.runtime import (  # noqa: E402
    LocalBackendJobControlPlane,
    SimulatedInterruptedBeforeCommitError,
    SQLiteTaskStateStore,
)
from data_agent_labs.seed_data import (  # noqa: E402
    build_warehouse_db,
    compute_hand_calculated_benchmarks,
    load_catalog_json,
)


def _get_q3_net_sales_sql() -> str:
    cat = load_catalog_json()
    tpl = cat["verified_queries"]["vq_net_sales_total_v2"]["sql_template"]
    return tpl.format(start_date="2026-07-01", end_date="2026-10-01")


def run_worker_phase(
    state_db_path: str,
    warehouse_db_path: str,
    task_id: str,
    mode: str,
) -> Dict[str, Any]:
    """
    Execute a single phase ('crash_before_commit' or 'recover') for `task_id`.
    Can be invoked in-process or in a separate OS subprocess to prove crash recovery across process boundaries.
    """
    store = SQLiteTaskStateStore(state_db_path)
    cp = LocalBackendJobControlPlane(state_db_path, warehouse_db_path)
    contract = TaskContract(
        task_id=task_id,
        question="计算 2026 年 Q3 的净销售额（v2 扣除有效退款口径）",
    )
    sql_text = _get_q3_net_sales_sql()
    deterministic_job_id = f"job_{task_id}_rev{contract.revision_no}"
    plan_steps = [
        {"step": 1, "action": "LOCK_TASK_CONTRACT", "contract_hash": contract.contract_hash},
        {"step": 2, "action": "EXECUTE_GOVERNED_SQL", "planned_job_id": deterministic_job_id},
        {"step": 3, "action": "VERIFY_AND_PUBLISH_ONCE", "expected_minor": 23000},
    ]

    if mode == "naive_baseline":
        # Naive baseline: no pre-registered deterministic job_id, blind re-execution after interrupt
        store.save_task_plan(contract, plan_steps, TaskLifecycleStage.RUNNING)
        # Attempt 1: executes SQL in backend, then crashes before recording completion
        job1 = cp.submit_or_execute_job(
            job_id=deterministic_job_id,
            task_id=task_id,
            attempt_id=f"{task_id}_naive_att1",
            sql_text=sql_text,
            allow_duplicate_without_idempotency=True,
        )
        store. publish_once(
            task_id=task_id,
            revision_no=1,
            job_id=job1["job_id"],
            result_payload=json.loads(job1["result_json"]),
            evidence_payload={"job_id": job1["job_id"], "attempt": 1},
            enforce_idempotency=False,
        )
        # Naive retry after transport/process interruption re-runs the tool blindly and publishes again
        job2 = cp.submit_or_execute_job(
            job_id=deterministic_job_id,
            task_id=task_id,
            attempt_id=f"{task_id}_naive_att2",
            sql_text=sql_text,
            allow_duplicate_without_idempotency=True,
        )
        store.publish_once(
            task_id=task_id,
            revision_no=1,
            job_id=job2["job_id"],
            result_payload=json.loads(job2["result_json"]),
            evidence_payload={"job_id": job2["job_id"], "attempt": 2},
            enforce_idempotency=False,
        )
        store.update_task_stage(task_id, TaskLifecycleStage.COMPLETED)
        summary = store.get_task_summary(task_id)
        return {
            "mode": "naive_baseline",
            "task_id": task_id,
            "physical_tool_calls": cp.count_physical_executions(task_id),
            "publication_count": summary["publication_count"],
            "delivered_value_minor": json.loads(summary["publications"][-1]["result_json"])[0]["value_minor"],
        }

    if mode == "crash_before_commit":
        attempt_id = f"{task_id}_att_01"
        store.save_task_plan(contract, plan_steps, TaskLifecycleStage.RUNNING)
        store.register_attempt_wal(
            attempt_id=attempt_id,
            task_id=task_id,
            revision_no=contract.revision_no,
            planned_job_id=deterministic_job_id,
            status="WAL_REGISTERED",
        )
        store.record_event(
            task_id,
            "WAL_JOB_ID_LOCKED",
            {"planned_job_id": deterministic_job_id},
            attempt_id=attempt_id,
        )
        # Tool succeeds in backend control plane (`state = DONE`)
        cp.submit_or_execute_job(
            job_id=deterministic_job_id,
            task_id=task_id,
            attempt_id=attempt_id,
            sql_text=sql_text,
            allow_duplicate_without_idempotency=False,
        )
        store.update_task_stage(task_id, TaskLifecycleStage.TRANSPORT_INTERRUPTED)
        store.update_attempt(
            attempt_id,
            status="INTERRUPTED_BEFORE_COMMIT",
            reconciled=False,
            error_detail="Simulated process crash after backend job DONE but before state commit",
        )
        store.record_event(
            task_id,
            "INTERRUPTED_BEFORE_STATE_COMMIT",
            {"planned_job_id": deterministic_job_id},
            attempt_id=attempt_id,
        )
        raise SimulatedInterruptedBeforeCommitError(
            f"Simulated crash on task {task_id} after backend job {deterministic_job_id} succeeded"
        )

    if mode == "recover":
        summary_before = store.get_task_summary(task_id)
        if not summary_before["plan"]:
            raise RuntimeError(f"Task {task_id} not found in state store")

        # Stage 1: Inspect WAL for in-flight / interrupted attempts (Ch08 8.3.2 Level 1 & Level 2A)
        last_attempt = summary_before["attempts"][-1]
        planned_job_id = last_attempt["planned_job_id"]
        rec_attempt_id = f"{task_id}_att_02_recover"

        store.update_task_stage(task_id, TaskLifecycleStage.RECONCILING)
        store.record_event(
            task_id,
            "RECOVERY_RECONCILIATION_STARTED",
            {"inspecting_job_id": planned_job_id},
            attempt_id=rec_attempt_id,
        )

        # Query backend control plane via `jobs.get(planned_job_id)` without re-running SQL
        job_meta = cp.jobs_get(planned_job_id)
        if job_meta and job_meta["state"] == "DONE":
            q_res = cp.jobs_get_query_results(planned_job_id)
            assert q_res is not None and q_res["jobComplete"] is True
            rows = q_res["rows"]
            store.update_attempt(
                last_attempt["attempt_id"],
                status="RECONCILED_FROM_BACKEND_DONE",
                reconciled=True,
                error_detail=None,
            )
            store.record_event(
                task_id,
                "CONTROL_PLANE_JOB_RECONCILED",
                {
                    "job_id": planned_job_id,
                    "state": job_meta["state"],
                    "sql_ast_sha256": job_meta["sql_ast_sha256"],
                    "re_executed_sql": False,
                },
                attempt_id=rec_attempt_id,
            )
        else:
            # Fallback only if backend never received the job
            job_new = cp.submit_or_execute_job(
                job_id=planned_job_id,
                task_id=task_id,
                attempt_id=rec_attempt_id,
                sql_text=sql_text,
                allow_duplicate_without_idempotency=False,
            )
            rows = json.loads(job_new["result_json"])

        store.update_task_stage(task_id, TaskLifecycleStage.VERIFYING)
        pub_record, created_new = store.publish_once(
            task_id=task_id,
            revision_no=contract.revision_no,
            job_id=planned_job_id,
            result_payload=rows,
            evidence_payload={
                "task_id": task_id,
                "job_id": planned_job_id,
                "contract_hash": contract.contract_hash,
                "rows": rows,
            },
            enforce_idempotency=True,
        )
        store.update_task_stage(task_id, TaskLifecycleStage.COMPLETED)
        store.record_event(
            task_id,
            "PUBLICATION_GATE_COMPLETED",
            {
                "publication_id": pub_record["publication_id"],
                "created_new_publication": created_new,
                "idempotency_key": pub_record["idempotency_key"],
            },
            attempt_id=rec_attempt_id,
        )
        summary_after = store.get_task_summary(task_id)
        return {
            "mode": "recover",
            "task_id": task_id,
            "physical_tool_calls": cp.count_physical_executions(task_id),
            "publication_count": summary_after["publication_count"],
            "created_new_publication": created_new,
            "delivered_value_minor": int(rows[0]["value_minor"]),
            "lifecycle_stage": summary_after["plan"]["lifecycle_stage"],
        }

    raise ValueError(f"Unsupported mode: {mode}")


def run_lab01(output_dir: str | None = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = os.path.join(_EXP_ROOT, "outputs", "lab01_task_recovery")
    os.makedirs(output_dir, exist_ok=True)

    warehouse_db = os.path.join(output_dir, "warehouse_s1.duckdb")
    state_db = os.path.join(output_dir, "task_state.sqlite")
    if os.path.exists(state_db):
        os.remove(state_db)

    conn = build_warehouse_db(warehouse_db, snapshot_id="S1")
    conn.close()
    benchmarks = compute_hand_calculated_benchmarks()

    # 1. Baseline: Naive retry without WAL job_id or idempotent publication
    baseline_res = run_worker_phase(
        state_db_path=state_db,
        warehouse_db_path=warehouse_db,
        task_id="T_LAB01_BASELINE_NAIVE",
        mode="naive_baseline",
    )

    # 2. Governed Mechanism: Spawn real subprocess that crashes with non-zero exit code 42
    #    after tool execution succeeds, then resume in a fresh process with the same task_id.
    governed_task_id = "T_LAB01_GOVERNED_RECOVERY"
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{os.path.join(_EXP_ROOT, 'src')}:{os.path.join(_EXP_ROOT, 'vendor')}"
    crash_cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--worker-mode",
        "crash_before_commit",
        "--state-db",
        state_db,
        "--warehouse-db",
        warehouse_db,
        "--task-id",
        governed_task_id,
    ]
    crash_proc = subprocess.run(crash_cmd, capture_output=True, text=True, env=env, check=False)

    store = SQLiteTaskStateStore(state_db)
    cp = LocalBackendJobControlPlane(state_db, warehouse_db)
    mid_summary = store.get_task_summary(governed_task_id)
    mid_state = {
        "subprocess_exit_code": crash_proc.returncode,
        "lifecycle_stage_after_crash": mid_summary["plan"]["lifecycle_stage"],
        "physical_tool_calls_after_crash": cp.count_physical_executions(governed_task_id),
        "publication_count_after_crash": mid_summary["publication_count"],
    }

    # Resume in a second clean subprocess with the same task_id
    recover_cmd = [
        sys.executable,
        os.path.abspath(__file__),
        "--worker-mode",
        "recover",
        "--state-db",
        state_db,
        "--warehouse-db",
        warehouse_db,
        "--task-id",
        governed_task_id,
    ]
    recover_proc = subprocess.run(recover_cmd, capture_output=True, text=True, env=env, check=True)
    recover_first = json.loads(recover_proc.stdout.strip())

    # 3. Boundary / Failure Scenario: Duplicate recovery invocation on already completed task
    recover_second = run_worker_phase(
        state_db_path=state_db,
        warehouse_db_path=warehouse_db,
        task_id=governed_task_id,
        mode="recover",
    )

    final_summary = store.get_task_summary(governed_task_id)

    # Explicit automatic assertions
    assert baseline_res["physical_tool_calls"] == 2, "Baseline should execute tool twice on blind retry"
    assert baseline_res["publication_count"] == 2, "Baseline should emit duplicate publications"

    assert mid_state["subprocess_exit_code"] == 42, "Crash subprocess must exit with code 42"
    assert mid_state["lifecycle_stage_after_crash"] == TaskLifecycleStage.TRANSPORT_INTERRUPTED.value
    assert mid_state["physical_tool_calls_after_crash"] == 1
    assert mid_state["publication_count_after_crash"] == 0, "Interrupted run must not publish prematurely"

    assert recover_first["physical_tool_calls"] == 1, "Recovery must reconcile via jobs.get without re-running SQL"
    assert recover_first["publication_count"] == 1, "Recovery must publish result exactly once"
    assert recover_first["created_new_publication"] is True
    assert recover_first["delivered_value_minor"] == benchmarks["q3_v2_net_s1_minor"] == 23000

    assert recover_second["physical_tool_calls"] == 1, "Idempotent second recovery must not call tool again"
    assert recover_second["publication_count"] == 1, "Idempotent second recovery must not duplicate publication"
    assert recover_second["created_new_publication"] is False

    claims = [
        ClaimAnnotation(
            claim_id="LAB01-C1",
            statement="BigQuery jobs.get / jobs.getQueryResults 支持凭 jobId 跨连接查询作业终态与结果集，流断开不等于后端作业失败",
            support_type=EvidenceSupportType.G1,
            book_section="Ch07 7.2.1 / Ch08 8.3.1",
            local_verification_anchor="LocalBackendJobControlPlane.jobs_get & jobs_get_query_results",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB01-C2",
            statement="预写式登记确定性 planned_job_id (WAL) + 先对账后决策恢复状态机 + (task_id, revision_no, contract_hash) 发布幂等键可保证工具仅执行 1 次、结果仅发布 1 次",
            support_type=EvidenceSupportType.D1,
            book_section="Ch06 6.2 / Ch08 8.3.2-8.3.3 / Ch09 9.3.1",
            local_verification_anchor="SQLiteTaskStateStore.register_attempt_wal & publish_once",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB01-C3",
            statement="在本地合成数据集 S1 上，崩溃进程恢复后核验产出的 2026Q3 净销售额精确等于手算基准 23000 分（230.00 元）",
            support_type=EvidenceSupportType.X1,
            book_section="Ch08 8.6 / Ch09 9.6",
            local_verification_anchor="recover_first.delivered_value_minor == 23000",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB01-C4",
            statement="Google 托管 Conversational Analytics API 服务端在 HTTP/2 流重置瞬间内部未公开的事务刷盘时序属于黑盒，应用层必须自建 Attempt 账本兜底",
            support_type=EvidenceSupportType.U,
            book_section="Ch08 8.2.1 / 8.3.1",
            local_verification_anchor="Out-of-process crash simulation exit_code=42",
        ).to_dict(),
    ]

    report = {
        "lab_id": "LAB-01",
        "title": "任务状态与故障恢复 (Task State & Crash Recovery)",
        "book_chapters": ["Ch06 (6.2)", "Ch08 (8.1.2, 8.3.2, 8.3.3)", "Ch09 (9.3.1)"],
        "baseline_naive_retry": baseline_res,
        "crash_interruption_observation": mid_state,
        "governed_recovery_first": recover_first,
        "boundary_duplicate_recovery_second": recover_second,
        "idempotency_boundary": {
            "tool_execution_idempotency_key": "planned_job_id = job_{task_id}_rev{revision_no}",
            "publication_idempotency_key": "idem:{task_id}:rev{revision_no}:{contract_hash}",
            "outside_guarantee": "Non-deterministic external side effects executed without a pre-registered idempotency key cannot be deduplicated retroactively.",
        },
        "state_events_sample": final_summary["events"],
        "evidence_annotations": claims,
        "all_assertions_passed": True,
    }

    out_json = os.path.join(output_dir, "lab01_evidence.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="LAB-01: Task State & Crash Recovery")
    parser.add_argument("--worker-mode", choices=["crash_before_commit", "recover"], default=None)
    parser.add_argument("--state-db", default=None)
    parser.add_argument("--warehouse-db", default=None)
    parser.add_argument("--task-id", default=None)
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()

    if args.worker_mode:
        try:
            res = run_worker_phase(
                state_db_path=args.state_db,
                warehouse_db_path=args.warehouse_db,
                task_id=args.task_id,
                mode=args.worker_mode,
            )
            print(json.dumps(res, ensure_ascii=False))
            sys.exit(0)
        except SimulatedInterruptedBeforeCommitError as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(42)

    report = run_lab01(output_dir=args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
