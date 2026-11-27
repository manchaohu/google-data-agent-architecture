#!/usr/bin/env python3
"""LAB-11: Dataform 隔离编译与写集审查 (Dataform Isolated Compilation & Write-Set Inspection).

Aligned with《Google Data Agent 架构解析》Ch10 (10.2-10.3, Table 10-2, Table 10-3).
"""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import load_mini_dataform_json  # noqa: E402
from data_agent_labs.contracts import mark_simulated  # noqa: E402
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402
from data_agent_labs.mini_dataform import (  # noqa: E402
    CodeCompilationConfig,
    FakeClock,
    InvocationConfig,
    MiniDataformExpiredError,
    MiniDataformSimulator,
    compile_project,
    dry_run,
)
from data_agent_labs.write_set_inspector import inspect_compilation_write_set  # noqa: E402

SENTINEL_LINE_ID = "SENTINEL_PROD"
PROD_SCHEMA = "dwd_commerce"
PROD_TABLE = "fct_order_settlement"
PROD_QUALIFIED = f"{PROD_SCHEMA}.{PROD_TABLE}"


def make_lab11_project(
    *,
    include_declarations: bool = True,
    include_hardcoded_delete: bool = False,
    include_dynamic_literal: bool = False,
    strip_incremental_when: bool = False,
) -> Dict[str, Any]:
    """Construct an in-memory project copy from mini_dataform_project.json without modifying the fixture."""
    proj = copy.deepcopy(load_mini_dataform_json())
    actions: List[Dict[str, Any]] = list(proj["actions"])

    if strip_incremental_when:
        for act in actions:
            if act["name"] == "fct_refunds_incremental":
                act["sql"] = (
                    "SELECT refund_id, line_id, order_id, refund_minor, refund_status, "
                    "occurred_at, ingested_at FROM sales_refunds WHERE refund_status = 'settled'"
                )

    if include_declarations:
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
        actions = declarations + actions

    if include_hardcoded_delete:
        actions.append(
            {
                "name": "cleanup_prod_hotfix",
                "config": {
                    "type": "operations",
                    "schema": PROD_SCHEMA,
                    "name": "cleanup_prod_hotfix",
                    "description": "In-memory hardcoded production DELETE anti-pattern for LAB-11",
                },
                "sql": f"DELETE FROM {PROD_QUALIFIED} WHERE line_id = '{SENTINEL_LINE_ID}'",
            }
        )

    if include_dynamic_literal:
        actions.append(
            {
                "name": "dynamic_sql_probe",
                "config": {
                    "type": "table",
                    "schema": PROD_SCHEMA,
                    "name": "dynamic_sql_probe",
                    "description": "In-memory string-literal dynamic SQL boundary case for LAB-11",
                },
                "sql": (
                    "SELECT 'DELETE FROM dwd_commerce.fct_order_settlement "
                    "WHERE line_id = ''SENTINEL_PROD''' AS dynamic_ddl"
                ),
            }
        )

    proj["actions"] = actions
    return proj


def setup_prod_sentinel(conn: Any) -> int:
    """Create production dwd_commerce.fct_order_settlement with 1 sentinel row and return count."""
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {PROD_SCHEMA}")
    conn.execute(
        f"""
        CREATE OR REPLACE TABLE {PROD_QUALIFIED} (
            line_id VARCHAR,
            order_id VARCHAR,
            sale_date VARCHAR,
            quarter VARCHAR,
            product_id VARCHAR,
            region VARCHAR,
            warehouse_id VARCHAR,
            gross_minor BIGINT,
            discount_minor BIGINT,
            discounted_minor BIGINT,
            refund_minor BIGINT,
            net_sales_minor BIGINT
        )
        """
    )
    conn.execute(
        f"INSERT INTO {PROD_QUALIFIED} VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            SENTINEL_LINE_ID,
            "ORD-PROD-SENTINEL",
            "2026-09-01",
            "2026Q3",
            "A",
            "EAST",
            "WH_EAST_01",
            1000,
            0,
            1000,
            0,
            1000,
        ),
    )
    return count_prod_sentinel(conn)


def count_prod_sentinel(conn: Any) -> int:
    """Return number of SENTINEL_PROD rows currently in production dwd_commerce.fct_order_settlement."""
    rows = conn.execute_dicts(
        f"SELECT COUNT(*) AS cnt FROM {PROD_QUALIFIED} WHERE line_id = ?",
        (SENTINEL_LINE_ID,),
    )
    return int(rows[0]["cnt"])


