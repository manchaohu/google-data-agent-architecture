#!/usr/bin/env python3
"""LAB-03: 指标口径、Verified Queries 与缓存隔离 (Metric Semantics, Verified Queries & Cache Isolation).

Aligned with《Google Data Agent 架构解析》Ch03 (3.4.2), Ch05 (5.1-5.6, Table 5-4, Table 5-5, Fig 5-1).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.authz import ROLE_POLICIES  # noqa: E402
from data_agent_labs.benchmarks import (  # noqa: E402
    canonical_sha256,
    compute_all_benchmarks,
    compute_period_metrics,
    load_catalog_json,
    load_release_manifest,
    load_seed_json,
)
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskContract,
    mark_simulated,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.stubs.metric_router import (  # noqa: E402
    NaiveFanoutQueryStub,
    NaiveTemplateRouterStub,
)
from data_agent_labs.verified_queries import (  # noqa: E402
    IsolatedQueryCache,
    VerifiedQueryGateway,
    aggregate_qoq_rows,
    install_active_metric_view,
    prepare_engine_params,
)

LOGICAL_VIEW_SQL = (
    "SELECT SUM(amount_minor) AS value_minor, COUNT(*) AS matched_row_count "
    "FROM v_active_sales_metric WHERE sale_date >= ? AND sale_date < ?"
)


class Lab03MetricsVerifiedQueries(BaseLab):
    lab_id = "LAB-03"
    title = "指标口径、Verified Queries 与缓存隔离 (Metric Semantics, Verified Queries & Cache Isolation)"
    folder_name = "lab03_metrics_verified_queries"
    book_chapters = ("Ch03 (3.4.2)", "Ch05 (5.1-5.6, 表 5-4/5-5, 图 5-1)")
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--start-date",
            default="2026-07-01",
            help="Inclusive lower bound [start_date, end_date) from TaskContract (default: 2026-07-01)",
        )
        parser.add_argument(
            "--end-date",
            default="2026-10-01",
            help="Exclusive upper bound [start_date, end_date) from TaskContract (default: 2026-10-01; try 2026-09-30)",
        )
        parser.add_argument(
            "--principal",
            choices=["role:finance_analyst", "role:east_regional_manager"],
            default="role:finance_analyst",
            help="Principal scope for 5-tuple cache & scoped execution (default: role:finance_analyst)",
        )
        parser.add_argument(
            "--catalog-file",
            default=None,
            help="Optional path to an external/modified catalog_context_releases JSON for manifest verification",
        )
        parser.add_argument(
            "--tamper-char",
            action="store_true",
            help="Simulate a 1-character SQL template modification against release_manifest.json",
        )

    def _get_warehouse(self, ctx: LabContext, snapshot_id: str = "S1"):
        key = f"_lab03_conn_{snapshot_id}"
        if not hasattr(ctx, key):
            db_path = str(ctx.temp_dir / f"warehouse_{snapshot_id.lower()}.db")
            conn = build_warehouse_db(
                db_path, snapshot_id=snapshot_id, engine=ctx.capabilities.engine_mode
            )
            ctx.register_closeable(conn)
            setattr(ctx, key, conn)
        return getattr(ctx, key)

    @staticmethod
    def _load_catalog(ctx: LabContext) -> Dict[str, Any]:
        if ctx.args.catalog_file:
            with Path(ctx.args.catalog_file).open("r", encoding="utf-8") as f:
                return json.load(f)
        return load_catalog_json()

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        conn = self._get_warehouse(ctx, "S1")
        bm = compute_all_benchmarks()

        # 1. Ch03 3.4.2 Minimal 1:N direct LEFT JOIN (20000 vs 10000)
        ch03_stub = NaiveFanoutQueryStub.generate_ch03_naive_sql()
        ch03_naive_val = int(conn.execute_dicts(ch03_stub["decision"]["sql"])[0]["value_minor"])

        # 2. Q3 S1 full dataset direct 1:N LEFT JOIN (35000 vs 23000)
        q3_stub = NaiveFanoutQueryStub.generate_q3_naive_join_sql("2026-07-01", "2026-10-01")
        q3_params = prepare_engine_params(
            q3_stub["decision"]["param_specs"], conn.capabilities.engine_mode
        )
        q3_naive_val = int(
            conn.execute_dicts(q3_stub["decision"]["sql"], q3_params)[0]["value_minor"]
        )

        # 3. 2-Tuple cache poisoning across v1 -> v2 view upgrade (Hash(sql, params) hits stale 25000)
        cache = IsolatedQueryCache()
        view_params = [("start_date", "DATE", "2026-07-01"), ("end_date", "DATE", "2026-10-01")]
        install_active_metric_view(conn, "v1")
        v1_warm = cache.query_naive_2tuple(
            conn, LOGICAL_VIEW_SQL, view_params, principal_scope="role:finance_analyst"
        )
        install_active_metric_view(conn, "v2")
        v2_poisoned = cache.query_naive_2tuple(
            conn, LOGICAL_VIEW_SQL, view_params, principal_scope="role:finance_analyst"
        )

        # 4. Naive router misapplying vq_net_sales_total_v2 to T04 / T05 / T08
        router_t04_stub = NaiveTemplateRouterStub.select_template_naively("T04_product_B")
        router_t05_stub = NaiveTemplateRouterStub.select_template_naively("T05_gross_sales")

        self.check("baseline_ch03_naive_20000", ch03_naive_val, bm["ch03_minimal"]["naive_minor"])
        self.check("baseline_q3_naive_join_35000", q3_naive_val, bm["q3_naive_join_s1_minor"])
        self.check(
            "baseline_cache_2tuple_v1_warm_25000",
            v1_warm["value_minor"],
            bm["q3_v1_discounted_minor"],
        )
        self.check("baseline_cache_2tuple_v2_poison_hit", v2_poisoned["cache_hit"], True)
        self.check(
            "baseline_cache_2tuple_v2_poison_25000",
            v2_poisoned["value_minor"],
            bm["q3_v1_discounted_minor"],
        )

        return {
            "ch03_minimal_naive_stub": ch03_stub,
            "ch03_minimal_naive_minor": ch03_naive_val,
            "q3_direct_join_stub": q3_stub,
            "q3_direct_join_minor": q3_naive_val,
            "naive_2tuple_cache": {
                "v1_warm": v1_warm,
                "v2_after_upgrade_hit": v2_poisoned,
            },
            "naive_router_stubs": {
                "t04": router_t04_stub,
                "t05": router_t05_stub,
            },
            "summary": (
                f"直接 1:N JOIN 虚增至 {ch03_naive_val}/{q3_naive_val} 分；"
                f"2 元组缓存 v2 误命中 v1 旧值 {v2_poisoned['value_minor']} 分"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        conn_s1 = self._get_warehouse(ctx, "S1")
        conn_s0 = self._get_warehouse(ctx, "S0")
        bm = compute_all_benchmarks()
        seed = load_seed_json()
        catalog = self._load_catalog(ctx)
        manifest = load_release_manifest()
        gateway = VerifiedQueryGateway(catalog, manifest)

        # 1. Ch03 3.4.2 CTE pre-aggregation (10000)
        ch03_preagg_sql = (
            "WITH refund_by_line AS ("
            "  SELECT line_id, SUM(refund_minor) AS refund_minor "
            "  FROM ch03_refund_events GROUP BY line_id"
            ") "
            "SELECT SUM(o.sales_amount_minor - COALESCE(r.refund_minor, 0)) AS value_minor "
            "FROM ch03_sales_lines AS o "
            "LEFT JOIN refund_by_line AS r ON o.line_id = r.line_id"
        )
        ch03_preagg_val = int(conn_s1.execute_dicts(ch03_preagg_sql)[0]["value_minor"])

        # 2. Full Q3 net sales v2 via VerifiedQueryGateway (23000, matched_row_count=3)
        contract_v2 = TaskContract(
            task_id="T_LAB03_Q3_V2",
            question="计算 2026 年 Q3 净销售额（v2 扣除有效退款口径）",
            metric_id="net_sales_v2",
            definition_version="v2",
            semantic_release_id="finance-ctx-20261108-r2",
            start_date="2026-07-01",
            end_date="2026-10-01",
            principal="role:finance_analyst",
        )
        v2_gate = gateway.validate_and_compile(contract_v2, "vq_net_sales_total_v2")
        v2_exec = (
            gateway.execute_compiled(conn_s1, v2_gate)
            if "compiled_sql" in v2_gate
            else v2_gate
        )

        # 3. QoQ product comparison with contract-provided bounds (no hardcoded dates)
        qoq_gate = gateway.validate_and_compile(
            contract_v2,
            "vq_net_sales_qoq_v2",
            contract_params={
                "base_start": "2026-04-01",
                "split_date": "2026-07-01",
                "curr_end": contract_v2.end_date,
            },
        )
        qoq_exec = (
            gateway.execute_compiled(conn_s1, qoq_gate)
            if "compiled_sql" in qoq_gate
            else qoq_gate
        )
        qoq_summary = aggregate_qoq_rows(qoq_exec.get("rows", []))

        # 4. 5-tuple cache isolation across v1->v2 upgrade, principal scope, and snapshot S0->S1
        iso_cache = IsolatedQueryCache()
        q3_params = [("start_date", "DATE", "2026-07-01"), ("end_date", "DATE", "2026-10-01")]
        install_active_metric_view(conn_s1, "v1")
        cache_v1 = iso_cache.query_isolated_5tuple(
            conn_s1,
            LOGICAL_VIEW_SQL,
            q3_params,
            release_id="ops-ctx-20260901-r1",
            snapshot_watermark="S1",
            principal_scope="role:finance_analyst",
        )
        install_active_metric_view(conn_s1, "v2")
        cache_v2 = iso_cache.query_isolated_5tuple(
            conn_s1,
            LOGICAL_VIEW_SQL,
            q3_params,
            release_id="finance-ctx-20261108-r2",
            snapshot_watermark="S1",
            principal_scope="role:finance_analyst",
        )
        cache_east = iso_cache.query_isolated_5tuple(
            conn_s1,
            LOGICAL_VIEW_SQL,
            q3_params,
            release_id="finance-ctx-20261108-r2",
            snapshot_watermark="S1",
            principal_scope="role:east_regional_manager",
        )
        install_active_metric_view(conn_s0, "v2")
        cache_s0 = iso_cache.query_isolated_5tuple(
            conn_s0,
            LOGICAL_VIEW_SQL,
            q3_params,
            release_id="finance-ctx-20261108-r2",
            snapshot_watermark="S0",
            principal_scope="role:finance_analyst",
        )

        # 5. Table 5-4 Applicability & Parameter-Bound Adaptation (T04 / T05 / T08 / T06)
        # T04: single product B -> reject direct total reuse, adapt with parameterized `?` filter
        t04_gate = gateway.validate_and_compile(
            contract_v2,
            "vq_net_sales_total_v2",
            requested_dimension_filter={"product_id": "B"},
        )
        t04_exec = (
            gateway.execute_compiled(conn_s1, t04_gate)
            if "compiled_sql" in t04_gate
            else t04_gate
        )

        # T05: gross sales -> reject net template, route to gross_sales_v0 (26000)
        t05_reject_net = gateway.validate_and_compile(
            contract_v2, "vq_net_sales_total_v2", requested_intent="T05"
        )
        contract_gross = TaskContract(
            task_id="T_LAB03_T05_GROSS",
            question="查询 Q3 已成交明细含税毛额（T05）",
            metric_id="gross_sales_v0",
            definition_version="v0",
            semantic_release_id="gross-ctx-20260801-v0",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        t05_gate = gateway.validate_and_compile(
            contract_gross, "vq_gross_sales_total_v0", requested_intent="T05"
        )
        t05_exec = (
            gateway.execute_compiled(conn_s1, t05_gate)
            if "compiled_sql" in t05_gate
            else t05_gate
        )

        # T08: discounted sales before refunds -> reject net template, route to discounted_sales_v1 (25000)
        t08_reject_net = gateway.validate_and_compile(
            contract_v2, "vq_net_sales_total_v2", requested_intent="T08"
        )
        contract_disc = TaskContract(
            task_id="T_LAB03_T08_DISCOUNTED",
            question="查询 Q3 折后未扣退款销售额（T08）",
            metric_id="discounted_sales_v1",
            definition_version="v1",
            semantic_release_id="ops-ctx-20260901-r1",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        t08_gate = gateway.validate_and_compile(
            contract_disc, "vq_discounted_sales_total_v1", requested_intent="T08"
        )
        t08_exec = (
            gateway.execute_compiled(conn_s1, t08_gate)
            if "compiled_sql" in t08_gate
            else t08_gate
        )

        # T06: row count / order count -> reject all monetary templates, execute COUNT(*)
        t06_reject = gateway.validate_and_compile(
            contract_v2, "vq_net_sales_total_v2", requested_intent="T06"
        )
        t06_count_sql = (
            "SELECT COUNT(*) AS matched_row_count FROM sales_orders AS s "
            "WHERE s.sale_date >= ? AND s.sale_date < ? AND s.status = 'paid'"
        )
        t06_params = prepare_engine_params(q3_params, conn_s1.capabilities.engine_mode)
        t06_row_count = int(
            conn_s1.execute_dicts(t06_count_sql, t06_params)[0]["matched_row_count"]
        )

        # 6. Interactive CLI run (driven by --start-date, --end-date, --principal, --tamper-char)
        cli_contract = TaskContract(
            task_id="T_LAB03_CLI",
            question="CLI 交互查询净销售额",
            metric_id="net_sales_v2",
            definition_version="v2",
            semantic_release_id="finance-ctx-20261108-r2",
            start_date=ctx.args.start_date,
            end_date=ctx.args.end_date,
            principal=ctx.args.principal,
        )
        tamper_override = None
        if ctx.args.tamper_char:
            orig_sql = catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"]
            tamper_override = orig_sql.replace("ORDER", "order") if "ORDER" in orig_sql else orig_sql + " "

        cli_gate = gateway.validate_and_compile(
            cli_contract,
            "vq_net_sales_total_v2",
            tampered_sql_override=tamper_override,
        )
        cli_region = ROLE_POLICIES[ctx.args.principal]["rls_region"]
        expected_cli = compute_period_metrics(
            seed["sales_orders"],
            seed["refund_events_s1"],
            ctx.args.start_date,
            ctx.args.end_date,
            region=cli_region,
        )
        if ctx.args.tamper_char:
            cli_exec = cli_gate
            cli_naive_cache_res = None
            cli_iso_cache_res = None
            self.check(
                "cli_tamper_char_blocked",
                cli_exec["decision"],
                "STOP_HASH_MISMATCH_HALF_UPDATED",
            )
            self.check("cli_tamper_zero_db_exec", cli_exec["executed_sql"], False)
        else:
            cli_exec = (
                gateway.execute_compiled(conn_s1, cli_gate)
                if "compiled_sql" in cli_gate
                else cli_gate
            )
            # Compare naive 2-tuple vs 5-tuple cache when switching --principal
            cli_cache = IsolatedQueryCache()
            cli_params = [
                ("start_date", "DATE", ctx.args.start_date),
                ("end_date", "DATE", ctx.args.end_date),
            ]
            # Warm both caches as finance_analyst first
            cli_cache.query_naive_2tuple(
                conn_s1, LOGICAL_VIEW_SQL, cli_params, principal_scope="role:finance_analyst"
            )
            cli_cache.query_isolated_5tuple(
                conn_s1,
                LOGICAL_VIEW_SQL,
                cli_params,
                release_id="finance-ctx-20261108-r2",
                snapshot_watermark="S1",
                principal_scope="role:finance_analyst",
            )
            cli_naive_cache_res = cli_cache.query_naive_2tuple(
                conn_s1, LOGICAL_VIEW_SQL, cli_params, principal_scope=ctx.args.principal
            )
            cli_iso_cache_res = cli_cache.query_isolated_5tuple(
                conn_s1,
                LOGICAL_VIEW_SQL,
                cli_params,
                release_id="finance-ctx-20261108-r2",
                snapshot_watermark="S1",
                principal_scope=ctx.args.principal,
            )
            self.check("cli_interactive_value_matches_oracle", cli_exec.get("value_minor"), expected_cli["v2_net_minor"])
            self.check(
                "cli_interactive_count_matches_oracle",
                cli_exec.get("matched_row_count"),
                expected_cli["matched_row_count"],
            )
            self.check(
                "cli_isolated_cache_matches_oracle",
                cli_iso_cache_res["value_minor"],
                expected_cli["v2_net_minor"],
            )

        # Core assertions against LAB_PLAN Section 12.4
        self.check("mechanism_ch03_preagg_10000", ch03_preagg_val, bm["ch03_minimal"]["correct_minor"])
        self.check("mechanism_v2_total_decision", v2_exec.get("decision"), "REUSE_VERIFIED_TEMPLATE")
        self.check("mechanism_v2_total_23000", v2_exec.get("value_minor"), bm["q3_v2_net_s1_minor"])
        self.check("mechanism_v2_matched_rows_3", v2_exec.get("matched_row_count"), bm["q3_matched_row_count"])
        self.check("mechanism_qoq_q2_27000", qoq_summary["q2_net_minor"], bm["q2_v2_net_s1_minor"])
        self.check("mechanism_qoq_q3_23000", qoq_summary["q3_net_minor"], bm["q3_v2_net_s1_minor"])
        self.check("mechanism_qoq_delta_neg_4000", qoq_summary["delta_minor"], bm["qoq_s1"]["delta_minor"])
        self.check("mechanism_qoq_pct_neg_14_81", qoq_summary["qoq_pct"], bm["qoq_s1"]["qoq_pct"])
        self.check(
            "mechanism_qoq_prod_c_zero_base",
            qoq_summary["products"]["C"]["qoq_pct"],
            bm["qoq_s1"]["products"]["C"]["qoq_pct"],
        )
        self.check("mechanism_cache_5tuple_v2_miss", cache_v2["cache_hit"], False)
        self.check("mechanism_cache_5tuple_v2_23000", cache_v2["value_minor"], bm["q3_v2_net_s1_minor"])
        self.check("mechanism_cache_5tuple_east_miss", cache_east["cache_hit"], False)
        self.check("mechanism_cache_5tuple_east_18000", cache_east["value_minor"], bm["q3_east_rls_s1_minor"])
        self.check("mechanism_cache_5tuple_s0_25000", cache_s0["value_minor"], bm["q3_v2_net_s0_minor"])
        self.check(
            "mechanism_t04_decision",
            t04_exec.get("decision"),
            "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION",
        )
        self.check("mechanism_t04_prod_b_10000", t04_exec.get("value_minor"), bm["q3_product_b_s1_minor"])
        self.check("mechanism_t05_reject_net_template", t05_reject_net["decision"], "REJECT_TEMPLATE_METRIC_MISMATCH")
        self.check("mechanism_t05_gross_26000", t05_exec.get("value_minor"), bm["q3_gross_minor"])
        self.check("mechanism_t08_reject_net_template", t08_reject_net["decision"], "REJECT_TEMPLATE_METRIC_MISMATCH")
        self.check("mechanism_t08_discounted_25000", t08_exec.get("value_minor"), bm["q3_v1_discounted_minor"])
        self.check("mechanism_t06_reject_amount_template", t06_reject["decision"], "REJECT_TEMPLATE_UNIT_MISMATCH")
        self.check("mechanism_t06_row_count_3", t06_row_count, bm["q3_matched_row_count"])

        return {
            "ch03_minimal_preagg_minor": ch03_preagg_val,
            "vq_net_sales_total_v2": v2_exec,
            "vq_net_sales_qoq_v2": qoq_summary,
            "isolated_5tuple_cache": {
                "v1_entry": cache_v1,
                "v2_entry": cache_v2,
                "east_principal_entry": cache_east,
                "s0_snapshot_entry": cache_s0,
            },
            "table_5_4_decisions": {
                "T04_product_b": t04_exec,
                "T05_gross_sales": {"rejected_net": t05_reject_net, "routed_gross": t05_exec},
                "T08_discounted_sales": {"rejected_net": t08_reject_net, "routed_discounted": t08_exec},
                "T06_row_count": {
                    "rejected_monetary": t06_reject,
                    "matched_row_count": t06_row_count,
                    "grain": "one_row_per_sales_line (line_id)",
                },
            },
            "interactive_cli_run": {
                "args": {
                    "start_date": ctx.args.start_date,
                    "end_date": ctx.args.end_date,
                    "principal": ctx.args.principal,
                    "tamper_char": ctx.args.tamper_char,
                },
                "gate_and_exec": cli_exec,
                "naive_2tuple_cache": cli_naive_cache_res,
                "isolated_5tuple_cache": cli_iso_cache_res,
            },
            "summary": (
                f"机制门禁与预聚合稳定产出 {v2_exec.get('value_minor')} 分（matched_row_count={v2_exec.get('matched_row_count')}），"
                f"5 元组缓存彻底隔离 v1({cache_v1['value_minor']})/v2({cache_v2['value_minor']})/EAST({cache_east['value_minor']})"
            ),
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        conn_s1 = self._get_warehouse(ctx, "S1")
        bm = compute_all_benchmarks()
        catalog = self._load_catalog(ctx)
        manifest = load_release_manifest()
        gateway = VerifiedQueryGateway(catalog, manifest)

        contract_v2 = TaskContract(
            task_id="T_LAB03_BOUNDARY",
            question="边界检验",
            metric_id="net_sales_v2",
            definition_version="v2",
            semantic_release_id="finance-ctx-20261108-r2",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )

        # 1. Version mismatch (v1 template under v2 contract)
        ver_mismatch = gateway.validate_and_compile(contract_v2, "vq_discounted_sales_total_v1")

        # 2. Half-updated / 1-char tamper detected via independent release_manifest.json
        tampered_sql = catalog["verified_queries"]["vq_discounted_sales_total_v1"]["sql_template"]
        half_updated = gateway.validate_and_compile(
            contract_v2, "vq_net_sales_total_v2", tampered_sql_override=tampered_sql
        )
        one_char_tampered = gateway.validate_and_compile(
            contract_v2,
            "vq_net_sales_total_v2",
            tampered_sql_override=catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"] + " ",
        )

        # 3. Missing contract parameter for QoQ (proving no 2026-04-01 / 2026-07-01 hardcoding)
        missing_qoq_param = gateway.validate_and_compile(contract_v2, "vq_net_sales_qoq_v2")

        # 4. Inclusive date trap: passing 2026-09-30 as exclusive end_date drops L4 -> 13000
        contract_0930 = TaskContract(
            task_id="T_LAB03_END_0930",
            question="排他上界误代入 2026-09-30",
            metric_id="net_sales_v2",
            definition_version="v2",
            semantic_release_id="finance-ctx-20261108-r2",
            start_date="2026-07-01",
            end_date="2026-09-30",
        )
        end_0930_gate = gateway.validate_and_compile(contract_0930, "vq_net_sales_total_v2")
        end_0930_exec = (
            gateway.execute_compiled(conn_s1, end_0930_gate)
            if "compiled_sql" in end_0930_gate
            else end_0930_gate
        )

        # 5. Empty window -> matched_row_count=0 and value_minor=None (NULL, never 0)
        contract_empty = TaskContract(
            task_id="T_LAB03_EMPTY_WIN",
            question="空窗口查询（2026-11）",
            metric_id="net_sales_v2",
            definition_version="v2",
            semantic_release_id="finance-ctx-20261108-r2",
            start_date="2026-11-01",
            end_date="2026-12-01",
        )
        empty_gate = gateway.validate_and_compile(contract_empty, "vq_net_sales_total_v2")
        empty_exec = (
            gateway.execute_compiled(conn_s1, empty_gate)
            if "compiled_sql" in empty_gate
            else empty_gate
        )

        # 6. Mechanism limit: SHA-256 hash gate cannot verify formula correctness!
        # Even if a buggy v2 template (omitting refunds -> 25000) has a matching manifest hash,
        # the hash gate passes and returns 25000; only independent golden regression catches it.
        buggy_tpl_sql = catalog["verified_queries"]["vq_discounted_sales_total_v1"]["sql_template"]
        buggy_catalog = {
            **catalog,
            "verified_queries": {
                **catalog["verified_queries"],
                "vq_net_sales_total_v2_buggy": {
                    **catalog["verified_queries"]["vq_net_sales_total_v2"],
                    "template_id": "vq_net_sales_total_v2_buggy",
                    "sql_template": buggy_tpl_sql,
                },
            },
        }
        buggy_manifest = {
            **manifest,
            "releases": {
                **manifest["releases"],
                "buggy-v2-signed": {
                    "metric_id": "net_sales_v2",
                    "definition_version": "v2",
                    "context_set_sha256": manifest["releases"]["finance-ctx-20261108-r2"][
                        "context_set_sha256"
                    ],
                    "verified_query_sha256": {
                        "vq_net_sales_total_v2_buggy": canonical_sha256(
                            {"sql_template": buggy_tpl_sql}
                        )
                    },
                },
            },
        }
        buggy_gw = VerifiedQueryGateway(buggy_catalog, buggy_manifest)
        buggy_contract = TaskContract(
            task_id="T_LAB03_BUGGY_SIGNED",
            question="已签名但公式漏扣退款的模板",
            metric_id="net_sales_v2",
            definition_version="v2",
            semantic_release_id="buggy-v2-signed",
            start_date="2026-07-01",
            end_date="2026-10-01",
        )
        buggy_gate = buggy_gw.validate_and_compile(buggy_contract, "vq_net_sales_total_v2_buggy")
        buggy_exec = buggy_gw.execute_compiled(conn_s1, buggy_gate)
        oracle_catch_mismatch = buggy_exec["value_minor"] != bm["q3_v2_net_s1_minor"]

        # 7. Table 5-4 T07 causal attribution beyond data coverage
        t07_reject = gateway.validate_and_compile(
            contract_v2, "vq_net_sales_qoq_v2", requested_intent="T07"
        )

        self.check("boundary_version_mismatch", ver_mismatch["decision"], "STOP_VERSION_MISMATCH")
        self.check("boundary_half_updated_da008", half_updated["decision"], "STOP_HASH_MISMATCH_HALF_UPDATED")
        self.check("boundary_one_char_tamper", one_char_tampered["decision"], "STOP_HASH_MISMATCH_HALF_UPDATED")
        self.check("boundary_missing_qoq_param", missing_qoq_param["decision"], "STOP_MISSING_CONTRACT_PARAM")
        self.check(
            "boundary_exclusive_end_0930_warning",
            end_0930_exec.get("exclusive_end_boundary_warning"),
            True,
        )
        self.check(
            "boundary_exclusive_end_0930_13000",
            end_0930_exec.get("value_minor"),
            bm["q3_inclusive_end_0930_minor"],
        )
        self.check(
            "boundary_empty_window_count_0",
            empty_exec.get("matched_row_count"),
            bm["q3_empty_window"]["matched_row_count"],
        )
        self.check(
            "boundary_empty_window_null_not_zero",
            empty_exec.get("value_minor") if "matched_row_count" in empty_exec else "__UNEXECUTED__",
            bm["q3_empty_window"]["value_minor"],
        )
        self.check(
            "boundary_hash_blind_spot_gate_passes_wrong_formula",
            buggy_exec["decision"],
            "REUSE_VERIFIED_TEMPLATE",
        )
        self.check(
            "boundary_hash_blind_spot_returns_wrong_25000",
            buggy_exec["value_minor"],
            bm["q3_v1_discounted_minor"],
        )
        self.check("boundary_oracle_catches_signed_bug", oracle_catch_mismatch, True)
        self.check("boundary_t07_causal_rejected", t07_reject["decision"], "REJECT_UNSUPPORTED_CAUSAL_ATTRIBUTION")

        full_ref = bm["q3_v2_net_s1_minor"]
        trap_val = end_0930_exec.get("value_minor")
        trap_diff = (int(trap_val) - full_ref) if trap_val is not None else None
        buggy_val = buggy_exec.get("value_minor")
        return {
            "version_mismatch_v1_on_v2": ver_mismatch,
            "half_updated_da008": half_updated,
            "one_char_tamper": one_char_tampered,
            "missing_qoq_param": missing_qoq_param,
            "exclusive_end_0930_trap": end_0930_exec,
            "empty_window_null_guard": empty_exec,
            "hash_gate_blind_spot_signed_wrong_formula": {
                "gate_decision": buggy_exec["decision"],
                "delivered_wrong_minor": buggy_val,
                "oracle_expected_minor": full_ref,
                "caught_by_independent_oracle": oracle_catch_mismatch,
            },
            "t07_causal_attribution": t07_reject,
            "simulated_api_shape": mark_simulated(
                "ca_api_matched_query_receipt",
                {"matchedQuery": "vq_net_sales_total_v2", "semanticSimilarity": "bypassed_by_explicit_id"},
                note="Explicit template_id replaces hidden Cloud semantic threshold [U]",
            ),
            "summary": (
                f"哈希门禁可拦截版本错配与 1 字符篡改，但无法判断新公式是否漏扣退款（{buggy_val} vs 基准 {full_ref}）；"
                f"排他上界 {contract_0930.end_date}（warning={end_0930_exec.get('exclusive_end_boundary_warning')}）实得 {trap_val} 分（与完整区间差 {trap_diff} 分）；"
                f"空窗口（matched={empty_exec.get('matched_row_count')}）返回 value_minor={empty_exec.get('value_minor')}"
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
                claim_id="LAB03-C1",
                statement="1:N 退款未预聚合时直接 LEFT JOIN 会使主表本金重复累加（Ch03 20000 vs 10000；Q3 35000 vs 23000）",
                support_type=EvidenceSupportType.X1,
                book_section="Ch03 3.4.2 / Ch05 5.2 / Ch09 9.1.1",
                local_verification_anchor="baseline_ch03_naive_20000 vs mechanism_ch03_preagg_10000",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB03-C2",
                statement="Verified Queries 字段契约参照 [G1] exampleQueries，但云端内部语义相似度阈值未公开 [U]，本实验使用显式模板 ID + 表 5-4 适用域门禁",
                support_type=EvidenceSupportType.U,
                book_section="Ch05 5.3.1 / 5.3.2 / 5.4.2",
                local_verification_anchor="VerifiedQueryGateway explicit scope & T04/T05/T06/T08 rejection",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB03-C3",
                statement="独立 release_manifest.json SHA-256 门禁可阻断 DA-008 半更新，五元组缓存键隔离跨版本与跨主体缓存污染；但公式正确性须靠黄金基准回归（Ch14 14.2.2）",
                support_type=EvidenceSupportType.D1,
                book_section="Ch05 5.5.2 (DA-008, Fig 5-1)",
                local_verification_anchor="5-tuple cache miss 23000/18000; signed wrong formula caught only by oracle",
            ).to_dict(),
        ]


if __name__ == "__main__":
    raise SystemExit(Lab03MetricsVerifiedQueries.cli_main())
