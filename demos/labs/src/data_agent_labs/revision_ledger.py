"""Five-State Data Readiness Gate, Trigger-Protected Append-Only Ledger, and Replay (LAB-06).

Implements Ch05 (5.5.2), Ch14 (14.1-14.5, Table 14-3, Table 14-4, Table 14-6, Fig 14-1, Fig 14-2):
- Metric dependency tables are resolved dynamically from catalog lineage (never hardcoding metric_id).
- FiveStateDataReadinessGate covers READY, INCOMPLETE, REVIEW_REQUIRED, UNKNOWN, EVIDENCE_MISMATCH.
- AppendOnlyRevisionLedger uses SQLite BEFORE UPDATE / BEFORE DELETE triggers to forbid mutation.
- Supports replay verification against ledger record & result SHA-256, MIXED_CAUSE decomposition,
  and NON_RECOMPUTABLE_SNAPSHOT_EXPIRED handling.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .benchmarks import canonical_sha256, load_catalog_json
from .contracts import ReadinessState, ReleaseLineageStatus, TaskContract, mark_simulated
from .engine import EngineConnection
from .lab_base import ManagedSQLiteConnection


def resolve_metric_lineage(
    metric_id: str, catalog_data: Optional[Dict[str, Any]] = None
) -> Tuple[str, ...]:
    """Resolve required physical tables from catalog context_sets lineage (no metric_id hardcoding)."""
    cat = catalog_data if catalog_data is not None else load_catalog_json()
    for cs in cat.get("context_sets", {}).values():
        if cs.get("metric_id") == metric_id:
            tables = cs.get("required_tables") or []
            return tuple(str(t) for t in tables)
    raise KeyError(f"Metric lineage not found in catalog context_sets for {metric_id!r}")


def install_semantic_metric_views(conn: EngineConnection) -> None:
    """Install local SQL views simulating semantic layer v0/v1/v2 metrics (D1 analogy without Wren)."""
    conn.execute("DROP VIEW IF EXISTS v_sem_gross_sales_v0")
    conn.execute(
        """
        CREATE VIEW v_sem_gross_sales_v0 AS
        SELECT s.line_id, s.sale_date, s.product_id, s.region, s.gross_minor AS amount_minor
        FROM sales_orders AS s
        WHERE s.status = 'paid'
        """
    )
    conn.execute("DROP VIEW IF EXISTS v_sem_discounted_sales_v1")
    conn.execute(
        """
        CREATE VIEW v_sem_discounted_sales_v1 AS
        SELECT s.line_id, s.sale_date, s.product_id, s.region, s.discounted_minor AS amount_minor
        FROM sales_orders AS s
        WHERE s.status = 'paid'
        """
    )
    conn.execute("DROP VIEW IF EXISTS v_sem_net_sales_v2")
    conn.execute(
        """
        CREATE VIEW v_sem_net_sales_v2 AS
        WITH refund_by_line AS (
            SELECT line_id, SUM(refund_minor) AS refund_minor
            FROM sales_refunds
            WHERE refund_status = 'settled'
            GROUP BY line_id
        )
        SELECT
            s.line_id,
            s.sale_date,
            s.product_id,
            s.region,
            (s.discounted_minor - COALESCE(r.refund_minor, 0)) AS amount_minor
        FROM sales_orders AS s
        LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id
        WHERE s.status = 'paid'
        """
    )


class FiveStateDataReadinessGate:
    """Evaluates Data Readiness State using lineage-derived dependency tables (Ch14 Table 14-3)."""

    @staticmethod
    def evaluate(
        contract: TaskContract,
        actual_snapshot_id: str,
        evidence_record: Optional[Dict[str, Any]],
        *,
        required_tables: Optional[Sequence[str]] = None,
        catalog_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        deps = (
            tuple(required_tables)
            if required_tables is not None
            else resolve_metric_lineage(contract.metric_id, catalog_data)
        )
        period_end_ts = f"{contract.end_date}T00:00:00Z"

        if evidence_record is None:
            state = ReadinessState.UNKNOWN
            reason = "Missing upstream watermark and cutoff closure evidence"
        elif evidence_record.get("snapshot_id") != actual_snapshot_id:
            state = ReadinessState.EVIDENCE_MISMATCH
            reason = (
                f"Readiness evidence snapshot ({evidence_record.get('snapshot_id')}) != "
                f"queried snapshot ({actual_snapshot_id})"
            )
        elif evidence_record.get("reconciliation_status") == "FAILED":
            state = ReadinessState.REVIEW_REQUIRED
            reason = "Cross-source ledger reconciliation failed (REVIEW_REQUIRED)"
        else:
            missing_reasons: List[str] = []
            if "sales_orders" in deps:
                wm_sales = str(evidence_record.get("sales_watermark_ts", ""))
                if wm_sales < period_end_ts:
                    missing_reasons.append(f"sales_orders watermark {wm_sales} < {period_end_ts}")
            if "sales_refunds" in deps:
                wm_ref = str(evidence_record.get("refunds_watermark_ts", ""))
                if not bool(evidence_record.get("cutoff_closed")) or wm_ref < period_end_ts:
                    missing_reasons.append(
                        f"sales_refunds cutoff_closed={evidence_record.get('cutoff_closed')}, watermark={wm_ref}"
                    )

            if missing_reasons:
                state = ReadinessState.INCOMPLETE
                reason = "Lineage dependencies incomplete: " + "; ".join(missing_reasons)
            else:
                state = ReadinessState.READY
                reason = f"All lineage dependencies {list(deps)} closed and reconciled"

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
            "required_tables": list(deps),
            "reason": reason,
        }


def decompose_mixed_cause(
    *,
    v1_s0_minor: int,
    v2_s0_minor: int,
    v1_s1_minor: int,
    v2_s1_minor: int,
) -> Dict[str, Any]:
    """Decompose MIXED_CAUSE for (v1, S0) -> (v2, S1) under BOTH evaluation orders (D-6)."""
    total_delta = int(v2_s1_minor) - int(v1_s0_minor)

    o1_def_delta = int(v2_s0_minor) - int(v1_s0_minor)
    o1_snap_delta = int(v2_s1_minor) - int(v2_s0_minor)

    o2_snap_delta = int(v1_s1_minor) - int(v1_s0_minor)
    o2_def_delta = int(v2_s1_minor) - int(v1_s1_minor)

    return {
        "reason_code": "MIXED_CAUSE",
        "grid_points": {
            "v1_s0_minor": int(v1_s0_minor),
            "v2_s0_minor": int(v2_s0_minor),
            "v1_s1_minor": int(v1_s1_minor),
            "v2_s1_minor": int(v2_s1_minor),
        },
        "total_delta_minor": total_delta,
        "order_1_definition_first": {
            "sequence": "(v1,S0) -> (v2,S0) -> (v2,S1)",
            "definition_delta_minor": o1_def_delta,
            "snapshot_delta_minor": o1_snap_delta,
            "total_delta_minor": total_delta,
            "conservation_residual_minor": (o1_def_delta + o1_snap_delta) - total_delta,
        },
        "order_2_snapshot_first": {
            "sequence": "(v1,S0) -> (v1,S1) -> (v2,S1)",
            "snapshot_delta_minor": o2_snap_delta,
            "definition_delta_minor": o2_def_delta,
            "total_delta_minor": total_delta,
            "conservation_residual_minor": (o2_snap_delta + o2_def_delta) - total_delta,
        },
        "order_dependent_attribution": (
            o1_def_delta != o2_def_delta or o1_snap_delta != o2_snap_delta
        ),
        "teaching_note": (
            "定义与数据同时变化时无法唯一拆分：顺序一先换定义得 0 再换快照得 −2000，"
            "顺序二先换快照得 0 再换定义得 −2000，因为‘扣退款’规则只有在退款入库后才显现。"
        ),
    }


class AppendOnlyRevisionLedger:
    """Trigger-enforced append-only immutable Revision Ledger (Ch14 Table 14-4)."""

    _CORE_FIELDS = (
        "release_record_id",
        "task_id",
        "attempt_id",
        "parent_release_id",
        "report_period",
        "analysis_basis",
        "semantic_release_id",
        "definition_version",
        "metric_id",
        "snapshot_id",
        "snapshot_sha256",
        "as_of_timestamp",
        "readiness_evidence_id",
        "readiness_evidence_hash",
        "verification_status",
        "release_lineage_status",
        "delivered_value_minor",
        "result_digest",
        "parent_value_minor",
        "delta_from_parent_minor",
        "revision_reason_code",
        "diff_evidence_ref",
        "parent_record_sha256_verified",
    )

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._init_schema_and_triggers()

    def _connect(self) -> ManagedSQLiteConnection:
        return ManagedSQLiteConnection(self.db_path)

    def _init_schema_and_triggers(self) -> None:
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
                    metric_id TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    snapshot_sha256 TEXT NOT NULL,
                    as_of_timestamp TEXT NOT NULL,
                    readiness_evidence_id TEXT NOT NULL,
                    readiness_evidence_hash TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    release_lineage_status TEXT NOT NULL,
                    delivered_value_minor INTEGER NOT NULL,
                    result_digest TEXT NOT NULL,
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
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS prevent_revision_ledger_update
                BEFORE UPDATE ON revision_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'APPEND_ONLY_LEDGER: UPDATE forbidden on revision_ledger');
                END;
                """
            )
            conn.execute(
                """
                CREATE TRIGGER IF NOT EXISTS prevent_revision_ledger_delete
                BEFORE DELETE ON revision_ledger
                BEGIN
                    SELECT RAISE(ABORT, 'APPEND_ONLY_LEDGER: DELETE forbidden on revision_ledger');
                END;
                """
            )

    @classmethod
    def compute_record_sha256(cls, row_dict: Dict[str, Any]) -> str:
        payload = {k: row_dict[k] for k in cls._CORE_FIELDS}
        return canonical_sha256(payload)

    def append_release(
        self,
        *,
        release_record_id: str,
        task_id: str,
        attempt_id: str,
        report_period: str,
        analysis_basis: str,
        semantic_release_id: str,
        definition_version: str,
        metric_id: str,
        snapshot_id: str,
        snapshot_sha256: str,
        as_of_timestamp: str,
        readiness_evidence_id: str,
        verification_status: str,
        release_lineage_status: str,
        delivered_value_minor: int,
        result_digest: str,
        revision_reason_code: str,
        diff_evidence_ref: str,
        parent_release_id: Optional[str] = None,
    ) -> Tuple[Dict[str, Any], bool]:
        """Append immutable release record or fold duplicate event via 5-tuple idempotency."""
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
                parent_sha_verified = str(parent_row["record_content_sha256"])

            core_payload = {
                "release_record_id": release_record_id,
                "task_id": task_id,
                "attempt_id": attempt_id,
                "parent_release_id": parent_release_id,
                "report_period": report_period,
                "analysis_basis": analysis_basis,
                "semantic_release_id": semantic_release_id,
                "definition_version": definition_version,
                "metric_id": metric_id,
                "snapshot_id": snapshot_id,
                "snapshot_sha256": snapshot_sha256,
                "as_of_timestamp": as_of_timestamp,
                "readiness_evidence_id": readiness_evidence_id,
                "readiness_evidence_hash": readiness_hash,
                "verification_status": verification_status,
                "release_lineage_status": release_lineage_status,
                "delivered_value_minor": int(delivered_value_minor),
                "result_digest": result_digest,
                "parent_value_minor": parent_val,
                "delta_from_parent_minor": delta_val,
                "revision_reason_code": revision_reason_code,
                "diff_evidence_ref": diff_evidence_ref,
                "parent_record_sha256_verified": parent_sha_verified,
            }
            content_sha = self.compute_record_sha256(core_payload)

            conn.execute(
                """
                INSERT INTO revision_ledger (
                    release_record_id, task_id, attempt_id, parent_release_id,
                    report_period, analysis_basis, semantic_release_id, definition_version,
                    metric_id, snapshot_id, snapshot_sha256, as_of_timestamp,
                    readiness_evidence_id, readiness_evidence_hash, verification_status,
                    release_lineage_status, delivered_value_minor, result_digest,
                    parent_value_minor, delta_from_parent_minor, revision_reason_code,
                    diff_evidence_ref, parent_record_sha256_verified,
                    idempotency_five_tuple, record_content_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    metric_id,
                    snapshot_id,
                    snapshot_sha256,
                    as_of_timestamp,
                    readiness_evidence_id,
                    readiness_hash,
                    verification_status,
                    release_lineage_status,
                    int(delivered_value_minor),
                    result_digest,
                    parent_val,
                    delta_val,
                    revision_reason_code,
                    diff_evidence_ref,
                    parent_sha_verified,
                    five_tuple_key,
                    content_sha,
                ),
            )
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
                rows = conn.execute("SELECT * FROM revision_ledger ORDER BY seq_no").fetchall()
            return [dict(r) for r in rows]

    def verify_record_integrity(self, release_record_id: str) -> Dict[str, Any]:
        rec = self.get_release(release_record_id)
        if rec is None:
            raise KeyError(f"Release record not found: {release_record_id}")
        recomputed = self.compute_record_sha256(rec)
        return {
            "release_record_id": release_record_id,
            "stored_sha256": rec["record_content_sha256"],
            "recomputed_sha256": recomputed,
            "sha256_matches": recomputed == rec["record_content_sha256"],
        }

    def attempt_forbidden_update(self, release_record_id: str, new_val: int) -> Dict[str, Any]:
        """Prove database triggers reject UPDATE on revision_ledger."""
        try:
            with self._connect() as conn:
                conn.execute(
                    "UPDATE revision_ledger SET delivered_value_minor = ? WHERE release_record_id = ?",
                    (int(new_val), release_record_id),
                )
            return {"blocked": False, "error": None}
        except sqlite3.DatabaseError as exc:
            return {"blocked": True, "error": str(exc)}

    def attempt_forbidden_delete(self, release_record_id: str) -> Dict[str, Any]:
        """Prove database triggers reject DELETE on revision_ledger."""
        try:
            with self._connect() as conn:
                conn.execute(
                    "DELETE FROM revision_ledger WHERE release_record_id = ?",
                    (release_record_id,),
                )
            return {"blocked": False, "error": None}
        except sqlite3.DatabaseError as exc:
            return {"blocked": True, "error": str(exc)}


def replay_release_from_ledger(
    ledger: AppendOnlyRevisionLedger,
    release_record_id: str,
    *,
    snapshot_conn: Optional[EngineConnection],
    snapshot_expired: bool = False,
) -> Dict[str, Any]:
    """Replay a historical release against its frozen snapshot or return expiration marker."""
    rec = ledger.get_release(release_record_id)
    if rec is None:
        raise KeyError(f"Release record not found: {release_record_id}")

    if snapshot_expired or snapshot_conn is None:
        return {
            "release_record_id": release_record_id,
            "replay_status": "NON_RECOMPUTABLE_SNAPSHOT_EXPIRED",
            "recomputed": False,
            "archived_value_minor": int(rec["delivered_value_minor"]),
            "record_content_sha256": rec["record_content_sha256"],
            "simulated_retention_marker": mark_simulated(
                "snapshot_retention_expired",
                True,
                note="Physical snapshot expired; returning archived ledger record only (Ch14 14.4.2)",
            ),
        }

    view_map = {
        "gross_sales_v0": "v_sem_gross_sales_v0",
        "discounted_sales_v1": "v_sem_discounted_sales_v1",
        "net_sales_v2": "v_sem_net_sales_v2",
    }
    view_name = view_map[rec["metric_id"]]
    # [2026-07-01, 2026-10-01) parsed from report_period
    bounds = rec["report_period"].strip("[]()").split(",")
    start_date, end_date = bounds[0].strip(), bounds[1].strip()

    import datetime

    params = (
        [datetime.date.fromisoformat(start_date), datetime.date.fromisoformat(end_date)]
        if snapshot_conn.capabilities.engine_mode == "native"
        else [start_date, end_date]
    )
    rows = snapshot_conn.execute_dicts(
        f"SELECT SUM(amount_minor) AS value_minor, COUNT(*) AS matched_row_count "
        f"FROM {view_name} WHERE sale_date >= ? AND sale_date < ?",
        params,
    )
    replayed_val = int(rows[0]["value_minor"])
    replayed_digest = canonical_sha256(rows)
    integrity = ledger.verify_record_integrity(release_record_id)

    return {
        "release_record_id": release_record_id,
        "replay_status": "REPLAYED_VERIFIED",
        "recomputed": True,
        "snapshot_id": rec["snapshot_id"],
        "metric_id": rec["metric_id"],
        "replayed_value_minor": replayed_val,
        "ledger_value_minor": int(rec["delivered_value_minor"]),
        "value_matches_ledger": replayed_val == int(rec["delivered_value_minor"]),
        "replayed_result_digest": replayed_digest,
        "stored_result_digest": rec["result_digest"],
        "result_digest_matches_ledger": replayed_digest == rec["result_digest"],
        "record_sha256_matches_ledger": integrity["sha256_matches"],
    }
