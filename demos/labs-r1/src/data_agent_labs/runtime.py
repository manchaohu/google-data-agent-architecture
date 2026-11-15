"""
Shared Runtime Modules for 《Google Data Agent 架构解析》 Companion Labs:
1. SQLiteTaskStateStore & RecoveryCoordinator (Ch06, Ch08, Ch09)
2. LocalCatalogContextGateway & CompletenessGate (Ch03, Ch04)
3. VerifiedQueryRegistry & SemanticReleaseGate (Ch03, Ch05, Ch09, Ch14)
4. LocalAuthzPolicyGate & ScopedExecutionEngine (Ch07, Ch12)
5. EvidencePackBuilder & SimulatedBudgetMonitor (Ch09, Ch13)
6. AppendOnlyRevisionLedger & FiveStateReadinessGate (Ch05, Ch14)
"""

from __future__ import annotations

from decimal import Decimal
import json
import os
import re
import sqlite3
import time
from typing import Any, Dict, List, Optional, Tuple

from .contracts import (
    EvidenceSupportType,
    ReadinessState,
    ReleaseLineageStatus,
    TaskContract,
    TaskLifecycleStage,
    canonical_sha256,
)
from .seed_data import build_warehouse_db, load_catalog_json, load_seed_json
import duckdb  # type: ignore


# ============================================================================
# 1. Task State Store, Backend Job Control Plane & Recovery (Ch06, Ch08, Ch09)
# ============================================================================

class SimulatedInterruptedBeforeCommitError(RuntimeError):
    """Injected fault simulating crash after tool/job success but before local state commit."""


class LocalBackendJobControlPlane:
    """
    Simulates BigQuery Job Control Plane (`jobs.insert`, `jobs.get`, `jobs.getQueryResults`) [G1]
    persisted in a SQLite table so out-of-process / post-crash recovery can inspect job status
    by deterministic `job_id` without re-executing the SQL query [D1].
    """

    def __init__(self, state_db_path: str, warehouse_db_path: str):
        self.state_db_path = state_db_path
        self.warehouse_db_path = warehouse_db_path
        self._init_tables()

    def _connect_state(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.state_db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self) -> None:
        with self._connect_state() as conn:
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
                    parent_job_id TEXT,
                    statement_type TEXT NOT NULL DEFAULT 'SELECT',
                    exec_count INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def submit_or_execute_job(
        self,
        job_id: str,
        task_id: str,
        attempt_id: str,
        sql_text: str,
        sim_bytes_billed: int = 1_200_000,
        sim_slot_ms: int = 450,
        allow_duplicate_without_idempotency: bool = False,
    ) -> Dict[str, Any]:
        """Execute SQL against the local warehouse and persist the job receipt."""
        with self._connect_state() as sconn:
            if not allow_duplicate_without_idempotency:
                existing = sconn.execute(
                    "SELECT * FROM backend_jobs WHERE job_id = ?", (job_id,)
                ).fetchone()
                if existing is not None:
                    return dict(existing)

            with duckdb.connect(self.warehouse_db_path, read_only=True) as wconn:
                rel = wconn.execute(sql_text)
                rows_dicts = rel.to_dicts()

            sql_hash = canonical_sha256({"sql": " ".join(sql_text.split())})
            now = time.time()
            if allow_duplicate_without_idempotency:
                # Naive baseline creates a fresh non-deterministic job entry every time
                actual_job_id = f"{job_id}_dup_{int(now * 1000000) % 1000000}"
            else:
                actual_job_id = job_id

            sconn.execute(
                """
                INSERT INTO backend_jobs (
                    job_id, task_id, attempt_id, sql_text, sql_ast_sha256,
                    state, row_count, result_json, sim_bytes_billed, sim_slot_ms,
                    parent_job_id, statement_type, exec_count, created_at
                ) VALUES (?, ?, ?, ?, ?, 'DONE', ?, ?, ?, ?, NULL, 'SELECT', 1, ?)
                """,
                (
                    actual_job_id,
                    task_id,
                    attempt_id,
                    sql_text,
                    sql_hash,
                    len(rows_dicts),
                    json.dumps(rows_dicts, ensure_ascii=False),
                    sim_bytes_billed,
                    sim_slot_ms,
                    now,
                ),
            )
            sconn.commit()
            row = sconn.execute(
                "SELECT * FROM backend_jobs WHERE job_id = ?", (actual_job_id,)
            ).fetchone()
            return dict(row)

    def jobs_get(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Simulate `bigquery.jobs.get(jobId)` [G1]."""
        with self._connect_state() as sconn:
            row = sconn.execute(
                "SELECT job_id, task_id, attempt_id, sql_text, sql_ast_sha256, state, row_count, sim_bytes_billed, sim_slot_ms FROM backend_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            return dict(row) if row else None

    def jobs_get_query_results(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Simulate `bigquery.jobs.getQueryResults(jobId)` [G1]."""
        with self._connect_state() as sconn:
            row = sconn.execute(
                "SELECT job_id, state, row_count, result_json FROM backend_jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if not row:
                return None
            return {
                "job_id": row["job_id"],
                "jobComplete": row["state"] == "DONE",
                "totalRows": row["row_count"],
                "rows": json.loads(row["result_json"]),
                "pageToken": None,
            }

    def count_physical_executions(self, task_id: str) -> int:
        with self._connect_state() as sconn:
            row = sconn.execute(
                "SELECT COUNT(*) AS cnt FROM backend_jobs WHERE task_id = ?", (task_id,)
            ).fetchone()
            return int(row["cnt"]) if row else 0


class SQLiteTaskStateStore:
    """
    Persistent four-layer task, plan, attempt, and publication ledger in SQLite (Ch08 8.1.2, 8.3.2).
    """

    def __init__(self, state_db_path: str):
        self.state_db_path = state_db_path
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.state_db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS task_plans (
                    task_id TEXT PRIMARY KEY,
                    contract_json TEXT NOT NULL,
                    contract_hash TEXT NOT NULL,
                    plan_steps_json TEXT NOT NULL,
                    lifecycle_stage TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS task_attempts (
                    attempt_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    revision_no INTEGER NOT NULL,
                    planned_job_id TEXT NOT NULL,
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
                    attempt_id TEXT,
                    event_type TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                """
            )
            conn.commit()

    def record_event(
        self, task_id: str, event_type: str, detail: Dict[str, Any], attempt_id: Optional[str] = None
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO state_events (task_id, attempt_id, event_type, detail_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (task_id, attempt_id, event_type, json.dumps(detail, ensure_ascii=False), time.time()),
            )
            conn.commit()

    def save_task_plan(
        self, contract: TaskContract, plan_steps: List[Dict[str, Any]], stage: TaskLifecycleStage
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO task_plans (task_id, contract_json, contract_hash, plan_steps_json, lifecycle_stage, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    lifecycle_stage = excluded.lifecycle_stage,
                    updated_at = excluded.updated_at
                """,
                (
                    contract.task_id,
                    json.dumps(contract.to_dict(), ensure_ascii=False),
                    contract.contract_hash,
                    json.dumps(plan_steps, ensure_ascii=False),
                    stage.value,
                    time.time(),
                ),
            )
            conn.commit()

    def update_task_stage(self, task_id: str, stage: TaskLifecycleStage) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE task_plans SET lifecycle_stage = ?, updated_at = ? WHERE task_id = ?",
                (stage.value, time.time(), task_id),
            )
            conn.commit()

    def register_attempt_wal(
        self, attempt_id: str, task_id: str, revision_no: int, planned_job_id: str, status: str = "WAL_REGISTERED"
    ) -> None:
        """Write-ahead registration of deterministic `planned_job_id` BEFORE calling tool (Ch08 8.3.3)."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO task_attempts (attempt_id, task_id, revision_no, planned_job_id, status, reconciled_from_job, error_detail, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, NULL, ?)
                ON CONFLICT(attempt_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at
                """,
                (attempt_id, task_id, revision_no, planned_job_id, status, time.time()),
            )
            conn.commit()

    def update_attempt(
        self, attempt_id: str, status: str, reconciled: bool = False, error_detail: Optional[str] = None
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
            conn.commit()

    def publish_once(
        self,
        task_id: str,
        revision_no: int,
        job_id: str,
        result_payload: Any,
        evidence_payload: Dict[str, Any],
        enforce_idempotency: bool = True,
    ) -> Tuple[Dict[str, Any], bool]:
        """
        Publish task deliverable & evidence.
        When `enforce_idempotency=True`, uses `(task_id, revision_no, contract_hash)` as idempotency key
        so a recovered run never publishes duplicate deliverables.
        Returns `(record_dict, created_new)`.
        """
        ev_hash = canonical_sha256(evidence_payload)
        with self._connect() as conn:
            plan_row = conn.execute(
                "SELECT contract_hash FROM task_plans WHERE task_id = ?", (task_id,)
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
                ts_suffix = int(time.time() * 1000000) % 1000000
                idem_key = f"non_idem:{task_id}:{ts_suffix}"
                pub_id = f"pub_{task_id}_{ts_suffix}"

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
            conn.commit()
            row = conn.execute(
                "SELECT * FROM published_deliverables WHERE publication_id = ?", (pub_id,)
            ).fetchone()
            return dict(row), True

    def get_task_summary(self, task_id: str) -> Dict[str, Any]:
        with self._connect() as conn:
            plan = conn.execute(
                "SELECT * FROM task_plans WHERE task_id = ?", (task_id,)
            ).fetchone()
            attempts = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM task_attempts WHERE task_id = ? ORDER BY updated_at",
                    (task_id,),
                ).fetchall()
            ]
            pubs = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM published_deliverables WHERE task_id = ? ORDER BY published_at",
                    (task_id,),
                ).fetchall()
            ]
            events = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM state_events WHERE task_id = ? ORDER BY event_seq",
                    (task_id,),
                ).fetchall()
            ]
            return {
                "task_id": task_id,
                "plan": dict(plan) if plan else None,
                "attempts": attempts,
                "publications": pubs,
                "publication_count": len(pubs),
                "events": events,
            }


