"""验收者的独立手算：只读 fixtures JSON，用纯 Python 整数运算，不经过任何 SQL 引擎。

提供两类能力：
1. 通用核算：任意列组合是否唯一、任意等值连接的行数与金额（用于核对任何探查方声称的连接结果）。
2. 业务口径：两套数据源在各备选口径下的业务线 × 季度净销售额，以及历史视图按刷新时点的重算值。
"""

from __future__ import annotations

import itertools
import json
import os
from collections import defaultdict
from fractions import Fraction
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "..", "fixtures")


def load(source_id: str, path: Optional[str] = None) -> dict:
    """读取数据源 fixtures。path 为空时读内置 fixtures，否则读验收方提供的外部文件。"""
    with open(path or os.path.join(FIXTURES, f"{source_id}_world.json"), encoding="utf-8") as f:
        return json.load(f)


def table_rows(world: dict, table: str) -> List[Dict]:
    spec = world["tables"][table]
    names = [c for c, _ in spec["columns"]]
    return [dict(zip(names, r)) for r in spec["rows"]]


def quarter(date_text: str) -> str:
    y, m = int(date_text[:4]), int(date_text[5:7])
    return f"{y}Q{(m - 1) // 3 + 1}"


# ---------------------------------------------------------------- 通用核算

def is_unique(world: dict, table: str, columns: Sequence[str]) -> bool:
    rows = table_rows(world, table)
    keys = [tuple(r[c] for c in columns) for r in rows]
    return len(set(keys)) == len(keys) and all(None not in k for k in keys)


def duplicate_stats(world: dict, table: str, columns: Sequence[str]) -> Dict[str, int]:
    rows = table_rows(world, table)
    keys = [tuple(r[c] for c in columns) for r in rows]
    return {"row_count": len(keys), "distinct_count": len(set(keys)),
            "duplicated_rows": len(keys) - len(set(keys))}


def _resolve_measure(measure: Optional[str], left: str, right: str) -> Tuple[Optional[str], Optional[str]]:
    if not measure:
        return None, None
    if "." in measure:
        t, c = measure.split(".", 1)
        return t, c
    return left, measure


def _is_literal(col: str) -> bool:
    return isinstance(col, str) and len(col) >= 2 and col[0] == col[-1] == "'"


def _side_value(row: Dict, col: str):
    """连接条件一侧可以是列名，也可以是 'ORDER' 这样的字面量（用于带类型的码表连接）。"""
    return col[1:-1] if _is_literal(col) else row[col]


def join_stats(world: dict, left: str, right: str, on: Sequence[Sequence[str]], join_type: str = "inner",
               measure: Optional[str] = None) -> Dict[str, int]:
    """任意等值连接的行数与金额。measure 形如 'table.column'，取自左表或右表。"""
    lrows, rrows = table_rows(world, left), table_rows(world, right)
    index = defaultdict(list)
    for r in rrows:
        index[tuple(_side_value(r, rc) for _, rc in on)].append(r)
    mt, mc = _resolve_measure(measure, left, right)
    rows_after = 0
    measure_before = 0
    measure_after = 0
    unmatched_left = 0
    max_matches = 0
    for l in lrows:
        matches = index.get(tuple(_side_value(l, lc) for lc, _ in on), [])
        max_matches = max(max_matches, len(matches))
        if mt == left:
            measure_before += l[mc] or 0
        if not matches:
            unmatched_left += 1
            if join_type == "left":
                rows_after += 1
                if mt == left:
                    measure_after += l[mc] or 0
            continue
        rows_after += len(matches)
        for m in matches:
            if mt == left:
                measure_after += l[mc] or 0
            elif mt == right:
                measure_after += m[mc] or 0
    if mt == right:
        measure_before = sum(r[mc] or 0 for r in rrows)
    return {"rows_left": len(lrows), "rows_right": len(rrows), "rows_after": rows_after,
            "unmatched_left": unmatched_left, "max_matches_per_left_row": max_matches,
            "measure_before": measure_before if mt else None, "measure_after": measure_after if mt else None}


def join_is_safe(world: dict, left: str, right: str, on: Sequence[Sequence[str]]) -> bool:
    """对左表金额求和不会重复计数 ⇔ 每个左表行最多匹配一个右表行。"""
    return join_stats(world, left, right, on)["max_matches_per_left_row"] <= 1


# ---------------------------------------------------------------- src_a 业务口径

A_ORDER_PAID = "1"          # status_code: ORDER/1 = paid
A_REFUND_SETTLED = "2"      # status_code: REFUND/2 = settled
A_REFUND_PENDING = "1"      # status_code: REFUND/1 = pending


