"""Unit tests for the shared Mini Dataform simulator (WI-20).

Covers P2-A requirements:
1. Hermetic pure compilation (reproducible hash, immutable CompilationResult,
   canonicalTarget vs target, ${ref()}/${self()}/${var()} macro expansion).
2. Non-Hermetic counterexample switch (clock-dependent hash divergence).
3. CompilationResult 24-hour expiration via injectable FakeClock.
4. Topological DAG execution across table/incremental/view/assertion/operations
   and InvocationConfig subgraph pruning + full-refresh toggle.
5. Action-level and InvocationConfig-level dependOnDependencyAssertions rules.
6. Section 12.4 LAB-12 critical rows verified directly on shared fixtures:
   - Parallel assertion vs downstream -> downstream absorbs 2 null-order_id rows.
   - dependOnDependencyAssertions=True -> downstream SKIPPED, absorbs 0 rows.
   - Incremental INSERT INTO crash+rerun duplicates vs uniqueKey MERGE idempotency.
7. Failure injection, cancellation (Cancel != Rollback), and pre-action snapshot restore.
8. README first-line non-compatibility disclaimer and exclusion from lab registry.
9. Native DuckDB schema requirement (tests skip with reason in compat mode).
"""

from __future__ import annotations

import copy
import dataclasses
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

from unittest import mock

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    compute_all_benchmarks,
    compute_period_metrics,
    load_mini_dataform_json,
    load_seed_json,
)
from data_agent_labs.engine import build_warehouse_db, detect_engine, open_db  # noqa: E402
from data_agent_labs.registry import list_labs  # noqa: E402
from data_agent_labs.mini_dataform import (  # noqa: E402
    ActionExecutionStatus,
    ActionType,
    CodeCompilationConfig,
    CompilationResult,
    DryRunResult,
    FakeClock,
    InvocationConfig,
    MiniDataformCompileError,
    MiniDataformCyclicDependencyError,
    MiniDataformExpiredError,
    MiniDataformSimulator,
    MiniDataformUnresolvedRefError,
    MiniDataformUnsupportedEngineError,
    WAP_DEFAULT_CANDIDATE_TABLE,
    WAP_DEFAULT_PUBLIC_VIEW,
    WAP_POINTER_TABLE,
    WapPublishManager,
    WorkflowInvocationResult,
    compile_project,
    dry_run,
)


def _skip_if_no_native_schema(testcase: unittest.TestCase) -> None:
    """Skip DuckDB-schema-dependent simulator tests cleanly in compat mode."""
    caps = detect_engine()
    if caps.engine_mode != "native" or not caps.supports_schemas:
        testcase.skipTest(
            f"Mini Dataform simulator requires native DuckDB schema capability "
            f"(skipped in {caps.engine_label}: {caps.fallback_reason})"
        )


def _load_clean_plus_dirty_into_db(conn, seed_data, dirty_rows) -> None:
    """Insert fixture dirty_rows_injection rows into an opened warehouse sales_orders table."""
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