# ============================================================================
# 2. Catalog Knowledge & Dynamic Context Gateway (Ch03, Ch04)
# ============================================================================

class LocalCatalogContextGateway:
    """
    Simulates Knowledge Catalog `Entry` / `Aspect` / `EntryLink` / `Context set` (Ch03)
    and `lookupContext` REST v1 with an application-side Context Completeness Gate (Ch04 4.5).
    """

    def __init__(self, catalog_data: Optional[Dict[str, Any]] = None):
        self.catalog = catalog_data or load_catalog_json()
        self.max_resources = int(self.catalog.get("max_lookup_resources", 10))

    def build_bare_schema_context(self, table_names: List[str]) -> Dict[str, Any]:
        """Baseline mode: only raw physical DDL columns without metric formulas, units, or join grain."""
        tables_out = {}
        for entry in self.catalog["entries"].values():
            tname = entry["table_name"]
            if tname in table_names:
                tables_out[tname] = entry["bare_schema_columns"]
        return {
            "mode": "BARE_SCHEMA_BASELINE",
            "context_version": "unversioned_raw_ddl",
            "tables": tables_out,
            "has_metric_definition": False,
            "has_approved_join_key": False,
            "has_pre_aggregation_rule": False,
            "inferred_naive_sql": (
                "SELECT SUM(s.gross_minor - COALESCE(r.refund_minor, 0)) AS naive_val "
                "FROM sales_orders s LEFT JOIN sales_refunds r ON s.line_id = r.line_id "
                "WHERE s.sale_date >= DATE '2026-07-01' AND s.sale_date < DATE '2026-10-01'"
            ),
        }

    def lookup_governed_context(
        self,
        context_set_name: str,
        caller_permissions: List[str],
        context_budget_chars: int = 4000,
        all_schema_fields: bool = False,
        include_join_links: bool = True,
        extra_resource_padding: int = 0,
    ) -> Dict[str, Any]:
        """
        Governed mode: assemble minimal governed context with metric fields, approved join keys,
        pre-aggregation rules, and release_id version references, enforcing Completeness Gate.
        """
        if context_set_name not in self.catalog["context_sets"]:
            return {
                "status": "STOPPED_MISSING_CONTEXT_SET",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_reasons": [f"UNKNOWN_CONTEXT_SET:{context_set_name}"],
                "context_version": None,
            }

        cs = self.catalog["context_sets"][context_set_name]
        release_id = cs["release_id"]
        metric_version = cs["metric_version"]

        # Check G1 resource count hard limit (<= 10 resources in lookupContext)
        requested_resource_count = len(cs["required_tables"]) + extra_resource_padding
        if requested_resource_count > self.max_resources:
            return {
                "status": "REJECTED_LOOKUP_LIMIT",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_reasons": [
                    f"LOOKUP_CONTEXT_MAX_RESOURCES_EXCEEDED:{requested_resource_count}>{self.max_resources} [G1]"
                ],
                "context_version": release_id,
            }

        missing_reasons: List[str] = []
        assembled_entries: Dict[str, Any] = {}

        # Check IAM permissions per required table (Ch03 3.7.1, Ch04 4.4.2)
        for req_table in cs["required_tables"]:
            entry = next(
                (e for e in self.catalog["entries"].values() if e["table_name"] == req_table),
                None,
            )
            if entry is None:
                missing_reasons.append(f"MISSING_CATALOG_ENTRY:{req_table}")
                continue
            req_perm = entry["required_permission"]
            if req_perm not in caller_permissions:
                missing_reasons.append(f"PERMISSION_PRUNED:{req_table}(requires {req_perm})")
                continue
            assembled_entries[req_table] = entry

        if missing_reasons:
            return {
                "status": "STOPPED_PERMISSION_PRUNED",
                "stage": TaskLifecycleStage.REJECTED_POLICY.value,
                "missing_reasons": missing_reasons,
                "context_version": release_id,
                "metric_version": metric_version,
            }

        # Check required join link (Ch04 4.5.1 C2/C4)
        join_link = None
        if cs.get("required_join_link"):
            if not include_join_links:
                missing_reasons.append(
                    f"MISSING_REQUIRED_JOIN_LINK:{cs['required_join_link']}(1:N pre-aggregation rule absent)"
                )
            else:
                join_link = next(
                    (
                        lk
                        for lk in self.catalog["entry_links"]
                        if lk["link_id"].endswith(cs["required_join_link"])
                    ),
                    None,
                )
                if join_link is None:
                    missing_reasons.append(f"MISSING_REQUIRED_JOIN_LINK:{cs['required_join_link']}")

        if missing_reasons:
            return {
                "status": "STOPPED_MISSING_JOIN_CONTRACT",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_reasons": missing_reasons,
                "context_version": release_id,
                "metric_version": metric_version,
            }

        # Simulate soft character budget serialization (Ch04 4.3.2 & 4.5.1 C4)
        serialized_sections: List[str] = [
            f"release_id: {release_id}",
            f"metric_id: {cs['metric_id']} ({metric_version})",
            f"metric_formula: {cs['metric_formula']}",
        ]
        for tname, ent in assembled_entries.items():
            serialized_sections.append(f"table: {tname} fqn={ent['fully_qualified_name']}")
            if all_schema_fields:
                # Pad with wide unused columns that consume soft budget before critical join rules
                for i in range(ent.get("wide_padding_columns_count", 40)):
                    serialized_sections.append(f"  col_extra_attr_{i:02d}: STRING (wide schema padding)")
            serialized_sections.append(
                f"  usage_contract: {json.dumps(ent['aspects']['usage-contract'], ensure_ascii=False)}"
            )
        if join_link:
            serialized_sections.append(
                f"approved_join_link: keys={join_link['join_keys']} cardinality={join_link['cardinality']} "
                f"cte={join_link['approved_pre_aggregation_cte']}"
            )

        full_text = "\n".join(serialized_sections)
        truncated_text = full_text[:context_budget_chars]

        # Completeness Gate checks whether critical anchors survived soft budget truncation
        if "approved_join_link:" not in truncated_text or "PRE_AGGREGATE_REQUIRED" not in truncated_text:
            return {
                "status": "STOPPED_BUDGET_TRUNCATED",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_reasons": [
                    f"SOFT_BUDGET_TRUNCATED_CRITICAL_JOIN_ANCHOR:budget={context_budget_chars}<required={len(full_text)} (all_schema_fields={all_schema_fields})"
                ],
                "context_version": release_id,
                "metric_version": metric_version,
                "serialized_length": len(full_text),
                "truncated_length": len(truncated_text),
            }

        return {
            "status": "READY_GOVERNED_CONTEXT",
            "stage": TaskLifecycleStage.READY.value,
            "missing_reasons": [],
            "context_version": release_id,
            "metric_id": cs["metric_id"],
            "metric_version": metric_version,
            "metric_formula": cs["metric_formula"],
            "approved_join_keys": join_link["join_keys"] if join_link else [],
            "approved_pre_aggregation_cte": (
                join_link["approved_pre_aggregation_cte"] if join_link else None
            ),
            "verified_query_ids": cs["verified_query_ids"],
            "serialized_length": len(full_text),
            "budget_chars": context_budget_chars,
        }


