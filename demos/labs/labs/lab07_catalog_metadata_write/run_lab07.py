#!/usr/bin/env python3
"""LAB-07: 目录元数据写入的陷阱 (Catalog Metadata Write Traps).

Aligned with《Google Data Agent 架构解析》Ch03 (3.3.2, 3.3.3, 3.8).
All catalog state is an in-memory [SIMULATED] object inside this module — NOT Knowledge Catalog
and NOT loaded from fixtures/catalog_context_releases.json.
"""

from __future__ import annotations

import argparse
from collections import deque
import copy
from pathlib import Path
import sys
from typing import Any, Deque, Dict, Iterable, List, Optional, Sequence, Set, Tuple

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import canonical_sha256  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    mark_simulated,
    mark_stub,
)
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


ENTRY_ORDERS = "projects/demo/locations/us-central1/entryGroups/custom/entries/orders"
ENTRY_ORDERZ = "projects/demo/locations/us-central1/entryGroups/custom/entries/orderz"
ENTRY_CONCEPT = "projects/demo/locations/us-central1/entryGroups/finance-cs/entries/documents/concepts/net_sales_v2"
ENTRY_TEMPLATE = "projects/demo/locations/us-central1/entryGroups/finance-cs/entries/queryTemplates/vq_net_sales_qoq"

ASPECT_USAGE_CONTRACT = "demo.us-central1.usage-contract"
ASPECT_UNIT_SPEC = "demo.us-central1.unit-spec@Schema.discounted_minor"
ASPECT_CLASSIFICATION_PREFIX = "demo.us-central1.data-classification@Schema.col_"

_INITIAL_USAGE_CONTRACT: Dict[str, str] = {
    "grain": "one_row_per_sales_line",
    "domain_scope": "finance_reporting",
    "rule_ref": "rules/net-sales/v2",
    "evidence_ref": "checks/order-grain/run-17",
}

_DELTA_EVIDENCE_RUN18: Dict[str, str] = {"evidence_ref": "checks/order-grain/run-18"}
_DELTA_DOMAIN_CLOSE: Dict[str, str] = {"domain_scope": "finance_close"}


class ScanCoverageScannerStub:
    """Deterministic [STUB] simulating a partial column-classification scan receipt."""

    @staticmethod
    def scan(coverage: str = "3/50") -> Dict[str, Any]:
        parts = str(coverage).strip().split("/")
        if len(parts) != 2:
            raise ValueError(f"Invalid --scan-coverage format: {coverage!r} (expected e.g. '3/50')")
        visible_n = max(0, int(parts[0]))
        total_n = max(1, int(parts[1]))
        visible_n = min(visible_n, total_n)
        visible_keys = [
            f"{ASPECT_CLASSIFICATION_PREFIX}{i:02d}" for i in range(1, visible_n + 1)
        ]
        full_confirmed = visible_n == total_n
        return mark_stub(
            "ScanCoverageScannerStub",
            {
                "coverage": f"{visible_n}/{total_n}",
                "visible_count": visible_n,
                "total_count": total_n,
                "full_coverage_confirmed": full_confirmed,
                "visible_aspect_keys": visible_keys,
            },
            rule_basis=f"partial_scan_coverage_{visible_n}_of_{total_n}",
        )


