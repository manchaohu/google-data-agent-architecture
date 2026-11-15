#!/usr/bin/env python3
"""
LAB-06: 迟到数据与结果修订 (Late-Arriving Data & Result Revision)
Aligned with《Google Data Agent 架构解析》Ch05 (5.5.2), Ch14 (14.1–14.5, Table 14-3, Table 14-4, Table 14-6).

Verifies:
1. Baseline (In-place overwrite without Data Readiness Gate or Revision Ledger):
   Overwrites the initial 25000 minor cents (250.00 CNY) report with 23000 minor cents (230.00 CNY),
   destroying historical audit replayability and conflating late-data snapshot evolution (`S0 -> S1`)
   with metric definition evolution (`v1 -> v2`).
2. Governed Mechanism (Five-State Data Readiness Gate + Append-Only Revision Ledger + Dual-Lineage Separation):
   - Track A (DA-009 Late Refund Snapshot Evolution `S0 -> S1`, fixed `net_sales_v2` definition):
     * At `S0` (2026-10-02, order L4's 2000 minor refund not yet ingested, cutoff `OPEN`):
       Five-State Readiness Gate evaluates `INCOMPLETE`. Preliminary observation task issues `r1`
       (`PRELIMINARY_RELEASED`, value = 25000 minor cents), while formal reporting is gated (`WAIT_FOR_EVIDENCE_GATE`).
     * At `S1` (2026-10-03, L4's 2000 minor refund settled & cutoff `CLOSED`):
       Gate evaluates `READY`. Ledger appends child version `r2` (`FORMAL_RELEASED`, `parent_release_id = r1`,
       `delivered_value_minor = 23000`, `delta_from_parent_minor = -2000`,
       `revision_reason_code = LATE_REFUND_INGESTION`).
   - Track B (DA-008 Metric Definition Upgrade `v1 -> v2`, fixed `S1` snapshot):
     * Under `v1` (`discounted_sales_v1`, original report basis): issues `m1` (`FORMAL_RELEASED`, value = 25000 minor).
     * Under `v2` (`net_sales_v2`, restated current basis on identical `S1` snapshot): appends `m2`
       (`parent_release_id = m1`, `delivered_value_minor = 23000`, `delta_from_parent_minor = -2000`,
       `revision_reason_code = METRIC_DEFINITION_UPGRADE`).
3. Boundary / Failure Scenarios:
   - Historical Replayability & Byte Immutability: Re-querying `r1` (against `S0`) and `m1` (under `v1`) reproduces
     exact 25000 minor cents, and `r1.record_content_sha256` remains byte-identical after `r2` is appended.
   - Five-Tuple Event Idempotency: Re-delivering the `S1` arrival event a second and third time short-circuits
     on the five-tuple uniqueness key and returns existing `r2` (`created_new = False`, total versions for task = 2).
   - Readiness Spoofing Rejection: Passing `S0` readiness evidence against `S1` snapshot triggers `EVIDENCE_MISMATCH`.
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
    ReadinessState,
    ReleaseLineageStatus,
    TaskContract,
)
from data_agent_labs.runtime import (  # noqa: E402
    AppendOnlyRevisionLedger,
    FiveStateDataReadinessGate,
)
from data_agent_labs.seed_data import (  # noqa: E402
    build_warehouse_db,
    compute_hand_calculated_benchmarks,
    load_catalog_json,
    load_seed_json,
)


def run_lab06(output_dir: str | None = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = os.path.join(_EXP_ROOT, "outputs", "lab06_late_data_revision")
    os.makedirs(output_dir, exist_ok=True)

    db_s0 = os.path.join(output_dir, "warehouse_s0.duckdb")
    db_s1 = os.path.join(output_dir, "warehouse_s1.duckdb")
    ledger_db = os.path.join(output_dir, "revision_ledger.sqlite")
    if os.path.exists(ledger_db):
        os.remove(ledger_db)

    seed = load_seed_json()
    catalog = load_catalog_json()
    bm = compute_hand_calculated_benchmarks(seed)

    conn_s0 = build_warehouse_db(db_s0, snapshot_id="S0", seed_data=seed)
    conn_s1 = build_warehouse_db(db_s1, snapshot_id="S1", seed_data=seed)

    v1_sql = catalog["verified_queries"]["vq_discounted_sales_total_v1"]["sql_template"].format(
        start_date="2026-07-01", end_date="2026-10-01"
    )
    v2_sql = catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"].format(
        start_date="2026-07-01", end_date="2026-10-01"
    )

    # 1. Baseline: Naive mutable table that overwrites 25000 with 23000 in place
    naive_store = {"T_Q3_SALES": {"value_minor": 25000, "updated_at": "2026-10-02"}}
    naive_store["T_Q3_SALES"] = {"value_minor": 23000, "updated_at": "2026-10-03"}  # Old value lost!

    ledger = AppendOnlyRevisionLedger(ledger_db)

    # =========================================================================
    # Track A (DA-009): Late Refund Data Evolution (S0 -> S1, fixed v2 metric)
    # =========================================================================
    task_late_data = "T_DA009_Q3_NET_SALES_LATE_DATA"
    contract_s0_prelim = TaskContract(
        task_id=task_late_data,
        question="2026-10-02 初查 2026Q3 净销售额（允许初步观察）",
        metric_id="net_sales_v2",
        definition_version="v2",
        analysis_basis="PRELIMINARY_VIEW",
        delivery_tier="PRELIMINARY_OBSERVATION",
        semantic_release_id="finance-ctx-20261108-r2",
    )
    contract_s0_formal = TaskContract(
        task_id=task_late_data,
        question="2026-10-02 正式报送 2026Q3 净销售额",
        metric_id="net_sales_v2",
        definition_version="v2",
        analysis_basis="RESTATED_CURRENT",
        delivery_tier="FORMAL_REPORTING",
        semantic_release_id="finance-ctx-20261108-r2",
    )

    s0_meta = seed["snapshots"]["S0"]
    s1_meta = seed["snapshots"]["S1"]

    gate_s0_prelim = FiveStateDataReadinessGate.evaluate(contract_s0_prelim, "S0", s0_meta)
    gate_s0_formal = FiveStateDataReadinessGate.evaluate(contract_s0_formal, "S0", s0_meta)

    val_s0_v2 = int(conn_s0.execute(v2_sql).fetchone()[0])
    r1_rec, r1_created = ledger.append_release(
        release_record_id="rev_2026q3_da009_r1",
        task_id=task_late_data,
        attempt_id="att_01_s0_prelim",
        report_period="[2026-07-01, 2026-10-01)",
        analysis_basis="PRELIMINARY_VIEW",
        semantic_release_id="finance-ctx-20261108-r2",
        definition_version="v2",
        snapshot_id="S0",
        snapshot_sha256=bm["snapshot_s0_sha256"],
        as_of_timestamp=s0_meta["as_of_timestamp"],
        readiness_evidence_id=s0_meta["readiness_evidence_id"],
        verification_status="PASSED_PRELIMINARY",
        release_lineage_status=gate_s0_prelim["target_lineage_status"],
        delivered_value_minor=val_s0_v2,
        revision_reason_code="INITIAL_PRELIMINARY_S0",
        diff_evidence_ref="baseline/s0_open_cutoff",
        parent_release_id=None,
    )
    r1_sha_before_r2 = r1_rec["record_content_sha256"]

    # Now S1 arrives (2026-10-03: L4's two partial refunds 800 + 1200 = 2000 minor settled & cutoff closed)
    gate_s1_formal = FiveStateDataReadinessGate.evaluate(contract_s0_formal, "S1", s1_meta)
    val_s1_v2 = int(conn_s1.execute(v2_sql).fetchone()[0])

    r2_rec, r2_created = ledger.append_release(
        release_record_id="rev_2026q3_da009_r2",
        task_id=task_late_data,
        attempt_id="att_02_s1_recompute",
        report_period="[2026-07-01, 2026-10-01)",
        analysis_basis="DATA_COMPLETION_REVISION",
        semantic_release_id="finance-ctx-20261108-r2",
        definition_version="v2",
        snapshot_id="S1",
        snapshot_sha256=bm["snapshot_s1_sha256"],
        as_of_timestamp=s1_meta["as_of_timestamp"],
        readiness_evidence_id=s1_meta["readiness_evidence_id"],
        verification_status="PASSED_FORMAL",
        release_lineage_status=gate_s1_formal["target_lineage_status"],
        delivered_value_minor=val_s1_v2,
        revision_reason_code="LATE_REFUND_INGESTION",
        diff_evidence_ref="checks/diff_s0_s1/line_L4_refund_2000_minor",
        parent_release_id="rev_2026q3_da009_r1",
    )

    # Boundary: Duplicate arrival of S1 event must short-circuit without creating r3
    r2_dup_rec, r2_dup_created = ledger.append_release(
        release_record_id="rev_2026q3_da009_r3_should_not_exist",
        task_id=task_late_data,
        attempt_id="att_03_duplicate_s1_event",
        report_period="[2026-07-01, 2026-10-01)",
        analysis_basis="DATA_COMPLETION_REVISION",
        semantic_release_id="finance-ctx-20261108-r2",
        definition_version="v2",
        snapshot_id="S1",
        snapshot_sha256=bm["snapshot_s1_sha256"],
        as_of_timestamp=s1_meta["as_of_timestamp"],
        readiness_evidence_id=s1_meta["readiness_evidence_id"],
        verification_status="PASSED_FORMAL",
        release_lineage_status=gate_s1_formal["target_lineage_status"],
        delivered_value_minor=val_s1_v2,
        revision_reason_code="LATE_REFUND_INGESTION",
        diff_evidence_ref="checks/diff_s0_s1/line_L4_refund_2000_minor",
        parent_release_id="rev_2026q3_da009_r1",
    )

    # =========================================================================
    # Track B (DA-008): Metric Definition Upgrade (v1 -> v2, fixed S1 snapshot)
    # =========================================================================
    task_metric_evol = "T_DA008_Q3_METRIC_UPGRADE"
    val_s1_v1 = int(conn_s1.execute(v1_sql).fetchone()[0])

    m1_rec, m1_created = ledger.append_release(
        release_record_id="rev_2026q3_da008_m1_v1",
        task_id=task_metric_evol,
        attempt_id="att_da008_01_v1",
        report_period="[2026-07-01, 2026-10-01)",
        analysis_basis="ORIGINAL_REPORT",
        semantic_release_id="ops-ctx-20260901-r1",
        definition_version="v1",
        snapshot_id="S1",
        snapshot_sha256=bm["snapshot_s1_sha256"],
        as_of_timestamp=s1_meta["as_of_timestamp"],
        readiness_evidence_id=s1_meta["readiness_evidence_id"],
        verification_status="PASSED_FORMAL",
        release_lineage_status=ReleaseLineageStatus.FORMAL_RELEASED.value,
        delivered_value_minor=val_s1_v1,
        revision_reason_code="INITIAL_ORIGINAL_REPORT_V1",
        diff_evidence_ref="baseline/v1_discounted_no_refund",
        parent_release_id=None,
    )

    m2_rec, m2_created = ledger.append_release(
        release_record_id="rev_2026q3_da008_m2_v2",
        task_id=task_metric_evol,
        attempt_id="att_da008_02_v2_restated",
        report_period="[2026-07-01, 2026-10-01)",
        analysis_basis="RESTATED_CURRENT",
        semantic_release_id="finance-ctx-20261108-r2",
        definition_version="v2",
        snapshot_id="S1",
        snapshot_sha256=bm["snapshot_s1_sha256"],
        as_of_timestamp=s1_meta["as_of_timestamp"],
        readiness_evidence_id=s1_meta["readiness_evidence_id"],
        verification_status="PASSED_FORMAL",
        release_lineage_status=ReleaseLineageStatus.RESTATED.value,
        delivered_value_minor=val_s1_v2,
        revision_reason_code="METRIC_DEFINITION_UPGRADE",
        diff_evidence_ref="checks/diff_v1_v2/deduct_settled_refunds_2000_minor",
        parent_release_id="rev_2026q3_da008_m1_v1",
    )

    # Boundary: Readiness spoofing (passing S0 evidence for S1 query) & Missing evidence (UNKNOWN)
    spoofed_gate = FiveStateDataReadinessGate.evaluate(contract_s0_formal, "S1", s0_meta)
    unknown_gate = FiveStateDataReadinessGate.evaluate(contract_s0_formal, "S1", None)

    # Replay historical r1 on S0 and m1 on S1(v1)
    replayed_r1_val = int(conn_s0.execute(v2_sql).fetchone()[0])
    replayed_m1_val = int(conn_s1.execute(v1_sql).fetchone()[0])
    r1_after = ledger.get_release("rev_2026q3_da009_r1")

    conn_s0.close()
    conn_s1.close()

    da009_releases = ledger.list_releases(task_late_data)
    da008_releases = ledger.list_releases(task_metric_evol)

    # Assertions
    assert gate_s0_prelim["readiness_state"] == ReadinessState.INCOMPLETE.value
    assert gate_s0_prelim["routing_action"] == "DEGRADE_TO_PRELIMINARY_RELEASE"
    assert gate_s0_formal["routing_action"] == "WAIT_FOR_EVIDENCE_GATE"
    assert gate_s1_formal["readiness_state"] == ReadinessState.READY.value

    assert r1_created is True and r1_rec["delivered_value_minor"] == 25000
    assert r2_created is True and r2_rec["delivered_value_minor"] == 23000
    assert r2_rec["delta_from_parent_minor"] == -2000
    assert r2_rec["revision_reason_code"] == "LATE_REFUND_INGESTION"

    # Assert old version is preserved, byte-identical, and replayable
    assert r1_after is not None
    assert r1_after["delivered_value_minor"] == 25000 == replayed_r1_val
    assert r1_after["record_content_sha256"] == r1_sha_before_r2
    assert r2_rec["parent_record_sha256_verified"] == r1_sha_before_r2

    # Assert duplicate S1 event did NOT create a 3rd version
    assert r2_dup_created is False
    assert r2_dup_rec["release_record_id"] == "rev_2026q3_da009_r2"
    assert len(da009_releases) == 2

    # Assert Track B (DA-008 metric upgrade) is cleanly distinguished from Track A (DA-009 late data)
    assert m1_created is True and m1_rec["delivered_value_minor"] == 25000 == replayed_m1_val
    assert m2_created is True and m2_rec["delivered_value_minor"] == 23000
    assert m2_rec["delta_from_parent_minor"] == -2000
    assert m2_rec["revision_reason_code"] == "METRIC_DEFINITION_UPGRADE"
    assert m2_rec["snapshot_sha256"] == m1_rec["snapshot_sha256"]  # Same snapshot, different metric version!
    assert r2_rec["semantic_release_id"] == r1_rec["semantic_release_id"]  # Same metric version, different snapshot!

    assert spoofed_gate["readiness_state"] == ReadinessState.EVIDENCE_MISMATCH.value
    assert unknown_gate["readiness_state"] == ReadinessState.UNKNOWN.value

    claims = [
        ClaimAnnotation(
            claim_id="LAB06-C1",
            statement="BigQuery INFORMATION_SCHEMA.PARTITIONS、Dataform Assertions 与 Dataplex Auto Data Quality 提供底层元数据信号，但不会在云端自动拼装业务任务级五态就绪门禁或触发历史报告重述",
            support_type=EvidenceSupportType.G1,
            book_section="Ch14 14.3.3",
            local_verification_anchor="FiveStateDataReadinessGate & AppendOnlyRevisionLedger",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB06-C2",
            statement="同一 25000 -> 23000 分（-2000 分）变化背后，DA-009（固定 v2 定义、快照 S0 -> S1 迟到退款补入）与 DA-008（固定 S1 快照、定义 v1 -> v2 升级）在本地数据库中完全正交可复算",
            support_type=EvidenceSupportType.X1,
            book_section="Ch14 14.1.2 / 14.5 (Table 14-6)",
            local_verification_anchor="r2_rec (LATE_REFUND_INGESTION) vs m2_rec (METRIC_DEFINITION_UPGRADE)",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB06-C3",
            statement="只追加重述账本（RevisionLedger）通过五元组幂等键 (task_id, semantic_release_id, snapshot_sha256, readiness_evidence_hash, release_lineage_status) 阻断重复到达事件制造冗余版本，并保证父版本 r1 哈希零篡改与历史重放一致",
            support_type=EvidenceSupportType.D1,
            book_section="Ch14 14.4.1 / 14.4.2 (Fig 14-2, Table 14-4)",
            local_verification_anchor="r2_dup_created == False & len(da009_releases) == 2 & r1_sha_before_r2",
        ).to_dict(),
    ]

    report = {
        "lab_id": "LAB-06",
        "title": "迟到数据与结果修订 (Late-Arriving Data & Result Revision)",
        "book_chapters": ["Ch05 (5.5.2)", "Ch14 (14.1-14.5, Table 14-3, Table 14-4, Table 14-6)"],
        "baseline_inplace_overwrite_defect": {
            "final_mutable_state": naive_store["T_Q3_SALES"],
            "defect": "Overwrites 25000 with 23000 in place; historical 25000 report cannot be audited or distinguished between late data vs metric change",
        },
        "track_a_da009_late_data_revision": {
            "s0_preliminary_gate": gate_s0_prelim,
            "s0_formal_gate_blocked": gate_s0_formal,
            "s1_formal_gate_ready": gate_s1_formal,
            "r1_preliminary_record": r1_rec,
            "r2_revised_formal_record": r2_rec,
            "duplicate_s1_event_short_circuited": not r2_dup_created,
            "total_versions_count": len(da009_releases),
            "r1_replayed_value_minor": replayed_r1_val,
            "r1_sha256_preserved": r1_after["record_content_sha256"] == r1_sha_before_r2,
        },
        "track_b_da008_metric_definition_upgrade": {
            "m1_original_v1_record": m1_rec,
            "m2_restated_v2_record": m2_rec,
            "m1_replayed_value_minor": replayed_m1_val,
            "total_versions_count": len(da008_releases),
        },
        "readiness_boundary_checks": {
            "spoofed_s0_evidence_on_s1_snapshot": spoofed_gate,
            "missing_readiness_evidence_unknown": unknown_gate,
        },
        "evidence_annotations": claims,
        "all_assertions_passed": True,
    }

    out_json = os.path.join(output_dir, "lab06_evidence.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="LAB-06: Late-Arriving Data & Result Revision")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    report = run_lab06(output_dir=args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