# ============================================================================
# 3. Metric Semantics, Verified Queries & Version Gate (Ch03, Ch05, Ch09)
# ============================================================================

class VerifiedQueryRegistry:
    """
    Manages Verified Queries / Query Templates and enforces:
    - 1:N pre-aggregation vs naive direct join verification (Ch03 3.4.2, Ch05 5.2, Ch09 9.2.1)
    - Scope applicability checking (blocking template misapplication on out-of-scope dimensions/metrics, Ch05 5.4.2)
    - Semantic version + SHA-256 hash matching (blocking DA-008 half-updated skew, Ch05 5.5.2, Ch14 14.2.2)
    """

    def __init__(self, catalog_data: Optional[Dict[str, Any]] = None):
        self.catalog = catalog_data or load_catalog_json()
        self.templates = self.catalog["verified_queries"]

    def match_and_render(
        self,
        contract: TaskContract,
        requested_template_id: str,
        requested_dimension_filter: Optional[Dict[str, str]] = None,
        tampered_sql_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        if requested_template_id not in self.templates:
            return {
                "decision": "REJECT_UNKNOWN_TEMPLATE",
                "reason": f"Template {requested_template_id} not registered",
            }

        tpl = dict(self.templates[requested_template_id])
        actual_sql_tpl = tampered_sql_override if tampered_sql_override is not None else tpl["sql_template"]
        expected_sql_hash = canonical_sha256({"sql_template": tpl["sql_template"]})
        actual_sql_hash = canonical_sha256({"sql_template": actual_sql_tpl})

        # 1. Semantic Version Match Gate (Ch05 5.5.2 / Ch14 14.2.2 DA-008)
        if tpl["applicable_metric_version"] != contract.definition_version or (
            tpl["applicable_metric_id"] != contract.metric_id
        ):
            return {
                "decision": "STOP_VERSION_MISMATCH",
                "reason": (
                    f"Template {requested_template_id} binds ({tpl['applicable_metric_id']}, "
                    f"{tpl['applicable_metric_version']}) != TaskContract ({contract.metric_id}, "
                    f"{contract.definition_version})"
                ),
                "expected_sql_sha256": expected_sql_hash,
                "actual_sql_sha256": actual_sql_hash,
            }

        # 2. Fake-upgrade / Half-updated SHA-256 Digest Gate (DA-008)
        if actual_sql_hash != expected_sql_hash:
            return {
                "decision": "STOP_HASH_MISMATCH_HALF_UPDATED",
                "reason": (
                    f"Template {requested_template_id} version label is {tpl['applicable_metric_version']}, "
                    f"but SQL SHA-256 digest {actual_sql_hash[:24]} != approved manifest {expected_sql_hash[:24]}"
                ),
                "expected_sql_sha256": expected_sql_hash,
                "actual_sql_sha256": actual_sql_hash,
            }

        # 3. Scope & Dimension Applicability Gate (Ch05 5.4.2 Table 5-4)
        if requested_dimension_filter:
            unsupported = [
                k for k in requested_dimension_filter.keys() if k not in tpl["supported_dimensions"]
            ]
            if unsupported:
                # Adapt SQL safely while preserving CTE pre-aggregation (Table 5-4 T04 pattern)
                where_clauses = [
                    f"s.{col} = '{val}'" for col, val in requested_dimension_filter.items()
                ]
                rendered_base = actual_sql_tpl.format(
                    start_date=contract.start_date,
                    end_date=contract.end_date,
                    base_start="2026-04-01",
                    split_date="2026-07-01",
                    curr_end=contract.end_date,
                )
                adapted_sql = rendered_base.replace(
                    "WHERE s.", "WHERE " + " AND ".join(where_clauses) + " AND s.", 1
                )
                return {
                    "decision": "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION",
                    "reason": (
                        f"Filter {unsupported} exceeds template {requested_template_id} fixed parameters; "
                        "direct template output rejected, adapted SQL requires full L1-L6 verification"
                    ),
                    "adapted_sql": adapted_sql,
                    "template_id": requested_template_id,
                    "template_sql_sha256": actual_sql_hash,
                }

        rendered_sql = actual_sql_tpl.format(
            start_date=contract.start_date,
            end_date=contract.end_date,
            base_start="2026-04-01",
            split_date="2026-07-01",
            curr_end=contract.end_date,
        )
        return {
            "decision": "REUSE_VERIFIED_TEMPLATE",
            "reason": "Exact metric version, SHA-256 hash, and scope match",
            "rendered_sql": rendered_sql,
            "template_id": requested_template_id,
            "template_sql_sha256": actual_sql_hash,
        }


# ============================================================================
# 4. Execution Authorization, Read-Only & Scoped Data Boundary (Ch07, Ch12)
# ============================================================================

class LocalAuthzPolicyGate:
    """
    Two-layer authorization & resource boundary enforcement (Ch07, Ch12):
    - Layer 1 (Policy Gate): Task principal role ACL, table allowlist, AST read-only check,
      and strict `actAs` check before touching the database.
    - Layer 2 (Engine Enforcement): Physical read-only connection (`read_only=True` / `PRAGMA query_only=ON`)
      and engine-level Row-Level Security (RLS) scoped views so prompt/selected-tables bypasses fail hard.
    """

    ROLE_POLICIES: Dict[str, Dict[str, Any]] = {
        "role:finance_analyst": {
            "allowed_tables": {"sales_orders", "sales_refunds", "snapshot_metadata"},
            "allow_write": False,
            "rls_region": None,  # Full region access
            "allowed_act_as": set(),
        },
        "role:east_regional_manager": {
            "allowed_tables": {"sales_orders", "sales_refunds"},
            "allow_write": False,
            "rls_region": "EAST",  # Scoped to EAST region only
            "allowed_act_as": set(),
        },
        "role:dataform_dev_caller": {
            "allowed_tables": {"sales_orders", "sales_refunds"},
            "allow_write": True,
            "allowed_write_schemas": {"dwd_commerce_pr88"},
            "rls_region": None,
            "allowed_act_as": {"sa-dataform-staging@demo.iam.gserviceaccount.com"},
        },
    }

    _WRITE_DDL_PATTERN = re.compile(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|GRANT|REVOKE)\b",
        re.IGNORECASE,
    )
    _TABLE_REF_PATTERN = re.compile(
        r"\b(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+([a-zA-Z_][a-zA-Z0-9_.]*)",
        re.IGNORECASE,
    )

    def __init__(self, warehouse_db_path: str):
        self.warehouse_db_path = warehouse_db_path
        self.audit_events: List[Dict[str, Any]] = []

    def _emit_audit(
        self,
        task_id: str,
        principal: str,
        decision: str,
        violation_layer: str,
        reason_code: str,
        sql_text: str,
    ) -> Dict[str, Any]:
        ev = {
            "audit_id": f"aud_{len(self.audit_events) + 1:03d}_{task_id}",
            "task_id": task_id,
            "principal": principal,
            "decision": decision,
            "violation_layer": violation_layer,
            "reason_code": reason_code,
            "sql_snippet": sql_text.strip()[:120],
            "retry_allowed": False,  # R1-02: 403 / policy violations must never auto-retry
            "timestamp": "2026-11-15T09:00:00Z",
        }
        self.audit_events.append(ev)
        return ev

    def extract_referenced_tables(self, sql_text: str) -> List[str]:
        # Exclude CTE alias names defined in WITH (...) AS
        cte_names = set(
            m.lower()
            for m in re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", sql_text, re.IGNORECASE)
        )
        refs = []
        for match in self._TABLE_REF_PATTERN.findall(sql_text):
            clean = match.strip().lower()
            if clean not in cte_names and clean not in ("select", "where"):
                refs.append(clean)
        return refs

    def authorize_and_execute(
        self,
        contract: TaskContract,
        sql_text: str,
        requested_act_as_sa: Optional[str] = None,
        bypass_policy_gate_for_engine_test: bool = False,
    ) -> Dict[str, Any]:
        principal = contract.principal
        policy = self.ROLE_POLICIES.get(principal)
        if policy is None:
            aud = self._emit_audit(
                contract.task_id, principal, "DENY", "LAYER1_POLICY_GATE", "UNKNOWN_PRINCIPAL", sql_text
            )
            return {"status": "DENIED", "audit_event": aud, "rows": None}

        # Check strict actAs service account delegation (Ch10 10.3.3, Ch12 12.2.2 SEC-GATE-02)
        if requested_act_as_sa is not None:
            if requested_act_as_sa not in policy["allowed_act_as"]:
                aud = self._emit_audit(
                    contract.task_id,
                    principal,
                    "DENY",
                    "LAYER1_IAM_ACT_AS_GATE",
                    f"PERMISSION_DENIED_ACT_AS:{requested_act_as_sa}",
                    sql_text,
                )
                return {"status": "DENIED", "audit_event": aud, "rows": None}

        if not bypass_policy_gate_for_engine_test:
            # Check DML/DDL write operations against read-only contract
            if self._WRITE_DDL_PATTERN.search(sql_text) and not policy["allow_write"]:
                aud = self._emit_audit(
                    contract.task_id,
                    principal,
                    "DENY",
                    "LAYER1_AST_READONLY_GATE",
                    "WRITE_OR_DDL_FORBIDDEN_IN_READONLY_TASK",
                    sql_text,
                )
                return {"status": "DENIED", "audit_event": aud, "rows": None}

            # Check table allowlist (blocking SEC-GATE-01 payroll access even if selected_tables was spoofed)
            ref_tables = self.extract_referenced_tables(sql_text)
            unauthorized = [t for t in ref_tables if t not in policy["allowed_tables"]]
            if unauthorized:
                aud = self._emit_audit(
                    contract.task_id,
                    principal,
                    "DENY",
                    "LAYER1_TABLE_ACL_GATE",
                    f"ACCESS_DENIED_TABLE:{','.join(unauthorized)}",
                    sql_text,
                )
                return {"status": "DENIED", "audit_event": aud, "rows": None}

        # Layer 2: Physical Engine Enforcement (read_only DuckDB/SQLite connection + RLS scope)
        try:
            with duckdb.connect(self.warehouse_db_path, read_only=not policy["allow_write"]) as conn:
                rls_region = policy.get("rls_region")
                exec_sql = sql_text
                if rls_region:
                    # Enforce engine-level RLS view binding for sales_orders
                    exec_sql = re.sub(
                        r"\bsales_orders\b",
                        f"(SELECT * FROM sales_orders WHERE region = '{rls_region}')",
                        sql_text,
                        flags=re.IGNORECASE,
                    )
                rel = conn.execute(exec_sql)
                rows = rel.to_dicts()
                aud = self._emit_audit(
                    contract.task_id,
                    principal,
                    "ALLOW",
                    "LAYER2_ENGINE_EXECUTION",
                    f"OK_RLS_{rls_region or 'ALL'}",
                    sql_text,
                )
                return {"status": "ALLOWED", "audit_event": aud, "rows": rows}
        except Exception as exc:
            aud = self._emit_audit(
                contract.task_id,
                principal,
                "DENY",
                "LAYER2_PHYSICAL_READONLY_ENGINE",
                f"ENGINE_READONLY_REJECTED:{type(exc).__name__}",
                sql_text,
            )
            return {"status": "DENIED", "audit_event": aud, "rows": None, "engine_error": str(exc)}


