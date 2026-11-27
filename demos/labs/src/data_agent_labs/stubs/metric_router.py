"""Deterministic rule stubs for LAB-03 metric routing and naive SQL generation ([STUB])."""

from __future__ import annotations

from typing import Any, Dict, Optional

from ..contracts import mark_stub


class NaiveFanoutQueryStub:
    """Simulates an un-governed Text-to-SQL generator that emits direct 1:N JOINs.

    Used only in baseline/counterfactual paths to demonstrate 1:N cardinality inflation
    (Ch03 3.4.2: 20000 vs 10000; Q3 S1: 35000 vs 23000) without LLM calls.
    """

    @staticmethod
    def generate_ch03_naive_sql() -> Dict[str, Any]:
        sql = (
            "SELECT SUM(o.sales_amount_minor - COALESCE(r.refund_minor, 0)) AS value_minor "
            "FROM ch03_sales_lines AS o "
            "LEFT JOIN ch03_refund_events AS r ON o.line_id = r.line_id"
        )
        return mark_stub(
            "NaiveFanoutQueryStub",
            {"sql": sql, "params": [], "pre_aggregated": False},
            rule_basis="Direct 1:N LEFT JOIN without line_id CTE pre-aggregation",
        )

    @staticmethod
    def generate_q3_naive_join_sql(start_date: str, end_date: str) -> Dict[str, Any]:
        sql = (
            "SELECT SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS value_minor, "
            "COUNT(*) AS joined_row_count "
            "FROM sales_orders AS s "
            "LEFT JOIN sales_refunds AS r "
            "ON s.line_id = r.line_id AND r.refund_status = 'settled' "
            "WHERE s.sale_date >= ? AND s.sale_date < ? AND s.status = 'paid'"
        )
        return mark_stub(
            "NaiveFanoutQueryStub",
            {
                "sql": sql,
                "param_specs": [("start_date", "DATE", start_date), ("end_date", "DATE", end_date)],
                "pre_aggregated": False,
            },
            rule_basis="Direct 1:N LEFT JOIN on sales_orders and sales_refunds",
        )


class NaiveTemplateRouterStub:
    """Simulates a naive semantic matcher that ignores scope/metric boundaries.

    Demonstrates why surface keyword similarity ("sales" -> vq_net_sales_total_v2)
    misapplies templates across T04 (single product), T05 (gross), T08 (discounted),
    or version boundaries (v1 template under v2 contract).
    """

    @staticmethod
    def select_template_naively(
        question_intent: str,
        *,
        available_v1_fallback: bool = False,
    ) -> Dict[str, Any]:
        if available_v1_fallback:
            chosen = "vq_discounted_sales_total_v1"
            basis = "Picked legacy cached/popular template ignoring metric version upgrade"
        else:
            chosen = "vq_net_sales_total_v2"
            basis = f"Picked net-sales total template by keyword similarity for intent={question_intent!r}"
        return mark_stub(
            "NaiveTemplateRouterStub",
            {
                "chosen_template_id": chosen,
                "question_intent": question_intent,
                "ignores_scope_gate": True,
            },
            rule_basis=basis,
        )
