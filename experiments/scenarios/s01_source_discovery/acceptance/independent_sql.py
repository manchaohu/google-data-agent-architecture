"""验收者的独立 SQL：把 fixtures 装进内存 SQLite，用另行手写的 SQL 计算关键行数与金额。

这些 SQL 与探查策略的 SQL 分开编写，引擎也与探查用的原生 DuckDB 不同，用来交叉核对手算结果。
"""

from __future__ import annotations

import sqlite3
from typing import Dict

from . import hand_calc as hc


def connect(source_id: str) -> sqlite3.Connection:
    w = hc.load(source_id)
    con = sqlite3.connect(":memory:")
    for t, spec in w["tables"].items():
        cols = ", ".join(f'"{c}" {ty}' for c, ty in spec["columns"])
        con.execute(f'CREATE TABLE "{t}" ({cols})')
        con.executemany(f'INSERT INTO "{t}" VALUES ({", ".join("?" for _ in spec["columns"])})', spec["rows"])
    return con


def _q(con, sql):
    return con.execute(sql).fetchall()


QUARTER = "substr({c},1,4) || 'Q' || ((CAST(substr({c},6,2) AS INTEGER) + 2) / 3)"

SQL_A = {
    "rows_line_join_header_full_key":
        "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l JOIN ord_header h "
        "ON h.tenant_id = l.tenant_id AND h.order_id = l.order_id",
    "rows_line_join_header_order_id_only":
        "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l JOIN ord_header h ON h.order_id = l.order_id",
    "rows_line_left_join_refund_no_preagg":
        "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l LEFT JOIN refund r "
        "ON r.tenant_id = l.tenant_id AND r.order_id = l.order_id AND r.line_no = l.line_no",
    "rows_header_join_status_code_only":
        "SELECT COUNT(*) FROM ord_header h JOIN status_code s ON s.code = h.status_cd",
    "rows_header_join_status_code_typed":
        "SELECT COUNT(*) FROM ord_header h JOIN status_code s ON s.code = h.status_cd AND s.code_type = 'ORDER'",
    "net_by_bu_quarter_order_period_settled": f"""
        WITH lines AS (
          SELECT h.bu_code, {QUARTER.format(c='h.order_date')} AS q, l.line_amount_cents - l.discount_cents AS amt
          FROM ord_line l JOIN ord_header h ON h.tenant_id = l.tenant_id AND h.order_id = l.order_id
          WHERE h.status_cd = '1'),
        refunds AS (
          SELECT h.bu_code, {QUARTER.format(c='h.order_date')} AS q, -r.amount AS amt
          FROM refund r JOIN ord_header h ON h.tenant_id = r.tenant_id AND h.order_id = r.order_id
          WHERE h.status_cd = '1' AND r.status_cd = '2')
        SELECT bu_code, q, SUM(amt) FROM (SELECT * FROM lines UNION ALL SELECT * FROM refunds)
        GROUP BY bu_code, q ORDER BY bu_code, q""",
    "net_by_bu_quarter_refund_period_settled": f"""
        WITH lines AS (
          SELECT h.bu_code, {QUARTER.format(c='h.order_date')} AS q, l.line_amount_cents - l.discount_cents AS amt
          FROM ord_line l JOIN ord_header h ON h.tenant_id = l.tenant_id AND h.order_id = l.order_id
          WHERE h.status_cd = '1'),
        refunds AS (
          SELECT h.bu_code, {QUARTER.format(c='r.refund_date')} AS q, -r.amount AS amt
          FROM refund r JOIN ord_header h ON h.tenant_id = r.tenant_id AND h.order_id = r.order_id
          WHERE h.status_cd = '1' AND r.status_cd = '2')
        SELECT bu_code, q, SUM(amt) FROM (SELECT * FROM lines UNION ALL SELECT * FROM refunds)
        GROUP BY bu_code, q ORDER BY bu_code, q""",
}

SQL_B = {
    "rows_item_join_doc_full_key":
        "SELECT COUNT(*), SUM(i.amount) FROM sales_doc_item i JOIN sales_doc d "
        "ON d.company = i.company AND d.doc_no = i.doc_no",
    "rows_item_join_doc_doc_no_only":
        "SELECT COUNT(*), SUM(i.amount) FROM sales_doc_item i JOIN sales_doc d ON d.doc_no = i.doc_no",
    "rows_item_left_join_memo_no_preagg":
        "SELECT COUNT(*), SUM(i.amount) FROM sales_doc_item i LEFT JOIN credit_memo m "
        "ON m.company = i.company AND m.ref_doc_no = i.doc_no AND m.ref_item_seq = i.item_seq",
    "rows_memo_join_item_without_company":
        "SELECT COUNT(*) FROM credit_memo m JOIN sales_doc_item i "
        "ON m.ref_doc_no = i.doc_no AND m.ref_item_seq = i.item_seq",
    "tax_inclusive_rows":
        "SELECT SUM(CASE WHEN tax_amount * 113 = amount * 13 THEN 1 ELSE 0 END), COUNT(*) FROM sales_doc_item",
    "gross_by_segment_quarter_doc_period": f"""
        WITH s AS (
          SELECT d.segment, {QUARTER.format(c='d.doc_dt')} AS q, i.amount AS amt
          FROM sales_doc_item i JOIN sales_doc d ON d.company = i.company AND d.doc_no = i.doc_no
          WHERE d.doc_state = 'A'
          UNION ALL
          SELECT d.segment, {QUARTER.format(c='d.doc_dt')} AS q, m.amount AS amt
          FROM credit_memo m JOIN sales_doc d ON d.company = m.company AND d.doc_no = m.ref_doc_no
          WHERE d.doc_state = 'A')
        SELECT segment, q, SUM(amt) FROM s GROUP BY segment, q ORDER BY segment, q""",
}


def run_all() -> Dict[str, Dict[str, list]]:
    out = {}
    for sid, queries in (("src_a", SQL_A), ("src_b", SQL_B)):
        con = connect(sid)
        try:
            out[sid] = {k: [list(r) for r in _q(con, q)] for k, q in queries.items()}
        finally:
            con.close()
    return out