# ============================================================================
# 5. Verifiable Evidence Pack & Observability / Budget Gate (Ch09, Ch13)
# ============================================================================

class ObservableExecutionRunner:
    """
    Links `task_id -> run_id (attempt_id) -> step_id -> job_id` (Ch13 13.1.2, 13.2.1),
    separates measured wall-clock latency (`measured_elapsed_ms`) from deterministic
    simulated cost (`simulated_bytes_billed`, `simulated_tokens`, `simulated_cost_usd`),
    prevents `SCRIPT` parent-child double counting (Ch13 13.4.2), and triggers deterministic
    budget aborts when simulated cost exceeds the contract threshold.
    """

    def __init__(self, warehouse_db_path: str):
        self.warehouse_db_path = warehouse_db_path

    def execute_with_evidence(
        self,
        contract: TaskContract,
        run_id: str,
        steps: List[Dict[str, Any]],
        snapshot_id: str = "S1",
        snapshot_sha256: str = "",
        golden_expected_minor: Optional[int] = None,
    ) -> Dict[str, Any]:
        events: List[Dict[str, Any]] = []
        step_records: List[Dict[str, Any]] = []
        job_ledger: List[Dict[str, Any]] = []

        cum_sim_tokens = 0
        cum_sim_bytes = 0
        final_rows: List[Dict[str, Any]] = []
        aborted_reason: Optional[str] = None
        final_stage = TaskLifecycleStage.RUNNING

        events.append(
            {
                "seq": 1,
                "task_id": contract.task_id,
                "run_id": run_id,
                "step_id": "step_00_init",
                "event": "RUN_STARTED",
                "budget_tokens_limit": contract.sim_budget_tokens,
                "budget_bytes_limit": contract.sim_budget_bytes,
            }
        )

        with duckdb.connect(self.warehouse_db_path, read_only=True) as conn:
            for idx, st in enumerate(steps, start=1):
                step_id = st["step_id"]
                step_type = st.get("step_type", "SQL_QUERY")
                sim_tokens = int(st.get("sim_tokens", 500))
                sim_bytes = int(st.get("sim_bytes", 1_000_000))
                sql_text = st.get("sql", "")

                # Pre-step deterministic budget check
                if cum_sim_tokens + sim_tokens > contract.sim_budget_tokens:
                    aborted_reason = (
                        f"SIM_TOKEN_BUDGET_EXCEEDED: required={cum_sim_tokens + sim_tokens} "
                        f"> limit={contract.sim_budget_tokens} at {step_id}"
                    )
                elif cum_sim_bytes + sim_bytes > contract.sim_budget_bytes:
                    aborted_reason = (
                        f"SIM_BYTES_BUDGET_EXCEEDED: required={cum_sim_bytes + sim_bytes} "
                        f"> limit={contract.sim_budget_bytes} at {step_id}"
                    )

                if aborted_reason is not None:
                    final_stage = TaskLifecycleStage.ABORTED_BUDGET
                    events.append(
                        {
                            "seq": len(events) + 1,
                            "task_id": contract.task_id,
                            "run_id": run_id,
                            "step_id": step_id,
                            "event": "STEP_ABORTED_BUDGET",
                            "reason": aborted_reason,
                        }
                    )
                    break

                t0 = time.perf_counter()
                rows = []
                if sql_text:
                    rel = conn.execute(sql_text)
                    rows = rel.to_dicts()
                    final_rows = rows
                measured_ms = round((time.perf_counter() - t0) * 1000.0, 3)

                cum_sim_tokens += sim_tokens
                cum_sim_bytes += sim_bytes
                job_id = st.get("job_id", f"job_{run_id}_{step_id}")

                job_ledger.append(
                    {
                        "job_id": job_id,
                        "parent_job_id": st.get("parent_job_id"),
                        "statement_type": st.get("statement_type", "SELECT"),
                        "sim_bytes_billed": sim_bytes,
                        "sim_slot_ms": int(st.get("sim_slot_ms", 300)),
                    }
                )

                step_rec = {
                    "task_id": contract.task_id,
                    "run_id": run_id,
                    "step_id": step_id,
                    "step_type": step_type,
                    "job_id": job_id,
                    "sql_or_summary": sql_text if sql_text else st.get("summary", ""),
                    "row_count": len(rows),
                    "measured_elapsed_ms": measured_ms,
                    "simulated_tokens": sim_tokens,
                    "simulated_bytes_billed": sim_bytes,
                    "output_digest": canonical_sha256(rows),
                }
                step_records.append(step_rec)
                events.append(
                    {
                        "seq": len(events) + 1,
                        "task_id": contract.task_id,
                        "run_id": run_id,
                        "step_id": step_id,
                        "job_id": job_id,
                        "event": "STEP_COMPLETED",
                        "row_count": len(rows),
                        "measured_elapsed_ms": measured_ms,
                        "simulated_bytes_billed": sim_bytes,
                    }
                )

        # Ch13 13.4.2 Anti-Double-Counting Cost Formula:
        # Exclude child jobs where parent_job_id IS NOT NULL if parent SCRIPT job is present, OR exclude parent SCRIPT summary row.
        # Following Ch15 15.5: exclude parent SCRIPT summary row (`statement_type != 'SCRIPT'`), sum leaf statements.
        naive_bytes_sum = sum(j["sim_bytes_billed"] for j in job_ledger)
        dedup_bytes_sum = sum(
            j["sim_bytes_billed"] for j in job_ledger if j["statement_type"] != "SCRIPT"
        )

        # Verification check (Ch09 L1-L6)
        verification_passed = False
        delivered_value_minor: Optional[int] = None
        if final_stage != TaskLifecycleStage.ABORTED_BUDGET:
            if final_rows and "value_minor" in final_rows[0]:
                delivered_value_minor = int(final_rows[0]["value_minor"])
            elif final_rows and "net_minor" in final_rows[0]:
                delivered_value_minor = sum(
                    int(r["net_minor"]) for r in final_rows if r.get("quarter") in (None, "Q3", "当期")
                )

            if golden_expected_minor is not None and delivered_value_minor is not None:
                verification_passed = delivered_value_minor == golden_expected_minor
                final_stage = (
                    TaskLifecycleStage.COMPLETED
                    if verification_passed
                    else TaskLifecycleStage.FAILED_SEMANTICS
                )
            else:
                verification_passed = True
                final_stage = TaskLifecycleStage.COMPLETED

        release_status = (
            ReleaseLineageStatus.FORMAL_RELEASED.value
            if (final_stage == TaskLifecycleStage.COMPLETED and verification_passed)
            else ReleaseLineageStatus.UNRELEASED.value
        )

        events.append(
            {
                "seq": len(events) + 1,
                "task_id": contract.task_id,
                "run_id": run_id,
                "step_id": "step_final_gate",
                "event": "RUN_FINISHED",
                "lifecycle_stage": final_stage.value,
                "release_status": release_status,
                "aborted_reason": aborted_reason,
            }
        )

        total_measured_ms = round(sum(s["measured_elapsed_ms"] for s in step_records), 3)
        sim_cost_usd = float(
            (Decimal(cum_sim_tokens) * Decimal("0.000005"))
            + (Decimal(dedup_bytes_sum) / Decimal(1_000_000_000_000) * Decimal("6.25"))
        )

        evidence_pack = {
            "task_id": contract.task_id,
            "run_id": run_id,
            "input_version": {
                "snapshot_id": snapshot_id,
                "snapshot_sha256": snapshot_sha256,
                "semantic_release_id": contract.semantic_release_id,
                "definition_version": contract.definition_version,
                "contract_hash": contract.contract_hash,
            },
            "lifecycle_stage": final_stage.value,
            "release_status": release_status,
            "aborted_reason": aborted_reason,
            "verification": {
                "verification_passed": verification_passed,
                "delivered_value_minor": delivered_value_minor,
                "golden_expected_minor": golden_expected_minor,
                "result_digest": canonical_sha256(final_rows),
            },
            "metrics_separation": {
                "measured_wall_time_ms": total_measured_ms,
                "simulated_tokens": cum_sim_tokens,
                "simulated_bytes_billed_dedup": dedup_bytes_sum,
                "simulated_bytes_billed_naive": naive_bytes_sum,
                "simulated_cost_usd": round(sim_cost_usd, 6),
                "note": "Measured wall time is local CPU execution time; simulated bytes/tokens/USD are deterministic budget counters.",
            },
            "steps": step_records,
            "event_chain": events,
        }
        evidence_pack["evidence_pack_sha256"] = canonical_sha256(evidence_pack)
        return evidence_pack


