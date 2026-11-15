"""
Shared Contracts, State Enums, and Evidence Tagging Primitives.

Aligned with《Google Data Agent 架构解析》:
- Evidence Tags: [G1], [G2], [X1], [D1], [U] (Front Matter 0.1)
- TaskContract & TaskLifecycleStage vs ReleaseLineageStatus (Ch01 1.5, Ch06 6.2, Ch08 8.1.2, Ch14 14.1.3)
- Five-State Data Readiness Gate (Ch14 14.3.2)
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
from typing import Any, Dict, List, Optional


class EvidenceSupportType(str, Enum):
    """Book five-level evidence classification (Front Matter 0.1)."""
    G1 = "G1_OFFICIAL_CONTRACT"        # Google Cloud official API/IAM/schema contract
    G2 = "G2_RELEASE_NOTE_OPEN_SPEC"   # Release notes / open-source repo / protocol spec
    X1 = "X1_LOCAL_EMPIRICAL_CHECK"    # Local empirical engine comparison (DuckDB/SQLite/Wren)
    D1 = "D1_REFERENCE_ARCHITECTURE"   # Author reference architecture & control plane design
    U = "U_UNVERIFIED_CLOUD_INTERNAL"  # Unverified vendor internal mechanics / pending cloud test


class TaskLifecycleStage(str, Enum):
    """Single-task execution lifecycle stage (Ch06 6.1.2, Ch08 8.1.2, R1-04)."""
    CREATED = "CREATED"
    WAITING_CLARIFICATION = "WAITING_CLARIFICATION"
    READY = "READY"
    RUNNING = "RUNNING"
    TRANSPORT_INTERRUPTED = "TRANSPORT_INTERRUPTED"
    RECONCILING = "RECONCILING"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"
    ABORTED_BUDGET = "ABORTED_BUDGET"
    REJECTED_POLICY = "REJECTED_POLICY"
    FAILED_SEMANTICS = "FAILED_SEMANTICS"
    DATA_READINESS_GATE = "DATA_READINESS_GATE"


class ReleaseLineageStatus(str, Enum):
    """Cross-task deliverable release lineage status (Ch09 9.3.2, Ch14 14.1.3, R1-04)."""
    UNRELEASED = "UNRELEASED"
    PRELIMINARY_RELEASED = "PRELIMINARY_RELEASED"
    FORMAL_RELEASED = "FORMAL_RELEASED"
    SUPERSEDED = "SUPERSEDED"
    RESTATED = "RESTATED"
    HOLD_FOR_REVIEW = "HOLD_FOR_REVIEW"


class ReadinessState(str, Enum):
    """Five-State Data Readiness Gate (Ch14 14.3.2 Table 14-3)."""
    READY = "READY"
    INCOMPLETE = "INCOMPLETE"
    UNKNOWN = "UNKNOWN"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    EVIDENCE_MISMATCH = "EVIDENCE_MISMATCH"


def canonical_sha256(obj: Any) -> str:
    """Compute deterministic SHA-256 over canonical JSON representation."""
    if dataclasses.is_dataclass(obj):
        payload = dataclasses.asdict(obj)
    else:
        payload = obj
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass
class TaskContract:
    """Explicit TaskContract separating business intent from chat messages (Ch01 1.5.1, Ch06 6.2)."""
    task_id: str
    question: str
    domain_scope: str = "finance_reporting"
    metric_id: str = "net_sales_v2"
    definition_version: str = "v2"
    analysis_basis: str = "RESTATED_CURRENT"  # ORIGINAL_REPORT | PRELIMINARY_VIEW | RESTATED_CURRENT | DATA_COMPLETION_REVISION
    report_period: str = "[2026-07-01, 2026-10-01)"
    start_date: str = "2026-07-01"
    end_date: str = "2026-10-01"
    principal: str = "role:finance_analyst"
    region_scope: Optional[str] = None
    delivery_tier: str = "FORMAL_REPORTING"   # EXPLORATORY | PRELIMINARY_OBSERVATION | FORMAL_REPORTING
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