class TestMiniDataformSimulator(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_mini_dataform_json()
        cls.seed = load_seed_json()

    def test_01_hermetic_compile_reproducible_immutable_targets_and_macros(self) -> None:
        clock = FakeClock(datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc))
        cfg = CodeCompilationConfig(
            default_database="mini_commerce_dw",
            default_schema="dwd_commerce",
            schema_suffix="pr88",
            table_prefix="sbx_",
            vars={"lookback_days": 3, "as_of_date": "2026-10-03"},
        )
        cr1 = compile_project(self.project, cfg, clock=clock)
        self.assertIsInstance(cr1, CompilationResult)
        self.assertTrue(cr1.is_hermetic)

        # Immutable dataclass + tuple collections
        with self.assertRaises(dataclasses.FrozenInstanceError):
            cr1.content_hash = "tampered"  # type: ignore[misc]
        self.assertIsInstance(cr1.actions, tuple)

        # Advancing clock later with same input produces byte-identical content_hash
        clock.advance(hours=5, minutes=30)
        cr2 = compile_project(self.project, cfg, clock=clock)
        self.assertEqual(cr1.content_hash, cr2.content_hash)
        self.assertEqual(cr1.compilation_id, cr2.compilation_id)
        self.assertEqual(cr1.execution_order, cr2.execution_order)

        # Check canonicalTarget vs physical target separation & expanded SQL
        settlement = cr1.get_action("fct_order_settlement")
        self.assertEqual(settlement.canonical_target.schema, "dwd_commerce")
        self.assertEqual(settlement.canonical_target.name, "fct_order_settlement")
        self.assertEqual(settlement.target.schema, "dwd_commerce_pr88")
        self.assertEqual(settlement.target.name, "sbx_fct_order_settlement")
        self.assertIn("stg_commerce_pr88.sbx_stg_sales_orders", settlement.expanded_sql)
        self.assertIn("dwd_commerce_pr88.sbx_fct_refunds_incremental", settlement.expanded_sql)
        dep_names = {d.name for d in settlement.dependency_targets}
        self.assertEqual(dep_names, {"sbx_stg_sales_orders", "sbx_fct_refunds_incremental"})
        self.assertEqual(set(settlement.dependency_names), {"stg_sales_orders", "fct_refunds_incremental"})

        # Check 1-arg ${ref("...")} and ${self()} macros
        single_ref_proj = {
            "project_id": "macro_check",
            "default_config": {"defaultSchema": "dwd_commerce"},
            "actions": [
                {
                    "name": "base_t",
                    "config": {"type": "table", "schema": "stg_commerce", "name": "base_t"},
                    "sql": "SELECT 1 AS id",
                },
                {
                    "name": "self_ops",
                    "config": {"type": "operations", "schema": "dwd_commerce", "name": "self_ops"},
                    "sql": "CREATE TABLE IF NOT EXISTS ${self()} AS SELECT * FROM ${ref(\"base_t\")}",
                },
            ],
        }
        cr_macro = compile_project(
            single_ref_proj,
            CodeCompilationConfig(schema_suffix="dev", table_prefix="t_"),
        )
        ops_act = cr_macro.get_action("self_ops")
        self.assertIn("dwd_commerce_dev.t_self_ops", ops_act.expanded_sql)
        self.assertIn("stg_commerce_dev.t_base_t", ops_act.expanded_sql)
        self.assertEqual([d.name for d in ops_act.dependency_targets], ["t_base_t"])
        self.assertEqual(list(ops_act.dependency_names), ["base_t"])

        # Cycle detection and unresolved ref detection
        cyclic_proj = {
            "project_id": "cycle",
            "actions": [
                {"name": "a", "config": {"type": "table"}, "sql": "SELECT * FROM ${ref(\"b\")}"},
                {"name": "b", "config": {"type": "table"}, "sql": "SELECT * FROM ${ref(\"a\")}"},
            ],
        }
        with self.assertRaises(MiniDataformCyclicDependencyError):
            compile_project(cyclic_proj)

        bad_ref_proj = {
            "project_id": "bad_ref",
            "actions": [
                {"name": "a", "config": {"type": "table"}, "sql": "SELECT * FROM ${ref(\"missing\")}"},
            ],
        }
        with self.assertRaises(MiniDataformUnresolvedRefError):
            compile_project(bad_ref_proj)

    def test_02_non_hermetic_compile_switch_diverges_on_identical_inputs(self) -> None:
        clock = FakeClock(datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc))
        cfg = CodeCompilationConfig(default_schema="dwd_commerce", schema_suffix="pr88")

        cr_a = compile_project(self.project, cfg, clock=clock, non_hermetic=True)
        clock.advance(seconds=1)
        cr_b = compile_project(self.project, cfg, clock=clock, non_hermetic=True)

        self.assertFalse(cr_a.is_hermetic)
        self.assertNotEqual(cr_a.content_hash, cr_b.content_hash)

        # Even without custom FakeClock, two calls with non_hermetic=True must diverge
        cr_wall_1 = compile_project(self.project, cfg, non_hermetic=True)
        cr_wall_2 = compile_project(self.project, cfg, non_hermetic=True)
        self.assertNotEqual(cr_wall_1.content_hash, cr_wall_2.content_hash)

    def test_03_var_macro_lookback_days_3_vs_30_affects_late_refund_capture(self) -> None:
        _skip_if_no_native_schema(self)

        # Build independent fixture expectation with a 15-day late refund (Ch10.6 scenario)
        seed = load_seed_json()
        late_refund = {
            "refund_id": "RF-LATE-15D",
            "line_id": "L3",
            "order_id": "ORD-2026Q3-001",
            "refund_minor": 1500,
            "refund_status": "settled",
            "occurred_at": "2026-09-18T10:00:00Z",  # 15 days before as_of_date 2026-10-03
            "ingested_at": "2026-10-03T07:45:00Z",
            "snapshot_tag": "S1",
            "return_note": "跨境晚到退款 15.00 元",
            "note": "15 days late refund for lookback window test",
        }
        all_refunds_with_late = list(seed["refund_events_s1"]) + [late_refund]

        as_of_dt = datetime(2026, 10, 3, 0, 0, 0, tzinfo=timezone.utc)

        def _expected_net_for_lookback(days: int) -> int:
            cutoff = as_of_dt - timedelta(days=days)
            captured = [
                r
                for r in all_refunds_with_late
                if datetime.fromisoformat(r["occurred_at"].replace("Z", "+00:00")) >= cutoff
            ]
            return compute_period_metrics(seed["sales_orders"], captured, "2026-07-01", "2026-10-01")[
                "v2_net_minor"
            ]

        expected_3d = _expected_net_for_lookback(3)
        expected_30d = _expected_net_for_lookback(30)
        self.assertEqual(expected_3d - expected_30d, 1500)

        var_project = {
            "project_id": "lookback_var_test",
            "default_config": {"defaultSchema": "dwd_commerce"},
            "actions": [
                {
                    "name": "fct_refunds_windowed",
                    "config": {
                        "type": "incremental",
                        "schema": "dwd_commerce",
                        "uniqueKey": ["refund_id"],
                    },
                    "sql": (
                        "SELECT refund_id, line_id, refund_minor FROM sales_refunds "
                        "WHERE refund_status = 'settled' "
                        "AND CAST(occurred_at AS TIMESTAMP) >= "
                        "CAST('${var(\"as_of_date\")} 00:00:00' AS TIMESTAMP) "
                        "- INTERVAL '${var(\"lookback_days\")} days'"
                    ),
                },
                {
                    "name": "dws_q3_net",
                    "config": {"type": "table", "schema": "dws_commerce"},
                    "sql": (
                        "WITH r AS (SELECT line_id, SUM(refund_minor) AS refund_minor "
                        "FROM ${ref(\"dwd_commerce\", \"fct_refunds_windowed\")} GROUP BY line_id) "
                        "SELECT SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor "
                        "FROM sales_orders s LEFT JOIN r ON s.line_id = r.line_id "
                        "WHERE s.quarter = '2026Q3' AND s.status = 'paid' AND s.is_test_account = FALSE"
                    ),
                },
            ],
        }

        for lookback, expected_net in ((3, expected_3d), (30, expected_30d)):
            with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
                conn.execute(
                    "INSERT INTO sales_refunds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        late_refund["refund_id"],
                        late_refund["line_id"],
                        late_refund["order_id"],
                        int(late_refund["refund_minor"]),
                        late_refund["refund_status"],
                        late_refund["occurred_at"],
                        late_refund["ingested_at"],
                        late_refund["snapshot_tag"],
                        late_refund["return_note"],
                        late_refund["note"],
                    ),
                )
                sim = MiniDataformSimulator(conn)
                cfg = CodeCompilationConfig(
                    schema_suffix=f"lb{lookback}",
                    vars={"lookback_days": lookback, "as_of_date": "2026-10-03"},
                )
                cr = sim.compile(var_project, cfg)
                self.assertIn(f"INTERVAL '{lookback} days'", cr.get_action("fct_refunds_windowed").expanded_sql)
                inv = sim.execute(cr)
                self.assertEqual(inv.status, "SUCCEEDED")
                rows = conn.execute_dicts(f"SELECT net_minor FROM dws_commerce_lb{lookback}.dws_q3_net")
                self.assertEqual(rows[0]["net_minor"], expected_net)

    def test_04_compilation_24h_expiration_with_fake_clock(self) -> None:
        _skip_if_no_native_schema(self)

        clock = FakeClock(datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc))
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn, clock=clock)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="exp_test"))

            # Within 24h window -> succeeds (and expired_rejected is removed per W-7)
            clock.advance(hours=23, minutes=59)
            self.assertFalse(cr.is_expired(clock.now()))
            inv_ok = sim.execute(cr)
            self.assertEqual(inv_ok.status, "SUCCEEDED")
            self.assertFalse(hasattr(inv_ok, "expired_rejected"))
            self.assertNotIn(
                "expired_rejected",
                {f.name for f in dataclasses.fields(WorkflowInvocationResult)},
            )

            # Past 24h -> must reject with MiniDataformExpiredError
            clock.advance(minutes=2)
            self.assertTrue(cr.is_expired(clock.now()))
            with self.assertRaises(MiniDataformExpiredError) as ctx:
                sim.execute(cr)
            self.assertEqual(ctx.exception.reason_code, "COMPILATION_EXPIRED")

    def test_05_topological_order_all_5_action_types_and_invocation_subgraph(self) -> None:
        _skip_if_no_native_schema(self)

        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="topo"))

            # Topological order invariants
            idx = {name: i for i, name in enumerate(cr.execution_order)}
            self.assertLess(idx["stg_sales_orders"], idx["fct_order_settlement"])
            self.assertLess(idx["fct_refunds_incremental"], idx["fct_order_settlement"])
            self.assertLess(idx["fct_order_settlement"], idx["assert_settlement_quality"])
            self.assertLess(idx["fct_order_settlement"], idx["dws_warehouse_daily_net_sales"])

            # Single-target invocation without closures runs only fct_refunds_incremental
            inv_single = sim.execute(
                cr,
                InvocationConfig(included_targets=("fct_refunds_incremental",)),
            )
            self.assertEqual(inv_single.status, "SUCCEEDED")
            self.assertEqual(inv_single.selected_targets, ("fct_refunds_incremental",))

            # Transitive dependents from stg_sales_orders pulls settlement + assertion + dws
            inv_down = sim.execute(
                cr,
                InvocationConfig(
                    included_targets=("stg_sales_orders",),
                    transitive_dependents_included=True,
                ),
            )
            self.assertEqual(inv_down.status, "SUCCEEDED")
            self.assertEqual(
                set(inv_down.selected_targets),
                {
                    "stg_sales_orders",
                    "fct_order_settlement",
                    "assert_settlement_quality",
                    "dws_warehouse_daily_net_sales",
                },
            )

            # Transitive dependencies from fct_order_settlement pulls both upstream nodes
            inv_up = sim.execute(
                cr,
                InvocationConfig(
                    included_targets=("fct_order_settlement",),
                    transitive_dependencies_included=True,
                ),
            )
            self.assertEqual(inv_up.status, "SUCCEEDED")
            self.assertEqual(
                set(inv_up.selected_targets),
                {"stg_sales_orders", "fct_refunds_incremental", "fct_order_settlement"},
            )

            # operations action type + full refresh test
            ops_proj = {
                "project_id": "ops_and_refresh",
                "actions": [
                    {
                        "name": "inc_tbl",
                        "config": {"type": "incremental", "schema": "dwd_commerce", "uniqueKey": ["k"]},
                        "sql": "SELECT 1 AS k, 100 AS v",
                    },
                    {
                        "name": "audit_ops",
                        "config": {"type": "operations", "schema": "dwd_commerce"},
                        "sql": (
                            "CREATE TABLE IF NOT EXISTS ${self()}_log (note VARCHAR); "
                            "INSERT INTO ${self()}_log VALUES ('from_${ref(\"inc_tbl\")}')"
                        ),
                    },
                ],
            }
            cr_ops = sim.compile(ops_proj, CodeCompilationConfig(schema_suffix="ops"))
            inv_ops1 = sim.execute(cr_ops)
            self.assertEqual(inv_ops1.status, "SUCCEEDED")
            # Insert an extra stale row into inc_tbl, then run with fully_refresh=True -> resets to 1 row
            conn.execute("INSERT INTO dwd_commerce_ops.inc_tbl VALUES (999, 999)")
            inv_ops2 = sim.execute(
                cr_ops,
                InvocationConfig(
                    included_targets=("inc_tbl",),
                    fully_refresh_incremental_tables_enabled=True,
                ),
            )
            self.assertEqual(inv_ops2.get_record("inc_tbl").write_strategy, "FULL_REFRESH_CREATE_OR_REPLACE")
            inc_rows = conn.execute_dicts("SELECT * FROM dwd_commerce_ops.inc_tbl")
            self.assertEqual(len(inc_rows), 1)

    def test_06_lab12_rows_1_and_2_parallel_vs_depend_on_dependency_assertions(self) -> None:
        _skip_if_no_native_schema(self)

        dirty_rows = self.project["dirty_rows_injection"]
        expected_dirty_count = sum(1 for r in dirty_rows if r.get("order_id") is None)
        self.assertEqual(expected_dirty_count, 2)

        clean_q3 = compute_period_metrics(
            self.seed["sales_orders"],
            self.seed["refund_events_s1"],
            "2026-07-01",
            "2026-10-01",
        )["v2_net_minor"]
        dirty_net = sum(int(r["discounted_minor"]) for r in dirty_rows if r.get("order_id") is None)
        expected_polluted_q3 = clean_q3 + dirty_net

        # W-2: InvocationConfig must NOT carry depend_on_dependency_assertions
        self.assertNotIn(
            "depend_on_dependency_assertions",
            {f.name for f in dataclasses.fields(InvocationConfig)},
        )
        with self.assertRaises(TypeError):
            InvocationConfig(depend_on_dependency_assertions=False)  # type: ignore[call-arg]

        # Row 1: Parallel (deep-copy fixture in memory and set action-level dependOnDependencyAssertions=False)
        par_proj = copy.deepcopy(self.project)
        for act in par_proj["actions"]:
            if act["name"] == "dws_warehouse_daily_net_sales":
                act["config"]["dependOnDependencyAssertions"] = False

        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            _load_clean_plus_dirty_into_db(conn, self.seed, dirty_rows)
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(par_proj, CodeCompilationConfig(schema_suffix="par"))
            inv_par = sim.execute(cr, InvocationConfig())

            assert_rec = inv_par.get_record("assert_settlement_quality")
            dws_rec = inv_par.get_record("dws_warehouse_daily_net_sales")
            self.assertEqual(assert_rec.status, ActionExecutionStatus.FAILED)
            self.assertEqual(assert_rec.violation_count, expected_dirty_count)
            self.assertEqual(dws_rec.status, ActionExecutionStatus.SUCCEEDED)

            # Upstream fct_order_settlement absorbed the 2 null order_id rows and dws consumed them
            null_orders_in_fct = conn.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM dwd_commerce_par.fct_order_settlement WHERE order_id IS NULL"
            )[0]["cnt"]
            dws_q3_sum = conn.execute_dicts(
                "SELECT SUM(net_sales_minor) AS total_net FROM dws_commerce_par.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
            )[0]["total_net"]
            self.assertEqual(null_orders_in_fct, expected_dirty_count)
            self.assertEqual(dws_q3_sum, expected_polluted_q3)

        # Row 2: dependOnDependencyAssertions=True (default action-level config from fixture: True)
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            _load_clean_plus_dirty_into_db(conn, self.seed, dirty_rows)
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="gate"))
            inv_gate = sim.execute(cr, InvocationConfig())

            assert_rec = inv_gate.get_record("assert_settlement_quality")
            dws_rec = inv_gate.get_record("dws_warehouse_daily_net_sales")
            self.assertEqual(assert_rec.status, ActionExecutionStatus.FAILED)
            self.assertEqual(assert_rec.violation_count, expected_dirty_count)
            self.assertEqual(dws_rec.status, ActionExecutionStatus.SKIPPED)
            self.assertEqual(dws_rec.rows_affected, 0)

            # Downstream dws table was NOT created / absorbed 0 rows
            tbl_cnt = conn.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                "WHERE table_schema = 'dws_commerce_gate' AND table_name = 'dws_warehouse_daily_net_sales'"
            )[0]["cnt"]
            self.assertEqual(tbl_cnt, 0)

    def test_07_lab12_row_3_insert_duplicates_vs_merge_idempotent_and_cancel_retains_writes(self) -> None:
        _skip_if_no_native_schema(self)

        settled_refunds_s1 = [r for r in self.seed["refund_events_s1"] if r["refund_status"] == "settled"]
        expected_refund_rows = len(settled_refunds_s1)
        clean_q3 = compute_period_metrics(
            self.seed["sales_orders"],
            self.seed["refund_events_s1"],
            "2026-07-01",
            "2026-10-01",
        )["v2_net_minor"]
        refund_sum_s1 = sum(int(r["refund_minor"]) for r in settled_refunds_s1)
        expected_doubled_net = clean_q3 - refund_sum_s1  # refunds applied twice

        # (A) INSERT INTO mode: fail at step 3, then rerun -> duplicate rows in incremental table!
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="ins"))

            inv_fail = sim.execute(
                cr,
                InvocationConfig(incremental_write_mode="insert"),
                fail_at_step=3,
            )
            self.assertEqual(inv_fail.status, "FAILED")
            self.assertEqual(inv_fail.get_record("stg_sales_orders").status, ActionExecutionStatus.SUCCEEDED)
            self.assertEqual(inv_fail.get_record("fct_refunds_incremental").status, ActionExecutionStatus.SUCCEEDED)
            self.assertEqual(inv_fail.get_record("fct_order_settlement").status, ActionExecutionStatus.FAILED)
            self.assertEqual(inv_fail.get_record("assert_settlement_quality").status, ActionExecutionStatus.SKIPPED)
            self.assertEqual(inv_fail.get_record("dws_warehouse_daily_net_sales").status, ActionExecutionStatus.SKIPPED)

            # Rerun in INSERT mode -> duplicates!
            inv_rerun_ins = sim.execute(cr, InvocationConfig(incremental_write_mode="insert"))
            self.assertEqual(inv_rerun_ins.status, "SUCCEEDED")
            cnt_ins = conn.execute_dicts(
                "SELECT COUNT(*) AS total_rows, COUNT(DISTINCT refund_id) AS uniq_rows "
                "FROM dwd_commerce_ins.fct_refunds_incremental"
            )[0]
            self.assertEqual(cnt_ins["total_rows"], expected_refund_rows * 2)
            self.assertEqual(cnt_ins["uniq_rows"], expected_refund_rows)
            q3_net_ins = conn.execute_dicts(
                "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_ins.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
            )[0]["net_minor"]
            self.assertEqual(q3_net_ins, expected_doubled_net)

        # (B) MERGE mode (uniqueKey=["refund_id"]): fail at step 3, then rerun -> idempotent, zero duplicates!
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="mrg"))

            inv_fail_mrg = sim.execute(
                cr,
                InvocationConfig(incremental_write_mode="merge"),
                fail_at_step=3,
            )
            self.assertEqual(inv_fail_mrg.status, "FAILED")

            inv_rerun_mrg = sim.execute(cr, InvocationConfig(incremental_write_mode="merge"))
            self.assertEqual(inv_rerun_mrg.status, "SUCCEEDED")
            self.assertEqual(inv_rerun_mrg.get_record("fct_refunds_incremental").write_strategy, "UNIQUE_KEY_MERGE")
            cnt_mrg = conn.execute_dicts(
                "SELECT COUNT(*) AS total_rows, COUNT(DISTINCT refund_id) AS uniq_rows "
                "FROM dwd_commerce_mrg.fct_refunds_incremental"
            )[0]
            self.assertEqual(cnt_mrg["total_rows"], expected_refund_rows)
            self.assertEqual(cnt_mrg["uniq_rows"], expected_refund_rows)
            q3_net_mrg = conn.execute_dicts(
                "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_mrg.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
            )[0]["net_minor"]
            self.assertEqual(q3_net_mrg, clean_q3)

        # (C) Cancel at step 3 -> Invocation CANCELLED, step 3..5 CANCELLED, step 2 writes RETAINED (Cancel != Rollback)
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="can"))
            inv_can = sim.execute(cr, cancel_at_step=3)
            self.assertEqual(inv_can.status, "CANCELLED")
            self.assertTrue(inv_can.cancelled)
            self.assertEqual(inv_can.get_record("fct_refunds_incremental").status, ActionExecutionStatus.SUCCEEDED)
            self.assertEqual(inv_can.get_record("fct_order_settlement").status, ActionExecutionStatus.CANCELLED)
            self.assertEqual(inv_can.get_record("dws_warehouse_daily_net_sales").status, ActionExecutionStatus.CANCELLED)

            retained_rows = conn.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM dwd_commerce_can.fct_refunds_incremental"
            )[0]["cnt"]
            self.assertEqual(retained_rows, expected_refund_rows)

    def test_08_pre_action_snapshots_and_time_travel_restore(self) -> None:
        _skip_if_no_native_schema(self)

        clean_q3 = compute_period_metrics(
            self.seed["sales_orders"],
            self.seed["refund_events_s1"],
            "2026-07-01",
            "2026-10-01",
        )["v2_net_minor"]
        dirty_rows = self.project["dirty_rows_injection"]
        expected_polluted_q3 = clean_q3 + sum(int(r["discounted_minor"]) for r in dirty_rows)

        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="tt"))

            # First clean run creates baseline tables
            inv_clean = sim.execute(cr)
            self.assertEqual(inv_clean.status, "SUCCEEDED")
            self.assertEqual(
                conn.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_tt.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"],
                clean_q3,
            )

            # Second run after dirty rows injection (action-level gate disabled in memory) pollutes downstream tables
            par_proj = copy.deepcopy(self.project)
            for act in par_proj["actions"]:
                if act["name"] == "dws_warehouse_daily_net_sales":
                    act["config"]["dependOnDependencyAssertions"] = False
            cr_par = sim.compile(par_proj, CodeCompilationConfig(schema_suffix="tt"))
            _load_clean_plus_dirty_into_db(conn, self.seed, dirty_rows)
            inv_bad = sim.execute(cr_par)
            self.assertGreater(len(inv_bad.snapshots), 0)
            self.assertEqual(
                conn.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_tt.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"],
                expected_polluted_q3,
            )

            # Restore to pre-action snapshots of inv_bad -> both fct & dws return to clean_q3
            restored = sim.restore_before_invocation(inv_bad.invocation_id)
            self.assertIn("dwd_commerce_tt.fct_order_settlement", restored)
            self.assertIn("dws_commerce_tt.dws_warehouse_daily_net_sales", restored)
            self.assertEqual(
                conn.execute_dicts(
                    "SELECT SUM(net_sales_minor) AS net_minor FROM dws_commerce_tt.dws_warehouse_daily_net_sales WHERE quarter = '2026Q3'"
                )[0]["net_minor"],
                clean_q3,
            )

    def test_09_readme_disclaimer_and_simulator_excluded_from_lab_registry(self) -> None:
        readme_path = (
            _LABS_ROOT / "src" / "data_agent_labs" / "mini_dataform" / "README.md"
        )
        self.assertTrue(readme_path.exists(), f"Missing simulator README: {readme_path}")
        first_line = readme_path.read_text(encoding="utf-8").splitlines()[0]
        self.assertIn("不兼容真实 Dataform", first_line)
        full_text = readme_path.read_text(encoding="utf-8")
        # W-2: action-level only, InvocationConfig has no assertion override
        self.assertIn("dependOnDependencyAssertions", full_text)
        self.assertIn("InvocationConfig", full_text)
        self.assertNotIn("InvocationConfig.depend_on_dependency_assertions", full_text)
        # W-6: 3 differences between DELETE+INSERT and real MERGE
        self.assertIn("IS NOT DISTINCT FROM", full_text)
        self.assertIn("MERGE_DUPLICATE_SOURCE_KEY", full_text)
        self.assertIn("SELECT *", full_text)
        # W-7: educational counterexample switches table
        self.assertIn("真实 Dataform 无对应字段", full_text)
        self.assertIn("incremental_write_mode", full_text)
        self.assertIn("non_hermetic", full_text)
        self.assertIn("allow_expired", full_text)
        # Section 4: [D1] 24h boundary modeling note
        self.assertIn("[D1]", full_text)

        # W-4: Shared module must NOT be registered as an experiment (no total count check)
        all_specs = list_labs(include_example=True)
        self.assertGreater(len(all_specs), 0)
        for spec in all_specs:
            self.assertNotIn("MINI", spec.lab_id.upper())
            self.assertNotIn("DATAFORM", spec.lab_id.upper())
            self.assertNotIn("mini_dataform", spec.folder_name.lower())
            self.assertNotIn("mini_dataform", spec.module_path.lower())

    def test_10_compat_connection_rejected_without_faking_schemas(self) -> None:
        with open_db(":memory:", engine="compat") as compat_conn:
            with self.assertRaises(MiniDataformUnsupportedEngineError):
                MiniDataformSimulator(compat_conn)

    def test_11_w1_config_field_merge_precedence_and_vars(self) -> None:
        proj = {
            "project_id": "w1_merge",
            "default_config": {
                "defaultDatabase": "proj_dw",
                "defaultSchema": "proj_dwd",
                "assertionSchema": "proj_assert",
                "schemaSuffix": "dev",
                "tablePrefix": "proj_",
                "vars": {"lookback_days": 3, "as_of_date": "2026-10-03"},
            },
            "actions": [
                {
                    "name": "orders_tbl",
                    "config": {"type": "table"},
                    "sql": "SELECT '${var(\"as_of_date\")}' AS dt, ${var(\"lookback_days\")} AS lb",
                },
                {
                    "name": "orders_ok",
                    "config": {"type": "assertion"},
                    "sql": "SELECT * FROM ${ref(\"orders_tbl\")} WHERE lb < 0",
                },
            ],
        }

        # Override sets ONLY vars -> project tablePrefix, schemaSuffix, defaultDatabase, defaultSchema preserved
        cr_vars_only = compile_project(proj, CodeCompilationConfig(vars={"lookback_days": 14}))
        tbl_act = cr_vars_only.get_action("orders_tbl")
        assert_act = cr_vars_only.get_action("orders_ok")
        self.assertEqual(cr_vars_only.config.default_database, "proj_dw")
        self.assertEqual(cr_vars_only.config.default_schema, "proj_dwd")
        self.assertEqual(cr_vars_only.config.assertion_schema, "proj_assert")
        self.assertEqual(cr_vars_only.config.schema_suffix, "dev")
        self.assertEqual(cr_vars_only.config.table_prefix, "proj_")
        self.assertEqual(dict(cr_vars_only.config.vars), {"lookback_days": 14, "as_of_date": "2026-10-03"})
        self.assertEqual(tbl_act.canonical_target.schema, "proj_dwd")
        self.assertEqual(tbl_act.canonical_target.name, "orders_tbl")
        self.assertEqual(tbl_act.target.schema, "proj_dwd_dev")
        self.assertEqual(tbl_act.target.name, "proj_orders_tbl")
        self.assertEqual(assert_act.target.schema, "proj_assert_dev")
        self.assertEqual(assert_act.target.name, "proj_orders_ok")
        self.assertIn("14 AS lb", tbl_act.expanded_sql)
        self.assertIn("'2026-10-03' AS dt", tbl_act.expanded_sql)

        # Override explicitly sets schemaSuffix='pr88' -> overrides project schemaSuffix while keeping tablePrefix
        cr_suffix = compile_project(proj, CodeCompilationConfig(schema_suffix="pr88"))
        self.assertEqual(cr_suffix.get_action("orders_tbl").target.schema, "proj_dwd_pr88")
        self.assertEqual(cr_suffix.get_action("orders_tbl").target.name, "proj_orders_tbl")

        # Override explicitly sets schema_suffix='' -> clears project suffix
        cr_clear = compile_project(proj, CodeCompilationConfig(schema_suffix=""))
        self.assertEqual(cr_clear.get_action("orders_tbl").target.schema, "proj_dwd")

    def test_12_w3_when_incremental_macro_dual_sql_and_non_incremental_error(self) -> None:
        _skip_if_no_native_schema(self)

        # Non-incremental actions using ${when(incremental(), ...)} must fail compilation
        for bad_type in ("table", "view", "assertion", "operations"):
            bad_proj = {
                "project_id": f"bad_when_{bad_type}",
                "actions": [
                    {
                        "name": "bad_act",
                        "config": {"type": bad_type},
                        "sql": "SELECT 1 AS k ${when(incremental(), \"WHERE 1=1\")}",
                    }
                ],
            }
            with self.assertRaises(MiniDataformCompileError) as ctx:
                compile_project(bad_proj)
            self.assertEqual(ctx.exception.reason_code, "INVALID_INCREMENTAL_MACRO")

        # Incremental action keeps both full_refresh_sql and incremental_sql
        cr = compile_project(self.project, CodeCompilationConfig(schema_suffix="w3"))
        inc_act = cr.get_action("fct_refunds_incremental")
        self.assertIsNotNone(inc_act.full_refresh_sql)
        self.assertIsNotNone(inc_act.incremental_sql)
        self.assertNotIn("INTERVAL", inc_act.full_refresh_sql or "")
        self.assertIn("INTERVAL '3 days'", inc_act.incremental_sql or "")
        self.assertIn("CAST('2026-10-03 00:00:00' AS TIMESTAMP)", inc_act.incremental_sql or "")

        # Execution: 1st run (table missing) -> full_refresh_sql; 2nd run -> incremental_sql; fullyRefresh -> full_refresh_sql
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            inv1 = sim.execute(cr, InvocationConfig(included_targets=("fct_refunds_incremental",)))
            rec1 = inv1.get_record("fct_refunds_incremental")
            self.assertEqual(rec1.write_strategy, "FULL_REFRESH_CREATE_OR_REPLACE")
            self.assertIn(inc_act.full_refresh_sql or "", rec1.executed_sql)
            self.assertNotIn("INTERVAL", rec1.executed_sql)

            inv2 = sim.execute(cr, InvocationConfig(included_targets=("fct_refunds_incremental",)))
            rec2 = inv2.get_record("fct_refunds_incremental")
            self.assertEqual(rec2.write_strategy, "UNIQUE_KEY_MERGE")
            self.assertIn(inc_act.incremental_sql or "", rec2.executed_sql)
            self.assertIn("INTERVAL '3 days'", rec2.executed_sql)

            inv3 = sim.execute(
                cr,
                InvocationConfig(
                    included_targets=("fct_refunds_incremental",),
                    fully_refresh_incremental_tables_enabled=True,
                ),
            )
            rec3 = inv3.get_record("fct_refunds_incremental")
            self.assertEqual(rec3.write_strategy, "FULL_REFRESH_CREATE_OR_REPLACE")
            self.assertIn(inc_act.full_refresh_sql or "", rec3.executed_sql)
            self.assertNotIn("INTERVAL", rec3.executed_sql)

    def test_13_w5a_undefined_var_compile_error_with_reason_code(self) -> None:
        proj_plain = {
            "project_id": "undef_var_plain",
            "actions": [
                {
                    "name": "a",
                    "config": {"type": "table"},
                    "sql": "SELECT ${var(\"missing_var\")} AS x",
                }
            ],
        }
        with self.assertRaises(MiniDataformCompileError) as ctx1:
            compile_project(proj_plain)
        self.assertTrue(bool(ctx1.exception.reason_code))
        self.assertEqual(ctx1.exception.reason_code, "UNDEFINED_VAR")

        proj_when = {
            "project_id": "undef_var_when",
            "actions": [
                {
                    "name": "inc",
                    "config": {"type": "incremental", "uniqueKey": ["k"]},
                    "sql": "SELECT 1 AS k ${when(incremental(), \"WHERE x = ${var('missing_inc_var')}\")}",
                }
            ],
        }
        with self.assertRaises(MiniDataformCompileError) as ctx2:
            compile_project(proj_when)
        self.assertEqual(ctx2.exception.reason_code, "UNDEFINED_VAR")

    def test_14_w5b_restore_drops_table_when_existed_before_false(self) -> None:
        _skip_if_no_native_schema(self)

        proj = {
            "project_id": "new_table_drop_restore",
            "actions": [
                {
                    "name": "brand_new_tbl",
                    "config": {"type": "table", "schema": "dwd_commerce"},
                    "sql": "SELECT 1 AS id, 'hello' AS msg",
                }
            ],
        }
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(proj, CodeCompilationConfig(schema_suffix="drop"))
            inv = sim.execute(cr)
            self.assertEqual(inv.status, "SUCCEEDED")
            self.assertEqual(len(inv.snapshots), 1)
            snap = inv.snapshots[0]
            self.assertFalse(snap.existed_before)
            self.assertIsNone(snap.snapshot_table)

            exists_before = conn.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                "WHERE table_schema = 'dwd_commerce_drop' AND table_name = 'brand_new_tbl'"
            )[0]["cnt"]
            self.assertEqual(exists_before, 1)

            restored = sim.restore_before_invocation(inv.invocation_id)
            self.assertEqual(restored, ["dwd_commerce_drop.brand_new_tbl"])

            exists_after = conn.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                "WHERE table_schema = 'dwd_commerce_drop' AND table_name = 'brand_new_tbl'"
            )[0]["cnt"]
            self.assertEqual(exists_after, 0)

    def test_15_w5c_exact_24h_expiration_boundary(self) -> None:
        _skip_if_no_native_schema(self)

        t0 = datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc)
        clock = FakeClock(t0)
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn, clock=clock)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="ttl24"))

            # 24h minus 1 second -> still valid
            clock.set_time(t0 + timedelta(hours=24) - timedelta(seconds=1))
            self.assertFalse(cr.is_expired(clock.now()))
            inv_valid = sim.execute(cr)
            self.assertEqual(inv_valid.status, "SUCCEEDED")

            # Exact 24h -> expired (>= expires_at)
            clock.set_time(t0 + timedelta(hours=24))
            self.assertTrue(cr.is_expired(clock.now()))
            with self.assertRaises(MiniDataformExpiredError) as ctx:
                sim.execute(cr)
            self.assertEqual(ctx.exception.reason_code, "COMPILATION_EXPIRED")

    def test_16_w5d_content_hash_changes_on_vars_or_sql_edit(self) -> None:
        cr_base = compile_project(self.project)

        cr_var = compile_project(
            self.project,
            CodeCompilationConfig(vars={"lookback_days": 30}),
        )
        self.assertNotEqual(cr_base.content_hash, cr_var.content_hash)

        edited_proj = copy.deepcopy(self.project)
        for act in edited_proj["actions"]:
            if act["name"] == "stg_sales_orders":
                act["sql"] = act["sql"] + " AND gross_minor > 0"
        cr_sql = compile_project(edited_proj)
        self.assertNotEqual(cr_base.content_hash, cr_sql.content_hash)

    def test_17_w5e_missing_unique_key_in_merge_mode(self) -> None:
        _skip_if_no_native_schema(self)

        proj = {
            "project_id": "missing_uk",
            "actions": [
                {
                    "name": "inc_no_uk",
                    "config": {"type": "incremental", "schema": "dwd_commerce"},
                    "sql": "SELECT 1 AS id, 100 AS amt",
                }
            ],
        }
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(proj, CodeCompilationConfig(schema_suffix="nouk"))
            # 1st run creates table via FULL_REFRESH_CREATE_OR_REPLACE
            inv1 = sim.execute(cr)
            self.assertEqual(inv1.status, "SUCCEEDED")

            # 2nd run enters MERGE path and fails with MISSING_UNIQUE_KEY
            inv2 = sim.execute(cr, InvocationConfig(incremental_write_mode="merge"))
            self.assertEqual(inv2.status, "FAILED")
            rec2 = inv2.get_record("inc_no_uk")
            self.assertEqual(rec2.status, ActionExecutionStatus.FAILED)
            self.assertEqual(rec2.error_code, "MISSING_UNIQUE_KEY")
            self.assertEqual(inv2.error_code, "MISSING_UNIQUE_KEY")
            self.assertIn("MISSING_UNIQUE_KEY", rec2.error_message or "")

    def test_18_w5f_late_arrival_scenario_lookback_3_vs_30_vs_full_refresh(self) -> None:
        _skip_if_no_native_schema(self)

        scenario = self.project["late_arrival_scenario"]
        run1, run2 = scenario["runs"]
        self.assertEqual(run1["run_at_utc"], "2026-10-02T08:00:00Z")
        self.assertEqual(run1["as_of_date"], "2026-10-02")
        self.assertEqual(run1["refund_snapshot"], "S0")
        self.assertEqual(run2["run_at_utc"], "2026-10-17T08:00:00Z")
        self.assertEqual(run2["as_of_date"], "2026-10-17")
        self.assertEqual(run2["refund_snapshot"], "S1")

        # Pure-Python oracle from benchmarks + independent window filtering (never from tested SQL)
        bm = compute_all_benchmarks()
        refunds_run1 = list(self.seed["refund_events_s0"])
        overrides = dict(run2["ingested_at_overrides"])
        refunds_run2 = []
        for rf in self.seed["refund_events_s1"]:
            item = dict(rf)
            if item["refund_id"] in overrides:
                item["ingested_at"] = overrides[item["refund_id"]]
            refunds_run2.append(item)
        self.assertEqual(refunds_run2[0]["ingested_at"], "2026-10-17T06:10:00Z")
        self.assertEqual(refunds_run2[1]["ingested_at"], "2026-10-17T07:30:00Z")

        def _pure_python_expected(lookback_days: int, full_refresh: bool) -> Tuple[int, int]:
            if full_refresh:
                captured = [r for r in refunds_run2 if r.get("refund_status") == "settled"]
            else:
                as_of_dt = datetime.strptime(run2["as_of_date"], "%Y-%m-%d").replace(
                    tzinfo=timezone.utc
                )
                cutoff = as_of_dt - timedelta(days=lookback_days)
                captured = [
                    r
                    for r in refunds_run2
                    if r.get("refund_status") == "settled"
                    and datetime.fromisoformat(r["occurred_at"].replace("Z", "+00:00")) >= cutoff
                ]
            net_minor = compute_period_metrics(
                self.seed["sales_orders"],
                captured,
                "2026-07-01",
                "2026-10-01",
            )["v2_net_minor"]
            return len(captured), int(net_minor)

        exp_lb3 = _pure_python_expected(3, False)
        exp_lb30 = _pure_python_expected(30, False)
        exp_fr = _pure_python_expected(3, True)
        self.assertEqual(exp_lb3, (0, bm["q3_v2_net_s0_minor"]))
        self.assertEqual(exp_lb30, (2, bm["q3_v2_net_s1_minor"]))
        self.assertEqual(exp_fr, (2, bm["q3_v2_net_s1_minor"]))

        t_run1 = datetime.fromisoformat(run1["run_at_utc"].replace("Z", "+00:00"))
        t_run2 = datetime.fromisoformat(run2["run_at_utc"].replace("Z", "+00:00"))

        for idx, (lookback, full_refresh, (exp_rows, exp_q3)) in enumerate(
            (
                (3, False, exp_lb3),
                (30, False, exp_lb30),
                (3, True, exp_fr),
            ),
            start=1,
        ):
            sfx = f"late{idx}"
            with build_warehouse_db(snapshot_id="S0", engine="native") as conn:
                clock = FakeClock(t_run1)
                sim = MiniDataformSimulator(conn, clock=clock)

                # Run 1 (2026-10-02, S0): target table does not exist -> full_refresh_sql
                cr1 = sim.compile(
                    self.project,
                    CodeCompilationConfig(
                        schema_suffix=sfx,
                        vars={"as_of_date": run1["as_of_date"], "lookback_days": lookback},
                    ),
                )
                inv1 = sim.execute(cr1)
                self.assertEqual(inv1.status, "SUCCEEDED")
                rec1 = inv1.get_record("fct_refunds_incremental")
                self.assertEqual(rec1.write_strategy, "FULL_REFRESH_CREATE_OR_REPLACE")
                self.assertIn(cr1.get_action("fct_refunds_incremental").full_refresh_sql or "", rec1.executed_sql)
                self.assertEqual(len(refunds_run1), 0)

                # Load S1 late refunds with scenario-rewritten ingested_at before Run 2 (2026-10-17)
                for rf in refunds_run2:
                    conn.execute(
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
                clock.set_time(t_run2)

                cr2 = sim.compile(
                    self.project,
                    CodeCompilationConfig(
                        schema_suffix=sfx,
                        vars={"as_of_date": run2["as_of_date"], "lookback_days": lookback},
                    ),
                )
                inc_act2 = cr2.get_action("fct_refunds_incremental")
                inv2 = sim.execute(
                    cr2,
                    InvocationConfig(fully_refresh_incremental_tables_enabled=full_refresh),
                )
                self.assertEqual(inv2.status, "SUCCEEDED")
                rec2 = inv2.get_record("fct_refunds_incremental")
                if full_refresh:
                    self.assertEqual(rec2.write_strategy, "FULL_REFRESH_CREATE_OR_REPLACE")
                    self.assertIn(inc_act2.full_refresh_sql or "", rec2.executed_sql)
                    self.assertNotIn("INTERVAL", rec2.executed_sql)
                else:
                    self.assertEqual(rec2.write_strategy, "UNIQUE_KEY_MERGE")
                    self.assertIn(inc_act2.incremental_sql or "", rec2.executed_sql)
                    self.assertIn(f"INTERVAL '{lookback} days'", rec2.executed_sql)

                inc_cnt = conn.execute_dicts(
                    f"SELECT COUNT(*) AS cnt FROM dwd_commerce_{sfx}.fct_refunds_incremental"
                )[0]["cnt"]
                dws_q3 = conn.execute_dicts(
                    f"SELECT SUM(net_sales_minor) AS net_minor "
                    f"FROM dws_commerce_{sfx}.dws_warehouse_daily_net_sales "
                    f"WHERE quarter = '2026Q3'"
                )[0]["net_minor"]
                self.assertEqual(inc_cnt, exp_rows)
                self.assertEqual(dws_q3, exp_q3)

    def test_19_w6_merge_duplicate_source_key_fails_before_mutating_target(self) -> None:
        _skip_if_no_native_schema(self)

        proj = {
            "project_id": "dup_merge_key",
            "actions": [
                {
                    "name": "inc_target",
                    "config": {
                        "type": "incremental",
                        "schema": "dwd_commerce",
                        "uniqueKey": ["k"],
                    },
                    "sql": "SELECT k, v FROM src_events",
                }
            ],
        }
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            conn.execute("CREATE TABLE src_events (k INTEGER, v INTEGER)")
            conn.execute("INSERT INTO src_events VALUES (1, 100), (2, 200)")

            sim = MiniDataformSimulator(conn)
            cr = sim.compile(proj, CodeCompilationConfig(schema_suffix="dup"))
            inv1 = sim.execute(cr)
            self.assertEqual(inv1.status, "SUCCEEDED")

            # Now stage emits duplicate key k=1; target must fail BEFORE DELETE/INSERT mutates it
            conn.execute("DELETE FROM src_events")
            conn.execute("INSERT INTO src_events VALUES (1, 111), (1, 222)")

            inv2 = sim.execute(cr, InvocationConfig(incremental_write_mode="merge"))
            self.assertEqual(inv2.status, "FAILED")
            rec2 = inv2.get_record("inc_target")
            self.assertEqual(rec2.status, ActionExecutionStatus.FAILED)
            self.assertEqual(rec2.error_code, "MERGE_DUPLICATE_SOURCE_KEY")
            self.assertEqual(inv2.error_code, "MERGE_DUPLICATE_SOURCE_KEY")
            self.assertIn("MERGE_DUPLICATE_SOURCE_KEY", rec2.error_message or "")

            rows_after = conn.execute_dicts(
                "SELECT k, v FROM dwd_commerce_dup.inc_target ORDER BY k"
            )
            self.assertEqual(rows_after, [{"k": 1, "v": 100}, {"k": 2, "v": 200}])

    def test_20_wi21_dry_run_pure_subgraph_without_db_runs_in_compat(self) -> None:
        cr = compile_project(self.project, CodeCompilationConfig(schema_suffix="pr88"))

        # Must never open a DB connection or execute SQL during dry_run
        with mock.patch("data_agent_labs.engine.open_db", side_effect=AssertionError("dry_run opened DB")):
            dr_closed = dry_run(
                cr,
                InvocationConfig(
                    included_targets=("fct_refunds_incremental",),
                    transitive_dependents_included=False,
                ),
            )
            dr_open = dry_run(
                cr,
                InvocationConfig(
                    included_targets=("fct_refunds_incremental",),
                    transitive_dependents_included=True,
                ),
            )
            dr_all = dry_run(cr, InvocationConfig())

        self.assertIsInstance(dr_closed, DryRunResult)
        self.assertEqual(dr_closed.executed_sql_count, 0)
        self.assertEqual(dr_closed.overwritten_table_count, 1)
        self.assertEqual(
            [t.qualified_name for t in dr_closed.overwritten_tables],
            ["dwd_commerce_pr88.fct_refunds_incremental"],
        )

        self.assertEqual(dr_open.executed_sql_count, 0)
        self.assertEqual(dr_open.overwritten_table_count, 3)
        self.assertEqual(
            [t.qualified_name for t in dr_open.overwritten_tables],
            [
                "dwd_commerce_pr88.fct_refunds_incremental",
                "dwd_commerce_pr88.fct_order_settlement",
                "dws_commerce_pr88.dws_warehouse_daily_net_sales",
            ],
        )
        self.assertIn("assert_settlement_quality", dr_open.selected_targets)
        self.assertEqual(
            [t.qualified_name for t in dr_open.assertion_targets],
            ["dwd_commerce_pr88.assert_settlement_quality"],
        )
        self.assertNotIn("stg_sales_orders", dr_open.selected_targets)

        # Full DAG includes view_targets separately without counting views in overwritten_tables
        self.assertEqual(
            [t.qualified_name for t in dr_all.view_targets],
            ["stg_commerce_pr88.stg_sales_orders"],
        )
        self.assertEqual(dr_all.overwritten_table_count, 3)

    def test_21_wi21_incremental_degeneration_warning_runs_in_compat(self) -> None:
        cr_fixture = compile_project(self.project, CodeCompilationConfig(schema_suffix="pr88"))
        self.assertEqual(cr_fixture.warnings, ())

        degen_proj = copy.deepcopy(self.project)
        for act in degen_proj["actions"]:
            if act["name"] == "fct_refunds_incremental":
                act["sql"] = (
                    "SELECT refund_id, line_id, order_id, refund_minor, refund_status, "
                    "occurred_at, ingested_at FROM sales_refunds WHERE refund_status = 'settled'"
                )
        cr_degen = compile_project(degen_proj, CodeCompilationConfig(schema_suffix="pr88"))
        self.assertEqual(len(cr_degen.warnings), 1)
        self.assertEqual(cr_degen.warnings[0].action_name, "fct_refunds_incremental")
        self.assertEqual(cr_degen.warnings[0].reason_code, "INCREMENTAL_DEGENERATED_TO_FULL")

    def test_22_wi21_declaration_compile_and_dry_run_runs_in_compat(self) -> None:
        # Shared fixture must NOT contain declaration actions
        self.assertFalse(
            any(a.get("config", {}).get("type") == "declaration" for a in self.project["actions"])
        )

        proj_with_decl = copy.deepcopy(self.project)
        proj_with_decl["actions"] = [
            {
                "name": "sales_orders",
                "config": {"type": "declaration", "schema": "main", "name": "sales_orders"},
            },
            {
                "name": "sales_refunds",
                "config": {"type": "declaration", "schema": "main", "name": "sales_refunds"},
            },
        ] + proj_with_decl["actions"]

        cr = compile_project(
            proj_with_decl,
            CodeCompilationConfig(schema_suffix="pr88", table_prefix="sbx_"),
        )
        decl = cr.get_action("sales_orders")
        self.assertEqual(decl.action_type, ActionType.DECLARATION)
        # External read-only sources are NOT sandbox-suffixed or table-prefixed
        self.assertEqual(decl.target.schema, "main")
        self.assertEqual(decl.target.name, "sales_orders")

        dr = dry_run(cr, InvocationConfig())
        self.assertIn("sales_orders", dr.selected_targets)
        self.assertIn("sales_refunds", dr.selected_targets)
        self.assertEqual(
            [t.qualified_name for t in dr.declaration_targets],
            ["main.sales_orders", "main.sales_refunds"],
        )
        self.assertEqual(dr.overwritten_table_count, 3)

    def test_23_wi21_declaration_execution_is_noop_native(self) -> None:
        _skip_if_no_native_schema(self)

        proj = {
            "project_id": "decl_exec_noop",
            "actions": [
                {
                    "name": "sales_orders",
                    "config": {"type": "declaration", "schema": "main", "name": "sales_orders"},
                },
                {
                    "name": "orders_copy",
                    "config": {"type": "table", "schema": "dwd_commerce"},
                    "sql": "SELECT line_id FROM ${ref(\"sales_orders\")}",
                },
            ],
        }
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(proj, CodeCompilationConfig(schema_suffix="decl"))
            inv = sim.execute(cr)
            self.assertEqual(inv.status, "SUCCEEDED")
            decl_rec = inv.get_record("sales_orders")
            self.assertEqual(decl_rec.write_strategy, "DECLARATION_NOOP")
            self.assertEqual(decl_rec.rows_affected, 0)
            self.assertEqual(decl_rec.executed_sql, "")
            self.assertIsNone(decl_rec.snapshot_id)
            self.assertEqual(len(inv.snapshots), 1)
            self.assertEqual(inv.snapshots[0].action_name, "orders_copy")

    def test_24_wi22_wap_publish_pointer_atomic_and_rollback(self) -> None:
        with open_db(":memory:", engine="compat") as compat_conn:
            with self.assertRaises(Exception):
                WapPublishManager(compat_conn)

        _skip_if_no_native_schema(self)

        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            wap = WapPublishManager(conn)
            conn.execute(
                f"CREATE OR REPLACE TABLE {WAP_DEFAULT_CANDIDATE_TABLE} AS SELECT 23000 AS net_sales_minor, 'ORD-1' AS order_id"
            )
            r1 = wap.publish_candidate(assertion_passed=True)
            self.assertTrue(r1.published)
            self.assertEqual(r1.generation, 1)
            self.assertIsNone(r1.previous_relation_name)
            self.assertEqual(
                conn.execute_dicts(f"SELECT net_sales_minor FROM {WAP_DEFAULT_PUBLIC_VIEW}")[0]["net_sales_minor"],
                23000,
            )

            # Dirty staging + failed assertion -> no transaction, generation stays 1, public view stays 23000
            conn.execute(
                f"CREATE OR REPLACE TABLE {WAP_DEFAULT_CANDIDATE_TABLE} AS SELECT 31000 AS net_sales_minor, NULL::VARCHAR AS order_id"
            )
            r_abort = wap.publish_candidate(assertion_passed=False)
            self.assertFalse(r_abort.published)
            self.assertEqual(r_abort.generation, 1)
            self.assertEqual(
                conn.execute_dicts(f"SELECT net_sales_minor FROM {WAP_DEFAULT_PUBLIC_VIEW}")[0]["net_sales_minor"],
                23000,
            )
            # Candidate stays in place for inspection
            self.assertEqual(
                conn.execute_dicts(f"SELECT net_sales_minor FROM {WAP_DEFAULT_CANDIDATE_TABLE}")[0]["net_sales_minor"],
                31000,
            )

            # Clean generation 2 (e.g. 25000) -> generation=2, rollback returns to 23000 with generation=3
            conn.execute(
                f"CREATE OR REPLACE TABLE {WAP_DEFAULT_CANDIDATE_TABLE} AS SELECT 25000 AS net_sales_minor, 'ORD-2' AS order_id"
            )
            r2 = wap.publish_candidate(assertion_passed=True)
            self.assertEqual(r2.generation, 2)
            self.assertEqual(r2.previous_relation_name, r1.relation_name)
            self.assertEqual(
                conn.execute_dicts(f"SELECT net_sales_minor FROM {WAP_DEFAULT_PUBLIC_VIEW}")[0]["net_sales_minor"],
                25000,
            )

            rb = wap.rollback_pointer()
            self.assertEqual(rb.generation, 3)
            self.assertEqual(rb.relation_name, r1.relation_name)
            self.assertEqual(
                conn.execute_dicts(f"SELECT net_sales_minor FROM {WAP_DEFAULT_PUBLIC_VIEW}")[0]["net_sales_minor"],
                23000,
            )
            ptr_rows = conn.execute_dicts(f"SELECT * FROM {WAP_POINTER_TABLE}")
            self.assertEqual(ptr_rows[0]["generation"], 3)
            self.assertEqual(ptr_rows[0]["relation_name"], r1.relation_name)

    def test_25_wi22_view_snapshot_restore_operations_snapshot_and_drop_snapshots(self) -> None:
        _skip_if_no_native_schema(self)

        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)

            # 1. Non-existent view created (existed_before=False) -> restore drops view
            proj_v_new = {
                "project_id": "view_new",
                "actions": [
                    {
                        "name": "v_demo",
                        "config": {"type": "view", "schema": "stg_commerce"},
                        "sql": "SELECT line_id, product_id FROM sales_orders WHERE status = 'paid'",
                    }
                ],
            }
            cr_new = sim.compile(proj_v_new, CodeCompilationConfig(schema_suffix="vs"))
            inv_new = sim.execute(cr_new)
            snap_new = inv_new.snapshots[0]
            self.assertFalse(snap_new.existed_before)
            self.assertIsNone(snap_new.view_definition)
            sim.restore_snapshot(snap_new.snapshot_id)
            cnt_after_drop = conn.execute_dicts(
                "SELECT COUNT(*) AS cnt FROM information_schema.tables "
                "WHERE table_schema = 'stg_commerce_vs' AND table_name = 'v_demo'"
            )[0]["cnt"]
            self.assertEqual(cnt_after_drop, 0)

            # 2. Existing view replaced -> snapshot captures view_definition, restore restores original rows
            sim.execute(cr_new)
            orig_rows = conn.execute_dicts("SELECT line_id FROM stg_commerce_vs.v_demo ORDER BY line_id")

            proj_v_mod = {
                "project_id": "view_mod",
                "actions": [
                    {
                        "name": "v_demo",
                        "config": {"type": "view", "schema": "stg_commerce"},
                        "sql": "SELECT line_id, product_id FROM sales_orders WHERE status = 'paid' AND product_id = 'A'",
                    }
                ],
            }
            cr_mod = sim.compile(proj_v_mod, CodeCompilationConfig(schema_suffix="vs"))
            inv_mod = sim.execute(cr_mod)
            snap_mod = inv_mod.snapshots[0]
            self.assertTrue(snap_mod.existed_before)
            self.assertIsNotNone(snap_mod.view_definition)
            self.assertNotEqual(
                conn.execute_dicts("SELECT line_id FROM stg_commerce_vs.v_demo ORDER BY line_id"),
                orig_rows,
            )
            sim.restore_snapshot(snap_mod.snapshot_id)
            self.assertEqual(
                conn.execute_dicts("SELECT line_id FROM stg_commerce_vs.v_demo ORDER BY line_id"),
                orig_rows,
            )

            # 3. Operations target snapshot + drop_snapshots cleans snapshot copy without altering target table
            conn.execute("CREATE SCHEMA IF NOT EXISTS dwd_commerce_vs")
            conn.execute("CREATE TABLE dwd_commerce_vs.ops_tbl (id INT, val VARCHAR)")
            conn.execute("INSERT INTO dwd_commerce_vs.ops_tbl VALUES (1, 'a'), (2, 'b')")
            ops_proj = {
                "project_id": "ops_snap",
                "actions": [
                    {
                        "name": "ops_del",
                        "config": {"type": "operations", "schema": "dwd_commerce", "name": "ops_tbl"},
                        "sql": "DELETE FROM ${self()} WHERE id = 2",
                    }
                ],
            }
            cr_ops = sim.compile(ops_proj, CodeCompilationConfig(schema_suffix="vs"))
            inv_ops = sim.execute(cr_ops)
            self.assertEqual(conn.execute_dicts("SELECT COUNT(*) AS c FROM dwd_commerce_vs.ops_tbl")[0]["c"], 1)
            snap_ops = inv_ops.snapshots[0]
            sim.restore_snapshot(snap_ops.snapshot_id)
            self.assertEqual(conn.execute_dicts("SELECT COUNT(*) AS c FROM dwd_commerce_vs.ops_tbl")[0]["c"], 2)

            dropped = sim.drop_snapshots(inv_ops.invocation_id)
            self.assertEqual(len(dropped), 1)
            self.assertEqual(sim.list_snapshots(inv_ops.invocation_id), ())
            snap_exists = conn.execute_dicts(
                "SELECT COUNT(*) AS c FROM information_schema.tables "
                "WHERE table_schema = '_mini_dataform_snapshots' AND table_name = ?",
                (snap_ops.snapshot_table.split(".", 1)[1],),
            )[0]["c"]
            self.assertEqual(snap_exists, 0)
            # Restored target table remains intact after drop_snapshots
            self.assertEqual(conn.execute_dicts("SELECT COUNT(*) AS c FROM dwd_commerce_vs.ops_tbl")[0]["c"], 2)

    def test_26_wi22_merge_failpoint_after_delete_rolls_back(self) -> None:
        _skip_if_no_native_schema(self)

        proj = {
            "project_id": "merge_fp",
            "actions": [
                {
                    "name": "inc_fp",
                    "config": {"type": "incremental", "schema": "dwd_commerce", "uniqueKey": ["k"]},
                    "sql": "SELECT k, v FROM src_fp",
                }
            ],
        }
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            conn.execute("CREATE TABLE src_fp (k INT, v INT)")
            conn.execute("INSERT INTO src_fp VALUES (1, 100), (2, 200)")
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(proj, CodeCompilationConfig(schema_suffix="fp"))
            inv1 = sim.execute(cr)
            self.assertEqual(inv1.status, "SUCCEEDED")

            conn.execute("DELETE FROM src_fp")
            conn.execute("INSERT INTO src_fp VALUES (1, 999)")
            inv2 = sim.execute(cr, merge_failpoint="after_delete")
            self.assertEqual(inv2.status, "FAILED")
            rec2 = inv2.get_record("inc_fp")
            self.assertEqual(rec2.status, ActionExecutionStatus.FAILED)
            self.assertEqual(rec2.error_code, "MERGE_FAILPOINT")
            self.assertEqual(inv2.error_code, "MERGE_FAILPOINT")

            rows_after = conn.execute_dicts("SELECT k, v FROM dwd_commerce_fp.inc_fp ORDER BY k")
            self.assertEqual(rows_after, [{"k": 1, "v": 100}, {"k": 2, "v": 200}])

    def test_27_wi22_multicolumn_unique_key_merge_and_duplicate_key(self) -> None:
        _skip_if_no_native_schema(self)

        proj = {
            "project_id": "multi_uk",
            "actions": [
                {
                    "name": "inc_multi",
                    "config": {"type": "incremental", "schema": "dwd_commerce", "uniqueKey": ["k1", "k2"]},
                    "sql": "SELECT k1, k2, v FROM src_multi",
                }
            ],
        }
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            conn.execute("CREATE TABLE src_multi (k1 INT, k2 VARCHAR, v INT)")
            conn.execute("INSERT INTO src_multi VALUES (1, 'a', 10), (1, 'b', 20)")
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(proj, CodeCompilationConfig(schema_suffix="muk"))
            inv1 = sim.execute(cr)
            self.assertEqual(inv1.status, "SUCCEEDED")

            conn.execute("DELETE FROM src_multi")
            conn.execute("INSERT INTO src_multi VALUES (1, 'a', 11), (1, 'c', 30)")
            inv2 = sim.execute(cr)
            self.assertEqual(inv2.status, "SUCCEEDED")
            rows2 = conn.execute_dicts("SELECT k1, k2, v FROM dwd_commerce_muk.inc_multi ORDER BY k1, k2")
            self.assertEqual(
                rows2,
                [
                    {"k1": 1, "k2": "a", "v": 11},
                    {"k1": 1, "k2": "b", "v": 20},
                    {"k1": 1, "k2": "c", "v": 30},
                ],
            )

            # Duplicate composite (k1, k2) in source -> MERGE_DUPLICATE_SOURCE_KEY, target rows unchanged
            conn.execute("DELETE FROM src_multi")
            conn.execute("INSERT INTO src_multi VALUES (1, 'a', 77), (1, 'a', 88)")
            inv3 = sim.execute(cr)
            self.assertEqual(inv3.status, "FAILED")
            self.assertEqual(inv3.error_code, "MERGE_DUPLICATE_SOURCE_KEY")
            rows3 = conn.execute_dicts("SELECT k1, k2, v FROM dwd_commerce_muk.inc_multi ORDER BY k1, k2")
            self.assertEqual(rows3, rows2)

    def test_28_wi22_simultaneous_fail_at_step_and_cancel_at_step(self) -> None:
        _skip_if_no_native_schema(self)

        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            sim = MiniDataformSimulator(conn)

            # Case 1: fail_at_step=3 and cancel_at_step=3 -> cancel wins, step 3 is CANCELLED
            cr1 = sim.compile(self.project, CodeCompilationConfig(schema_suffix="fc1"))
            inv1 = sim.execute(cr1, fail_at_step=3, cancel_at_step=3)
            self.assertEqual(inv1.status, "CANCELLED")
            self.assertEqual(inv1.get_record("stg_sales_orders").status, ActionExecutionStatus.SUCCEEDED)
            self.assertEqual(inv1.get_record("fct_refunds_incremental").status, ActionExecutionStatus.SUCCEEDED)
            self.assertEqual(inv1.get_record("fct_order_settlement").status, ActionExecutionStatus.CANCELLED)
            self.assertNotIn("Injected failure", inv1.get_record("fct_order_settlement").error_message or "")
            self.assertEqual(
                conn.execute_dicts("SELECT COUNT(*) AS c FROM dwd_commerce_fc1.fct_refunds_incremental")[0]["c"],
                2,
            )

            # Case 2: fail_at_step=3 and cancel_at_step=4 -> step 3 FAILED, step 4+ CANCELLED, status CANCELLED
            cr2 = sim.compile(self.project, CodeCompilationConfig(schema_suffix="fc2"))
            inv2 = sim.execute(cr2, fail_at_step=3, cancel_at_step=4)
            self.assertEqual(inv2.status, "CANCELLED")
            self.assertEqual(inv2.get_record("fct_order_settlement").status, ActionExecutionStatus.FAILED)
            self.assertEqual(inv2.get_record("assert_settlement_quality").status, ActionExecutionStatus.CANCELLED)
            self.assertEqual(inv2.get_record("dws_warehouse_daily_net_sales").status, ActionExecutionStatus.CANCELLED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
