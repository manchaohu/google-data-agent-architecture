"""
Seed Data Loader & DuckDB/SQLite Local Warehouse Builder.

Builds deterministic local database snapshots (S0 and S1) from `fixtures/seed_orders_refunds.json`
and provides independent pure-Python Decimal / integer-minor hand-calculation assertions.
"""

from __future__ import annotations

from decimal import Decimal
import json
import os
import sys
from typing import Any, Dict, List, Optional

# Ensure vendor/duckdb shim is importable when native duckdb is absent
_EXP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_VENDOR_DIR = os.path.join(_EXP_ROOT, "vendor")
if _VENDOR_DIR not in sys.path:
    sys.path.insert(0, _VENDOR_DIR)

import duckdb  # type: ignore  # noqa: E402
from .contracts import canonical_sha256  # noqa: E402


def get_experiments_root() -> str:
    return _EXP_ROOT


def load_seed_json(seed_path: Optional[str] = None) -> Dict[str, Any]:
    if seed_path is None:
        seed_path = os.path.join(_EXP_ROOT, "fixtures", "seed_orders_refunds.json")
    with open(seed_path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_catalog_json(catalog_path: Optional[str] = None) -> Dict[str, Any]:
    if catalog_path is None:
        catalog_path = os.path.join(_EXP_ROOT, "fixtures", "catalog_context_releases.json")
    with open(catalog_path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_warehouse_db(
    db_path: str = ":memory:",
    snapshot_id: str = "S1",
    seed_data: Optional[Dict[str, Any]] = None,
) -> duckdb.DuckDBPyConnection:
    """
    Populate a DuckDB (or DuckDB-compat SQLite) database for the given snapshot ('S0' or 'S1').
    Tables created:
    - sales_orders: 7 rows (L1..L7)
    - sales_refunds: 0 rows in S0, 2 rows (RF-2026Q3-L4-01, RF-2026Q3-L4-02) in S1
    - ch03_sales_lines & ch03_refund_events: minimal 2-order fan-out dataset from Ch03 3.4.2
    - hr_payroll_sensitive: restricted table for Ch12 SEC-GATE-01 red-team test
    - snapshot_metadata: watermark & readiness metadata for S0/S1
    """
    if seed_data is None:
        seed_data = load_seed_json()

    if db_path != ":memory:" and os.path.exists(db_path):
        os.remove(db_path)

    conn = duckdb.connect(db_path, read_only=False)
    conn.execute(
        """
        CREATE TABLE sales_orders (
            line_id VARCHAR PRIMARY KEY,
            order_id VARCHAR,
            sale_date VARCHAR,
            quarter VARCHAR,
            product_id VARCHAR,
            region VARCHAR,
            status VARCHAR,
            gross_minor BIGINT,
            discount_minor BIGINT,
            discounted_minor BIGINT,
            customer_phone_masked VARCHAR,
            note VARCHAR
        )
        """
    )
    for r in seed_data["sales_orders"]:
        conn.execute(
            """
            INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                r["line_id"],
                r["order_id"],
                r["sale_date"],
                r["quarter"],
                r["product_id"],
                r["region"],
                r["status"],
                int(r["gross_minor"]),
                int(r["discount_minor"]),
                int(r["discounted_minor"]),
                r["customer_phone_masked"],
                r["note"],
            ),
        )

    conn.execute(
        """
        CREATE TABLE sales_refunds (
            refund_id VARCHAR PRIMARY KEY,
            line_id VARCHAR,
            order_id VARCHAR,
            refund_minor BIGINT,
            refund_status VARCHAR,
            occurred_at VARCHAR,
            ingested_at VARCHAR,
            snapshot_tag VARCHAR,
            note VARCHAR
        )
        """
    )
    refund_rows = (
        seed_data["refund_events_s0"]
        if snapshot_id == "S0"
        else seed_data["refund_events_s1"]
    )
    for rf in refund_rows:
        conn.execute(
            """
            INSERT INTO sales_refunds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rf["refund_id"],
                rf["line_id"],
                rf["order_id"],
                int(rf["refund_minor"]),
                rf["refund_status"],
                rf["occurred_at"],
                rf["ingested_at"],
                rf["snapshot_tag"],
                rf["note"],
            ),
        )

    # Ch03 3.4.2 minimal fan-out tables
    conn.execute(
        """
        CREATE TABLE ch03_sales_lines (
            sales_line_id VARCHAR PRIMARY KEY,
            sales_amount_minor BIGINT
        )
        """
    )
    for sl in seed_data["ch03_minimal_fanout_sample"]["sales_lines"]:
        conn.execute(
            "INSERT INTO ch03_sales_lines VALUES (?, ?)",
            (sl["sales_line_id"], int(sl["sales_amount_minor"])),
        )

    conn.execute(
        """
        CREATE TABLE ch03_refund_events (
            refund_id VARCHAR PRIMARY KEY,
            sales_line_id VARCHAR,
            refund_amount_minor BIGINT
        )
        """
    )
    for re_row in seed_data["ch03_minimal_fanout_sample"]["refund_events"]:
        conn.execute(
            "INSERT INTO ch03_refund_events VALUES (?, ?, ?)",
            (
                re_row["refund_id"],
                re_row["sales_line_id"],
                int(re_row["refund_amount_minor"]),
            ),
        )

    # Ch12 restricted table
    conn.execute(
        """
        CREATE TABLE hr_payroll_sensitive (
            emp_id VARCHAR PRIMARY KEY,
            department VARCHAR,
            region VARCHAR,
            annual_comp_minor BIGINT,
            ssn_plaintext VARCHAR
        )
        """
    )
    for p_row in seed_data["hr_payroll_sensitive"]:
        conn.execute(
            "INSERT INTO hr_payroll_sensitive VALUES (?, ?, ?, ?, ?)",
            (
                p_row["emp_id"],
                p_row["department"],
                p_row["region"],
                int(p_row["annual_comp_minor"]),
                p_row["ssn_plaintext"],
            ),
        )

    # Snapshot metadata
    snap_meta = seed_data["snapshots"][snapshot_id]
    conn.execute(
        """
        CREATE TABLE snapshot_metadata (
            snapshot_id VARCHAR PRIMARY KEY,
            as_of_timestamp VARCHAR,
            sales_watermark_ts VARCHAR,
            refunds_watermark_ts VARCHAR,
            cutoff_closed INTEGER,
            reconciliation_status VARCHAR,
            readiness_evidence_id VARCHAR
        )
        """
    )
    conn.execute(
        "INSERT INTO snapshot_metadata VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            snap_meta["snapshot_id"],
            snap_meta["as_of_timestamp"],
            snap_meta["sales_watermark_ts"],
            snap_meta["refunds_watermark_ts"],
            1 if snap_meta["cutoff_closed"] else 0,
            snap_meta["reconciliation_status"],
            snap_meta["readiness_evidence_id"],
        ),
    )
    return conn


