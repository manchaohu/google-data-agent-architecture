#!/usr/bin/env python3
"""
LAB-02: 目录知识与动态上下文 (Catalog Knowledge & Dynamic Context)
Aligned with《Google Data Agent 架构解析》Ch03 (3.2, 3.4, 3.5, 3.6, 3.7), Ch04 (4.1, 4.3, 4.4, 4.5, 4.7).

Verifies:
1. Baseline (Bare physical schema without metric definitions, units, valid status filter, or join grain rules):
   Querying Q3 net sales on bare schema produces an inflated, unverified result (40000 minor cents = 400.00 CNY,
   mixing cancelled order L6=4000, ignoring L3 discount=1000, and suffering 1:N join duplication on L4=+12000).
2. Governed Mechanism (Minimal Context Set `finance-cs` with metric formula, approved join key `line_id` +
   pre-aggregation CTE contract, and immutable `release_id = finance-ctx-20261108-r2`):
   Produces exact verified Q3 net sales = 23000 minor cents (230.00 CNY).
3. Boundary / Failure Scenarios (Four deterministic stops / clarifications):
   - 3a. Soft character budget truncation (`all_schema_fields=True`, `context_budget=400`): stops with
         `STOPPED_BUDGET_TRUNCATED` and records missing join anchor reason.
   - 3b. Permission pruning (`sales.refunds` permission missing): stops with `STOPPED_PERMISSION_PRUNED`
         instead of silently dropping `sales_refunds` and fabricating 250.00 CNY.
   - 3c. Missing required join contract (`include_join_links=False`): stops with `STOPPED_MISSING_JOIN_CONTRACT`
         and transitions to `WAITING_CLARIFICATION`.
   - 3d. Exceeding `lookupContext` max 10 resources limit (`extra_resource_padding=9`): rejected with
         `REJECTED_LOOKUP_LIMIT` [G1].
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
    TaskLifecycleStage,
)
from data_agent_labs.runtime import LocalCatalogContextGateway  # noqa: E402
from data_agent_labs.seed_data import (  # noqa: E402
    build_warehouse_db,
    compute_hand_calculated_benchmarks,
    load_catalog_json,
)


def run_lab02(output_dir: str | None = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = os.path.join(_EXP_ROOT, "outputs", "lab02_catalog_context")
    os.makedirs(output_dir, exist_ok=True)

    conn = build_warehouse_db(":memory:", snapshot_id="S1")
    benchmarks = compute_hand_calculated_benchmarks()
    catalog_data = load_catalog_json()
    gateway = LocalCatalogContextGateway(catalog_data)

    full_perms = [
        "bigquery.tables.getData:sales.orders",
        "bigquery.tables.getData:sales.refunds",
    ]

    # 1. Baseline: Bare Schema without metric definition, status enum, or pre-aggregation join rule
    bare_ctx = gateway.build_bare_schema_context(["sales_orders", "sales_refunds"])
    bare_val = int(conn.execute(bare_ctx["inferred_naive_sql"]).fetchone()[0])

    # 2. Governed Mechanism: Minimal Context Set (`finance-cs`, `all_schema_fields=False`, `budget=4000`)
    gov_ctx = gateway.lookup_governed_context(
        context_set_name="finance-cs",
        caller_permissions=full_perms,
        context_budget_chars=4000,
        all_schema_fields=False,
        include_join_links=True,
    )
    vq_sql = catalog_data["verified_queries"]["vq_net_sales_total_v2"]["sql_template"].format(
        start_date="2026-07-01", end_date="2026-10-01"
    )
    gov_val = int(conn.execute(vq_sql).fetchone()[0])

    # 3a. Boundary 1: Soft Budget Truncation when `all_schema_fields=True` and `context_budget=400` (Ch04 C4)
    budget_truncated_ctx = gateway.lookup_governed_context(
        context_set_name="finance-cs",
        caller_permissions=full_perms,
        context_budget_chars=400,
        all_schema_fields=True,
        include_join_links=True,
    )

    # 3b. Boundary 2: Permission Pruning when caller lacks `sales.refunds` read permission (Ch04 4.4.2)
    perm_pruned_ctx = gateway.lookup_governed_context(
        context_set_name="finance-cs",
        caller_permissions=["bigquery.tables.getData:sales.orders"],
        context_budget_chars=4000,
        all_schema_fields=False,
        include_join_links=True,
    )

    # 3c. Boundary 3: Missing Required Join Link / Pre-aggregation Contract (Ch04 C2)
    missing_join_ctx = gateway.lookup_governed_context(
        context_set_name="finance-cs",
        caller_permissions=full_perms,
        context_budget_chars=4000,
        all_schema_fields=False,
        include_join_links=False,
    )

    # 3d. Boundary 4: Exceeding `lookupContext` <= 10 resources hard contract [G1]
    over_limit_ctx = gateway.lookup_governed_context(
        context_set_name="finance-cs",
        caller_permissions=full_perms,
        context_budget_chars=4000,
        all_schema_fields=False,
        include_join_links=True,
        extra_resource_padding=9,  # 2 + 9 = 11 > 10
    )

    conn.close()

    # Assertions
    assert bare_val == 40000, f"Expected bare schema naive SQL to inflate to 40000, got {bare_val}"
    assert gov_ctx["status"] == "READY_GOVERNED_CONTEXT"
    assert gov_ctx["context_version"] == "finance-ctx-20261108-r2"
    assert gov_val == benchmarks["q3_v2_net_s1_minor"] == 23000

    assert budget_truncated_ctx["status"] == "STOPPED_BUDGET_TRUNCATED"
    assert budget_truncated_ctx["stage"] == TaskLifecycleStage.WAITING_CLARIFICATION.value
    assert any("SOFT_BUDGET_TRUNCATED" in r for r in budget_truncated_ctx["missing_reasons"])

    assert perm_pruned_ctx["status"] == "STOPPED_PERMISSION_PRUNED"
    assert perm_pruned_ctx["stage"] == TaskLifecycleStage.REJECTED_POLICY.value
    assert any("PERMISSION_PRUNED:sales_refunds" in r for r in perm_pruned_ctx["missing_reasons"])

    assert missing_join_ctx["status"] == "STOPPED_MISSING_JOIN_CONTRACT"
    assert missing_join_ctx["stage"] == TaskLifecycleStage.WAITING_CLARIFICATION.value
    assert any("MISSING_REQUIRED_JOIN_LINK" in r for r in missing_join_ctx["missing_reasons"])

    assert over_limit_ctx["status"] == "REJECTED_LOOKUP_LIMIT"

    claims = [
        ClaimAnnotation(
            claim_id="LAB02-C1",
            statement="Knowledge Catalog lookupContext REST v1 强制限制单次请求最多 10 个资源，且 context_budget 为软字符预算，开启 all_schema_fields=true 易导致宽表挤压尾部关联规则",
            support_type=EvidenceSupportType.G1,
            book_section="Ch04 4.3.1 / 4.3.2",
            local_verification_anchor="over_limit_ctx.status == REJECTED_LOOKUP_LIMIT & budget_truncated_ctx",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB02-C2",
            statement="EntryLink 仅支持挂载单一系统 Aspect (schema-join)，自定义 1:N 预聚合契约必须挂载在表级覆盖条目的 usage-contract Aspect 中并封入不可变 release_id",
            support_type=EvidenceSupportType.D1,
            book_section="Ch03 3.4.3 / 3.6.2 / Ch04 4.5.2",
            local_verification_anchor="gov_ctx.context_version == finance-ctx-20261108-r2",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB02-C3",
            statement="在同一问题下，裸 Schema 因缺失 status='paid'、折扣扣减与 1:N 预聚合算出 40000 分（400 元），而最小受控上下文精确算出 23000 分（230 元）",
            support_type=EvidenceSupportType.X1,
            book_section="Ch04 4.1.1 / 4.7",
            local_verification_anchor="bare_val (40000) vs gov_val (23000)",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB02-C4",
            statement="云端托管 Conversational Analytics 服务内部对 lookupContext 返回结果的隐式截断与排序权重未公开，必须在应用侧设置完备性门禁",
            support_type=EvidenceSupportType.U,
            book_section="Ch04 4.1.2 / 4.3.2",
            local_verification_anchor="LocalCatalogContextGateway.lookup_governed_context completeness check",
        ).to_dict(),
    ]

    report = {
        "lab_id": "LAB-02",
        "title": "目录知识与动态上下文 (Catalog Knowledge & Dynamic Context)",
        "book_chapters": ["Ch03 (3.2, 3.4, 3.5, 3.6, 3.7)", "Ch04 (4.1, 4.3, 4.4, 4.5, 4.7)"],
        "baseline_bare_schema": {
            "context_version": bare_ctx["context_version"],
            "has_metric_definition": bare_ctx["has_metric_definition"],
            "has_approved_join_key": bare_ctx["has_approved_join_key"],
            "delivered_value_minor": bare_val,
            "defect_explanation": "Sums gross_minor across paid+cancelled orders (+1000 discount +4000 cancelled) and duplicates L4 on 1:N refund join (+12000), yielding 40000 minor = 400.00 CNY",
        },
        "governed_minimal_context": {
            "status": gov_ctx["status"],
            "context_version": gov_ctx["context_version"],
            "metric_id": gov_ctx["metric_id"],
            "metric_version": gov_ctx["metric_version"],
            "approved_join_keys": gov_ctx["approved_join_keys"],
            "serialized_length": gov_ctx["serialized_length"],
            "delivered_value_minor": gov_val,
        },
        "boundary_scenarios": {
            "budget_insufficient_truncation": budget_truncated_ctx,
            "permission_pruned_refunds": perm_pruned_ctx,
            "missing_required_join_link": missing_join_ctx,
            "exceeded_10_resources_limit": over_limit_ctx,
        },
        "evidence_annotations": claims,
        "all_assertions_passed": True,
    }

    out_json = os.path.join(output_dir, "lab02_evidence.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="LAB-02: Catalog Knowledge & Dynamic Context")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    report = run_lab02(output_dir=args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
