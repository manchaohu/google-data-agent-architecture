#!/usr/bin/env python3
"""LAB-05: 运行观测与成本防重账 (Runtime Observability & Anti-Double-Counting).

Aligned with《Google Data Agent 架构解析》Ch09 (9.1-9.3, 9.6), Ch13 (13.1-13.5, Table 13-4, Fig 13-2).
"""

from __future__ import annotations

import argparse
from decimal import Decimal
from pathlib import Path
import sys
from typing import Any, Dict, List

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    compute_all_benchmarks,
    load_catalog_json,
    load_release_manifest,
    load_telemetry_json,
)
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    ReleaseLineageStatus,
    TaskContract,
    TaskLifecycleStage,
    mark_simulated,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.observability import (  # noqa: E402
    ObservableExecutionRunner,
    compute_retry_scan_vs_tokens,
    count_runtime_exec_jobs,
    estimate_query_scanned_bytes,
    install_telemetry_tables,
    query_jobs_by_task_id,
    query_script_dedup_comparison,
    record_unlinked_runtime_job,
)
from data_agent_labs.stubs.observability_stub import UnlinkedTurnLoggerStub  # noqa: E402
from data_agent_labs.verified_queries import VerifiedQueryGateway, prepare_engine_params  # noqa: E402


class Lab05EvidenceObservability(BaseLab):
    lab_id = "LAB-05"
    title = "运行观测与成本防重账 (Runtime Observability & Anti-Double-Counting)"
    folder_name = "lab05_evidence_observability"
    book_chapters = ("Ch09 (9.1-9.3, 9.6)", "Ch13 (13.1-13.5, 表 13-4, 图 13-2)")
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--retries",
            type=int,
            default=3,
            help="Number of retry attempts to simulate scan accumulation (default: 3 -> 800+600+150 GB = 1.55 TB)",
        )
        parser.add_argument(
            "--byte-budget",
            type=int,
            default=10000,
            help="Simulated scanned-byte budget limit in bytes for interactive runner (default: 10000; try 3000)",
        )

    def _get_warehouse_with_telemetry(self, ctx: LabContext):
        if not hasattr(ctx, "_lab05_conn"):
            db_path = str(ctx.temp_dir / "warehouse_lab05.db")
            conn = build_warehouse_db(
                db_path, snapshot_id="S1", engine=ctx.capabilities.engine_mode
            )
            install_telemetry_tables(conn, load_telemetry_json())
            ctx.register_closeable(conn)
            ctx._lab05_conn = conn  # type: ignore[attr-defined]
        return ctx._lab05_conn  # type: ignore[attr-defined]

    def _build_standard_steps(self, conn_mode: str, contract: TaskContract) -> List[Dict[str, Any]]:
        gateway = VerifiedQueryGateway(load_catalog_json(), load_release_manifest())
        qoq_gate = gateway.validate_and_compile(
            contract,
            "vq_net_sales_qoq_v2",
            contract_params={
                "base_start": "2026-04-01",
                "split_date": "2026-07-01",
                "curr_end": contract.end_date,
            },
        )
        tot_gate = gateway.validate_and_compile(contract, "vq_net_sales_total_v2")
        return [
            {
                "step_id": "step_01_qoq_analysis",
                "job_id": "job_script_child_01",
                "sql": qoq_gate["compiled_sql"],
                "params": prepare_engine_params(qoq_gate["param_specs"], conn_mode),
            },
            {
                "step_id": "step_02_total_reconcile",
                "job_id": "job_script_child_02",
                "sql": tot_gate["compiled_sql"],
                "params": prepare_engine_params(tot_gate["param_specs"], conn_mode),
            },
        ]

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse_with_telemetry(ctx)
        bm = compute_all_benchmarks()
        obs_bm = bm["observability"]

        # 1. Execute actual SQL and record an UNLABELED job row (NULL task_id/labels) in synthetic JOBS table
        gateway = VerifiedQueryGateway(load_catalog_json(), load_release_manifest())
        unlinked_contract = TaskContract(task_id="T_LAB05_UNLINKED", question="无标签基线 SQL 执行")
        unlinked_gate = gateway.validate_and_compile(unlinked_contract, "vq_net_sales_total_v2")
        unlinked_params = prepare_engine_params(unlinked_gate["param_specs"], conn.capabilities.engine_mode)
        unlinked_est = estimate_query_scanned_bytes(conn, unlinked_gate["compiled_sql"])
        sql_rows = conn.execute_dicts(unlinked_gate["compiled_sql"], unlinked_params)
        unlinked_minor = int(sql_rows[0]["value_minor"])
        record_unlinked_runtime_job(
            conn,
            job_id=f"job_unlinked_{unlinked_contract.task_id}",
            sim_bytes_billed=int(unlinked_est["estimated_bytes"]),
            row_width_bytes=int(unlinked_est["bytes_per_column"]) * int(unlinked_est["projected_columns"]),
        )
        runtime_total_rows = count_runtime_exec_jobs(conn)
        # Run the exact same JOBS correlation SQL as mechanism(), proving missing labels yield 0 rows
        unlinked_corr = query_jobs_by_task_id(conn, unlinked_contract.task_id)
        matched_jobs = unlinked_corr["job_count"]
        unlinked_yuan = f"{(Decimal(unlinked_minor) / Decimal(100)):.2f}"
        unlinked_turn = UnlinkedTurnLoggerStub.log_turn(
            unlinked_contract.question,
            f"2026 年 Q3 净销售额为 {unlinked_yuan} 元。",
        )

        # 2. Naive full-table sum over INFORMATION_SCHEMA.JOBS double-counts SCRIPT parent (30) + children (10+20) + standalone (5) = 65
        jobs_comp = query_script_dedup_comparison(conn)
        naive_units = jobs_comp["naive_all_rows"]["units"]

        self.check("baseline_unlinked_sql_ran_23000", unlinked_minor, bm["q3_v2_net_s1_minor"])
        self.check_true("baseline_runtime_exec_rows_at_least_1", runtime_total_rows >= 1)
        self.check("baseline_unlinked_has_no_telemetry_row", matched_jobs, 0)
        self.check("baseline_unlinked_has_no_job_id", unlinked_turn["decision"]["job_id"], None)
        self.check("baseline_script_naive_units_65", naive_units, obs_bm["script_naive_units"])

        return {
            "unlinked_sql_execution": {
                "delivered_value_minor": unlinked_minor,
                "runtime_exec_total_rows": runtime_total_rows,
                "telemetry_rows_matched_in_jobs": matched_jobs,
            },
            "unlinked_turn_stub": unlinked_turn,
            "naive_jobs_sum": jobs_comp["naive_all_rows"],
            "summary": (
                f"无标签 SQL 算出 {unlinked_minor} 分且 JOBS 已有 {runtime_total_rows} 条 runtime_exec 作业，"
                f"但按 task_id 仅关联到 {matched_jobs} 条；JOBS 全表求和将 SCRIPT 累计为 {naive_units} 单位（去重基准 {obs_bm['script_dedup_a_units']}）"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse_with_telemetry(ctx)
        bm = compute_all_benchmarks()
        obs_bm = bm["observability"]
        telemetry = load_telemetry_json()

        # 1. Correlated execution producing EvidencePack with dynamic row*col byte estimation
        contract_ok = TaskContract(
            task_id="T_LAB05_OBSERVABLE_OK",
            question="核算 2026Q3 净销售额并关联作业标签与动态字节估算",
            sim_budget_bytes=20000,
        )
        steps_ok = self._build_standard_steps(conn.capabilities.engine_mode, contract_ok)
        runner = ObservableExecutionRunner(conn, agent_id="fin_settlement_v2")
        evidence_pack = runner.execute_with_evidence(
            contract_ok,
            attempt_id="att_01",
            steps=steps_ok,
            snapshot_id="S1",
            snapshot_sha256=bm["snapshot_s1_sha256"],
            golden_expected_minor=bm["q3_v2_net_s1_minor"],
        )
        jobs_corr = query_jobs_by_task_id(conn, contract_ok.task_id)

        # 2. SCRIPT parent-child deduplication: Mode A (parent_job_id IS NULL) & Mode B (statement_type != 'SCRIPT') -> 35 / 35
        jobs_comp = query_script_dedup_comparison(conn)
        mode_a_units = jobs_comp["rollup_mode_a_top_level"]["units"]
        mode_b_units = jobs_comp["rollup_mode_b_leaf_statements"]["units"]

        # 3. Retry scan accumulation benchmark: 3 retries = 800 + 600 + 150 GB = 1.55 TB vs 1500 tokens
        retry_std = compute_retry_scan_vs_tokens(telemetry, retries=3)

        # 4. Interactive CLI exercises: --retries & --byte-budget
        cli_retries_val = max(1, int(ctx.args.retries))
        cli_retry_summary = compute_retry_scan_vs_tokens(telemetry, retries=cli_retries_val)
        expected_cli_gb = sum(cli_retry_summary["scan_gb_series"])
        expected_cli_tb = str((Decimal(expected_cli_gb) / Decimal(1000)).quantize(Decimal("0.01")))

        cli_budget_contract = TaskContract(
            task_id="T_LAB05_CLI_INTERACTIVE",
            question="CLI 参数交互验证观测与字节预算护栏",
            sim_budget_bytes=int(ctx.args.byte_budget),
        )
        cli_steps = self._build_standard_steps(conn.capabilities.engine_mode, cli_budget_contract)
        cli_pack = runner.execute_with_evidence(
            cli_budget_contract,
            attempt_id="att_cli_01",
            steps=cli_steps,
            snapshot_id="S1",
            snapshot_sha256=bm["snapshot_s1_sha256"],
            golden_expected_minor=bm["q3_v2_net_s1_minor"],
        )
        total_req_bytes = sum(s["scan_estimation"]["estimated_bytes"] for s in evidence_pack["steps"])
        expected_cli_aborted = int(ctx.args.byte_budget) < total_req_bytes

        # Assertions against LAB_PLAN Section 12.4
        self.check("mechanism_pack_completed", evidence_pack["lifecycle_stage"], TaskLifecycleStage.COMPLETED.value)
        self.check("mechanism_pack_released", evidence_pack["release_status"], ReleaseLineageStatus.FORMAL_RELEASED.value)
        self.check("mechanism_delivered_23000", evidence_pack["verification"]["delivered_value_minor"], bm["q3_v2_net_s1_minor"])
        self.check("mechanism_all_steps_labeled", all(s["job_labels"]["task_id"] == contract_ok.task_id for s in evidence_pack["steps"]), True)
        self.check("mechanism_jobs_table_correlated_count", jobs_corr["job_count"], len(evidence_pack["steps"]))
        self.check(
            "mechanism_jobs_table_correlated_bytes",
            jobs_corr["total_scanned_bytes_simulated"],
            evidence_pack["metrics_separation"]["cumulative_scanned_bytes_simulated"]["value"],
        )
        self.check("mechanism_dynamic_bytes_positive", evidence_pack["metrics_separation"]["cumulative_scanned_bytes_simulated"]["value"] > 0, True)
        self.check("mechanism_script_dedup_mode_a_35", mode_a_units, obs_bm["script_dedup_a_units"])
        self.check("mechanism_script_dedup_mode_b_35", mode_b_units, obs_bm["script_dedup_b_units"])
        self.check("mechanism_retry_3_scan_1550_gb", retry_std["total_scan_gb_simulated"]["value"], obs_bm["retry_scan_total_gb"])
        self.check("mechanism_retry_3_scan_1_55_tb", retry_std["total_scan_tb_simulated"]["value"], str(obs_bm["retry_scan_total_tb"]))
        self.check("cli_retry_scan_matches_calc", cli_retry_summary["total_scan_tb_simulated"]["value"], expected_cli_tb)
        self.check(
            "cli_budget_outcome_matches_calc",
            cli_pack["lifecycle_stage"] == TaskLifecycleStage.ABORTED_BUDGET.value,
            expected_cli_aborted,
        )

        return {
            "governed_evidence_pack": evidence_pack,
            "jobs_table_correlation": jobs_corr,
            "script_dedup_comparison": jobs_comp,
            "retry_scan_vs_tokens_3_retries": retry_std,
            "interactive_cli_run": {
                "args": {"retries": cli_retries_val, "byte_budget": int(ctx.args.byte_budget)},
                "retry_scan_summary": cli_retry_summary,
                "budget_pack": cli_pack,
            },
            "summary": (
                f"打通 task_id/attempt_id/job_id（JOBS 关联 {jobs_corr['job_count']} 步、"
                f"{jobs_corr['total_scanned_bytes_simulated']} B）并交付 {evidence_pack['verification']['delivered_value_minor']} 分；"
                f"SCRIPT 口径 A/B 均去重为 {mode_a_units}/{mode_b_units}；"
                f"{retry_std['retries']} 次重试累计 {retry_std['total_scan_tb_simulated']['value']} TB"
            ),
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse_with_telemetry(ctx)
        bm = compute_all_benchmarks()
        runner = ObservableExecutionRunner(conn, agent_id="fin_settlement_v2")

        # 1. Budget guard abort on wide exploratory scan (force_wide_schema=True -> 59 cols)
        abort_contract = TaskContract(
            task_id="T_LAB05_WIDE_ABORT",
            question="超预算宽表扫描测试",
            sim_budget_bytes=10000,
        )
        base_steps = self._build_standard_steps(conn.capabilities.engine_mode, abort_contract)
        abort_steps = [
            base_steps[0],
            {**base_steps[1], "step_id": "step_02_wide_unbounded_scan", "force_wide_schema": True},
        ]
        aborted_pack = runner.execute_with_evidence(
            abort_contract,
            attempt_id="att_abort_01",
            steps=abort_steps,
            snapshot_id="S1",
            snapshot_sha256=bm["snapshot_s1_sha256"],
            golden_expected_minor=bm["q3_v2_net_s1_minor"],
            enforce_budget=True,
        )

        # 2. Telemetry usage != Billing invoice amount (Ch13 Fig 13-2)
        telemetry_bytes = (
            aborted_pack["steps"][0]["scan_estimation"]["estimated_bytes"]
            if aborted_pack["steps"]
            else 0
        )
        bq_min_billing_floor_bytes = 10 * 1024 * 1024  # 10 MiB minimum per-query billing floor [G1]
        simulated_invoice_billable_bytes = max(bq_min_billing_floor_bytes, telemetry_bytes)
        telemetry_equals_invoice = (telemetry_bytes == simulated_invoice_billable_bytes)
        telemetry_vs_billing = {
            "telemetry_equals_invoice": telemetry_equals_invoice,
            "local_telemetry_scanned_bytes": mark_simulated("local_telemetry_scanned_bytes", telemetry_bytes, unit="bytes"),
            "simulated_invoice_billable_bytes": mark_simulated(
                "simulated_invoice_billable_bytes",
                simulated_invoice_billable_bytes,
                unit="bytes",
                note="BigQuery enforces 10 MiB minimum per query + shared Reservation Slots + cache hits = $0; telemetry usage != Cloud invoice (Fig 13-2)",
            ),
            "demo_scope": "Demonstrates usage deduplication only; does not compute real Cloud billing dollars.",
        }

        self.check("boundary_abort_stage", aborted_pack["lifecycle_stage"], TaskLifecycleStage.ABORTED_BUDGET.value)
        self.check("boundary_abort_unreleased", aborted_pack["release_status"], ReleaseLineageStatus.UNRELEASED.value)
        self.check("boundary_abort_blocks_step_2", len(aborted_pack["steps"]), 1)
        self.check("boundary_abort_reason_present", "SIM_BYTES_BUDGET_EXCEEDED" in (aborted_pack["aborted_reason"] or ""), True)
        self.check("boundary_telemetry_less_than_min_floor", telemetry_bytes < simulated_invoice_billable_bytes, True)
        self.check("boundary_telemetry_not_invoice", telemetry_equals_invoice, False)

        return {
            "budget_abort_scenario": aborted_pack,
            "telemetry_vs_billing_boundary": telemetry_vs_billing,
            "summary": (
                f"宽表越界步状态={aborted_pack['lifecycle_stage']}（已执行 {len(aborted_pack['steps'])} 步，"
                f"发布状态={aborted_pack['release_status']}）；遥测等于账单={telemetry_equals_invoice}（图 13-2）"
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
                claim_id="LAB05-C1",
                statement="INFORMATION_SCHEMA.JOBS 中 SCRIPT 父作业（30）已含子作业用量（10+20），全表求和会翻倍成 65；口径 A（parent_job_id IS NULL）与口径 B（statement_type != 'SCRIPT'）均无偏收敛为 35",
                support_type=EvidenceSupportType.G1,
                book_section="Ch13 13.4.2 (表 13-4)",
                local_verification_anchor="naive=65 vs mode_a=35 vs mode_b=35",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB05-C2",
                statement="三次重试循环扫描（800 + 600 + 150 GB = 1.55 TB [SIMULATED]）与轻量 Prompt Token（1500 tokens）形成数量级反差，须靠 task_id/attempt_id/job_id 关联与预算护栏提前止血",
                support_type=EvidenceSupportType.D1,
                book_section="Ch13 13.4.1 / Ch09 9.3",
                local_verification_anchor="retry_scan_total_tb == 1.55; ABORTED_BUDGET blocks step 2",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB05-C3",
                statement="遥测用量去重不等同于实际账单金额（图 13-2），且所有扫描字节、重试 TB 与金额对比均为本地模拟值 [SIMULATED]",
                support_type=EvidenceSupportType.U,
                book_section="Ch13 13.4.2 (图 13-2)",
                local_verification_anchor="telemetry_vs_billing_boundary.telemetry_equals_invoice == False",
            ).to_dict(),
        ]


if __name__ == "__main__":
    raise SystemExit(Lab05EvidenceObservability.cli_main())