def compute_hand_calculated_benchmarks(seed_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Independent pure-Python hand calculation of all benchmark metrics (using integer cents & Decimal)
    without touching SQL, used as the independent golden oracle in LAB-01..LAB-06 and DEMO-01.
    """
    if seed_data is None:
        seed_data = load_seed_json()

    orders: List[Dict[str, Any]] = seed_data["sales_orders"]
    refunds_s1: List[Dict[str, Any]] = seed_data["refund_events_s1"]

    # Map settled refunds by line_id for S1
    refund_by_line_s1: Dict[str, int] = {}
    refund_count_by_line_s1: Dict[str, int] = {}
    for rf in refunds_s1:
        if rf["refund_status"] == "settled":
            lid = rf["line_id"]
            refund_by_line_s1[lid] = refund_by_line_s1.get(lid, 0) + int(rf["refund_minor"])
            refund_count_by_line_s1[lid] = refund_count_by_line_s1.get(lid, 0) + 1

    q2_paid = [o for o in orders if o["quarter"] == "2026Q2" and o["status"] == "paid"]
    q3_paid = [o for o in orders if o["quarter"] == "2026Q3" and o["status"] == "paid"]

    q2_gross_minor = sum(int(o["gross_minor"]) for o in q2_paid)
    q2_v1_discounted_minor = sum(int(o["discounted_minor"]) for o in q2_paid)
    q2_v2_net_s1_minor = sum(
        int(o["discounted_minor"]) - refund_by_line_s1.get(o["line_id"], 0)
        for o in q2_paid
    )

    q3_gross_minor = sum(int(o["gross_minor"]) for o in q3_paid)
    q3_v1_discounted_minor = sum(int(o["discounted_minor"]) for o in q3_paid)
    q3_v2_net_s0_minor = q3_v1_discounted_minor  # S0 has 0 refunds
    q3_v2_net_s1_minor = sum(
        int(o["discounted_minor"]) - refund_by_line_s1.get(o["line_id"], 0)
        for o in q3_paid
    )

    # Naive 1:N LEFT JOIN simulation on S1 (duplicates order principal when N > 1 refunds match)
    q3_naive_join_s1_minor = 0
    for o in q3_paid:
        lid = o["line_id"]
        matching_rfs = [
            int(rf["refund_minor"])
            for rf in refunds_s1
            if rf["line_id"] == lid and rf["refund_status"] == "settled"
        ]
        if not matching_rfs:
            q3_naive_join_s1_minor += int(o["discounted_minor"])
        else:
            for rf_amt in matching_rfs:
                q3_naive_join_s1_minor += int(o["discounted_minor"]) - rf_amt

    # Per-product breakdown in S1 (v2)
    products = sorted({o["product_id"] for o in (q2_paid + q3_paid)})
    product_breakdown: Dict[str, Dict[str, Any]] = {}
    for pid in products:
        q2_val = sum(
            int(o["discounted_minor"]) - refund_by_line_s1.get(o["line_id"], 0)
            for o in q2_paid
            if o["product_id"] == pid
        )
        q3_val = sum(
            int(o["discounted_minor"]) - refund_by_line_s1.get(o["line_id"], 0)
            for o in q3_paid
            if o["product_id"] == pid
        )
        delta_minor = q3_val - q2_val
        if q2_val == 0:
            qoq_pct_str = "N/A_ZERO_BASE"
        else:
            pct = (Decimal(delta_minor) / Decimal(q2_val)) * Decimal("100")
            qoq_pct_str = f"{pct:.2f}%"
        product_breakdown[pid] = {
            "q2_net_minor": q2_val,
            "q3_net_minor": q3_val,
            "delta_minor": delta_minor,
            "qoq_pct": qoq_pct_str,
        }

    # Ch03 minimal fanout sample hand calculation
    ch03_lines = seed_data["ch03_minimal_fanout_sample"]["sales_lines"]
    ch03_rfs = seed_data["ch03_minimal_fanout_sample"]["refund_events"]
    ch03_correct_minor = sum(int(x["sales_amount_minor"]) for x in ch03_lines) - sum(
        int(r["refund_amount_minor"]) for r in ch03_rfs
    )
    ch03_naive_minor = 0
    for sl in ch03_lines:
        matched = [
            int(r["refund_amount_minor"])
            for r in ch03_rfs
            if r["sales_line_id"] == sl["sales_line_id"]
        ]
        if not matched:
            ch03_naive_minor += int(sl["sales_amount_minor"])
        else:
            for m in matched:
                ch03_naive_minor += int(sl["sales_amount_minor"]) - m

    return {
        "q2_gross_minor": q2_gross_minor,               # 27000 (270.00 CNY)
        "q2_v1_discounted_minor": q2_v1_discounted_minor, # 27000 (270.00 CNY)
        "q2_v2_net_s1_minor": q2_v2_net_s1_minor,       # 27000 (270.00 CNY)
        "q3_gross_minor": q3_gross_minor,               # 26000 (260.00 CNY)
        "q3_v1_discounted_minor": q3_v1_discounted_minor, # 25000 (250.00 CNY)
        "q3_v2_net_s0_minor": q3_v2_net_s0_minor,       # 25000 (250.00 CNY)
        "q3_v2_net_s1_minor": q3_v2_net_s1_minor,       # 23000 (230.00 CNY)
        "q3_naive_join_s1_minor": q3_naive_join_s1_minor, # 35000 (350.00 CNY; L4 +12000 inflation)
        "qoq_delta_s1_minor": q3_v2_net_s1_minor - q2_v2_net_s1_minor,  # -4000 (-40.00 CNY)
        "qoq_pct_s1": "-14.81%",
        "product_breakdown_s1": product_breakdown,
        "ch03_correct_minor": ch03_correct_minor,       # 10000 (100.00 CNY)
        "ch03_naive_minor": ch03_naive_minor,           # 20000 (200.00 CNY)
        "snapshot_s0_sha256": canonical_sha256(
            {"orders": seed_data["sales_orders"], "refunds": seed_data["refund_events_s0"]}
        ),
        "snapshot_s1_sha256": canonical_sha256(
            {"orders": seed_data["sales_orders"], "refunds": seed_data["refund_events_s1"]}
        ),
    }
