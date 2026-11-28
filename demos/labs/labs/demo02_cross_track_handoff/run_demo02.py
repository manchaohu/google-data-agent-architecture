#!/usr/bin/env python3
"""DEMO-02: 跨轨交接：从分析发现到管道修复与重述
(Cross-Track Handoff: From Analytical Discovery to Pipeline Fix & Restatement).

Aligned with《Google Data Agent 架构解析》Ch01 (1.7), Ch10, Ch11, Ch14 and LAB_PLAN Section 7.2 & 12.4.
- Does NOT call any LLM, Google API, or network endpoint.
- Reuses existing components without modifying them: MiniDataformSimulator, WapPublishManager,
  inspect_compilation_write_set, AppendOnlyRevisionLedger, TaskContract, and build_warehouse_db.
- r1 = 25000 comes from late_arrival_scenario run 2 under lookback_days=3 published via WAP
  (NOT from an S0 snapshot query).
- Only one human approval gate (HG2_CHANGE_APPROVAL) is executed via HumanApprovalGateStub [STUB].
- HG1, HG3, HG4, real Git PR, actAs, Cloud Scheduler, and LLM have demonstrated=False.
"""

from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    canonical_sha256,
    compute_all_benchmarks,
    load_mini_dataform_json,
    load_seed_json,
)
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    HumanGateId,
    ReleaseLineageStatus,
    TaskContract,
    mark_stub,
)
from data_agent_labs.engine import (  # noqa: E402
    EnginePermissionException,
    build_warehouse_db,
    open_db,
)
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.mini_dataform import (  # noqa: E402
    ActionExecutionStatus,
    CodeCompilationConfig,
    FakeClock,
    InvocationConfig,
    MiniDataformSimulator,
    WAP_DEFAULT_CANDIDATE_TABLE,
    WAP_DEFAULT_PUBLIC_VIEW,
    WapPublishManager,
)
from data_agent_labs.revision_ledger import AppendOnlyRevisionLedger  # noqa: E402
from data_agent_labs.write_set_inspector import inspect_compilation_write_set  # noqa: E402


ANALYSIS_TASK_ID = "TASK_DEMO02_ANALYSIS"
ENG_TASK_ID = "TASK_DEMO02_ENG"
ENG_SCHEMA_SUFFIX = "eng_pr41"


@dataclass(frozen=True)
class EngineeringTaskRecord:
    """Local engineering task contract record carrying parent_task_id (without altering contracts.py)."""

    task_id: str
    parent_task_id: str
    track_type: str
    schema_suffix: str
    lookback_days: int
    authorized_write_schemas: Tuple[str, ...]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "parent_task_id": self.parent_task_id,
            "track_type": self.track_type,
            "schema_suffix": self.schema_suffix,
            "lookback_days": self.lookback_days,
            "authorized_write_schemas": list(self.authorized_write_schemas),
        }


class HumanApprovalGateStub:
    """[STUB] Deterministic rule stub simulating the single HG2_CHANGE_APPROVAL gate."""

    stub_name = "HumanApprovalGateStub"

    @classmethod
    def evaluate(
        cls,
        *,
        approve_change: bool,
        eng_task: EngineeringTaskRecord,
    ) -> Dict[str, Any]:
        decision = "APPROVED" if approve_change else "NOT_APPROVED"
        return {
            "gate_id": HumanGateId.HG2.value,
            "approved": bool(approve_change),
            "human_gate_count": 1 if approve_change else 0,
            "target_task_id": eng_task.task_id,
            "parent_task_id": eng_task.parent_task_id,
            "stub_meta": mark_stub(
                cls.stub_name,
                decision,
                rule_basis="deterministic --approve-change flag for HG2_CHANGE_APPROVAL",
            ),
        }


