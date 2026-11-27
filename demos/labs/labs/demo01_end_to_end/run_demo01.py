#!/usr/bin/env python3
"""DEMO-01: 从业务问题到可追溯交付（端到端闭环与 Thin Service）.

Aligned with《Google Data Agent 架构解析》Ch01, Ch06-Ch09, Ch12, Ch13
and LAB_PLAN Section 7.1 (R1 revision):
1. Real L1-L3 verification (AST contract scope, 1:N pre-agg & _minor precision, job receipt & truncation).
2. Conclusion & L6 narrative synthesized dynamically from computed metrics; causal speculation stripped in L6.
3. Static AST authorization (AstPolicyGate.check_sql) with strictly single SQL execution (no duplicate query).
4. Cross-process crash & WAL recovery reusing LAB-01 pattern (os._exit(42) after DONE, recover with 0 re-runs).
5. Explicit separation between context_budget_chars and [SIMULATED] sim_budget_tokens.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.authz import ROLE_POLICIES  # noqa: E402
from data_agent_labs.benchmarks import (  # noqa: E402
    canonical_sha256,
    compute_qoq_breakdown,
    load_seed_json,
)
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    ReadinessState,
    ReleaseLineageStatus,
    TaskContract,
    TaskLifecycleStage,
    mark_simulated,
)
from data_agent_labs.demo_service import (  # noqa: E402
    DataAgentThinService,
    post_process_qoq_l5,
    verify_l1_contract_alignment,
    verify_l2_pre_agg_and_precision,
    verify_l3_job_and_completeness,
    verify_l6_narrative,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.stubs.demo_stub import NarrativeDraftStub  # noqa: E402

DEFAULT_PERMISSIONS = (
    "bigquery.tables.getData:sales.orders",
    "bigquery.tables.getData:sales.refunds",
)

NAIVE_UNPREAGGREGATED_JOIN_SQL = """
SELECT
    CASE
        WHEN o.sale_date >= ? AND o.sale_date < ? THEN 'Q2'
        ELSE 'Q3'
    END AS quarter,
    o.product_id AS product_id,
    SUM(o.discounted_minor) - COALESCE(SUM(r.refund_minor), 0) AS net_minor
FROM sales_orders o
LEFT JOIN sales_refunds r
    ON o.line_id = r.line_id
   AND r.refund_status = 'settled'
WHERE o.status = 'paid'
  AND o.is_test_account = FALSE
  AND o.sale_date >= ?
  AND o.sale_date < ?
