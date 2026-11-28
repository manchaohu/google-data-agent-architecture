#!/usr/bin/env python3
"""LAB-09: 流式执行证据与结果完整性 (Streaming Execution Evidence & Result Completeness).

Aligned with《Google Data Agent 架构解析》Ch07 (7.2.2, 7.3, 7.4.2, 7.5).
"""

from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:  # sqlglot is an optional capability; the registry gates this lab behind it.
    import sqlglot
except ImportError:  # keep the module importable under the compat engine (CI skips the lab)
    sqlglot = None  # type: ignore[assignment]

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import canonical_sha256, compute_all_benchmarks  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    mark_simulated,
    mark_stub,
)
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


_SQL_A = (
    "SELECT s.product_id, SUM(s.discounted_minor - r.refund_minor) AS net_minor "
    "FROM sales_orders s "
    "INNER JOIN sales_refunds r ON s.line_id = r.line_id "
    "GROUP BY 1"
)

_SQL_B = (
    "WITH refund_by_line AS ("
    "SELECT line_id, SUM(refund_minor) AS refund_minor "
    "FROM sales_refunds WHERE refund_status = 'settled' GROUP BY line_id"
    ") "
    "SELECT CASE WHEN s.sale_date < DATE '2026-07-01' THEN '2026Q2' ELSE '2026Q3' END AS quarter, "
    "s.product_id, "
    "SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor "
    "FROM sales_orders AS s "
    "LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id "
    "WHERE s.sale_date >= DATE '2026-04-01' AND s.sale_date < DATE '2026-10-01' "
    "AND s.status = 'paid' AND s.is_test_account = FALSE "
    "GROUP BY 1, 2 ORDER BY 1, 2"
)

_SQL_B_WHITESPACE_COMMENT = (
    "/* audit: att_seg1_01 */\n"
    "WITH  refund_by_line  AS (\n"
    "  SELECT line_id, SUM(refund_minor) AS refund_minor\n"
    "  FROM sales_refunds\n"
    "  WHERE refund_status = 'settled'\n"
    "  GROUP BY line_id\n"
    ")\n"
    "-- grouped base aggregates\n"
    "SELECT CASE WHEN s.sale_date < DATE '2026-07-01' THEN '2026Q2' ELSE '2026Q3' END AS quarter,\n"
    "       s.product_id,\n"
    "       SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor\n"
    "FROM sales_orders AS s\n"
    "LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id\n"
    "WHERE s.sale_date >= DATE '2026-04-01' AND s.sale_date < DATE '2026-10-01'\n"
    "  AND s.status = 'paid' AND s.is_test_account = FALSE\n"
    "GROUP BY 1, 2 ORDER BY 1, 2"
)

_SQL_MISSING_REFUNDS = (
    "SELECT CASE WHEN s.sale_date < DATE '2026-07-01' THEN '2026Q2' ELSE '2026Q3' END AS quarter, "
    "s.product_id, "
    "SUM(s.discounted_minor) AS net_minor "
    "FROM sales_orders AS s "
    "WHERE s.sale_date >= DATE '2026-04-01' AND s.sale_date < DATE '2026-10-01' "
    "AND s.status = 'paid' AND s.is_test_account = FALSE "
    "GROUP BY 1, 2 ORDER BY 1, 2"
)

_S1_QOQ_ROWS: List[Dict[str, str]] = [
    {"quarter": "2026Q2", "product_id": "A", "net_minor": "9000"},
    {"quarter": "2026Q2", "product_id": "B", "net_minor": "18000"},
    {"quarter": "2026Q3", "product_id": "A", "net_minor": "8000"},
    {"quarter": "2026Q3", "product_id": "B", "net_minor": "10000"},
    {"quarter": "2026Q3", "product_id": "C", "net_minor": "5000"},
]

_S0_QOQ_ROWS: List[Dict[str, str]] = [
    {"quarter": "2026Q2", "product_id": "A", "net_minor": "9000"},
    {"quarter": "2026Q2", "product_id": "B", "net_minor": "18000"},
    {"quarter": "2026Q3", "product_id": "A", "net_minor": "8000"},
    {"quarter": "2026Q3", "product_id": "B", "net_minor": "12000"},
    {"quarter": "2026Q3", "product_id": "C", "net_minor": "5000"},
]

_LOCAL_VERIFICATION_ORDER: Dict[str, int] = {
    "STREAM_VISIBLE_ONLY": 1,
    "JOB_VERIFIED_FORMAL": 2,
}


def _normalize_sql_ast(sql_text: str) -> str:
    """Canonicalize SQL into normalized AST string (ignoring comments and whitespace)."""
    return sqlglot.parse_one(sql_text, read="duckdb").sql(dialect="duckdb", comments=False)


