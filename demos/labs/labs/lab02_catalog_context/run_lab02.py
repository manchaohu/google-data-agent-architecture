#!/usr/bin/env python3
"""LAB-02: 目录知识与动态上下文 (Catalog Knowledge & Dynamic Context).

Aligned with《Google Data Agent 架构解析》Ch03 (3.2-3.7), Ch04 (4.1-4.7, Table 4-4).
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Dict, List

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import compute_all_benchmarks, load_catalog_json  # noqa: E402
from data_agent_labs.catalog_context import LocalCatalogContextGateway  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskLifecycleStage,
    mark_simulated,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.stubs.context_planner import ContextDrivenPlannerStub  # noqa: E402


FULL_PERMS = [
    "bigquery.tables.getData:sales.orders",
    "bigquery.tables.getData:sales.refunds",
]


class Lab02CatalogContext(BaseLab):
    lab_id = "LAB-02"
    title = "目录知识与动态上下文 (Catalog Knowledge & Dynamic Context)"
    folder_name = "lab02_catalog_context"
    book_chapters = ("Ch03 (3.2-3.7)", "Ch04 (4.1-4.7, 表 4-4)")
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--budget",
            type=int,
            default=4000,
            help="Soft character budget for context serialization (default: 4000)",
        )
        parser.add_argument(
            "--all-schema-fields",
            action="store_true",
            help="Expand 45 wide padding columns into serialized context (simulates all_schema_fields=true)",
        )
        parser.add_argument(
            "--drop-anchor",
            choices=["none", "metric_formula", "status_filter", "join_pre_aggregation", "unit_minor"],
            default="none",
            help="Intentionally drop one mandatory semantic anchor to test Completeness Gate",
        )

    def _get_warehouse(self, ctx: LabContext):
        if not hasattr(ctx, "_lab02_conn"):
            db_path = str(ctx.temp_dir / "warehouse_s1.db")
            conn = build_warehouse_db(
                db_path, snapshot_id="S1", engine=ctx.capabilities.engine_mode
            )
            ctx.register_closeable(conn)
            ctx._lab02_conn = conn  # type: ignore[attr-defined]
        return ctx._lab02_conn  # type: ignore[attr-defined]

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse(ctx)
        bm = compute_all_benchmarks()
        gateway = LocalCatalogContextGateway(load_catalog_json())

        bare_ctx = gateway.build_bare_schema_context(["sales_orders", "sales_refunds"])
        stub_plan = ContextDrivenPlannerStub.generate_sql(bare_ctx["serialized_text"])
        bare_sql = stub_plan["decision"]["sql"]
        bare_val = int(conn.execute_dicts(bare_sql)[0]["value_minor"])

        self.check("baseline_bare_schema_40000", bare_val, bm["q3_bare_schema_naive_minor"])
        self.check("baseline_bare_has_no_metric", bare_ctx["has_metric_definition"], False)
        gov_ref = bm["q3_v2_net_s1_minor"]
        bare_diff = bare_val - gov_ref
        return {
            "context_version": bare_ctx["context_version"],
            "planner_stub": stub_plan,
            "delivered_value_minor": bare_val,
            "summary": (
                f"裸 Schema 下 ContextDrivenPlannerStub 生成无过滤直接 JOIN SQL，"
                f"算出 {bare_val} 分（较基准 {gov_ref} 偏差 {bare_diff:+d} 分）"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse(ctx)
        bm = compute_all_benchmarks()
        catalog_data = load_catalog_json()
        gateway = LocalCatalogContextGateway(catalog_data)

        # 1. Standard governed minimal context (C1) driven by CLI parameters when default
        dropped = () if ctx.args.drop_anchor == "none" else (ctx.args.drop_anchor,)
        interactive_ctx = gateway.lookup_governed_context(
            "finance-cs",
            FULL_PERMS,
            context_budget_chars=ctx.args.budget,
            all_schema_fields=ctx.args.all_schema_fields,
            include_join_links=True,
            dropped_anchors=dropped,
        )

        # Always also compute the canonical clean governed run (budget=4000, minimal schema) for baseline comparison
        gov_ctx = (
            interactive_ctx
            if (ctx.args.budget == 4000 and not ctx.args.all_schema_fields and not dropped)
            else gateway.lookup_governed_context(
                "finance-cs",
                FULL_PERMS,
                context_budget_chars=4000,
                all_schema_fields=False,
                include_join_links=True,
            )
        )
        self.check("governed_context_ready", gov_ctx["status"], "READY_GOVERNED_CONTEXT")
        self.check("governed_context_version", gov_ctx["context_version"], "finance-ctx-20261108-r2")

        stub_plan = ContextDrivenPlannerStub.generate_sql(gov_ctx["serialized_text"])
        gov_val = int(conn.execute_dicts(stub_plan["decision"]["sql"])[0]["value_minor"])
        self.check("governed_same_planner_23000", gov_val, bm["q3_v2_net_s1_minor"])

        # Counterfactual: if interactive run truncated/dropped an anchor, run planner WITHOUT gate to show causal degradation
        counterfactual_bypass_val = None
        counterfactual_plan = None
        if interactive_ctx["status"] != "READY_GOVERNED_CONTEXT":
            counterfactual_plan = ContextDrivenPlannerStub.generate_sql(
                interactive_ctx.get("serialized_text", "")
            )
            counterfactual_bypass_val = int(
                conn.execute_dicts(counterfactual_plan["decision"]["sql"])[0]["value_minor"]
            )

        # 2. Real 11-resource request -> single-call rejected (>10), batched read+merge succeeds
        entries_dict = catalog_data["entries"]
        eleven_resources: List[str] = [
            entries_dict["projects/demo/locations/us-central1/entryGroups/@bigquery/entries/sales.orders"]["entry_id"],
            entries_dict["projects/demo/locations/us-central1/entryGroups/@bigquery/entries/sales.refunds"]["entry_id"],
            *catalog_data["extra_padding_resources"],
        ]
        self.check("eleven_resources_constructed", len(eleven_resources), 11)
        single_11 = gateway.lookup_governed_context(
            "finance-cs", FULL_PERMS, requested_resources=eleven_resources, allow_batched_lookup=False
        )
        batched_11 = gateway.lookup_governed_context(
            "finance-cs", FULL_PERMS, requested_resources=eleven_resources, allow_batched_lookup=True
        )
        self.check("single_11_resources_rejected", single_11["status"], "REJECTED_LOOKUP_LIMIT")
        self.check("batched_11_resources_merged_ok", batched_11["status"], "READY_GOVERNED_CONTEXT")
        self.check("batched_11_batch_count_2", batched_11["batch_info"]["batch_count"], 2)
        self.check("batched_11_merged_count_11", batched_11["batch_info"]["merged_resource_count"], 11)

        # 3. Section-wise budget truncation with all_schema_fields=True & budget=1000
        sec_trunc = gateway.lookup_governed_context(
            "finance-cs",
            FULL_PERMS,
            context_budget_chars=1000,
            all_schema_fields=True,
            include_join_links=True,
        )
        self.check("section_truncation_stopped", sec_trunc["status"], "STOPPED_BUDGET_TRUNCATED")
        self.check_true(
            "section_truncation_names_join_anchor",
            "join_pre_aggregation" in sec_trunc["truncated_sections"],
        )

        # 4. C3: Cross-domain conflict -> compile & execute BOTH domains to reveal real divergence
        c3_conflict = gateway.lookup_governed_context(
            None, FULL_PERMS, domain_scope=None, warehouse_conn=conn
        )
        c3_vals = {
            c["context_set"]: c["delivered_value_minor"] for c in c3_conflict["candidates"]
        }
        self.check("c3_cross_domain_conflict_clarifies", c3_conflict["status"], "STOPPED_CROSS_DOMAIN_CONFLICT")
        self.check("c3_stage_waiting_clarification", c3_conflict["stage"], TaskLifecycleStage.WAITING_CLARIFICATION.value)
        self.check("c3_finance_computed_23000", c3_vals.get("finance-cs"), bm["q3_v2_net_s1_minor"])
        self.check("c3_ops_computed_25000", c3_vals.get("ops-cs-v1"), bm["q3_v1_discounted_minor"])

        # 5. C5: Structural drift -> create a real physical drifted table renaming ONLY discounted_minor
        drifted_db = str(ctx.temp_dir / "drifted_warehouse.db")
        with build_warehouse_db(drifted_db, snapshot_id="S1", engine=ctx.capabilities.engine_mode) as dconn:
            dconn.execute("ALTER TABLE sales_orders RENAME COLUMN discounted_minor TO net_payable_minor")
            if dconn.capabilities.engine_mode == "native":
                col_rows = dconn.execute_dicts("DESCRIBE sales_orders")
                phys_sales_cols = [str(r["column_name"]) for r in col_rows]
            else:
                col_rows = dconn.execute_dicts("PRAGMA table_info(sales_orders)")
                phys_sales_cols = [str(r["name"]) for r in col_rows]
        drifted_cols = {"sales_orders": phys_sales_cols}
        c5_drift = gateway.lookup_governed_context(
            "finance-cs", FULL_PERMS, physical_table_columns=drifted_cols
        )
        self.check("c5_structural_drift_detected", c5_drift["status"], "STRUCTURAL_DRIFT")
        self.check(
            "c5_exact_single_missing_column",
            c5_drift["invalidated_overlays"],
            ["sales_orders:missing_columns=['discounted_minor']"],
        )

        # 6. Permission pruning & missing join link boundaries
        perm_pruned = gateway.lookup_governed_context(
            "finance-cs", ["bigquery.tables.getData:sales.orders"]
        )
        missing_join = gateway.lookup_governed_context(
            "finance-cs", FULL_PERMS, include_join_links=False
        )
        self.check("perm_pruned_rejected", perm_pruned["status"], "STOPPED_PERMISSION_PRUNED")
        self.check("missing_join_clarifies", missing_join["status"], "STOPPED_MISSING_JOIN_CONTRACT")

        return {
            "governed_context": {
                "status": gov_ctx["status"],
                "context_version": gov_ctx["context_version"],
                "included_sections": gov_ctx["included_sections"],
                "retained_length": gov_ctx["retained_length"],
                "planner_stub": stub_plan,
                "delivered_value_minor": gov_val,
            },
            "interactive_cli_run": {
                "budget": ctx.args.budget,
                "all_schema_fields": ctx.args.all_schema_fields,
                "drop_anchor": ctx.args.drop_anchor,
                "gate_result": interactive_ctx,
                "counterfactual_bypass_sql_value_minor": counterfactual_bypass_val,
                "counterfactual_bypass_planner_stub": counterfactual_plan,
            },
            "eleven_resources_batching": {
                "single_call": single_11,
                "batched_merge": batched_11["batch_info"],
            },
            "section_truncation_c4": {
                "status": sec_trunc["status"],
                "included_sections": sec_trunc["included_sections"],
                "truncated_sections": sec_trunc["truncated_sections"],
            },
            "c3_cross_domain_conflict": c3_conflict,
            "c5_structural_drift": c5_drift,
            "permission_pruned": perm_pruned,
            "missing_join_contract": missing_join,
            "simulated_lookup_contract": mark_simulated(
                "lookupContext_serialization",
                sec_trunc["serialized_length"],
                unit="chars",
                note="Server-side ranking/truncation order is [U]; client gate checks anchors deterministically [D1]",
            ),
            "summary": (
                f"同一 ContextDrivenPlannerStub 拿到完备上下文后算出 {gov_val} 分；"
                f"{batched_11['batch_info']['merged_resource_count']} 资源分 "
                f"{batched_11['batch_info']['batch_count']} 批合并；"
                f"C3 实测域冲突 finance={c3_vals.get('finance-cs')} vs ops={c3_vals.get('ops-cs-v1')}；"
                f"C5 检出漂移 {c5_drift['invalidated_overlays']}"
            ),
            "cause": "ContextDrivenPlannerStub 严格从上下文锚点与 CTE 提取 SQL；完备性门禁阻断 C1-C5 缺陷",
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, str]:
        bare_val = baseline_res["delivered_value_minor"]
        gov_val = mechanism_res["governed_context"]["delivered_value_minor"]
        return {
            "baseline_summary": str(baseline_res.get("summary", "")),
            "mechanism_summary": str(mechanism_res.get("summary", "")),
            "difference": f"裸 Schema 实算为 {bare_val} 分，完备受控上下文实算为 {gov_val} 分",
            "cause": str(mechanism_res.get("cause", "")),
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse(ctx)
        bm = compute_all_benchmarks()
        gateway = LocalCatalogContextGateway(load_catalog_json())

        # Boundary: Gate only checks anchor PRESENCE, not semantic correctness of the formula!
        wrong_formula_ctx = gateway.lookup_governed_context(
            "finance-cs",
            FULL_PERMS,
            override_formula="SUM(s.gross_minor) WHERE s.status = 'paid'",
        )
        self.check("boundary_wrong_formula_passes_presence_gate", wrong_formula_ctx["status"], "READY_GOVERNED_CONTEXT")
        bad_plan = ContextDrivenPlannerStub.generate_sql(wrong_formula_ctx["serialized_text"])
        bad_val = int(conn.execute_dicts(bad_plan["decision"]["sql"])[0]["value_minor"])
        self.check("boundary_wrong_formula_produces_26000", bad_val, bm["q3_gross_minor"])

        return {
            "wrong_formula_passed_gate": wrong_formula_ctx["status"],
            "planner_stub": bad_plan,
            "delivered_value_minor": bad_val,
            "summary": f"门禁仅检查锚点是否存在：若概念文档公式本身写错为 SUM(gross_minor)，门禁仍放行并算出 {bad_val} 分",
        }

    def evidence_annotations(self, ctx, baseline_res, mechanism_res, boundaries_res):
        return [
            ClaimAnnotation(
                claim_id="LAB02-C1",
                statement="lookupContext 单次最多 10 个资源且 context_budget 为软预算 [G1]；超过 10 个须剪枝或分批合并",
                support_type=EvidenceSupportType.G1,
                book_section="Ch04 4.3.1 / 4.3.2",
                local_verification_anchor="single_11_resources_rejected & batched_11_resources_merged_ok",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB02-C2",
                statement="完备性门禁在上下文缺失/截断/跨域冲突(C3)/结构漂移(C5)时阻断执行，但不校验公式内容本身是否正确",
                support_type=EvidenceSupportType.D1,
                book_section="Ch04 4.5.1 (Table 4-4)",
                local_verification_anchor="section_truncation_c4 & c3_cross_domain_conflict & c5_structural_drift & boundary",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB02-C3",
                statement="同一 ContextDrivenPlannerStub 在裸 Schema 下得 40000 分，在完备上下文下得 23000 分",
                support_type=EvidenceSupportType.X1,
                book_section="Ch04 4.7",
                local_verification_anchor="40000 vs 23000",
            ).to_dict(),
        ]


if __name__ == "__main__":
    sys.exit(Lab02CatalogContext.cli_main())
