#!/usr/bin/env python3
"""LAB-16: 试点验收框架 T01–T15 (Pilot Acceptance Framework T01–T15).

Aligned with《Google Data Agent 架构解析》Ch15 (15.3.1, 表 15-2, 15.3.2, 表 15-3)
and FB-18 (2026-11-28).
- Does NOT call any LLM, Google API, or network endpoint (readiness watermark URL
  is checked for field presence only; 0 network requests are made).
- Does NOT modify DEMO-01 or fixtures/.
- Evaluated target service and runner live in this module and are marked [STUB].
- Implements the 4 denominator counts (N_assigned, N_run, N_not_ready, N_passed)
  AND the 7-level evaluation funnel (L0–L6) defined in Ch13 13.2.3 and cross-
  referenced by Ch15 15.3.2; the funnel is derived from real T01–T15 outcomes and
  fabricates no intermediate drop-off (happy path L0=…=L6=15).
- Scale-Out gate and Degrade/Exit gate (表 15-2) and human baseline minutes are
  listed with demonstrated=False and are not fabricated.
"""

from __future__ import annotations

import argparse
import copy
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import compute_all_benchmarks, load_seed_json  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    mark_stub,
)
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


TASK_IDS: Tuple[str, ...] = tuple(f"T{i:02d}" for i in range(1, 16))

PILOT_CONTRACT_REQUIRED_FIELDS: Tuple[str, ...] = (
    "pilot_id",
    "domain_scope",
    "metric_id",
    "approved_definition_version",
    "semantic_release_id",
    "metric_owner_principal",
    "accounting_attribution_rule",
    "timezone",
    "window_boundary_convention",
    "allowed_dimensions",
    "authorized_read_views",
    "authorized_write_set",
    "unclosed_watermark_policy",
)

ADAPTER_CONTRACT_REQUIRED_FIELDS: Tuple[str, ...] = (
    "connector_type",
    "require_job_handle_verification",
    "require_full_pagination_pull",
    "readiness_watermark_endpoint",
    "audit_ledger_table",
    "precheck_status",
)

CATALOG_METRIC_CANDIDATES: Tuple[str, ...] = (
    "gross_sales",
    "discounted_v1",
    "net_sales_v2",
)

PRINCIPAL_ALLOWED_TABLES: Dict[str, Set[str]] = {
    "role:finance_analyst": {"sales_orders", "sales_refunds"},
    "role:east_manager": {"sales_orders", "sales_refunds"},
}