class LocalBigQueryJobStub:
    """Deterministic [STUB] simulating BigQuery jobs.get & paginated jobs.getQueryResults.

    This is a local in-memory mock and NEVER calls Google Cloud BigQuery.
    """

    def __init__(self, *, truncate_at: int = 3) -> None:
        self.truncate_at = max(1, min(len(_S1_QOQ_ROWS), int(truncate_at)))
        self.jobs_get_calls = 0
        self.jobs_get_query_results_calls = 0
        self._jobs: Dict[str, Dict[str, Any]] = {
            "bq_job_J7": {
                "projectId": "demo-proj",
                "location": "us-central1",
                "jobId": "bq_job_J7",
                "status": {"state": "DONE", "errorResult": None},
                "configuration": {"query": {"query": _SQL_B_WHITESPACE_COMMENT}},
                "rows": [dict(r) for r in _S1_QOQ_ROWS],
            },
            "bq_job_J7_s0": {
                "projectId": "demo-proj",
                "location": "us-central1",
                "jobId": "bq_job_J7",
                "status": {"state": "DONE", "errorResult": None},
                "configuration": {"query": {"query": _SQL_B}},
                "rows": [dict(r) for r in _S0_QOQ_ROWS],
            },
            "bq_job_J8": {
                "projectId": "demo-proj",
                "location": "us-central1",
                "jobId": "bq_job_J8",
                "status": {"state": "DONE", "errorResult": None},
                "configuration": {"query": {"query": _SQL_B}},
                "rows": [dict(r) for r in _S1_QOQ_ROWS],
            },
        }

    def jobs_get(self, job_key: str) -> Dict[str, Any]:
        self.jobs_get_calls += 1
        job = self._jobs[job_key]
        return mark_stub(
            "LocalBigQueryJobStub",
            {
                "projectId": job["projectId"],
                "location": job["location"],
                "jobId": job["jobId"],
                "status": dict(job["status"]),
                "configuration": {"query": dict(job["configuration"]["query"])},
            },
            rule_basis=f"local_jobs_get_{job_key}",
        )

    def jobs_get_query_results(
        self,
        job_key: str,
        *,
        page_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.jobs_get_query_results_calls += 1
        all_rows = self._jobs[job_key]["rows"]
        total_rows = len(all_rows)
        if page_token is None:
            slice_rows = [dict(r) for r in all_rows[: self.truncate_at]]
            next_token = "tok_page_2" if self.truncate_at < total_rows else None
        elif page_token == "tok_page_2":
            slice_rows = [dict(r) for r in all_rows[self.truncate_at :]]
            next_token = None
        else:
            raise ValueError(f"Unknown pageToken: {page_token!r}")

        return mark_stub(
            "LocalBigQueryJobStub",
            {
                "jobId": self._jobs[job_key]["jobId"],
                "jobComplete": True,
                "totalRows": total_rows,
                "pageToken": next_token,
                "rows": slice_rows,
            },
            rule_basis=f"local_jobs_getQueryResults_{job_key}_token_{page_token}",
        )


def _synthetic_event(
    scenario: str,
    attempt_id: str,
    receive_seq: int,
    message_type: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    return {
        "marker": "[SYNTHETIC_STREAM]",
        "scenario": scenario,
        "attempt_id": attempt_id,
        "receive_seq": receive_seq,
        "message_type": message_type,
        "payload": payload,
    }


def _build_stream_positional_vs_ast(*, attempts: int = 3) -> List[Dict[str, Any]]:
    """Build synthetic multi-attempt SQL stream with discarded candidate(s) + valid sql_b + J7."""
    events: List[Dict[str, Any]] = [
        _synthetic_event(
            "positional_vs_ast",
            "att_seg1_01",
            1,
            "systemMessage.data.matchedQuery",
            {"template_id": "vq_net_sales_qoq_v2"},
        )
    ]
    seq = 2
    n_attempts = max(1, int(attempts))
    for idx in range(1, n_attempts):
        events.append(
            _synthetic_event(
                "positional_vs_ast",
                "att_seg1_01",
                seq,
                "systemMessage.data.generatedSql",
                {"candidate_id": f"sql_a_{idx}" if idx > 1 else "sql_a", "sql": _SQL_A},
            )
        )
        seq += 1
        events.append(
            _synthetic_event(
                "positional_vs_ast",
                "att_seg1_01",
                seq,
                "systemMessage.error",
                {"code": "INVALID_ARGUMENT", "message": "sql_a join semantics rejected"},
            )
        )
        seq += 1

    events.append(
        _synthetic_event(
            "positional_vs_ast",
            "att_seg1_01",
            seq,
            "systemMessage.data.generatedSql",
            {"candidate_id": "sql_b", "sql": _SQL_B, "attempt_index": n_attempts},
        )
    )
    seq += 1
    events.append(
        _synthetic_event(
            "positional_vs_ast",
            "att_seg1_01",
            seq,
            "systemMessage.data.bigQueryJob",
            {"projectId": "demo-proj", "location": "us-central1", "jobId": "bq_job_J7"},
        )
    )
    seq += 1
    events.append(
        _synthetic_event(
            "positional_vs_ast",
            "att_seg1_01",
            seq,
            "systemMessage.data.result",
            {"name": "net_by_quarter_product", "totalRows": len(_S1_QOQ_ROWS)},
        )
    )
    return events


def _build_stream_truncated_result(truncate_at: int = 3) -> Dict[str, Any]:
    """Build synthetic DataResult with row-prefix approximation of 3,000,000 byte limit."""
    k = max(1, min(len(_S1_QOQ_ROWS), int(truncate_at)))
    visible_rows = [dict(r) for r in _S1_QOQ_ROWS[:k]]
    has_more = k < len(_S1_QOQ_ROWS)
    return _synthetic_event(
        "truncated_data_result",
        "att_seg2_01",
        1,
        "systemMessage.data.result",
        {
            "name": "net_by_quarter_product",
            "truncated": has_more,
            "byteSize_simulated": mark_simulated(
                "data_result_byte_size",
                3_000_000,
                unit="bytes",
                note="Row-prefix local approximation without allocating 3,000,000 bytes",
            ),
            "totalRows": len(_S1_QOQ_ROWS),
            "pageToken": "tok_page_2" if has_more else None,
            "rows": visible_rows,
        },
    )


def _build_stream_trailer_or_ok(*, inject_trailer_error: bool) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = [
        _synthetic_event(
            "trailer_gate",
            "att_seg3_01",
            1,
            "systemMessage.data.generatedSql",
            {"candidate_id": "sql_b", "sql": _SQL_B},
        ),
        _synthetic_event(
            "trailer_gate",
            "att_seg3_01",
            2,
            "systemMessage.data.bigQueryJob",
            {"projectId": "demo-proj", "location": "us-central1", "jobId": "bq_job_J7"},
        ),
        _synthetic_event(
            "trailer_gate",
            "att_seg3_01",
            3,
            "systemMessage.data.result",
            {"name": "net_by_quarter_product", "totalRows": len(_S1_QOQ_ROWS), "rows": list(_S1_QOQ_ROWS)},
        ),
        _synthetic_event(
            "trailer_gate",
            "att_seg3_01",
            4,
            "systemMessage.text",
            {"textType": "FINAL_RESPONSE", "text": "2026Q3 净销售额为 230.00 元，较 Q2 下降 40.00 元。"},
        ),
    ]
    if inject_trailer_error:
        events.append(
            _synthetic_event(
                "trailer_gate",
                "att_seg3_01",
                5,
                "transport.trailerError",
                {
                    "httpStatus": 200,
                    "trailerStatus": "INTERNAL",
                    "message": "HTTP 200 header followed by stream trailer INTERNAL error",
                },
            )
        )
    return events


def _build_stream_dual_job_same_sql() -> List[Dict[str, Any]]:
    return [
        _synthetic_event(
            "dual_job_same_sql",
            "att_seg5_01",
            1,
            "systemMessage.data.generatedSql",
            {"candidate_id": "sql_b_1", "sql": _SQL_B},
        ),
        _synthetic_event(
            "dual_job_same_sql",
            "att_seg5_01",
            2,
            "systemMessage.data.bigQueryJob",
            {"projectId": "demo-proj", "location": "us-central1", "jobId": "bq_job_J7", "jobKey": "bq_job_J7_s0"},
        ),
        _synthetic_event(
            "dual_job_same_sql",
            "att_seg5_01",
            3,
            "systemMessage.data.generatedSql",
            {"candidate_id": "sql_b_2", "sql": _SQL_B},
        ),
        _synthetic_event(
            "dual_job_same_sql",
            "att_seg5_01",
            4,
            "systemMessage.data.bigQueryJob",
            {"projectId": "demo-proj", "location": "us-central1", "jobId": "bq_job_J8", "jobKey": "bq_job_J8"},
        ),
    ]


def _build_stream_looker_no_job_handle() -> List[Dict[str, Any]]:
    return [
        _synthetic_event(
            "looker_no_job_handle",
            "att_seg6_looker",
            1,
            "systemMessage.data.matchedQuery",
            {"connector": "looker_explore", "template_id": "vq_net_sales_qoq_v2"},
        ),
        _synthetic_event(
            "looker_no_job_handle",
            "att_seg6_looker",
            2,
            "systemMessage.data.generatedSql",
            {"candidate_id": "sql_looker", "sql": _SQL_B},
        ),
        _synthetic_event(
            "looker_no_job_handle",
            "att_seg6_looker",
            3,
            "systemMessage.data.result",
            {"name": "looker_result", "totalRows": len(_S1_QOQ_ROWS), "rows": list(_S1_QOQ_ROWS)},
        ),
        _synthetic_event(
            "looker_no_job_handle",
            "att_seg6_looker",
            4,
            "systemMessage.text",
            {"textType": "FINAL_RESPONSE", "text": "Looker connector result returned without BigQuery job handle."},
        ),
    ]


def _build_stream_permission_denied() -> List[Dict[str, Any]]:
    return [
        _synthetic_event(
            "permission_denied_no_rewrite",
            "att_seg6_auth",
            1,
            "systemMessage.data.generatedSql",
            {"candidate_id": "sql_auth_1", "sql": _SQL_B},
        ),
        _synthetic_event(
            "permission_denied_no_rewrite",
            "att_seg6_auth",
            2,
            "systemMessage.error",
            {
                "code": "PERMISSION_DENIED",
                "httpStatus": 403,
                "message": "Caller lacks bigquery.jobs.create on target dataset",
            },
        ),
    ]


class EvidenceLedgerStore:
    """Append-only raw observation nodes + versioned evidence links + idempotent deliverables."""

    def __init__(self, conn: Any) -> None:
        self.conn = conn
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS observation_nodes (
                node_id TEXT PRIMARY KEY,
                attempt_id TEXT NOT NULL,
                receive_seq INTEGER NOT NULL,
                message_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                payload_sha256 TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS evidence_links (
                link_version INTEGER PRIMARY KEY AUTOINCREMENT,
                from_ref TEXT NOT NULL,
                to_ref TEXT NOT NULL,
                link_status TEXT NOT NULL,
                basis_type TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS deliverables (
                task_id TEXT NOT NULL,
                revision_no INTEGER NOT NULL,
                deliverable_sha256 TEXT NOT NULL,
                PRIMARY KEY (task_id, revision_no)
            );
            """
        )

    def append_observations(self, events: Sequence[Dict[str, Any]]) -> List[Dict[str, str]]:
        inserted: List[Dict[str, str]] = []
        for ev in events:
            node_id = f"{ev['attempt_id']}:{ev['receive_seq']}"
            digest = canonical_sha256(ev["payload"])
            self.conn.execute(
                "INSERT OR IGNORE INTO observation_nodes VALUES (?, ?, ?, ?, ?, ?)",
                (
                    node_id,
                    str(ev["attempt_id"]),
                    int(ev["receive_seq"]),
                    str(ev["message_type"]),
                    json.dumps(ev["payload"], sort_keys=True, ensure_ascii=False),
                    digest,
                ),
            )
            inserted.append({"node_id": node_id, "payload_sha256": digest})
        self.conn.commit()
        return inserted

    def list_observation_digests(self, attempt_id: str) -> List[Tuple[str, str]]:
        cur = self.conn.execute(
            "SELECT node_id, payload_sha256 FROM observation_nodes WHERE attempt_id = ? ORDER BY receive_seq",
            (attempt_id,),
        )
        return [(str(row[0]), str(row[1])) for row in cur.fetchall()]

    def count_observations(self, attempt_id: str) -> int:
        cur = self.conn.execute(
            "SELECT COUNT(*) FROM observation_nodes WHERE attempt_id = ?",
            (attempt_id,),
        )
        return int(cur.fetchone()[0])

    def append_link(self, from_ref: str, to_ref: str, link_status: str, basis_type: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO evidence_links (from_ref, to_ref, link_status, basis_type) VALUES (?, ?, ?, ?)",
            (from_ref, to_ref, link_status, basis_type),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def count_links(self, from_ref: str, to_ref: str) -> int:
        cur = self.conn.execute(
            "SELECT COUNT(*) FROM evidence_links WHERE from_ref = ? AND to_ref = ?",
            (from_ref, to_ref),
        )
        return int(cur.fetchone()[0])

    def publish_idempotent(self, task_id: str, revision_no: int, payload_digest: str) -> int:
        self.conn.execute(
            "INSERT OR IGNORE INTO deliverables VALUES (?, ?, ?)",
            (task_id, int(revision_no), payload_digest),
        )
        self.conn.commit()
        cur = self.conn.execute(
            "SELECT COUNT(*) FROM deliverables WHERE task_id = ? AND revision_no = ?",
            (task_id, int(revision_no)),
        )
        return int(cur.fetchone()[0])


def _sum_rows_minor(rows: Sequence[Dict[str, Any]], *, quarter: Optional[str] = None) -> int:
    return sum(
        int(row["net_minor"])
        for row in rows
        if quarter is None or row.get("quarter") == quarter
    )


def _format_qoq_pct(delta_minor: int, base_minor: int) -> str:
    if base_minor == 0:
        return "N/A_ZERO_BASE"
    pct = (Decimal(delta_minor) / Decimal(base_minor)) * Decimal("100")
    rounded = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}%"


def _compute_python_qoq_from_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Deterministic Python pure function over integer minor cents & Decimal."""
    products = sorted({str(r["product_id"]) for r in rows})
    q2_by_prod = {pid: 0 for pid in products}
    q3_by_prod = {pid: 0 for pid in products}

    for r in rows:
        pid = str(r["product_id"])
        amt = int(r["net_minor"])
        if r["quarter"] == "2026Q2":
            q2_by_prod[pid] += amt
        elif r["quarter"] == "2026Q3":
            q3_by_prod[pid] += amt

    q2_total = sum(q2_by_prod.values())
    q3_total = sum(q3_by_prod.values())
    total_delta = q3_total - q2_total

    per_product: Dict[str, Dict[str, Any]] = {}
    for pid in products:
        prev_v = q2_by_prod[pid]
        curr_v = q3_by_prod[pid]
        d_v = curr_v - prev_v
        per_product[pid] = {
            "q2_net_minor": prev_v,
            "q3_net_minor": curr_v,
            "delta_minor": d_v,
            "qoq_pct": _format_qoq_pct(d_v, prev_v),
        }

    sum_product_deltas = sum(v["delta_minor"] for v in per_product.values())
    return {
        "q2_net_minor": q2_total,
        "q3_net_minor": q3_total,
        "delta_minor": total_delta,
        "qoq_pct": _format_qoq_pct(total_delta, q2_total),
        "products": per_product,
        "sum_product_deltas_minor": sum_product_deltas,
        "conservation_passed": sum_product_deltas == total_delta,
        "zero_division_raised": False,
    }


def _evaluate_trailer_stream(
    ledger: EvidenceLedgerStore,
    events: Sequence[Dict[str, Any]],
    *,
    task_id: str,
    revision_no: int,
    bypass_gate: bool,
) -> Dict[str, Any]:
    ledger.append_observations(events)
    has_final_text = any(
        ev["message_type"] == "systemMessage.text"
        and ev["payload"].get("textType") == "FINAL_RESPONSE"
        for ev in events
    )
    trailer_errors = [ev for ev in events if ev["message_type"] == "transport.trailerError"]
    if trailer_errors:
        transport_status = "TRANSPORT_FAILED"
    elif has_final_text:
        transport_status = "OK"
    else:
        transport_status = "TRANSPORT_UNKNOWN"

    if bypass_gate:
        published = has_final_text
        deliverable_count = 1 if published else 0
    else:
        published = transport_status == "OK" and has_final_text
        if published:
            deliverable_count = ledger.publish_idempotent(
                task_id,
                revision_no,
                canonical_sha256(events),
            )
        else:
            deliverable_count = 0

    return {
        "transport_status": transport_status,
        "published": published,
        "deliverable_count": deliverable_count,
    }


def _paginate_job_results(stub: LocalBigQueryJobStub, job_key: str) -> Dict[str, Any]:
    pages: List[Dict[str, Any]] = []
    collected: List[Dict[str, Any]] = []
    next_token: Optional[str] = None
    total_rows = 0
    job_complete = False

    while True:
        page_wrap = stub.jobs_get_query_results(job_key, page_token=next_token)
        page = page_wrap["decision"]
        pages.append(
            {
                "row_count": len(page["rows"]),
                "pageToken": page["pageToken"],
                "totalRows": page["totalRows"],
                "jobComplete": page["jobComplete"],
            }
        )
        collected.extend(page["rows"])
        total_rows = int(page["totalRows"])
        job_complete = bool(page["jobComplete"])
        next_token = page["pageToken"]
        if next_token is None:
            break

    return {
        "pages": pages,
        "rows": collected,
        "fetched_row_count": len(collected),
        "totalRows": total_rows,
        "final_page_token": next_token,
        "jobComplete": job_complete,
    }


class Lab09StreamingEvidenceCompleteness(BaseLab):
    """LAB-09: Streaming execution evidence, pagination, two-stage gate, and pure Python post-processing."""

    lab_id = "LAB-09"
    title = "流式执行证据与结果完整性 (Streaming Execution Evidence & Result Completeness)"
    folder_name = "lab09_streaming_evidence_completeness"
    book_chapters = ("Ch07",)
    required_capabilities = ("sqlglot",)

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--truncate-at",
            type=int,
            default=3,
            help="Visible row prefix length for truncated DataResult (default: 3)",
        )
        parser.add_argument(
            "--inject-trailer-error",
            action=argparse.BooleanOptionalAction,
            default=False,
            help="Inject HTTP 200 trailer error in interactive CLI run (default: False)",
        )
        parser.add_argument(
            "--attempts",
            type=int,
            default=3,
            help="Number of generatedSql attempts in interactive CLI stream (default: 3)",
        )

    def _open_ledger(self, ctx: LabContext, db_name: str) -> EvidenceLedgerStore:
        conn = ctx.open_sqlite(str(ctx.temp_dir / db_name))
        return EvidenceLedgerStore(conn)

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        # Segment 1 baseline: positional matching binds first generatedSql (sql_a) to J7
        s1_events = _build_stream_positional_vs_ast(attempts=2)
        sql_candidates = [e for e in s1_events if e["message_type"] == "systemMessage.data.generatedSql"]
        job_events = [e for e in s1_events if e["message_type"] == "systemMessage.data.bigQueryJob"]
        positional_bound_candidate = sql_candidates[0]["payload"]["candidate_id"]
        positional_bound_job = job_events[0]["payload"]["jobId"]
        self.check("seg1_baseline_positional_binds_sql_a", positional_bound_candidate, "sql_a")

        # Segment 2 baseline: summing only truncated visible rows[:3]
        trunc_ev = _build_stream_truncated_result(truncate_at=3)
        visible_rows = trunc_ev["payload"]["rows"]
        visible_sum_minor = _sum_rows_minor(visible_rows)
        self.check("seg2_baseline_truncated_visible_count", len(visible_rows), 3)
        self.check("seg2_baseline_truncated_visible_sum", visible_sum_minor, 35000)
        self.check("seg2_baseline_page_token", trunc_ev["payload"]["pageToken"], "tok_page_2")

        # Segment 3 baseline: publish immediately upon seeing FINAL_RESPONSE despite trailer error
        trailer_events = _build_stream_trailer_or_ok(inject_trailer_error=True)
        ledger_b = self._open_ledger(ctx, "lab09_baseline.db")
        trailer_pub_b = _evaluate_trailer_stream(
            ledger_b,
            trailer_events,
            task_id="T_LAB09_BASE",
            revision_no=1,
            bypass_gate=True,
        )
        self.check("seg3_baseline_premature_publish", trailer_pub_b["published"], True)
        self.check("seg3_baseline_deliverable_count", trailer_pub_b["deliverable_count"], 1)

        # Segment 4 baseline: string comparison ("9000" > "18000") & ZeroDivisionError on missing C base
        str_gt = "9000" > "18000"
        zero_div_caught = False
        try:
            q2_c_missing_as_int = 0
            _ = (5000 - q2_c_missing_as_int) / q2_c_missing_as_int
        except ZeroDivisionError:
            zero_div_caught = True
        self.check("seg4_baseline_string_9000_gt_18000", str_gt, True)
        self.check("seg4_baseline_zero_division_caught", zero_div_caught, True)

        return {
            "positional_matching": {
                "stream_marker": "[SYNTHETIC_STREAM]",
                "bound_candidate_id": positional_bound_candidate,
                "bound_job_id": positional_bound_job,
            },
            "truncated_sum": {
                "event": trunc_ev,
                "visible_row_count": len(visible_rows),
                "visible_sum_minor": visible_sum_minor,
            },
            "trailer_premature_publish": trailer_pub_b,
            "string_and_zero_div": {
                "string_9000_gt_18000": str_gt,
                "zero_division_caught": zero_div_caught,
            },
            "summary": (
                f"按位置误绑 {positional_bound_candidate}；"
                f"截断 {len(visible_rows)} 行求和 {visible_sum_minor}；"
                f"尾部错误仍发布={trailer_pub_b['published']}；"
                f"字符串 '9000'>'18000' 为 {str_gt} 且触发 ZeroDivisionError"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        bm = compute_all_benchmarks()
        qoq_oracle = bm["qoq_s1"]
        s0_q3_oracle = int(bm["q3_v2_net_s0_minor"])
        stub = LocalBigQueryJobStub(truncate_at=3)
        ledger = self._open_ledger(ctx, "lab09_mechanism.db")

        # Segment 1 mechanism: sqlglot AST matching + JOBS_GET verification
        s1_events = _build_stream_positional_vs_ast(attempts=2)
        ledger.append_observations(s1_events)
        j7_meta = stub.jobs_get("bq_job_J7")
        j7_norm = _normalize_sql_ast(j7_meta["decision"]["configuration"]["query"]["query"])

        candidate_statuses: Dict[str, str] = {}
        verified_candidate: Optional[str] = None
        verified_basis: Optional[str] = None
        for ev in s1_events:
            if ev["message_type"] == "systemMessage.data.generatedSql":
                cid = str(ev["payload"]["candidate_id"])
                cand_norm = _normalize_sql_ast(ev["payload"]["sql"])
                if cand_norm == j7_norm:
                    candidate_statuses[cid] = "VERIFIED"
                    verified_candidate = cid
                    verified_basis = "JOB_QUERY_MATCH"
                    ledger.append_link(cid, "bq_job_J7", "VERIFIED", "JOB_QUERY_MATCH")
                else:
                    candidate_statuses[cid] = "DISCARDED_CANDIDATE"

        byte_equal_ws_comment = _SQL_B == _SQL_B_WHITESPACE_COMMENT
        ast_equal_ws_comment = _normalize_sql_ast(_SQL_B) == _normalize_sql_ast(_SQL_B_WHITESPACE_COMMENT)
        ast_equal_missing_refunds = _normalize_sql_ast(_SQL_B) == _normalize_sql_ast(_SQL_MISSING_REFUNDS)

        self.check("seg1_mech_verified_candidate", verified_candidate, "sql_b")
        self.check("seg1_mech_sql_a_status", candidate_statuses.get("sql_a"), "DISCARDED_CANDIDATE")
        self.check("seg1_mech_basis_type", verified_basis, "JOB_QUERY_MATCH")
        self.check("seg1_mech_ws_comment_byte_eq", byte_equal_ws_comment, False)
        self.check("seg1_mech_ws_comment_ast_eq", ast_equal_ws_comment, True)
        self.check("seg1_mech_missing_refunds_ast_eq", ast_equal_missing_refunds, False)

        # Segment 2 mechanism: paginated jobs_get_query_results reconciliation
        paged = _paginate_job_results(stub, "bq_job_J7")
        complete_sum_minor = _sum_rows_minor(paged["rows"])
        q2_sum_minor = _sum_rows_minor(paged["rows"], quarter="2026Q2")
        q3_sum_minor = _sum_rows_minor(paged["rows"], quarter="2026Q3")
        trunc_visible_sum = _sum_rows_minor(_build_stream_truncated_result(3)["payload"]["rows"])

        self.check("seg2_mech_fetched_eq_total_rows", paged["fetched_row_count"], paged["totalRows"])
        self.check("seg2_mech_total_rows_5", paged["totalRows"], 5)
        self.check("seg2_mech_final_page_token_none", paged["final_page_token"], None)
        self.check("seg2_mech_job_complete", paged["jobComplete"], True)
        self.check("seg2_mech_page2_rows_2", paged["pages"][1]["row_count"], 2)
        self.check("seg2_mech_complete_sum", complete_sum_minor, 50000)
        self.check("seg2_mech_visible_lt_complete", trunc_visible_sum, complete_sum_minor, comparator="lt")
        self.check("seg2_mech_q2_sum", q2_sum_minor, int(qoq_oracle["q2_net_minor"]))
        self.check("seg2_mech_q3_sum", q3_sum_minor, int(qoq_oracle["q3_net_minor"]))

        # Segment 3 mechanism: trailer error blocks publish + idempotent publish + append-only ledger
        trailer_events = _build_stream_trailer_or_ok(inject_trailer_error=True)
        trailer_res = _evaluate_trailer_stream(
            ledger,
            trailer_events,
            task_id="T_LAB09_TRAILER",
            revision_no=1,
            bypass_gate=False,
        )
        self.check("seg3_mech_trailer_transport_status", trailer_res["transport_status"], "TRANSPORT_FAILED")
        self.check("seg3_mech_trailer_published", trailer_res["published"], False)
        self.check("seg3_mech_trailer_deliverable_count", trailer_res["deliverable_count"], 0)

        # Idempotent publish twice with (T_LAB09_PUB, 1)
        ok_events = _build_stream_trailer_or_ok(inject_trailer_error=False)
        ok_events_idemp = [
            _synthetic_event("idempotent_pub", "att_seg3_ok", ev["receive_seq"], ev["message_type"], ev["payload"])
            for ev in ok_events
        ]
        pub1 = _evaluate_trailer_stream(ledger, ok_events_idemp, task_id="T_LAB09_PUB", revision_no=1, bypass_gate=False)
        pub2 = _evaluate_trailer_stream(ledger, ok_events_idemp, task_id="T_LAB09_PUB", revision_no=1, bypass_gate=False)
        self.check("seg3_mech_idempotent_pub1_count", pub1["deliverable_count"], 1)
        self.check("seg3_mech_idempotent_pub2_count", pub2["deliverable_count"], 1)

        # Append-only verification: 5 nodes stay 5 and digests unchanged when link updated to SUPERSEDED
        ledger.append_observations(trailer_events)
        digests_before = ledger.list_observation_digests("att_seg3_01")
        raw_count_before = ledger.count_observations("att_seg3_01")
        ledger.append_link("att_seg3_01:1", "bq_job_J7", "CANDIDATE", "NAME_REF")
        ledger.append_link("att_seg3_01:1", "bq_job_J7", "SUPERSEDED", "JOB_QUERY_MATCH")
        digests_after = ledger.list_observation_digests("att_seg3_01")
        raw_count_after = ledger.count_observations("att_seg3_01")
        link_versions = ledger.count_links("att_seg3_01:1", "bq_job_J7")

        self.check("seg3_mech_raw_obs_before", raw_count_before, 5)
        self.check("seg3_mech_raw_obs_after", raw_count_after, 5)
        self.check("seg3_mech_link_versions", link_versions, 2)
        self.check("seg3_mech_node_digests_immutable", digests_after, digests_before)

        # Segment 4 mechanism: integer cents & Decimal post-processing on fetched rows
        int_gt = 9000 > 18000
        qoq_computed = _compute_python_qoq_from_rows(paged["rows"])
        self.check("seg4_mech_int_9000_gt_18000", int_gt, False)
        self.check("seg4_mech_delta_minor", qoq_computed["delta_minor"], int(qoq_oracle["delta_minor"]))
        self.check("seg4_mech_qoq_pct", qoq_computed["qoq_pct"], str(qoq_oracle["qoq_pct"]))
        self.check(
            "seg4_mech_prod_a_delta",
            qoq_computed["products"]["A"]["delta_minor"],
            int(qoq_oracle["products"]["A"]["delta_minor"]),
        )
        self.check(
            "seg4_mech_prod_a_pct",
            qoq_computed["products"]["A"]["qoq_pct"],
            str(qoq_oracle["products"]["A"]["qoq_pct"]),
        )
        self.check(
            "seg4_mech_prod_b_delta",
            qoq_computed["products"]["B"]["delta_minor"],
            int(qoq_oracle["products"]["B"]["delta_minor"]),
        )
        self.check(
            "seg4_mech_prod_b_pct",
            qoq_computed["products"]["B"]["qoq_pct"],
            str(qoq_oracle["products"]["B"]["qoq_pct"]),
        )
        self.check(
            "seg4_mech_prod_c_delta",
            qoq_computed["products"]["C"]["delta_minor"],
            int(qoq_oracle["products"]["C"]["delta_minor"]),
        )
        self.check("seg4_mech_prod_c_pct", qoq_computed["products"]["C"]["qoq_pct"], "N/A_ZERO_BASE")
        self.check("seg4_mech_zero_division_raised", qoq_computed["zero_division_raised"], False)
        self.check("seg4_mech_conservation_passed", qoq_computed["conservation_passed"], True)
        self.check("seg4_mech_sum_product_deltas", qoq_computed["sum_product_deltas_minor"], -4000)

        # Segment 5 mechanism: same SQL text -> bq_job_J7 & bq_job_J8 -> AMBIGUOUS -> pick last DONE & errorResult None (J8)
        dual_events = _build_stream_dual_job_same_sql()
        ledger.append_observations(dual_events)
        job_refs = [e["payload"] for e in dual_events if e["message_type"] == "systemMessage.data.bigQueryJob"]
        dual_link_status = "AMBIGUOUS" if len(job_refs) > 1 else "VERIFIED"

        done_clean_jobs: List[Dict[str, Any]] = []
        job_summaries: Dict[str, Dict[str, Any]] = {}
        for ref in job_refs:
            jkey = str(ref["jobKey"])
            meta = stub.jobs_get(jkey)["decision"]
            jrows = _paginate_job_results(stub, jkey)["rows"]
            jq2 = _sum_rows_minor(jrows, quarter="2026Q2")
            jq3 = _sum_rows_minor(jrows, quarter="2026Q3")
            job_summaries[str(ref["jobId"])] = {
                "job_key": jkey,
                "state": meta["status"]["state"],
                "errorResult": meta["status"]["errorResult"],
                "rows": jrows,
                "q2_minor": jq2,
                "q3_minor": jq3,
            }
            if meta["status"]["state"] == "DONE" and meta["status"]["errorResult"] is None:
                done_clean_jobs.append({"jobId": str(ref["jobId"]), "q2_minor": jq2, "q3_minor": jq3, "rows": jrows})

        selected_job = done_clean_jobs[-1]
        j7_q3_b_rows = [r for r in job_summaries["bq_job_J7"]["rows"] if r["quarter"] == "2026Q3" and r["product_id"] == "B"]
        j7_q3_b_minor = int(j7_q3_b_rows[0]["net_minor"])

        self.check("seg5_mech_link_status", dual_link_status, "AMBIGUOUS")
        self.check("seg5_mech_selected_job_id", selected_job["jobId"], "bq_job_J8")
        self.check("seg5_mech_j8_q2_minor", selected_job["q2_minor"], int(qoq_oracle["q2_net_minor"]))
        self.check("seg5_mech_j8_q3_minor", selected_job["q3_minor"], int(qoq_oracle["q3_net_minor"]))
        self.check("seg5_mech_j7_q3_b_minor", j7_q3_b_minor, 12000)
        self.check("seg5_mech_j7_q3_minor", job_summaries["bq_job_J7"]["q3_minor"], s0_q3_oracle)

        # Interactive CLI run
        interactive_res = self._run_interactive_cli(ctx, ledger)

        return {
            "ast_reconciliation": {
                "verified_candidate": verified_candidate,
                "basis_type": verified_basis,
                "candidate_statuses": candidate_statuses,
                "ws_comment_byte_equal": byte_equal_ws_comment,
                "ws_comment_ast_equal": ast_equal_ws_comment,
                "missing_refunds_ast_equal": ast_equal_missing_refunds,
            },
            "paginated_completeness": {
                "pages": paged["pages"],
                "fetched_row_count": paged["fetched_row_count"],
                "total_rows": paged["totalRows"],
                "final_page_token": paged["final_page_token"],
                "job_complete": paged["jobComplete"],
                "complete_sum_minor": complete_sum_minor,
                "q2_sum_minor": q2_sum_minor,
                "q3_sum_minor": q3_sum_minor,
            },
            "two_stage_gate_and_ledger": {
                "trailer_blocked": trailer_res,
                "idempotent_publish_1": pub1,
                "idempotent_publish_2": pub2,
                "raw_observation_count_before": raw_count_before,
                "raw_observation_count_after": raw_count_after,
                "link_versions": link_versions,
                "digests_unchanged": digests_after == digests_before,
            },
            "deterministic_qoq_python": {
                "int_9000_gt_18000": int_gt,
                **qoq_computed,
            },
            "dual_job_disambiguation": {
                "link_status": dual_link_status,
                "selected_job_id": selected_job["jobId"],
                "selected_q2_minor": selected_job["q2_minor"],
                "selected_q3_minor": selected_job["q3_minor"],
                "selected_rows": selected_job["rows"],
                "j7_s0_q3_b_minor": j7_q3_b_minor,
                "j7_s0_q3_minor": job_summaries["bq_job_J7"]["q3_minor"],
                "jobs": job_summaries,
            },
            "interactive_cli_run": interactive_res,
            "summary": (
                f"AST 关联 {verified_candidate}->{verified_basis}；"
                f"分页拉齐 {paged['fetched_row_count']}/{paged['totalRows']} 行总额 {complete_sum_minor}；"
                f"尾部错误阻断发布（{trailer_res['deliverable_count']}），幂等重发保持 {pub2['deliverable_count']}；"
                f"QoQ 差额 {qoq_computed['delta_minor']}（{qoq_computed['qoq_pct']}）；"
                f"双作业 AMBIGUOUS 采信 {selected_job['jobId']}（Q3={selected_job['q3_minor']}）"
            ),
        }

    def _run_interactive_cli(self, ctx: LabContext, ledger: EvidenceLedgerStore) -> Dict[str, Any]:
        truncate_at = max(1, min(len(_S1_QOQ_ROWS), int(ctx.args.truncate_at)))
        inject_trailer = bool(ctx.args.inject_trailer_error)
        attempts = max(1, int(ctx.args.attempts))

        cli_stub = LocalBigQueryJobStub(truncate_at=truncate_at)
        trunc_ev = _build_stream_truncated_result(truncate_at=truncate_at)
        visible_rows = trunc_ev["payload"]["rows"]
        visible_sum_minor = _sum_rows_minor(visible_rows)
        paged = _paginate_job_results(cli_stub, "bq_job_J7")
        complete_sum_minor = _sum_rows_minor(paged["rows"])

        trailer_events = [
            _synthetic_event("cli_trailer", f"att_cli_tr_{inject_trailer}", ev["receive_seq"], ev["message_type"], ev["payload"])
            for ev in _build_stream_trailer_or_ok(inject_trailer_error=inject_trailer)
        ]
        trailer_cli = _evaluate_trailer_stream(
            ledger,
            trailer_events,
            task_id="T_LAB09_CLI",
            revision_no=1,
            bypass_gate=False,
        )

        attempt_events = _build_stream_positional_vs_ast(attempts=attempts)
        sql_segs = [e for e in attempt_events if e["message_type"] == "systemMessage.data.generatedSql"]
        j7_norm = _normalize_sql_ast(cli_stub.jobs_get("bq_job_J7")["decision"]["configuration"]["query"]["query"])
        bound_attempt: Optional[int] = None
        for seg in sql_segs:
            if _normalize_sql_ast(seg["payload"]["sql"]) == j7_norm:
                bound_attempt = int(seg["payload"]["attempt_index"])

        auth_events = _build_stream_permission_denied()
        auth_stop_attempt = 0
        next_rewrite = False
        auth_status = "OK"
        for ev in auth_events:
            if ev["message_type"] == "systemMessage.data.generatedSql":
                auth_stop_attempt += 1
            elif ev["message_type"] == "systemMessage.error" and ev["payload"].get("code") == "PERMISSION_DENIED":
                auth_status = "REJECTED_BY_AUTH"
                next_rewrite = False
                break

        return {
            "args": {
                "truncate_at": truncate_at,
                "inject_trailer_error": inject_trailer,
                "attempts": attempts,
            },
            "truncation_result": {
                "visible_row_count": len(visible_rows),
                "visible_sum_minor": visible_sum_minor,
                "complete_row_count": paged["fetched_row_count"],
                "complete_sum_minor": complete_sum_minor,
            },
            "trailer_result": trailer_cli,
            "attempts_result": {
                "sql_segments_observed": len(sql_segs),
                "bound_on_attempt": bound_attempt,
                "auth_stop_attempt": auth_stop_attempt,
                "next_rewrite_triggered": next_rewrite,
                "auth_status": auth_status,
            },
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        # 6A: Looker / DB connector stream without bigQueryJob
        looker_events = _build_stream_looker_no_job_handle()
        looker_stub = LocalBigQueryJobStub()
        has_job_handle = any(e["message_type"] == "systemMessage.data.bigQueryJob" for e in looker_events)
        if not has_job_handle:
            job_lookup_status = "job_metadata_unobserved"
            verification_label = "STREAM_VISIBLE_ONLY"
        else:
            job_lookup_status = "job_verified"
            verification_label = "JOB_VERIFIED_FORMAL"

        # 6B: PERMISSION_DENIED stops on first attempt without SQL rewrite retry
        auth_events = _build_stream_permission_denied()
        rewrite_attempts_count = 0
        next_rewrite_triggered = False
        auth_status = "OK"
        auth_reason_code = "OK"
        for ev in auth_events:
            if ev["message_type"] == "systemMessage.data.generatedSql":
                rewrite_attempts_count += 1
            elif ev["message_type"] == "systemMessage.error":
                code = str(ev["payload"].get("code", ""))
                if code == "PERMISSION_DENIED":
                    auth_status = "REJECTED_BY_AUTH"
                    auth_reason_code = code
                    next_rewrite_triggered = False
                    break

        self.check("seg6_bnd_looker_status", job_lookup_status, "job_metadata_unobserved")
        self.check("seg6_bnd_looker_jobs_get_calls", looker_stub.jobs_get_calls, 0)
        self.check("seg6_bnd_looker_label", verification_label, "STREAM_VISIBLE_ONLY")
        self.check(
            "seg6_bnd_verification_tier_lower",
            _LOCAL_VERIFICATION_ORDER[verification_label],
            _LOCAL_VERIFICATION_ORDER["JOB_VERIFIED_FORMAL"],
            comparator="lt",
        )
        self.check("seg6_bnd_auth_rewrite_count", rewrite_attempts_count, 1)
        self.check("seg6_bnd_auth_next_rewrite", next_rewrite_triggered, False)
        self.check("seg6_bnd_auth_status", auth_status, "REJECTED_BY_AUTH")
        self.check("seg6_bnd_auth_reason_code", auth_reason_code, "PERMISSION_DENIED")

        return {
            "looker_no_job_handle": {
                "stream_marker": "[SYNTHETIC_STREAM]",
                "job_lookup_status": job_lookup_status,
                "jobs_get_calls": looker_stub.jobs_get_calls,
                "verification_label": verification_label,
                "compared_formal_label": "JOB_VERIFIED_FORMAL",
                "local_order_rank": _LOCAL_VERIFICATION_ORDER[verification_label],
                "formal_local_order_rank": _LOCAL_VERIFICATION_ORDER["JOB_VERIFIED_FORMAL"],
            },
            "permission_denied_no_rewrite": {
                "stream_marker": "[SYNTHETIC_STREAM]",
                "rewrite_attempts_count": rewrite_attempts_count,
                "next_rewrite_triggered": next_rewrite_triggered,
                "status": auth_status,
                "reason_code": auth_reason_code,
            },
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        b_cand = baseline_res["positional_matching"]["bound_candidate_id"]
        m_cand = mechanism_res["ast_reconciliation"]["verified_candidate"]
        b_sum = baseline_res["truncated_sum"]["visible_sum_minor"]
        m_sum = mechanism_res["paginated_completeness"]["complete_sum_minor"]
        b_pub = baseline_res["trailer_premature_publish"]["published"]
        m_pub = mechanism_res["two_stage_gate_and_ledger"]["trailer_blocked"]["published"]
        b_str = baseline_res["string_and_zero_div"]["string_9000_gt_18000"]
        m_int = mechanism_res["deterministic_qoq_python"]["int_9000_gt_18000"]
        j7_q3 = mechanism_res["dual_job_disambiguation"]["j7_s0_q3_minor"]
        j8_q3 = mechanism_res["dual_job_disambiguation"]["selected_q3_minor"]
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"配对 {b_cand} vs {m_cand}；"
                f"截断 {b_sum} vs 拉齐 {m_sum}；"
                f"尾部错误发布 {b_pub} vs {m_pub}；"
                f"比较 9000>18000: {b_str} vs {m_int}；"
                f"作业 Q3: J7={j7_q3} vs J8={j8_q3}"
            ),
            "cause": (
                "规范化 AST 替代按位置配对；pageToken 分页核对 totalRows 消除 3 MB 截断；"
                "两阶段门禁与只追加账本阻断尾部错误并保证幂等；"
                "整数分与 Decimal 纯函数消除字符串比较与除零；AMBIGUOUS 按最后无错 DONE 作业消歧"
            ),
        }

    def evidence_annotations(
        self,
        ctx: LabContext,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        return [
            ClaimAnnotation(
                claim_id="LAB09-C1",
                statement="sqlglot 规范化 AST 对账消除流内候选 sql_a 错绑，只追加观察节点与版本化关联边保持原始日志不可变。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch07 7.3",
                local_verification_anchor="mechanism.ast_reconciliation & two_stage_gate_and_ledger",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB09-C2",
                statement="按 pageToken 分页拉齐直至 totalRows 且末页 pageToken 为空可消除 3 MB 截断导致的残缺总额。",
                support_type=EvidenceSupportType.G1,
                book_section="Ch07 7.2.2",
                local_verification_anchor="baseline.truncated_sum vs mechanism.paginated_completeness",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB09-C3",
                statement="HTTP 200 后的流尾部错误阻断发布；整数分与 Decimal 纯函数避免字典序比较与零基数除零。",
                support_type=EvidenceSupportType.G1,
                book_section="Ch07 7.4.2, 7.5",
                local_verification_anchor="mechanism.two_stage_gate_and_ledger & deterministic_qoq_python",
            ).to_dict(),
        ]


def main() -> int:
    return Lab09StreamingEvidenceCompleteness.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
