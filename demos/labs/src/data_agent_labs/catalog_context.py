"""Catalog Knowledge Gateway, section-based budget truncation, and Completeness Gate.

Aligned with Ch03 (3.2-3.7) and Ch04 (4.1-4.7, Table 4-4 C1-C5):
- Section-wise soft budget serialization reporting exact included/truncated sections
- Real 11-resource lookupContext hard limit check & batched read+merge recovery
- C3 cross-domain metric conflict detection (CF1)
- C5 physical schema vs overlay drift detection (STRUCTURAL_DRIFT)
- Mandatory semantic anchor completeness gate (metric_formula, status_filter, join_pre_agg, unit)
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .benchmarks import load_catalog_json
from .contracts import ConflictModeId, TaskLifecycleStage


REQUIRED_ANCHORS = (
    "metric_formula",
    "status_filter",
    "join_pre_aggregation",
    "unit_minor",
)


class LocalCatalogContextGateway:
    """Simulates Knowledge Catalog Entry/Aspect/EntryLink/ContextSet + lookupContext."""

    def __init__(self, catalog_data: Optional[Dict[str, Any]] = None):
        self.catalog = catalog_data or load_catalog_json()
        self.max_resources = int(self.catalog.get("max_lookup_resources", 10))

    def build_bare_schema_context(self, table_names: Sequence[str]) -> Dict[str, Any]:
        """Baseline mode: raw physical column DDL only (zero semantic anchors)."""
        lines: List[str] = ["mode: BARE_SCHEMA_BASELINE", "context_version: unversioned_raw_ddl"]
        tables_out: Dict[str, Any] = {}
        for entry in self.catalog["entries"].values():
            tname = entry["table_name"]
            if tname in table_names:
                tables_out[tname] = entry["bare_schema_columns"]
                col_str = ", ".join(f"{c['name']}:{c['type']}" for c in entry["bare_schema_columns"])
                lines.append(f"table {tname}: {col_str}")
        serialized = "\n".join(lines)
        return {
            "mode": "BARE_SCHEMA_BASELINE",
            "context_version": "unversioned_raw_ddl",
            "tables": tables_out,
            "serialized_text": serialized,
            "has_metric_definition": False,
            "has_approved_join_key": False,
            "has_pre_aggregation_rule": False,
        }

    def _serialize_sections(
        self,
        *,
        cs: Dict[str, Any],
        assembled_entries: Dict[str, Any],
        join_link: Optional[Dict[str, Any]],
        all_schema_fields: bool,
        dropped_anchors: Sequence[str],
        override_formula: Optional[str] = None,
    ) -> List[Tuple[str, str]]:
        """Build ordered (section_name, content) pairs for section-wise budget truncation."""
        sections: List[Tuple[str, str]] = []
        sections.append(
            (
                "header_release",
                f"release_id: {cs['release_id']}\nmetric_id: {cs['metric_id']} ({cs['metric_version']})",
            )
        )

        if "metric_formula" not in dropped_anchors:
            formula = override_formula or cs["metric_formula"]
            sections.append(("metric_formula", f"ANCHOR_METRIC_FORMULA: {formula}"))

        if "unit_minor" not in dropped_anchors:
            sections.append(("unit_minor", "ANCHOR_UNIT: CNY_MINOR_CENTS (integer minor cents)"))

        if "status_filter" not in dropped_anchors:
            sections.append(
                (
                    "status_filter",
                    "ANCHOR_STATUS_FILTER: s.status = 'paid' (exclude cancelled)",
                )
            )

        for tname, ent in assembled_entries.items():
            cols = ", ".join(c["name"] for c in ent["bare_schema_columns"])
            sections.append((f"schema_core_{tname}", f"table {tname} ({ent['fully_qualified_name']}): {cols}"))
            if all_schema_fields:
                pad_n = int(ent.get("wide_padding_columns_count", 40))
                pad_cols = "\n".join(
                    f"  col_extra_attr_{i:02d}: STRING (wide schema padding attribute {i:02d})"
                    for i in range(pad_n)
                )
                sections.append((f"wide_padding_{tname}", pad_cols))
            sections.append(
                (
                    f"usage_contract_{tname}",
                    f"usage_contract({tname}): {json.dumps(ent['aspects']['usage-contract'], ensure_ascii=False)}",
                )
            )

        if join_link and "join_pre_aggregation" not in dropped_anchors:
            sections.append(
                (
                    "join_pre_aggregation",
                    "ANCHOR_JOIN_PRE_AGG: PRE_AGGREGATE_REQUIRED "
                    f"keys={join_link['join_keys']} cardinality={join_link['cardinality']} "
                    f"cte={join_link['approved_pre_aggregation_cte']}",
                )
            )

        return sections

    @staticmethod
    def _truncate_by_section(
        sections: List[Tuple[str, str]], budget_chars: int
    ) -> Dict[str, Any]:
        """Truncate serialized context strictly at section boundaries (Ch04 4.3.2)."""
        included_names: List[str] = []
        truncated_names: List[str] = []
        included_chunks: List[str] = []
        used = 0
        total_chars = sum(len(text) + 1 for _, text in sections)

        for idx, (sec_name, text) in enumerate(sections):
            cost = len(text) + (1 if included_chunks else 0)
            if used + cost <= budget_chars:
                included_names.append(sec_name)
                included_chunks.append(text)
                used += cost
            else:
                truncated_names.extend(name for name, _ in sections[idx:])
                break

        return {
            "serialized_text": "\n".join(included_chunks),
            "total_chars_required": total_chars,
            "retained_chars": len("\n".join(included_chunks)),
            "included_sections": included_names,
            "truncated_sections": truncated_names,
        }

    def lookup_context_single_call(self, resource_ids: Sequence[str]) -> Dict[str, Any]:
        """Enforce REST v1 hard cap of <= 10 resources per lookupContext request [G1]."""
        count = len(resource_ids)
        if count > self.max_resources:
            return {
                "status": "REJECTED_LOOKUP_LIMIT",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "requested_count": count,
                "max_resources": self.max_resources,
                "missing_reasons": [
                    f"LOOKUP_CONTEXT_MAX_RESOURCES_EXCEEDED:{count}>{self.max_resources} [G1]"
                ],
            }
        return {
            "status": "LOOKUP_BATCH_OK",
            "requested_count": count,
            "resources": list(resource_ids),
        }

    def lookup_governed_context(
        self,
        context_set_name: Optional[str],
        caller_permissions: Sequence[str],
        *,
        context_budget_chars: int = 4000,
        all_schema_fields: bool = False,
        include_join_links: bool = True,
        dropped_anchors: Sequence[str] = (),
        requested_resources: Optional[Sequence[str]] = None,
        allow_batched_lookup: bool = False,
        domain_scope: Optional[str] = "finance_reporting",
        physical_table_columns: Optional[Dict[str, Sequence[str]]] = None,
        override_formula: Optional[str] = None,
        warehouse_conn: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Assemble governed context and run Completeness Gate (C1-C5)."""
        # C3: Cross-domain conflict when domain_scope or context_set_name is ambiguous
        if domain_scope is None or context_set_name is None:
            from .stubs.context_planner import ContextDrivenPlannerStub

            candidate_names = [
                name
                for name, item in self.catalog["context_sets"].items()
                if item.get("metric_version") in ("v1", "v2")
            ]
            candidates_out: List[Dict[str, Any]] = []
            non_ready_candidates: List[Dict[str, Any]] = []
            distinct_formulas: set[str] = set()
            for cname in candidate_names:
                citem = self.catalog["context_sets"][cname]
                sub_ctx = self.lookup_governed_context(
                    cname,
                    caller_permissions,
                    context_budget_chars=context_budget_chars,
                    all_schema_fields=False,
                    include_join_links=True,
                    domain_scope=citem["domain_scope"],
                )
                c_val: Optional[int] = None
                c_sql: Optional[str] = None
                if sub_ctx.get("status") == "READY_GOVERNED_CONTEXT":
                    c_plan = ContextDrivenPlannerStub.generate_sql(sub_ctx["serialized_text"])
                    c_sql = c_plan["decision"]["sql"]
                    if warehouse_conn is not None:
                        c_val = int(warehouse_conn.execute_dicts(c_sql)[0]["value_minor"])
                else:
                    non_ready_candidates.append(
                        {
                            "context_set": cname,
                            "domain": citem["domain_scope"],
                            "status": sub_ctx.get("status"),
                            "missing_reasons": sub_ctx.get("missing_reasons", []),
                        }
                    )
                distinct_formulas.add(citem["metric_formula"])
                candidates_out.append(
                    {
                        "context_set": cname,
                        "domain": citem["domain_scope"],
                        "metric_id": citem["metric_id"],
                        "formula": citem["metric_formula"],
                        "context_status": sub_ctx.get("status"),
                        "sql": c_sql,
                        "delivered_value_minor": c_val,
                    }
                )
            distinct_values = {
                c["delivered_value_minor"]
                for c in candidates_out
                if c["delivered_value_minor"] is not None
            }
            if non_ready_candidates:
                has_conflict = True
            elif len(distinct_values) >= 2:
                has_conflict = True
            elif warehouse_conn is not None and len(candidates_out) >= 2 and len(distinct_values) == 1:
                has_conflict = False
            else:
                has_conflict = len(distinct_formulas) > 1

            if has_conflict:
                desc = " vs ".join(
                    f"{c['domain']} ({c['metric_id']}={c['delivered_value_minor']})"
                    if c["delivered_value_minor"] is not None
                    else f"{c['domain']} ({c['metric_id']}:{c['context_status']})"
                    for c in candidates_out
                )
                return {
                    "status": "STOPPED_CROSS_DOMAIN_CONFLICT",
                    "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                    "conflict_mode": ConflictModeId.CF1.value,
                    "c3_converged": False,
                    "distinct_formula_count": len(distinct_formulas),
                    "distinct_value_count": len(distinct_values),
                    "non_ready_candidates": non_ready_candidates,
                    "candidates": candidates_out,
                    "missing_reasons": [f"CROSS_DOMAIN_METRIC_CONFLICT: {desc}"],
                }

            # All recalled domains agree on computed outcome / formula -> proceed without clarification
            converged_name = (
                context_set_name
                if (context_set_name and context_set_name in self.catalog["context_sets"])
                else candidate_names[0]
            )
            converged_item = self.catalog["context_sets"][converged_name]
            converged_res = self.lookup_governed_context(
                converged_name,
                caller_permissions,
                context_budget_chars=context_budget_chars,
                all_schema_fields=all_schema_fields,
                include_join_links=include_join_links,
                dropped_anchors=dropped_anchors,
                requested_resources=requested_resources,
                allow_batched_lookup=allow_batched_lookup,
                domain_scope=converged_item["domain_scope"],
                physical_table_columns=physical_table_columns,
                override_formula=override_formula,
            )
            converged_res["c3_converged"] = True
            converged_res["distinct_formula_count"] = len(distinct_formulas)
            converged_res["distinct_value_count"] = len(distinct_values)
            converged_res["candidates"] = candidates_out
            return converged_res

        if context_set_name not in self.catalog["context_sets"]:
            return {
                "status": "STOPPED_MISSING_CONTEXT_SET",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_reasons": [f"UNKNOWN_CONTEXT_SET:{context_set_name}"],
                "context_version": None,
            }

        cs = self.catalog["context_sets"][context_set_name]
        release_id = cs["release_id"]
        metric_version = cs["metric_version"]

        # 10-resource limit check & batched lookup
        batch_info: Dict[str, Any] = {"batch_count": 1, "merged_resource_count": len(cs["required_tables"])}
        if requested_resources is not None:
            single_check = self.lookup_context_single_call(requested_resources)
            if single_check["status"] == "REJECTED_LOOKUP_LIMIT":
                if not allow_batched_lookup:
                    single_check["context_version"] = release_id
                    return single_check
                batches = [
                    list(requested_resources[i : i + self.max_resources])
                    for i in range(0, len(requested_resources), self.max_resources)
                ]
                merged: List[str] = []
                seen = set()
                for b in batches:
                    b_res = self.lookup_context_single_call(b)
                    if b_res["status"] != "LOOKUP_BATCH_OK":
                        return b_res
                    for item in b_res["resources"]:
                        if item not in seen:
                            seen.add(item)
                            merged.append(item)
                batch_info = {
                    "batch_count": len(batches),
                    "batch_sizes": [len(b) for b in batches],
                    "merged_resource_count": len(merged),
                    "merged_resources": merged,
                }

        # IAM permission check per required table
        missing_reasons: List[str] = []
        assembled_entries: Dict[str, Any] = {}
        for req_table in cs["required_tables"]:
            entry = next(
                (e for e in self.catalog["entries"].values() if e["table_name"] == req_table),
                None,
            )
            if entry is None:
                missing_reasons.append(f"MISSING_CATALOG_ENTRY:{req_table}")
                continue
            req_perm = entry["required_permission"]
            if req_perm not in caller_permissions:
                missing_reasons.append(f"PERMISSION_PRUNED:{req_table}(requires {req_perm})")
                continue
            assembled_entries[req_table] = entry

        if missing_reasons:
            return {
                "status": "STOPPED_PERMISSION_PRUNED",
                "stage": TaskLifecycleStage.REJECTED_POLICY.value,
                "missing_reasons": missing_reasons,
                "context_version": release_id,
                "metric_version": metric_version,
            }

        # C5: Structural drift check between overlay column references and live physical DDL
        if physical_table_columns is not None:
            drifted: List[str] = []
            for tname, ent in assembled_entries.items():
                if tname not in physical_table_columns:
                    continue
                actual_cols = set(physical_table_columns[tname])
                overlay_cols = set(ent["aspects"]["schema"]["columns"].keys())
                missing_cols = sorted(overlay_cols - actual_cols)
                if missing_cols:
                    drifted.append(f"{tname}:missing_columns={missing_cols}")
            if drifted:
                return {
                    "status": "STRUCTURAL_DRIFT",
                    "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                    "missing_reasons": [
                        f"STRUCTURAL_DRIFT_DETECTED:{';'.join(drifted)}"
                    ],
                    "context_version": release_id,
                    "metric_version": metric_version,
                    "invalidated_overlays": drifted,
                }

        # C2: Required join link check
        join_link = None
        if cs.get("required_join_link"):
            if not include_join_links:
                missing_reasons.append(
                    f"MISSING_REQUIRED_JOIN_LINK:{cs['required_join_link']}(1:N pre-aggregation rule absent)"
                )
            else:
                join_link = next(
                    (
                        lk
                        for lk in self.catalog["entry_links"]
                        if lk["link_id"].endswith(cs["required_join_link"])
                    ),
                    None,
                )
                if join_link is None:
                    missing_reasons.append(f"MISSING_REQUIRED_JOIN_LINK:{cs['required_join_link']}")
        if missing_reasons:
            return {
                "status": "STOPPED_MISSING_JOIN_CONTRACT",
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_reasons": missing_reasons,
                "context_version": release_id,
                "metric_version": metric_version,
            }

        # Section-based serialization & soft budget truncation (C4)
        sections = self._serialize_sections(
            cs=cs,
            assembled_entries=assembled_entries,
            join_link=join_link,
            all_schema_fields=all_schema_fields,
            dropped_anchors=dropped_anchors,
            override_formula=override_formula,
        )
        trunc_res = self._truncate_by_section(sections, context_budget_chars)
        serialized_text = trunc_res["serialized_text"]

        # Completeness Gate validates presence of all mandatory anchors
        missing_anchors: List[str] = []
        if "ANCHOR_METRIC_FORMULA:" not in serialized_text:
            missing_anchors.append("metric_formula")
        if "ANCHOR_STATUS_FILTER:" not in serialized_text:
            missing_anchors.append("status_filter")
        if "ANCHOR_UNIT:" not in serialized_text:
            missing_anchors.append("unit_minor")
        if cs.get("required_join_link") and "ANCHOR_JOIN_PRE_AGG:" not in serialized_text:
            missing_anchors.append("join_pre_aggregation")

        if missing_anchors:
            status = (
                "STOPPED_BUDGET_TRUNCATED"
                if trunc_res["truncated_sections"]
                else "STOPPED_MISSING_ANCHOR"
            )
            return {
                "status": status,
                "stage": TaskLifecycleStage.WAITING_CLARIFICATION.value,
                "missing_anchors": missing_anchors,
                "included_sections": trunc_res["included_sections"],
                "truncated_sections": trunc_res["truncated_sections"],
                "serialized_length": trunc_res["total_chars_required"],
                "retained_length": trunc_res["retained_chars"],
                "budget_chars": context_budget_chars,
                "serialized_text": serialized_text,
                "missing_reasons": [
                    f"MISSING_MANDATORY_ANCHORS:{','.join(missing_anchors)} "
                    f"(truncated_sections={trunc_res['truncated_sections']})"
                ],
                "context_version": release_id,
                "metric_version": metric_version,
            }

        return {
            "status": "READY_GOVERNED_CONTEXT",
            "stage": TaskLifecycleStage.READY.value,
            "missing_reasons": [],
            "context_version": release_id,
            "metric_id": cs["metric_id"],
            "metric_version": metric_version,
            "metric_formula": override_formula or cs["metric_formula"],
            "approved_join_keys": join_link["join_keys"] if join_link else [],
            "included_sections": trunc_res["included_sections"],
            "truncated_sections": trunc_res["truncated_sections"],
            "serialized_length": trunc_res["total_chars_required"],
            "retained_length": trunc_res["retained_chars"],
            "budget_chars": context_budget_chars,
            "serialized_text": serialized_text,
            "batch_info": batch_info,
        }
