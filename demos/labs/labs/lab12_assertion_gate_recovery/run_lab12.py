#!/usr/bin/env python3
"""LAB-12: 断言门禁、部分失败与恢复 (Assertion Gates, Partial Failure & Recovery).

Aligned with《Google Data Agent 架构解析》Ch08 (8.4), Ch10 (10.4-10.6, Fig 10-2, Table 10-6).
"""

from __future__ import annotations

import argparse
import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    compute_all_benchmarks,
    compute_period_metrics,
    load_mini_dataform_json,
    load_seed_json,
)
from data_agent_labs.contracts import mark_simulated  # noqa: E402
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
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


def _insert_dirty_rows(conn: Any, dirty_rows: List[Dict[str, Any]]) -> None:
    for row in dirty_rows:
        conn.execute(
            "INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["line_id"],
                row["order_id"],
                row["sale_date"],
                row["quarter"],
                row["product_id"],
                row["region"],
                row["warehouse_id"],
                bool(row["is_test_account"]),
                row["status"],
                int(row["gross_minor"]),
                int(row["discount_minor"]),
                int(row["discounted_minor"]),
                row.get("customer_phone_masked", ""),
                row.get("note", "dirty injection"),
            ),
        )


def _load_scenario_run2_refunds(conn: Any, seed: Dict[str, Any], scenario: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Insert S1 refunds into sales_refunds with late_arrival_scenario ingested_at overrides."""
    run2 = scenario["runs"][1]
    overrides = dict(run2["ingested_at_overrides"])
    loaded: List[Dict[str, Any]] = []
    for rf in seed["refund_events_s1"]:
        item = dict(rf)
        if item["refund_id"] in overrides:
            item["ingested_at"] = overrides[item["refund_id"]]
        loaded.append(item)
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
    return loaded


def _project_with_assertion_gate(project_def: Dict[str, Any], enabled: bool) -> Dict[str, Any]:
    """Deep-copy fixture project in memory and toggle dws_warehouse_daily_net_sales gate."""
    proj = copy.deepcopy(project_def)
    for act in proj["actions"]:
        if act["name"] == "dws_warehouse_daily_net_sales":
            act["config"]["dependOnDependencyAssertions"] = bool(enabled)
    return proj


def _build_wap_staging_project(project_def: Dict[str, Any]) -> Dict[str, Any]:
    """Build in-memory WAP staging project targeting dwd_commerce_wap.fct_order_settlement_staging."""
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


def _query_settlement_metrics(conn: Any, relation_name: str) -> Tuple[int, int]:
    """Return (null_order_id_count, q3_net_sales_minor) from a settlement table/view via SQL."""
    null_cnt = int(
        conn.execute_dicts(
            f"SELECT COUNT(*) AS cnt FROM {relation_name} WHERE order_id IS NULL"
        )[0]["cnt"]
    )
    q3_rows = conn.execute_dicts(
        f"SELECT COALESCE(SUM(net_sales_minor), 0) AS net_minor "
        f"FROM {relation_name} WHERE quarter = '2026Q3'"
    )
    return null_cnt, int(q3_rows[0]["net_minor"])


def _pure_python_late_arrival_expected(
    seed: Dict[str, Any],
    scenario: Dict[str, Any],
    lookback_days: int,
    full_refresh: bool,
) -> Tuple[int, int]:
    """Compute independent pure-Python (refund_rows, q3_net_minor) for late_arrival_scenario run 2."""
    run2 = scenario["runs"][1]
    s1_refunds = seed["refund_events_s1"]
    if full_refresh:
        captured = [r for r in s1_refunds if r.get("refund_status") == "settled"]
    else:
        as_of_dt = datetime.strptime(run2["as_of_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        cutoff = as_of_dt - timedelta(days=lookback_days)
        captured = [
            r
            for r in s1_refunds
            if r.get("refund_status") == "settled"
            and datetime.fromisoformat(r["occurred_at"].replace("Z", "+00:00")) >= cutoff
        ]
    net_minor = compute_period_metrics(
        seed["sales_orders"],
        captured,
        "2026-07-01",
        "2026-10-01",
    )["v2_net_minor"]
    return len(captured), int(net_minor)


class Lab12AssertionGateRecovery(BaseLab):
    """LAB-12: Assertion gates, incremental idempotency, cancel!=rollback, WAP, and snapshot restore."""

    lab_id = "LAB-12"
    title = "断言门禁、部分失败与恢复 (Assertion Gates, Partial Failure & Recovery)"
    folder_name = "lab12_assertion_gate_recovery"
    book_chapters = ("Ch08 (8.4)", "Ch10 (10.4-10.6)")
    required_capabilities = ("native_duckdb",)

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--fail-at",
            type=int,
            default=None,
            help="Inject failure at step k (default: None; step 3 is fct_order_settlement)",
        )
        parser.add_argument(
            "--depend-on-assertions",
            action=argparse.BooleanOptionalAction,
            default=False,
            help="Toggle action-level dependOnDependencyAssertions in interactive CLI run (default: False)",
        )
        parser.add_argument(
            "--lookback-days",
            type=int,
            default=3,
            help="lookback_days var for late_arrival_scenario run 2 (e.g. 3 or 30; default: 3)",
        )
        parser.add_argument(
            "--full-refresh",
            action="store_true",
            help="Enable fullyRefreshIncrementalTablesEnabled during interactive late_arrival_scenario run 2",
        )

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        project = load_mini_dataform_json()
        seed = load_seed_json()
        bm = compute_all_benchmarks()
        dirty_rows = project["dirty_rows_injection"]

        clean_q3 = int(bm["q3_v2_net_s1_minor"])
        expected_dirty_count = sum(1 for r in dirty_rows if r.get("order_id") is None)
        expected_dirty_sum = sum(int(r["discounted_minor"]) for r in dirty_rows if r.get("order_id") is None)
        expected_polluted_q3 = clean_q3 + expected_dirty_sum

        settled_s1 = [r for r in seed["refund_events_s1"] if r.get("refund_status") == "settled"]
        expected_refund_rows = len(settled_s1)
        expected_insert_doubled_q3 = clean_q3 - sum(int(r["refund_minor"]) for r in settled_s1)

        # Baseline 1: dependOnDependencyAssertions = false on dws_warehouse_daily_net_sales
        proj_parallel = _project_with_assertion_gate(project, False)
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn1:
            _insert_dirty_rows(conn1, dirty_rows)
            sim1 = MiniDataformSimulator(conn1)
            cr1 = sim1.compile(proj_parallel, CodeCompilationConfig(schema_suffix="b1"))
            inv_b1 = sim1.execute(cr1)
            b1_assert = inv_b1.get_record("assert_settlement_quality")
            b1_dws = inv_b1.get_record("dws_warehouse_daily_net_sales")
            b1_fct_nulls = int(
                conn1.execute_dicts(
                    "SELECT COUNT(*) AS cnt FROM dwd_commerce_b1.fct_order_settlement WHERE order_id IS NULL"
                )[0]["cnt"]
            )
            b1_dws_q3 = int(
                conn1.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_b1.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )

        # Baseline 2: INSERT INTO crash+rerun vs uniqueKey MERGE crash+rerun
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn2:
            sim2 = MiniDataformSimulator(conn2)
            cr_ins = sim2.compile(project, CodeCompilationConfig(schema_suffix="b2ins"))
            sim2.execute(cr_ins, InvocationConfig(incremental_write_mode="insert"), fail_at_step=3)
            inv_ins_rerun = sim2.execute(cr_ins, InvocationConfig(incremental_write_mode="insert"))
            b2_ins_rows = int(
                conn2.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_b2ins.fct_refunds_incremental")[0]["cnt"]
            )
            b2_ins_q3 = int(
                conn2.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_b2ins.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )

            cr_mrg = sim2.compile(project, CodeCompilationConfig(schema_suffix="b2mrg"))
            sim2.execute(cr_mrg, InvocationConfig(incremental_write_mode="merge"), fail_at_step=3)
            inv_mrg_rerun = sim2.execute(cr_mrg, InvocationConfig(incremental_write_mode="merge"))
            b2_mrg_rows = int(
                conn2.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_b2mrg.fct_refunds_incremental")[0]["cnt"]
            )
            b2_mrg_q3 = int(
                conn2.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_b2mrg.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )

        # Baseline 3: cancel_at_step=3 (no restore called) -> Cancel != Rollback
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn3:
            sim3 = MiniDataformSimulator(conn3)
            cr3 = sim3.compile(project, CodeCompilationConfig(schema_suffix="b3can"))
            inv_b3 = sim3.execute(cr3, cancel_at_step=3)
            b3_refund_rows = int(
                conn3.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_b3can.fct_refunds_incremental")[0]["cnt"]
            )

        self.check("baseline1_assertion_failed", b1_assert.status, ActionExecutionStatus.FAILED)
        self.check("baseline1_assertion_violations", b1_assert.violation_count, expected_dirty_count)
        self.check("baseline1_fct_null_order_id_rows", b1_fct_nulls, expected_dirty_count)
        self.check("baseline1_dws_succeeded_despite_assertion_fail", b1_dws.status, ActionExecutionStatus.SUCCEEDED)
        self.check("baseline1_dws_q3_polluted_minor", b1_dws_q3, expected_polluted_q3)

        self.check("baseline2_insert_rerun_status", inv_ins_rerun.status, "SUCCEEDED")
        self.check("baseline2_insert_refund_rows_doubled", b2_ins_rows, expected_refund_rows * 2)
        self.check("baseline2_insert_dws_q3_doubled_refunds", b2_ins_q3, expected_insert_doubled_q3)
        self.check("baseline2_merge_rerun_status", inv_mrg_rerun.status, "SUCCEEDED")
        self.check("baseline2_merge_refund_rows_idempotent", b2_mrg_rows, expected_refund_rows)
        self.check("baseline2_merge_dws_q3_idempotent", b2_mrg_q3, clean_q3)

        self.check("baseline3_cancel_invocation_status", inv_b3.status, "CANCELLED")
        self.check("baseline3_cancel_step2_succeeded", inv_b3.get_record("fct_refunds_incremental").status, ActionExecutionStatus.SUCCEEDED)
        self.check("baseline3_cancel_step2_writes_retained", b3_refund_rows, expected_refund_rows)
        self.check("baseline3_cancel_step3_cancelled", inv_b3.get_record("fct_order_settlement").status, ActionExecutionStatus.CANCELLED)
        self.check("baseline3_cancel_step4_cancelled", inv_b3.get_record("assert_settlement_quality").status, ActionExecutionStatus.CANCELLED)
        self.check("baseline3_cancel_step5_cancelled", inv_b3.get_record("dws_warehouse_daily_net_sales").status, ActionExecutionStatus.CANCELLED)

        summary = (
            f"并行断言失败({b1_assert.violation_count}条)下 dws 仍成功且 Q3={b1_dws_q3}；"
            f"INSERT 重跑增量表={b2_ins_rows}行/Q3={b2_ins_q3}（MERGE 对照={b2_mrg_rows}行/{b2_mrg_q3}）；"
            f"第3步取消后状态={inv_b3.status}且第2步保留={b3_refund_rows}行"
        )

        return {
            "parallel_assertion_dirty_absorption": {
                "assertion_status": b1_assert.status.value,
                "violation_count": b1_assert.violation_count,
                "fct_null_order_id_rows": b1_fct_nulls,
                "dws_status": b1_dws.status.value,
                "dws_q3_net_minor": b1_dws_q3,
            },
            "insert_vs_merge_after_failure": {
                "insert_refund_rows": b2_ins_rows,
                "insert_dws_q3_net_minor": b2_ins_q3,
                "merge_refund_rows": b2_mrg_rows,
                "merge_dws_q3_net_minor": b2_mrg_q3,
            },
            "cancel_not_rollback": {
                "invocation_status": inv_b3.status,
                "refunds_status": inv_b3.get_record("fct_refunds_incremental").status.value,
                "refunds_retained_rows": b3_refund_rows,
                "downstream_statuses": {
                    n: inv_b3.get_record(n).status.value
                    for n in ("fct_order_settlement", "assert_settlement_quality", "dws_warehouse_daily_net_sales")
                },
            },
            "summary": summary,
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        project = load_mini_dataform_json()
        seed = load_seed_json()
        bm = compute_all_benchmarks()
        scenario = project["late_arrival_scenario"]
        dirty_rows = project["dirty_rows_injection"]
        clean_q3 = int(bm["q3_v2_net_s1_minor"])
        expected_dirty_count = sum(1 for r in dirty_rows if r.get("order_id") is None)

        # Mechanism 1A: unmodified fixture (dependOnDependencyAssertions=true) on dirty S1 -> dws SKIPPED & table absent
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn1a:
            _insert_dirty_rows(conn1a, dirty_rows)
            sim1a = MiniDataformSimulator(conn1a)
            cr1a = sim1a.compile(project, CodeCompilationConfig(schema_suffix="m1a"))
            inv1a = sim1a.execute(cr1a)
            m1a_assert = inv1a.get_record("assert_settlement_quality")
            m1a_dws = inv1a.get_record("dws_warehouse_daily_net_sales")
            m1a_dws_exists = int(
                conn1a.execute_dicts(
                    "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                    "WHERE table_schema = 'dws_commerce_m1a' AND table_name = 'dws_warehouse_daily_net_sales'"
                )[0]["cnt"]
            )

        # Mechanism 1B: clean run first (dws Q3=23000), then inject dirty rows and rerun -> fct has 2 nulls, dws SKIPPED & Q3 stays 23000
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn1b:
            sim1b = MiniDataformSimulator(conn1b)
            cr1b = sim1b.compile(project, CodeCompilationConfig(schema_suffix="m1b"))
            inv1b_clean = sim1b.execute(cr1b)
            m1b_dws_before = int(
                conn1b.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_m1b.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )
            _insert_dirty_rows(conn1b, dirty_rows)
            inv1b_dirty = sim1b.execute(cr1b)
            m1b_fct_nulls = int(
                conn1b.execute_dicts(
                    "SELECT COUNT(*) AS cnt FROM dwd_commerce_m1b.fct_order_settlement WHERE order_id IS NULL"
                )[0]["cnt"]
            )
            m1b_dws_after = int(
                conn1b.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_m1b.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )

        # Mechanism 2A: WAP protects pub_commerce.fct_order_settlement against dirty staging writes
        wap_proj = _build_wap_staging_project(project)
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_wap1:
            sim_w1 = MiniDataformSimulator(conn_wap1)
            wap1 = WapPublishManager(conn_wap1)
            cr_w1 = sim_w1.compile(wap_proj, CodeCompilationConfig(schema_suffix=""))
            inv_w1_clean = sim_w1.execute(
                cr_w1,
                InvocationConfig(
                    included_targets=("assert_settlement_quality",),
                    transitive_dependencies_included=True,
                ),
            )
            pub1 = wap1.publish_candidate(
                assertion_passed=(inv_w1_clean.get_record("assert_settlement_quality").status == ActionExecutionStatus.SUCCEEDED),
            )
            pub1_nulls, pub1_q3 = _query_settlement_metrics(conn_wap1, WAP_DEFAULT_PUBLIC_VIEW)

            _insert_dirty_rows(conn_wap1, dirty_rows)
            inv_w1_dirty = sim_w1.execute(
                cr_w1,
                InvocationConfig(
                    included_targets=("assert_settlement_quality",),
                    transitive_dependencies_included=True,
                ),
            )
            cand_dirty_nulls, _ = _query_settlement_metrics(conn_wap1, WAP_DEFAULT_CANDIDATE_TABLE)
            pub_blocked = wap1.publish_candidate(
                assertion_passed=(inv_w1_dirty.get_record("assert_settlement_quality").status == ActionExecutionStatus.SUCCEEDED),
            )
            pub_after_block_nulls, pub_after_block_q3 = _query_settlement_metrics(conn_wap1, WAP_DEFAULT_PUBLIC_VIEW)

        # Mechanism 2B: late_arrival_scenario + WAP publish + pointer rollback + fullyRefresh
        run1, run2 = scenario["runs"]
        t_run1 = datetime.fromisoformat(run1["run_at_utc"].replace("Z", "+00:00"))
        t_run2 = datetime.fromisoformat(run2["run_at_utc"].replace("Z", "+00:00"))
        exp_lb3 = _pure_python_late_arrival_expected(seed, scenario, 3, False)
        exp_lb30 = _pure_python_late_arrival_expected(seed, scenario, 30, False)
        exp_fr = _pure_python_late_arrival_expected(seed, scenario, 3, True)

        with build_warehouse_db(snapshot_id="S0", engine=ctx.capabilities.engine_mode) as conn_late:
            clk = FakeClock(t_run1)
            sim_late = MiniDataformSimulator(conn_late, clock=clk)
            wap_late = WapPublishManager(conn_late)

            # Run 1 (2026-10-02, S0): initial build
            cr_r1 = sim_late.compile(
                wap_proj,
                CodeCompilationConfig(
                    schema_suffix="",
                    vars={"as_of_date": run1["as_of_date"], "lookback_days": 3},
                ),
            )
            sim_late.execute(cr_r1)

            # Load S1 late refunds with scenario ingested_at overrides at Run 2 (2026-10-17)
            _load_scenario_run2_refunds(conn_late, seed, scenario)
            clk.set_time(t_run2)

            # Publish Run 2 lookback_days = 3 -> gen=1, public Q3 = 25000
            cr_r2_3 = sim_late.compile(
                wap_proj,
                CodeCompilationConfig(
                    schema_suffix="",
                    vars={"as_of_date": run2["as_of_date"], "lookback_days": 3},
                ),
            )
            inv_r2_3 = sim_late.execute(
                cr_r2_3,
                InvocationConfig(
                    included_targets=("assert_settlement_quality",),
                    transitive_dependencies_included=True,
                ),
            )
            late_lb3_inc_rows = int(
                conn_late.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce.fct_refunds_incremental")[0]["cnt"]
            )
            pub_r2_3 = wap_late.publish_candidate(
                assertion_passed=(inv_r2_3.get_record("assert_settlement_quality").status == ActionExecutionStatus.SUCCEEDED),
            )
            _, pub_r2_3_q3 = _query_settlement_metrics(conn_late, WAP_DEFAULT_PUBLIC_VIEW)

            # Publish Run 2 lookback_days = 30 -> gen=2, public Q3 = 23000
            cr_r2_30 = sim_late.compile(
                wap_proj,
                CodeCompilationConfig(
                    schema_suffix="",
                    vars={"as_of_date": run2["as_of_date"], "lookback_days": 30},
                ),
            )
            inv_r2_30 = sim_late.execute(
                cr_r2_30,
                InvocationConfig(
                    included_targets=("assert_settlement_quality",),
                    transitive_dependencies_included=True,
                ),
            )
            late_lb30_inc_rows = int(
                conn_late.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce.fct_refunds_incremental")[0]["cnt"]
            )
            pub_r2_30 = wap_late.publish_candidate(
                assertion_passed=(inv_r2_30.get_record("assert_settlement_quality").status == ActionExecutionStatus.SUCCEEDED),
            )
            _, pub_r2_30_q3 = _query_settlement_metrics(conn_late, WAP_DEFAULT_PUBLIC_VIEW)

            # Rollback pointer -> gen=3, public Q3 returns to 25000
            pub_rb = wap_late.rollback_pointer()
            _, pub_rb_q3 = _query_settlement_metrics(conn_late, WAP_DEFAULT_PUBLIC_VIEW)

        # Fresh S0 -> Run 2 lookback_days = 3 + fullyRefresh=True -> 2 rows, Q3 = 23000
        with build_warehouse_db(snapshot_id="S0", engine=ctx.capabilities.engine_mode) as conn_fr:
            clk_fr = FakeClock(t_run1)
            sim_fr = MiniDataformSimulator(conn_fr, clock=clk_fr)
            cr_fr1 = sim_fr.compile(
                project,
                CodeCompilationConfig(
                    schema_suffix="latefr",
                    vars={"as_of_date": run1["as_of_date"], "lookback_days": 3},
                ),
            )
            sim_fr.execute(cr_fr1)
            _load_scenario_run2_refunds(conn_fr, seed, scenario)
            clk_fr.set_time(t_run2)
            cr_fr2 = sim_fr.compile(
                project,
                CodeCompilationConfig(
                    schema_suffix="latefr",
                    vars={"as_of_date": run2["as_of_date"], "lookback_days": 3},
                ),
            )
            sim_fr.execute(cr_fr2, InvocationConfig(fully_refresh_incremental_tables_enabled=True))
            fr_inc_rows = int(
                conn_fr.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_latefr.fct_refunds_incremental")[0]["cnt"]
            )
            fr_dws_q3 = int(
                conn_fr.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_latefr.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )

        # Mechanism 3: View snapshot restore + Operations target snapshot restore + drop_snapshots
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_m3:
            sim_m3 = MiniDataformSimulator(conn_m3)
            cr_v1 = sim_m3.compile(project, CodeCompilationConfig(schema_suffix="m3"))
            sim_m3.execute(cr_v1, InvocationConfig(included_targets=("stg_sales_orders",)))
            view_rows_before = int(
                conn_m3.execute_dicts("SELECT COUNT(*) AS cnt FROM stg_commerce_m3.stg_sales_orders")[0]["cnt"]
            )

            proj_v2 = copy.deepcopy(project)
            for act in proj_v2["actions"]:
                if act["name"] == "stg_sales_orders":
                    act["sql"] = act["sql"] + " AND product_id = 'A'"
            cr_v2 = sim_m3.compile(proj_v2, CodeCompilationConfig(schema_suffix="m3"))
            inv_v2 = sim_m3.execute(cr_v2, InvocationConfig(included_targets=("stg_sales_orders",)))
            view_rows_modified = int(
                conn_m3.execute_dicts("SELECT COUNT(*) AS cnt FROM stg_commerce_m3.stg_sales_orders")[0]["cnt"]
            )
            view_snap = inv_v2.snapshots[0]
            sim_m3.restore_snapshot(view_snap.snapshot_id)
            view_rows_restored = int(
                conn_m3.execute_dicts("SELECT COUNT(*) AS cnt FROM stg_commerce_m3.stg_sales_orders")[0]["cnt"]
            )

            # Operations action deleting 1 row from its own target table, restored via snapshot, then drop_snapshots
            conn_m3.execute("CREATE SCHEMA IF NOT EXISTS dwd_commerce_m3")
            conn_m3.execute("CREATE TABLE dwd_commerce_m3.ops_target (id INT, note VARCHAR)")
            conn_m3.execute("INSERT INTO dwd_commerce_m3.ops_target VALUES (1, 'keep1'), (2, 'delete_me'), (3, 'keep3')")
            ops_proj = {
                "project_id": "ops_snap_demo",
                "actions": [
                    {
                        "name": "ops_trim",
                        "config": {"type": "operations", "schema": "dwd_commerce_m3", "name": "ops_target"},
                        "sql": "DELETE FROM ${self()} WHERE id = 2",
                    }
                ],
            }
            cr_ops = sim_m3.compile(ops_proj)
            inv_ops = sim_m3.execute(cr_ops)
            ops_rows_after_delete = int(
                conn_m3.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_m3.ops_target")[0]["cnt"]
            )
            ops_snap = inv_ops.snapshots[0]
            sim_m3.restore_snapshot(ops_snap.snapshot_id)
            ops_rows_after_restore = int(
                conn_m3.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_m3.ops_target")[0]["cnt"]
            )
            dropped_snap_tables = sim_m3.drop_snapshots(inv_ops.invocation_id)
            remaining_snap_meta = len(sim_m3.list_snapshots(inv_ops.invocation_id))
            snap_table_exists_after_drop = int(
                conn_m3.execute_dicts(
                    "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                    "WHERE table_schema = '_mini_dataform_snapshots' "
                    "AND table_name = ?",
                    (ops_snap.snapshot_table.split(".", 1)[1],),
                )[0]["cnt"]
            )
            ops_rows_after_drop_snapshots = int(
                conn_m3.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_m3.ops_target")[0]["cnt"]
            )

        # Interactive CLI run driven strictly by --fail-at, --depend-on-assertions, --lookback-days, --full-refresh
        cli_fail_at = ctx.args.fail_at
        cli_depend = bool(ctx.args.depend_on_assertions)
        cli_lookback = int(ctx.args.lookback_days)
        cli_full_refresh = bool(ctx.args.full_refresh)

        cli_fail_info: Optional[Dict[str, Any]] = None
        if cli_fail_at is not None:
            with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_cf:
                sim_cf = MiniDataformSimulator(conn_cf)
                cr_cf = sim_cf.compile(project, CodeCompilationConfig(schema_suffix="clifail"))
                inv_cf = sim_cf.execute(cr_cf, fail_at_step=cli_fail_at)
                cli_fail_info = {
                    "fail_at_step": cli_fail_at,
                    "invocation_status": inv_cf.status,
                    "action_statuses": {k: v.value for k, v in inv_cf.status_by_action().items()},
                }

        cli_gate_proj = _project_with_assertion_gate(project, cli_depend)
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_cg:
            _insert_dirty_rows(conn_cg, dirty_rows)
            sim_cg = MiniDataformSimulator(conn_cg)
            cr_cg = sim_cg.compile(cli_gate_proj, CodeCompilationConfig(schema_suffix="cligate"))
            inv_cg = sim_cg.execute(cr_cg)
            cli_dws_rec = inv_cg.get_record("dws_warehouse_daily_net_sales")
            cli_dws_exists = int(
                conn_cg.execute_dicts(
                    "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                    "WHERE table_schema = 'dws_commerce_cligate' AND table_name = 'dws_warehouse_daily_net_sales'"
                )[0]["cnt"]
            )
            cli_dws_q3_net = (
                int(
                    conn_cg.execute_dicts(
                        "SELECT SUM(net_sales_minor) AS net_minor "
                        "FROM dws_commerce_cligate.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                    )[0]["net_minor"]
                )
                if cli_dws_exists == 1
                else None
            )

        with build_warehouse_db(snapshot_id="S0", engine=ctx.capabilities.engine_mode) as conn_cl:
            clk_cl = FakeClock(t_run1)
            sim_cl = MiniDataformSimulator(conn_cl, clock=clk_cl)
            cr_cl1 = sim_cl.compile(
                project,
                CodeCompilationConfig(
                    schema_suffix="clilate",
                    vars={"as_of_date": run1["as_of_date"], "lookback_days": cli_lookback},
                ),
            )
            sim_cl.execute(cr_cl1)
            _load_scenario_run2_refunds(conn_cl, seed, scenario)
            clk_cl.set_time(t_run2)
            cr_cl2 = sim_cl.compile(
                project,
                CodeCompilationConfig(
                    schema_suffix="clilate",
                    vars={"as_of_date": run2["as_of_date"], "lookback_days": cli_lookback},
                ),
            )
            inv_cl2 = sim_cl.execute(
                cr_cl2,
                InvocationConfig(fully_refresh_incremental_tables_enabled=cli_full_refresh),
            )
            cli_late_inc_rows = int(
                conn_cl.execute_dicts("SELECT COUNT(*) AS cnt FROM dwd_commerce_clilate.fct_refunds_incremental")[0]["cnt"]
            )
            cli_late_dws_q3 = int(
                conn_cl.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor "
                    "FROM dws_commerce_clilate.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
            )

        # Assertions for Mechanism 1, 2, 3
        self.check("mechanism1a_assert_failed", m1a_assert.status, ActionExecutionStatus.FAILED)
        self.check("mechanism1a_dws_skipped", m1a_dws.status, ActionExecutionStatus.SKIPPED)
        self.check("mechanism1a_dws_rows_affected_zero", m1a_dws.rows_affected, 0)
        self.check("mechanism1a_dws_table_absent", m1a_dws_exists, 0)

        self.check("mechanism1b_clean_run_status", inv1b_clean.status, "SUCCEEDED")
        self.check("mechanism1b_dws_q3_before_dirty", m1b_dws_before, clean_q3)
        self.check("mechanism1b_dirty_run_dws_skipped", inv1b_dirty.get_record("dws_warehouse_daily_net_sales").status, ActionExecutionStatus.SKIPPED)
        self.check("mechanism1b_fct_absorbed_2_null_rows", m1b_fct_nulls, expected_dirty_count)
        self.check("mechanism1b_dws_q3_protected_at_23000", m1b_dws_after, clean_q3)

        self.check("mechanism2_wap_clean_published", pub1.published, True)
        self.check("mechanism2_wap_gen1", pub1.generation, 1)
        self.check("mechanism2_wap_gen1_public_q3", pub1_q3, clean_q3)
        self.check("mechanism2_wap_gen1_public_nulls_zero", pub1_nulls, 0)
        self.check("mechanism2_wap_dirty_staging_nulls_2", cand_dirty_nulls, expected_dirty_count)
        self.check("mechanism2_wap_dirty_publish_aborted", pub_blocked.published, False)
        self.check("mechanism2_wap_gen_still_1_after_abort", pub_blocked.generation, 1)
        self.check("mechanism2_wap_public_q3_still_23000", pub_after_block_q3, clean_q3)
        self.check("mechanism2_wap_public_nulls_still_0", pub_after_block_nulls, 0)

        self.check("mechanism2_late_lb3_inc_rows", late_lb3_inc_rows, exp_lb3[0])
        self.check("mechanism2_late_lb3_public_q3", pub_r2_3_q3, exp_lb3[1])
        self.check("mechanism2_late_lb30_inc_rows", late_lb30_inc_rows, exp_lb30[0])
        self.check("mechanism2_late_lb30_public_q3", pub_r2_30_q3, exp_lb30[1])
        self.check("mechanism2_late_lb30_generation_incremented", pub_r2_30.generation, pub_r2_3.generation + 1)
        self.check("mechanism2_late_rollback_generation_incremented", pub_rb.generation, pub_r2_30.generation + 1)
        self.check("mechanism2_late_rollback_public_q3_restored", pub_rb_q3, exp_lb3[1])
        self.check("mechanism2_late_full_refresh_inc_rows", fr_inc_rows, exp_fr[0])
        self.check("mechanism2_late_full_refresh_dws_q3", fr_dws_q3, exp_fr[1])

        self.check("mechanism3_view_snapshot_saved_def", view_snap.existed_before and view_snap.view_definition is not None, True)
        self.check("mechanism3_view_rows_changed_after_replace", view_rows_modified != view_rows_before, True)
        self.check("mechanism3_view_rows_restored", view_rows_restored, view_rows_before)
        self.check("mechanism3_ops_rows_after_delete", ops_rows_after_delete, 2)
        self.check("mechanism3_ops_rows_after_restore", ops_rows_after_restore, 3)
        self.check("mechanism3_drop_snapshots_removed_table", snap_table_exists_after_drop, 0)
        self.check("mechanism3_drop_snapshots_cleared_metadata", remaining_snap_meta, 0)
        self.check("mechanism3_drop_snapshots_keeps_restored_target", ops_rows_after_drop_snapshots, 3)

        summary = (
            f"dependOnDependencyAssertions=true 下 dws {m1a_dws.status.value}（rows={m1a_dws.rows_affected}），"
            f"干净跑后再注脏行 dws Q3 保持 {m1b_dws_after}；"
            f"WAP 拦截脏候选后 gen={pub_blocked.generation}/对外 Q3={pub_after_block_q3}，"
            f"迟到场景 lb3={pub_r2_3_q3}->lb30={pub_r2_30_q3}->回退={pub_rb_q3}，"
            f"fullRefresh={fr_inc_rows}行/{fr_dws_q3}；"
            f"视图恢复={view_rows_restored}行，ops 恢复={ops_rows_after_restore}行且 drop_snapshots 后保持={ops_rows_after_drop_snapshots}行"
        )
        difference = (
            f"基线无门禁时 dws 吸收脏行至 Q3={clean_q3 + 8000}、INSERT 翻倍至 {clean_q3 - 2000}；"
            f"开启断言门禁+MERGE+WAP 后 dws 与对外视图保持 {clean_q3}，回退指针在单事务内切回 {pub_rb_q3}"
        )
        cause = (
            "dependOnDependencyAssertions=true 阻断 DAG 内部下游，"
            "WAP 通过隔离候选表+同事务更新 publish_pointer 与对外视图阻断外部消费者脏读，"
            "动作前表/视图快照与 drop_snapshots 完成物理恢复与副本清理"
        )

        return {
            "assertion_gate_mechanism": {
                "dirty_first_run_dws_status": m1a_dws.status.value,
                "dirty_first_run_dws_rows_affected": m1a_dws.rows_affected,
                "dirty_first_run_dws_table_exists": m1a_dws_exists,
                "post_clean_dirty_fct_nulls": m1b_fct_nulls,
                "post_clean_dirty_dws_q3_minor": m1b_dws_after,
            },
            "wap_and_late_arrival": mark_simulated(
                "WapPublishManager",
                {
                    "dirty_guard": {
                        "initial_pub": pub1.to_dict(),
                        "candidate_dirty_nulls": cand_dirty_nulls,
                        "blocked_pub": pub_blocked.to_dict(),
                        "public_q3_after_abort": pub_after_block_q3,
                        "public_nulls_after_abort": pub_after_block_nulls,
                    },
                    "late_arrival_scenario": {
                        "run2_lookback_3": {
                            "incremental_rows": late_lb3_inc_rows,
                            "public_q3_net_minor": pub_r2_3_q3,
                            "publish": pub_r2_3.to_dict(),
                        },
                        "run2_lookback_30": {
                            "incremental_rows": late_lb30_inc_rows,
                            "public_q3_net_minor": pub_r2_30_q3,
                            "publish": pub_r2_30.to_dict(),
                        },
                        "rollback": {
                            "public_q3_net_minor": pub_rb_q3,
                            "publish": pub_rb.to_dict(),
                        },
                        "run2_lookback_3_full_refresh": {
                            "incremental_rows": fr_inc_rows,
                            "dws_q3_net_minor": fr_dws_q3,
                        },
                    },
                },
                note="Local DuckDB atomic view + publish_pointer WAP simulation (not BigQuery table swap or Dataform ReleaseConfig)",
            ),
            "snapshot_restore_and_cleanup": mark_simulated(
                "TableAndViewSnapshots",
                {
                    "view_rows_before": view_rows_before,
                    "view_rows_modified": view_rows_modified,
                    "view_rows_restored": view_rows_restored,
                    "ops_rows_after_delete": ops_rows_after_delete,
                    "ops_rows_after_restore": ops_rows_after_restore,
                    "dropped_snapshot_tables": dropped_snap_tables,
                    "remaining_snapshot_metadata": remaining_snap_meta,
                    "ops_rows_after_drop_snapshots": ops_rows_after_drop_snapshots,
                },
                note="Pre-action view definition and table copy approximation of BigQuery Time Travel",
            ),
            "interactive_cli_run": {
                "args": {
                    "fail_at": cli_fail_at,
                    "depend_on_assertions": cli_depend,
                    "lookback_days": cli_lookback,
                    "full_refresh": cli_full_refresh,
                },
                "fail_at_run": cli_fail_info,
                "assertion_gate_run": {
                    "dws_status": cli_dws_rec.status.value,
                    "dws_rows_affected": cli_dws_rec.rows_affected,
                    "dws_table_exists": cli_dws_exists,
                    "dws_q3_net_minor": cli_dws_q3_net,
                },
                "late_arrival_run2": {
                    "invocation_status": inv_cl2.status,
                    "incremental_rows": cli_late_inc_rows,
                    "dws_q3_net_minor": cli_late_dws_q3,
                },
            },
            "summary": summary,
            "difference": difference,
            "cause": cause,
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        project = load_mini_dataform_json()
        dirty_rows = project["dirty_rows_injection"]
        expected_dirty_count = sum(1 for r in dirty_rows if r.get("order_id") is None)

        # 1. Without WAP (only dependOnDependencyAssertions=true): physical fct_order_settlement still gets 2 null rows
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_no_wap:
            _insert_dirty_rows(conn_no_wap, dirty_rows)
            sim_no_wap = MiniDataformSimulator(conn_no_wap)
            cr_no_wap = sim_no_wap.compile(project, CodeCompilationConfig(schema_suffix="bnd_nowap"))
            inv_no_wap = sim_no_wap.execute(cr_no_wap)
            phys_fct_nulls, _ = _query_settlement_metrics(conn_no_wap, "dwd_commerce_bnd_nowap.fct_order_settlement")

        # 2. With WAP + failed assertion: querying pub_commerce.fct_order_settlement still yields 0 null rows
        wap_proj = _build_wap_staging_project(project)
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_w:
            sim_w = MiniDataformSimulator(conn_w)
            wap = WapPublishManager(conn_w)
            cr_w = sim_w.compile(wap_proj, CodeCompilationConfig(schema_suffix=""))
            inv_clean = sim_w.execute(
                cr_w,
                InvocationConfig(
                    included_targets=("assert_settlement_quality",),
                    transitive_dependencies_included=True,
                ),
            )
            wap.publish_candidate(
                assertion_passed=(inv_clean.get_record("assert_settlement_quality").status == ActionExecutionStatus.SUCCEEDED),
            )

            _insert_dirty_rows(conn_w, dirty_rows)
            inv_dirty = sim_w.execute(
                cr_w,
                InvocationConfig(
                    included_targets=("assert_settlement_quality",),
                    transitive_dependencies_included=True,
                ),
            )
            wap_pub_res = wap.publish_candidate(
                assertion_passed=(inv_dirty.get_record("assert_settlement_quality").status == ActionExecutionStatus.SUCCEEDED),
            )
            staging_nulls, _ = _query_settlement_metrics(conn_w, WAP_DEFAULT_CANDIDATE_TABLE)
            public_view_nulls, public_view_q3 = _query_settlement_metrics(conn_w, WAP_DEFAULT_PUBLIC_VIEW)

        self.check("boundary_no_wap_dws_skipped", inv_no_wap.get_record("dws_warehouse_daily_net_sales").status, ActionExecutionStatus.SKIPPED)
        self.check("boundary_no_wap_physical_fct_has_2_null_rows", phys_fct_nulls, expected_dirty_count)
        self.check("boundary_wap_staging_has_2_null_rows", staging_nulls, expected_dirty_count)
        self.check("boundary_wap_publish_aborted", wap_pub_res.published, False)
        self.check("boundary_wap_public_view_null_rows_zero", public_view_nulls, 0)

        summary = (
            f"不走 WAP 仅开断言门禁时，直查物理表空 order_id={phys_fct_nulls}条；"
            f"走 WAP 且断言失败时，候选表空 order_id={staging_nulls}条，但查 {WAP_DEFAULT_PUBLIC_VIEW} 空 order_id={public_view_nulls}条（Q3={public_view_q3}）"
        )

        return {
            "without_wap_physical_exposure": {
                "dws_status": inv_no_wap.get_record("dws_warehouse_daily_net_sales").status.value,
                "physical_fct_null_order_id_rows": phys_fct_nulls,
            },
            "with_wap_public_view_protection": {
                "staging_null_order_id_rows": staging_nulls,
                "publish_aborted": not wap_pub_res.published,
                "public_view": WAP_DEFAULT_PUBLIC_VIEW,
                "public_view_null_order_id_rows": public_view_nulls,
                "public_view_q3_net_minor": public_view_q3,
            },
            "summary": summary,
        }


if __name__ == "__main__":
    sys.exit(Lab12AssertionGateRecovery.cli_main())
