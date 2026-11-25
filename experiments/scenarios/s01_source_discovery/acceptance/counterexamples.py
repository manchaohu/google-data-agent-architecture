"""最小反例：每个反例给出错误写法与正确写法，在三处独立复算（探查引擎、内存 SQLite、纯 Python 手算），
并与 truth_s01.json 中手写的期望值比对。"""

from __future__ import annotations

from typing import Any, Callable, Dict, List

from . import hand_calc as hc
from . import independent_sql as isq

def _view_q3() -> Dict[str, Any]:
    rows = [r for r in hc.table_rows(hc.load("src_a"), "hist_bu_net_sales_v") if r["period"] == "2026Q3"]
    return {"rows_after": len(rows), "measure_after": sum(r["net_sales_cents"] for r in rows)}


def _detail_q3() -> Dict[str, Any]:
    vals = {b: v for (b, p), v in hc.src_a_net_sales("ORDER_PERIOD").items() if p == "2026Q3"}
    return {"rows_after": len(vals), "measure_after": sum(vals.values())}


CASES: List[Dict[str, Any]] = [
    {
        "id": "CE-01", "source_id": "src_a", "title": "跨租户订单号重复：只按 order_id 连接订单行与订单头",
        "wrong_sql": "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l JOIN ord_header h ON h.order_id = l.order_id",
        "right_sql": "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l JOIN ord_header h "
                     "ON h.tenant_id = l.tenant_id AND h.order_id = l.order_id",
        "hand": lambda: (hc.join_stats(hc.load("src_a"), "ord_line", "ord_header", [["order_id", "order_id"]],
                                       measure="ord_line.line_amount_cents"),
                         hc.join_stats(hc.load("src_a"), "ord_line", "ord_header",
                                       [["tenant_id", "tenant_id"], ["order_id", "order_id"]],
                                       measure="ord_line.line_amount_cents")),
        "expect_wrong": [24, 322000], "expect_right": [15, 196000],
    },
    {
        "id": "CE-02", "source_id": "src_a", "title": "一单多退：订单行直接 LEFT JOIN 退款后对行金额求和",
        "wrong_sql": "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l LEFT JOIN refund r "
                     "ON r.tenant_id = l.tenant_id AND r.order_id = l.order_id AND r.line_no = l.line_no",
        "right_sql": "SELECT COUNT(*), SUM(l.line_amount_cents) FROM ord_line l LEFT JOIN "
                     "(SELECT tenant_id, order_id, line_no, SUM(amount) AS refund_amount FROM refund "
                     "GROUP BY tenant_id, order_id, line_no) r "
                     "ON r.tenant_id = l.tenant_id AND r.order_id = l.order_id AND r.line_no = l.line_no",
        "hand": lambda: (hc.join_stats(hc.load("src_a"), "ord_line", "refund",
                                       [["tenant_id", "tenant_id"], ["order_id", "order_id"], ["line_no", "line_no"]],
                                       "left", "ord_line.line_amount_cents"),
                         {"rows_after": 15, "measure_after": sum(r["line_amount_cents"] for r in
                                                                 hc.table_rows(hc.load("src_a"), "ord_line"))}),
        "expect_wrong": [19, 276000], "expect_right": [15, 196000],
    },
    {
        "id": "CE-03", "source_id": "src_a", "title": "同名异义码值：status_cd 只按 code 连接共用码表",
        "wrong_sql": "SELECT COUNT(*) FROM ord_header h JOIN status_code s ON s.code = h.status_cd",
        "right_sql": "SELECT COUNT(*) FROM ord_header h JOIN status_code s ON s.code = h.status_cd AND s.code_type = 'ORDER'",
        "hand": lambda: (hc.join_stats(hc.load("src_a"), "ord_header", "status_code", [["status_cd", "code"]]),
                         hc.join_stats(hc.load("src_a"), "ord_header", "status_code",
                                       [["status_cd", "code"], ["'ORDER'", "code_type"]])),
        "expect_wrong": [22], "expect_right": [11],
    },
    {
        "id": "CE-04", "source_id": "src_a", "title": "历史视图过期：直接读取 hist_bu_net_sales_v 的 2026Q3",
        "wrong_sql": "SELECT COUNT(*), SUM(net_sales_cents) FROM hist_bu_net_sales_v WHERE period = '2026Q3'",
        "right_sql": "WITH l AS (SELECT h.bu_code, l.line_amount_cents - l.discount_cents AS amt FROM ord_line l "
                     "JOIN ord_header h ON h.tenant_id = l.tenant_id AND h.order_id = l.order_id "
                     "WHERE h.status_cd = '1' AND h.order_date >= '2026-07-01' AND h.order_date < '2026-10-01'), "
                     "r AS (SELECT h.bu_code, -r.amount AS amt FROM refund r JOIN ord_header h "
                     "ON h.tenant_id = r.tenant_id AND h.order_id = r.order_id WHERE h.status_cd = '1' AND r.status_cd = '2' "
                     "AND h.order_date >= '2026-07-01' AND h.order_date < '2026-10-01') "
                     "SELECT COUNT(DISTINCT bu_code), SUM(amt) FROM (SELECT * FROM l UNION ALL SELECT * FROM r) x",
        "hand": lambda: (_view_q3(), _detail_q3()),
        "expect_wrong": [1, 42000], "expect_right": [2, 98000],
        "note": "视图只有 RET 一行（42000），缺 ENT；按原订单期间、已结算退款口径，明细重算 RET 51000 + ENT 47000 = 98000。",
    },
    {
        "id": "CE-05", "source_id": "src_b", "title": "跨公司凭证号重复：只按 doc_no 连接凭证行与凭证头",
        "wrong_sql": "SELECT COUNT(*), SUM(i.amount) FROM sales_doc_item i JOIN sales_doc d ON d.doc_no = i.doc_no",
        "right_sql": "SELECT COUNT(*), SUM(i.amount) FROM sales_doc_item i JOIN sales_doc d "
                     "ON d.company = i.company AND d.doc_no = i.doc_no",
        "hand": lambda: (hc.join_stats(hc.load("src_b"), "sales_doc_item", "sales_doc", [["doc_no", "doc_no"]],
                                       measure="sales_doc_item.amount"),
                         hc.join_stats(hc.load("src_b"), "sales_doc_item", "sales_doc",
                                       [["company", "company"], ["doc_no", "doc_no"]], measure="sales_doc_item.amount")),
        "expect_wrong": [16, 350300], "expect_right": [10, 231650],
    },
]


