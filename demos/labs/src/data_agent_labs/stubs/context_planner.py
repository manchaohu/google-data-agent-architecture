"""Context-driven deterministic SQL planner stub ([STUB]) for LAB-02.

Generates SQL strictly from the semantic anchors actually present in the supplied
context payload, making the causal chain from context -> SQL -> numeric result explicit.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from ..contracts import mark_stub

_METRIC_ANCHOR_RE = re.compile(r"ANCHOR_METRIC_FORMULA:\s*(.+)")
_STATUS_ANCHOR_RE = re.compile(r"ANCHOR_STATUS_FILTER:\s*(.+)")
_CTE_ANCHOR_RE = re.compile(r"ANCHOR_JOIN_PRE_AGG:.*?\bcte=(WITH\s+([a-zA-Z0-9_]+)\s+AS\s*\(.*\))")


class ContextDrivenPlannerStub:
    """Deterministic [STUB] SQL generator driven exclusively by context anchors."""

    @staticmethod
    def inspect_context_anchors(context_text: str) -> Dict[str, bool]:
        return {
            "has_metric_formula": "ANCHOR_METRIC_FORMULA:" in context_text,
            "has_status_filter": "ANCHOR_STATUS_FILTER:" in context_text
            and "status = 'paid'" in context_text,
            "has_join_pre_agg": "ANCHOR_JOIN_PRE_AGG:" in context_text
            and "PRE_AGGREGATE_REQUIRED" in context_text,
            "has_unit_minor": "ANCHOR_UNIT:" in context_text
            and "CNY_MINOR_CENTS" in context_text,
        }

    @classmethod
    def generate_sql(
        cls,
        context_text: str,
        *,
        start_date: str = "2026-07-01",
        end_date: str = "2026-10-01",
    ) -> Dict[str, Any]:
        """Synthesize SQL solely from detected anchors and schema columns inside ``context_text``."""
        anchors = cls.inspect_context_anchors(context_text)

        m_match = _METRIC_ANCHOR_RE.search(context_text)
        formula_raw = m_match.group(1).strip() if m_match else ""
        # Extract SUM(...) measure expression before any inline WHERE clause
        sum_expr: Optional[str] = None
        if formula_raw:
            sum_part = re.split(r"\bWHERE\b", formula_raw, flags=re.IGNORECASE)[0].strip()
            if sum_part:
                sum_expr = sum_part

        status_match = _STATUS_ANCHOR_RE.search(context_text)
        status_predicate: Optional[str] = None
        if status_match:
            sp = status_match.group(1).strip()
            if "s.status = 'paid'" in sp:
                status_predicate = "s.status = 'paid'"

        cte_match = _CTE_ANCHOR_RE.search(context_text)
        preagg_cte: Optional[str] = cte_match.group(1).strip() if cte_match else None
        cte_alias: Optional[str] = cte_match.group(2).strip() if cte_match else None

        where_parts: List[str] = [
            f"s.sale_date >= DATE '{start_date}'",
            f"s.sale_date < DATE '{end_date}'",
        ]
        if status_predicate:
            where_parts.append(status_predicate)
        where_sql = " AND ".join(where_parts)

        if sum_expr is not None:
            needs_refund_join = ("r." in sum_expr) or ("sales_refunds" in sum_expr)
            if not needs_refund_join:
                sql = f"SELECT {sum_expr} AS value_minor FROM sales_orders AS s WHERE {where_sql}"
                used_preagg = False
                measure_col = sum_expr
            elif preagg_cte and cte_alias:
                sql = (
                    f"{preagg_cte} "
                    f"SELECT {sum_expr} AS value_minor "
                    f"FROM sales_orders AS s LEFT JOIN {cte_alias} AS r ON s.line_id = r.line_id "
                    f"WHERE {where_sql}"
                )
                used_preagg = True
                measure_col = sum_expr
            else:
                # 1:N join pre-aggregation anchor missing -> direct LEFT JOIN; only use refund_status if usage_contract survived
                has_settled_rule = "settled" in context_text
                join_cond = (
                    "s.line_id = r.line_id AND r.refund_status = 'settled'"
                    if has_settled_rule
                    else "s.line_id = r.line_id"
                )
                sql = (
                    f"SELECT {sum_expr} AS value_minor "
                    f"FROM sales_orders AS s LEFT JOIN sales_refunds AS r ON {join_cond} "
                    f"WHERE {where_sql}"
                )
                used_preagg = False
                measure_col = sum_expr
        else:
            # Bare schema baseline: only table/column names present, zero metric/status/pre-agg/refund_status rules
            measure_col = "gross_minor" if "gross_minor" in context_text else "discounted_minor"
            if "sales_refunds" in context_text and "refund_minor" in context_text:
                sql = (
                    f"SELECT SUM(s.{measure_col} - COALESCE(r.refund_minor, 0)) AS value_minor "
                    "FROM sales_orders AS s "
                    "LEFT JOIN sales_refunds AS r ON s.line_id = r.line_id "
                    f"WHERE {where_sql}"
                )
            else:
                sql = f"SELECT SUM(s.{measure_col}) AS value_minor FROM sales_orders AS s WHERE {where_sql}"
            used_preagg = False

        return mark_stub(
            "ContextDrivenPlannerStub",
            {
                "sql": sql,
                "anchors_observed": anchors,
                "measure_expression": measure_col,
                "used_pre_agg_cte": used_preagg,
                "used_status_filter": status_predicate is not None,
            },
            rule_basis="sql_derived_strictly_from_context_anchors",
        )
