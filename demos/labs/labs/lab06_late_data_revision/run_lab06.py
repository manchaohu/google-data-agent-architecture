#!/usr/bin/env python3
"""LAB-06: 迟到数据、口径升级与重述账本 (Late-Arriving Data, Metric Evolution & Revision Ledger).

Aligned with《Google Data Agent 架构解析》Ch05 (5.5.2), Ch14 (14.1-14.5, Table 14-3, Table 14-4, Table 14-6).
"""

from __future__ import annotations

import argparse
import datetime
from pathlib import Path
import sys
from typing import Any, Dict, List

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    canonical_sha256,
    compute_all_benchmarks,
    load_catalog_json,
    load_seed_json,
)
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    ReadinessState,
    ReleaseLineageStatus,
    TaskContract,
    mark_simulated,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.revision_ledger import (  # noqa: E402
    AppendOnlyRevisionLedger,
    FiveStateDataReadinessGate,
    decompose_mixed_cause,
    install_semantic_metric_views,
    replay_release_from_ledger,
    resolve_metric_lineage,
)
from data_agent_labs.stubs.revision_stub import (  # noqa: E402
    NaiveOverwriteStorageStub,
    RestatementCoordinatorStub,
)


def _query_semantic_view(
    conn,
    view_name: str,
    start_date: str = "2026-07-01",
    end_date: str = "2026-10-01",
) -> Dict[str, Any]:
    params = (
        [datetime.date.fromisoformat(start_date), datetime.date.fromisoformat(end_date)]
        if conn.capabilities.engine_mode == "native"
        else [start_date, end_date]
    )
    rows = conn.execute_dicts(
        f"SELECT SUM(amount_minor) AS value_minor, COUNT(*) AS matched_row_count "
        f"FROM {view_name} WHERE sale_date >= ? AND sale_date < ?",
        params,
    )
    return {
        "value_minor": int(rows[0]["value_minor"]),
        "matched_row_count": int(rows[0]["matched_row_count"]),
        "result_digest": canonical_sha256(rows),
    }