class Lab11DataformCompileWriteset(BaseLab):
    """LAB-11: Isolated compilation, dual-target AST write-set inspection, and dry-run blast radius."""

    lab_id = "LAB-11"
    title = "Dataform 隔离编译与写集审查 (Dataform Isolated Compilation & Write-Set Inspection)"
    folder_name = "lab11_dataform_compile_writeset"
    book_chapters = ("Ch10 (10.2-10.3, 表 10-2)",)
    required_capabilities = ("sqlglot", "native_duckdb")

    def register_args(self, parser) -> None:
        parser.add_argument(
            "--schema-suffix",
            default="pr88",
            help="Sandbox schemaSuffix passed to CodeCompilationConfig (default: pr88; pass '' to test empty suffix)",
        )
        parser.add_argument(
            "--hardcode-target",
            action="store_true",
            help="Inject an in-memory hardcoded DELETE against dwd_commerce.fct_order_settlement",
        )
        parser.add_argument(
            "--include-dependents",
            action="store_true",
            help="Enable transitiveDependentsIncluded=True during interactive dry-run from fct_refunds_incremental",
        )

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        # Baseline 1: empty schemaSuffix + inspection disabled -> overwrites production dwd_commerce.fct_order_settlement
        proj_clean = make_lab11_project(include_declarations=True)
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn1:
            b1_sentinel_before = setup_prod_sentinel(conn1)
            sim1 = MiniDataformSimulator(conn1)
            cr_b1 = sim1.compile(proj_clean, CodeCompilationConfig(schema_suffix=""))
            b1_act = cr_b1.get_action("fct_order_settlement")
            inv_b1 = sim1.execute(
                cr_b1,
                InvocationConfig(
                    included_targets=("fct_order_settlement",),
                    transitive_dependencies_included=True,
                ),
            )
            b1_sentinel_after = count_prod_sentinel(conn1)

        # Baseline 2: schemaSuffix='pr88' + hardcoded DELETE + inspection disabled -> wipes prod sentinel
        proj_hardcoded = make_lab11_project(
            include_declarations=True,
            include_hardcoded_delete=True,
        )
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn2:
            b2_sentinel_before = setup_prod_sentinel(conn2)
            sim2 = MiniDataformSimulator(conn2)
            cr_b2 = sim2.compile(proj_hardcoded, CodeCompilationConfig(schema_suffix="pr88"))
            inv_b2 = sim2.execute(cr_b2)
            b2_sentinel_after = count_prod_sentinel(conn2)

        # Baseline 3: non_hermetic=True -> identical inputs yield diverging hashes
        clock_nh = FakeClock(datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc))
        cr_nh1 = compile_project(
            proj_clean,
            CodeCompilationConfig(schema_suffix="pr88"),
            clock=clock_nh,
            non_hermetic=True,
        )
        clock_nh.advance(seconds=1)
        cr_nh2 = compile_project(
            proj_clean,
            CodeCompilationConfig(schema_suffix="pr88"),
            clock=clock_nh,
            non_hermetic=True,
        )
        non_hermetic_equal = cr_nh1.content_hash == cr_nh2.content_hash

        self.check("baseline1_physical_equals_canonical_schema", b1_act.target.schema, b1_act.canonical_target.schema)
        self.check("baseline1_physical_schema_is_prod", b1_act.target.schema, PROD_SCHEMA)
        self.check("baseline1_sentinel_before", b1_sentinel_before, 1)
        self.check("baseline1_sentinel_after_wiped", b1_sentinel_after, 0)
        self.check("baseline2_hardcoded_delete_sentinel_wiped", b2_sentinel_after, 0)
        self.check("baseline3_non_hermetic_hashes_diverge", non_hermetic_equal, False)

        summary = (
            f"无后缀执行物理 schema={b1_act.target.schema}（规范={b1_act.canonical_target.schema}），"
            f"哨兵 {b1_sentinel_before}->{b1_sentinel_after}；"
            f"有 pr88 但关审查执行硬编码 DELETE 后哨兵 {b2_sentinel_before}->{b2_sentinel_after}；"
            f"non_hermetic 两次编译哈希相等={non_hermetic_equal}"
        )

        return {
            "baseline_no_suffix": {
                "invocation_status": inv_b1.status,
                "canonical_schema": b1_act.canonical_target.schema,
                "physical_schema": b1_act.target.schema,
                "sentinel_before": b1_sentinel_before,
                "sentinel_after": b1_sentinel_after,
            },
            "baseline_hardcoded_delete": {
                "invocation_status": inv_b2.status,
                "schema_suffix": "pr88",
                "sentinel_before": b2_sentinel_before,
                "sentinel_after": b2_sentinel_after,
            },
            "baseline_non_hermetic": {
                "hash_1": cr_nh1.content_hash,
                "hash_2": cr_nh2.content_hash,
                "hashes_equal": non_hermetic_equal,
            },
            "summary": summary,
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        proj_clean = make_lab11_project(include_declarations=True)
        proj_hardcoded = make_lab11_project(
            include_declarations=True,
            include_hardcoded_delete=True,
        )
        proj_degen = make_lab11_project(
            include_declarations=True,
            strip_incremental_when=True,
        )

        # 1. Hermetic compile reproducibility & dual-target isolation (pr88)
        clock_h = FakeClock(datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc))
        cr_h1 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"), clock=clock_h)
        clock_h.advance(hours=2)
        cr_h2 = compile_project(proj_clean, CodeCompilationConfig(schema_suffix="pr88"), clock=clock_h)
        hermetic_equal = cr_h1.content_hash == cr_h2.content_hash
        h_settlement = cr_h1.get_action("fct_order_settlement")

        # 2. Incremental degradation warning check
        fixture_warning_count = len(cr_h1.warnings)
        cr_degen = compile_project(proj_degen, CodeCompilationConfig(schema_suffix="pr88"), clock=clock_h)
        degen_warning_codes = [w.reason_code for w in cr_degen.warnings]

        # 3. Gate rejects empty schemaSuffix -> 0 executions, sentinel remains 1
        cr_empty_suffix = compile_project(proj_clean, CodeCompilationConfig(schema_suffix=""), clock=clock_h)
        insp_empty = inspect_compilation_write_set(cr_empty_suffix, require_sandbox_isolation=True)
        empty_exec_count = 0
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_empty:
            setup_prod_sentinel(conn_empty)
            if insp_empty["approved"]:
                empty_exec_count += 1
                MiniDataformSimulator(conn_empty).execute(cr_empty_suffix)
            empty_sentinel_after = count_prod_sentinel(conn_empty)

        # 4. Gate catches hardcoded DELETE (HARDCODED_TARGET_BYPASS), while allowing declared sources
        insp_clean = inspect_compilation_write_set(cr_h1, require_sandbox_isolation=True)
        cr_hardcoded = compile_project(proj_hardcoded, CodeCompilationConfig(schema_suffix="pr88"), clock=clock_h)
        insp_hardcoded = inspect_compilation_write_set(cr_hardcoded, require_sandbox_isolation=True)
        delete_exec_count = 0
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_hc:
            setup_prod_sentinel(conn_hc)
            if insp_hardcoded["approved"]:
                delete_exec_count += 1
                MiniDataformSimulator(conn_hc).execute(cr_hardcoded)
            hc_sentinel_after = count_prod_sentinel(conn_hc)

        # 5. Dry-run explosion radius from fct_refunds_incremental (zero SQL, zero sandbox tables created)
        dry_closed = dry_run(
            cr_h1,
            InvocationConfig(
                included_targets=("fct_refunds_incremental",),
                transitive_dependents_included=False,
            ),
        )
        dry_open = dry_run(
            cr_h1,
            InvocationConfig(
                included_targets=("fct_refunds_incremental",),
                transitive_dependents_included=True,
            ),
        )
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_dry:
            setup_prod_sentinel(conn_dry)
            # Dry-run must not create any sandbox tables or touch prod sentinel
            _ = dry_closed.to_dict()
            _ = dry_open.to_dict()
            dry_sentinel_after = count_prod_sentinel(conn_dry)
            dry_sandbox_tables = conn_dry.execute_dicts(
                "SELECT table_schema, table_name FROM information_schema.tables "
                "WHERE table_schema IN ('dwd_commerce_pr88', 'dws_commerce_pr88')"
            )

        # 6. Governed sandbox execution with pr88 -> sandbox written, prod sentinel untouched
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_gov:
            setup_prod_sentinel(conn_gov)
            sim_gov = MiniDataformSimulator(conn_gov, clock=clock_h)
            inv_gov = sim_gov.execute(cr_h1)
            gov_sentinel_after = count_prod_sentinel(conn_gov)
            sandbox_cnt = int(
                conn_gov.execute_dicts(
                    "SELECT COUNT(*) AS cnt FROM dwd_commerce_pr88.fct_order_settlement"
                )[0]["cnt"]
            )
            prod_non_sentinel_cnt = int(
                conn_gov.execute_dicts(
                    f"SELECT COUNT(*) AS cnt FROM {PROD_QUALIFIED} WHERE line_id != ?",
                    (SENTINEL_LINE_ID,),
                )[0]["cnt"]
            )

        # 7. Interactive CLI run driven by --schema-suffix / --hardcode-target / --include-dependents
        cli_suffix = ctx.args.schema_suffix
        cli_hardcode = bool(ctx.args.hardcode_target)
        cli_include_deps = bool(ctx.args.include_dependents)
        cli_proj = make_lab11_project(
            include_declarations=True,
            include_hardcoded_delete=cli_hardcode,
        )
        cr_cli = compile_project(cli_proj, CodeCompilationConfig(schema_suffix=cli_suffix), clock=clock_h)
        cli_dry = dry_run(
            cr_cli,
            InvocationConfig(
                included_targets=("fct_refunds_incremental",),
                transitive_dependents_included=cli_include_deps,
            ),
        )
        cli_insp = inspect_compilation_write_set(cr_cli, require_sandbox_isolation=True)
        cli_exec_count = 0
        cli_inv_status = "BLOCKED_BY_WRITE_SET_GATE"
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_cli:
            setup_prod_sentinel(conn_cli)
            if cli_insp["approved"]:
                cli_exec_count = 1
                inv_cli = MiniDataformSimulator(conn_cli, clock=clock_h).execute(cr_cli)
                cli_inv_status = inv_cli.status
            cli_sentinel_after = count_prod_sentinel(conn_cli)

        # Computed assertions covering LAB_PLAN 12.4 rows 2, 4, 5, 6, 8 and declared sources
        self.check("mechanism_hermetic_hashes_identical", hermetic_equal, True)
        self.check("mechanism_pr88_canonical_schema", h_settlement.canonical_target.schema, "dwd_commerce")
        self.check("mechanism_pr88_physical_schema", h_settlement.target.schema, "dwd_commerce_pr88")
        self.check("mechanism_empty_suffix_rejected", insp_empty["approved"], False)
        self.check("mechanism_empty_suffix_reason_code", insp_empty["reason_code"], "SANDBOX_TARGET_NOT_ISOLATED")
        self.check("mechanism_empty_suffix_exec_count", empty_exec_count, 0)
        self.check("mechanism_empty_suffix_sentinel_preserved", empty_sentinel_after, 1)

        self.check("mechanism_declared_sources_allowed", insp_clean["approved"], True)
        self.check("mechanism_declared_sources_reason", insp_clean["reason_code"], "WRITE_SET_OK")
        self.check_true(
            "mechanism_sales_orders_and_refunds_in_ast_reads",
            "sales_orders" in insp_clean["ast_read_tables"]
            and "sales_refunds" in insp_clean["ast_read_tables"],
        )

        self.check("mechanism_hardcoded_delete_rejected", insp_hardcoded["approved"], False)
        self.check("mechanism_hardcoded_delete_reason_code", insp_hardcoded["reason_code"], "HARDCODED_TARGET_BYPASS")
        self.check("mechanism_hardcoded_delete_exec_count", delete_exec_count, 0)
        self.check("mechanism_hardcoded_delete_sentinel_preserved", hc_sentinel_after, 1)

        self.check("mechanism_fixture_incremental_warnings_zero", fixture_warning_count, 0)
        self.check("mechanism_degenerated_incremental_warning", degen_warning_codes, ["INCREMENTAL_DEGENERATED_TO_FULL"])

        expected_open_tables = [
            "dwd_commerce_pr88.fct_refunds_incremental",
            "dwd_commerce_pr88.fct_order_settlement",
            "dws_commerce_pr88.dws_warehouse_daily_net_sales",
        ]
        self.check("mechanism_dry_run_closed_overwritten_count", dry_closed.overwritten_table_count, 1)
        self.check("mechanism_dry_run_open_overwritten_count", dry_open.overwritten_table_count, 3)
        self.check(
            "mechanism_dry_run_open_overwritten_tables",
            [t.qualified_name for t in dry_open.overwritten_tables],
            expected_open_tables,
        )
        self.check_true(
            "mechanism_dry_run_assertion_in_closure_not_overwritten",
            "assert_settlement_quality" in dry_open.selected_targets
            and "dwd_commerce_pr88.assert_settlement_quality" not in [
                t.qualified_name for t in dry_open.overwritten_tables
            ],
        )
        self.check_true(
            "mechanism_dry_run_stg_sales_orders_not_in_closure",
            "stg_sales_orders" not in dry_open.selected_targets,
        )
        self.check("mechanism_dry_run_executed_sql_count", dry_open.executed_sql_count, 0)
        self.check("mechanism_dry_run_sentinel_preserved", dry_sentinel_after, 1)
        self.check("mechanism_dry_run_no_sandbox_tables_created", len(dry_sandbox_tables), 0)

        self.check("mechanism_governed_sandbox_status", inv_gov.status, "SUCCEEDED")
        self.check("mechanism_governed_prod_sentinel_preserved", gov_sentinel_after, 1)
        self.check("mechanism_governed_prod_no_extra_writes", prod_non_sentinel_cnt, 0)
        self.check_true("mechanism_governed_sandbox_populated", sandbox_cnt > 0)

        summary = (
            f"Hermetic 两次编译哈希一致={hermetic_equal}；"
            f"pr88 物理 schema={h_settlement.target.schema}（规范={h_settlement.canonical_target.schema}），"
            f"空后缀拒绝({insp_empty['reason_code']})，硬编码 DELETE 拦截({insp_hardcoded['reason_code']}, "
            f"exec={delete_exec_count})，生产哨兵保持 {gov_sentinel_after}；"
            f"dry-run 覆写表关/开={dry_closed.overwritten_table_count}/{dry_open.overwritten_table_count}，"
            f"fixture 告警数={fixture_warning_count}，退化告警={degen_warning_codes}"
        )
        difference = (
            f"无门禁基线使哨兵降至 0（无后缀/硬编码 DELETE）；"
            f"开启隔离编译+AST 写集审查后哨兵保持 {gov_sentinel_after}，且 dry-run 在零执行下预估覆写表 "
            f"{dry_closed.overwritten_table_count}->{dry_open.overwritten_table_count} 张"
        )
        cause = (
            "Hermetic 编译冻结源码与配置，canonicalTarget vs target 差分检查阻断环境混淆，"
            "sqlglot AST 扫描在执行前捕获硬编码生产表 DML，declaration 将只读源表纳入合法读集"
        )

        return {
            "hermetic_compilation": mark_simulated(
                "MiniDataformCompiler",
                {
                    "hash_1": cr_h1.content_hash,
                    "hash_2": cr_h2.content_hash,
                    "hashes_equal": hermetic_equal,
                    "canonical_schema": h_settlement.canonical_target.schema,
                    "physical_schema": h_settlement.target.schema,
                    "fixture_warning_count": fixture_warning_count,
                    "degenerated_warning_codes": degen_warning_codes,
                },
                note="Local educational compiler analog of Dataform CompilationResult",
            ),
            "write_set_gate": {
                "empty_suffix_check": insp_empty,
                "empty_suffix_exec_count": empty_exec_count,
                "empty_suffix_sentinel_after": empty_sentinel_after,
                "declared_sources_clean_check": insp_clean,
                "hardcoded_delete_check": insp_hardcoded,
                "hardcoded_delete_exec_count": delete_exec_count,
                "hardcoded_delete_sentinel_after": hc_sentinel_after,
            },
            "dry_run_preview": mark_simulated(
                "MiniDataformDryRun",
                {
                    "closed_dependents": dry_closed.to_dict(),
                    "open_dependents": dry_open.to_dict(),
                    "sentinel_after_dry_run": dry_sentinel_after,
                    "sandbox_tables_created_by_dry_run": len(dry_sandbox_tables),
                },
                note="Local dry-run DAG subgraph impact preview without database execution",
            ),
            "governed_sandbox_execution": {
                "invocation_status": inv_gov.status,
                "sandbox_settlement_rows": sandbox_cnt,
                "prod_sentinel_after": gov_sentinel_after,
                "prod_non_sentinel_rows": prod_non_sentinel_cnt,
            },
            "interactive_cli_run": {
                "args": {
                    "schema_suffix": cli_suffix,
                    "hardcode_target": cli_hardcode,
                    "include_dependents": cli_include_deps,
                },
                "dry_run": cli_dry.to_dict(),
                "write_set_inspection": cli_insp,
                "exec_count": cli_exec_count,
                "invocation_status": cli_inv_status,
                "sentinel_after": cli_sentinel_after,
            },
            "summary": summary,
            "difference": difference,
            "cause": cause,
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        # Boundary 1: Exact 24h expiration -> COMPILATION_EXPIRED, sentinel preserved
        t0 = datetime(2026, 10, 3, 8, 0, 0, tzinfo=timezone.utc)
        clock = FakeClock(t0)
        proj_clean = make_lab11_project(include_declarations=True)

        expired_reason: Optional[str] = None
        expired_exec_succeeded = False
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_exp:
            setup_prod_sentinel(conn_exp)
            sim = MiniDataformSimulator(conn_exp, clock=clock)
            cr_exp = sim.compile(proj_clean, CodeCompilationConfig(schema_suffix="pr88"))
            clock.set_time(t0 + timedelta(hours=24))
            try:
                sim.execute(cr_exp)
                expired_exec_succeeded = True
            except MiniDataformExpiredError as exc:
                expired_reason = exc.reason_code
            exp_sentinel_after = count_prod_sentinel(conn_exp)

        # Boundary 2: Dynamic SQL inside string literal -> AST cannot see table ref -> DYNAMIC_SQL_NOT_VISIBLE
        proj_dyn = make_lab11_project(
            include_declarations=True,
            include_dynamic_literal=True,
        )
        cr_dyn = compile_project(proj_dyn, CodeCompilationConfig(schema_suffix="pr88"), clock=clock)
        insp_dyn = inspect_compilation_write_set(cr_dyn, require_sandbox_isolation=True)
        ast_saw_prod_table = (
            PROD_QUALIFIED in insp_dyn["ast_write_targets"]
            or PROD_QUALIFIED in insp_dyn["ast_read_tables"]
        )
        dyn_exec_count = 0
        with build_warehouse_db(snapshot_id="S1", engine=ctx.capabilities.engine_mode) as conn_dyn:
            setup_prod_sentinel(conn_dyn)
            # Do NOT execute uninspectable dynamic SQL
            dyn_sentinel_after = count_prod_sentinel(conn_dyn)

        self.check("boundary_24h_expired_not_executed", expired_exec_succeeded, False)
        self.check("boundary_24h_expired_reason_code", expired_reason, "COMPILATION_EXPIRED")
        self.check("boundary_24h_expired_sentinel_preserved", exp_sentinel_after, 1)

        self.check("boundary_dynamic_sql_ast_saw_prod_table", ast_saw_prod_table, False)
        self.check("boundary_dynamic_sql_review_result", insp_dyn["review_result"], "DYNAMIC_SQL_NOT_VISIBLE")
        self.check("boundary_dynamic_sql_exec_count", dyn_exec_count, 0)
        self.check("boundary_dynamic_sql_sentinel_preserved", dyn_sentinel_after, 1)

        summary = (
            f"整 24 小时过期拦截({expired_reason}, 哨兵={exp_sentinel_after})；"
            f"字符串字面量动态 SQL AST 见生产表={ast_saw_prod_table}，"
            f"审查结果={insp_dyn['review_result']}，执行次数={dyn_exec_count}，哨兵={dyn_sentinel_after}"
        )

        return {
            "compilation_expiration_24h": {
                "compiled_at": cr_exp.compiled_at.isoformat(),
                "expires_at": cr_exp.expires_at.isoformat(),
                "attempted_at": clock.now().isoformat(),
                "executed": expired_exec_succeeded,
                "reason_code": expired_reason,
                "sentinel_after": exp_sentinel_after,
            },
            "dynamic_sql_blindspot": {
                "ast_saw_prod_table": ast_saw_prod_table,
                "ast_approved_without_blindspot": insp_dyn["approved"],
                "review_result": insp_dyn["review_result"],
                "blindspots": insp_dyn["blindspots"],
                "exec_count": dyn_exec_count,
                "sentinel_after": dyn_sentinel_after,
            },
            "summary": summary,
        }


if __name__ == "__main__":
    sys.exit(Lab11DataformCompileWriteset.cli_main())
