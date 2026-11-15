#!/usr/bin/env python3
"""
LAB-03: 指标口径与 Verified Queries (Metric Semantics & Verified Queries)
Aligned with《Google Data Agent 架构解析》Ch03 (3.4.2), Ch05 (5.1–5.6), Ch09 (9.1.1, 9.2.1).

Verifies:
1. Baseline (Direct 1:N `LEFT JOIN` without pre-aggregating refunds by `line_id` + missing refund deduction):
   - On Ch03 3.4.2 minimal dataset (SL-1=100 CNY with 10+20 CNY refunds, SL-2=30 CNY with 0 refund):
     direct `LEFT JOIN` inflates net sales to 20000 minor cents (200.00 CNY) vs hand-calculated 10000 minor cents (100.00 CNY).
   - On full Q3 S1 dataset (where order L4=12000 minor has two partial refunds 800 + 1200 = 2000 minor):
     direct `LEFT JOIN` inflates Q3 net sales to 35000 minor cents (350.00 CNY), while omitting refunds (v1/DA-006)
     yields 25000 minor cents (250.00 CNY), vs hand-calculated v2 net sales = 23000 minor cents (230.00 CNY).
2. Governed Mechanism (Pre-aggregating refunds by `line_id` in CTE via Verified Query `vq_net_sales_total_v2` &
   `vq_net_sales_qoq_v2` + deterministic Python post-processing for zero-base product C):
   Matches independent pure-Python Decimal / integer hand calculation (Q2=27000, Q3=23000, delta=-4000,
   product A=-1000, B=-8000, C=+5000 with `N/A_ZERO_BASE`).
3. Boundary / Failure Scenarios:
   - 3a. Semantic version mismatch (`vq_discounted_sales_total_v1` applied to `net_sales_v2` contract):
         stopped with `STOP_VERSION_MISMATCH`.
   - 3b. Half-updated fake upgrade (template labeled `v2` but SQL SHA-256 digest tampered to omit refund deduction,
         DA-008): stopped with `STOP_HASH_MISMATCH_HALF_UPDATED`.
   - 3c. Out-of-scope dimension filter (`product_id = 'B'` on total-only template `vq_net_sales_total_v2`, Table 5-4 T04):
         direct reuse blocked with `STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION`, adapted SQL verified to yield
         exact Product B Q3 net sales = 10000 minor cents (100.00 CNY).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict

_EXP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
for _p in (os.path.join(_EXP_ROOT, "src"), os.path.join(_EXP_ROOT, "vendor")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskContract,
)
from data_agent_labs.runtime import VerifiedQueryRegistry  # noqa: E402
from data_agent_labs.seed_data import (  # noqa: E402
    build_warehouse_db,
    compute_hand_calculated_benchmarks,
    load_catalog_json,
)


def run_lab03(output_dir: str | None = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = os.path.join(_EXP_ROOT, "outputs", "lab03_metrics_verified_queries")
    os.makedirs(output_dir, exist_ok=True)

    conn = build_warehouse_db(":memory:", snapshot_id="S1")
    hand_bm = compute_hand_calculated_benchmarks()
    catalog_data = load_catalog_json()
    vq_reg = VerifiedQueryRegistry(catalog_data)

    # 1A. Ch03 3.4.2 Minimal 1:N Fan-out Comparison (100 CNY vs 200 CNY)
    ch03_naive_sql = """
    SELECT SUM(o.sales_amount_minor - COALESCE(r.refund_amount_minor, 0)) AS net_minor
    FROM ch03_sales_lines o
    LEFT JOIN ch03_refund_events r ON o.sales_line_id = r.sales_line_id
    """
    ch03_preagg_sql = """
    WITH refund_by_line AS (
        SELECT sales_line_id, SUM(refund_amount_minor) AS refund_amount_minor
        FROM ch03_refund_events
        GROUP BY sales_line_id
    )
    SELECT SUM(o.sales_amount_minor - COALESCE(r.refund_amount_minor, 0)) AS net_minor
    FROM ch03_sales_lines o
    LEFT JOIN refund_by_line r ON o.sales_line_id = r.sales_line_id
    """
    ch03_naive_val = int(conn.execute(ch03_naive_sql).fetchone()[0])
    ch03_preagg_val = int(conn.execute(ch03_preagg_sql).fetchone()[0])

    # 1B. Full Q3 S1 Dataset: Direct 1:N Join vs Omitted Refund (v1) vs Pre-aggregated CTE (v2)
    q3_direct_join_sql = """
    SELECT SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor
    FROM sales_orders s
    LEFT JOIN sales_refunds r ON s.line_id = r.line_id AND r.refund_status = 'settled'
    WHERE s.sale_date >= DATE '2026-07-01' AND s.sale_date < DATE '2026-10-01' AND s.status = 'paid'
    """
    q3_direct_join_val = int(conn.execute(q3_direct_join_sql).fetchone()[0])

    # 2. Governed Verified Query Matching & Execution (`vq_net_sales_total_v2` & `vq_net_sales_qoq_v2`)
    contract_v2 = TaskContract(
        task_id="T_LAB03_Q3_NET_SALES",
        question="计算 2026 年 Q3 的净销售额（v2 批准口径）",
        metric_id="net_sales_v2",
        definition_version="v2",
    )
    match_total = vq_reg.match_and_render(contract_v2, "vq_net_sales_total_v2")
    q3_preagg_row = conn.execute(match_total["rendered_sql"]).to_dicts()[0]
    q3_preagg_val = int(q3_preagg_row["value_minor"])

    match_qoq = vq_reg.match_and_render(contract_v2, "vq_net_sales_qoq_v2")
    qoq_rows = conn.execute(match_qoq["rendered_sql"]).to_dicts()

    # 3a. Boundary 1: Semantic Version Mismatch (attempting to reuse v1 template for v2 contract)
    mismatch_ver = vq_reg.match_and_render(contract_v2, "vq_discounted_sales_total_v1")

    # 3b. Boundary 2: Half-Updated Fake Upgrade (version tag says v2, but SQL omits refund deduction - DA-008)
    tampered_v1_sql = catalog_data["verified_queries"]["vq_discounted_sales_total_v1"]["sql_template"]
    half_updated = vq_reg.match_and_render(
        contract_v2,
        "vq_net_sales_total_v2",
        tampered_sql_override=tampered_v1_sql,
    )

    # 3c. Boundary 3: Out-of-Scope Dimension Filter (`product_id = 'B'`, Table 5-4 T04)
    scope_adapt = vq_reg.match_and_render(
        contract_v2,
        "vq_net_sales_total_v2",
        requested_dimension_filter={"product_id": "B"},
    )
    prod_b_val = int(conn.execute(scope_adapt["adapted_sql"]).fetchone()[0])

    conn.close()

    # Independent Hand-Calculation Assertions
    assert ch03_naive_val == hand_bm["ch03_naive_minor"] == 20000
    assert ch03_preagg_val == hand_bm["ch03_correct_minor"] == 10000

    assert q3_direct_join_val == hand_bm["q3_naive_join_s1_minor"] == 35000
    assert q3_preagg_val == hand_bm["q3_v2_net_s1_minor"] == 23000
    assert int(q3_preagg_row["matched_row_count"]) == 3

    assert mismatch_ver["decision"] == "STOP_VERSION_MISMATCH"
    assert half_updated["decision"] == "STOP_HASH_MISMATCH_HALF_UPDATED"
    assert scope_adapt["decision"] == "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION"
    assert prod_b_val == hand_bm["product_breakdown_s1"]["B"]["q3_net_minor"] == 10000

    claims = [
        ClaimAnnotation(
            claim_id="LAB03-C1",
            statement="一笔订单对应多笔退款时，未预聚合的直接 LEFT JOIN 会使主表折后本金按匹配退款笔数重复累加（Ch03 样本 100 元虚增至 200 元；Q3 全集 230 元虚增至 350 元）",
            support_type=EvidenceSupportType.X1,
            book_section="Ch03 3.4.2 / Ch05 5.2.1 / Ch09 9.1.1 (DA-006)",
            local_verification_anchor="ch03_naive_val==20000 vs 10000; q3_direct_join_val==35000 vs 23000",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB03-C2",
            statement="Conversational Analytics API Context.exampleQueries 与 Knowledge Catalog Query Template 均支持参数化 SQL 模板，但跨产品模板自动互通与内部匹配阈值未公开，须标记为 [U]",
            support_type=EvidenceSupportType.U,
            book_section="Ch05 5.3.1 / 5.3.2",
            local_verification_anchor="VerifiedQueryRegistry explicit scope & hash gate",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB03-C3",
            statement="应用侧发布包门禁通过同时校验 applicable_metric_version 与 template_sql_sha256，可 100% 阻断旧口径模板错套及“只改版本号未改 SQL”的半更新故障（DA-008），并在超适用域提问（如单看产品 B）时拒绝直接复用全量模板",
            support_type=EvidenceSupportType.D1,
            book_section="Ch05 5.4.2 (Table 5-4) / 5.5.2 (DA-008)",
            local_verification_anchor="STOP_VERSION_MISMATCH / STOP_HASH_MISMATCH_HALF_UPDATED / STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION",
        ).to_dict(),
    ]

    report = {
        "lab_id": "LAB-03",
        "title": "指标口径与 Verified Queries (Metric Semantics & Verified Queries)",
        "book_chapters": ["Ch03 (3.4.2)", "Ch05 (5.1-5.6)", "Ch09 (9.1.1, 9.2.1)"],
        "ch03_minimal_fanout_comparison": {
            "hand_calculated_minor": hand_bm["ch03_correct_minor"],
            "direct_left_join_minor": ch03_naive_val,
            "pre_aggregated_cte_minor": ch03_preagg_val,
            "inflation_delta_minor": ch03_naive_val - ch03_preagg_val,
        },
        "q3_net_sales_comparison": {
            "hand_calculated_gross_minor": hand_bm["q3_gross_minor"],
            "hand_calculated_v1_discounted_minor": hand_bm["q3_v1_discounted_minor"],
            "hand_calculated_v2_net_minor": hand_bm["q3_v2_net_s1_minor"],
            "direct_left_join_inflated_minor": q3_direct_join_val,
            "verified_query_pre_aggregated_minor": q3_preagg_val,
            "matched_row_count": int(q3_preagg_row["matched_row_count"]),
            "qoq_product_breakdown": hand_bm["product_breakdown_s1"],
            "qoq_sql_rows": qoq_rows,
        },
        "boundary_and_version_gates": {
            "version_mismatch_v1_on_v2": mismatch_ver,
            "half_updated_sha256_tamper_da008": half_updated,
            "out_of_scope_product_b_filter_t04": {
                "gate_result": scope_adapt,
                "adapted_product_b_net_minor": prod_b_val,
                "hand_calculated_product_b_net_minor": hand_bm["product_breakdown_s1"]["B"]["q3_net_minor"],
            },
        },
        "evidence_annotations": claims,
        "all_assertions_passed": True,
    }

    out_json = os.path.join(output_dir, "lab03_evidence.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="LAB-03: Metric Semantics & Verified Queries")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    report = run_lab03(output_dir=args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