def src_a_net_sales(refund_attribution: str = "ORDER_PERIOD", include_pending: bool = False,
                    as_of: Optional[str] = None) -> Dict[Tuple[str, str], int]:
    """返回 {(bu_code, quarter): net_cents}。as_of 用于重算历史视图（含当日之前的订单与退款）。"""
    w = load("src_a")
    hdr = {(h["tenant_id"], h["order_id"]): h for h in table_rows(w, "ord_header")}
    out: Dict[Tuple[str, str], int] = defaultdict(int)
    for ln in table_rows(w, "ord_line"):
        h = hdr[(ln["tenant_id"], ln["order_id"])]
        if h["status_cd"] != A_ORDER_PAID or (as_of and h["order_date"] >= as_of):
            continue
        out[(h["bu_code"], quarter(h["order_date"]))] += ln["line_amount_cents"] - ln["discount_cents"]
    statuses = {A_REFUND_SETTLED} | ({A_REFUND_PENDING} if include_pending else set())
    for rf in table_rows(w, "refund"):
        h = hdr[(rf["tenant_id"], rf["order_id"])]
        if h["status_cd"] != A_ORDER_PAID or rf["status_cd"] not in statuses:
            continue
        if as_of and (h["order_date"] >= as_of or rf["refund_date"] >= as_of):
            continue
        period = quarter(h["order_date"]) if refund_attribution == "ORDER_PERIOD" else quarter(rf["refund_date"])
        out[(h["bu_code"], period)] -= rf["amount"]
    return dict(out)


class _AllPeriods:
    def __contains__(self, item):
        return True


ALL_PERIODS = _AllPeriods()


def src_a_alternatives(periods: Iterable[str] = ("2026Q2", "2026Q3")) -> Dict[str, Dict[Tuple[str, str], int]]:
    alts = {}
    for attr, pend in itertools.product(("ORDER_PERIOD", "REFUND_PERIOD"), (False, True)):
        vals = src_a_net_sales(attr, pend)
        alts[f"A:{attr}:{'SETTLED_AND_PENDING' if pend else 'SETTLED'}"] = {k: v for k, v in vals.items() if k[1] in periods}
    return alts


# ---------------------------------------------------------------- src_b 业务口径

B_ACTIVE = "A"


def src_b_net_sales(sales_basis: str, memo_basis: str, attribution: str) -> Dict[Tuple[str, str], Fraction]:
    """sales_basis: TAX_INCLUSIVE|TAX_EXCLUSIVE；memo_basis: 贷项金额本身是 TAX_INCLUSIVE 还是 TAX_EXCLUSIVE；
    attribution: DOC_PERIOD|MEMO_PERIOD。金额用分数表示，避免提前舍入。"""
    w = load("src_b")
    docs = {(d["company"], d["doc_no"]): d for d in table_rows(w, "sales_doc")}
    out: Dict[Tuple[str, str], Fraction] = defaultdict(Fraction)
    for it in table_rows(w, "sales_doc_item"):
        d = docs[(it["company"], it["doc_no"])]
        if d["doc_state"] != B_ACTIVE:
            continue
        amt = it["amount"] if sales_basis == "TAX_INCLUSIVE" else it["amount"] - it["tax_amount"]
        out[(d["segment"], quarter(d["doc_dt"]))] += Fraction(amt)
    for m in table_rows(w, "credit_memo"):
        d = docs[(m["company"], m["ref_doc_no"])]
        if d["doc_state"] != B_ACTIVE:
            continue
        amt = Fraction(m["amount"])
        if sales_basis == "TAX_EXCLUSIVE" and memo_basis == "TAX_INCLUSIVE":
            amt = amt / Fraction(113, 100)
        elif sales_basis == "TAX_INCLUSIVE" and memo_basis == "TAX_EXCLUSIVE":
            amt = amt * Fraction(113, 100)
        period = quarter(d["doc_dt"]) if attribution == "DOC_PERIOD" else quarter(m["memo_dt"])
        out[(d["segment"], period)] += amt
    return dict(out)


def src_b_alternatives(periods: Iterable[str] = ("2026Q2", "2026Q3")) -> Dict[str, Dict[Tuple[str, str], Fraction]]:
    alts = {}
    for sb, mb, at in itertools.product(("TAX_INCLUSIVE", "TAX_EXCLUSIVE"), ("TAX_INCLUSIVE", "TAX_EXCLUSIVE"),
                                        ("DOC_PERIOD", "MEMO_PERIOD")):
        vals = src_b_net_sales(sb, mb, at)
        alts[f"B:{sb}:MEMO_{mb}:{at}"] = {k: v for k, v in vals.items() if k[1] in periods}
    return alts


