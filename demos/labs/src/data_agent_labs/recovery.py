"""Persistent WAL task state store, simulated job control plane, and recovery primitives.

Implements Ch06 (6.2), Ch08 (8.1.2, 8.3.1-8.3.3), Ch09 (9.3.1):
- LocalBackendJobControlPlane simulating BigQuery jobs.get / jobs.getQueryResults
- SQLiteTaskStateStore with (task_id, revision_no) separation, WAL planned_job_id,
  optimistic state_version conditional updates, and idempotent publication
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .benchmarks import canonical_sha256
from .contracts import TaskContract, TaskLifecycleStage, mark_simulated
from .engine import open_db
from .lab_base import ManagedSQLiteConnection


class LocalBackendJobControlPlane:
    """Simulates BigQuery Job Control Plane (jobs.insert / jobs.get / jobs.getQueryResults)."""

    def __init__(self, state_db_path: str, warehouse_db_path: str, *, engine: str = "auto"):
        self.state_db_path = state_db_path
        self.warehouse_db_path = warehouse_db_path
        self.engine = engine
        self._init_tables()

    def _connect(self) -> ManagedSQLiteConnection:
        return ManagedSQLiteConnection(self.state_db_path)

    def _init_tables(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS backend_jobs (
                    job_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    attempt_id TEXT NOT NULL,
                    sql_text TEXT NOT NULL,
                    sql_ast_sha256 TEXT NOT NULL,
                    state TEXT NOT NULL,
                    row_count INTEGER NOT NULL,
                    result_json TEXT NOT NULL,
                    sim_bytes_billed INTEGER NOT NULL,
                    sim_slot_ms INTEGER NOT NULL,
                    error_detail TEXT,
                    created_at REAL NOT NULL
                )
                """
            )

    def submit_or_execute_job(
        self,
        *,
        job_id: str,
        task_id: str,
        attempt_id: str,
        sql_text: str,
        sql_params: Optional[Sequence[Any]] = None,
        sim_bytes_billed: int = 1_200_000,
        sim_slot_ms: int = 450,
        allow_duplicate_without_idempotency: bool = False,
        inject_job_failed: bool = False,
    ) -> Dict[str, Any]:
        """Execute SQL against the warehouse (or record FAILED) and persist job receipt."""
        with self._connect() as sconn:
            if not allow_duplicate_without_idempotency:
                existing = sconn.execute(
                    "SELECT * FROM backend_jobs WHERE job_id = ?", (job_id,)
                ).fetchone()
                if existing is not None:
                    return dict(existing)

            if allow_duplicate_without_idempotency:
                now = time.time()
                cnt_row = sconn.execute(
                    "SELECT COUNT(*) AS c FROM backend_jobs WHERE task_id = ?", (task_id,)
                ).fetchone()
                seq = int(cnt_row["c"]) + 1 if cnt_row else 1
                actual_job_id = f"{job_id}_dup_{seq}_{int(now * 1000) % 100000}"
            else:
                actual_job_id = job_id

            sql_hash = canonical_sha256({"sql": " ".join(sql_text.split())})
            if inject_job_failed:
                state = "FAILED"
                rows_dicts: List[Dict[str, Any]] = []
                err_detail = "TRANSIENT_BACKEND_EXECUTION_ERROR"
            else:
                with open_db(
                    self.warehouse_db_path, read_only=True, engine=self.engine
                ) as wconn:
                    rows_dicts = wconn.execute_dicts(sql_text, sql_params)
                state = "DONE"
                err_detail = None

            sconn.execute(
                """
                INSERT INTO backend_jobs (
                    job_id, task_id, attempt_id, sql_text, sql_ast_sha256,
                    state, row_count, result_json, sim_bytes_billed, sim_slot_ms,
                    error_detail, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    actual_job_id,
                    task_id,
                    attempt_id,
                    sql_text,
                    sql_hash,
                    state,
                    len(rows_dicts),
                    json.dumps(rows_dicts, ensure_ascii=False),
                    sim_bytes_billed,
                    sim_slot_ms,
                    err_detail,
                    time.time(),
                ),
            )
            row = sconn.execute(
                "SELECT * FROM backend_jobs WHERE job_id = ?", (actual_job_id,)
            ).fetchone()
            return dict(row)

    def jobs_get(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Simulate bigquery.jobs.get(jobId) [SIMULATED]."""
        with self._connect() as sconn:
            row = sconn.execute(
                """
                SELECT job_id, task_id, attempt_id, sql_text, sql_ast_sha256,
                       state, row_count, sim_bytes_billed, sim_slot_ms, error_detail
                FROM backend_jobs WHERE job_id = ?
                """,
                (job_id,),
            ).fetchone()
            if not row:
                return None
            rec = dict(row)
            rec["sim_billing_tag"] = mark_simulated(
                "job_bytes_billed", rec["sim_bytes_billed"], unit="bytes"
            )
            return rec

    def jobs_get_query_results(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Simulate bigquery.jobs.getQueryResults(jobId)."""
        with self._connect() as sconn:
            row = sconn.execute(
                "SELECT job_id, state, row_count, result_json, error_detail FROM backend_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if not row:
                return None
            return {
                "job_id": row["job_id"],
                "jobComplete": row["state"] == "DONE",
                "state": row["state"],
                "errorResult": row["error_detail"],
                "totalRows": row["row_count"],
                "rows": json.loads(row["result_json"]),
                "pageToken": None,
            }

    def count_physical_executions(self, task_id: str) -> int:
        with self._connect() as sconn:
            row = sconn.execute(
                "SELECT COUNT(*) AS cnt FROM backend_jobs WHERE task_id = ?", (task_id,)
            ).fetchone()
            return int(row["cnt"]) if row else 0


class SQLiteTaskStateStore:
    """Persistent task, attempt WAL, optimistic state_version, and idempotent publication store."""

    def __init__(self, state_db_path: str):
        self.state_db_path = state_db_path
        self._init_schema()

    def _connect(self) -> ManagedSQLiteConnection:
        return ManagedSQLiteConnection(self.state_db_path)

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS task_plans (
                    task_id TEXT NOT NULL,
                    revision_no INTEGER NOT NULL,
                    contract_json TEXT NOT NULL,
                    contract_hash TEXT NOT NULL,
                    plan_steps_json TEXT NOT NULL,
                    lifecycle_stage TEXT NOT NULL,
                    active_attempt_id TEXT,
                    state_version INTEGER NOT NULL DEFAULT 1,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (task_id, revision_no)
                );

                CREATE TABLE IF NOT EXISTS task_attempts (
                    attempt_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    revision_no INTEGER NOT NULL,
                    planned_job_id TEXT,
                    status TEXT NOT NULL,
                    reconciled_from_job INTEGER NOT NULL DEFAULT 0,
                    error_detail TEXT,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS published_deliverables (
                    publication_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    revision_no INTEGER NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    job_id TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    evidence_hash TEXT NOT NULL,
                    published_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS state_events (
                    event_seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    revision_no INTEGER NOT NULL DEFAULT 1,
                    attempt_id TEXT,
                    event_type TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                """
            )

    def record_event(
        self,
        task_id: str,
        event_type: str,
        detail: Dict[str, Any],
        *,
        revision_no: int = 1,
        attempt_id: Optional[str] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO state_events (task_id, revision_no, attempt_id, event_type, detail_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    revision_no,
                    attempt_id,
                    event_type,
                    json.dumps(detail, ensure_ascii=False),
                    time.time(),
                ),
            )

    def save_task_plan(
        self,
        contract: TaskContract,
        plan_steps: List[Dict[str, Any]],
        stage: TaskLifecycleStage,
        *,
        active_attempt_id: Optional[str] = None,
    ) -> int:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO task_plans (
                    task_id, revision_no, contract_json, contract_hash,
                    plan_steps_json, lifecycle_stage, active_attempt_id, state_version, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                ON CONFLICT(task_id, revision_no) DO UPDATE SET
                    lifecycle_stage = excluded.lifecycle_stage,
                    active_attempt_id = COALESCE(excluded.active_attempt_id, task_plans.active_attempt_id),
                    state_version = task_plans.state_version + 1,
                    updated_at = excluded.updated_at
                """,
                (
                    contract.task_id,
                    contract.revision_no,
                    json.dumps(contract.to_dict(), ensure_ascii=False),
                    contract.contract_hash,
                    json.dumps(plan_steps, ensure_ascii=False),
                    stage.value,
                    active_attempt_id,
                    time.time(),
                ),
            )
            row = conn.execute(
                "SELECT state_version FROM task_plans WHERE task_id = ? AND revision_no = ?",
                (contract.task_id, contract.revision_no),
            ).fetchone()
            return int(row["state_version"])

    def start_new_attempt_with_cas(
        self,
        task_id: str,
        revision_no: int,
        new_attempt_id: str,
        planned_job_id: Optional[str],
        *,
        expected_state_version: int,
    ) -> Tuple[bool, int]:
        """Optimistic CAS update bumping state_version and switching active_attempt_id."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE task_plans
                SET active_attempt_id = ?, state_version = state_version + 1, updated_at = ?
                WHERE task_id = ? AND revision_no = ? AND state_version = ?
                """,
                (new_attempt_id, time.time(), task_id, revision_no, expected_state_version),
            )
            if cur.rowcount == 0:
                row = conn.execute(
                    "SELECT state_version FROM task_plans WHERE task_id = ? AND revision_no = ?",
                    (task_id, revision_no),
                ).fetchone()
                return False, (int(row["state_version"]) if row else -1)

            conn.execute(
                """
                INSERT INTO task_attempts (
                    attempt_id, task_id, revision_no, planned_job_id, status,
                    reconciled_from_job, error_detail, updated_at
                ) VALUES (?, ?, ?, ?, 'WAL_REGISTERED', 0, NULL, ?)
                """,
                (new_attempt_id, task_id, revision_no, planned_job_id, time.time()),
            )
            row = conn.execute(
                "SELECT state_version FROM task_plans WHERE task_id = ? AND revision_no = ?",
                (task_id, revision_no),
            ).fetchone()
            return True, int(row["state_version"])

    def conditional_commit_attempt(
        self,
        *,
        task_id: str,
        revision_no: int,
        attempt_id: str,
        expected_state_version: int,
        new_stage: TaskLifecycleStage,
    ) -> bool:
        """Ch08 8.3.3 conditional update rejecting stale late receipts."""
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE task_plans
                SET lifecycle_stage = ?, state_version = state_version + 1, updated_at = ?
                WHERE task_id = ? AND revision_no = ? AND state_version = ? AND active_attempt_id = ?
                """,
                (
                    new_stage.value,
                    time.time(),
                    task_id,
                    revision_no,
                    expected_state_version,
                    attempt_id,
                ),
            )
            applied = cur.rowcount == 1
        if not applied:
            self.record_event(
                task_id,
                "STALE_RECEIPT_REJECTED",
                {
                    "stale_attempt_id": attempt_id,
                    "expected_state_version": expected_state_version,
                    "target_stage": new_stage.value,
                },
                revision_no=revision_no,
                attempt_id=attempt_id,
            )
        return applied

    def register_attempt_wal(
        self,
        attempt_id: str,
        task_id: str,
        revision_no: int,
        planned_job_id: Optional[str],
        status: str = "WAL_REGISTERED",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO task_attempts (
                    attempt_id, task_id, revision_no, planned_job_id, status,
                    reconciled_from_job, error_detail, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, NULL, ?)
                ON CONFLICT(attempt_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (attempt_id, task_id, revision_no, planned_job_id, status, time.time()),
            )

    def update_attempt(
        self,
        attempt_id: str,
        status: str,
        *,
        reconciled: bool = False,
        error_detail: Optional[str] = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE task_attempts
                SET status = ?, reconciled_from_job = ?, error_detail = ?, updated_at = ?
                WHERE attempt_id = ?
                """,
                (status, 1 if reconciled else 0, error_detail, time.time(), attempt_id),
            )

    def update_task_stage(
        self, task_id: str, stage: TaskLifecycleStage, *, revision_no: int = 1
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE task_plans
                SET lifecycle_stage = ?, state_version = state_version + 1, updated_at = ?
                WHERE task_id = ? AND revision_no = ?
                """,
                (stage.value, time.time(), task_id, revision_no),
            )

    def publish_once(
        self,
        *,
        task_id: str,
        revision_no: int,
        job_id: str,
        result_payload: Any,
        evidence_payload: Dict[str, Any],
        enforce_idempotency: bool = True,
    ) -> Tuple[Dict[str, Any], bool]:
        """Publish deliverable using (task_id, revision_no, contract_hash) idempotency key."""
        ev_hash = canonical_sha256(evidence_payload)
        with self._connect() as conn:
            plan_row = conn.execute(
                "SELECT contract_hash FROM task_plans WHERE task_id = ? AND revision_no = ?",
                (task_id, revision_no),
            ).fetchone()
            c_hash = plan_row["contract_hash"] if plan_row else "no_contract"

            if enforce_idempotency:
                idem_key = f"idem:{task_id}:rev{revision_no}:{c_hash}"
                existing = conn.execute(
                    "SELECT * FROM published_deliverables WHERE idempotency_key = ?",
                    (idem_key,),
                ).fetchone()
                if existing is not None:
                    return dict(existing), False
                pub_id = f"pub_{task_id}_r{revision_no}"
            else:
                cnt_row = conn.execute(
                    "SELECT COUNT(*) AS c FROM published_deliverables WHERE task_id = ? AND revision_no = ?",
                    (task_id, revision_no),
                ).fetchone()
                seq = int(cnt_row["c"]) + 1 if cnt_row else 1
                idem_key = f"non_idem:{task_id}:rev{revision_no}:{seq}:{int(time.time() * 1000) % 100000}"
                pub_id = f"pub_{task_id}_r{revision_no}_{seq}"

            conn.execute(
                """
                INSERT INTO published_deliverables (
                    publication_id, task_id, revision_no, idempotency_key,
                    job_id, result_json, evidence_hash, published_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pub_id,
                    task_id,
                    revision_no,
                    idem_key,
                    job_id,
                    json.dumps(result_payload, ensure_ascii=False),
                    ev_hash,
                    time.time(),
                ),
            )
            row = conn.execute(
                "SELECT * FROM published_deliverables WHERE publication_id = ?", (pub_id,)
            ).fetchone()
            return dict(row), True

    def get_task_summary(self, task_id: str, *, revision_no: int = 1) -> Dict[str, Any]:
        with self._connect() as conn:
            plan = conn.execute(
                "SELECT * FROM task_plans WHERE task_id = ? AND revision_no = ?",
                (task_id, revision_no),
            ).fetchone()
            attempts = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM task_attempts WHERE task_id = ? AND revision_no = ? ORDER BY updated_at",
                    (task_id, revision_no),
                ).fetchall()
            ]
            pubs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM published_deliverables WHERE task_id = ? AND revision_no = ? ORDER BY published_at",
                    (task_id, revision_no),
                ).fetchall()
            ]
            events = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM state_events WHERE task_id = ? AND revision_no = ? ORDER BY event_seq",
                    (task_id, revision_no),
                ).fetchall()
            ]
            return {
                "task_id": task_id,
                "revision_no": revision_no,
                "plan": dict(plan) if plan else None,
                "attempts": attempts,
                "publications": pubs,
                "publication_count": len(pubs),
                "events": events,
            }
