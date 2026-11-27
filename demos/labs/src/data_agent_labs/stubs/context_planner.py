"""Context-driven deterministic SQL planner stub ([STUB]) for LAB-02.

Generates SQL strictly from the semantic anchors actually present in the supplied
context payload, making the causal chain from context -> SQL -> numeric result explicit.
"""

from __future__ import annotations

from typing import Any, Dict, List

from ..contracts import mark_stub


class ContextDrivenPlannerStub:
    """Deterministic [STUB] SQL generator driven exclusively by context anchors."""

    @staticmethod
    def inspect_context_anchors(context_text: str) -> Dict[str, bool]:
        return {
            "has_metric_formula": "ANCHOR_METRIC_FORMULA:" in context_text
            and "discounted_minor" in context_text,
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
        """Synthesize SQL solely from detected anchors inside ``context_text``."""
        anchors = cls.inspect_context_anchors(context_text)

        # Pick measure expression strictly from metric formula anchor (defaulting to gross_minor)
        if "SUM(s.gross_minor)" in context_text and "ANCHOR_METRIC_FORMULA:" in context_text:
            measure_col = "gross_minor"
            deduct_refunds = False
        elif anchors["has_metric_formula"]:
            measure_col = "discounted_minor"
            deduct_refunds = True
        else:
            measure_col = "gross_minor"
            deduct_refunds = True

        where_parts: List[str] = [
            f"s.sale_date >= DATE '{start_date}'",
            f"s.sale_date < DATE '{end_date}'",
        ]
        if anchors["has_status_filter"]:
            where_parts.append("s.status = 'paid'")
        where_sql = " AND ".join(where_parts)

        if not deduct_refunds:
            sql = (
                f"SELECT SUM(s.{measure_col}) AS value_minor "
                f"FROM sales_orders AS s WHERE {where_sql}"
            )
        elif anchors["has_join_pre_agg"]:
            sql = (
                "WITH refund_by_line AS ("
                "SELECT line_id, SUM(refund_minor) AS refund_minor "
                "FROM sales_refunds WHERE refund_status = 'settled' GROUP BY line_id"
                ") "
                f"SELECT SUM(s.{measure_col} - COALESCE(r.refund_minor, 0)) AS value_minor "
                f"FROM sales_orders AS s LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id "
                f"WHERE {where_sql}"
            )
        else:
            # Missing 1:N pre-aggregation rule -> naive direct LEFT JOIN
            sql = (
                f"SELECT SUM(s.{measure_col} - COALESCE(r.refund_minor, 0)) AS value_minor "
                "FROM sales_orders AS s "
                "LEFT JOIN sales_refunds AS r ON s.line_id = r.line_id AND r.refund_status = 'settled' "
                f"WHERE {where_sql}"
            )

        return mark_stub(
            "ContextDrivenPlannerStub",
            {
                "sql": sql,
                "anchors_observed": anchors,
                "measure_column": measure_col,
                "used_pre_agg_cte": bool(deduct_refunds and anchors["has_join_pre_agg"]),
                "used_status_filter": anchors["has_status_filter"],
            },
            rule_basis="sql_derived_strictly_from_context_anchors",
        )