def valid_metric_values(source_id: str) -> Dict[Tuple[str, str], List[Tuple[str, Fraction]]]:
    """{(business_line, period): [(alternative_id, value)]}"""
    # 不限定期间：退款按退款日期归属时，季度外（如 2026Q4）的负值也是合法结果
    alts = src_a_alternatives(ALL_PERIODS) if source_id == "src_a" else src_b_alternatives(ALL_PERIODS)
    out: Dict[Tuple[str, str], List[Tuple[str, Fraction]]] = defaultdict(list)
    for aid, vals in alts.items():
        for k, v in vals.items():
            out[k].append((aid, Fraction(v)))
    return dict(out)


def metric_value_matches(source_id: str, business_line: str, period: str, value: int,
                         tolerance_cents: int = 3) -> Optional[str]:
    """返回匹配上的备选口径 ID；分数金额（含税换算）允许按贷项笔数舍入的误差。"""
    for aid, v in valid_metric_values(source_id).get((business_line, period), []):
        tol = tolerance_cents if v.denominator != 1 else 0
        if abs(Fraction(value) - v) <= tol:
            return aid
    return None


# ---------------------------------------------------------------- 历史对象

def src_a_view_recompute(as_of: str = "2026-08-15") -> Dict[Tuple[str, str], int]:
    return src_a_net_sales("ORDER_PERIOD", False, as_of=as_of)


def src_b_legacy_recompute(as_of: str = "2026-07-02") -> Dict[Tuple[str, str], int]:
    w = load("src_b")
    docs = {(d["company"], d["doc_no"]): d for d in table_rows(w, "sales_doc")}
    out: Dict[Tuple[str, str], int] = defaultdict(int)
    for it in table_rows(w, "sales_doc_item"):
        d = docs[(it["company"], it["doc_no"])]
        if d["doc_state"] == B_ACTIVE and d["doc_dt"] < as_of:
            out[(d["segment"], d["doc_dt"][:7])] += it["amount"]
    return dict(out)


def max_date(source_id: str, table: str, column: str) -> str:
    return max(r[column] for r in table_rows(load(source_id), table))


# ---------------------------------------------------------------- 声明口径（metric definition）
# 第二轮评分把每组候选金额绑定到一套声明口径，整组重算。口径参数的取值如下：
#   period_attribution：ORIGINAL_DOC_PERIOD（退款/贷项计入原单据所在期间）| REFUND_EVENT_PERIOD（计入退款/贷项发生期间）
#   pending_refund（src_a）：EXCLUDE | INCLUDE
#   sales_tax_basis / memo_tax_basis（src_b）：TAX_INCLUSIVE | TAX_EXCLUSIVE
# 其余口径（只算有效单据、扣折扣、全键连接、退款先预聚合）固定，写在标准答案的 fixed_assumptions 里。

_A_ATTR = {"ORIGINAL_DOC_PERIOD": "ORDER_PERIOD", "REFUND_EVENT_PERIOD": "REFUND_PERIOD"}
_B_ATTR = {"ORIGINAL_DOC_PERIOD": "DOC_PERIOD", "REFUND_EVENT_PERIOD": "MEMO_PERIOD"}


def definition_grid(source_id: str) -> List[Dict[str, str]]:
    attrs = ("ORIGINAL_DOC_PERIOD", "REFUND_EVENT_PERIOD")
    if source_id == "src_a":
        return [{"period_attribution": at, "pending_refund": pr}
                for at, pr in itertools.product(attrs, ("EXCLUDE", "INCLUDE"))]
    bases = ("TAX_INCLUSIVE", "TAX_EXCLUSIVE")
    return [{"period_attribution": at, "sales_tax_basis": sb, "memo_tax_basis": mb}
            for at, sb, mb in itertools.product(attrs, bases, bases)]


def definition_table(source_id: str, d: Dict[str, str]) -> Dict[Tuple[str, str], Fraction]:
    """某套声明口径下，全部（业务线, 期间）的净销售额（分，Fraction）。含季度外期间。"""
    if source_id == "src_a":
        raw = src_a_net_sales(_A_ATTR[d["period_attribution"]], d["pending_refund"] == "INCLUDE")
    else:
        raw = src_b_net_sales(d["sales_tax_basis"], d["memo_tax_basis"], _B_ATTR[d["period_attribution"]])
    return {k: Fraction(v) for k, v in raw.items()}
