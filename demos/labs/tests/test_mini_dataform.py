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

import dataclasses
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

_LABS_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src"), str(_LABS_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    compute_period_metrics,
    load_mini_dataform_json,
    load_seed_json,
)
from data_agent_labs.engine import build_warehouse_db, detect_engine, open_db  # noqa: E402
from data_agent_labs.registry import list_labs  # noqa: E402
from data_agent_labs.mini_dataform import (  # noqa: E402
    ActionExecutionStatus,
    CodeCompilationConfig,
    CompilationResult,
    FakeClock,
    InvocationConfig,
    MiniDataformCyclicDependencyError,
    MiniDataformExpiredError,
    MiniDataformSimulator,
    MiniDataformUnresolvedRefError,
    MiniDataformUnsupportedEngineError,
    compile_project,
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

            # Within 24h window -> succeeds
            clock.advance(hours=23, minutes=59)
            self.assertFalse(cr.is_expired(clock.now()))
            inv_ok = sim.execute(cr)
            self.assertEqual(inv_ok.status, "SUCCEEDED")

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

        # Row 1: Parallel (dependOnDependencyAssertions=False via InvocationConfig override)
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            _load_clean_plus_dirty_into_db(conn, self.seed, dirty_rows)
            sim = MiniDataformSimulator(conn)
            cr = sim.compile(self.project, CodeCompilationConfig(schema_suffix="par"))
            inv_par = sim.execute(
                cr,
                InvocationConfig(depend_on_dependency_assertions=False),
            )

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
            inv_gate = sim.execute(cr, InvocationConfig())  # None -> obeys action config (true)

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

        # Verify InvocationConfig(depend_on_dependency_assertions=True) overrides action-level False
        no_flag_proj = load_mini_dataform_json()
        no_flag_proj["actions"][-1]["config"]["dependOnDependencyAssertions"] = False
        with build_warehouse_db(snapshot_id="S1", engine="native") as conn:
            _load_clean_plus_dirty_into_db(conn, self.seed, dirty_rows)
            sim = MiniDataformSimulator(conn)
            cr_nf = sim.compile(no_flag_proj, CodeCompilationConfig(schema_suffix="ov"))
            inv_ov = sim.execute(cr_nf, InvocationConfig(depend_on_dependency_assertions=True))
            self.assertEqual(
                inv_ov.get_record("dws_warehouse_daily_net_sales").status,
                ActionExecutionStatus.SKIPPED,
            )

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

            # Second run after dirty rows injection (assertions bypassed) pollutes downstream tables
            _load_clean_plus_dirty_into_db(conn, self.seed, dirty_rows)
            inv_bad = sim.execute(cr, InvocationConfig(depend_on_dependency_assertions=False))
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
        self.assertIn("dependOnDependencyAssertions", full_text)
        self.assertIn("InvocationConfig", full_text)

        # Shared module must NOT be registered as an experiment or included in run_all
        all_ids = {spec.lab_id for spec in list_labs(include_example=True)}
        official_ids = {spec.lab_id for spec in list_labs(include_example=False)}
        self.assertEqual(len(official_ids), 7)
        for spec_id in all_ids:
            self.assertNotIn("DATAFORM", spec_id.upper())
            self.assertNotIn("MINI", spec_id.upper())

    def test_10_compat_connection_rejected_without_faking_schemas(self) -> None:
        with open_db(":memory:", engine="compat") as compat_conn:
            with self.assertRaises(MiniDataformUnsupportedEngineError):
                MiniDataformSimulator(compat_conn)


if __name__ == "__main__":
    unittest.main(verbosity=2)