GROUP BY 1, o.product_id
ORDER BY 1, o.product_id
""".strip()


def _date_param(val: str, engine_mode: str) -> Any:
    return datetime.date.fromisoformat(val) if engine_mode == "native" else val


class Demo01EndToEnd(BaseLab):
    lab_id = "DEMO-01"
    title = "从业务问题到可追溯交付（端到端闭环与 Thin Service）"
    folder_name = "demo01_end_to_end"
    book_chapters = ("Ch01", "Ch06-Ch09", "Ch12", "Ch13")
    required_capabilities = ("sqlglot",)

    def __init__(self, *, seed_data: Optional[Dict[str, Any]] = None) -> None:
        super().__init__()
        self._override_seed_data = copy.deepcopy(seed_data) if seed_data is not None else None

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--seed-file",
            default=None,
            help="Optional path to custom seed_orders_refunds JSON file (dataset replacement verification)",
        )
        parser.add_argument(
            "--snapshot",
            choices=["S0", "S1", "S2"],
            default="S1",
            help="Warehouse snapshot for interactive CLI run (default: S1)",
        )
        parser.add_argument(
            "--context-budget",
            type=int,
            default=4000,
            help="Character budget passed to Context Gateway for interactive run (default: 4000)",
        )
        parser.add_argument(
            "--principal",
            default="role:finance_analyst",
            help="Caller principal role for interactive run (default: role:finance_analyst)",
        )

    def _active_seed(self, ctx: LabContext) -> Dict[str, Any]:
        if hasattr(ctx, "_demo01_seed"):
            return getattr(ctx, "_demo01_seed")
        if self._override_seed_data is not None:
            seed = copy.deepcopy(self._override_seed_data)
        elif getattr(ctx.args, "seed_file", None):
            with Path(ctx.args.seed_file).open("r", encoding="utf-8") as f:
                seed = json.load(f)
        else:
            seed = load_seed_json()
        setattr(ctx, "_demo01_seed", seed)
        return seed

    def _active_seed_file(self, ctx: LabContext) -> Path:
        seed_path = ctx.temp_dir / "active_seed.json"
        if not seed_path.exists():
            seed_path.write_text(
                json.dumps(self._active_seed(ctx), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return seed_path

    def _oracle_for(
        self,
        seed: Dict[str, Any],
        snapshot_id: str = "S1",
        principal: str = "role:finance_analyst",
    ) -> Dict[str, Any]:
        refund_key = {"S0": "refund_events_s0", "S1": "refund_events_s1", "S2": "refund_events_s2"}[
            snapshot_id
        ]
        rls_region = ROLE_POLICIES.get(principal, {}).get("rls_region")
        orders_scoped = [
            o
            for o in seed["sales_orders"]
            if rls_region is None or o.get("region") == rls_region
        ]
        return compute_qoq_breakdown(orders_scoped, seed[refund_key])

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        seed = self._active_seed(ctx)
        engine_mode = ctx.capabilities.engine_mode
        oracle_s1 = self._oracle_for(seed, snapshot_id="S1", principal="role:finance_analyst")

        wh_path = str(ctx.temp_dir / "baseline_warehouse.db")
        conn = build_warehouse_db(wh_path, snapshot_id="S1", seed_data=seed, engine=engine_mode)
        try:
            params = [
                _date_param("2026-04-01", engine_mode),
                _date_param("2026-07-01", engine_mode),
                _date_param("2026-04-01", engine_mode),
                _date_param("2026-10-01", engine_mode),
            ]
            naive_rows = conn.execute_dicts(NAIVE_UNPREAGGREGATED_JOIN_SQL, params)
        finally:
            conn.close()

        naive_derived = post_process_qoq_l5(naive_rows)
        naive_draft = NarrativeDraftStub.draft_qoq_narrative(
            naive_derived, include_unverified_causal=True
        )
        naive_text = naive_draft["decision"]["draft_text"]

        # Baseline lacks L2 fan-out check, L6 causal guard, and WAL recovery
        self.check(
            "baseline_fanout_inflates_q3_over_oracle",
            naive_derived["q3_total_net_minor"] > oracle_s1["q3_net_minor"],
            True,
        )
        self.check(
            "baseline_keeps_unverified_causal_claim",
            "仓库缺货" in naive_text and "竞品降价" in naive_text,
            True,
        )

        return {
            "naive_sql_rows": naive_rows,
            "naive_derived": naive_derived,
            "oracle_s1_net_minor": oracle_s1["q3_net_minor"],
            "naive_unverified_narrative": naive_text,
            "unverified_causal_retained": True,
            "summary": (
                f"无治理基线因 1:N 未预聚合直连将 2026Q3 虚增至 {naive_derived['q3_total_net_minor']} 分"
                f"（正确口径 {oracle_s1['q3_net_minor']} 分），且保留未验证归因与缺乏断线续传"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        seed = self._active_seed(ctx)
        seed_file = self._active_seed_file(ctx)
        engine_mode = ctx.capabilities.engine_mode

        # 1. Governed Thin Service End-to-End Run (S1, single physical SQL call)
        oracle_s1 = self._oracle_for(seed, snapshot_id="S1", principal="role:finance_analyst")
        wh_normal = str(ctx.temp_dir / "governed_warehouse_s1.db")
        state_normal = str(ctx.temp_dir / "governed_state_s1.db")
        build_warehouse_db(wh_normal, snapshot_id="S1", seed_data=seed, engine=engine_mode).close()

        svc = DataAgentThinService(
            state_normal,
            wh_normal,
            seed_data=seed,
            engine=engine_mode,
        )
        contract_normal = TaskContract(
            task_id="task_demo01_e2e_s1",
            question="请分析 2026Q3 较 2026Q2 净销售额环比变化、各产品算术贡献及原因",
            principal="role:finance_analyst",
        )
        normal_status = svc.submit_task(
            run_id="run_normal_s1",
            contract=contract_normal,
            caller_permissions=DEFAULT_PERMISSIONS,
            context_budget_chars=4000,
            snapshot_id="S1",
            include_unverified_causal_draft=True,
        )
        normal_bundle = svc.get_run_result_and_evidence("run_normal_s1")
        normal_res = normal_bundle["result"]
        normal_ev = normal_bundle["evidence_pack"]
        l1_l6 = normal_ev["l1_l6_verification"]

        self.check("normal_stage_completed", normal_status["lifecycle_stage"], "COMPLETED")
        self.check("normal_release_formal", normal_status["release_status"], "FORMAL_RELEASED")
        self.check("normal_single_sql_execution", normal_ev["physical_tool_calls"], 1)
        self.check("normal_single_publication", normal_ev["publication_count"], 1)
        self.check("normal_l1_passed", l1_l6["l1_contract_alignment"]["l1_passed"], True)
        self.check("normal_l2_passed", l1_l6["l2_pre_agg_precision"]["l2_passed"], True)
        self.check("normal_l3_passed", l1_l6["l3_job_completeness"]["l3_passed"], True)
        self.check("normal_l4_ready", l1_l6["l4_readiness_state"], "READY")
        self.check("normal_l5_conservation", l1_l6["l5_conservation_passed"], True)
        self.check("normal_l5_oracle_match", l1_l6["l5_oracle_match"], True)
        self.check("normal_l6_passed", l1_l6["l6_narrative_verification"]["l6_passed"], True)
        self.check(
            "normal_l6_stripped_causal",
            len(normal_res["l6_stripped_unverified_causal_claims"]) >= 1,
            True,
        )
        self.check(
            "normal_l6_clean_text_no_causal",
            "仓库缺货" not in normal_res["l6_verified_narrative"]
            and "竞品降价" not in normal_res["l6_verified_narrative"],
            True,
        )
        self.check("normal_q2_matches_oracle", normal_res["q2_total_net_minor"], oracle_s1["q2_net_minor"])
        self.check("normal_q3_matches_oracle", normal_res["q3_total_net_minor"], oracle_s1["q3_net_minor"])
        self.check("normal_delta_matches_oracle", normal_res["total_delta_minor"], oracle_s1["delta_minor"])
        self.check("normal_pct_matches_oracle", normal_res["total_qoq_pct"], oracle_s1["qoq_pct"])

        # 2. Cross-process interruption & WAL recovery (os._exit(42) after DONE, 0 SQL re-runs)
        wh_rec = str(ctx.temp_dir / "recovery_warehouse_s1.db")
        state_rec = str(ctx.temp_dir / "recovery_state_s1.db")
        build_warehouse_db(wh_rec, snapshot_id="S1", seed_data=seed, engine=engine_mode).close()

        worker_cmd = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker-mode",
            "crash_worker",
            "--state-db",
            state_rec,
            "--warehouse-db",
            wh_rec,
            "--seed-file",
            str(seed_file),
            "--snapshot",
            "S1",
            "--run-id",
            "run_crash_01",
            "--task-id",
            "task_demo01_crash",
            "--engine",
            engine_mode,
            "--principal",
            "role:finance_analyst",
            "--context-budget",
            "4000",
        ]
        child_proc = subprocess.run(
            worker_cmd,
            cwd=str(_LABS_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.check("crash_worker_exit_code_42", child_proc.returncode, 42)

        svc_rec = DataAgentThinService(
            state_rec,
            wh_rec,
            seed_data=seed,
            engine=engine_mode,
        )
        pre_recovery_summary = svc_rec.task_store.get_task_summary("task_demo01_crash", revision_no=1)
        pre_recovery_stage = pre_recovery_summary["plan"]["lifecycle_stage"]
        pre_recovery_phys = svc_rec.job_cp.count_physical_executions("task_demo01_crash")
        self.check("pre_recovery_stage_running", pre_recovery_stage, "RUNNING")
        self.check("pre_recovery_zero_publications", pre_recovery_summary["publication_count"], 0)
        self.check("pre_recovery_physical_exec_1", pre_recovery_phys, 1)

        crash_contract = TaskContract(
            task_id="task_demo01_crash",
            question="请分析 2026Q3 较 2026Q2 净销售额环比变化（断线恢复）",
            principal="role:finance_analyst",
        )
        plan_only = svc_rec.prepare_qoq_execution_plan(
            crash_contract,
            caller_permissions=DEFAULT_PERMISSIONS,
            context_budget_chars=4000,
        )
        rec_status = svc_rec.recover_interrupted_run(
            "run_crash_01",
            crash_contract,
            expected_sql=plan_only["sql"],
            context_budget_chars=4000,
            snapshot_id="S1",
        )
        rec_bundle = svc_rec.get_run_result_and_evidence("run_crash_01")
        rec_res = rec_bundle["result"]
        rec_ev = rec_bundle["evidence_pack"]

        self.check("recovered_stage_completed", rec_status["lifecycle_stage"], "COMPLETED")
        self.check("recovered_release_formal", rec_status["release_status"], "FORMAL_RELEASED")
        self.check("recovered_flag_true", rec_ev["reconciled_from_recovery"], True)
        self.check("recovered_single_sql_zero_rerun", rec_ev["physical_tool_calls"], 1)
        self.check("recovered_single_publication", rec_ev["publication_count"], 1)
        self.check("recovered_q3_matches_oracle", rec_res["q3_total_net_minor"], oracle_s1["q3_net_minor"])

        # 3. Budget separation (context_budget_chars vs [SIMULATED] sim_budget_tokens)
        budget_tight_plan = svc.prepare_qoq_execution_plan(
            contract_normal,
            caller_permissions=DEFAULT_PERMISSIONS,
            context_budget_chars=50,
        )
        self.check("budget_tight_blocked_ready_false", budget_tight_plan["ready"], False)
        self.check(
            "budget_tight_waiting_clarification",
            budget_tight_plan["stage"].value,
            TaskLifecycleStage.WAITING_CLARIFICATION.value,
        )
        self.check(
            "budget_separation_char_and_sim_token",
            normal_ev["budget_separation"]["context_budget_chars"] == 4000
            and normal_ev["budget_separation"]["sim_budget_tokens"]["value"] == contract_normal.sim_budget_tokens
            and normal_ev["budget_separation"]["sim_budget_tokens"]["marker"] == "[SIMULATED]",
            True,
        )

        # 4. Interactive CLI / parameter-driven run (if snapshot/budget/principal customized or default)
        cli_snap = getattr(ctx.args, "snapshot", "S1")
        cli_budget = int(getattr(ctx.args, "context_budget", 4000))
        cli_principal = getattr(ctx.args, "principal", "role:finance_analyst")
        wh_cli = str(ctx.temp_dir / f"cli_warehouse_{cli_snap.lower()}.db")
        state_cli = str(ctx.temp_dir / f"cli_state_{cli_snap.lower()}.db")
        build_warehouse_db(wh_cli, snapshot_id=cli_snap, seed_data=seed, engine=engine_mode).close()
        svc_cli = DataAgentThinService(state_cli, wh_cli, seed_data=seed, engine=engine_mode)
        cli_contract = TaskContract(
            task_id=f"task_demo01_cli_{cli_snap.lower()}",
            question="交互式端到端运行验证",
            principal=cli_principal,
        )
        cli_status = svc_cli.submit_task(
            run_id="run_cli_01",
            contract=cli_contract,
            caller_permissions=DEFAULT_PERMISSIONS,
            context_budget_chars=cli_budget,
            snapshot_id=cli_snap,
        )
        cli_bundle = svc_cli.get_run_result_and_evidence("run_cli_01")

        rec_reruns = rec_ev["physical_tool_calls"] - pre_recovery_phys
        stripped_cnt = len(normal_res["l6_stripped_unverified_causal_claims"])
        l6_ok = l1_l6["l6_narrative_verification"]["l6_passed"]
        return {
            "normal_run": {
                "status": normal_status,
                "result": normal_res,
                "evidence_pack": normal_ev,
            },
            "cross_process_recovery": {
                "crash_exit_code": child_proc.returncode,
                "pre_recovery_summary": {
                    "stage": pre_recovery_stage,
                    "publication_count": pre_recovery_summary["publication_count"],
                    "physical_executions": pre_recovery_phys,
                },
                "recovered_status": rec_status,
                "recovered_result": rec_res,
                "recovered_evidence_pack": rec_ev,
            },
            "budget_separation_probe": {
                "tight_budget_chars": 50,
                "tight_budget_stage": budget_tight_plan["stage"].value,
                "tight_budget_status": budget_tight_plan["context_gate"]["status"],
                "contract_sim_budget_tokens": contract_normal.sim_budget_tokens,
                "normal_budget_separation": normal_ev["budget_separation"],
            },
            "interactive_cli_run": {
                "snapshot_id": cli_snap,
                "context_budget_chars": cli_budget,
                "principal": cli_principal,
                "status": cli_status,
                "result": cli_bundle["result"],
                "evidence_pack": cli_bundle["evidence_pack"],
            },
            "summary": (
                f"Thin Service 全链路物理执行 {normal_ev['physical_tool_calls']} 次完成 Q3={normal_res['q3_total_net_minor']} 分"
                f"（环比 {normal_res['total_qoq_pct']}），L6 核验={l6_ok} 并剥离 {stripped_cnt} 条未验证归因；"
                f"子进程退出码={child_proc.returncode} 后凭 WAL + jobs.get 以 {rec_reruns} 次重跑恢复为 {rec_status['release_status']}"
            ),
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        seed = self._active_seed(ctx)
        engine_mode = ctx.capabilities.engine_mode

        allowed_tables = {"sales_orders", "sales_refunds"}
        # L1 Negative Cases
        l1_bad_table = verify_l1_contract_alignment(
            "SELECT SUM(salary_minor) AS net_minor FROM hr_payroll_sensitive "
            "WHERE status = 'paid' AND sale_date >= '2026-07-01' AND sale_date < '2026-10-01'",
            allowed_tables,
        )
        l1_no_paid = verify_l1_contract_alignment(
            "SELECT SUM(discounted_minor) AS net_minor FROM sales_orders "
            "WHERE sale_date >= '2026-07-01' AND sale_date < '2026-10-01'",
            allowed_tables,
        )
        l1_no_window = verify_l1_contract_alignment(
            "SELECT SUM(discounted_minor) AS net_minor FROM sales_orders WHERE status = 'paid'",
            allowed_tables,
        )

        # L2 Negative Cases (naive un-preaggregated JOIN & missing _minor precision column)
        l2_naive_fanout = verify_l2_pre_agg_and_precision(NAIVE_UNPREAGGREGATED_JOIN_SQL)
        l2_no_minor = verify_l2_pre_agg_and_precision(
            "SELECT product_id, SUM(discounted_minor / 100.0) AS total_yuan "
            "FROM sales_orders WHERE status = 'paid' AND sale_date >= '2026-07-01' AND sale_date < '2026-10-01' "
            "GROUP BY product_id"
        )

        # End-to-end Thin Service rejection when naive fanout SQL is injected
        wh_neg = str(ctx.temp_dir / "neg_warehouse.db")
        state_neg = str(ctx.temp_dir / "neg_state.db")
        build_warehouse_db(wh_neg, snapshot_id="S1", seed_data=seed, engine=engine_mode).close()
        svc_neg = DataAgentThinService(state_neg, wh_neg, seed_data=seed, engine=engine_mode)
        bad_contract = TaskContract(
            task_id="task_demo01_l2_reject",
            question="Naive fanout SQL negative test",
            principal="role:finance_analyst",
        )
        l2_e2e_status = svc_neg.submit_task(
            run_id="run_neg_l2",
            contract=bad_contract,
            caller_permissions=DEFAULT_PERMISSIONS,
            override_sql=NAIVE_UNPREAGGREGATED_JOIN_SQL,
        )
        # Static Authz rejection with 0 physical SQL executions
        authz_denied_contract = TaskContract(
            task_id="task_demo01_authz_reject",
            question="East regional manager reading disallowed payroll table",
            principal="role:east_regional_manager",
        )
        authz_e2e_status = svc_neg.submit_task(
            run_id="run_neg_authz",
            contract=authz_denied_contract,
            caller_permissions=DEFAULT_PERMISSIONS,
            override_sql="SELECT * FROM hr_payroll_sensitive",
        )

        # L3 Negative Case (matching AST digest so gate reaches real truncation check!)
        l3_truncated = verify_l3_job_and_completeness(
            {
                "job_id": "job_t",
                "state": "DONE",
                "error_detail": None,
                "sql_ast_sha256": canonical_sha256({"sql": "SELECT 1"}),
            },
            {"jobComplete": True, "rows": [{"a": 1}, {"a": 2}], "totalRows": 10},
            "SELECT 1",
        )
        # L6 Negative Case (numeric drift hallucination against dynamic oracle)
        oracle_s1 = self._oracle_for(seed, snapshot_id="S1", principal="role:finance_analyst")
        l6_hallucinated = verify_l6_narrative(
            "2026Q3 净销售额为 999.99 元（99999 分），较 2026Q2 的 888.88 元（88888 分）增长 +12.50%。",
            {
                "q2_total_net_minor": oracle_s1["q2_net_minor"],
                "q3_total_net_minor": oracle_s1["q3_net_minor"],
                "total_qoq_pct": oracle_s1["qoq_pct"],
            },
        )

        self.check("boundary_l1_rejects_bad_table", l1_bad_table["l1_passed"], False)
        self.check("boundary_l1_bad_table_reason", l1_bad_table["reason"], "L1_TABLE_OUT_OF_CONTRACT:hr_payroll_sensitive")
        self.check("boundary_l1_rejects_missing_paid", l1_no_paid["l1_passed"], False)
        self.check("boundary_l1_missing_paid_reason", l1_no_paid["reason"], "L1_MISSING_PAID_STATUS_FILTER")
        self.check("boundary_l1_rejects_missing_window", l1_no_window["l1_passed"], False)
        self.check("boundary_l1_missing_window_reason", l1_no_window["reason"], "L1_MISSING_HALF_OPEN_DATE_WINDOW")
        self.check("boundary_l2_rejects_fanout", l2_naive_fanout["l2_passed"], False)
        self.check("boundary_l2_fanout_reason", l2_naive_fanout["reason"], "L2_UNPREAGGREGATED_FANOUT_JOIN")
        self.check("boundary_l2_rejects_non_minor", l2_no_minor["l2_passed"], False)
        self.check("boundary_l2_non_minor_reason", l2_no_minor["reason"], "L2_MISSING_MINOR_UNIT_COLUMN")
        self.check("boundary_e2e_l2_reject_stage", l2_e2e_status["lifecycle_stage"], "FAILED_SEMANTICS")
        self.check("boundary_e2e_authz_reject_stage", authz_e2e_status["lifecycle_stage"], "REJECTED_POLICY")
        self.check("boundary_l2_zero_physical_exec", svc_neg.job_cp.count_physical_executions("task_demo01_l2_reject"), 0)
        self.check("boundary_authz_zero_physical_exec", svc_neg.job_cp.count_physical_executions("task_demo01_authz_reject"), 0)
        self.check("boundary_l3_rejects_truncation", l3_truncated["l3_passed"], False)
        self.check("boundary_l3_truncation_reason", l3_truncated["reason"], "L3_RESULT_TRUNCATED:returned=2!=total=10")
        self.check("boundary_l6_rejects_numeric_drift", l6_hallucinated["l6_passed"], False)

        l2_exec_count = svc_neg.job_cp.count_physical_executions("task_demo01_l2_reject")
        authz_exec_count = svc_neg.job_cp.count_physical_executions("task_demo01_authz_reject")
        neg_passed_count = sum(
            1
            for ok in (
                not l1_bad_table["l1_passed"],
                not l1_no_paid["l1_passed"],
                not l1_no_window["l1_passed"],
                not l2_naive_fanout["l2_passed"],
                not l2_no_minor["l2_passed"],
                l2_e2e_status["lifecycle_stage"] == "FAILED_SEMANTICS",
                authz_e2e_status["lifecycle_stage"] == "REJECTED_POLICY",
                not l3_truncated["l3_passed"],
                not l6_hallucinated["l6_passed"],
            )
            if ok
        )
        return {
            "l1_negative_checks": {
                "bad_table": l1_bad_table,
                "missing_paid_filter": l1_no_paid,
                "missing_date_window": l1_no_window,
            },
            "l2_negative_checks": {
                "naive_fanout": l2_naive_fanout,
                "missing_minor_unit": l2_no_minor,
                "service_rejection": l2_e2e_status,
            },
            "authz_static_rejection": authz_e2e_status,
            "l3_negative_check": l3_truncated,
            "l6_negative_check": l6_hallucinated,
            "summary": (
                f"L1/L2/L3/L6 均使用真实 AST、作业回执行数与数值保真度检查，{neg_passed_count}/9 项负向样例在 SQL 执行前或发布前被真实拦截"
                f"（拦截后物理 SQL 执行 L2={l2_exec_count} 次、AuthZ={authz_exec_count} 次）"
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
                claim_id="DEMO01-C1",
                statement="端到端 Thin Service 经 Static AstPolicyGate 校验与 VerifiedQuery 编译后仅执行 1 次物理 SQL，L1/L2/L3/L4/L5/L6 全部执行真实核验而非常量放行",
                support_type=EvidenceSupportType.D1,
                book_section="Ch01, Ch06-Ch09, Ch12, Ch13",
                local_verification_anchor="normal_ev.physical_tool_calls == 1 & boundaries L1/L2/L3/L6 negative rejections",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="DEMO01-C2",
                statement="L6 结论文字由 NarrativeDraftStub 基于计算结果动态生成并由 verify_l6_narrative 剥离未验证外部因果句及校对数值保真，支持数据集动态替换",
                support_type=EvidenceSupportType.D1,
                book_section="Ch09 (Table 9-3, R1-05)",
                local_verification_anchor="NarrativeDraftStub + verify_l6_narrative + --seed-file verification",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="DEMO01-C3",
                statement="跨进程崩溃（os._exit(42)）后由父进程通过 WAL planned_job_id 与 jobs_get/jobs_get_query_results 零重跑完成 FORMAL_RELEASED 交付；字符预算与 [SIMULATED] sim_budget_tokens 严格分离",
                support_type=EvidenceSupportType.D1,
                book_section="Ch03 / Ch08 / Ch13",
                local_verification_anchor="crash_worker_exit_code == 42 & recovered_ev.physical_tool_calls == 1",
            ).to_dict(),
        ]


def _worker_cli(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="DEMO-01 cross-process crash worker")
    parser.add_argument("--worker-mode", required=True, choices=["crash_worker"])
    parser.add_argument("--state-db", required=True)
    parser.add_argument("--warehouse-db", required=True)
    parser.add_argument("--seed-file", required=True)
    parser.add_argument("--snapshot", default="S1")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--engine", default="auto")
    parser.add_argument("--principal", default="role:finance_analyst")
    parser.add_argument("--context-budget", type=int, default=4000)
    args = parser.parse_args(argv)

    with Path(args.seed_file).open("r", encoding="utf-8") as f:
        seed_data = json.load(f)

    svc = DataAgentThinService(
        args.state_db,
        args.warehouse_db,
        seed_data=seed_data,
        engine=args.engine,
    )
    contract = TaskContract(
        task_id=args.task_id,
        question="请分析 2026Q3 较 2026Q2 净销售额环比变化（断线恢复）",
        principal=args.principal,
    )
    plan = svc.prepare_qoq_execution_plan(
        contract,
        caller_permissions=DEFAULT_PERMISSIONS,
        context_budget_chars=args.context_budget,
    )
    if not plan["ready"]:
        return 3

    planned_job_id = f"job_{contract.task_id}_rev{contract.revision_no}"
    svc.task_store.save_task_plan(
        contract,
        [{"step": "EXECUTE_QOQ_SQL", "planned_job_id": planned_job_id}],
        TaskLifecycleStage.RUNNING,
        active_attempt_id=args.run_id,
    )
    svc.task_store.register_attempt_wal(
        attempt_id=args.run_id,
        task_id=contract.task_id,
        revision_no=contract.revision_no,
        planned_job_id=planned_job_id,
        status="WAL_REGISTERED",
    )
    svc._save_run_record(
        args.run_id,
        contract.task_id,
        TaskLifecycleStage.RUNNING,
        ReleaseLineageStatus.UNRELEASED,
        plan["context_version"],
        planned_job_id,
        None,
        {"run_id": args.run_id, "planned_job_id": planned_job_id},
    )
    svc.job_cp.submit_or_execute_job(
        job_id=planned_job_id,
        task_id=contract.task_id,
        attempt_id=args.run_id,
        sql_text=plan["sql"],
        sql_params=plan["sql_params"],
        allow_duplicate_without_idempotency=False,
    )
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(42)
    return 0


if __name__ == "__main__":
    if "--worker-mode" in sys.argv:
        raise SystemExit(_worker_cli(sys.argv[1:]))
    raise SystemExit(Demo01EndToEnd.cli_main())