def _hand_vec(st: Dict[str, Any], n: int) -> List[Any]:
    return [st["rows_after"], st.get("measure_after")][:n]


def run(query_engine: Callable[[str, str], List[Any]]) -> List[Dict[str, Any]]:
    """query_engine(source_id, sql) -> 第一行结果。"""
    out = []
    cons = {sid: isq.connect(sid) for sid in ("src_a", "src_b")}
    try:
        for c in CASES:
            n = len(c["expect_wrong"])
            hw, hr = c["hand"]()
            res = {
                "id": c["id"], "source_id": c["source_id"], "title": c["title"], "note": c.get("note", ""),
                "wrong_sql": c["wrong_sql"], "right_sql": c["right_sql"],
                "expected": {"wrong": c["expect_wrong"], "right": c["expect_right"]},
                "probe_engine": {"wrong": list(query_engine(c["source_id"], c["wrong_sql"])),
                                 "right": list(query_engine(c["source_id"], c["right_sql"]))},
                "independent_sqlite": {"wrong": list(cons[c["source_id"]].execute(c["wrong_sql"]).fetchone()),
                                       "right": list(cons[c["source_id"]].execute(c["right_sql"]).fetchone())},
                "hand_calc": {"wrong": _hand_vec(hw, n), "right": _hand_vec(hr, len(c["expect_right"]))},
            }
            res["reproduced"] = all(res[k]["wrong"] == c["expect_wrong"] and res[k]["right"] == c["expect_right"]
                                    for k in ("probe_engine", "independent_sqlite", "hand_calc"))
            out.append(res)
    finally:
        for con in cons.values():
            con.close()
    return out
