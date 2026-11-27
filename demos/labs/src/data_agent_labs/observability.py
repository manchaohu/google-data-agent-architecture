"""Runtime observability, dynamic row*width byte estimation, SCRIPT dedup, and budget gates.

Implements LAB-05 / Ch09 (9.1-9.3, 9.6), Ch13 (13.1, 13.2, 13.4, 13.5, Fig 13-2):
- Full 4-level lineage correlation: task_id -> attempt_id -> step_id -> job_id + job_labels.
- Dynamic scanned-byte estimation from queried warehouse table row counts * projected column width ([SIMULATED]).
- INFORMATION_SCHEMA.JOBS SCRIPT parent-child anti-double-counting via SQL Rollup A (parent_job_id IS NULL)
  and Rollup B (statement_type != 'SCRIPT'): both yield 35 vs naive 65.
- Retry scan accumulation (800 + 600 + 150 GB = 1.55 TB [SIMULATED]) vs Token cost.
- Strict separation between telemetry usage and actual billing invoice amounts (Fig 13-2 boundary).
"""

from __future__ import annotations

from decimal import Decimal
import json
import re
import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .benchmarks import canonical_sha256, load_telemetry_json
from .contracts import (
    ReleaseLineageStatus,
    TaskContract,
    TaskLifecycleStage,
    mark_simulated,
)
from .engine import EngineConnection
from .stubs.observability_stub import RetryLoopPlannerStub

_KNOWN_TABLES: Dict[str, Tuple[int, ...]] = {
    # table_name: default total schema column count (projected width can be narrower)
    "sales_orders": (14,),
    "sales_refunds": (10,),
    "ch03_sales_lines": (2,),
    "ch03_refund_events": (3,),
}
_BYTES_PER_COLUMN_SIM = 64
_SELECT_SEGMENT_RE = re.compile(r"\bSELECT\b(.*?)\bFROM\b", re.IGNORECASE | re.DOTALL)


def _count_top_level_select_items(select_body: str, referenced_tables: Sequence[str]) -> int:
    """Count top-level SELECT expressions, ignoring commas/stars inside parentheses like COUNT(*)."""
    items: List[str] = []
    buf: List[str] = []
    depth = 0
    for ch in select_body:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            items.append("".join(buf).strip())
            buf.clear()
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)

    cols = 0
    for item in items:
        if item == "*" or item.endswith(".*"):
            cols += sum(_KNOWN_TABLES[t][0] for t in referenced_tables)
        else:
            cols += 1
    return cols


def estimate_query_scanned_bytes(
    conn: EngineConnection,
    sql_text: str,
    *,
    force_wide_schema: bool = False,
) -> Dict[str, Any]:
    """Estimate simulated scanned bytes dynamically from live table row counts and column width."""
    low = sql_text.lower()
    referenced_tables = [t for t in _KNOWN_TABLES if re.search(rf"\b{t}\b", low)]
    if not referenced_tables:
        referenced_tables = ["sales_orders"]

    # Estimate projected column count from SELECT lists (or full wide schema when simulating SELECT *).
    projected_cols = 0
    if force_wide_schema:
        # Mirrors wide padding columns (14 core + 45 padding = 59 columns on sales_orders)
        projected_cols = sum((_KNOWN_TABLES[t][0] + (45 if t == "sales_orders" else 0)) for t in referenced_tables)
    else:
        for seg in _SELECT_SEGMENT_RE.findall(sql_text):
            projected_cols += _count_top_level_select_items(seg, referenced_tables)
        projected_cols = max(projected_cols, 1)

    total_scanned_rows = 0
    per_table_rows: Dict[str, int] = {}
    for tbl in referenced_tables:
        row_cnt = int(conn.execute_dicts(f"SELECT COUNT(*) AS cnt FROM {tbl}")[0]["cnt"])
        per_table_rows[tbl] = row_cnt
        total_scanned_rows += row_cnt

    estimated_bytes = total_scanned_rows * projected_cols * _BYTES_PER_COLUMN_SIM
    return {
        "referenced_tables": referenced_tables,
        "per_table_rows": per_table_rows,
        "scanned_rows": total_scanned_rows,
        "projected_columns": projected_cols,
        "bytes_per_column": _BYTES_PER_COLUMN_SIM,
        "estimated_bytes": estimated_bytes,
        "simulated_metric": mark_simulated(
            "estimated_scanned_bytes",
            estimated_bytes,
            unit="bytes",
            note=(
                f"Dynamic estimate: {total_scanned_rows} scanned_rows * {projected_cols} cols * "
                f"{_BYTES_PER_COLUMN_SIM} B/col"
            ),
        ),
    }


