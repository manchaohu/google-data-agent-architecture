#!/usr/bin/env python3
"""
LAB-05: 可信结果与运行观测 (Verifiable Evidence & Runtime Observability)
Aligned with《Google Data Agent 架构解析》Ch09 (9.1–9.3, 9.6), Ch13 (13.1, 13.2, 13.4, 13.5).

Verifies:
1. Baseline (Unlinked single-turn logs without `generatedSql`, `job_id`, semantic verification, or `SCRIPT` parent-child deduplication):
   - Native conversation export logs only turn text without `job_id` or `generatedSql` [G1].
   - Naive sum over `INFORMATION_SCHEMA.JOBS` double-counts parent `SCRIPT` job (3,000,000 bytes) +
     child statements (1,000,000 + 2,000,000 bytes) + standalone job (500,000 bytes) = 6,500,000 bytes
     instead of true deduplicated 3,500,000 bytes (Ch13 13.4.2, Ch15 15.5).
2. Governed Mechanism (Full `task_id -> run_id -> step_id -> job_id` correlation + verifiable Evidence Pack):
   - Emits complete Evidence Pack with input version (`snapshot_id`, `snapshot_sha256`, `semantic_release_id`,
     `contract_hash`), executed SQL, row count, measured wall-clock time (`measured_wall_time_ms`),
     deterministic simulated cost (`simulated_bytes_billed_dedup`, `simulated_tokens`, `simulated_cost_usd`),
     and result verification (`delivered_value_minor == 23000`, `release_status == FORMAL_RELEASED`).
3. Boundary / Failure Scenario (Deterministic simulated budget abort):
   - When a multi-step exploratory run exceeds the contract's `sim_budget_bytes` (or `sim_budget_tokens`),
     execution deterministically aborts at the offending step (`STEP_ABORTED_BUDGET`), records the exact
     abort reason and event chain, and sets `lifecycle_stage = ABORTED_BUDGET` and `release_status = UNRELEASED`.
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
    ReleaseLineageStatus,
    TaskContract,
    TaskLifecycleStage,
)
from data_agent_labs.runtime import ObservableExecutionRunner  # noqa: E402
from data_agent_labs.seed_data import (  # noqa: E402
    build_warehouse_db,
    compute_hand_calculated_benchmarks,
    load_catalog_json,
)


def run_lab05(output_dir: str | None = None) -> Dict[str, Any]:
    if output_dir is None:
        output_dir = os.path.join(_EXP_ROOT, "outputs", "lab05_evidence_observability")
    os.makedirs(output_dir, exist_ok=True)

    warehouse_db = os.path.join(output_dir, "warehouse_s1.duckdb")
    wconn = build_warehouse_db(warehouse_db, snapshot_id="S1")
    wconn.close()

    bm = compute_hand_calculated_benchmarks()
    catalog = load_catalog_json()
    q3_net_sql = catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"].format(
        start_date="2026-07-01", end_date="2026-10-01"
    )
    qoq_sql = catalog["verified_queries"]["vq_net_sales_qoq_v2"]["sql_template"].format(
        base_start="2026-04-01", split_date="2026-07-01", curr_end="2026-10-01"
    )

    runner = ObservableExecutionRunner(warehouse_db)

    # 1 & 2. Governed Full-Linkage Execution + SCRIPT Parent-Child Cost Deduplication Check
    # Follows Ch15 15.5 / Ch13 13.4.2 numbers: parent SCRIPT summary = 3,000,000 bytes (30 units),
    # child 1 = 1,000,000 bytes (10 units), child 2 = 2,000,000 bytes (20 units), standalone = 500,000 bytes (5 units).
    # Naive sum = 6,500,000 bytes (65 units); Deduplicated sum = 3,500,000 bytes (35 units).
    normal_contract = TaskContract(
        task_id="T_LAB05_OBSERVABLE_OK",
        question="核算 2026Q3 净销售额并生成可验证证据包",
        sim_budget_tokens=4000,
        sim_budget_bytes=10_000_000,
    )
    normal_steps = [
        {
            "step_id": "step_01_script_parent",
            "step_type": "SCRIPT_SUMMARY_HEADER",
            "job_id": "job_script_parent_01",
            "parent_job_id": None,
            "statement_type": "SCRIPT",
            "summary": "Multi-statement SCRIPT parent container (summary row in INFORMATION_SCHEMA.JOBS)",
            "sim_tokens": 300,
            "sim_bytes": 3_000_000,
        },
        {
            "step_id": "step_02_script_child_qoq",
            "step_type": "SQL_QUERY",
            "job_id": "job_script_child_01",
            "parent_job_id": "job_script_parent_01",
            "statement_type": "SELECT",
            "sql": qoq_sql,
            "sim_tokens": 600,
            "sim_bytes": 1_000_000,
        },
        {
            "step_id": "step_03_script_child_total",
            "step_type": "SQL_QUERY",
            "job_id": "job_script_child_02",
            "parent_job_id": "job_script_parent_01",
            "statement_type": "SELECT",
            "sql": q3_net_sql,
            "sim_tokens": 500,
            "sim_bytes": 2_000_000,
        },
        {
            "step_id": "step_04_standalone_verify",
            "step_type": "SQL_QUERY",
            "job_id": "job_standalone_03",
            "parent_job_id": None,
            "statement_type": "SELECT",
            "sql": q3_net_sql,
            "sim_tokens": 400,
            "sim_bytes": 500_000,
        },
    ]
    normal_pack = runner.execute_with_evidence(
        contract=normal_contract,
        run_id="run_lab05_normal_01",
        steps=normal_steps,
        snapshot_id="S1",
        snapshot_sha256=bm["snapshot_s1_sha256"],
        golden_expected_minor=23000,
    )

    # 3. Boundary / Failure Scenario: Deterministic Simulated Budget Abort
    # Set byte budget to 2,500,000 bytes; Step 1 uses 1,500,000 bytes (passes), Step 2 requests 2,000,000 bytes (cumulative 3.5M > 2.5M -> aborts)
    budget_contract = TaskContract(
        task_id="T_LAB05_BUDGET_ABORT",
        question="执行超预算宽表扫描探测",
        sim_budget_tokens=4000,
        sim_budget_bytes=2_500_000,
    )
    abort_steps = [
        {
            "step_id": "step_01_initial_scan",
            "step_type": "SQL_QUERY",
            "job_id": "job_abort_run_s1",
            "statement_type": "SELECT",
            "sql": qoq_sql,
            "sim_tokens": 800,
            "sim_bytes": 1_500_000,
        },
        {
            "step_id": "step_02_unbounded_retry_scan",
            "step_type": "SQL_QUERY",
            "job_id": "job_abort_run_s2",
            "statement_type": "SELECT",
            "sql": q3_net_sql,
            "sim_tokens": 900,
            "sim_bytes": 2_000_000,
        },
    ]
    aborted_pack = runner.execute_with_evidence(
        contract=budget_contract,
        run_id="run_lab05_budget_abort_02",
        steps=abort_steps,
        snapshot_id="S1",
        snapshot_sha256=bm["snapshot_s1_sha256"],
        golden_expected_minor=23000,
    )

    # Assertions
    assert normal_pack["lifecycle_stage"] == TaskLifecycleStage.COMPLETED.value
    assert normal_pack["release_status"] == ReleaseLineageStatus.FORMAL_RELEASED.value
    assert normal_pack["verification"]["verification_passed"] is True
    assert normal_pack["verification"]["delivered_value_minor"] == 23000
    assert normal_pack["metrics_separation"]["simulated_bytes_billed_naive"] == 6_500_000
    assert normal_pack["metrics_separation"]["simulated_bytes_billed_dedup"] == 3_500_000
    assert isinstance(normal_pack["metrics_separation"]["measured_wall_time_ms"], float)

    assert aborted_pack["lifecycle_stage"] == TaskLifecycleStage.ABORTED_BUDGET.value
    assert aborted_pack["release_status"] == ReleaseLineageStatus.UNRELEASED.value
    assert aborted_pack["aborted_reason"] is not None
    assert "SIM_BYTES_BUDGET_EXCEEDED" in aborted_pack["aborted_reason"]
    assert len(aborted_pack["steps"]) == 1, "Second step must be blocked before execution"
    assert aborted_pack["event_chain"][-2]["event"] == "STEP_ABORTED_BUDGET"

    claims = [
        ClaimAnnotation(
            claim_id="LAB05-C1",
            statement="Cloud Audit Logs 默认遮蔽提问与回答正文，BigQuery 原生导出表 session_id 仅标识单轮问答对且无 generatedSql/jobId 列；INFORMATION_SCHEMA.JOBS 中 SCRIPT 父作业已包含子作业用量，直接求和会导致双倍计费",
            support_type=EvidenceSupportType.G1,
            book_section="Ch13 13.1.1 / 13.4.2 / Ch15 15.5",
            local_verification_anchor="simulated_bytes_billed_naive (6,500,000) vs simulated_bytes_billed_dedup (3,500,000)",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB05-C2",
            statement="打通 task_id -> run_id -> step_id -> job_id 四级关联并分离实测耗时（measured_wall_time_ms）与确定性模拟成本（simulated_bytes_billed / simulated_tokens），可在预算超限时可重复地触发中止并阻止未完成结果发布",
            support_type=EvidenceSupportType.D1,
            book_section="Ch09 9.3 / Ch13 13.1.2 / 13.2.1",
            local_verification_anchor="normal_pack & aborted_pack event_chain",
        ).to_dict(),
        ClaimAnnotation(
            claim_id="LAB05-C3",
            statement="云端生产多租户负载下的真实 Slot 争用与 P95 端到端网络延迟分布依赖线上流量实测，本地实验必须将耗时与模拟成本严格区分标注",
            support_type=EvidenceSupportType.U,
            book_section="Front Matter 0.1 / Ch13 13.2",
            local_verification_anchor="metrics_separation.measured_wall_time_ms vs simulated_cost_usd",
        ).to_dict(),
    ]

    report = {
        "lab_id": "LAB-05",
        "title": "可信结果与运行观测 (Verifiable Evidence & Runtime Observability)",
        "book_chapters": ["Ch09 (9.1-9.3, 9.6)", "Ch13 (13.1, 13.2, 13.4, 13.5)"],
        "baseline_observability_gaps": {
            "native_log_session_id_scope": "Single question-answer turn only (missing multi-step task_id & generatedSql) [G1]",
            "naive_script_bytes_sum": normal_pack["metrics_separation"]["simulated_bytes_billed_naive"],
            "deduplicated_script_bytes_sum": normal_pack["metrics_separation"]["simulated_bytes_billed_dedup"],
            "double_counted_bytes_eliminated": (
                normal_pack["metrics_separation"]["simulated_bytes_billed_naive"]
                - normal_pack["metrics_separation"]["simulated_bytes_billed_dedup"]
            ),
        },
        "governed_evidence_pack": normal_pack,
        "budget_abort_scenario": aborted_pack,
        "evidence_annotations": claims,
        "all_assertions_passed": True,
    }

    out_json = os.path.join(output_dir, "lab05_evidence.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="LAB-05: Verifiable Evidence & Runtime Observability")
    parser.add_argument("--output-dir", default=None)
    args = parser.parse_args()
    report = run_lab05(output_dir=args.output_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