class SimulatedCatalogStore:
    """In-memory [SIMULATED] catalog model implementing REST entries.patch semantics.

    Entries intentionally omit etag and ifMatch to match Ch03 3.3.3.
    """

    def __init__(self) -> None:
        self._entries: Dict[str, Dict[str, Any]] = {}

    def seed_orders_entry(self, *, with_classifications: bool = False) -> None:
        aspects: Dict[str, Dict[str, Any]] = {
            ASPECT_USAGE_CONTRACT: {"data": dict(_INITIAL_USAGE_CONTRACT)},
            ASPECT_UNIT_SPEC: {"data": {"unit": "CNY_MINOR_CENTS"}},
        }
        if with_classifications:
            for i in range(1, 51):
                aspects[f"{ASPECT_CLASSIFICATION_PREFIX}{i:02d}"] = {
                    "data": {"classification": "internal"}
                }
        # Deliberately no etag or ifMatch on Entry resource
        self._entries[ENTRY_ORDERS] = {
            "name": ENTRY_ORDERS,
            "entryType": "projects/demo/locations/us-central1/entryTypes/custom-table",
            "aspects": aspects,
        }

    def seed_companion_entries(self) -> None:
        self._entries[ENTRY_CONCEPT] = {
            "name": ENTRY_CONCEPT,
            "entryType": "projects/demo/locations/us-central1/entryTypes/context-concept",
            "aspects": {
                "demo.us-central1.concept-doc": {
                    "data": {
                        "metric_id": "net_sales_v2",
                        "rule_summary": "paid non-test orders minus settled refunds",
                    }
                }
            },
        }
        self._entries[ENTRY_TEMPLATE] = {
            "name": ENTRY_TEMPLATE,
            "entryType": "projects/demo/locations/us-central1/entryTypes/query-template",
            "aspects": {
                "demo.us-central1.query-template": {
                    "data": {
                        "template_id": "vq_net_sales_qoq",
                        "rule_ref": "rules/net-sales/v2",
                    }
                }
            },
        }

    def entry_count(self) -> int:
        return len(self._entries)

    def has_entry(self, name: str) -> bool:
        return name in self._entries

    def get_entry(self, name: str) -> Optional[Dict[str, Any]]:
        if name not in self._entries:
            return None
        return copy.deepcopy(self._entries[name])

    def count_aspects_by_prefix(self, name: str, prefix: str) -> int:
        entry = self._entries.get(name)
        if entry is None:
            return 0
        return sum(1 for k in entry["aspects"] if k.startswith(prefix))

    def get_aspects_by_prefix(self, name: str, prefix: str) -> Dict[str, Dict[str, Any]]:
        entry = self._entries.get(name)
        if entry is None:
            return {}
        return {
            k: copy.deepcopy(v["data"])
            for k, v in sorted(entry["aspects"].items())
            if k.startswith(prefix)
        }

    def patch_entry(
        self,
        name: str,
        *,
        update_mask: Sequence[str],
        aspect_keys: Sequence[str],
        delete_missing_aspects: bool,
        allow_missing: bool,
        aspects_payload: Dict[str, Dict[str, Any]],
        aspect_key_prefix_scope: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Simulate Knowledge Catalog entries.patch full-Aspect.data replacement semantics."""
        if name not in self._entries:
            if not allow_missing:
                return {
                    "ok": False,
                    "reason_code": "NOT_FOUND",
                    "deleted_count": 0,
                    "created_entry": False,
                }
            self._entries[name] = {
                "name": name,
                "entryType": "projects/demo/locations/us-central1/entryTypes/custom-table",
                "aspects": {},
            }
            created = True
        else:
            created = False

        entry = self._entries[name]
        deleted_count = 0
        if "aspects" in update_mask:
            # 1. Replace each provided Aspect.data as a whole map (no server-side deep merge!)
            for key, body in aspects_payload.items():
                if aspect_keys and key not in aspect_keys and (
                    not aspect_key_prefix_scope or not key.startswith(aspect_key_prefix_scope)
                ):
                    continue
                entry["aspects"][key] = {"data": copy.deepcopy(body["data"])}

            # 2. Range deletion when deleteMissingAspects=True
            if delete_missing_aspects:
                to_delete: List[str] = []
                if aspect_key_prefix_scope:
                    for existing_key in entry["aspects"]:
                        if existing_key.startswith(aspect_key_prefix_scope) and existing_key not in aspects_payload:
                            to_delete.append(existing_key)
                else:
                    for req_key in aspect_keys:
                        if req_key in entry["aspects"] and req_key not in aspects_payload:
                            to_delete.append(req_key)
                for del_key in to_delete:
                    del entry["aspects"][del_key]
                    deleted_count += 1

        return {
            "ok": True,
            "reason_code": "CREATED_MISSING" if created else "OK",
            "deleted_count": deleted_count,
            "created_entry": created,
        }


def _governed_merge_patch_aspect(
    store: SimulatedCatalogStore,
    name: str,
    *,
    aspect_key: str,
    delta_data: Dict[str, Any],
    allow_missing: bool = False,
) -> Dict[str, Any]:
    """Read-full -> merge delta in memory -> write full Aspect.data back."""
    existing = store.get_entry(name)
    if existing is None:
        if not allow_missing:
            return {"ok": False, "reason_code": "NOT_FOUND", "deleted_count": 0}
        merged_data = copy.deepcopy(delta_data)
    else:
        cur_aspect = existing["aspects"].get(aspect_key, {}).get("data", {})
        merged_data = copy.deepcopy(cur_aspect)
        merged_data.update(copy.deepcopy(delta_data))

    return store.patch_entry(
        name,
        update_mask=("aspects",),
        aspect_keys=(aspect_key,),
        delete_missing_aspects=False,
        allow_missing=allow_missing,
        aspects_payload={aspect_key: {"data": merged_data}},
    )


def _governed_range_sync(
    store: SimulatedCatalogStore,
    name: str,
    *,
    scan_receipt: Dict[str, Any],
    w_owner: Set[str],
    w_request: Set[str],
    updates_by_key: Dict[str, Dict[str, Any]],
    prefix_scope: str,
) -> Dict[str, Any]:
    """Enforce W_request <= W_owner and downgrade deleteMissingAspects when scan incomplete."""
    if not w_request.issubset(w_owner):
        return {
            "ok": False,
            "reason_code": "WRITE_SET_OUTSIDE_OWNERSHIP",
            "deleted_count": 0,
            "effective_delete_missing": False,
        }

    full_confirmed = bool(scan_receipt["decision"]["full_coverage_confirmed"])
    effective_delete_missing = full_confirmed
    payload = {k: {"data": copy.deepcopy(v)} for k, v in updates_by_key.items()}
    res = store.patch_entry(
        name,
        update_mask=("aspects",),
        aspect_keys=sorted(updates_by_key.keys()),
        delete_missing_aspects=effective_delete_missing,
        allow_missing=False,
        aspects_payload=payload,
        aspect_key_prefix_scope=prefix_scope,
    )
    return {
        **res,
        "effective_delete_missing": effective_delete_missing,
    }


class SingleWriterAspectQueue:
    """Serializes delta updates per (entry, aspect_type, path) without replaying stale full payloads."""

    def __init__(self, store: SimulatedCatalogStore) -> None:
        self.store = store
        self._queues: Dict[Tuple[str, str, str], Deque[Dict[str, Any]]] = {}

    def enqueue_delta(
        self,
        entry_name: str,
        aspect_type: str,
        path: str,
        delta_data: Dict[str, Any],
    ) -> None:
        key = (entry_name, aspect_type, path)
        self._queues.setdefault(key, deque()).append(copy.deepcopy(delta_data))

    def drain(self, entry_name: str, aspect_type: str, path: str) -> int:
        key = (entry_name, aspect_type, path)
        q = self._queues.get(key, deque())
        full_aspect_key = f"{aspect_type}{path}" if path else aspect_type
        applied = 0
        while q:
            delta = q.popleft()
            res = _governed_merge_patch_aspect(
                self.store,
                entry_name,
                aspect_key=full_aspect_key,
                delta_data=delta,
                allow_missing=False,
            )
            if res["ok"]:
                applied += 1
        return applied


def _run_concurrency_pair(
    *,
    num_writers: int,
    use_queue: bool,
) -> Dict[str, Any]:
    store = SimulatedCatalogStore()
    store.seed_orders_entry(with_classifications=False)

    # Both A and B read the exact same initial Aspect.data snapshot
    read_a = store.get_entry(ENTRY_ORDERS)["aspects"][ASPECT_USAGE_CONTRACT]["data"]
    read_b = store.get_entry(ENTRY_ORDERS)["aspects"][ASPECT_USAGE_CONTRACT]["data"]

    deltas: List[Dict[str, str]] = [_DELTA_EVIDENCE_RUN18, _DELTA_DOMAIN_CLOSE]
    for idx in range(2, max(2, int(num_writers))):
        deltas.append({f"extra_writer_{idx + 1}": f"v{idx + 1}"})

    if not use_queue:
        # Baseline: A writes stale_read_A + delta_A, then B writes stale_read_B + delta_B -> B overwrites A
        for w_idx, delta in enumerate(deltas):
            base_read = read_a if w_idx == 0 else read_b
            payload = dict(base_read)
            payload.update(delta)
            store.patch_entry(
                ENTRY_ORDERS,
                update_mask=("aspects",),
                aspect_keys=(ASPECT_USAGE_CONTRACT,),
                delete_missing_aspects=False,
                allow_missing=False,
                aspects_payload={ASPECT_USAGE_CONTRACT: {"data": payload}},
            )
    else:
        queue = SingleWriterAspectQueue(store)
        for delta in deltas:
            queue.enqueue_delta(ENTRY_ORDERS, ASPECT_USAGE_CONTRACT, "", delta)
        queue.drain(ENTRY_ORDERS, ASPECT_USAGE_CONTRACT, "")

    final_entry = store.get_entry(ENTRY_ORDERS)
    final_data = dict(final_entry["aspects"][ASPECT_USAGE_CONTRACT]["data"])
    return {
        "writer_count": len(deltas),
        "final_usage_contract": final_data,
        "lost_a_update": final_data.get("evidence_ref") != "checks/order-grain/run-18",
    }


class Lab07CatalogMetadataWrite(BaseLab):
    """LAB-07: In-memory Knowledge Catalog metadata PATCH semantics, ownership & concurrency traps."""

    lab_id = "LAB-07"
    title = "目录元数据写入的陷阱 (Catalog Metadata Write Traps)"
    folder_name = "lab07_catalog_metadata_write"
    book_chapters = ("Ch03",)
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--scan-coverage",
            default="3/50",
            help="Scan coverage string k/n for Segment 2 interactive run (default: 3/50)",
        )
        parser.add_argument(
            "--allow-missing",
            action=argparse.BooleanOptionalAction,
            default=False,
            help="Set allowMissing=true for ghost entry interactive run (default: False)",
        )
        parser.add_argument(
            "--concurrent-writers",
            type=int,
            default=2,
            help="Number of concurrent read-modify-write writers (default: 2)",
        )

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        # Segment 1 baseline: whole-Aspect replacement wipes grain, domain_scope, rule_ref
        store1 = SimulatedCatalogStore()
        store1.seed_orders_entry(with_classifications=False)
        store1.patch_entry(
            ENTRY_ORDERS,
            update_mask=("aspects",),
            aspect_keys=(ASPECT_USAGE_CONTRACT,),
            delete_missing_aspects=False,
            allow_missing=False,
            aspects_payload={ASPECT_USAGE_CONTRACT: {"data": dict(_DELTA_EVIDENCE_RUN18)}},
        )
        entry1_after = store1.get_entry(ENTRY_ORDERS)
        uc1_after = dict(entry1_after["aspects"][ASPECT_USAGE_CONTRACT]["data"])
        unit_spec_count1 = store1.count_aspects_by_prefix(ENTRY_ORDERS, ASPECT_UNIT_SPEC)

        self.check("seg1_base_usage_contract_key_count", len(uc1_after), 1)
        self.check("seg1_base_only_evidence_ref", list(uc1_after.keys()), ["evidence_ref"])
        self.check("seg1_base_evidence_ref_value", uc1_after.get("evidence_ref"), "checks/order-grain/run-18")
        self.check("seg1_base_unit_spec_count", unit_spec_count1, 1)

        # Segment 2 baseline: 3/50 partial scan with deleteMissingAspects=true deletes 47 tags
        store2 = SimulatedCatalogStore()
        store2.seed_orders_entry(with_classifications=True)
        cls_before_count = store2.count_aspects_by_prefix(ENTRY_ORDERS, ASPECT_CLASSIFICATION_PREFIX)
        scan_stub = ScanCoverageScannerStub.scan("3/50")
        partial_payload = {
            k: {"data": {"classification": "restricted"}}
            for k in scan_stub["decision"]["visible_aspect_keys"]
        }
        res2 = store2.patch_entry(
            ENTRY_ORDERS,
            update_mask=("aspects",),
            aspect_keys=tuple(partial_payload.keys()),
            delete_missing_aspects=True,
            allow_missing=False,
            aspects_payload=partial_payload,
            aspect_key_prefix_scope=ASPECT_CLASSIFICATION_PREFIX,
        )
        cls2_after = store2.get_aspects_by_prefix(ENTRY_ORDERS, ASPECT_CLASSIFICATION_PREFIX)
        restricted2_count = sum(1 for v in cls2_after.values() if v.get("classification") == "restricted")

        self.check("seg2_base_cls_before_50", cls_before_count, 50)
        self.check("seg2_base_cls_remaining_3", len(cls2_after), 3)
        self.check("seg2_base_cls_restricted_3", restricted2_count, 3)
        self.check("seg2_base_cls_deleted_47", res2["deleted_count"], 47)

        # Segment 3 baseline: typo path orderz + allowMissing=true creates ghost entry (total=2)
        store3 = SimulatedCatalogStore()
        store3.seed_orders_entry(with_classifications=False)
        res3 = store3.patch_entry(
            ENTRY_ORDERZ,
            update_mask=("aspects",),
            aspect_keys=(ASPECT_USAGE_CONTRACT,),
            delete_missing_aspects=False,
            allow_missing=True,
            aspects_payload={ASPECT_USAGE_CONTRACT: {"data": dict(_DELTA_EVIDENCE_RUN18)}},
        )
        orders3_uc = dict(store3.get_entry(ENTRY_ORDERS)["aspects"][ASPECT_USAGE_CONTRACT]["data"])

        self.check("seg3_base_no_not_found", res3["reason_code"] != "NOT_FOUND", True)
        self.check("seg3_base_entry_count_2", store3.entry_count(), 2)
        self.check("seg3_base_orderz_exists", store3.has_entry(ENTRY_ORDERZ), True)
        self.check("seg3_base_orders_unchanged", orders3_uc, _INITIAL_USAGE_CONTRACT)

        # Segment 4 baseline: concurrent read-modify-write without etag -> B overwrites A
        conc_base = _run_concurrency_pair(num_writers=2, use_queue=False)
        uc4 = conc_base["final_usage_contract"]
        self.check("seg4_base_domain_scope_close", uc4.get("domain_scope"), "finance_close")
        self.check("seg4_base_evidence_lost_run17", uc4.get("evidence_ref"), "checks/order-grain/run-17")
        self.check("seg4_base_grain_preserved", uc4.get("grain"), "one_row_per_sales_line")
        self.check("seg4_base_rule_ref_preserved", uc4.get("rule_ref"), "rules/net-sales/v2")

        return {
            "partial_field_replacement": mark_simulated(
                "baseline_partial_replacement_catalog",
                {
                    "usage_contract": uc1_after,
                    "usage_contract_key_count": len(uc1_after),
                    "unit_spec_count": unit_spec_count1,
                },
            ),
            "range_deletion_unsafe": mark_simulated(
                "baseline_range_deletion_catalog",
                {
                    "scan_stub": scan_stub,
                    "remaining_classification_count": len(cls2_after),
                    "restricted_count": restricted2_count,
                    "deleted_count": res2["deleted_count"],
                },
            ),
            "ghost_entry_created": mark_simulated(
                "baseline_ghost_entry_catalog",
                {
                    "reason_code": res3["reason_code"],
                    "entry_count": store3.entry_count(),
                    "orderz_exists": store3.has_entry(ENTRY_ORDERZ),
                    "orders_usage_contract": orders3_uc,
                },
            ),
            "concurrent_lost_update": mark_simulated(
                "baseline_concurrent_rmw_catalog",
                conc_base,
            ),
            "summary": (
                f"整份替换后契约只剩 {len(uc1_after)} 键；"
                f"范围删除后分类标签剩 {len(cls2_after)} 条（删 {res2['deleted_count']} 条）；"
                f"allowMissing=true 造出幽灵条目后共 {store3.entry_count()} 条；"
                f"并发覆写后 evidence_ref 退回 {uc4.get('evidence_ref')}"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        # Segment 1 mechanism: read-full -> merge in memory -> write-full
        store1 = SimulatedCatalogStore()
        store1.seed_orders_entry(with_classifications=False)
        _governed_merge_patch_aspect(
            store1,
            ENTRY_ORDERS,
            aspect_key=ASPECT_USAGE_CONTRACT,
            delta_data=_DELTA_EVIDENCE_RUN18,
        )
        entry1_after = store1.get_entry(ENTRY_ORDERS)
        uc1_after = dict(entry1_after["aspects"][ASPECT_USAGE_CONTRACT]["data"])
        unit_spec_after = dict(entry1_after["aspects"][ASPECT_UNIT_SPEC]["data"])
        unit_spec_count1 = store1.count_aspects_by_prefix(ENTRY_ORDERS, ASPECT_UNIT_SPEC)

        self.check("seg1_mech_usage_contract_key_count", len(uc1_after), 4)
        self.check("seg1_mech_grain", uc1_after.get("grain"), "one_row_per_sales_line")
        self.check("seg1_mech_domain_scope", uc1_after.get("domain_scope"), "finance_reporting")
        self.check("seg1_mech_rule_ref", uc1_after.get("rule_ref"), "rules/net-sales/v2")
        self.check("seg1_mech_evidence_ref", uc1_after.get("evidence_ref"), "checks/order-grain/run-18")
        self.check("seg1_mech_unit_spec_count", unit_spec_count1, 1)
        self.check("seg1_mech_unit_spec_val", unit_spec_after.get("unit"), "CNY_MINOR_CENTS")

        # Segment 2A mechanism: downgrade deleteMissingAspects=false on incomplete scan
        store2a = SimulatedCatalogStore()
        store2a.seed_orders_entry(with_classifications=True)
        scan_stub = ScanCoverageScannerStub.scan("3/50")
        w_owner_cls = {f"{ASPECT_CLASSIFICATION_PREFIX}{i:02d}" for i in range(1, 51)}
        visible_keys = list(scan_stub["decision"]["visible_aspect_keys"])
        updates_2a = {k: {"classification": "restricted"} for k in visible_keys}
        res2a = _governed_range_sync(
            store2a,
            ENTRY_ORDERS,
            scan_receipt=scan_stub,
            w_owner=w_owner_cls,
            w_request=set(visible_keys),
            updates_by_key=updates_2a,
            prefix_scope=ASPECT_CLASSIFICATION_PREFIX,
        )
        cls2a_after = store2a.get_aspects_by_prefix(ENTRY_ORDERS, ASPECT_CLASSIFICATION_PREFIX)
        restricted_2a = sum(1 for v in cls2a_after.values() if v.get("classification") == "restricted")
        internal_2a = sum(1 for v in cls2a_after.values() if v.get("classification") == "internal")

        self.check("seg2_mech_effective_delete_false", res2a["effective_delete_missing"], False)
        self.check("seg2_mech_cls_remaining_50", len(cls2a_after), 50)
        self.check("seg2_mech_cls_restricted_3", restricted_2a, 3)
        self.check("seg2_mech_cls_internal_47", internal_2a, 47)

        # Segment 2B mechanism: ownership rejection WRITE_SET_OUTSIDE_OWNERSHIP
        store2b = SimulatedCatalogStore()
        store2b.seed_orders_entry(with_classifications=True)
        w_request_outside = set(w_owner_cls) | {ASPECT_USAGE_CONTRACT}
        res2b = _governed_range_sync(
            store2b,
            ENTRY_ORDERS,
            scan_receipt=ScanCoverageScannerStub.scan("50/50"),
            w_owner=w_owner_cls,
            w_request=w_request_outside,
            updates_by_key=updates_2a,
            prefix_scope=ASPECT_CLASSIFICATION_PREFIX,
        )
        cls2b_after = store2b.get_aspects_by_prefix(ENTRY_ORDERS, ASPECT_CLASSIFICATION_PREFIX)
        internal_2b = sum(1 for v in cls2b_after.values() if v.get("classification") == "internal")
        uc2b_after = dict(store2b.get_entry(ENTRY_ORDERS)["aspects"][ASPECT_USAGE_CONTRACT]["data"])

        self.check("seg2_mech_ownership_rejected", res2b["ok"], False)
        self.check("seg2_mech_ownership_code", res2b["reason_code"], "WRITE_SET_OUTSIDE_OWNERSHIP")
        self.check("seg2_mech_ownership_deleted_0", res2b["deleted_count"], 0)
        self.check("seg2_mech_ownership_cls_50", len(cls2b_after), 50)
        self.check("seg2_mech_ownership_cls_all_internal", internal_2b, 50)
        self.check("seg2_mech_ownership_uc_intact", uc2b_after, _INITIAL_USAGE_CONTRACT)

        # Segment 3 mechanism: allowMissing=false -> NOT_FOUND, count=1, no orderz
        store3 = SimulatedCatalogStore()
        store3.seed_orders_entry(with_classifications=False)
        res3 = store3.patch_entry(
            ENTRY_ORDERZ,
            update_mask=("aspects",),
            aspect_keys=(ASPECT_USAGE_CONTRACT,),
            delete_missing_aspects=False,
            allow_missing=False,
            aspects_payload={ASPECT_USAGE_CONTRACT: {"data": dict(_DELTA_EVIDENCE_RUN18)}},
        )
        self.check("seg3_mech_not_found", res3["reason_code"], "NOT_FOUND")
        self.check("seg3_mech_entry_count_1", store3.entry_count(), 1)
        self.check("seg3_mech_no_orderz", store3.has_entry(ENTRY_ORDERZ), False)

        # Segment 4 mechanism: single-writer delta queue preserves both A and B updates
        conc_mech = _run_concurrency_pair(num_writers=2, use_queue=True)
        uc4 = conc_mech["final_usage_contract"]
        self.check("seg4_mech_key_count_4", len(uc4), 4)
        self.check("seg4_mech_domain_scope_close", uc4.get("domain_scope"), "finance_close")
        self.check("seg4_mech_evidence_run18", uc4.get("evidence_ref"), "checks/order-grain/run-18")
        self.check("seg4_mech_grain_initial", uc4.get("grain"), "one_row_per_sales_line")
        self.check("seg4_mech_rule_ref_initial", uc4.get("rule_ref"), "rules/net-sales/v2")

        interactive_res = self._run_interactive_cli(ctx)

        return {
            "read_merge_write": mark_simulated(
                "mechanism_read_merge_write_catalog",
                {
                    "usage_contract": uc1_after,
                    "usage_contract_key_count": len(uc1_after),
                    "unit_spec_count": unit_spec_count1,
                    "unit_spec": unit_spec_after,
                },
            ),
            "safe_range_and_ownership": mark_simulated(
                "mechanism_range_ownership_catalog",
                {
                    "downgraded_delete_missing": res2a["effective_delete_missing"],
                    "remaining_classification_count": len(cls2a_after),
                    "restricted_count": restricted_2a,
                    "internal_count": internal_2a,
                    "ownership_rejection": res2b,
                    "ownership_internal_count": internal_2b,
                    "ownership_usage_contract": uc2b_after,
                },
            ),
            "allow_missing_false": mark_simulated(
                "mechanism_allow_missing_false_catalog",
                {
                    "reason_code": res3["reason_code"],
                    "entry_count": store3.entry_count(),
                    "orderz_exists": store3.has_entry(ENTRY_ORDERZ),
                },
            ),
            "single_writer_delta_queue": mark_simulated(
                "mechanism_single_writer_queue_catalog",
                conc_mech,
            ),
            "interactive_cli_run": interactive_res,
            "summary": (
                f"读改写合并保留 {len(uc1_after)} 键；"
                f"覆盖不全降级后保留 {len(cls2a_after)} 条分类且越权写集拒以 {res2b['reason_code']}；"
                f"allowMissing=false 报 {res3['reason_code']} 保持 {store3.entry_count()} 条；"
                f"单写者增量队列同时保留 {uc4.get('domain_scope')} 与 {uc4.get('evidence_ref')}"
            ),
        }

    def _run_interactive_cli(self, ctx: LabContext) -> Dict[str, Any]:
        coverage = str(ctx.args.scan_coverage)
        allow_missing = bool(ctx.args.allow_missing)
        concurrent_writers = max(2, int(ctx.args.concurrent_writers))

        # 1. --scan-coverage
        scan_stub = ScanCoverageScannerStub.scan(coverage)
        visible_keys = list(scan_stub["decision"]["visible_aspect_keys"])
        partial_payload = {k: {"data": {"classification": "restricted"}} for k in visible_keys}

        cli_base_s2 = SimulatedCatalogStore()
        cli_base_s2.seed_orders_entry(with_classifications=True)
        cli_base_s2.patch_entry(
            ENTRY_ORDERS,
            update_mask=("aspects",),
            aspect_keys=tuple(visible_keys),
            delete_missing_aspects=True,
            allow_missing=False,
            aspects_payload=partial_payload,
            aspect_key_prefix_scope=ASPECT_CLASSIFICATION_PREFIX,
        )
        base_rem = cli_base_s2.count_aspects_by_prefix(ENTRY_ORDERS, ASPECT_CLASSIFICATION_PREFIX)

        cli_mech_s2 = SimulatedCatalogStore()
        cli_mech_s2.seed_orders_entry(with_classifications=True)
        w_owner_cls = {f"{ASPECT_CLASSIFICATION_PREFIX}{i:02d}" for i in range(1, 51)}
        _governed_range_sync(
            cli_mech_s2,
            ENTRY_ORDERS,
            scan_receipt=scan_stub,
            w_owner=w_owner_cls,
            w_request=set(visible_keys),
            updates_by_key={k: {"classification": "restricted"} for k in visible_keys},
            prefix_scope=ASPECT_CLASSIFICATION_PREFIX,
        )
        mech_after_2 = cli_mech_s2.get_aspects_by_prefix(ENTRY_ORDERS, ASPECT_CLASSIFICATION_PREFIX)
        mech_restricted = sum(1 for v in mech_after_2.values() if v.get("classification") == "restricted")

        # 2. --allow-missing
        cli_s3 = SimulatedCatalogStore()
        cli_s3.seed_orders_entry(with_classifications=False)
        res_s3 = cli_s3.patch_entry(
            ENTRY_ORDERZ,
            update_mask=("aspects",),
            aspect_keys=(ASPECT_USAGE_CONTRACT,),
            delete_missing_aspects=False,
            allow_missing=allow_missing,
            aspects_payload={ASPECT_USAGE_CONTRACT: {"data": dict(_DELTA_EVIDENCE_RUN18)}},
        )

        # 3. --concurrent-writers
        cli_conc_base = _run_concurrency_pair(num_writers=concurrent_writers, use_queue=False)
        cli_conc_mech = _run_concurrency_pair(num_writers=concurrent_writers, use_queue=True)

        return {
            "args": {
                "scan_coverage": coverage,
                "allow_missing": allow_missing,
                "concurrent_writers": concurrent_writers,
            },
            "scan_coverage_result": {
                "visible_count": scan_stub["decision"]["visible_count"],
                "baseline_remaining_count": base_rem,
                "mechanism_remaining_count": len(mech_after_2),
                "mechanism_restricted_count": mech_restricted,
            },
            "allow_missing_result": {
                "reason_code": res_s3["reason_code"],
                "entry_count": cli_s3.entry_count(),
                "orderz_exists": cli_s3.has_entry(ENTRY_ORDERZ),
            },
            "concurrency_result": {
                "baseline_usage_contract": cli_conc_base["final_usage_contract"],
                "mechanism_usage_contract": cli_conc_mech["final_usage_contract"],
            },
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        # Segment 5 boundary: patching orders alone leaves concept and query template unchanged
        store = SimulatedCatalogStore()
        store.seed_orders_entry(with_classifications=False)
        store.seed_companion_entries()

        tracked = (ENTRY_CONCEPT, ENTRY_ORDERS, ENTRY_TEMPLATE)
        hashes_before = {name: canonical_sha256(store.get_entry(name)) for name in tracked}

        patch_res = _governed_merge_patch_aspect(
            store,
            ENTRY_ORDERS,
            aspect_key=ASPECT_USAGE_CONTRACT,
            delta_data=_DELTA_EVIDENCE_RUN18,
        )
        hashes_after = {name: canonical_sha256(store.get_entry(name)) for name in tracked}

        changed_object_count = sum(1 for name in tracked if hashes_after[name] != hashes_before[name])
        concept_unchanged = hashes_after[ENTRY_CONCEPT] == hashes_before[ENTRY_CONCEPT]
        template_unchanged = hashes_after[ENTRY_TEMPLATE] == hashes_before[ENTRY_TEMPLATE]
        companion_consistent = concept_unchanged and template_unchanged and changed_object_count == len(tracked)

        self.check("seg5_bnd_patch_ok", patch_res["ok"], True)
        self.check("seg5_bnd_concept_hash_unchanged", concept_unchanged, True)
        self.check("seg5_bnd_template_hash_unchanged", template_unchanged, True)
        self.check("seg5_bnd_changed_object_count_1", changed_object_count, 1)
        self.check("seg5_bnd_companion_consistent_false", companion_consistent, False)

        return {
            "single_object_patch_boundary": mark_simulated(
                "boundary_three_entry_bundle",
                {
                    "tracked_entries": list(tracked),
                    "hashes_before": hashes_before,
                    "hashes_after": hashes_after,
                    "concept_hash_unchanged": concept_unchanged,
                    "template_hash_unchanged": template_unchanged,
                    "changed_object_count": changed_object_count,
                    "companion_consistent": companion_consistent,
                },
            )
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        b_uc = baseline_res["partial_field_replacement"]["value"]["usage_contract_key_count"]
        m_uc = mechanism_res["read_merge_write"]["value"]["usage_contract_key_count"]
        b_cls = baseline_res["range_deletion_unsafe"]["value"]["remaining_classification_count"]
        m_cls = mechanism_res["safe_range_and_ownership"]["value"]["remaining_classification_count"]
        b_ent = baseline_res["ghost_entry_created"]["value"]["entry_count"]
        m_ent = mechanism_res["allow_missing_false"]["value"]["entry_count"]
        b_ev = baseline_res["concurrent_lost_update"]["value"]["final_usage_contract"].get("evidence_ref")
        m_ev = mechanism_res["single_writer_delta_queue"]["value"]["final_usage_contract"].get("evidence_ref")
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"契约键数 {b_uc} vs {m_uc}；"
                f"分类标签 {b_cls} vs {m_cls}；"
                f"条目数 {b_ent} vs {m_ent}；"
                f"并发后 evidence_ref {b_ev} vs {m_ev}"
            ),
            "cause": (
                "REST entries.patch 对 Aspect.data 做整份替换、allowMissing=true 静默新建幽灵条目、"
                "且 Entry 无 etag/跨条目事务；需先读全量合并、校验 W_request<=W_owner、"
                "扫描不全降级 deleteMissingAspects 并以单写者队列按增量合并"
            ),
        }

    def evidence_annotations(
        self,
        ctx: LabContext,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        return [
            ClaimAnnotation(
                claim_id="LAB07-C1",
                statement="entries.patch 对 Aspect.data 做整份替换且 allowMissing=true 会创建幽灵条目，治理网关须先读合并并锁定 allowMissing=false。",
                support_type=EvidenceSupportType.G1,
                book_section="Ch03 3.3.2",
                local_verification_anchor="baseline vs mechanism partial_field_replacement & allow_missing",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB07-C2",
                statement="扫描不全时禁用 deleteMissingAspects 并校验 W_request <= W_owner，可防止 47 条分类标签被误删或跨 Aspect 越权。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch03 3.3.3",
                local_verification_anchor="mechanism.safe_range_and_ownership",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB07-C3",
                statement="Entry 资源无 etag/ifMatch 时并行读改写发生更新丢失；同一 (entry, aspect_type, path) 走单写者增量队列且多条目配套须靠外部发布清单。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch03 3.3.3, 3.8",
                local_verification_anchor="mechanism.single_writer_delta_queue & boundaries",
            ).to_dict(),
        ]


def main() -> int:
    return Lab07CatalogMetadataWrite.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