class Lab06LateDataRevision(BaseLab):
    lab_id = "LAB-06"
    title = "迟到数据、口径升级与重述账本 (Late-Arriving Data, Metric Evolution & Revision Ledger)"
    folder_name = "lab06_late_data_revision"
    book_chapters = ("Ch05 (5.5.2)", "Ch14 (14.1-14.5, 表 14-3/14-4/14-6)")
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--snapshot",
            choices=["S0", "S1", "S2"],
            default="S1",
            help="Target warehouse snapshot to evaluate in interactive readiness check (default: S1)",
        )
        parser.add_argument(
            "--strip-evidence",
            action="store_true",
            help="Strip readiness metadata to observe UNKNOWN gate blocking",
        )
        parser.add_argument(
            "--replay-event",
            type=int,
            default=2,
            help="Number of times to deliver the S1 arrival event for idempotency testing (default: 2)",
        )

    def _get_snapshot_conn(self, ctx: LabContext, snapshot_id: str):
        key = f"_lab06_conn_{snapshot_id}"
        if not hasattr(ctx, key):
            db_path = str(ctx.temp_dir / f"warehouse_{snapshot_id.lower()}.db")
            conn = build_warehouse_db(
                db_path, snapshot_id=snapshot_id, engine=ctx.capabilities.engine_mode
            )
            install_semantic_metric_views(conn)
            ctx.register_closeable(conn)
            setattr(ctx, key, conn)
        return getattr(ctx, key)

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        """In-place SQL UPDATE overwrite destroys historical r1=25000 replayability."""
        seed = load_seed_json()
        bm = compute_all_benchmarks()
        stub_plan = NaiveOverwriteStorageStub.plan_overwrite_actions()

        db_path = str(ctx.temp_dir / "naive_mutable_warehouse.db")
        with build_warehouse_db(
            db_path, snapshot_id="S0", engine=ctx.capabilities.engine_mode
        ) as mutable_conn:
            install_semantic_metric_views(mutable_conn)
            mutable_conn.execute(
                """
                CREATE TABLE mutable_reports (
                    report_key VARCHAR PRIMARY KEY,
                    delivered_value_minor BIGINT,
                    as_of_ts VARCHAR
                )
                """
            )
            r1_initial = _query_semantic_view(mutable_conn, "v_sem_net_sales_v2")
            mutable_conn.execute(
                "INSERT INTO mutable_reports VALUES (?, ?, ?)",
                ("Q3_2026_NET_SALES", r1_initial["value_minor"], "2026-10-02T08:00:00Z"),
            )

            # In-place ingestion of late refunds into the SAME mutable sales_refunds table + SQL UPDATE
            for rf in seed["refund_events_s1"]:
                mutable_conn.execute(
                    "INSERT INTO sales_refunds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        rf["refund_id"],
                        rf["line_id"],
                        rf["order_id"],
                        int(rf["refund_minor"]),
                        rf["refund_status"],
                        rf["occurred_at"],
                        rf["ingested_at"],
                        rf["snapshot_tag"],
                        rf.get("return_note", ""),
                        rf["note"],
                    ),
                )
            r2_after_mutation = _query_semantic_view(mutable_conn, "v_sem_net_sales_v2")
            mutable_conn.execute(
                "UPDATE mutable_reports SET delivered_value_minor = ?, as_of_ts = ? WHERE report_key = ?",
                (r2_after_mutation["value_minor"], "2026-10-03T08:00:00Z", "Q3_2026_NET_SALES"),
            )

            # Attempting to replay r1 now reads mutated table -> returns 23000 instead of 25000!
            replayed_r1_after_update = _query_semantic_view(mutable_conn, "v_sem_net_sales_v2")
            stored_row = mutable_conn.execute_dicts(
                "SELECT * FROM mutable_reports WHERE report_key = ?", ["Q3_2026_NET_SALES"]
            )[0]

        self.check("baseline_initial_s0_25000", r1_initial["value_minor"], bm["q3_v2_net_s0_minor"])
        self.check(
            "baseline_inplace_overwrite_loses_r1_23000",
            replayed_r1_after_update["value_minor"],
            bm["q3_v2_net_s1_minor"],
        )
        self.check(
            "baseline_mutable_report_overwritten_23000",
            int(stored_row["delivered_value_minor"]),
            bm["q3_v2_net_s1_minor"],
        )

        return {
            "naive_overwrite_stub": stub_plan,
            "initial_s0_minor": r1_initial["value_minor"],
            "replayed_r1_after_inplace_update_minor": replayed_r1_after_update["value_minor"],
            "mutable_report_row": stored_row,
            "summary": (
                f"原地 INSERT/UPDATE 覆写后，重放 r1 得到错误的 {replayed_r1_after_update['value_minor']} 分，"
                f"历史原报 {r1_initial['value_minor']} 分彻底无法复现"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        seed = load_seed_json()
        catalog = load_catalog_json()
        bm = compute_all_benchmarks()
        conn_s0 = self._get_snapshot_conn(ctx, "S0")
        conn_s1 = self._get_snapshot_conn(ctx, "S1")
        conn_s2 = self._get_snapshot_conn(ctx, "S2")

        ledger_db = ctx.temp_dir / "revision_ledger.sqlite"
        if ledger_db.exists():
            ledger_db.unlink()
        ledger = AppendOnlyRevisionLedger(ledger_db)

        s0_meta = seed["snapshots"]["S0"]
        s1_meta = seed["snapshots"]["S1"]
        s2_meta = seed["snapshots"]["S2"]

        # ------------------------------------------------------------------
        # 1. Track A (DA-009): Late Refund Ingestion (S0 -> S1, fixed v2)
        # ------------------------------------------------------------------
        task_da009 = "T_DA009_LATE_DATA"
        contract_s0_prelim = TaskContract(
            task_id=task_da009,
            question="2026-10-02 初查 Q3 净销售额（允许初步观察）",
            metric_id="net_sales_v2",
            definition_version="v2",
            analysis_basis="PRELIMINARY_VIEW",
            delivery_tier="PRELIMINARY_OBSERVATION",
            semantic_release_id="finance-ctx-20261108-r2",
        )
        contract_s0_formal = TaskContract(
            task_id=task_da009,
            question="正式报送 Q3 净销售额",
            metric_id="net_sales_v2",
            definition_version="v2",
            analysis_basis="RESTATED_CURRENT",
            delivery_tier="FORMAL_REPORTING",
            semantic_release_id="finance-ctx-20261108-r2",
        )

        # Lineage-driven check: ops-cs-v1 only depends on sales_orders, while finance-cs depends on both
        v1_lineage = resolve_metric_lineage("discounted_sales_v1", catalog)
        v2_lineage = resolve_metric_lineage("net_sales_v2", catalog)
        gate_v1_on_s0 = FiveStateDataReadinessGate.evaluate(
            TaskContract(task_id="T_V1_S0", question="v1 on S0", metric_id="discounted_sales_v1", definition_version="v1"),
            "S0",
            s0_meta,
            catalog_data=catalog,
        )

        gate_s0_prelim = FiveStateDataReadinessGate.evaluate(
            contract_s0_prelim, "S0", s0_meta, catalog_data=catalog
        )
        gate_s0_formal = FiveStateDataReadinessGate.evaluate(
            contract_s0_formal, "S0", s0_meta, catalog_data=catalog
        )
        gate_s1_formal = FiveStateDataReadinessGate.evaluate(
            contract_s0_formal, "S1", s1_meta, catalog_data=catalog
        )

        res_s0_v2 = _query_semantic_view(conn_s0, "v_sem_net_sales_v2")
        res_s1_v2 = _query_semantic_view(conn_s1, "v_sem_net_sales_v2")

        r1_rec, r1_created = ledger.append_release(
            release_record_id="rev_2026q3_da009_r1",
            task_id=task_da009,
            attempt_id="att_01_s0_prelim",
            report_period="[2026-07-01, 2026-10-01)",
            analysis_basis="PRELIMINARY_VIEW",
            semantic_release_id="finance-ctx-20261108-r2",
            definition_version="v2",
            metric_id="net_sales_v2",
            snapshot_id="S0",
            snapshot_sha256=bm["snapshot_s0_sha256"],
            as_of_timestamp=s0_meta["as_of_timestamp"],
            readiness_evidence_id=s0_meta["readiness_evidence_id"],
            verification_status="PASSED_PRELIMINARY",
            release_lineage_status=gate_s0_prelim["target_lineage_status"],
            delivered_value_minor=res_s0_v2["value_minor"],
            result_digest=res_s0_v2["result_digest"],
            revision_reason_code="INITIAL_PRELIMINARY_S0",
            diff_evidence_ref="baseline/s0_open_cutoff",
            parent_release_id=None,
        )
        r1_sha_before = r1_rec["record_content_sha256"]

        # Append r2 and replay the S1 event N times (--replay-event N)
        deliveries = max(1, int(ctx.args.replay_event))
        r2_rec = None
        r2_created_flags: List[bool] = []
        for idx in range(deliveries):
            rec, created = ledger.append_release(
                release_record_id=f"rev_2026q3_da009_r2" if idx == 0 else f"rev_2026q3_da009_dup_{idx + 1}",
                task_id=task_da009,
                attempt_id=f"att_{idx + 2:02d}_s1_event",
                report_period="[2026-07-01, 2026-10-01)",
                analysis_basis="DATA_COMPLETION_REVISION",
                semantic_release_id="finance-ctx-20261108-r2",
                definition_version="v2",
                metric_id="net_sales_v2",
                snapshot_id="S1",
                snapshot_sha256=bm["snapshot_s1_sha256"],
                as_of_timestamp=s1_meta["as_of_timestamp"],
                readiness_evidence_id=s1_meta["readiness_evidence_id"],
                verification_status="PASSED_FORMAL",
                release_lineage_status=gate_s1_formal["target_lineage_status"],
                delivered_value_minor=res_s1_v2["value_minor"],
                result_digest=res_s1_v2["result_digest"],
                revision_reason_code="LATE_REFUND_INGESTION",
                diff_evidence_ref="checks/diff_s0_s1/line_L4_refund_2000_minor",
                parent_release_id="rev_2026q3_da009_r1",
            )
            if idx == 0:
                r2_rec = rec
            r2_created_flags.append(created)

        da009_versions = ledger.list_releases(task_da009)
        r1_replayed = replay_release_from_ledger(ledger, "rev_2026q3_da009_r1", snapshot_conn=conn_s0)

        # Trigger-enforced immutability check (UPDATE & DELETE must both be blocked by SQLite triggers)
        upd_block = ledger.attempt_forbidden_update("rev_2026q3_da009_r1", 23000)
        del_block = ledger.attempt_forbidden_delete("rev_2026q3_da009_r1")

        # ------------------------------------------------------------------
        # 2. Track B (DA-008): Metric Upgrade (v1 -> v2, fixed S1)
        # ------------------------------------------------------------------
        task_da008 = "T_DA008_METRIC_UPGRADE"
        res_s1_v1 = _query_semantic_view(conn_s1, "v_sem_discounted_sales_v1")
        m1_rec, m1_created = ledger.append_release(
            release_record_id="rev_2026q3_da008_m1",
            task_id=task_da008,
            attempt_id="att_da008_01_v1",
            report_period="[2026-07-01, 2026-10-01)",
            analysis_basis="ORIGINAL_REPORT",
            semantic_release_id="ops-ctx-20260901-r1",
            definition_version="v1",
            metric_id="discounted_sales_v1",
            snapshot_id="S1",
            snapshot_sha256=bm["snapshot_s1_sha256"],
            as_of_timestamp=s1_meta["as_of_timestamp"],
            readiness_evidence_id=s1_meta["readiness_evidence_id"],
            verification_status="PASSED_FORMAL",
            release_lineage_status=ReleaseLineageStatus.FORMAL_RELEASED.value,
            delivered_value_minor=res_s1_v1["value_minor"],
            result_digest=res_s1_v1["result_digest"],
            revision_reason_code="INITIAL_ORIGINAL_REPORT_V1",
            diff_evidence_ref="baseline/v1_discounted_no_refund",
            parent_release_id=None,
        )
        m2_rec, m2_created = ledger.append_release(
            release_record_id="rev_2026q3_da008_m2",
            task_id=task_da008,
            attempt_id="att_da008_02_v2_restated",
            report_period="[2026-07-01, 2026-10-01)",
            analysis_basis="RESTATED_CURRENT",
            semantic_release_id="finance-ctx-20261108-r2",
            definition_version="v2",
            metric_id="net_sales_v2",
            snapshot_id="S1",
            snapshot_sha256=bm["snapshot_s1_sha256"],
            as_of_timestamp=s1_meta["as_of_timestamp"],
            readiness_evidence_id=s1_meta["readiness_evidence_id"],
            verification_status="PASSED_FORMAL",
            release_lineage_status=ReleaseLineageStatus.RESTATED.value,
            delivered_value_minor=res_s1_v2["value_minor"],
            result_digest=res_s1_v2["result_digest"],
            revision_reason_code="METRIC_DEFINITION_UPGRADE",
            diff_evidence_ref="checks/diff_v1_v2/deduct_settled_refunds_2000_minor",
            parent_release_id="rev_2026q3_da008_m1",
        )
        m1_replayed = replay_release_from_ledger(ledger, "rev_2026q3_da008_m1", snapshot_conn=conn_s1)

        # ------------------------------------------------------------------
        # 3. MIXED_CAUSE (D-6): (v1 discounted, S0) -> (v2 net, S1) with BOTH orders
        # ------------------------------------------------------------------
        res_s0_v1 = _query_semantic_view(conn_s0, "v_sem_discounted_sales_v1")
        contract_s0_v1 = TaskContract(
            task_id="T_MIX_V1_S0",
            question="v1 S0 baseline",
            metric_id="discounted_sales_v1",
            definition_version="v1",
            semantic_release_id="ops-ctx-20260901-r1",
        )
        mixed_stub = RestatementCoordinatorStub.classify_evolution(
            contract_before=contract_s0_v1,
            contract_after=contract_s0_formal,
            snapshot_before="S0",
            snapshot_after="S1",
        )
        mixed_decomp = decompose_mixed_cause(
            v1_s0_minor=res_s0_v1["value_minor"],
            v2_s0_minor=res_s0_v2["value_minor"],
            v1_s1_minor=res_s1_v1["value_minor"],
            v2_s1_minor=res_s1_v2["value_minor"],
        )

        # ------------------------------------------------------------------
        # 4. Five-State Data Readiness Gate full coverage (all 5 states)
        # ------------------------------------------------------------------
        gate_s2_review = FiveStateDataReadinessGate.evaluate(
            contract_s0_formal, "S2", s2_meta, catalog_data=catalog
        )
        gate_unknown = FiveStateDataReadinessGate.evaluate(
            contract_s0_formal, "S1", None, catalog_data=catalog
        )
        gate_mismatch = FiveStateDataReadinessGate.evaluate(
            contract_s0_formal, "S1", s0_meta, catalog_data=catalog
        )

        # 5. Interactive CLI evaluation (--snapshot S0|S1|S2, --strip-evidence)
        cli_snap = ctx.args.snapshot
        cli_ev = None if ctx.args.strip_evidence else seed["snapshots"][cli_snap]
        cli_gate = FiveStateDataReadinessGate.evaluate(
            contract_s0_formal, cli_snap, cli_ev, catalog_data=catalog
        )
        cli_conn = {"S0": conn_s0, "S1": conn_s1, "S2": conn_s2}[cli_snap]
        cli_val = _query_semantic_view(cli_conn, "v_sem_net_sales_v2")["value_minor"]
        expected_cli_state = (
            ReadinessState.UNKNOWN.value
            if ctx.args.strip_evidence
            else {"S0": "INCOMPLETE", "S1": "READY", "S2": "REVIEW_REQUIRED"}[cli_snap]
        )

        # Assertions against LAB_PLAN Section 12.4
        late_bm = bm["late_data_revision"]
        upg_bm = bm["metric_upgrade_revision"]

        self.check("mechanism_r1_created_25000", r1_rec["delivered_value_minor"], late_bm["r1_s0_v2_minor"])
        self.check("mechanism_r1_preliminary", r1_rec["release_lineage_status"], ReleaseLineageStatus.PRELIMINARY_RELEASED.value)
        self.check("mechanism_r2_23000", r2_rec["delivered_value_minor"], late_bm["r2_s1_v2_minor"])
        self.check("mechanism_r2_delta_neg_2000", r2_rec["delta_from_parent_minor"], late_bm["delta_minor"])
        self.check("mechanism_r2_reason_late_refund", r2_rec["revision_reason_code"], "LATE_REFUND_INGESTION")

        self.check("mechanism_m1_25000", m1_rec["delivered_value_minor"], upg_bm["m1_s1_v1_minor"])
        self.check("mechanism_m2_23000", m2_rec["delivered_value_minor"], upg_bm["m2_s1_v2_minor"])
        self.check("mechanism_m2_delta_neg_2000", m2_rec["delta_from_parent_minor"], upg_bm["delta_minor"])
        self.check("mechanism_m2_reason_metric_upgrade", m2_rec["revision_reason_code"], "METRIC_DEFINITION_UPGRADE")

        self.check("mechanism_idempotency_versions_stay_2", len(da009_versions), 2)
        self.check("mechanism_replay_r1_25000", r1_replayed["replayed_value_minor"], late_bm["r1_s0_v2_minor"])
        self.check("mechanism_replay_r1_sha256_match", r1_replayed["record_sha256_matches_ledger"], True)
        self.check("mechanism_replay_r1_digest_match", r1_replayed["result_digest_matches_ledger"], True)
        self.check("mechanism_r1_sha_unchanged", r1_rec["record_content_sha256"] == r1_sha_before, True)
        self.check("mechanism_trigger_blocks_update", upd_block["blocked"], True)
        self.check("mechanism_trigger_blocks_delete", del_block["blocked"], True)

        # Lineage & 5 readiness states
        self.check("mechanism_v1_lineage_single_table", v1_lineage, ("sales_orders",))
        self.check("mechanism_v1_ready_on_s0", gate_v1_on_s0["readiness_state"], ReadinessState.READY.value)
        self.check("mechanism_v2_lineage_two_tables", v2_lineage, ("sales_orders", "sales_refunds"))
        self.check("mechanism_gate_s0_incomplete", gate_s0_formal["readiness_state"], ReadinessState.INCOMPLETE.value)
        self.check("mechanism_gate_s1_ready", gate_s1_formal["readiness_state"], ReadinessState.READY.value)
        self.check("mechanism_gate_s2_review_required", gate_s2_review["readiness_state"], ReadinessState.REVIEW_REQUIRED.value)
        self.check("mechanism_gate_unknown", gate_unknown["readiness_state"], ReadinessState.UNKNOWN.value)
        self.check("mechanism_gate_evidence_mismatch", gate_mismatch["readiness_state"], ReadinessState.EVIDENCE_MISMATCH.value)

        # MIXED_CAUSE (D-6) dual-order & 4-grid-point checks driven by benchmarks
        mix_bm = bm["mixed_cause_revision"]
        grid = mixed_decomp["grid_points"]
        o1 = mixed_decomp["order_1_definition_first"]
        o2 = mixed_decomp["order_2_snapshot_first"]
        self.check("mechanism_mixed_cause_code", mixed_stub["decision"]["revision_reason_code"], "MIXED_CAUSE")
        self.check("mechanism_mixed_grid_v1_s0", grid["v1_s0_minor"], mix_bm["v1_s0_minor"])
        self.check("mechanism_mixed_grid_v2_s0", grid["v2_s0_minor"], mix_bm["v2_s0_minor"])
        self.check("mechanism_mixed_grid_v1_s1", grid["v1_s1_minor"], mix_bm["v1_s1_minor"])
        self.check("mechanism_mixed_grid_v2_s1", grid["v2_s1_minor"], mix_bm["v2_s1_minor"])
        self.check("mechanism_mixed_o1_def_delta", o1["definition_delta_minor"], mix_bm["order_1_definition_first"]["definition_delta_minor"])
        self.check("mechanism_mixed_o1_snap_delta", o1["snapshot_delta_minor"], mix_bm["order_1_definition_first"]["snapshot_delta_minor"])
        self.check("mechanism_mixed_o2_snap_delta", o2["snapshot_delta_minor"], mix_bm["order_2_snapshot_first"]["snapshot_delta_minor"])
        self.check("mechanism_mixed_o2_def_delta", o2["definition_delta_minor"], mix_bm["order_2_snapshot_first"]["definition_delta_minor"])
        self.check("mechanism_mixed_order_dependent", mixed_decomp["order_dependent_attribution"], True)

        # Interactive CLI checks
        self.check("cli_interactive_readiness_state", cli_gate["readiness_state"], expected_cli_state)

        states_seen = [
            s["readiness_state"]
            for s in (gate_s0_formal, gate_s1_formal, gate_s2_review, gate_unknown, gate_mismatch)
        ]
        distinct_state_cnt = len(set(states_seen))
        return {
            "semantic_view_simulation": mark_simulated(
                "duckdb_semantic_views",
                ["v_sem_discounted_sales_v1", "v_sem_net_sales_v2"],
                note="Local SQL views replace Wren MDL engine [D1]",
            ),
            "track_a_da009_late_data": {
                "r1_record": r1_rec,
                "r2_record": r2_rec,
                "s1_deliveries_attempted": deliveries,
                "created_flags": r2_created_flags,
                "total_versions_count": len(da009_versions),
                "r1_replay": r1_replayed,
            },
            "track_b_da008_metric_upgrade": {
                "m1_record": m1_rec,
                "m2_record": m2_rec,
                "m1_replay": m1_replayed,
                "total_versions_count": len(ledger.list_releases(task_da008)),
            },
            "mixed_cause_decomposition": {
                "classifier_stub": mixed_stub,
                "decomposition": mixed_decomp,
            },
            "five_readiness_states": {
                "S0_INCOMPLETE": gate_s0_formal,
                "S1_READY": gate_s1_formal,
                "S2_REVIEW_REQUIRED": gate_s2_review,
                "STRIPPED_UNKNOWN": gate_unknown,
                "SPOOFED_EVIDENCE_MISMATCH": gate_mismatch,
                "v1_single_table_on_s0": gate_v1_on_s0,
            },
            "append_only_trigger_guards": {
                "update_blocked": upd_block,
                "delete_blocked": del_block,
            },
            "interactive_cli_run": {
                "args": {
                    "snapshot": cli_snap,
                    "strip_evidence": ctx.args.strip_evidence,
                    "replay_event": deliveries,
                },
                "gate_result": cli_gate,
                "queried_value_minor": cli_val,
                "da009_total_versions_after_replay_n": len(da009_versions),
            },
            "summary": (
                f"五态门禁实测检出 {distinct_state_cnt} 态（{'/'.join(states_seen)}）；"
                f"只追加账本 UPDATE_BLOCKED={upd_block['blocked']}/DELETE_BLOCKED={del_block['blocked']}；"
                f"DA-009 与 DA-008 同为 {r2_rec['delta_from_parent_minor']} 分但原因码分离"
                f"（{r2_rec['revision_reason_code']} vs {m2_rec['revision_reason_code']}），"
                f"重放 r1 还原 {r1_replayed['replayed_value_minor']} 分（sha256_match={r1_replayed['record_sha256_matches_ledger']}）"
            ),
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        """Boundary (Ch14 14.4.2): expired snapshot cannot be recomputed (NON_RECOMPUTABLE_SNAPSHOT_EXPIRED)."""
        bm = compute_all_benchmarks()
        ledger = AppendOnlyRevisionLedger(ctx.temp_dir / "revision_ledger.sqlite")
        expired_replay = replay_release_from_ledger(
            ledger,
            "rev_2026q3_da009_r1",
            snapshot_conn=None,
            snapshot_expired=True,
        )

        self.check(
            "boundary_expired_replay_status",
            expired_replay["replay_status"],
            "NON_RECOMPUTABLE_SNAPSHOT_EXPIRED",
        )
        self.check("boundary_expired_recomputed_false", expired_replay["recomputed"], False)
        self.check(
            "boundary_expired_returns_archived_25000",
            expired_replay["archived_value_minor"],
            bm["q3_v2_net_s0_minor"],
        )

        return {
            "expired_snapshot_replay": expired_replay,
            "summary": (
                f"物理快照过期清理后无法现场重算，重放协调器诚实返回 "
                f"{expired_replay['replay_status']} 与账本归档值 {expired_replay['archived_value_minor']} 分（绝不用 S1 冒充历史）"
            ),
        }

    def evidence_annotations(
        self,
        ctx: LabContext,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> list[Dict[str, Any]]:
        return [
            ClaimAnnotation(
                claim_id="LAB06-C1",
                statement="DA-009（S0->S1 迟到退款补数）与 DA-008（v1->v2 口径升级）均从 25000 降至 23000，触发原因码分别为 LATE_REFUND_INGESTION 与 METRIC_DEFINITION_UPGRADE；(v1,S0)->(v2,S1) 同时变化时按 D-6 报告两种计算顺序并标记 MIXED_CAUSE",
                support_type=EvidenceSupportType.X1,
                book_section="Ch14 14.1.2 / 14.2.3 / 14.5 (表 14-6)",
                local_verification_anchor="r2 vs m2 vs mixed_cause_decomposition",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB06-C2",
                statement="五态就绪门禁按指标血缘动态决定依赖表，完整覆盖 READY/INCOMPLETE/REVIEW_REQUIRED/UNKNOWN/EVIDENCE_MISMATCH；账本由数据库触发器硬性禁止 UPDATE/DELETE，支持 r1 SHA-256 校验与重放",
                support_type=EvidenceSupportType.D1,
                book_section="Ch14 14.3.2 / 14.4.1 (表 14-3, 表 14-4)",
                local_verification_anchor="trigger blocks UPDATE/DELETE; replay r1 == 25000 & sha256_matches",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB06-C3",
                statement="物理快照过期后仅能返回 NON_RECOMPUTABLE_SNAPSHOT_EXPIRED；本实验用本地 DuckDB/SQLite 视图模拟语义层 [D1]，不使用真实 Wren 引擎",
                support_type=EvidenceSupportType.D1,
                book_section="Ch14 14.4.2",
                local_verification_anchor="expired_snapshot_replay.replay_status == NON_RECOMPUTABLE_SNAPSHOT_EXPIRED",
            ).to_dict(),
        ]


if __name__ == "__main__":
    raise SystemExit(Lab06LateDataRevision.cli_main())