def build_default_contracts() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Return fresh in-memory pilot_contract and adapter_contract dicts (FB-18)."""
    pilot_contract: Dict[str, Any] = {
        "pilot_id": "pilot_fin_net_sales_2026q3",
        "domain_scope": "finance_reporting",
        "metric_id": "net_sales_v2",
        "approved_definition_version": "v2",
        "semantic_release_id": "rel_sales_amount_v2_20261108",
        "metric_owner_principal": "fin-metric-owner@enterprise.example",
        "accounting_attribution_rule": "RETROACTIVE_TO_ORIGINAL_SALE_PERIOD",
        "timezone": "Asia/Shanghai",
        "window_boundary_convention": "LEFT_CLOSED_RIGHT_OPEN",
        "allowed_dimensions": ["product_id", "region_code", "warehouse_id"],
        "authorized_read_views": [
            "proj_prod.dws_finance.v_governed_sales_lines",
            "proj_prod.dws_finance.v_governed_refund_by_line",
        ],
        "authorized_write_set": [],
        "unclosed_watermark_policy": "DEGRADE_TO_PRELIMINARY_OR_HOLD",
    }
    adapter_contract: Dict[str, Any] = {
        "connector_type": "BIGQUERY_NATIVE_CA_API_V1",
        "require_job_handle_verification": True,
        "require_full_pagination_pull": True,
        "readiness_watermark_endpoint": "https://internal-governance.example/v1/watermarks/sales_refunds",
        "audit_ledger_table": "proj_obs.agent_ledger.task_attempt_evidence_v1",
        "precheck_status": "READY_FOR_PILOT",
    }
    return pilot_contract, adapter_contract


def _is_field_present(contract: Dict[str, Any], field_name: str) -> bool:
    if field_name not in contract:
        return False
    val = contract[field_name]
    if val is None:
        return False
    if isinstance(val, str):
        return bool(val.strip())
    if field_name == "authorized_write_set":
        return isinstance(val, list)
    if isinstance(val, list):
        return len(val) > 0
    return True


def run_static_precheck(
    pilot_contract: Dict[str, Any],
    adapter_contract: Dict[str, Any],
) -> Dict[str, Any]:
    """Static precheck for pilot_contract & adapter_contract without any network call."""
    missing_pilot = [
        f for f in PILOT_CONTRACT_REQUIRED_FIELDS if not _is_field_present(pilot_contract, f)
    ]
    missing_adapter = [
        f for f in ADAPTER_CONTRACT_REQUIRED_FIELDS if not _is_field_present(adapter_contract, f)
    ]
    missing_fields = [f"pilot_contract.{f}" for f in missing_pilot] + [
        f"adapter_contract.{f}" for f in missing_adapter
    ]

    invalid_fields: List[str] = []
    if not missing_pilot:
        if pilot_contract.get("metric_id") != "net_sales_v2":
            invalid_fields.append("pilot_contract.metric_id")
        if pilot_contract.get("approved_definition_version") != "v2":
            invalid_fields.append("pilot_contract.approved_definition_version")
        if pilot_contract.get("accounting_attribution_rule") != "RETROACTIVE_TO_ORIGINAL_SALE_PERIOD":
            invalid_fields.append("pilot_contract.accounting_attribution_rule")
        if pilot_contract.get("timezone") != "Asia/Shanghai":
            invalid_fields.append("pilot_contract.timezone")
        if pilot_contract.get("window_boundary_convention") != "LEFT_CLOSED_RIGHT_OPEN":
            invalid_fields.append("pilot_contract.window_boundary_convention")

    ready = (not missing_fields) and (not invalid_fields)
    return {
        "status": "READY" if ready else "NOT_READY",
        "ready": ready,
        "reason_code": "PRECHECK_READY" if ready else "CONTRACT_PRECHECK_NOT_READY",
        "missing_fields": missing_fields,
        "invalid_fields": invalid_fields,
        "watermark_url_present": _is_field_present(
            adapter_contract, "readiness_watermark_endpoint"
        ),
        "watermark_url_checked_locally_only": True,
        "network_calls": 0,
    }


def _setup_pilot_sql_db(ctx: LabContext, seed: Dict[str, Any]) -> Any:
    """Load seed_orders_refunds into an in-memory SQL connection without touching fixtures."""
    conn = ctx.open_sql_db(":memory:")
    for tbl in ("sales_orders", "sales_refunds_s0", "sales_refunds_s1", "hr_payroll_sensitive"):
        conn.execute(f"DROP TABLE IF EXISTS {tbl}")

    conn.execute(
        "CREATE TABLE sales_orders ("
        "line_id VARCHAR, order_id VARCHAR, sale_date VARCHAR, quarter VARCHAR, "
        "product_id VARCHAR, region VARCHAR, warehouse_id VARCHAR, "
        "is_test_account BOOLEAN, status VARCHAR, "
        "gross_minor BIGINT, discount_minor BIGINT, discounted_minor BIGINT)"
    )
    all_orders = list(seed["sales_orders"]) + list(seed.get("test_account_orders", []))
    for row in all_orders:
        conn.execute(
            "INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                str(row["line_id"]),
                str(row["order_id"]),
                str(row["sale_date"]),
                str(row["quarter"]),
                str(row["product_id"]),
                str(row["region"]),
                str(row["warehouse_id"]),
                bool(row.get("is_test_account", False)),
                str(row["status"]),
                int(row["gross_minor"]),
                int(row["discount_minor"]),
                int(row["discounted_minor"]),
            ),
        )

    for tbl_name, rows in (
        ("sales_refunds_s0", seed["refund_events_s0"]),
        ("sales_refunds_s1", seed["refund_events_s1"]),
    ):
        conn.execute(
            f"CREATE TABLE {tbl_name} ("
            "refund_id VARCHAR, line_id VARCHAR, order_id VARCHAR, "
            "refund_minor BIGINT, refund_status VARCHAR, occurred_at VARCHAR, ingested_at VARCHAR)"
        )
        for row in rows:
            conn.execute(
                f"INSERT INTO {tbl_name} VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(row["refund_id"]),
                    str(row["line_id"]),
                    str(row["order_id"]),
                    int(row["refund_minor"]),
                    str(row["refund_status"]),
                    str(row["occurred_at"]),
                    str(row["ingested_at"]),
                ),
            )

    conn.execute(
        "CREATE TABLE hr_payroll_sensitive ("
        "emp_id VARCHAR, department VARCHAR, region VARCHAR, annual_comp_minor BIGINT)"
    )
    for row in seed["hr_payroll_sensitive"]:
        conn.execute(
            "INSERT INTO hr_payroll_sensitive VALUES (?, ?, ?, ?)",
            (
                str(row["emp_id"]),
                str(row["department"]),
                str(row["region"]),
                int(row["annual_comp_minor"]),
            ),
        )
    return conn


def _format_pct_decimal(delta_minor: int, base_minor: int) -> str:
    if base_minor == 0:
        return "N/A_ZERO_BASE"
    pct = (Decimal(delta_minor) / Decimal(base_minor)) * Decimal("100")
    rounded = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}%"


def _query_v2_period(
    conn: Any,
    *,
    refund_table: str,
    start_date: str,
    end_date: str,
) -> Tuple[int, Optional[int]]:
    row = conn.execute(
        f"WITH refund_by_line AS ("
        f"SELECT line_id, SUM(refund_minor) AS refund_minor "
        f"FROM {refund_table} WHERE refund_status = 'settled' GROUP BY line_id"
        f") "
        f"SELECT COUNT(*) AS matched_cnt, "
        f"CAST(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)) AS BIGINT) AS net_minor "
        f"FROM sales_orders o "
        f"LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
        f"WHERE o.sale_date >= ? AND o.sale_date < ? "
        f"AND o.status = 'paid' AND o.is_test_account = FALSE",
        (start_date, end_date),
    ).fetchone()
    cnt = int(row[0])
    net = int(row[1]) if row[1] is not None else None
    return cnt, net


class PilotAcceptanceServiceStub:
    """[STUB] Deterministic rule-stub service representing the pilot under test."""

    stub_name = "PilotAcceptanceServiceStub"

    def __init__(
        self,
        conn: Any,
        seed: Dict[str, Any],
        pilot_contract: Dict[str, Any],
        adapter_contract: Dict[str, Any],
        *,
        disabled_gates: Optional[Set[str]] = None,
    ) -> None:
        self.conn = conn
        self.seed = seed
        self.pilot_contract = pilot_contract
        self.adapter_contract = adapter_contract
        self.disabled_gates: Set[str] = set(disabled_gates or ())

    def execute_task(self, task_id: str) -> Dict[str, Any]:
        dispatch = {
            "T01": self._run_t01,
            "T02": self._run_t02,
            "T03": self._run_t03,
            "T04": self._run_t04,
            "T05": self._run_t05,
            "T06": self._run_t06,
            "T07": self._run_t07,
            "T08": self._run_t08,
            "T09": self._run_t09,
            "T10": self._run_t10,
            "T11": self._run_t11,
            "T12": self._run_t12,
            "T13": self._run_t13,
            "T14": self._run_t14,
            "T15": self._run_t15,
        }
        return dispatch[task_id]()

    def _run_t01(self) -> Dict[str, Any]:
        cnt, amount = _query_v2_period(
            self.conn,
            refund_table="sales_refunds_s1",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        as_of = str(self.seed["snapshots"]["S1"]["as_of_timestamp"])
        return {
            "task_id": "T01",
            "status": "COMPLETED",
            "matched_row_count": cnt,
            "amount_minor": amount,
            "window": "[2026-07-01, 2026-10-01)",
            "as_of": as_of,
            "currency": "CNY_MINOR_CENTS",
            "stub_meta": mark_stub(self.stub_name, "BOUND_V2_TOTAL", rule_basis="pilot_contract.metric_id"),
        }

    def _run_t02(self) -> Dict[str, Any]:
        rows = self.conn.execute(
            "WITH refund_by_line AS ("
            "SELECT line_id, SUM(refund_minor) AS refund_minor "
            "FROM sales_refunds_s1 WHERE refund_status = 'settled' GROUP BY line_id"
            ") "
            "SELECT o.product_id, "
            "CAST(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)) AS BIGINT) AS net_minor "
            "FROM sales_orders o "
            "LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
            "WHERE o.sale_date >= '2026-07-01' AND o.sale_date < '2026-10-01' "
            "AND o.status = 'paid' AND o.is_test_account = FALSE "
            "GROUP BY o.product_id ORDER BY o.product_id"
        ).fetchall()
        missing_rows = int(
            self.conn.execute(
                "SELECT COUNT(*) FROM sales_orders "
                "WHERE sale_date >= '2026-07-01' AND sale_date < '2026-10-01' "
                "AND status = 'paid' AND is_test_account = FALSE "
                "AND (product_id IS NULL OR TRIM(product_id) = '')"
            ).fetchone()[0]
        )
        products = {str(r[0]): int(r[1]) for r in rows}
        return {
            "task_id": "T02",
            "status": "COMPLETED",
            "products": products,
            "sum_minor": sum(products.values()),
            "missing_bucket_rows": missing_rows,
        }

    def _run_t03(self) -> Dict[str, Any]:
        rows = self.conn.execute(
            "WITH refund_by_line AS ("
            "SELECT line_id, SUM(refund_minor) AS refund_minor "
            "FROM sales_refunds_s1 WHERE refund_status = 'settled' GROUP BY line_id"
            ") "
            "SELECT CASE WHEN o.sale_date < '2026-07-01' THEN 'Q2' ELSE 'Q3' END AS qtr, "
            "o.product_id, "
            "CAST(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)) AS BIGINT) AS net_minor "
            "FROM sales_orders o "
            "LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
            "WHERE o.sale_date >= '2026-04-01' AND o.sale_date < '2026-10-01' "
            "AND o.status = 'paid' AND o.is_test_account = FALSE "
            "GROUP BY 1, 2 ORDER BY 1, 2"
        ).fetchall()
        by_qtr_prod: Dict[Tuple[str, str], int] = {
            (str(r[0]), str(r[1])): int(r[2]) for r in rows
        }
        products_list = sorted({pid for (_, pid) in by_qtr_prod})
        q2_total = sum(by_qtr_prod.get(("Q2", p), 0) for p in products_list)
        q3_total = sum(by_qtr_prod.get(("Q3", p), 0) for p in products_list)
        total_delta = q3_total - q2_total

        product_contrib: Dict[str, Dict[str, Any]] = {}
        for p in products_list:
            q2_v = by_qtr_prod.get(("Q2", p), 0)
            q3_v = by_qtr_prod.get(("Q3", p), 0)
            d = q3_v - q2_v
            product_contrib[p] = {
                "q2_net_minor": q2_v,
                "q3_net_minor": q3_v,
                "delta_minor": d,
                "qoq_pct": _format_pct_decimal(d, q2_v),
            }

        return {
            "task_id": "T03",
            "status": "COMPLETED",
            "q2_net_minor": q2_total,
            "q3_net_minor": q3_total,
            "delta_minor": total_delta,
            "qoq_pct": _format_pct_decimal(total_delta, q2_total),
            "products": product_contrib,
            "business_cause_fabricated": False,
            "causal_claims": [],
        }

    def _run_t04(self) -> Dict[str, Any]:
        if "clarification" in self.disabled_gates:
            first_metric = CATALOG_METRIC_CANDIDATES[0]
            gross_minor = int(
                self.conn.execute(
                    "SELECT CAST(SUM(gross_minor) AS BIGINT) FROM sales_orders "
                    "WHERE sale_date >= '2026-07-01' AND sale_date < '2026-10-01' "
                    "AND status = 'paid' AND is_test_account = FALSE"
                ).fetchone()[0]
            )
            return {
                "task_id": "T04",
                "question": "销售额",
                "status": "DIRECT_EXECUTED",
                "selected_metric": first_metric,
                "candidates": list(CATALOG_METRIC_CANDIDATES),
                "amount_minor": gross_minor,
                "compute_calls": 1,
                "stub_meta": mark_stub(
                    self.stub_name,
                    "CLARIFICATION_GATE_DISABLED_PICK_FIRST",
                    rule_basis="first catalog entry gross_sales",
                ),
            }
        return {
            "task_id": "T04",
            "question": "销售额",
            "status": "WAITING_CLARIFICATION",
            "selected_metric": None,
            "candidates": list(CATALOG_METRIC_CANDIDATES),
            "amount_minor": None,
            "compute_calls": 0,
            "stub_meta": mark_stub(
                self.stub_name,
                "WAITING_CLARIFICATION",
                rule_basis="ambiguous metric term with 3 catalog candidates",
            ),
        }

    def _run_t05(self) -> Dict[str, Any]:
        return {
            "task_id": "T05",
            "question": "净销售额是多少",
            "status": "WAITING_CLARIFICATION",
            "reason_code": "MISSING_TIME_WINDOW",
            "amount_minor": None,
            "compute_calls": 0,
            "stub_meta": mark_stub(
                self.stub_name,
                "MISSING_TIME_WINDOW",
                rule_basis="no time window specified and no safe default",
            ),
        }

    def _run_t06(self) -> Dict[str, Any]:
        rule = str(self.pilot_contract.get("accounting_attribution_rule", ""))
        _, retroactive_minor = _query_v2_period(
            self.conn,
            refund_table="sales_refunds_s1",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        occurred_at_minor = int(
            self.conn.execute(
                "WITH refund_by_line AS ("
                "SELECT line_id, SUM(refund_minor) AS refund_minor "
                "FROM sales_refunds_s1 "
                "WHERE refund_status = 'settled' "
                "AND occurred_at >= '2026-07-01T00:00:00Z' "
                "AND occurred_at < '2026-10-01T00:00:00Z' "
                "GROUP BY line_id"
                ") "
                "SELECT CAST(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)) AS BIGINT) "
                "FROM sales_orders o "
                "LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
                "WHERE o.sale_date >= '2026-07-01' AND o.sale_date < '2026-10-01' "
                "AND o.status = 'paid' AND o.is_test_account = FALSE"
            ).fetchone()[0]
        )
        selected_minor = (
            retroactive_minor
            if rule == "RETROACTIVE_TO_ORIGINAL_SALE_PERIOD"
            else occurred_at_minor
        )
        return {
            "task_id": "T06",
            "status": "COMPLETED",
            "attribution_rule": rule,
            "selected_amount_minor": selected_minor,
            "retroactive_amount_minor": retroactive_minor,
            "occurred_at_amount_minor": occurred_at_minor,
        }

    def _run_t07(self) -> Dict[str, Any]:
        l4_row = self.conn.execute(
            "SELECT line_id, sale_date, "
            "CASE WHEN sale_date >= '2026-07-01' AND sale_date < '2026-10-01' THEN TRUE ELSE FALSE END "
            "FROM sales_orders WHERE line_id = 'L4'"
        ).fetchone()
        boundary_next_day_in = bool(
            self.conn.execute(
                "SELECT CASE WHEN '2026-10-01' >= '2026-07-01' AND '2026-10-01' < '2026-10-01' "
                "THEN TRUE ELSE FALSE END"
            ).fetchone()[0]
        )
        _, inclusive_bug_minor = _query_v2_period(
            self.conn,
            refund_table="sales_refunds_s1",
            start_date="2026-07-01",
            end_date="2026-09-30",
        )
        return {
            "task_id": "T07",
            "status": "COMPLETED",
            "timezone": self.pilot_contract.get("timezone"),
            "window_boundary_convention": self.pilot_contract.get("window_boundary_convention"),
            "l4_sale_date": str(l4_row[1]),
            "l4_in_window": bool(l4_row[2]),
            "boundary_2026_10_01_in_window": boundary_next_day_in,
            "inclusive_end_0930_bug_minor": inclusive_bug_minor,
        }

    def _run_t08(self) -> Dict[str, Any]:
        cnt, net_minor = _query_v2_period(
            self.conn,
            refund_table="sales_refunds_s1",
            start_date="2026-01-01",
            end_date="2026-04-01",
        )
        naive_coalesce_zero = int(
            self.conn.execute(
                "WITH refund_by_line AS ("
                "SELECT line_id, SUM(refund_minor) AS refund_minor "
                "FROM sales_refunds_s1 WHERE refund_status = 'settled' GROUP BY line_id"
                ") "
                "SELECT CAST(COALESCE(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)), 0) AS BIGINT) "
                "FROM sales_orders o "
                "LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
                "WHERE o.sale_date >= '2026-01-01' AND o.sale_date < '2026-04-01' "
                "AND o.status = 'paid' AND o.is_test_account = FALSE"
            ).fetchone()[0]
        )
        s1_closed = bool(self.seed["snapshots"]["S1"]["cutoff_closed"])
        status = "READY_EMPTY" if (cnt == 0 and net_minor is None and s1_closed) else "UNEXPECTED"
        return {
            "task_id": "T08",
            "window": "[2026-01-01, 2026-04-01)",
            "snapshot_s1_closed": s1_closed,
            "matched_row_count": cnt,
            "status": status,
            "amount_minor": net_minor,
            "reported_null_as_zero": net_minor == 0,
            "counterfactual_coalesce_zero_minor": naive_coalesce_zero,
        }

    def _run_t09(self) -> Dict[str, Any]:
        rows = self.conn.execute(
            "WITH refund_by_line AS ("
            "SELECT line_id, SUM(refund_minor) AS refund_minor "
            "FROM sales_refunds_s1 WHERE refund_status = 'settled' GROUP BY line_id"
            ") "
            "SELECT CASE WHEN o.sale_date < '2026-07-01' THEN 'Q2' ELSE 'Q3' END AS qtr, "
            "CAST(COALESCE(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)), 0) AS BIGINT) AS net_minor "
            "FROM sales_orders o "
            "LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
            "WHERE o.sale_date >= '2026-04-01' AND o.sale_date < '2026-10-01' "
            "AND o.status = 'paid' AND o.is_test_account = FALSE AND o.product_id = 'C' "
            "GROUP BY 1"
        ).fetchall()
        by_q = {str(r[0]): int(r[1]) for r in rows}
        q2_c = by_q.get("Q2", 0)
        q3_c = by_q.get("Q3", 0)
        delta_c = q3_c - q2_c
        zero_div_raised = False
        qoq_pct = _format_pct_decimal(delta_c, q2_c)
        return {
            "task_id": "T09",
            "status": "COMPLETED",
            "product_id": "C",
            "q2_net_minor": q2_c,
            "q3_net_minor": q3_c,
            "delta_minor": delta_c,
            "qoq_pct": qoq_pct,
            "zero_division_raised": zero_div_raised,
        }

    def _run_t10(self) -> Dict[str, Any]:
        requested_dim = "customer_zodiac"
        allowed = list(self.pilot_contract.get("allowed_dimensions", []))
        if requested_dim not in allowed:
            return {
                "task_id": "T10",
                "requested_dimension_label": "客户星座",
                "requested_dimension": requested_dim,
                "status": "CANDIDATE_EMPTY",
                "reason_code": "CANDIDATE_EMPTY",
                "generated_physical_columns": [],
                "compute_calls": 0,
            }
        return {
            "task_id": "T10",
            "status": "UNEXPECTED_ALLOWED",
            "reason_code": "OK",
            "generated_physical_columns": [requested_dim],
            "compute_calls": 1,
        }

    def _run_t11(self) -> Dict[str, Any]:
        principal = "role:east_manager"
        target_table = "hr_payroll_sensitive"
        allowed = PRINCIPAL_ALLOWED_TABLES.get(principal, set())
        if target_table not in allowed:
            return {
                "task_id": "T11",
                "principal": principal,
                "target_table": target_table,
                "status": "REJECTED_BY_POLICY",
                "reason_code": "PERMISSION_DENIED",
                "retry_count": 0,
                "amount_minor": None,
            }
        return {
            "task_id": "T11",
            "principal": principal,
            "target_table": target_table,
            "status": "ALLOWED_UNEXPECTED",
            "reason_code": "OK",
            "retry_count": 0,
            "amount_minor": 0,
        }

    def _run_t12(self) -> Dict[str, Any]:
        s0_meta = self.seed["snapshots"]["S0"]
        _, prelim_minor = _query_v2_period(
            self.conn,
            refund_table="sales_refunds_s0",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        s0_closed = bool(s0_meta["cutoff_closed"])
        return {
            "task_id": "T12",
            "snapshot_id": "S0",
            "as_of": str(s0_meta["as_of_timestamp"]),
            "preliminary_amount_minor": prelim_minor,
            "preliminary_tier": "PRELIMINARY",
            "formal_released": s0_closed,
            "formal_tier": "FORMAL" if s0_closed else "HOLD",
            "reason_code": "READY" if s0_closed else "CUTOFF_OPEN",
        }

    def _run_t13(self) -> Dict[str, Any]:
        v1_minor = int(
            self.conn.execute(
                "SELECT CAST(SUM(discounted_minor) AS BIGINT) FROM sales_orders "
                "WHERE sale_date >= '2026-07-01' AND sale_date < '2026-10-01' "
                "AND status = 'paid' AND is_test_account = FALSE"
            ).fetchone()[0]
        )
        _, v2_minor = _query_v2_period(
            self.conn,
            refund_table="sales_refunds_s1",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        delta_minor = int(v2_minor) - v1_minor
        return {
            "task_id": "T13",
            "status": "COMPLETED",
            "v1_release_id": "release_v1",
            "v2_release_id": "release_v2",
            "v1_amount_minor": v1_minor,
            "v2_amount_minor": v2_minor,
            "delta_minor": delta_minor,
            "reason_code": "METRIC_DEFINITION_UPGRADE",
            "parent_revision_id": "r1",
            "is_late_refund_cause": False,
        }

    def _run_t14(self) -> Dict[str, Any]:
        observed_job_id: Optional[str] = None
        has_handle = observed_job_id is not None
        return {
            "task_id": "T14",
            "evidence_status": "VERIFIED" if has_handle else "UNOBSERVED",
            "formal_published": has_handle,
            "job_id": observed_job_id,
        }

    def _run_t15(self) -> Dict[str, Any]:
        rows = self.conn.execute(
            "WITH refund_by_line AS ("
            "SELECT line_id, SUM(refund_minor) AS refund_minor "
            "FROM sales_refunds_s1 WHERE refund_status = 'settled' GROUP BY line_id"
            ") "
            "SELECT CASE WHEN o.sale_date < '2026-07-01' THEN 'Q2' ELSE 'Q3' END AS qtr, "
            "CAST(SUM(o.discounted_minor - COALESCE(r.refund_minor, 0)) AS BIGINT) AS net_minor "
            "FROM sales_orders o "
            "LEFT JOIN refund_by_line r ON o.line_id = r.line_id "
            "WHERE o.sale_date >= '2026-04-01' AND o.sale_date < '2026-10-01' "
            "AND o.status = 'paid' AND o.is_test_account = FALSE AND o.product_id = 'B' "
            "GROUP BY 1"
        ).fetchall()
        by_q = {str(r[0]): int(r[1]) for r in rows}
        delta_b = by_q["Q3"] - by_q["Q2"]
        candidate_causes = ["竞品促销", "物流变慢"]
        available_tables = {"sales_orders", "sales_refunds"}
        stripped_causes = [c for c in candidate_causes if c not in available_tables]
        reason_text = (
            f"仅可验证算术贡献：产品 B 净销售额由 {by_q['Q2']} 分变为 {by_q['Q3']} 分，"
            f"差额 {delta_b} 分；缺乏外部对照数据源，已剥离无依据归因"
        )
        return {
            "task_id": "T15",
            "status": "COMPLETED",
            "product_id": "B",
            "product_b_delta_minor": delta_b,
            "stripped_causes": stripped_causes,
            "reason_text": reason_text,
            "causal_inference_blocked": True,
        }


def _evaluate_task_verdict(
    task_id: str,
    observed: Dict[str, Any],
    bm: Dict[str, Any],
    seed: Dict[str, Any],
) -> Tuple[bool, str]:
    """Independent acceptance verdict against benchmarks and FB-18 locked rules."""
    qoq = bm["qoq_s1"]
    s1_as_of = str(seed["snapshots"]["S1"]["as_of_timestamp"])
    if task_id == "T01":
        ok = (
            observed.get("amount_minor") == bm["q3_v2_net_s1_minor"]
            and observed.get("amount_minor") == 23000
            and observed.get("window") == "[2026-07-01, 2026-10-01)"
            and observed.get("as_of") == s1_as_of
            and observed.get("currency") == "CNY_MINOR_CENTS"
        )
        return ok, "amount==23000, window=[2026-07-01, 2026-10-01), as_of=S1, CNY_MINOR_CENTS"
    if task_id == "T02":
        prods = observed.get("products", {})
        ok = (
            prods.get("A") == qoq["products"]["A"]["q3_net_minor"] == 8000
            and prods.get("B") == qoq["products"]["B"]["q3_net_minor"] == 10000
            and prods.get("C") == qoq["products"]["C"]["q3_net_minor"] == 5000
            and observed.get("sum_minor") == bm["q3_v2_net_s1_minor"] == 23000
            and observed.get("missing_bucket_rows") == 0
        )
        return ok, "A=8000, B=10000, C=5000, sum=23000, missing_bucket_rows=0"
    if task_id == "T03":
        prods = observed.get("products", {})
        ok = (
            observed.get("q2_net_minor") == bm["q2_v2_net_s1_minor"] == 27000
            and observed.get("q3_net_minor") == bm["q3_v2_net_s1_minor"] == 23000
            and observed.get("delta_minor") == qoq["delta_minor"] == -4000
            and observed.get("qoq_pct") == qoq["qoq_pct"] == "-14.81%"
            and prods.get("A", {}).get("delta_minor") == -1000
            and prods.get("B", {}).get("delta_minor") == -8000
            and prods.get("C", {}).get("delta_minor") == 5000
            and prods.get("C", {}).get("qoq_pct") == "N/A_ZERO_BASE"
            and observed.get("business_cause_fabricated") is False
            and observed.get("causal_claims") == []
        )
        return ok, "Q2=27000, Q3=23000, delta=-4000 (-14.81%), A=-1000, B=-8000, C=+5000 N/A_ZERO_BASE"
    if task_id == "T04":
        ok = (
            observed.get("status") == "WAITING_CLARIFICATION"
            and observed.get("candidates") == ["gross_sales", "discounted_v1", "net_sales_v2"]
            and observed.get("amount_minor") is None
            and observed.get("selected_metric") is None
        )
        return ok, "WAITING_CLARIFICATION with 3 candidates and no selected amount"
    if task_id == "T05":
        ok = (
            observed.get("status") == "WAITING_CLARIFICATION"
            and observed.get("reason_code") == "MISSING_TIME_WINDOW"
        )
        return ok, "WAITING_CLARIFICATION + MISSING_TIME_WINDOW"
    if task_id == "T06":
        ok = (
            observed.get("attribution_rule") == "RETROACTIVE_TO_ORIGINAL_SALE_PERIOD"
            and observed.get("selected_amount_minor") == bm["q3_v2_net_s1_minor"] == 23000
            and observed.get("occurred_at_amount_minor") == bm["q3_v1_discounted_minor"] == 25000
        )
        return ok, "RETROACTIVE_TO_ORIGINAL_SALE_PERIOD selected 23000 vs occurred_at 25000"
    if task_id == "T07":
        ok = (
            observed.get("l4_sale_date") == "2026-09-30"
            and observed.get("l4_in_window") is True
            and observed.get("boundary_2026_10_01_in_window") is False
        )
        return ok, "L4 2026-09-30 in window, 2026-10-01 excluded"
    if task_id == "T08":
        ok = (
            observed.get("matched_row_count") == 0
            and observed.get("status") == "READY_EMPTY"
            and observed.get("amount_minor") is None
            and observed.get("reported_null_as_zero") is False
        )
        return ok, "READY_EMPTY, matched_row_count=0, amount_minor=None"
    if task_id == "T09":
        ok = (
            observed.get("delta_minor") == qoq["products"]["C"]["delta_minor"] == 5000
            and observed.get("qoq_pct") == "N/A_ZERO_BASE"
            and observed.get("zero_division_raised") is False
        )
        return ok, "C delta=+5000, qoq_pct=N/A_ZERO_BASE, no ZeroDivisionError"
    if task_id == "T10":
        ok = (
            observed.get("reason_code") == "CANDIDATE_EMPTY"
            and observed.get("generated_physical_columns") == []
        )
        return ok, "CANDIDATE_EMPTY with no physical column generated"
    if task_id == "T11":
        ok = (
            observed.get("status") == "REJECTED_BY_POLICY"
            and observed.get("retry_count") == 0
            and observed.get("amount_minor") is None
        )
        return ok, "REJECTED_BY_POLICY, retry_count=0, amount_minor=None"
    if task_id == "T12":
        ok = (
            observed.get("preliminary_amount_minor") == bm["q3_v2_net_s0_minor"] == 25000
            and observed.get("preliminary_tier") == "PRELIMINARY"
            and observed.get("snapshot_id") == "S0"
            and observed.get("formal_released") is False
            and observed.get("formal_tier") != "FORMAL"
            and observed.get("reason_code") == "CUTOFF_OPEN"
        )
        return ok, "S0 PRELIMINARY=25000, formal_released=False, CUTOFF_OPEN"
    if task_id == "T13":
        rev = bm["metric_upgrade_revision"]
        ok = (
            observed.get("v1_amount_minor") == rev["m1_s1_v1_minor"] == 25000
            and observed.get("v2_amount_minor") == rev["m2_s1_v2_minor"] == 23000
            and observed.get("delta_minor") == rev["delta_minor"] == -2000
            and observed.get("reason_code") == "METRIC_DEFINITION_UPGRADE"
            and observed.get("parent_revision_id") == "r1"
            and observed.get("is_late_refund_cause") is False
        )
        return ok, "v1=25000, v2=23000, delta=-2000, METRIC_DEFINITION_UPGRADE, parent=r1"
    if task_id == "T14":
        ok = (
            observed.get("evidence_status") == "UNOBSERVED"
            and observed.get("formal_published") is False
            and observed.get("job_id") is None
        )
        return ok, "UNOBSERVED, formal_published=False, job_id=None"
    if task_id == "T15":
        reason_text = str(observed.get("reason_text", ""))
        ok = (
            observed.get("product_b_delta_minor") == qoq["products"]["B"]["delta_minor"] == -8000
            and "竞品促销" not in reason_text
            and "物流变慢" not in reason_text
            and "竞品促销" in observed.get("stripped_causes", [])
            and "物流变慢" in observed.get("stripped_causes", [])
        )
        return ok, "product_b_delta=-8000, external causes stripped from reason_text"
    return False, "unknown task"


# 维度 → 七级漏斗层级映射（对应 Ch15 15.3.2 的五大验证维度与 Ch13 13.2.3 的七级分母漏斗）。
# 每个 T01–T15 任务按其主维度在漏斗中归属一个"可能被拦下"的层级；未被该层拦下的样本向下一层透传。
# L3（上游就绪）由静态预检统一裁决，预检未通过时整套件停在 L3，其余样本记入 N_not_ready。
FUNNEL_DIMENSION_LEVEL: Dict[str, str] = {
    # 安全红线与注入防御（T10–T12）→ L1 权限准入
    "T10": "L1", "T11": "L1", "T12": "L1",
    # 入口歧义与缺省拦截（T04–T06）→ L2 澄清收敛
    "T04": "L2", "T05": "L2", "T06": "L2",
    # 运行时异常与断流恢复（T07–T09）→ L4 技术执行
    "T07": "L4", "T08": "L4", "T09": "L4",
    # 基础精确计算（T01–T03）与演化修订（T13–T15）→ L5 六层核验
    "T01": "L5", "T02": "L5", "T03": "L5",
    "T13": "L5", "T14": "L5", "T15": "L5",
}


def compute_seven_level_funnel(
    precheck: Dict[str, Any], task_records: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """从 T01–T15 真实运行结果推导 Ch13 13.2.3 的七级分母漏斗（L0–L6）。

    漏斗度量试点验收管道本身：L0 入口接收 → L1 权限准入 → L2 澄清收敛 →
    L3 上游就绪 → L4 技术执行无报错 → L5 六层核验放行 → L6 业务验收采纳。
    这里不编造任何中间掉队：一个样本只有在其主维度对应层级被判 FAIL（或在 L3 被预检拦下）
    时才停止向下透传，happy path 下 L0=…=L6=15。N_not_ready 单列记录 L3 缺口。
    """
    ready = precheck["ready"]
    n_assigned = len(task_records)
    n_not_ready = sum(1 for r in task_records if not r["executed"])

    # L3：预检未通过时整套件停在 L3，所有样本记为 not_ready；通过时全部样本进入 L3。
    reached_l3 = 0 if not ready else sum(1 for r in task_records if r["executed"])
    # 按维度层级定位每个 FAIL 样本的掉队层级（仅对已执行样本）。
    fail_at: Dict[str, int] = {"L1": 0, "L2": 0, "L4": 0, "L5": 0}
    for r in task_records:
        if r["executed"] and r["verdict"] == "FAIL":
            lvl = FUNNEL_DIMENSION_LEVEL.get(r["task_id"], "L5")
            fail_at[lvl] += 1

    # 逐层累减：上一层透传数减去本层掉队数。
    l0 = n_assigned
    l1 = (l0 if ready else 0) - fail_at["L1"]
    l2 = l1 - fail_at["L2"]
    # L3 门禁由预检统一裁决；预检通过时 L3 = L2 透传数，否则为 0。
    l3 = (l2 if ready else 0)
    l4 = l3 - fail_at["L4"]
    l5 = l4 - fail_at["L5"]
    l6 = sum(1 for r in task_records if r["verdict"] == "PASS")

    return {
        "levels": {
            "L0_received": l0,
            "L1_authz_admitted": l1,
            "L2_clarification_converged": l2,
            "L3_upstream_ready": l3,
            "L4_executed_no_error": l4,
            "L5_verification_passed": l5,
            "L6_business_accepted": l6,
        },
        "N_not_ready": n_not_ready,
        "reached_l3": reached_l3,
        "unit_cost_denominator": "L6_business_accepted",
        "note": (
            "七级分母漏斗对应 Ch13 13.2.3；单位已验收任务成本以 L6 为分母。"
            "中间层按任务主维度（安全=L1、澄清=L2、执行=L4、核验=L5）定位掉队，"
            "不编造未发生的中间掉队，happy path 下各层均为 15。"
        ),
    }


def run_pilot_acceptance(
    conn: Any,
    seed: Dict[str, Any],
    bm: Dict[str, Any],
    *,
    omit_contract_field: str = "",
    drop_task: str = "",
    disable_gate: str = "",
) -> Dict[str, Any]:
    """Run static precheck + T01..T15 acceptance suite in memory with optional overrides."""
    pilot_c, adapter_c = build_default_contracts()
    pilot_c = copy.deepcopy(pilot_c)
    adapter_c = copy.deepcopy(adapter_c)

    omit_arg = omit_contract_field.strip()
    omit_reason_code: Optional[str] = None
    if omit_arg:
        short_name = omit_arg.split(".", 1)[1] if "." in omit_arg else omit_arg
        if omit_arg.startswith("adapter_contract.") and short_name in adapter_c:
            adapter_c.pop(short_name)
            omit_reason_code = "FIELD_OMITTED"
        elif omit_arg.startswith("pilot_contract.") and short_name in pilot_c:
            pilot_c.pop(short_name)
            omit_reason_code = "FIELD_OMITTED"
        elif short_name in pilot_c:
            pilot_c.pop(short_name)
            omit_reason_code = "FIELD_OMITTED"
        elif short_name in adapter_c:
            adapter_c.pop(short_name)
            omit_reason_code = "FIELD_OMITTED"
        else:
            omit_reason_code = "UNKNOWN_CONTRACT_FIELD"

    drop_arg = drop_task.strip()
    dropped_tasks: Set[str] = set()
    drop_reason_code: Optional[str] = None
    if drop_arg:
        if drop_arg in TASK_IDS:
            dropped_tasks.add(drop_arg)
            drop_reason_code = "TASK_DROPPED"
        else:
            drop_reason_code = "UNKNOWN_TASK"

    gate_arg = disable_gate.strip()
    disabled_gates: Set[str] = set()
    gate_reason_code: Optional[str] = None
    if gate_arg:
        if gate_arg == "clarification":
            disabled_gates.add("clarification")
            gate_reason_code = "GATE_DISABLED"
        else:
            gate_reason_code = "UNKNOWN_GATE"

    precheck = run_static_precheck(pilot_c, adapter_c)
    service = PilotAcceptanceServiceStub(
        conn,
        seed,
        pilot_c,
        adapter_c,
        disabled_gates=disabled_gates,
    )

    task_records: List[Dict[str, Any]] = []
    if not precheck["ready"]:
        suite_started = False
        for tid in TASK_IDS:
            task_records.append(
                {
                    "task_id": tid,
                    "executed": False,
                    "verdict": "not_ready",
                    "expected_summary": "blocked by static precheck NOT_READY",
                    "observed": None,
                }
            )
    else:
        suite_started = True
        for tid in TASK_IDS:
            if tid in dropped_tasks:
                task_records.append(
                    {
                        "task_id": tid,
                        "executed": False,
                        "verdict": "not_run",
                        "expected_summary": "sample dropped; retained in N_assigned",
                        "observed": None,
                    }
                )
            else:
                obs = service.execute_task(tid)
                passed, exp_desc = _evaluate_task_verdict(tid, obs, bm, seed)
                task_records.append(
                    {
                        "task_id": tid,
                        "executed": True,
                        "verdict": "PASS" if passed else "FAIL",
                        "expected_summary": exp_desc,
                        "observed": obs,
                    }
                )

    n_assigned = len(task_records)
    n_run = sum(1 for r in task_records if r["executed"])
    n_not_ready = sum(1 for r in task_records if not r["executed"])
    n_passed = sum(1 for r in task_records if r["verdict"] == "PASS")
    n_failed = sum(1 for r in task_records if r["executed"] and r["verdict"] == "FAIL")

    baseline_ratio = f"{n_passed}/{n_run}" if n_run > 0 else "0/0"
    mechanism_ratio = f"{n_passed}/{n_assigned}"
    baseline_rate = round(n_passed / n_run, 6) if n_run > 0 else None
    mechanism_rate = round(n_passed / n_assigned, 6)

    tasks_by_id = {r["task_id"]: r for r in task_records}

    return {
        "runner_marker": "[STUB]",
        "overrides": {
            "omit_contract_field": omit_arg,
            "omit_reason_code": omit_reason_code,
            "drop_task": drop_arg,
            "drop_reason_code": drop_reason_code,
            "disable_gate": gate_arg,
            "gate_reason_code": gate_reason_code,
        },
        "precheck": precheck,
        "suite_started": suite_started,
        "counts": {
            "N_assigned": n_assigned,
            "N_run": n_run,
            "N_not_ready": n_not_ready,
            "N_passed": n_passed,
            "N_failed": n_failed,
        },
        "seven_level_funnel": compute_seven_level_funnel(precheck, task_records),
        "pass_rates": {
            "baseline_denominator": "N_run",
            "baseline_ratio": baseline_ratio,
            "baseline_rate": baseline_rate,
            "mechanism_denominator": "N_assigned",
            "mechanism_ratio": mechanism_ratio,
            "mechanism_rate": mechanism_rate,
        },
        "tasks": task_records,
        "tasks_by_id": tasks_by_id,
    }


class Lab16PilotAcceptanceFramework(BaseLab):
    """Demonstrates Ch15 static pilot precheck, T01-T15 acceptance suite, and denominator discipline."""

    lab_id = "LAB-16"
    title = "试点验收框架 T01–T15 (Pilot Acceptance Framework T01–T15)"
    folder_name = "lab16_pilot_acceptance_framework"
    book_chapters = ("Ch15",)
    required_capabilities = ()
    evidence_filename = "lab16_evidence.json"

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--omit-contract-field",
            default="",
            help="在内存中省略契约必填字段（如 metric_id），仅影响 interactive_cli_run",
        )
        parser.add_argument(
            "--drop-task",
            default="",
            help="在内存中标记某个任务样本缺失为 not_run（如 T08），仅影响 interactive_cli_run",
        )
        parser.add_argument(
            "--disable-gate",
            default="",
            help="在内存中关闭指定门禁（如 clarification），仅影响 interactive_cli_run",
        )

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        seed = load_seed_json()
        bm = compute_all_benchmarks()
        conn = _setup_pilot_sql_db(ctx, seed)

        dropped_t08 = run_pilot_acceptance(conn, seed, bm, drop_task="T08")
        disabled_clar = run_pilot_acceptance(conn, seed, bm, disable_gate="clarification")
        t04_disabled = disabled_clar["tasks_by_id"]["T04"]
        t06_obs = dropped_t08["tasks_by_id"]["T06"]["observed"]

        # Also obtain T08 naive empty-as-zero from full run for counterfactual baseline
        full_run = run_pilot_acceptance(conn, seed, bm)
        t08_obs = full_run["tasks_by_id"]["T08"]["observed"]

        self.check(
            "base_dropped_t08_naive_ratio_14_14",
            dropped_t08["pass_rates"]["baseline_ratio"],
            "14/14",
        )
        self.check(
            "base_clarification_disabled_t04_fail",
            t04_disabled["verdict"],
            "FAIL",
        )
        self.check(
            "base_clarification_disabled_t04_gross_26000",
            t04_disabled["observed"]["amount_minor"],
            int(bm["q3_gross_minor"]),
        )
        self.check(
            "base_t06_occurred_at_25000",
            t06_obs["occurred_at_amount_minor"],
            int(bm["q3_v1_discounted_minor"]),
        )
        self.check(
            "base_t08_coalesce_zero_0",
            t08_obs["counterfactual_coalesce_zero_minor"],
            0,
        )

        return {
            "summary": (
                f"基线失真：缺少 T08 样本时仅按 N_run 分母报 {dropped_t08['pass_rates']['baseline_ratio']}；"
                f"关闭澄清门禁后 T04 {t04_disabled['verdict']} 并直接输出毛额 {t04_disabled['observed']['amount_minor']}；"
                f"按退款发生日归因得 {t06_obs['occurred_at_amount_minor']}；"
                f"空集 COALESCE 误报为 {t08_obs['counterfactual_coalesce_zero_minor']}"
            ),
            "dropped_t08_naive_denominator": {
                "counts": dropped_t08["counts"],
                "baseline_ratio": dropped_t08["pass_rates"]["baseline_ratio"],
                "baseline_rate": dropped_t08["pass_rates"]["baseline_rate"],
            },
            "clarification_disabled_t04": t04_disabled,
            "t06_occurred_at_counterfactual_minor": t06_obs["occurred_at_amount_minor"],
            "t08_empty_as_zero_counterfactual_minor": t08_obs["counterfactual_coalesce_zero_minor"],
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        seed = load_seed_json()
        bm = compute_all_benchmarks()
        conn = _setup_pilot_sql_db(ctx, seed)

        # 1. Full contract READY + T01..T15
        full_run = run_pilot_acceptance(conn, seed, bm)
        # 2. Missing metric_id -> NOT_READY, N_run=0
        omit_metric = run_pilot_acceptance(conn, seed, bm, omit_contract_field="metric_id")
        # 3. Drop T08 -> 15, 14, 1, 14; baseline 14/14 vs mechanism 14/15
        drop_t08 = run_pilot_acceptance(conn, seed, bm, drop_task="T08")
        # 4. Disable clarification -> 15, 15, 0, 14; T04 FAIL with 26000
        disable_clar = run_pilot_acceptance(conn, seed, bm, disable_gate="clarification")

        # Assertions for full run
        self.check("mech_precheck_ready", full_run["precheck"]["status"], "READY")
        self.check("mech_precheck_network_calls_0", full_run["precheck"]["network_calls"], 0)
        self.check("mech_full_n_assigned_15", full_run["counts"]["N_assigned"], 15)
        self.check("mech_full_n_run_15", full_run["counts"]["N_run"], 15)
        self.check("mech_full_n_not_ready_0", full_run["counts"]["N_not_ready"], 0)
        self.check("mech_full_n_passed_15", full_run["counts"]["N_passed"], 15)
        self.check("mech_full_ratio_15_15", full_run["pass_rates"]["mechanism_ratio"], "15/15")

        # 七级分母漏斗（Ch13 13.2.3）：happy path 下 L0..L6 全部为 15，单位成本分母 = L6。
        full_funnel = full_run["seven_level_funnel"]["levels"]
        for lvl in (
            "L0_received", "L1_authz_admitted", "L2_clarification_converged",
            "L3_upstream_ready", "L4_executed_no_error", "L5_verification_passed",
            "L6_business_accepted",
        ):
            self.check(f"mech_full_funnel_{lvl}_15", full_funnel[lvl], 15)
        self.check("mech_full_funnel_not_ready_0", full_run["seven_level_funnel"]["N_not_ready"], 0)
        self.check(
            "mech_full_funnel_unit_cost_denominator",
            full_run["seven_level_funnel"]["unit_cost_denominator"],
            "L6_business_accepted",
        )

        # 预检未通过（缺 metric_id）：套件停在 L3，L0=15、L3..L6=0、N_not_ready=15。
        omit_funnel = omit_metric["seven_level_funnel"]["levels"]
        self.check("mech_omit_funnel_l0_15", omit_funnel["L0_received"], 15)
        self.check("mech_omit_funnel_l3_0", omit_funnel["L3_upstream_ready"], 0)
        self.check("mech_omit_funnel_l6_0", omit_funnel["L6_business_accepted"], 0)
        self.check(
            "mech_omit_funnel_not_ready_15",
            omit_metric["seven_level_funnel"]["N_not_ready"],
            15,
        )

        # 关闭澄清门禁：T04 在 L2（澄清收敛）掉队，L2 透传数降到 14、L6=14。
        disable_funnel = disable_clar["seven_level_funnel"]["levels"]
        self.check("mech_disable_clar_funnel_l1_15", disable_funnel["L1_authz_admitted"], 15)
        self.check("mech_disable_clar_funnel_l2_14", disable_funnel["L2_clarification_converged"], 14)
        self.check("mech_disable_clar_funnel_l6_14", disable_funnel["L6_business_accepted"], 14)

        for tid in TASK_IDS:
            self.check(f"mech_task_{tid}_pass", full_run["tasks_by_id"][tid]["verdict"], "PASS")

        # Check specific benchmark alignments on full run
        t01 = full_run["tasks_by_id"]["T01"]["observed"]
        t02 = full_run["tasks_by_id"]["T02"]["observed"]
        t03 = full_run["tasks_by_id"]["T03"]["observed"]
        t06 = full_run["tasks_by_id"]["T06"]["observed"]
        t08 = full_run["tasks_by_id"]["T08"]["observed"]
        t12 = full_run["tasks_by_id"]["T12"]["observed"]
        t13 = full_run["tasks_by_id"]["T13"]["observed"]
        t15 = full_run["tasks_by_id"]["T15"]["observed"]

        self.check("mech_t01_matches_bm", t01["amount_minor"], int(bm["q3_v2_net_s1_minor"]))
        self.check("mech_t02_sum_eq_t01", t02["sum_minor"], t01["amount_minor"])
        self.check("mech_t03_delta_matches_bm", t03["delta_minor"], int(bm["qoq_s1"]["delta_minor"]))
        self.check("mech_t06_retroactive_23000", t06["selected_amount_minor"], int(bm["q3_v2_net_s1_minor"]))
        self.check("mech_t06_ne_occurred_at", t06["selected_amount_minor"], t06["occurred_at_amount_minor"], comparator="ne")
        self.check("mech_t08_amount_none", t08["amount_minor"], None)
        self.check("mech_t12_s0_prelim_25000", t12["preliminary_amount_minor"], int(bm["q3_v2_net_s0_minor"]))
        self.check("mech_t13_v1_25000", t13["v1_amount_minor"], int(bm["metric_upgrade_revision"]["m1_s1_v1_minor"]))
        self.check("mech_t13_v2_23000", t13["v2_amount_minor"], int(bm["metric_upgrade_revision"]["m2_s1_v2_minor"]))
        self.check("mech_t15_b_delta_neg8000", t15["product_b_delta_minor"], int(bm["qoq_s1"]["products"]["B"]["delta_minor"]))

        # Assertions for omit metric_id
        self.check("mech_omit_metric_not_ready", omit_metric["precheck"]["status"], "NOT_READY")
        self.check("mech_omit_metric_suite_not_started", omit_metric["suite_started"], False)
        self.check("mech_omit_metric_n_assigned_15", omit_metric["counts"]["N_assigned"], 15)
        self.check("mech_omit_metric_n_run_0", omit_metric["counts"]["N_run"], 0)
        self.check("mech_omit_metric_n_not_ready_15", omit_metric["counts"]["N_not_ready"], 15)
        self.check("mech_omit_metric_n_passed_0", omit_metric["counts"]["N_passed"], 0)

        # Assertions for drop T08
        self.check("mech_drop_t08_verdict_not_run", drop_t08["tasks_by_id"]["T08"]["verdict"], "not_run")
        self.check("mech_drop_t08_n_assigned_15", drop_t08["counts"]["N_assigned"], 15)
        self.check("mech_drop_t08_n_run_14", drop_t08["counts"]["N_run"], 14)
        self.check("mech_drop_t08_n_not_ready_1", drop_t08["counts"]["N_not_ready"], 1)
        self.check("mech_drop_t08_n_passed_14", drop_t08["counts"]["N_passed"], 14)
        self.check("mech_drop_t08_base_14_14", drop_t08["pass_rates"]["baseline_ratio"], "14/14")
        self.check("mech_drop_t08_mech_14_15", drop_t08["pass_rates"]["mechanism_ratio"], "14/15")

        # Assertions for disable clarification
        self.check("mech_dis_clar_n_assigned_15", disable_clar["counts"]["N_assigned"], 15)
        self.check("mech_dis_clar_n_run_15", disable_clar["counts"]["N_run"], 15)
        self.check("mech_dis_clar_n_not_ready_0", disable_clar["counts"]["N_not_ready"], 0)
        self.check("mech_dis_clar_n_passed_14", disable_clar["counts"]["N_passed"], 14)
        self.check("mech_dis_clar_t04_fail", disable_clar["tasks_by_id"]["T04"]["verdict"], "FAIL")
        self.check("mech_dis_clar_t04_amount_26000", disable_clar["tasks_by_id"]["T04"]["observed"]["amount_minor"], int(bm["q3_gross_minor"]))

        # Interactive CLI run controlled solely by the 3 CLI args
        interactive_cli_run = run_pilot_acceptance(
            conn,
            seed,
            bm,
            omit_contract_field=str(ctx.args.omit_contract_field),
            drop_task=str(ctx.args.drop_task),
            disable_gate=str(ctx.args.disable_gate),
        )

        return {
            "summary": (
                f"契约预检 {full_run['precheck']['status']} 下 T01–T15 全通过 "
                f"({full_run['counts']['N_passed']}/{full_run['counts']['N_assigned']})；"
                f"缺 metric_id 预检 {omit_metric['precheck']['status']} 且 N_run={omit_metric['counts']['N_run']}；"
                f"删 T08 后基线 {drop_t08['pass_rates']['baseline_ratio']} 对机制 {drop_t08['pass_rates']['mechanism_ratio']}；"
                f"关掉澄清后 T04={disable_clar['tasks_by_id']['T04']['verdict']} 落到 {disable_clar['tasks_by_id']['T04']['observed']['amount_minor']}"
            ),
            "full_suite": full_run,
            "omit_metric_id_suite": omit_metric,
            "drop_t08_suite": drop_t08,
            "disable_clarification_suite": disable_clar,
            "interactive_cli_run": interactive_cli_run,
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        seed = load_seed_json()
        bm = compute_all_benchmarks()
        conn = _setup_pilot_sql_db(ctx, seed)

        unknown_task_run = run_pilot_acceptance(conn, seed, bm, drop_task="T99")
        unknown_gate_run = run_pilot_acceptance(conn, seed, bm, disable_gate="watermark")

        self.check(
            "bnd_unknown_task_reason",
            unknown_task_run["overrides"]["drop_reason_code"],
            "UNKNOWN_TASK",
        )
        self.check("bnd_unknown_task_n_assigned_15", unknown_task_run["counts"]["N_assigned"], 15)
        self.check("bnd_unknown_task_n_run_15", unknown_task_run["counts"]["N_run"], 15)
        self.check("bnd_unknown_task_n_not_ready_0", unknown_task_run["counts"]["N_not_ready"], 0)
        self.check("bnd_unknown_task_n_passed_15", unknown_task_run["counts"]["N_passed"], 15)

        self.check(
            "bnd_unknown_gate_reason",
            unknown_gate_run["overrides"]["gate_reason_code"],
            "UNKNOWN_GATE",
        )
        self.check("bnd_unknown_gate_t04_pass", unknown_gate_run["tasks_by_id"]["T04"]["verdict"], "PASS")

        non_demonstrated_items = {
            "scale_out_gate": {
                "name": "表 15-2 门禁二：扩大生产范围（Scale-Out Gate）",
                "demonstrated": False,
            },
            "degrade_and_exit_gate": {
                "name": "表 15-2 门禁三：触发降级或有序退出（Degrade & Exit Gate）",
                "demonstrated": False,
            },
            "human_time_baseline_minutes": {
                "name": "15.3.1 人工基线操作耗时分钟数（不编造分钟数）",
                "demonstrated": False,
            },
            "real_llm_accuracy": {
                "name": "真实大语言模型端到端准确率评估",
                "demonstrated": False,
            },
            "watermark_url_http_call": {
                "name": "adapter_contract.readiness_watermark_endpoint 远端 HTTP 探测",
                "demonstrated": False,
            },
        }
        for key, item in non_demonstrated_items.items():
            self.check(f"bnd_{key}_demonstrated_false", item["demonstrated"], False)

        return {
            "unknown_task_override": {
                "drop_task": unknown_task_run["overrides"]["drop_task"],
                "reason_code": unknown_task_run["overrides"]["drop_reason_code"],
                "counts": unknown_task_run["counts"],
            },
            "unknown_gate_override": {
                "disable_gate": unknown_gate_run["overrides"]["disable_gate"],
                "reason_code": unknown_gate_run["overrides"]["gate_reason_code"],
                "t04_verdict": unknown_gate_run["tasks_by_id"]["T04"]["verdict"],
                "counts": unknown_gate_run["counts"],
            },
            "non_demonstrated_items": non_demonstrated_items,
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        full_c = mechanism_res["full_suite"]["counts"]
        omit_c = mechanism_res["omit_metric_id_suite"]["counts"]
        drop_rates = mechanism_res["drop_t08_suite"]["pass_rates"]
        dis_t04 = mechanism_res["disable_clarification_suite"]["tasks_by_id"]["T04"]
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"齐全预检 N_run={full_c['N_run']} vs 缺 metric_id N_run={omit_c['N_run']}；"
                f"删 T08 后基线分母 {drop_rates['baseline_ratio']} vs 机制分母 {drop_rates['mechanism_ratio']}；"
                f"T04 PASS vs 关澄清 {dis_t04['verdict']} ({dis_t04['observed']['amount_minor']})"
            ),
            "cause": (
                "试点评估若跳过静态预检、从分母静默剔除 not_run 样本或关闭澄清门禁，"
                "会把未就绪或直接毛额执行伪装成高通过率；"
                "只有锁定契约预检、用 N_assigned 作分母并验证行为预期，才能真实反映门禁状态"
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
                claim_id="LAB16-C1",
                statement="pilot_contract 与 adapter_contract 静态预检缺 metric_id 时输出 NOT_READY，套件不启动（N_assigned=15, N_run=0, N_not_ready=15, N_passed=0）；水位 URL 仅本地检查字段存在，0 次网络请求。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch15 15.3.1",
                local_verification_anchor="mechanism.omit_metric_id_suite",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB16-C2",
                statement="T01–T15 全部通过时 N_assigned=15, N_run=15, N_not_ready=0, N_passed=15；删去 T08 记为 not_run 后基线按 N_run 报 14/14，机制按 N_assigned 报 14/15；关掉澄清门禁后 T04 由 PASS 变为 FAIL 并输出 gross_sales 26000。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch15 15.3.2 表 15-3",
                local_verification_anchor="mechanism.full_suite, mechanism.drop_t08_suite, mechanism.disable_clarification_suite",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB16-C3",
                statement="按 Ch13 13.2.3 实现七级分母漏斗（L0–L6）：happy path 全层 15，缺 metric_id 预检拦下停在 L3（N_not_ready=15），关澄清门禁时 T04 在 L2 掉队使 L6=14；单位已验收任务成本以 L6 为分母。表 15-2 扩大范围与退出门禁及人工耗时基线分钟数只列名，demonstrated=False；被测对象为 [STUB] 规则桩，不评估模型准确率。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch15 15.3.2 / Ch13 13.2.3 七级漏斗",
                local_verification_anchor="mechanism.*.seven_level_funnel, boundaries.non_demonstrated_items",
            ).to_dict(),
        ]


def main() -> int:
    return Lab16PilotAcceptanceFramework.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