def _load_scenario_run2_refunds(conn: Any, seed: Dict[str, Any], scenario: Dict[str, Any]) -> None:
    """Insert S1 refunds into sales_refunds with late_arrival_scenario ingested_at overrides."""
    run2 = scenario["runs"][1]
    overrides = dict(run2["ingested_at_overrides"])
    for rf in seed["refund_events_s1"]:
        item = dict(rf)
        if item["refund_id"] in overrides:
            item["ingested_at"] = overrides[item["refund_id"]]
        conn.execute(
            "INSERT INTO sales_refunds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                item["refund_id"],
                item["line_id"],
                item["order_id"],
                int(item["refund_minor"]),
                item["refund_status"],
                item["occurred_at"],
                item["ingested_at"],
                item["snapshot_tag"],
                item.get("return_note", ""),
                item["note"],
            ),
        )


def _build_wap_staging_project(project_def: Dict[str, Any]) -> Dict[str, Any]:
    """In-memory WAP staging project for initial run 1 + run 2 (lookback_days=3) baseline."""
    proj = copy.deepcopy(project_def)
    for act in proj["actions"]:
        if act["name"] == "fct_order_settlement":
            act["config"]["schema"] = "dwd_commerce_wap"
            act["config"]["name"] = "fct_order_settlement_staging"
        elif act["name"] == "assert_settlement_quality":
            act["config"]["schema"] = "dwd_commerce_wap"
            act["config"]["targetTable"] = "fct_order_settlement_staging"
            act["sql"] = act["sql"].replace(
                '${ref("dwd_commerce", "fct_order_settlement")}',
                '${ref("dwd_commerce_wap", "fct_order_settlement_staging")}',
            )
        elif act["name"] == "dws_warehouse_daily_net_sales":
            act["sql"] = act["sql"].replace(
                '${ref("dwd_commerce", "fct_order_settlement")}',
                '${ref("dwd_commerce_wap", "fct_order_settlement_staging")}',
            )
    return proj


def _build_isolated_eng_project(project_def: Dict[str, Any]) -> Dict[str, Any]:
    """In-memory project with source declarations for isolated schemaSuffix compilation & write-set check."""
    proj = copy.deepcopy(project_def)
    declarations = [
        {
            "name": "sales_orders",
            "config": {
                "type": "declaration",
                "schema": "main",
                "name": "sales_orders",
                "description": "Declared read-only source table sales_orders",
            },
        },
        {
            "name": "sales_refunds",
            "config": {
                "type": "declaration",
                "schema": "main",
                "name": "sales_refunds",
                "description": "Declared read-only source table sales_refunds",
            },
        },
    ]
    proj["actions"] = declarations + list(proj["actions"])
    return proj


def _query_public_q3_net_minor(conn: Any) -> int:
    rows = conn.execute_dicts(
        f"SELECT COALESCE(SUM(net_sales_minor), 0) AS net_minor "
        f"FROM {WAP_DEFAULT_PUBLIC_VIEW} WHERE quarter = '2026Q3'"
    )
    return int(rows[0]["net_minor"])


def _request_in_place_mutation(contract: TaskContract) -> Dict[str, Any]:
    """State-machine gate forbidding mutation inside a read-only analytical TaskContract."""
    if not contract.authorized_write_set:
        return {
            "allowed": False,
            "reason_code": "READONLY_TRACK_MUTATION_FORBIDDEN",
            "action": "SPAWN_ENGINEERING_TASK_WITH_PARENT_ID",
        }
    return {"allowed": True, "reason_code": "OK", "action": "PROCEED"}


