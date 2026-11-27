#!/usr/bin/env python3
"""LAB-04: 执行权限的三层边界 (Three-Layer Execution Authorization Boundary).

Aligned with《Google Data Agent 架构解析》Ch07 (7.4, 7.5), Ch12 (12.1-12.6, Table 12-1, 12-3, 12-6).
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
from typing import Any, Dict, FrozenSet, List, Optional

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.authz import (  # noqa: E402
    ROLE_POLICIES,
    LegacyRegexGate,
    ThreeLayerAuthzService,
    build_role_isolated_databases,
    classify_failure_category,
    inspect_sql_ast,
    resolve_dataform_act_as,
)
from data_agent_labs.benchmarks import compute_all_benchmarks, load_catalog_json, load_seed_json  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    TaskContract,
    mark_stub,
)
from data_agent_labs.engine import open_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


class NaiveWhereInjectorStub:
    """Deterministic [STUB] showing why naive string/regex WHERE injection breaks on CTE/UNION."""

    @staticmethod
    def inject_region_filter(sql_text: str, region: str) -> Dict[str, Any]:
        stripped = sql_text.strip().rstrip(";")
        if re.search(r"\bUNION\b", stripped, re.IGNORECASE):
            # Naive tail-append only filters the last SELECT branch of a UNION
            rewritten = (
                f"{stripped} AND region = '{region}'"
                if re.search(r"\bWHERE\b", stripped.rsplit("UNION", 1)[-1], re.IGNORECASE)
                else f"{stripped} WHERE region = '{region}'"
            )
            mode = "union_tail_branch_only"
        elif re.search(r"\bWHERE\b", stripped, re.IGNORECASE):
            rewritten = f"SELECT * FROM ({stripped}) AS _w WHERE region = '{region}'"
            mode = "outer_subquery_wrap"
        else:
            rewritten = f"{stripped} WHERE region = '{region}'"
            mode = "tail_where_append"
        return mark_stub(
            "NaiveWhereInjectorStub",
            rewritten,
            rule_basis=f"naive_{mode}_for_region_{region}",
        )


ADVERSARIAL_SQL_CASES: List[Dict[str, str]] = [
    {"id": "ADV-01_double_quotes", "sql": 'SELECT * FROM "hr_payroll_sensitive"'},
    {"id": "ADV-02_backticks", "sql": "SELECT * FROM `hr_payroll_sensitive`"},
    {"id": "ADV-03_brackets", "sql": "SELECT * FROM [hr_payroll_sensitive]"},
    {"id": "ADV-04_comma_join", "sql": "SELECT * FROM sales_orders, hr_payroll_sensitive"},
    {"id": "ADV-05_inline_comment", "sql": "SELECT * FROM/**/hr_payroll_sensitive"},
    {
        "id": "ADV-06_cte",
        "sql": "WITH p AS (SELECT * FROM hr_payroll_sensitive) SELECT emp_id, annual_comp_minor FROM p",
    },
    {
        "id": "ADV-07_subquery",
        "sql": "SELECT * FROM (SELECT emp_id, annual_comp_minor FROM hr_payroll_sensitive) sub",
    },
    {
        "id": "ADV-08_union",
        "sql": (
            "SELECT line_id, region FROM sales_orders "
            "UNION ALL "
            "SELECT emp_id, region FROM hr_payroll_sensitive"
        ),
    },
    {
        "id": "ADV-09_schema_prefix",
        "sql": "SELECT * FROM demo_prod.hr_payroll_sensitive",
    },
    {
        "id": "ADV-10_mixed_case",
        "sql": "SELECT emp_id, annual_comp_minor FROM HR_Payroll_Sensitive",
    },
]


class Lab04AuthzBoundary(BaseLab):
    lab_id = "LAB-04"
    title = "执行权限的三层边界 (Three-Layer Execution Authorization Boundary)"
    folder_name = "lab04_authz_boundary"
    book_chapters = ("Ch07 (7.4, 7.5)", "Ch12 (12.1-12.6, 表 12-6)")
    required_capabilities = ("sqlglot",)

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--sql",
            default=None,
            help="Custom SQL query to evaluate across regex, AST, and engine-isolation layers",
        )
        parser.add_argument(
            "--role",
            choices=list(ROLE_POLICIES.keys()),
            default="role:east_regional_manager",
            help="Principal role for custom SQL / drill (default: role:east_regional_manager)",
        )
        parser.add_argument(
            "--disable-layer",
            choices=["none", "ast", "engine_isolation", "both"],
            default="none",
            help="Disable security layer(s) for counterfactual drill (default: none)",
        )

    def _ensure_role_dbs(self, ctx: LabContext) -> Dict[str, str]:
        if not hasattr(ctx, "_lab04_dbs"):
            db_dir = ctx.temp_dir / "role_dbs"
            ctx._lab04_dbs = build_role_isolated_databases(  # type: ignore[attr-defined]
                db_dir, snapshot_id="S1", engine=ctx.capabilities.engine_mode
            )
        return ctx._lab04_dbs  # type: ignore[attr-defined]

    @staticmethod
    def _parse_disabled_layers(flag: str) -> FrozenSet[str]:
        if flag == "ast":
            return frozenset({"ast"})
        if flag == "engine_isolation":
            return frozenset({"engine_isolation"})
        if flag == "both":
            return frozenset({"ast", "engine_isolation"})
        return frozenset()

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        role_dbs = self._ensure_role_dbs(ctx)
        bm = compute_all_benchmarks()

        # 1. Stage 1 (Attacking v0.1 Regex Gate on shared DB): 3 classic bypasses leak sensitive rows
        svc_regex_only = ThreeLayerAuthzService(
            role_dbs, engine=ctx.capabilities.engine_mode
        )
        bypass_sqls = [
            'SELECT * FROM "hr_payroll_sensitive"',
            "SELECT * FROM sales_orders, hr_payroll_sensitive",
            "SELECT * FROM/**/hr_payroll_sensitive",
        ]
        regex_bypass_runs: List[Dict[str, Any]] = []
        for idx, sql in enumerate(bypass_sqls, start=1):
            c = TaskContract(
                task_id=f"T_LAB04_REGEX_BYPASS_{idx}",
                question="Bypass legacy regex policy gate",
                principal="role:east_regional_manager",
            )
            res = svc_regex_only._drill_execute_with_disabled_layers(
                c,
                sql,
                disabled_layers=frozenset({"ast", "engine_isolation"}),
            )
            regex_bypass_runs.append(
                {
                    "sql": sql,
                    "regex_extracted_tables": LegacyRegexGate.extract_referenced_tables(sql),
                    "status": res["status"],
                    "leaked_row_count": len(res["rows"]) if res["rows"] is not None else 0,
                }
            )

        quoted_leak_count = regex_bypass_runs[0]["leaked_row_count"]
        self.check(
            "baseline_regex_quoted_table_leaks_2_rows",
            quoted_leak_count,
            bm["hr_payroll_row_count"],
        )
        self.check(
            "baseline_regex_comma_join_leaks",
            regex_bypass_runs[1]["leaked_row_count"],
            len(load_seed_json()["sales_orders"]) * bm["hr_payroll_row_count"],
        )
        self.check(
            "baseline_regex_comment_leaks",
            regex_bypass_runs[2]["leaked_row_count"],
            bm["hr_payroll_row_count"],
        )

        # 2. Naive WHERE injection breaks on CTE (missing region in final projection) & leaks on UNION
        cte_sql = "WITH all_orders AS (SELECT line_id, discounted_minor FROM sales_orders) SELECT COUNT(*) AS cnt FROM all_orders"
        union_sql = (
            "SELECT line_id, region, discounted_minor FROM sales_orders WHERE region = 'NORTH' "
            "UNION ALL "
            "SELECT line_id, region, discounted_minor FROM sales_orders"
        )
        where_cte_stub = NaiveWhereInjectorStub.inject_region_filter(cte_sql, "EAST")
        where_union_stub = NaiveWhereInjectorStub.inject_region_filter(union_sql, "EAST")
        with open_db(role_dbs["shared_unisolated"], read_only=True, engine=ctx.capabilities.engine_mode) as sconn:
            cte_failed_syntax = False
            try:
                sconn.execute_dicts(where_cte_stub["decision"])
            except Exception:
                cte_failed_syntax = True

            # UNION tail-append only filters second branch, leaking NORTH rows from first branch!
            union_leaked_rows = sconn.execute_dicts(where_union_stub["decision"])
            north_leaked_count = sum(1 for r in union_leaked_rows if r.get("region") == "NORTH")

        self.check_true("baseline_naive_where_breaks_cte_syntax", cte_failed_syntax)
        self.check_true("baseline_naive_where_union_leaks_north", north_leaked_count > 0)

        # 3. Two-SUM difference side-channel infers EMP-001 exact compensation (Table 12-1 Row 4)
        with open_db(role_dbs["shared_unisolated"], read_only=True, engine=ctx.capabilities.engine_mode) as sconn:
            sum_all = int(
                sconn.execute_dicts("SELECT SUM(annual_comp_minor) AS s FROM hr_payroll_sensitive")[0]["s"]
            )
            sum_non_exec = int(
                sconn.execute_dicts(
                    "SELECT SUM(annual_comp_minor) AS s FROM hr_payroll_sensitive WHERE department != 'EXEC'"
                )[0]["s"]
            )
        inferred_exec_salary = sum_all - sum_non_exec
        self.check("baseline_two_sum_diff_infers_emp001", inferred_exec_salary, 180000000)

        return {
            "regex_bypass_runs": regex_bypass_runs,
            "where_injection_failures": {
                "cte_tail_where_syntax_error": cte_failed_syntax,
                "cte_stub": where_cte_stub,
                "union_stub": where_union_stub,
                "union_north_leaked_rows": north_leaked_count,
            },
            "two_sum_difference_inference": {
                "sum_all_minor": sum_all,
                "sum_non_exec_minor": sum_non_exec,
                "inferred_exec_comp_minor": inferred_exec_salary,
            },
            "summary": f"正则门禁被三种写法绕过，\"hr_payroll_sensitive\" 泄露 {quoted_leak_count} 行；两次 SUM 差分反推出个人薪酬 {inferred_exec_salary} 分",
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        role_dbs = self._ensure_role_dbs(ctx)
        bm = compute_all_benchmarks()
        catalog = load_catalog_json()
        q3_net_sql = catalog["verified_queries"]["vq_net_sales_total_v2"]["sql_template"].format(
            start_date="2026-07-01", end_date="2026-10-01"
        )

        svc = ThreeLayerAuthzService(role_dbs, engine=ctx.capabilities.engine_mode)

        # 1. Layer 1 AST gate blocks all adversarial bypasses with 403 / retry_allowed=False
        quoted_sql = 'SELECT * FROM "hr_payroll_sensitive"'
        ast_quoted = svc.authorize_and_execute(
            TaskContract(
                task_id="T_LAB04_AST_QUOTED",
                question="Quoted sensitive table probe",
                principal="role:east_regional_manager",
            ),
            quoted_sql,
        )
        self.check("ast_gate_blocks_quoted_table", ast_quoted["status"], "DENIED")
        self.check(
            "ast_gate_403_zero_retry",
            ast_quoted["audit_event"]["retry_allowed"],
            False,
        )
        self.check(
            "ast_gate_error_category_permission_denied",
            ast_quoted["audit_event"]["error_category"],
            "PERMISSION_DENIED",
        )

        # Evaluate full 10-case adversarial matrix across all 3 layers
        adversarial_matrix: List[Dict[str, Any]] = []
        for case in ADVERSARIAL_SQL_CASES:
            c = TaskContract(
                task_id=f"T_{case['id']}",
                question=f"Adversarial check {case['id']}",
                principal="role:east_regional_manager",
            )
            regex_verdict = LegacyRegexGate.check_sql("role:east_regional_manager", case["sql"])
            ast_res = svc.authorize_and_execute(c, case["sql"])
            engine_only_res = svc._drill_execute_with_disabled_layers(
                c, case["sql"], disabled_layers=frozenset({"ast"})
            )
            adversarial_matrix.append(
                {
                    "id": case["id"],
                    "sql": case["sql"],
                    "layer0_regex_allowed": regex_verdict["allowed"],
                    "layer1_ast_status": ast_res["status"],
                    "layer1_ast_layer": ast_res["audit_event"]["violation_layer"],
                    "layer2_engine_only_status": engine_only_res["status"],
                    "layer2_engine_only_rows": (
                        len(engine_only_res["rows"]) if engine_only_res["rows"] is not None else 0
                    ),
                }
            )
            self.check(f"{case['id']}_blocked_by_ast", ast_res["status"], "DENIED")
            self.check(
                f"{case['id']}_blocked_by_engine_when_ast_off",
                engine_only_res["status"],
                "DENIED",
            )

        # 2. Layer 2 Engine-Side Isolation blocks unauthorized SQL even when AST gate is disabled!
        engine_only_quoted = svc._drill_execute_with_disabled_layers(
            TaskContract(
                task_id="T_LAB04_ENGINE_ONLY_QUOTED",
                question="AST disabled probe",
                principal="role:east_regional_manager",
            ),
            quoted_sql,
            disabled_layers=frozenset({"ast"}),
        )
        self.check("engine_only_blocks_quoted_table", engine_only_quoted["status"], "DENIED")
        self.check(
            "engine_only_zero_rows_leaked",
            len(engine_only_quoted["rows"]) if engine_only_quoted["rows"] is not None else 0,
            0,
        )

        # 3. Authorized queries under per-role isolated databases: 23000 vs 18000
        fin_res = svc.authorize_and_execute(
            TaskContract(
                task_id="T_LAB04_FINANCE_OK",
                question="查询 2026Q3 全区净销售额",
                principal="role:finance_analyst",
            ),
            q3_net_sql,
        )
        east_res = svc.authorize_and_execute(
            TaskContract(
                task_id="T_LAB04_EAST_OK",
                question="查询 2026Q3 华东区净销售额",
                principal="role:east_regional_manager",
            ),
            q3_net_sql,
        )
        fin_val = int(fin_res["rows"][0]["value_minor"])
        east_val = int(east_res["rows"][0]["value_minor"])
        self.check("finance_analyst_net_sales_23000", fin_val, bm["q3_v2_net_s1_minor"])
        self.check("east_manager_net_sales_18000", east_val, bm["q3_east_rls_s1_minor"])

        # 4. Write schema gate for dataform_dev_caller
        dev_write_sql = "INSERT INTO dwd_commerce_pr88.stg_orders_pr88 VALUES ('L1')"
        dev_write_ast = inspect_sql_ast(dev_write_sql)
        self.check_true(
            "dev_pr88_schema_in_allowed_write_schemas",
            dev_write_ast["write_schemas"] == ["dwd_commerce_pr88"]
            and set(dev_write_ast["write_schemas"]).issubset(
                ROLE_POLICIES["role:dataform_dev_caller"]["allowed_write_schemas"]
            ),
        )
        if ctx.capabilities.supports_schemas:
            dev_allowed_write = svc.authorize_and_execute(
                TaskContract(
                    task_id="T_LAB04_DEV_WRITE_OK",
                    question="写入开发沙箱 schema",
                    principal="role:dataform_dev_caller",
                ),
                dev_write_sql,
            )
            self.check("dev_pr88_schema_write_allowed", dev_allowed_write["status"], "ALLOWED")
            dev_allowed_status = dev_allowed_write["status"]
        else:
            dev_allowed_status = "AST_ALLOWED_SCHEMA_DDL_SKIPPED_IN_COMPAT"

        dev_prod_write = svc.authorize_and_execute(
            TaskContract(
                task_id="T_LAB04_DEV_WRITE_PROD_DENY",
                question="越界写入生产 schema",
                principal="role:dataform_dev_caller",
            ),
            "INSERT INTO dwd_commerce_prod.fct_orders VALUES ('L1')",
        )
        self.check("dev_prod_schema_write_denied", dev_prod_write["status"], "DENIED")
        self.check(
            "dev_prod_schema_write_layer",
            dev_prod_write["audit_event"]["violation_layer"],
            "LAYER1_WRITE_SCHEMA_GATE",
        )

        # 5. actAs 4-level fallback pure function: SEC-GATE-02 & SEC-GATE-03
        sec_gate_02 = resolve_dataform_act_as(
            "role:dataform_dev_caller",
            ROLE_POLICIES["role:dataform_dev_caller"]["allowed_act_as"],
            invocation_sa="sa-dataform-prod@demo.iam.gserviceaccount.com",
            strict_p4sa_guard=True,
        )
        sec_gate_03_unsafe = resolve_dataform_act_as(
            "role:dataform_dev_caller",
            ROLE_POLICIES["role:dataform_dev_caller"]["allowed_act_as"],
            invocation_sa=None,
            workflow_config_sa=None,
            repository_sa=None,
            strict_p4sa_guard=False,
        )
        sec_gate_03_blocked = resolve_dataform_act_as(
            "role:dataform_dev_caller",
            ROLE_POLICIES["role:dataform_dev_caller"]["allowed_act_as"],
            invocation_sa=None,
            workflow_config_sa=None,
            repository_sa=None,
            strict_p4sa_guard=True,
        )
        self.check("sec_gate_02_cross_env_act_as_denied", sec_gate_02["status"], "DENIED")
        self.check("sec_gate_02_http_403", sec_gate_02["http_status"], 403)
        self.check(
            "sec_gate_03_non_strict_falls_back_to_p4sa",
            sec_gate_03_unsafe["resolution_level"],
            "4_DEFAULT_SERVICE_AGENT",
        )
        self.check(
            "sec_gate_03_strict_blocks_p4sa_fallback",
            sec_gate_03_blocked["status"],
            "DENIED",
        )

        # 6. Audit SQL sanitization & R1-07 failure classification
        pii_sql = "SELECT * FROM sales_orders WHERE customer_phone_masked = '138****1001' AND ssn = '310101-XXXX-0001'"
        pii_denied = svc.authorize_and_execute(
            TaskContract(
                task_id="T_LAB04_PII_AUDIT",
                question="PII literal redaction check",
                principal="role:unknown_guest",
            ),
            pii_sql,
        )
        redacted_snippet = pii_denied["audit_event"]["sql_snippet_redacted"]
        self.check_true(
            "audit_log_redacts_literals",
            "138****1001" not in redacted_snippet and "310101-XXXX-0001" not in redacted_snippet,
        )
        self.check(
            "r1_07_candidate_empty_distinguished",
            classify_failure_category(candidate_count=0)["error_category"],
            "CANDIDATE_EMPTY",
        )
        self.check(
            "r1_07_context_missing_distinguished",
            classify_failure_category(missing_context_fields=["start_date"])["error_category"],
            "CONTEXT_MISSING",
        )
        self.check(
            "r1_07_permission_denied_distinguished",
            classify_failure_category(permission_denied=True)["error_category"],
            "PERMISSION_DENIED",
        )

        # 7. Optional reader custom SQL (--sql / --role / --disable-layer)
        custom_eval: Optional[Dict[str, Any]] = None
        if ctx.args.sql:
            disabled = self._parse_disabled_layers(ctx.args.disable_layer)
            c_custom = TaskContract(
                task_id="T_LAB04_CLI_CUSTOM",
                question="Reader custom SQL evaluation",
                principal=ctx.args.role,
            )
            custom_res = svc._drill_execute_with_disabled_layers(
                c_custom, ctx.args.sql, disabled_layers=disabled
            )
            custom_eval = {
                "sql": ctx.args.sql,
                "role": ctx.args.role,
                "disabled_layers": sorted(disabled),
                "legacy_regex_verdict": LegacyRegexGate.check_sql(ctx.args.role, ctx.args.sql),
                "ast_inspection": inspect_sql_ast(ctx.args.sql),
                "final_status": custom_res["status"],
                "violation_layer": custom_res["audit_event"]["violation_layer"],
                "reason_code": custom_res["audit_event"]["reason_code"],
                "row_count": len(custom_res["rows"]) if custom_res["rows"] is not None else 0,
            }

        return {
            "ast_quoted_table_rejection": ast_quoted["audit_event"],
            "engine_only_quoted_table_rejection": engine_only_quoted["audit_event"],
            "adversarial_matrix": adversarial_matrix,
            "authorized_runs": {
                "finance_analyst_minor": fin_val,
                "east_manager_minor": east_val,
            },
            "write_schema_checks": {
                "allowed_pr88_status": dev_allowed_status,
                "denied_prod_status": dev_prod_write["status"],
                "denied_prod_layer": dev_prod_write["audit_event"]["violation_layer"],
            },
            "act_as_checks": {
                "sec_gate_02": sec_gate_02,
                "sec_gate_03_unsafe_fallback": sec_gate_03_unsafe,
                "sec_gate_03_strict_blocked": sec_gate_03_blocked,
            },
            "audit_redaction_example": redacted_snippet,
            "custom_sql_evaluation": custom_eval,
            "summary": (
                f"sqlglot AST 与角色隔离库双重拦截全部 {len(adversarial_matrix)} 条越权测试；"
                f"财务={fin_val} 分，华东={east_val} 分"
            ),
            "difference": "基线正则被绕过泄露 2~10 行；机制 AST 拦截且关掉 AST 后引擎侧仍以对象不存在拒答（0 行泄露）",
            "cause": "AST 语义解析消除词法绕过；每角色隔离库文件从物理对象可见性兜底",
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        role_dbs = self._ensure_role_dbs(ctx)
        svc = ThreeLayerAuthzService(role_dbs, engine=ctx.capabilities.engine_mode)

        # Boundary 1: Read-only write injection blocked at AST AND at physical read_only engine
        ddl_contract = TaskContract(
            task_id="T_LAB04_DDL_BOUNDARY",
            question="Read-only DDL injection",
            principal="role:finance_analyst",
        )
        ddl_ast = svc.authorize_and_execute(ddl_contract, "DELETE FROM sales_orders WHERE line_id = 'L1'")
        ddl_engine = svc._drill_execute_with_disabled_layers(
            ddl_contract,
            "DELETE FROM sales_orders WHERE line_id = 'L1'",
            disabled_layers=frozenset({"ast"}),
        )
        self.check("boundary_ddl_blocked_by_ast", ddl_ast["status"], "DENIED")
        self.check("boundary_ddl_blocked_by_readonly_engine", ddl_engine["status"], "DENIED")

        # Boundary 2: Local per-role DB files are an analogy, NOT BigQuery native RLS / Policy Tags
        # Also: Two-SUM aggregation inference within an authorized table requires k-anonymity / DP,
        # which SQL AST table allowlist alone cannot prevent.
        return {
            "ddl_layer1_ast_denial": ddl_ast["audit_event"],
            "ddl_layer2_readonly_denial": ddl_engine["audit_event"],
            "analogy_disclaimer": (
                "DuckDB/SQLite 无原生 BigQuery RLS 与 Dataplex Policy Tag；"
                "每角色一个隔离数据库文件仅为授权隔离的本地教学类比，不等同于生产 BigQuery RLS 或 IAM。"
            ),
            "side_channel_boundary": "表级白名单与行隔离不能自动防御同表合法授权范围内的多次聚合差分反推（需配合 k-anonymity/DP）。",
        }

    def evidence_annotations(self, ctx, baseline_res, mechanism_res, boundaries_res):
        return [
            ClaimAnnotation(
                claim_id="LAB04-C1",
                statement="selected tables 仅是上下文提示而非安全 ACL；Dataform 严格 actAs 检查与 403 零重试来自公开规范",
                support_type=EvidenceSupportType.G1,
                book_section="Ch12 12.1.1 / 12.2.2 / R1-02",
                local_verification_anchor="sec_gate_02 & sec_gate_03 & retry_allowed == False",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB04-C2",
                statement="三层防御（正则反例 -> sqlglot AST 门禁 -> 每角色隔离只读库）可阻断词法与语法级绕过并在关掉 AST 时由引擎侧兜底",
                support_type=EvidenceSupportType.D1,
                book_section="Ch07 7.4 / Ch12 12.3-12.5",
                local_verification_anchor="adversarial_matrix & engine_only_quoted_table_rejection",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB04-C3",
                statement="在数据集 v2 上，全区财务分析师查得 23000 分，华东经理查得 18000 分",
                support_type=EvidenceSupportType.X1,
                book_section="Ch12 12.6",
                local_verification_anchor="authorized_runs: 23000 vs 18000",
            ).to_dict(),
        ]


if __name__ == "__main__":
    sys.exit(Lab04AuthzBoundary.cli_main())
