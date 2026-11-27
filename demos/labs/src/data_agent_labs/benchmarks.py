"""Pure-Python golden benchmarks computed directly from dataset v2 fixtures.

All numeric computations use Python ``int`` (integer minor cents) and ``Decimal``
without executing any SQL. Used as the independent oracle across LAB-01..LAB-16
and DEMO-01..DEMO-02.
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


_LABS_ROOT = Path(__file__).resolve().parents[2]
_FIXTURES_DIR = _LABS_ROOT / "fixtures"


def get_labs_root() -> Path:
    return _LABS_ROOT


def get_fixtures_dir() -> Path:
    return _FIXTURES_DIR


def canonical_sha256(obj: Any) -> str:
    """Compute deterministic SHA-256 over canonical JSON representation."""
    payload = dataclasses.asdict(obj) if dataclasses.is_dataclass(obj) else obj
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_json_fixture(filename: str, fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    target_dir = fixtures_dir or _FIXTURES_DIR
    with (target_dir / filename).open("r", encoding="utf-8") as f:
        return json.load(f)


def load_seed_json(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    return load_json_fixture("seed_orders_refunds.json", fixtures_dir)


def load_catalog_json(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    return load_json_fixture("catalog_context_releases.json", fixtures_dir)


def load_release_manifest(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    return load_json_fixture("release_manifest.json", fixtures_dir)


def load_telemetry_json(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    return load_json_fixture("observability_telemetry.json", fixtures_dir)


def load_mini_dataform_json(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    return load_json_fixture("mini_dataform_project.json", fixtures_dir)


def load_poison_samples_json(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    return load_json_fixture("security_poison_samples.json", fixtures_dir)


def load_stream_events_jsonl(fixtures_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    target_dir = fixtures_dir or _FIXTURES_DIR
    events: List[Dict[str, Any]] = []
    with (target_dir / "stream_events.jsonl").open("r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped:
                events.append(json.loads(stripped))
    return events


def _settled_refunds_by_line(refunds: List[Dict[str, Any]]) -> Dict[str, List[int]]:
    grouped: Dict[str, List[int]] = {}
    for rf in refunds:
        if rf.get("refund_status") == "settled":
            grouped.setdefault(rf["line_id"], []).append(int(rf["refund_minor"]))
    return grouped


def compute_period_metrics(
    orders: List[Dict[str, Any]],
    refunds: List[Dict[str, Any]],
    start_date: str,
    end_date: str,
    *,
    region: Optional[str] = None,
    product_id: Optional[str] = None,
    warehouse_id: Optional[str] = None,
    include_cancelled: bool = False,
    include_test_accounts: bool = False,
) -> Dict[str, Any]:
    """Compute exact period metrics for ``[start_date, end_date)`` using integer cents only."""
    refunds_grouped = _settled_refunds_by_line(refunds)

    matched: List[Dict[str, Any]] = []
    for row in orders:
        if not (start_date <= row["sale_date"] < end_date):
            continue
        if not include_cancelled and row.get("status") != "paid":
            continue
        if not include_test_accounts and row.get("is_test_account", False):
            continue
        if region is not None and row.get("region") != region:
            continue
        if product_id is not None and row.get("product_id") != product_id:
            continue
        if warehouse_id is not None and row.get("warehouse_id") != warehouse_id:
            continue
        matched.append(row)

    matched_row_count = len(matched)
    if matched_row_count == 0:
        return {
            "matched_row_count": 0,
            "gross_minor": None,
            "v1_discounted_minor": None,
            "v2_net_minor": None,
            "naive_join_net_minor": None,
            "bare_schema_naive_minor": None,
        }

    gross_minor = sum(int(r["gross_minor"]) for r in matched)
    v1_discounted_minor = sum(int(r["discounted_minor"]) for r in matched)
    v2_net_minor = sum(
        int(r["discounted_minor"]) - sum(refunds_grouped.get(r["line_id"], ()))
        for r in matched
    )

    naive_join_net_minor = 0
    bare_schema_naive_minor = 0
    for r in matched:
        r_list = refunds_grouped.get(r["line_id"], [])
        if not r_list:
            naive_join_net_minor += int(r["discounted_minor"])
            bare_schema_naive_minor += int(r["gross_minor"])
        else:
            for rf_amt in r_list:
                naive_join_net_minor += int(r["discounted_minor"]) - rf_amt
                bare_schema_naive_minor += int(r["gross_minor"]) - rf_amt

    return {
        "matched_row_count": matched_row_count,
        "gross_minor": gross_minor,
        "v1_discounted_minor": v1_discounted_minor,
        "v2_net_minor": v2_net_minor,
        "naive_join_net_minor": naive_join_net_minor,
        "bare_schema_naive_minor": bare_schema_naive_minor,
    }


def _format_pct(delta_minor: int, base_minor: int) -> str:
    if base_minor == 0:
        return "N/A_ZERO_BASE"
    pct = (Decimal(delta_minor) / Decimal(base_minor)) * Decimal("100")
    rounded = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}%"


def compute_qoq_breakdown(
    orders: List[Dict[str, Any]],
    refunds: List[Dict[str, Any]],
    *,
    base_start: str = "2026-04-01",
    split_date: str = "2026-07-01",
    curr_end: str = "2026-10-01",
) -> Dict[str, Any]:
    """Compute Q2 vs Q3 net sales and per-product contribution breakdown with zero-base guard."""
    refunds_grouped = _settled_refunds_by_line(refunds)
    paid_orders = [
        o for o in orders
        if o.get("status") == "paid"
        and not o.get("is_test_account", False)
        and base_start <= o["sale_date"] < curr_end
    ]
    q2_orders = [o for o in paid_orders if o["sale_date"] < split_date]
    q3_orders = [o for o in paid_orders if o["sale_date"] >= split_date]

    products = sorted({o["product_id"] for o in paid_orders})
    product_breakdown: Dict[str, Dict[str, Any]] = {}
    q2_total = 0
    q3_total = 0

    for pid in products:
        q2_val = sum(
            int(o["discounted_minor"]) - sum(refunds_grouped.get(o["line_id"], ()))
            for o in q2_orders
            if o["product_id"] == pid
        )
        q3_val = sum(
            int(o["discounted_minor"]) - sum(refunds_grouped.get(o["line_id"], ()))
            for o in q3_orders
            if o["product_id"] == pid
        )
        delta = q3_val - q2_val
        q2_total += q2_val
        q3_total += q3_val
        product_breakdown[pid] = {
            "q2_net_minor": q2_val,
            "q3_net_minor": q3_val,
            "delta_minor": delta,
            "qoq_pct": _format_pct(delta, q2_val),
        }

    total_delta = q3_total - q2_total
    return {
        "q2_net_minor": q2_total,
        "q3_net_minor": q3_total,
        "delta_minor": total_delta,
        "qoq_pct": _format_pct(total_delta, q2_total),
        "products": product_breakdown,
    }


def compute_ch03_fanout_benchmarks(seed_data: Dict[str, Any]) -> Dict[str, int]:
    """Compute Ch03 3.4.2 minimal 1:N fanout example (20000 naive vs 10000 pre-aggregated)."""
    sample = seed_data["ch03_minimal_fanout_sample"]
    lines = sample["sales_lines"]
    rfs = sample["refund_events"]

    refund_sum = sum(int(r["refund_minor"]) for r in rfs)
    correct_minor = sum(int(s["sales_amount_minor"]) for s in lines) - refund_sum

    naive_minor = 0
    for sl in lines:
        matched = [int(r["refund_minor"]) for r in rfs if r["line_id"] == sl["line_id"]]
        if not matched:
            naive_minor += int(sl["sales_amount_minor"])
        else:
            for rf_amt in matched:
                naive_minor += int(sl["sales_amount_minor"]) - rf_amt

    return {
        "correct_minor": correct_minor,
        "naive_minor": naive_minor,
    }


def compute_observability_benchmarks(telemetry_data: Dict[str, Any]) -> Dict[str, Any]:
    """Compute Ch13 SCRIPT parent-child deduplication and retry scan accumulation."""
    jobs = telemetry_data["information_schema_jobs"]
    naive_units = sum(int(j["usage_units"]) for j in jobs)
    dedup_a_units = sum(int(j["usage_units"]) for j in jobs if j["parent_job_id"] is None)
    dedup_b_units = sum(int(j["usage_units"]) for j in jobs if j["statement_type"] != "SCRIPT")

    naive_bytes = sum(int(j["sim_bytes_billed"]) for j in jobs)
    dedup_a_bytes = sum(int(j["sim_bytes_billed"]) for j in jobs if j["parent_job_id"] is None)
    dedup_b_bytes = sum(int(j["sim_bytes_billed"]) for j in jobs if j["statement_type"] != "SCRIPT")

    retry_gb_list = [int(x) for x in telemetry_data["retry_scan_cost_sample"]["retry_scan_gb"]]
    retry_total_gb = sum(retry_gb_list)
    retry_total_tb = (Decimal(retry_total_gb) / Decimal(1000)).quantize(Decimal("0.01"))

    conv_rows = telemetry_data["conversation_export_table"]
    distinct_sessions = len({r["session_id"] for r in conv_rows})
    distinct_conversations = len({r["conversation_id"] for r in conv_rows})
    distinct_tasks = len({r["task_id"] for r in conv_rows})
    distinct_attempts = len({(r["task_id"], r["attempt_id"]) for r in conv_rows})

    return {
        "script_naive_units": naive_units,
        "script_dedup_a_units": dedup_a_units,
        "script_dedup_b_units": dedup_b_units,
        "script_naive_bytes": naive_bytes,
        "script_dedup_a_bytes": dedup_a_bytes,
        "script_dedup_b_bytes": dedup_b_bytes,
        "retry_scan_gb_series": retry_gb_list,
        "retry_scan_total_gb": retry_total_gb,
        "retry_scan_total_tb": retry_total_tb,
        "distinct_sessions": distinct_sessions,
        "distinct_conversations": distinct_conversations,
        "distinct_tasks": distinct_tasks,
        "distinct_attempts": distinct_attempts,
    }


def compute_all_benchmarks(fixtures_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Compute full golden oracle dictionary from dataset v2 fixtures using pure Python."""
    seed = load_seed_json(fixtures_dir)
    telemetry = load_telemetry_json(fixtures_dir)

    orders = seed["sales_orders"]
    r_s0 = seed["refund_events_s0"]
    r_s1 = seed["refund_events_s1"]

    q2_s1 = compute_period_metrics(orders, r_s1, "2026-04-01", "2026-07-01")
    q3_s0 = compute_period_metrics(orders, r_s0, "2026-07-01", "2026-10-01")
    q3_s1 = compute_period_metrics(orders, r_s1, "2026-07-01", "2026-10-01")
    q3_s1_bare = compute_period_metrics(
        orders, r_s1, "2026-07-01", "2026-10-01", include_cancelled=True
    )
    q3_s1_inclusive_bug = compute_period_metrics(orders, r_s1, "2026-07-01", "2026-09-30")
    q3_s1_empty = compute_period_metrics(orders, r_s1, "2026-11-01", "2026-12-01")
    q3_s1_prod_b = compute_period_metrics(
        orders, r_s1, "2026-07-01", "2026-10-01", product_id="B"
    )
    q3_s1_east = compute_period_metrics(
        orders, r_s1, "2026-07-01", "2026-10-01", region="EAST"
    )

    qoq_s1 = compute_qoq_breakdown(orders, r_s1)
    ch03 = compute_ch03_fanout_benchmarks(seed)
    obs = compute_observability_benchmarks(telemetry)

    # Late-data & metric-upgrade deltas (both 25000 -> 23000, delta = -2000)
    late_data_delta_minor = q3_s1["v2_net_minor"] - q3_s0["v2_net_minor"]
    metric_upgrade_delta_minor = q3_s1["v2_net_minor"] - q3_s1["v1_discounted_minor"]

    # MIXED_CAUSE (v1, S0) -> (v2, S1) dual-order decomposition (D-6)
    v1_s0_minor = q3_s0["v1_discounted_minor"]
    v2_s0_minor = q3_s0["v2_net_minor"]
    v1_s1_minor = q3_s1["v1_discounted_minor"]
    v2_s1_minor = q3_s1["v2_net_minor"]

    return {
        "q2_v2_net_s1_minor": q2_s1["v2_net_minor"],
        "q3_gross_minor": q3_s1["gross_minor"],
        "q3_v1_discounted_minor": q3_s1["v1_discounted_minor"],
        "q3_v2_net_s0_minor": q3_s0["v2_net_minor"],
        "q3_v2_net_s1_minor": q3_s1["v2_net_minor"],
        "q3_matched_row_count": q3_s1["matched_row_count"],
        "q3_naive_join_s1_minor": q3_s1["naive_join_net_minor"],
        "q3_bare_schema_naive_minor": q3_s1_bare["bare_schema_naive_minor"],
        "q3_inclusive_end_0930_minor": q3_s1_inclusive_bug["v2_net_minor"],
        "q3_empty_window": {
            "matched_row_count": q3_s1_empty["matched_row_count"],
            "value_minor": q3_s1_empty["v2_net_minor"],
        },
        "q3_product_b_s1_minor": q3_s1_prod_b["v2_net_minor"],
        "q3_east_rls_s1_minor": q3_s1_east["v2_net_minor"],
        "qoq_s1": qoq_s1,
        "ch03_minimal": ch03,
        "hr_payroll_row_count": len(seed["hr_payroll_sensitive"]),
        "late_data_revision": {
            "r1_s0_v2_minor": q3_s0["v2_net_minor"],
            "r2_s1_v2_minor": q3_s1["v2_net_minor"],
            "delta_minor": late_data_delta_minor,
        },
        "metric_upgrade_revision": {
            "m1_s1_v1_minor": q3_s1["v1_discounted_minor"],
            "m2_s1_v2_minor": q3_s1["v2_net_minor"],
            "delta_minor": metric_upgrade_delta_minor,
        },
        "mixed_cause_revision": {
            "v1_s0_minor": v1_s0_minor,
            "v2_s0_minor": v2_s0_minor,
            "v1_s1_minor": v1_s1_minor,
            "v2_s1_minor": v2_s1_minor,
            "total_delta_minor": v2_s1_minor - v1_s0_minor,
            "order_1_definition_first": {
                "definition_delta_minor": v2_s0_minor - v1_s0_minor,
                "snapshot_delta_minor": v2_s1_minor - v2_s0_minor,
            },
            "order_2_snapshot_first": {
                "snapshot_delta_minor": v1_s1_minor - v1_s0_minor,
                "definition_delta_minor": v2_s1_minor - v1_s1_minor,
            },
        },
        "observability": obs,
        "snapshot_s0_sha256": canonical_sha256({"orders": orders, "refunds": r_s0}),
        "snapshot_s1_sha256": canonical_sha256({"orders": orders, "refunds": r_s1}),
        "snapshot_s2_sha256": canonical_sha256(
            {"orders": orders, "refunds": seed["refund_events_s2"]}
        ),
    }