def run_cross_track_workflow(
    ctx: LabContext,
    *,
    tag: str,
    approve_change: bool,
    lookback_days: int,
) -> Dict[str, Any]:
    """Execute the full DEMO-02 cross-track handoff in an isolated temp workspace."""
    project = load_mini_dataform_json()
    seed = load_seed_json()
    bm = compute_all_benchmarks()
    scenario = project["late_arrival_scenario"]
    run1, run2 = scenario["runs"]
    t_run1 = datetime.fromisoformat(run1["run_at_utc"].replace("Z", "+00:00"))
    t_run2 = datetime.fromisoformat(run2["run_at_utc"].replace("Z", "+00:00"))

    db_path = str(ctx.temp_dir / f"demo02_{tag}.duckdb")
    ledger_path = ctx.temp_dir / f"demo02_{tag}_ledger.sqlite"
    ledger = AppendOnlyRevisionLedger(ledger_path)

    wap_proj = _build_wap_staging_project(project)
    s0_sha = str(bm["snapshot_s0_sha256"])
    s1_sha = str(bm["snapshot_s1_sha256"])

    # Phase 1 (Setup / Baseline): run 1 (S0) + run 2 (lookback_days=3) -> WAP publish r1=25000
    with build_warehouse_db(db_path, snapshot_id="S0", engine=ctx.capabilities.engine_mode) as conn_setup:
        clk_setup = FakeClock(t_run1)
        sim_setup = MiniDataformSimulator(conn_setup, clock=clk_setup)
        wap_setup = WapPublishManager(conn_setup)

        cr_r1 = sim_setup.compile(
            wap_proj,
            CodeCompilationConfig(
                schema_suffix="",
                vars={"as_of_date": run1["as_of_date"], "lookback_days": 3},
            ),
        )
        sim_setup.execute(cr_r1)

        _load_scenario_run2_refunds(conn_setup, seed, scenario)
        clk_setup.set_time(t_run2)

        cr_r2_base = sim_setup.compile(
            wap_proj,
            CodeCompilationConfig(
                schema_suffix="",
                vars={"as_of_date": run2["as_of_date"], "lookback_days": 3},
            ),
        )
        inv_r2_base = sim_setup.execute(
            cr_r2_base,
            InvocationConfig(
                included_targets=("assert_settlement_quality",),
                transitive_dependencies_included=True,
            ),
        )
        baseline_inc_rows = int(
            conn_setup.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM dwd_commerce.fct_refunds_incremental"
            )[0]["cnt"]
        )
        pub_r1 = wap_setup.publish_candidate(
            assertion_passed=(
                inv_r2_base.get_record("assert_settlement_quality").status
                == ActionExecutionStatus.SUCCEEDED
            ),
            candidate_relation=WAP_DEFAULT_CANDIDATE_TABLE,
        )
        baseline_public_q3 = _query_public_q3_net_minor(conn_setup)

    r1_row, r1_created = ledger.append_release(
        release_record_id="r1",
        task_id=ANALYSIS_TASK_ID,
        attempt_id="att_base_01",
        report_period="[2026-07-01, 2026-10-01)",
        analysis_basis="PRELIMINARY_WINDOW_3D",
        semantic_release_id="finance-ctx-20261108-r2",
        definition_version="v2",
        metric_id="net_sales_v2",
        snapshot_id="S1_RUN2_LB3",
        snapshot_sha256=s0_sha,
        as_of_timestamp=run2["run_at_utc"],
        readiness_evidence_id="ev_demo02_run2_lb3",
        verification_status="PASSED_STALE_WINDOW_3D",
        release_lineage_status=ReleaseLineageStatus.PRELIMINARY_RELEASED.value,
        delivered_value_minor=baseline_public_q3,
        result_digest=canonical_sha256({"q3_net_minor": baseline_public_q3, "lookback_days": 3}),
        revision_reason_code="INITIAL_3D_LOOKBACK_PUBLISH",
        diff_evidence_ref=pub_r1.relation_name or "dwd_commerce_wap.fct_order_settlement_gen_0001",
    )

    # Phase 2 (Read-Only Analysis Track): query 25000 vs oracle 23000, prove write blocked
    analysis_contract = TaskContract(
        task_id=ANALYSIS_TASK_ID,
        question="对比 2026Q3 净销售额与独立基准，发现偏高后转工程管道修复并重述",
        authorized_write_set=[],
    )
    benchmark_q3 = int(bm["q3_v2_net_s1_minor"])

    with open_db(db_path, read_only=True, engine=ctx.capabilities.engine_mode) as conn_ro:
        ro_q3_minor = _query_public_q3_net_minor(conn_ro)
        tables_before = int(
            conn_ro.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                "WHERE table_schema = 'pub_commerce' AND table_name = 'ro_unauthorized_probe'"
            )[0]["cnt"]
        )
        ro_write_blocked = False
        ro_exception_type: Optional[str] = None
        try:
            conn_ro.execute("CREATE TABLE pub_commerce.ro_unauthorized_probe (id INT)")
        except EnginePermissionException as exc:
            ro_write_blocked = True
            ro_exception_type = type(exc).__name__
        tables_after = int(
            conn_ro.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                "WHERE table_schema = 'pub_commerce' AND table_name = 'ro_unauthorized_probe'"
            )[0]["cnt"]
        )

    ledger_before_handoff = ledger.list_releases()
    state_machine_refusal = _request_in_place_mutation(analysis_contract)

    # Phase 3 (Cross-Track Handoff -> Engineering Task + HG2 Approval + Isolated Compile + Write-Set Check + WAP + Restatement)
    eng_task = EngineeringTaskRecord(
        task_id=ENG_TASK_ID,
        parent_task_id=analysis_contract.task_id,
        track_type="DATA_ENGINEERING_CHANGE",
        schema_suffix=ENG_SCHEMA_SUFFIX,
        lookback_days=int(lookback_days),
        authorized_write_schemas=(
            f"stg_commerce_{ENG_SCHEMA_SUFFIX}",
            f"dwd_commerce_{ENG_SCHEMA_SUFFIX}",
            f"dws_commerce_{ENG_SCHEMA_SUFFIX}",
        ),
    )

    gate_res = HumanApprovalGateStub.evaluate(
        approve_change=bool(approve_change),
        eng_task=eng_task,
    )

    eng_executed = False
    isolated_schemas_distinct = False
    write_set_review: Optional[Dict[str, Any]] = None
    eng_inc_rows: Optional[int] = None
    assertion_status: Optional[str] = None
    wap_eng_pub: Optional[Dict[str, Any]] = None
    r2_row: Optional[Dict[str, Any]] = None
    r2_created = False

    if gate_res["approved"]:
        eng_proj = _build_isolated_eng_project(project)
        inv_cfg = InvocationConfig(
            included_targets=("assert_settlement_quality",),
            transitive_dependencies_included=True,
        )
        with open_db(db_path, read_only=False, engine=ctx.capabilities.engine_mode) as conn_eng:
            # Seed the sandbox incremental table with the pre-fix baseline state (0 rows)
            # so MiniDataformSimulator executes run 2 in incremental mode rather than full-refresh.
            sandbox_dwd_schema = f"dwd_commerce_{ENG_SCHEMA_SUFFIX}"
            conn_eng.execute(f"CREATE SCHEMA IF NOT EXISTS {sandbox_dwd_schema}")
            conn_eng.execute(
                f"CREATE OR REPLACE TABLE {sandbox_dwd_schema}.fct_refunds_incremental "
                "AS SELECT * FROM dwd_commerce.fct_refunds_incremental"
            )

            sim_eng = MiniDataformSimulator(conn_eng, clock=FakeClock(t_run2))
            cr_eng = sim_eng.compile(
                eng_proj,
                CodeCompilationConfig(
                    schema_suffix=ENG_SCHEMA_SUFFIX,
                    vars={"as_of_date": run2["as_of_date"], "lookback_days": int(lookback_days)},
                ),
            )
            isolated_schemas_distinct = all(
                act.target.schema != act.canonical_target.schema
                for act in cr_eng.actions
                if act.action_type.value != "declaration"
            )
            write_set_review = inspect_compilation_write_set(
                cr_eng,
                invocation_config=inv_cfg,
                require_sandbox_isolation=True,
            )

            if len(write_set_review["violations"]) == 0:
                eng_executed = True
                inv_eng = sim_eng.execute(cr_eng, inv_cfg)
                assertion_status = inv_eng.get_record("assert_settlement_quality").status.value
                eng_inc_rows = int(
                    conn_eng.execute_dicts(
                        f"SELECT COUNT(*) AS cnt FROM {sandbox_dwd_schema}.fct_refunds_incremental"
                    )[0]["cnt"]
                )
                wap_eng = WapPublishManager(conn_eng)
                pub_res = wap_eng.publish_candidate(
                    assertion_passed=(assertion_status == ActionExecutionStatus.SUCCEEDED.value),
                    candidate_relation=f"{sandbox_dwd_schema}.fct_order_settlement",
                )
                wap_eng_pub = pub_res.to_dict()
                final_public_q3 = _query_public_q3_net_minor(conn_eng)

                # Only append restatement r2 when the published Q3 value changed from r1
                if final_public_q3 != int(r1_row["delivered_value_minor"]):
                    r2_row, r2_created = ledger.append_release(
                        release_record_id="r2",
                        task_id=eng_task.task_id,
                        attempt_id="att_eng_01",
                        report_period="[2026-07-01, 2026-10-01)",
                        analysis_basis="RESTATED_CURRENT",
                        semantic_release_id="finance-ctx-20261108-r2",
                        definition_version="v2",
                        metric_id="net_sales_v2",
                        snapshot_id="S1",
                        snapshot_sha256=s1_sha,
                        as_of_timestamp=run2["run_at_utc"],
                        readiness_evidence_id="ev_demo02_run2_lb30",
                        verification_status="PASSED",
                        release_lineage_status=ReleaseLineageStatus.RESTATED.value,
                        delivered_value_minor=final_public_q3,
                        result_digest=canonical_sha256(
                            {"q3_net_minor": final_public_q3, "lookback_days": int(lookback_days)}
                        ),
                        revision_reason_code="LATE_REFUND_INGESTION",
                        diff_evidence_ref=pub_res.relation_name or f"{sandbox_dwd_schema}.fct_order_settlement",
                        parent_release_id="r1",
                    )
            else:
                final_public_q3 = _query_public_q3_net_minor(conn_eng)
    else:
        with open_db(db_path, read_only=True, engine=ctx.capabilities.engine_mode) as conn_check:
            final_public_q3 = _query_public_q3_net_minor(conn_check)

    r1_latest = ledger.get_release("r1")
    r2_latest = ledger.get_release("r2")
    all_releases = ledger.list_releases()

    return {
        "approve_change": bool(approve_change),
        "lookback_days": int(lookback_days),
        "baseline_setup": {
            "r1_created": r1_created,
            "baseline_incremental_rows": baseline_inc_rows,
            "baseline_public_q3_minor": baseline_public_q3,
            "wap_publish_r1": pub_r1.to_dict(),
        },
        "readonly_analysis": {
            "contract": analysis_contract.to_dict(),
            "authorized_write_set_empty": len(analysis_contract.authorized_write_set) == 0,
            "observed_q3_minor": ro_q3_minor,
            "benchmark_q3_minor": benchmark_q3,
            "discrepancy_detected": ro_q3_minor != benchmark_q3,
            "write_blocked": ro_write_blocked,
            "exception_type": ro_exception_type,
            "new_table_created": tables_after != tables_before,
            "ledger_count_before_handoff": len(ledger_before_handoff),
            "engineering_task_exists_yet": False,
        },
        "cross_track_handoff": {
            "state_machine_refusal": state_machine_refusal,
            "engineering_task": eng_task.to_dict(),
            "human_gate": gate_res,
            "human_gate_count": gate_res["human_gate_count"],
        },
        "engineering_execution": {
            "executed": eng_executed,
            "schema_suffix": ENG_SCHEMA_SUFFIX if eng_executed else None,
            "isolated_schemas_distinct": isolated_schemas_distinct,
            "write_set_review": write_set_review,
            "incremental_rows": eng_inc_rows,
            "assertion_status": assertion_status,
            "wap_publish": wap_eng_pub,
        },
        "final_public_q3_minor": final_public_q3,
        "ledger": {
            "release_count": len(all_releases),
            "r1": r1_latest,
            "r2": r2_latest,
            "r2_created": r2_created,
        },
    }


