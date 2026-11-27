"""Shared contracts, state enums, and evidence/simulation tagging primitives."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from .benchmarks import canonical_sha256


class EvidenceSupportType(str, Enum):
    """Five-level evidence classification (Front Matter 0.1)."""

    G1 = "G1_OFFICIAL_CONTRACT"
    G2 = "G2_RELEASE_NOTE_OPEN_SPEC"
    X1 = "X1_LOCAL_EMPIRICAL_CHECK"
    D1 = "D1_REFERENCE_ARCHITECTURE"
    U = "U_UNVERIFIED_CLOUD_INTERNAL"


class TaskLifecycleStage(str, Enum):
    """Single-task execution lifecycle stage (Ch06, Ch08)."""

    CREATED = "CREATED"
    WAITING_CLARIFICATION = "WAITING_CLARIFICATION"
    READY = "READY"
    RUNNING = "RUNNING"
    TRANSPORT_INTERRUPTED = "TRANSPORT_INTERRUPTED"
    RECONCILING = "RECONCILING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    ABORTED_BUDGET = "ABORTED_BUDGET"
    RETRY_EXHAUSTED = "RETRY_EXHAUSTED"
    REJECTED_POLICY = "REJECTED_POLICY"
    FAILED_SEMANTICS = "FAILED_SEMANTICS"
    DATA_READINESS_GATE = "DATA_READINESS_GATE"


class ReleaseLineageStatus(str, Enum):
    """Cross-task deliverable release lineage status (Ch09, Ch14)."""

    UNRELEASED = "UNRELEASED"
    PRELIMINARY_RELEASED = "PRELIMINARY_RELEASED"
    FORMAL_RELEASED = "FORMAL_RELEASED"
    SUPERSEDED = "SUPERSEDED"
    RESTATED = "RESTATED"
    HOLD_FOR_REVIEW = "HOLD_FOR_REVIEW"


class ReadinessState(str, Enum):
    """Five-State Data Readiness Gate (Ch14 Table 14-3)."""

    READY = "READY"
    INCOMPLETE = "INCOMPLETE"
    UNKNOWN = "UNKNOWN"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    EVIDENCE_MISMATCH = "EVIDENCE_MISMATCH"


class HumanGateId(str, Enum):
    """Human approval gates HG1-HG4 (renamed per Appendix A to avoid G1/G2 clash)."""

    HG1 = "HG1_SCOPE_CLARIFICATION"
    HG2 = "HG2_CHANGE_APPROVAL"
    HG3 = "HG3_EGRESS_APPROVAL"
    HG4 = "HG4_RESTATEMENT_SIGN_OFF"


class ConflictModeId(str, Enum):
    """Semantic conflict modes CF1-CF4 (renamed per Appendix A to avoid D1 clash)."""

    CF1 = "CF1_CROSS_DOMAIN_METRIC_CONFLICT"
    CF2 = "CF2_VERSION_SKEW"
    CF3 = "CF3_GRAIN_MISMATCH"
    CF4 = "CF4_ENTITY_AMBIGUITY"


def mark_simulated(
    label: str,
    value: Any,
    *,
    unit: Optional[str] = None,
    note: Optional[str] = None,
) -> Dict[str, Any]:
    """Wrap any simulated quantity (bytes, cost, latency, API shape) with [SIMULATED]."""
    payload: Dict[str, Any] = {
        "marker": "[SIMULATED]",
        "label": f"[SIMULATED] {label}",
        "value": value,
    }
    if unit is not None:
        payload["unit"] = unit
    if note is not None:
        payload["note"] = note
    return payload


def mark_stub(
    stub_class_name: str,
    decision: Any,
    *,
    rule_basis: Optional[str] = None,
) -> Dict[str, Any]:
    """Wrap deterministic rule-stub output with [STUB]."""
    if not stub_class_name.endswith("Stub"):
        raise ValueError(f"Rule stub class name must end with 'Stub', got {stub_class_name!r}")
    payload: Dict[str, Any] = {
        "marker": "[STUB]",
        "stub": f"[STUB] {stub_class_name}",
        "decision": decision,
    }
    if rule_basis is not None:
        payload["rule_basis"] = rule_basis
    return payload


@dataclass
class TaskContract:
    """Explicit TaskContract separating business intent from chat messages (Ch01, Ch06)."""

    task_id: str
    question: str
    domain_scope: str = "finance_reporting"
    metric_id: str = "net_sales_v2"
    definition_version: str = "v2"
    analysis_basis: str = "RESTATED_CURRENT"
    report_period: str = "[2026-07-01, 2026-10-01)"
    start_date: str = "2026-07-01"
    end_date: str = "2026-10-01"
    principal: str = "role:finance_analyst"
    region_scope: Optional[str] = None
    delivery_tier: str = "FORMAL_REPORTING"
    authorized_write_set: List[str] = field(default_factory=list)
    sim_budget_tokens: int = 4000
    sim_budget_bytes: int = 10_000_000
    semantic_release_id: str = "finance-ctx-20261108-r2"
    revision_no: int = 1

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)

    @property
    def contract_hash(self) -> str:
        return canonical_sha256(self.to_dict())


@dataclass
class ClaimAnnotation:
    """Explicit evidence classification tag attached to experiment conclusions."""

    claim_id: str
    statement: str
    support_type: EvidenceSupportType
    book_section: str
    local_verification_anchor: str

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["support_type"] = self.support_type.value
        return d
