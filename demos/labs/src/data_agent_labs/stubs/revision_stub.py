"""Deterministic rule stubs for LAB-06 baseline overwrite and restatement routing ([STUB])."""

from __future__ import annotations

from typing import Any, Dict

from ..contracts import TaskContract, mark_stub


class NaiveOverwriteStorageStub:
    """Simulates a naive mutable warehouse + report table that overwrites history in place.

    Reproduces baseline failure: after mutating S0 -> S1 in place and running SQL UPDATE
    on the mutable report row, replaying r1 returns 23000 instead of 25000.
    """

    @staticmethod
    def plan_overwrite_actions() -> Dict[str, Any]:
        return mark_stub(
            "NaiveOverwriteStorageStub",
            {
                "write_mode": "IN_PLACE_UPDATE",
                "preserves_prior_snapshot": False,
                "preserves_prior_report": False,
            },
            rule_basis="Naive ETL/reporting overwrites both source snapshot and report row via UPDATE",
        )


class RestatementCoordinatorStub:
    """Deterministically classifies whether a value delta came from data, definition, or both."""

    @staticmethod
    def classify_evolution(
        *,
        contract_before: TaskContract,
        contract_after: TaskContract,
        snapshot_before: str,
        snapshot_after: str,
    ) -> Dict[str, Any]:
        def_changed = (
            contract_before.metric_id != contract_after.metric_id
            or contract_before.definition_version != contract_after.definition_version
            or contract_before.semantic_release_id != contract_after.semantic_release_id
        )
        snap_changed = snapshot_before != snapshot_after

        if def_changed and snap_changed:
            cause = "MIXED_CAUSE"
            basis = "Both semantic release/definition and physical snapshot changed"
        elif snap_changed:
            cause = "LATE_REFUND_INGESTION"
            basis = "Definition locked; only physical snapshot evolved (S0 -> S1)"
        elif def_changed:
            cause = "METRIC_DEFINITION_UPGRADE"
            basis = "Snapshot locked; only semantic definition upgraded (v1 -> v2)"
        else:
            cause = "NO_CHANGE"
            basis = "Neither definition nor snapshot changed"

        return mark_stub(
            "RestatementCoordinatorStub",
            {"revision_reason_code": cause, "def_changed": def_changed, "snap_changed": snap_changed},
            rule_basis=basis,
        )