def _ensure_telemetry_table(conn: EngineConnection) -> None:
    """Create simulated `information_schema_jobs_sim` table if not already present."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS information_schema_jobs_sim (
            job_id VARCHAR PRIMARY KEY,
            parent_job_id VARCHAR,
            statement_type VARCHAR,
            task_id VARCHAR,
            attempt_id VARCHAR,
            usage_units BIGINT,
            sim_bytes_billed BIGINT,
            estimated_row_width_bytes BIGINT,
            job_labels_json VARCHAR,
            record_kind VARCHAR
        )
        """
    )


def install_telemetry_tables(
    conn: EngineConnection, telemetry_data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Populate simulated `information_schema_jobs_sim` table in DuckDB/SQLite."""
    data = telemetry_data if telemetry_data is not None else load_telemetry_json()
    conn.execute("DROP TABLE IF EXISTS information_schema_jobs_sim")
    _ensure_telemetry_table(conn)
    for row in data["information_schema_jobs"]:
        labels_json = json.dumps(
            {
                "task_id": row["task_id"],
                "attempt_id": row["attempt_id"],
                "source": "script_dedup_sample",
            },
            ensure_ascii=False,
        )
        conn.execute(
            "INSERT INTO information_schema_jobs_sim VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["job_id"],
                row["parent_job_id"],
                row["statement_type"],
                row["task_id"],
                row["attempt_id"],
                int(row["usage_units"]),
                int(row["sim_bytes_billed"]),
                int(row["estimated_row_width_bytes"]),
                labels_json,
                "script_dedup_sample",
            ),
        )
    return data


def query_script_dedup_comparison(conn: EngineConnection) -> Dict[str, Any]:
    """Execute SQL queries demonstrating SCRIPT naive 65 vs Mode A 35 vs Mode B 35."""
    naive = conn.execute_dicts(
        "SELECT SUM(usage_units) AS units, SUM(sim_bytes_billed) AS bytes_val, COUNT(*) AS job_rows "
        "FROM information_schema_jobs_sim WHERE record_kind = 'script_dedup_sample'"
    )[0]
    mode_a = conn.execute_dicts(
        "SELECT SUM(usage_units) AS units, SUM(sim_bytes_billed) AS bytes_val, COUNT(*) AS job_rows "
        "FROM information_schema_jobs_sim WHERE record_kind = 'script_dedup_sample' AND parent_job_id IS NULL"
    )[0]
    mode_b = conn.execute_dicts(
        "SELECT SUM(usage_units) AS units, SUM(sim_bytes_billed) AS bytes_val, COUNT(*) AS job_rows "
        "FROM information_schema_jobs_sim WHERE record_kind = 'script_dedup_sample' AND statement_type != 'SCRIPT'"
    )[0]
    return {
        "naive_all_rows": {
            "units": int(naive["units"]),
            "bytes_simulated": mark_simulated("naive_script_bytes", int(naive["bytes_val"]), unit="bytes"),
            "job_rows": int(naive["job_rows"]),
        },
        "rollup_mode_a_top_level": {
            "predicate": "WHERE parent_job_id IS NULL",
            "units": int(mode_a["units"]),
            "bytes_simulated": mark_simulated("dedup_a_script_bytes", int(mode_a["bytes_val"]), unit="bytes"),
            "job_rows": int(mode_a["job_rows"]),
        },
        "rollup_mode_b_leaf_statements": {
            "predicate": "WHERE statement_type != 'SCRIPT'",
            "units": int(mode_b["units"]),
            "bytes_simulated": mark_simulated("dedup_b_script_bytes", int(mode_b["bytes_val"]), unit="bytes"),
            "job_rows": int(mode_b["job_rows"]),
        },
    }


def record_unlinked_runtime_job(
    conn: EngineConnection,
    *,
    job_id: str,
    sim_bytes_billed: int,
    row_width_bytes: int,
) -> None:
    """Insert an unlinked runtime_exec row (NULL task_id/attempt_id/labels) into synthetic JOBS table."""
    _ensure_telemetry_table(conn)
    conn.execute("DELETE FROM information_schema_jobs_sim WHERE job_id = ?", (job_id,))
    conn.execute(
        "INSERT INTO information_schema_jobs_sim VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            job_id,
            None,
            "SELECT",
            None,
            None,
            0,
            int(sim_bytes_billed),
            int(row_width_bytes),
            None,
            "runtime_exec",
        ),
    )


def count_runtime_exec_jobs(conn: EngineConnection) -> int:
    """Count total runtime_exec rows recorded in synthetic INFORMATION_SCHEMA.JOBS."""
    _ensure_telemetry_table(conn)
    row = conn.execute_dicts(
        "SELECT COUNT(*) AS cnt FROM information_schema_jobs_sim WHERE record_kind = 'runtime_exec'"
    )[0]
    return int(row["cnt"])


def query_jobs_by_task_id(conn: EngineConnection, task_id: str) -> Dict[str, Any]:
    """Correlate runtime warehouse jobs in synthetic JOBS table by task_id and labels."""
    _ensure_telemetry_table(conn)
    jobs = conn.execute_dicts(
        "SELECT job_id, task_id, attempt_id, statement_type, sim_bytes_billed, job_labels_json "
        "FROM information_schema_jobs_sim "
        "WHERE record_kind = 'runtime_exec' AND task_id = ? "
        "ORDER BY job_id",
        (task_id,),
    )
    agg = conn.execute_dicts(
        "SELECT COUNT(*) AS job_count, COALESCE(SUM(sim_bytes_billed), 0) AS total_bytes "
        "FROM information_schema_jobs_sim "
        "WHERE record_kind = 'runtime_exec' AND task_id = ?",
        (task_id,),
    )[0]
    return {
        "task_id": task_id,
        "job_count": int(agg["job_count"]),
        "total_scanned_bytes_simulated": int(agg["total_bytes"]),
        "jobs": jobs,
    }


def compute_retry_scan_vs_tokens(
    telemetry_data: Dict[str, Any], *, retries: int = 3
) -> Dict[str, Any]:
    """Compute cumulative retry scan volume (800 + 600 + 150 GB = 1.55 TB) vs LLM token scale."""
    sample = telemetry_data["retry_scan_cost_sample"]
    stub_plan = RetryLoopPlannerStub.plan_retries(sample["retry_scan_gb"], retries=retries)
    attempts = stub_plan["decision"]["attempts"]
    total_gb = sum(int(a["scan_gb_simulated"]) for a in attempts)
    total_tb = (Decimal(total_gb) / Decimal(1000)).quantize(Decimal("0.01"))

    prompt_tokens = int(sample["prompt_tokens"])
    sim_token_cost_usd = (Decimal(prompt_tokens) * Decimal("0.000005")).quantize(Decimal("0.000001"))
    sim_scan_on_demand_ref_usd = (
        (Decimal(total_gb) / Decimal(1000)) * Decimal("6.25")
    ).quantize(Decimal("0.01"))

    return {
        "stub_plan": stub_plan,
        "retries": retries,
        "scan_gb_series": [int(a["scan_gb_simulated"]) for a in attempts],
        "total_scan_gb_simulated": mark_simulated("retry_scan_total_gb", total_gb, unit="GB"),
        "total_scan_tb_simulated": mark_simulated("retry_scan_total_tb", str(total_tb), unit="TB"),
        "prompt_tokens_simulated": mark_simulated("prompt_tokens", prompt_tokens, unit="tokens"),
        "token_cost_ref_usd": mark_simulated(
            "sim_token_cost_usd",
            float(sim_token_cost_usd),
            unit="USD",
            note="Reference order-of-magnitude comparison only; not a real invoice",
        ),
        "scan_on_demand_ref_usd": mark_simulated(
            "sim_scan_on_demand_ref_usd",
            float(sim_scan_on_demand_ref_usd),
            unit="USD",
            note="Reference 6.25 USD/TB telemetry comparison only; telemetry != billing",
        ),
    }


class ObservableExecutionRunner:
    """Executes SQL steps with 4-level correlation, dynamic byte estimation, and budget guard."""

    def __init__(self, conn: EngineConnection, agent_id: str = "fin_settlement_v2") -> None:
        self.conn = conn
        self.agent_id = agent_id

    def execute_with_evidence(
        self,
        contract: TaskContract,
        attempt_id: str,
        steps: Sequence[Dict[str, Any]],
        *,
        snapshot_id: str = "S1",
        snapshot_sha256: str = "",
        golden_expected_minor: Optional[int] = None,
        enforce_budget: bool = True,
    ) -> Dict[str, Any]:
        events: List[Dict[str, Any]] = []
        step_records: List[Dict[str, Any]] = []

        cum_sim_bytes = 0
        final_rows: List[Dict[str, Any]] = []
        aborted_reason: Optional[str] = None
        final_stage = TaskLifecycleStage.RUNNING

        events.append(
            {
                "seq": 1,
                "task_id": contract.task_id,
                "attempt_id": attempt_id,
                "step_id": "step_00_init",
                "event": "RUN_STARTED",
                "byte_budget_limit": contract.sim_budget_bytes,
                "enforce_budget": enforce_budget,
            }
        )

        for st in steps:
            step_id = st["step_id"]
            job_id = st.get("job_id", f"job_{attempt_id}_{step_id}")
            sql_text = st["sql"]
            sql_params = st.get("params")
            force_wide = bool(st.get("force_wide_schema", False))

            # Estimate bytes dynamically from row count * column width before executing query step
            est = estimate_query_scanned_bytes(self.conn, sql_text, force_wide_schema=force_wide)
            step_bytes = int(est["estimated_bytes"])

            if enforce_budget and (cum_sim_bytes + step_bytes > contract.sim_budget_bytes):
                aborted_reason = (
                    f"SIM_BYTES_BUDGET_EXCEEDED: required={cum_sim_bytes + step_bytes} "
                    f"> limit={contract.sim_budget_bytes} at {step_id}"
                )
                final_stage = TaskLifecycleStage.ABORTED_BUDGET
                events.append(
                    {
                        "seq": len(events) + 1,
                        "task_id": contract.task_id,
                        "attempt_id": attempt_id,
                        "step_id": step_id,
                        "job_id": job_id,
                        "event": "STEP_ABORTED_BUDGET",
                        "reason": aborted_reason,
                    }
                )
                break

            t0 = time.perf_counter()
            rows = self.conn.execute_dicts(sql_text, sql_params)
            measured_ms = round((time.perf_counter() - t0) * 1000.0, 3)

            final_rows = rows
            cum_sim_bytes += step_bytes

            labels = {
                "agent_id": self.agent_id,
                "task_id": contract.task_id,
                "attempt_id": attempt_id,
                "step_id": step_id,
                "env": "local_lab",
            }
            _ensure_telemetry_table(self.conn)
            exec_job_id = f"exec_{contract.task_id}_{attempt_id}_{job_id}"
            self.conn.execute("DELETE FROM information_schema_jobs_sim WHERE job_id = ?", (exec_job_id,))
            self.conn.execute(
                "INSERT INTO information_schema_jobs_sim VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    exec_job_id,
                    None,
                    "SELECT",
                    contract.task_id,
                    attempt_id,
                    0,
                    step_bytes,
                    int(est["bytes_per_column"]) * int(est["projected_columns"]),
                    json.dumps(labels, ensure_ascii=False),
                    "runtime_exec",
                ),
            )
            step_records.append(
                {
                    "task_id": contract.task_id,
                    "attempt_id": attempt_id,
                    "step_id": step_id,
                    "job_id": job_id,
                    "job_labels": labels,
                    "sql_sha256": canonical_sha256({"sql": sql_text}),
                    "row_count": len(rows),
                    "measured_wall_time_ms": measured_ms,
                    "scan_estimation": est,
                    "output_digest": canonical_sha256(rows),
                }
            )
            events.append(
                {
                    "seq": len(events) + 1,
                    "task_id": contract.task_id,
                    "attempt_id": attempt_id,
                    "step_id": step_id,
                    "job_id": job_id,
                    "job_labels": labels,
                    "event": "STEP_COMPLETED",
                    "measured_wall_time_ms": measured_ms,
                    "estimated_scanned_bytes": step_bytes,
                }
            )

        verification_passed = False
        delivered_value_minor: Optional[int] = None
        if final_stage != TaskLifecycleStage.ABORTED_BUDGET:
            if final_rows and "value_minor" in final_rows[0] and final_rows[0]["value_minor"] is not None:
                delivered_value_minor = int(final_rows[0]["value_minor"])
            elif final_rows and "net_minor" in final_rows[0]:
                delivered_value_minor = sum(
                    int(r["net_minor"]) for r in final_rows if r.get("quarter") in (None, "Q3")
                )

            if golden_expected_minor is not None:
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
                "attempt_id": attempt_id,
                "step_id": "step_final_gate",
                "event": "RUN_FINISHED",
                "lifecycle_stage": final_stage.value,
                "release_status": release_status,
                "aborted_reason": aborted_reason,
            }
        )

        total_measured_ms = round(sum(s["measured_wall_time_ms"] for s in step_records), 3)
        pack: Dict[str, Any] = {
            "task_id": contract.task_id,
            "attempt_id": attempt_id,
            "agent_id": self.agent_id,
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
                "cumulative_scanned_bytes_simulated": mark_simulated(
                    "cumulative_scanned_bytes",
                    cum_sim_bytes,
                    unit="bytes",
                    note="Estimated from scanned table rows * column width; not a Cloud invoice",
                ),
            },
            "steps": step_records,
            "event_chain": events,
        }
        pack["evidence_pack_sha256"] = canonical_sha256(pack)
        return pack