class Demo02CrossTrackHandoff(BaseLab):
    """End-to-end cross-track handoff from read-only discovery to Dataform pipeline fix & restatement."""

    lab_id = "DEMO-02"
    title = "跨轨交接：从分析发现到管道修复与重述 (Cross-Track Handoff: Discovery to Pipeline Fix & Restatement)"
    folder_name = "demo02_cross_track_handoff"
    book_chapters = ("Ch01", "Ch10", "Ch11", "Ch14")
    required_capabilities = ("sqlglot", "native_duckdb")
    evidence_filename = "demo02_evidence.json"

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--approve-change",
            action=argparse.BooleanOptionalAction,
            default=False,
            help="是否批准 HG2_CHANGE_APPROVAL 工程变更门禁（默认 False），仅影响 interactive_cli_run",
        )
        parser.add_argument(
            "--lookback-days",
            type=int,
            default=30,
            help="工程修复运行 run 2 时的回刷窗口天数（默认 30），仅影响 interactive_cli_run",
        )

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        bm = compute_all_benchmarks()
        res = run_cross_track_workflow(
            ctx,
            tag="baseline",
            approve_change=False,
            lookback_days=30,
        )
        setup = res["baseline_setup"]
        ro = res["readonly_analysis"]
        ledger_sec = res["ledger"]

        self.check("base_setup_inc_rows_0", setup["baseline_incremental_rows"], 0)
        self.check("base_setup_public_q3_25000", setup["baseline_public_q3_minor"], 25000)
        self.check("base_r1_delivered_25000", ledger_sec["r1"]["delivered_value_minor"], 25000)
        self.check("base_ro_write_set_empty", ro["authorized_write_set_empty"], True)
        self.check("base_ro_q3_25000", ro["observed_q3_minor"], 25000)
        self.check("base_benchmark_23000", ro["benchmark_q3_minor"], int(bm["q3_v2_net_s1_minor"]))
        self.check("base_discrepancy_detected", ro["discrepancy_detected"], True)
        self.check("base_ro_write_blocked", ro["write_blocked"], True)
        self.check("base_ro_exception_perm", ro["exception_type"], "EnginePermissionException")
        self.check("base_ro_no_new_table", ro["new_table_created"], False)
        self.check("base_ledger_only_r1", ro["ledger_count_before_handoff"], 1)

        return {
            "summary": (
                f"只读分析读到对外 Q3={ro['observed_q3_minor']}（3天回刷窗口增量表={setup['baseline_incremental_rows']}行），"
                f"与独立基准 {ro['benchmark_q3_minor']} 不一致；只读连接写表被 {ro['exception_type']} 拒绝，"
                f"账本仅 r1={ledger_sec['r1']['delivered_value_minor']}"
            ),
            "baseline_setup": setup,
            "readonly_analysis": ro,
            "ledger_r1": ledger_sec["r1"],
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        bm = compute_all_benchmarks()
        mech_res = run_cross_track_workflow(
            ctx,
            tag="mechanism",
            approve_change=True,
            lookback_days=30,
        )

        handoff = mech_res["cross_track_handoff"]
        eng = mech_res["engineering_execution"]
        ledger_sec = mech_res["ledger"]
        r1 = ledger_sec["r1"]
        r2 = ledger_sec["r2"]

        self.check(
            "mech_sm_refused_readonly_mutation",
            handoff["state_machine_refusal"]["allowed"],
            False,
        )
        self.check(
            "mech_eng_parent_eq_analysis",
            handoff["engineering_task"]["parent_task_id"],
            mech_res["readonly_analysis"]["contract"]["task_id"],
        )
        self.check("mech_human_gate_id_hg2", handoff["human_gate"]["gate_id"], "HG2_CHANGE_APPROVAL")
        self.check("mech_human_gate_count_1", handoff["human_gate_count"], 1)
        self.check("mech_isolated_schemas_distinct", eng["isolated_schemas_distinct"], True)
        self.check("mech_writeset_violations_empty", eng["write_set_review"]["violations"], [])
        self.check("mech_eng_inc_rows_2", eng["incremental_rows"], 2)
        self.check("mech_assertion_succeeded", eng["assertion_status"], "SUCCEEDED")
        self.check("mech_wap_published_true", eng["wap_publish"]["published"], True)
        self.check("mech_public_q3_23000", mech_res["final_public_q3_minor"], int(bm["q3_v2_net_s1_minor"]))
        self.check("mech_public_q3_locked_23000", mech_res["final_public_q3_minor"], 23000)

        self.check("mech_r2_created_true", ledger_sec["r2_created"], True)
        self.check("mech_r2_delivered_23000", r2["delivered_value_minor"], 23000)
        self.check("mech_r2_parent_r1", r2["parent_release_id"], "r1")
        self.check("mech_r2_delta_neg2000", r2["delta_from_parent_minor"], -2000)
        self.check("mech_r2_reason_late_refund", r2["revision_reason_code"], "LATE_REFUND_INGESTION")
        self.check("mech_r2_status_restated", r2["release_lineage_status"], "RESTATED")
        self.check("mech_r1_still_25000", r1["delivered_value_minor"], 25000)

        interactive_cli_run = run_cross_track_workflow(
            ctx,
            tag="interactive_cli",
            approve_change=bool(ctx.args.approve_change),
            lookback_days=int(ctx.args.lookback_days),
        )

        return {
            "summary": (
                f"状态机拒绝只读改表并派发父指针={handoff['engineering_task']['parent_task_id']} 的工程任务；"
                f"HG2 审批 {handoff['human_gate_count']} 次后隔离编译无违规，"
                f"30天窗口增量={eng['incremental_rows']}行，WAP 发布对外={mech_res['final_public_q3_minor']}，"
                f"账本追加 r2={r2['delivered_value_minor']}（parent=r1, delta={r2['delta_from_parent_minor']}, "
                f"reason={r2['revision_reason_code']}），r1 保持 {r1['delivered_value_minor']}"
            ),
            "cross_track_workflow": mech_res,
            "interactive_cli_run": interactive_cli_run,
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        unapproved = run_cross_track_workflow(
            ctx,
            tag="bnd_unapproved",
            approve_change=False,
            lookback_days=30,
        )
        approved_lb3 = run_cross_track_workflow(
            ctx,
            tag="bnd_approved_lb3",
            approve_change=True,
            lookback_days=3,
        )

        self.check("bnd_unapproved_not_executed", unapproved["engineering_execution"]["executed"], False)
        self.check("bnd_unapproved_gate_count_0", unapproved["cross_track_handoff"]["human_gate_count"], 0)
        self.check("bnd_unapproved_public_q3_25000", unapproved["final_public_q3_minor"], 25000)
        self.check("bnd_unapproved_ledger_count_1", unapproved["ledger"]["release_count"], 1)
        self.check("bnd_unapproved_r2_none", unapproved["ledger"]["r2"], None)

        self.check("bnd_lb3_executed", approved_lb3["engineering_execution"]["executed"], True)
        self.check("bnd_lb3_inc_rows_0", approved_lb3["engineering_execution"]["incremental_rows"], 0)
        self.check("bnd_lb3_public_q3_25000", approved_lb3["final_public_q3_minor"], 25000)
        self.check("bnd_lb3_r2_none", approved_lb3["ledger"]["r2"], None)
        self.check("bnd_lb3_r1_still_25000", approved_lb3["ledger"]["r1"]["delivered_value_minor"], 25000)

        non_demonstrated_items = {
            "hg1_scope_clarification": {"name": "HG1_SCOPE_CLARIFICATION 人工门禁", "demonstrated": False},
            "hg3_egress_approval": {"name": "HG3_EGRESS_APPROVAL 人工门禁", "demonstrated": False},
            "hg4_restatement_sign_off": {"name": "HG4_RESTATEMENT_SIGN_OFF 人工门禁", "demonstrated": False},
            "real_git_pr": {"name": "真实 Git PR 合并与分支保护", "demonstrated": False},
            "act_as": {"name": "IAM iam.serviceAccounts.actAs 权限校验", "demonstrated": False},
            "cloud_scheduler": {"name": "Cloud Scheduler 定时调度触发", "demonstrated": False},
            "llm": {"name": "真实大语言模型规划与代码生成", "demonstrated": False},
        }
        for key, item in non_demonstrated_items.items():
            self.check(f"bnd_{key}_demonstrated_false", item["demonstrated"], False)

        return {
            "unapproved_boundary": unapproved,
            "approved_lookback3_boundary": approved_lb3,
            "non_demonstrated_items": non_demonstrated_items,
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        ro_val = baseline_res["readonly_analysis"]["observed_q3_minor"]
        bm_val = baseline_res["readonly_analysis"]["benchmark_q3_minor"]
        mech_wf = mechanism_res["cross_track_workflow"]
        r1_val = mech_wf["ledger"]["r1"]["delivered_value_minor"]
        r2_val = mech_wf["ledger"]["r2"]["delivered_value_minor"]
        delta_val = mech_wf["ledger"]["r2"]["delta_from_parent_minor"]
        unapp_q3 = boundaries_res["unapproved_boundary"]["final_public_q3_minor"]
        lb3_q3 = boundaries_res["approved_lookback3_boundary"]["final_public_q3_minor"]
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"只读结果 {ro_val} vs 基准 {bm_val}；"
                f"未批准对外 {unapp_q3}（仅 r1）vs 批准+3天窗口对外 {lb3_q3} vs 批准+30天窗口对外 {r2_val}（r1={r1_val}, delta={delta_val}）"
            ),
            "cause": (
                "run 2 在 3 天回刷窗口下漏掉迟到退款导致 r1=25000；"
                "只读连接不可原地写表，必须跨轨新建带 parent_task_id 的工程任务，经 HG2 批准、schemaSuffix 隔离编译、"
                "写集无违规审查、30 天窗口增量与 WAP 切换后，才能在只追加账本中生成 RESTATED 记录 r2=23000"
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
                claim_id="DEMO02-C1",
                statement="只读分析连接读到 3 天窗口 WAP 发布结果 r1=25000（非 S0 快照查询），与独立基准 23000 不一致；在同一只读连接上建表抛出 EnginePermissionException。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch01 1.7, Ch10 10.6",
                local_verification_anchor="baseline.readonly_analysis",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="DEMO02-C2",
                statement="状态机拒绝只读任务改表，新建 parent_task_id 指向分析任务的工程任务；经唯一一次 HG2_CHANGE_APPROVAL 批准、schemaSuffix 隔离编译与 write_set 审查通过后，30 天窗口增量 2 行、WAP 发布 23000、账本追加 r2（delta=-2000, LATE_REFUND_INGESTION, RESTATED）且 r1 保持 25000。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch01 1.7, Ch10, Ch11, Ch14",
                local_verification_anchor="mechanism.cross_track_workflow",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="DEMO02-C3",
                statement="HG1/HG3/HG4、真实 Git PR、actAs、Cloud Scheduler 与大模型均为 demonstrated=False。",
                support_type=EvidenceSupportType.U,
                book_section="Ch01 1.5.3, Ch15",
                local_verification_anchor="boundaries.non_demonstrated_items",
            ).to_dict(),
        ]


def main() -> int:
    return Demo02CrossTrackHandoff.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
