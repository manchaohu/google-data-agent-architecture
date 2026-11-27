"""Deterministic narrative draft stub for DEMO-01 ([STUB])."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict

from ..contracts import mark_stub


def _fmt_yuan(minor: int) -> str:
    return f"{(Decimal(minor) / Decimal(100)):.2f}"


class NarrativeDraftStub:
    """Synthesizes natural-language summary text strictly from computed QoQ metrics.

    Optionally injects an unverified causal speculation sentence so L6 verification
    can demonstrate real regex/semantic causal stripping rather than hardcoded output.
    """

    @staticmethod
    def draft_qoq_narrative(
        derived: Dict[str, Any],
        *,
        include_unverified_causal: bool = True,
    ) -> Dict[str, Any]:
        q2_m = int(derived["q2_total_net_minor"])
        q3_m = int(derived["q3_total_net_minor"])
        delta_m = int(derived["total_delta_minor"])
        pct = str(derived["total_qoq_pct"])
        direction = "下降" if delta_m < 0 else "变化"
        prods = derived["product_contributions"]

        parts = []
        for pid in sorted(prods.keys()):
            d_m = int(prods[pid]["delta_minor"])
            sign = "+" if d_m > 0 else ""
            extra = (
                "（基期为 0 标记 N/A_ZERO_BASE）"
                if prods[pid]["qoq_pct"] == "N/A_ZERO_BASE"
                else ""
            )
            parts.append(f"产品 {pid} {sign}{_fmt_yuan(d_m)} 元{extra}")

        arithmetic_text = (
            f"2026Q3 净销售额为 {_fmt_yuan(q3_m)} 元（{q3_m} 分），"
            f"较 2026Q2 的 {_fmt_yuan(q2_m)} 元（{q2_m} 分）{direction} "
            f"{_fmt_yuan(abs(delta_m))} 元（{pct}）；"
            f"算术贡献拆解：{'，'.join(parts)}。"
        )
        draft = arithmetic_text
        if include_unverified_causal:
            draft += " 产品 B 下滑由仓库缺货与竞品降价引起。"

        return mark_stub(
            "NarrativeDraftStub",
            {
                "draft_text": draft,
                "arithmetic_core": arithmetic_text,
                "injected_unverified_causal": include_unverified_causal,
            },
            rule_basis="Synthesizes summary dynamically from computed Python metrics (never hardcoded)",
        )