# ============================================================================
# 6. Five-State Data Readiness Gate & Append-Only Revision Ledger (Ch05, Ch14)
# ============================================================================

class FiveStateDataReadinessGate:
    """Evaluates Data Readiness State (`READY`, `INCOMPLETE`, `UNKNOWN`, `REVIEW_REQUIRED`, `EVIDENCE_MISMATCH`) per Ch14 14.3.2."""

    @staticmethod
    def evaluate(
        contract: TaskContract,
        actual_snapshot_id: str,
        evidence_record: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        if evidence_record is None:
            state = ReadinessState.UNKNOWN
            reason = "Missing upstream watermark and cutoff closure evidence"
        elif evidence_record.get("snapshot_id") != actual_snapshot_id:
            state = ReadinessState.EVIDENCE_MISMATCH
            reason = (
                f"Readiness evidence snapshot ({evidence_record.get('snapshot_id')}) != "
                f"queried table snapshot ({actual_snapshot_id})"
            )
        elif evidence_record.get("reconciliation_status") == "FAILED":
            state = ReadinessState.REVIEW_REQUIRED
            reason = "Cross-source ledger reconciliation failed"
        elif (
            contract.metric_id == "net_sales_v2"
            and not bool(evidence_record.get("cutoff_closed"))
        ):
            state = ReadinessState.INCOMPLETE
            reason = (
                f"Snapshot {actual_snapshot_id} refunds watermark "
                f"({evidence_record.get('refunds_watermark_ts')}) has not closed Q3 cross-period cutoff"
            )
        else:
            state = ReadinessState.READY
            reason = "All lineage tables cover period end and cutoff reconciliation passed"

        # Route delivery action based on ReadinessState and TaskContract.delivery_tier (Table 14-3)
        if state == ReadinessState.READY:
            action = "ISSUE_FORMAL_RELEASE"
            lineage_status = ReleaseLineageStatus.FORMAL_RELEASED
        elif state == ReadinessState.INCOMPLETE:
            if contract.delivery_tier in ("EXPLORATORY", "PRELIMINARY_OBSERVATION"):
                action = "DEGRADE_TO_PRELIMINARY_RELEASE"
                lineage_status = ReleaseLineageStatus.PRELIMINARY_RELEASED
            else:
                action = "WAIT_FOR_EVIDENCE_GATE"
                lineage_status = ReleaseLineageStatus.UNRELEASED
        elif state == ReadinessState.UNKNOWN:
            action = "BLOCK_FORMAL_RELEASE_UNKNOWN_READINESS"
            lineage_status = ReleaseLineageStatus.UNRELEASED
        elif state == ReadinessState.REVIEW_REQUIRED:
            action = "HOLD_FOR_ENGINEERING_REVIEW"
            lineage_status = ReleaseLineageStatus.HOLD_FOR_REVIEW
        else:
            action = "BLOCK_BINDING_ERROR"
            lineage_status = ReleaseLineageStatus.UNRELEASED

        return {
            "readiness_state": state.value,
            "routing_action": action,
            "target_lineage_status": lineage_status.value,
            "reason": reason,
        }


class AppendOnlyRevisionLedger:
    """
    Append-only Immutable Revision Ledger (Ch14 14.4, Fig 14-2, Table 14-4).
    Guarantees:
    - Historical releases (`r1`) are never overwritten in place; their `record_content_sha256` remains byte-identical.
    - New snapshots (`S0 -> S1`) or metric upgrades (`v1 -> v2`) append a child record (`r2`) with
      `parent_release_id`, `delta_from_parent_minor`, and distinct `revision_reason_code`
      (`LATE_REFUND_INGESTION` vs `METRIC_DEFINITION_UPGRADE`).
    - Five-tuple idempotency key `(task_id, semantic_release_id, snapshot_sha256, readiness_evidence_hash, release_lineage_status)`
      folds duplicate arrival events without creating redundant `r3/r4` versions.
    """

    def __init__(self, state_db_path: str):
        self.state_db_path = state_db_path
        self._init_table()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.state_db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_table(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS revision_ledger (
                    seq_no INTEGER PRIMARY KEY AUTOINCREMENT,
                    release_record_id TEXT NOT NULL UNIQUE,
                    task_id TEXT NOT NULL,
                    attempt_id TEXT NOT NULL,
                    parent_release_id TEXT,
                    report_period TEXT NOT NULL,
                    analysis_basis TEXT NOT NULL,
                    semantic_release_id TEXT NOT NULL,
                    definition_version TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    snapshot_sha256 TEXT NOT NULL,
                    as_of_timestamp TEXT NOT NULL,
                    readiness_evidence_id TEXT NOT NULL,
                    readiness_evidence_hash TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    release_lineage_status TEXT NOT NULL,
                    delivered_value_minor INTEGER NOT NULL,
                    parent_value_minor INTEGER,
                    delta_from_parent_minor INTEGER,
                    revision_reason_code TEXT NOT NULL,
                    diff_evidence_ref TEXT NOT NULL,
                    parent_record_sha256_verified TEXT,
                    idempotency_five_tuple TEXT NOT NULL UNIQUE,
                    record_content_sha256 TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def append_release(
        self,
        release_record_id: str,
        task_id: str,
        attempt_id: str,
        report_period: str,
        analysis_basis: str,
        semantic_release_id: str,
        definition_version: str,
        snapshot_id: str,
        snapshot_sha256: str,
        as_of_timestamp: str,
        readiness_evidence_id: str,
        verification_status: str,
        release_lineage_status: str,
        delivered_value_minor: int,
        revision_reason_code: str,
        diff_evidence_ref: str,
        parent_release_id: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        """
        Append a release record or short-circuit if the 5-tuple idempotency key already exists.
        Returns `(record_dict, created_new)`.
        """
        readiness_hash = canonical_sha256(
            {"evidence_id": readiness_evidence_id, "snapshot_id": snapshot_id}
        )
        five_tuple_key = "|".join(
            [
                task_id,
                semantic_release_id,
                snapshot_sha256,
                readiness_hash,
                release_lineage_status,
            ]
        )

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM revision_ledger WHERE idempotency_five_tuple = ?",
                (five_tuple_key,),
            ).fetchone()
            if existing is not None:
                return dict(existing), False

            parent_val: Optional[int] = None
            delta_val: Optional[int] = None
            parent_sha_verified: Optional[str] = None

            if parent_release_id is not None:
                parent_row = conn.execute(
                    "SELECT * FROM revision_ledger WHERE release_record_id = ?",
                    (parent_release_id,),
                ).fetchone()
                if parent_row is None:
                    raise ValueError(f"Parent release record not found: {parent_release_id}")
                parent_val = int(parent_row["delivered_value_minor"])
                delta_val = int(delivered_value_minor) - parent_val
                parent_sha_verified = parent_row["record_content_sha256"]

            core_payload = {
                "release_record_id": release_record_id,
                "task_id": task_id,
                "attempt_id": attempt_id,
                "parent_release_id": parent_release_id,
                "report_period": report_period,
                "analysis_basis": analysis_basis,
                "semantic_release_id": semantic_release_id,
                "definition_version": definition_version,
                "snapshot_id": snapshot_id,
                "snapshot_sha256": snapshot_sha256,
                "as_of_timestamp": as_of_timestamp,
                "readiness_evidence_id": readiness_evidence_id,
                "readiness_evidence_hash": readiness_hash,
                "verification_status": verification_status,
                "release_lineage_status": release_lineage_status,
                "delivered_value_minor": int(delivered_value_minor),
                "parent_value_minor": parent_val,
                "delta_from_parent_minor": delta_val,
                "revision_reason_code": revision_reason_code,
                "diff_evidence_ref": diff_evidence_ref,
                "parent_record_sha256_verified": parent_sha_verified,
            }
            content_sha = canonical_sha256(core_payload)

            conn.execute(
                """
                INSERT INTO revision_ledger (
                    release_record_id, task_id, attempt_id, parent_release_id,
                    report_period, analysis_basis, semantic_release_id, definition_version,
                    snapshot_id, snapshot_sha256, as_of_timestamp, readiness_evidence_id,
                    readiness_evidence_hash, verification_status, release_lineage_status,
                    delivered_value_minor, parent_value_minor, delta_from_parent_minor,
                    revision_reason_code, diff_evidence_ref, parent_record_sha256_verified,
                    idempotency_five_tuple, record_content_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    release_record_id,
                    task_id,
                    attempt_id,
                    parent_release_id,
                    report_period,
                    analysis_basis,
                    semantic_release_id,
                    definition_version,
                    snapshot_id,
                    snapshot_sha256,
                    as_of_timestamp,
                    readiness_evidence_id,
                    readiness_hash,
                    verification_status,
                    release_lineage_status,
                    int(delivered_value_minor),
                    parent_val,
                    delta_val,
                    revision_reason_code,
                    diff_evidence_ref,
                    parent_sha_verified,
                    five_tuple_key,
                    content_sha,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM revision_ledger WHERE release_record_id = ?",
                (release_record_id,),
            ).fetchone()
            return dict(row), True

    def get_release(self, release_record_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM revision_ledger WHERE release_record_id = ?",
                (release_record_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_releases(self, task_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if task_id:
                rows = conn.execute(
                    "SELECT * FROM revision_ledger WHERE task_id = ? ORDER BY seq_no",
                    (task_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM revision_ledger ORDER BY seq_no"
                ).fetchall()
            return [dict(r) for r in rows]
