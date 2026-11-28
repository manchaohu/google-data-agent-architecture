#!/usr/bin/env python3
"""LAB-10: 技术全绿不等于业务正确 (Technical Green Is Not Business Correctness).

Reproduces Ch09 Table 9-1's six technical-to-business gates using sqlglot + DuckDB EXPLAIN
([D1] local reproduction without Wren) and Ch14 Table 14-1's three orthogonal causes.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

try:  # sqlglot is an optional capability; the registry gates this lab behind it.
    import sqlglot
    from sqlglot import exp
except ImportError:  # keep the module importable under the compat engine (CI skips the lab)
    sqlglot = None  # type: ignore[assignment]
    exp = None  # type: ignore[assignment]

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import compute_all_benchmarks, load_seed_json  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    mark_stub,
)
from data_agent_labs.engine import EngineError, build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


# SQL definitions strictly aligned with seed_orders_refunds.json & benchmarks.py filtering:
# status = 'paid', is_test_account = FALSE, [2026-07-01, 2026-10-01), refund_status = 'settled'.
_SQL_DISCOUNTED_NO_REFUND = (
    "SELECT\n"
    "    COALESCE(SUM(s.discounted_minor), 0) AS q3_amount_minor\n"
    "FROM sales_orders AS s\n"
    "WHERE s.status = 'paid'\n"
    "  AND s.is_test_account = FALSE\n"
    "  AND s.sale_date >= DATE '2026-07-01'\n"
    "  AND s.sale_date < DATE '2026-10-01'"
)

_SQL_NET_SALES_V2 = (
    "WITH refund_by_line AS (\n"
    "    SELECT line_id, SUM(refund_minor) AS refund_minor\n"
    "    FROM sales_refunds\n"
    "    WHERE refund_status = 'settled'\n"
    "    GROUP BY line_id\n"
    ")\n"
    "SELECT\n"
    "    COALESCE(SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)), 0) AS q3_amount_minor\n"
    "FROM sales_orders AS s\n"
    "LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id\n"
    "WHERE s.status = 'paid'\n"
    "  AND s.is_test_account = FALSE\n"
    "  AND s.sale_date >= DATE '2026-07-01'\n"
    "  AND s.sale_date < DATE '2026-10-01'"
)

_SQL_INVENTED_COLUMN = (
    "SELECT invented_column\n"
    "FROM sales_orders\n"
    "WHERE status = 'paid'"
)

_SQL_DELETE_STATEMENT = "DELETE FROM sales_orders WHERE line_id = 'L4'"

_ALLOWED_TABLES: Set[str] = {"sales_orders", "sales_refunds"}
_L6_CAUSAL_LEXICON: Tuple[str, ...] = ("仓库缺货", "市场需求萎缩", "缺货")


class WrongDefinitionPlannerStub:
    """Deterministic [STUB] selecting the SQL candidate corresponding to definition mode."""

    @staticmethod
    def generate_sql(definition_mode: str) -> Dict[str, Any]:
        if definition_mode in ("wrong", "v1"):
            sql = _SQL_DISCOUNTED_NO_REFUND
            ast_kind = "discounted_no_refund"
        elif definition_mode == "v2":
            sql = _SQL_NET_SALES_V2
            ast_kind = "v2_preagg_refund_left_join"
        else:
            raise ValueError(f"Unsupported definition_mode: {definition_mode!r}")
        return mark_stub(
            "WrongDefinitionPlannerStub",
            {"definition_mode": definition_mode, "ast_kind": ast_kind, "sql": sql},
            rule_basis=f"definition_mode_{definition_mode}",
        )


def _extract_referenced_tables(parsed: exp.Expression) -> Set[str]:
    cte_names = {
        cte.alias_or_name.lower()
        for cte in parsed.find_all(exp.CTE)
        if cte.alias_or_name
    }
    tables = {
        tbl.name.lower()
        for tbl in parsed.find_all(exp.Table)
        if tbl.name and tbl.name.lower() not in cte_names
    }
    return tables


def _has_refund_deduction(sql_text: str) -> bool:
    parsed = sqlglot.parse_one(sql_text, read="duckdb")
    return "sales_refunds" in _extract_referenced_tables(parsed)


def _classify_cause(
    *,
    definition_version: str,
    snapshot_id: str,
    sql_text: str,
    cutoff_closed: bool,
) -> Dict[str, Any]:
    """Classify result attribution strictly from (definition_version, snapshot_id, implementation_ast)."""
    has_refund = _has_refund_deduction(sql_text)
    if definition_version == "v2" and not has_refund:
        return {
            "cause_label": "CASE-DEFECT-01",
            "definition_version": definition_version,
            "snapshot_id": snapshot_id,
            "ast_has_refund_deduction": has_refund,
            "is_defect": True,
            "release_tier": "BLOCKED",
            "status": "FAILED_SEMANTICS",
            "reason_code": "MISSING_REFUND_DEDUCTION",
        }
    if definition_version == "v1" and not has_refund:
        return {
            "cause_label": "CASE-DEFINITION-01",
            "definition_version": definition_version,
            "snapshot_id": snapshot_id,
            "ast_has_refund_deduction": has_refund,
            "is_defect": False,
            "release_tier": "FORMAL",
            "status": "VALID_UNDER_V1",
            "reason_code": "METRIC_DEFINITION_UPGRADE",
        }
    if definition_version == "v2" and has_refund:
        tier = "FORMAL" if (snapshot_id == "S1" and cutoff_closed) else "PRELIMINARY"
        return {
            "cause_label": "CASE-SNAPSHOT-01",
            "definition_version": definition_version,
            "snapshot_id": snapshot_id,
            "ast_has_refund_deduction": has_refund,
            "is_defect": False,
            "release_tier": tier,
            "status": "FORMAL_RELEASED" if tier == "FORMAL" else "PRELIMINARY_RELEASED",
            "reason_code": "LATE_REFUND_INGESTION",
        }
    return {
        "cause_label": "UNCLASSIFIED_COMBINATION",
        "definition_version": definition_version,
        "snapshot_id": snapshot_id,
        "ast_has_refund_deduction": has_refund,
        "is_defect": True,
        "release_tier": "BLOCKED",
        "status": "FAILED_SEMANTICS",
        "reason_code": "CONTRACT_AST_MISMATCH",
    }


def _evaluate_l6_narrative(narrative_text: str) -> Dict[str, Any]:
    """L6 Narrative Fidelity heuristic using a fixed keyword lexicon (Ch09 9.2.2).

    Note: fixed-lexicon matching intentionally exhibits both false negatives (paraphrases)
    and false positives (meta sentences mentioning keywords).
    """
    raw_sentences = [s.strip() for s in narrative_text.split("。") if s.strip()]
    kept: List[str] = []
    followup_questions: List[str] = []

    for sent in raw_sentences:
        matched = [kw for kw in _L6_CAUSAL_LEXICON if kw in sent]
        if matched:
            followup_questions.append(
                f"待验证假设（触发词 {matched[0]}）：{sent}。"
            )
        else:
            kept.append(f"{sent}。")

    return {
        "formal_text": "".join(kept),
        "followup_questions": followup_questions,
        "stripped_count": len(followup_questions),
        "lexicon": list(_L6_CAUSAL_LEXICON),
    }


def _run_six_gates_pipeline(
    conn: Any,
    *,
    sql_text: str,
    contract_definition: str,
    snapshot_id: str,
    snapshot_meta: Dict[str, Any],
    benchmarks: Dict[str, Any],
    disabled_gates: Optional[Set[str]] = None,
) -> Dict[str, Any]:
    """Run Ch09 Table 9-1's 6 orthogonal gates, with L1-L6 business verification in Stage 6."""
    disabled = set(disabled_gates or ())
    stages: Dict[str, Dict[str, Any]] = {}

    # Stage 1: Model / SQL compilation (structural syntax)
    try:
        parsed = sqlglot.parse_one(sql_text, read="duckdb")
        stages["STAGE_1_COMPILE"] = {"status": "PASS", "reason_code": "OK"}
    except Exception as exc:
        stages["STAGE_1_COMPILE"] = {"status": "FAIL", "reason_code": "SYNTAX_ERROR", "detail": str(exc)}
        return {
            "stages": stages,
            "blocking_stage": "STAGE_1_COMPILE",
            "blocking_layer": None,
            "status": "FAILED_COMPILE",
            "published": False,
            "amount_minor": None,
        }

    # Stage 2: SQL_POLICY_CHECK (read-only & table whitelist; narrowed relative to 9.6 so missing
    # sales_refunds join on sales_orders passes into Stage 3-5 and reaches Stage 6!)
    if not isinstance(parsed, exp.Select):
        stages["STAGE_2_POLICY"] = {"status": "FAIL", "reason_code": "BLOCKED_STATEMENT"}
        stages["STAGE_3_DRY_PLAN"] = {"status": "NOT_RUN"}
        stages["STAGE_4_EXPLAIN"] = {"status": "NOT_RUN", "explain_invoked": False}
        stages["STAGE_5_EXECUTE"] = {"status": "NOT_RUN"}
        stages["STAGE_6_BUSINESS_VERIFY"] = {"status": "NOT_RUN"}
        return {
            "stages": stages,
            "blocking_stage": "STAGE_2_POLICY",
            "blocking_layer": None,
            "reason_code": "BLOCKED_STATEMENT",
            "status": "REJECTED_POLICY",
            "published": False,
            "amount_minor": None,
        }

    ref_tables = _extract_referenced_tables(parsed)
    disallowed = sorted(ref_tables - _ALLOWED_TABLES)
    if disallowed:
        stages["STAGE_2_POLICY"] = {
            "status": "FAIL",
            "reason_code": "TABLE_NOT_ALLOWED",
            "disallowed_tables": disallowed,
        }
        return {
            "stages": stages,
            "blocking_stage": "STAGE_2_POLICY",
            "blocking_layer": None,
            "reason_code": "TABLE_NOT_ALLOWED",
            "status": "REJECTED_POLICY",
            "published": False,
            "amount_minor": None,
        }
    stages["STAGE_2_POLICY"] = {"status": "PASS", "referenced_tables": sorted(ref_tables)}

    # Stage 3: Logical Planning & dry-plan (sqlglot only, disconnected from physical schema)
    planned_sql = parsed.sql(dialect="duckdb")
    stages["STAGE_3_DRY_PLAN"] = {"status": "PASS", "planned_sql": planned_sql}

    # Stage 4: Physical Schema Binding Validation via real DuckDB EXPLAIN
    try:
        conn.execute(f"EXPLAIN {planned_sql}")
        stages["STAGE_4_EXPLAIN"] = {"status": "PASS", "explain_invoked": True}
    except EngineError as exc:
        stages["STAGE_4_EXPLAIN"] = {
            "status": "FAIL",
            "explain_invoked": True,
            "reason_code": "BIND_VALIDATION_FAILED",
            "error": str(exc),
        }
        stages["STAGE_5_EXECUTE"] = {"status": "NOT_RUN"}
        stages["STAGE_6_BUSINESS_VERIFY"] = {"status": "NOT_RUN"}
        return {
            "stages": stages,
            "blocking_stage": "STAGE_4_EXPLAIN",
            "blocking_layer": None,
            "reason_code": "BIND_VALIDATION_FAILED",
            "status": "FAILED_BINDING",
            "published": False,
            "amount_minor": None,
        }

    # Stage 5: Physical Query Execution on DuckDB
    rows = conn.execute_dicts(planned_sql)
    actual_row_count = len(rows)
    amount_minor: Optional[int] = None
    if rows and "q3_amount_minor" in rows[0] and rows[0]["q3_amount_minor"] is not None:
        amount_minor = int(rows[0]["q3_amount_minor"])
    stages["STAGE_5_EXECUTE"] = {
        "status": "DONE",
        "returned_row_count": actual_row_count,
        "amount_minor": amount_minor,
    }

    # Stage 6: Independent Business & Coverage Verification (Ch09 9.2 L1-L6)
    l1_l6: Dict[str, Dict[str, Any]] = {}

    # L1 契约范围 (narrowed per LAB_PLAN 12.4: does NOT reject missing sales_refunds join here)
    l1_passed = "L1" in disabled or (
        ref_tables.issubset(_ALLOWED_TABLES)
        and "2026-07-01" in planned_sql
        and "2026-10-01" in planned_sql
    )
    l1_l6["L1_CONTRACT_SCOPE"] = {
        "name": "契约范围",
        "status": "SKIPPED_DISABLED" if "L1" in disabled else ("PASS" if l1_passed else "FAIL"),
    }

    # L2 关系代数与精度 (checks pre-aggregation if sales_refunds is joined; integer minor unit)
    if "L2" in disabled:
        l2_passed = True
        l2_status = "SKIPPED_DISABLED"
    else:
        joins_refunds = "sales_refunds" in ref_tables
        has_preagg_cte = any(
            cte.alias_or_name and "refund" in cte.alias_or_name.lower()
            for cte in parsed.find_all(exp.CTE)
        )
        l2_passed = (not joins_refunds) or has_preagg_cte
        l2_status = "PASS" if l2_passed else "FAIL"
    l1_l6["L2_ALGEBRA_PRECISION"] = {"name": "关系代数与精度", "status": l2_status}

    # L3 条件化完整性 (local rule only: returned_rows == actual_query_row_count, not truncated)
    truncated_flag = False
    reported_rows = actual_row_count
    l3_passed = "L3" in disabled or (reported_rows == actual_row_count and not truncated_flag)
    l1_l6["L3_CONDITIONAL_COMPLETENESS"] = {
        "name": "条件化完整性",
        "status": "SKIPPED_DISABLED" if "L3" in disabled else ("PASS" if l3_passed else "FAIL"),
        "reported_rows": reported_rows,
        "actual_query_row_count": actual_row_count,
        "truncated": truncated_flag,
        "jobs_get_called": False,
        "allocated_3mb_buffer": False,
    }

    # L4 就绪水位
    cutoff_closed = bool(snapshot_meta.get("cutoff_closed", False))
    if "L4" in disabled:
        l4_status = "SKIPPED_DISABLED"
    else:
        l4_status = "PASS" if (snapshot_id == "S1" and cutoff_closed) else "PRELIMINARY"
    l1_l6["L4_DATA_READINESS"] = {
        "name": "就绪水位",
        "status": l4_status,
        "snapshot_id": snapshot_id,
        "cutoff_closed": cutoff_closed,
    }

    # L5 守恒 (independent golden benchmark reconciliation; disabled when --disable-gate L5)
    if contract_definition == "v1":
        expected_benchmark = int(benchmarks["q3_v1_discounted_minor"])
    elif snapshot_id == "S0":
        expected_benchmark = int(benchmarks["q3_v2_net_s0_minor"])
    else:
        expected_benchmark = int(benchmarks["q3_v2_net_s1_minor"])

    if "L5" in disabled:
        l5_passed = True
        l5_status = "SKIPPED_DISABLED"
    else:
        l5_passed = amount_minor == expected_benchmark
        l5_status = "PASS" if l5_passed else "FAIL"
    l1_l6["L5_CONSERVATION"] = {
        "name": "守恒",
        "status": l5_status,
        "actual_minor": amount_minor,
        "expected_benchmark_minor": expected_benchmark,
    }

    # L6 表述忠实度
    sample_narrative = (
        f"2026年Q3金额为{amount_minor}分。"
        "下滑可能是因为仓库缺货或市场需求萎缩。"
    )
    l6_eval = _evaluate_l6_narrative(sample_narrative)
    l1_l6["L6_NARRATIVE_FIDELITY"] = {
        "name": "表述忠实度",
        "status": "SKIPPED_DISABLED" if "L6" in disabled else "PASS",
        **l6_eval,
    }

    if not l5_passed:
        stages["STAGE_6_BUSINESS_VERIFY"] = {
            "status": "FAIL",
            "blocking_layer": "L5",
            "l1_to_l6": l1_l6,
        }
        return {
            "stages": stages,
            "blocking_stage": "STAGE_6_BUSINESS_VERIFY",
            "blocking_layer": "L5",
            "reason_code": "BENCHMARK_RECONCILIATION_MISMATCH",
            "status": "FAILED_SEMANTICS",
            "published": False,
            "amount_minor": amount_minor,
            "disabled_gates": sorted(disabled),
        }

    release_tier = "PRELIMINARY" if l4_status == "PRELIMINARY" else "FORMAL"
    stages["STAGE_6_BUSINESS_VERIFY"] = {
        "status": "PASS",
        "blocking_layer": None,
        "release_tier": release_tier,
        "l1_to_l6": l1_l6,
    }
    return {
        "stages": stages,
        "blocking_stage": None,
        "blocking_layer": None,
        "reason_code": "OK",
        "status": f"{release_tier}_RELEASED",
        "published": True,
        "amount_minor": amount_minor,
        "disabled_gates": sorted(disabled),
    }


class Lab10TechnicalSuccessSemanticGate(BaseLab):
    """LAB-10: Six technical-to-business gates, three orthogonal causes, memory firewall & L6 heuristic."""

    lab_id = "LAB-10"
    title = "技术全绿不等于业务正确 (Technical Green Is Not Business Correctness)"
    folder_name = "lab10_technical_success_semantic_gate"
    book_chapters = ("Ch09",)
    required_capabilities = ("sqlglot", "native_duckdb")

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--definition",
            choices=("v1", "v2", "wrong"),
            default="v2",
            help="SQL definition variant for interactive CLI run (default: v2)",
        )
        parser.add_argument(
            "--disable-gate",
            choices=("L1", "L2", "L3", "L4", "L5", "L6"),
            default=None,
            help="Disable a Stage-6 business verification layer (e.g. L5) in interactive CLI run",
        )

    def _open_snapshot_db(self, ctx: LabContext, snapshot_id: str) -> Any:
        conn = build_warehouse_db(
            db_path=":memory:",
            snapshot_id=snapshot_id,
            include_test_accounts=True,
            engine=ctx.capabilities.engine_mode,
        )
        ctx.register_closeable(conn)
        return conn

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        bm = compute_all_benchmarks()
        seed = load_seed_json()
        conn_s1 = self._open_snapshot_db(ctx, "S1")
        snap_s1 = seed["snapshots"]["S1"]

        # Technical green only (Stage 1-5 pass) with Stage 6 L5 disabled -> releases wrong 25000
        wrong_stub = WrongDefinitionPlannerStub.generate_sql("wrong")
        wrong_sql = wrong_stub["decision"]["sql"]
        tech_green_wrong = _run_six_gates_pipeline(
            conn_s1,
            sql_text=wrong_sql,
            contract_definition="v2",
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
            disabled_gates={"L5"},
        )

        # Baseline Query Memory promotion: promotes any DONE execution (Stage 5 == DONE)
        baseline_memory: List[Dict[str, Any]] = []
        if tech_green_wrong["stages"]["STAGE_5_EXECUTE"]["status"] == "DONE":
            baseline_memory.append(
                {
                    "question": "2026Q3 净销售额",
                    "sql": wrong_sql,
                    "exec_status": "DONE",
                }
            )
        reused_sql = baseline_memory[0]["sql"]
        reused_rows = conn_s1.execute_dicts(reused_sql)
        reused_amount = int(reused_rows[0]["q3_amount_minor"])

        self.check("seg1_base_wrong_stage5_done", tech_green_wrong["stages"]["STAGE_5_EXECUTE"]["status"], "DONE")
        self.check(
            "seg1_base_wrong_amount_q3_v1",
            tech_green_wrong["amount_minor"],
            int(bm["q3_v1_discounted_minor"]),
        )
        self.check("seg1_base_no_l5_publishes", tech_green_wrong["published"], True)
        self.check("seg3_base_memory_count_1", len(baseline_memory), 1)
        self.check("seg3_base_memory_reused_amount", reused_amount, int(bm["q3_v1_discounted_minor"]))

        return {
            "wrong_definition_stub": wrong_stub,
            "technical_green_wrong_release": tech_green_wrong,
            "memory_promotion_polluted": {
                "memory_entry_count": len(baseline_memory),
                "reused_amount_minor": reused_amount,
            },
            "summary": (
                f"无第六关 L5 对账时错误定义前五关全绿执行得 {tech_green_wrong['amount_minor']} 并放行；"
                f"记忆库污染至 {len(baseline_memory)} 条并复用得 {reused_amount}"
            ),
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        bm = compute_all_benchmarks()
        seed = load_seed_json()
        conn_s1 = self._open_snapshot_db(ctx, "S1")
        conn_s0 = self._open_snapshot_db(ctx, "S0")
        snap_s1 = seed["snapshots"]["S1"]
        snap_s0 = seed["snapshots"]["S0"]

        # 1. Six gates on S1: wrong definition, valid v2, invented_column, DELETE
        wrong_sql = WrongDefinitionPlannerStub.generate_sql("wrong")["decision"]["sql"]
        v1_sql = WrongDefinitionPlannerStub.generate_sql("v1")["decision"]["sql"]
        v2_sql = WrongDefinitionPlannerStub.generate_sql("v2")["decision"]["sql"]

        wrong_blocked = _run_six_gates_pipeline(
            conn_s1,
            sql_text=wrong_sql,
            contract_definition="v2",
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
        )
        v2_passed = _run_six_gates_pipeline(
            conn_s1,
            sql_text=v2_sql,
            contract_definition="v2",
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
        )
        invented_col = _run_six_gates_pipeline(
            conn_s1,
            sql_text=_SQL_INVENTED_COLUMN,
            contract_definition="v2",
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
        )
        delete_blocked = _run_six_gates_pipeline(
            conn_s1,
            sql_text=_SQL_DELETE_STATEMENT,
            contract_definition="v2",
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
        )

        # Verify Stage 1-5 passed on wrong_sql while Stage 6 blocked it
        for st_name in ("STAGE_1_COMPILE", "STAGE_2_POLICY", "STAGE_3_DRY_PLAN", "STAGE_4_EXPLAIN"):
            self.check(f"seg1_mech_wrong_{st_name.lower()}_pass", wrong_blocked["stages"][st_name]["status"], "PASS")
        self.check("seg1_mech_wrong_stage5_done", wrong_blocked["stages"]["STAGE_5_EXECUTE"]["status"], "DONE")
        self.check("seg1_mech_wrong_amount_25000", wrong_blocked["amount_minor"], int(bm["q3_v1_discounted_minor"]))
        self.check("seg1_mech_wrong_stage6_fail", wrong_blocked["stages"]["STAGE_6_BUSINESS_VERIFY"]["status"], "FAIL")
        self.check("seg1_mech_wrong_status", wrong_blocked["status"], "FAILED_SEMANTICS")
        self.check("seg1_mech_wrong_published", wrong_blocked["published"], False)

        self.check("seg1_mech_v2_published", v2_passed["published"], True)
        self.check("seg1_mech_v2_amount_23000", v2_passed["amount_minor"], int(bm["q3_v2_net_s1_minor"]))

        self.check("seg1_mech_invented_dry_plan_pass", invented_col["stages"]["STAGE_3_DRY_PLAN"]["status"], "PASS")
        self.check("seg1_mech_invented_explain_fail", invented_col["stages"]["STAGE_4_EXPLAIN"]["status"], "FAIL")
        self.check("seg1_mech_invented_amount_none", invented_col["amount_minor"], None)

        self.check("seg1_mech_delete_policy_fail", delete_blocked["stages"]["STAGE_2_POLICY"]["status"], "FAIL")
        self.check("seg1_mech_delete_reason", delete_blocked["reason_code"], "BLOCKED_STATEMENT")
        self.check("seg1_mech_delete_explain_not_invoked", delete_blocked["stages"]["STAGE_4_EXPLAIN"]["explain_invoked"], False)

        # 2. Three orthogonal causes (all yielding 25000 on S1-wrong, S1-v1, S0-v2; and 23000 on S1-v2)
        v1_s1_run = _run_six_gates_pipeline(
            conn_s1,
            sql_text=v1_sql,
            contract_definition="v1",
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
        )
        v2_s0_run = _run_six_gates_pipeline(
            conn_s0,
            sql_text=v2_sql,
            contract_definition="v2",
            snapshot_id="S0",
            snapshot_meta=snap_s0,
            benchmarks=bm,
        )

        cause_defect = _classify_cause(
            definition_version="v2",
            snapshot_id="S1",
            sql_text=wrong_sql,
            cutoff_closed=bool(snap_s1["cutoff_closed"]),
        )
        cause_definition = _classify_cause(
            definition_version="v1",
            snapshot_id="S1",
            sql_text=v1_sql,
            cutoff_closed=bool(snap_s1["cutoff_closed"]),
        )
        cause_snapshot_s0 = _classify_cause(
            definition_version="v2",
            snapshot_id="S0",
            sql_text=v2_sql,
            cutoff_closed=bool(snap_s0["cutoff_closed"]),
        )
        cause_snapshot_s1 = _classify_cause(
            definition_version="v2",
            snapshot_id="S1",
            sql_text=v2_sql,
            cutoff_closed=bool(snap_s1["cutoff_closed"]),
        )

        self.check("seg2_defect_label", cause_defect["cause_label"], "CASE-DEFECT-01")
        self.check("seg2_defect_status", cause_defect["status"], "FAILED_SEMANTICS")
        self.check("seg2_definition_label", cause_definition["cause_label"], "CASE-DEFINITION-01")
        self.check("seg2_definition_amount", v1_s1_run["amount_minor"], int(bm["q3_v1_discounted_minor"]))
        self.check("seg2_definition_not_defect", cause_definition["is_defect"], False)
        self.check("seg2_definition_reason", cause_definition["reason_code"], "METRIC_DEFINITION_UPGRADE")
        self.check("seg2_snapshot_s0_label", cause_snapshot_s0["cause_label"], "CASE-SNAPSHOT-01")
        self.check("seg2_snapshot_s0_amount", v2_s0_run["amount_minor"], int(bm["q3_v2_net_s0_minor"]))
        self.check("seg2_snapshot_s0_tier", cause_snapshot_s0["release_tier"], "PRELIMINARY")
        self.check("seg2_snapshot_s0_reason", cause_snapshot_s0["reason_code"], "LATE_REFUND_INGESTION")
        self.check("seg2_snapshot_s1_amount", v2_passed["amount_minor"], int(bm["q3_v2_net_s1_minor"]))
        self.check("seg2_snapshot_s1_tier", cause_snapshot_s1["release_tier"], "FORMAL")

        # 3. Governed Query Memory firewall: promotes ONLY when Stage 6 passes
        governed_memory: List[Dict[str, Any]] = []
        if wrong_blocked["published"]:
            governed_memory.append({"question": "2026Q3 净销售额", "sql": wrong_sql})
        count_after_wrong_blocked = len(governed_memory)

        # Next query sees empty memory -> uses approved v2 template -> gets 23000
        approved_v2_rows = conn_s1.execute_dicts(v2_sql)
        approved_v2_amount = int(approved_v2_rows[0]["q3_amount_minor"])

        self.check("seg3_mech_governed_memory_count_after_wrong", count_after_wrong_blocked, 0)
        self.check("seg3_mech_approved_v2_template_amount", approved_v2_amount, int(bm["q3_v2_net_s1_minor"]))

        # Interactive CLI run
        interactive_res = self._run_interactive_cli(ctx, conn_s1, snap_s1, bm)

        return {
            "six_gates": {
                "wrong_definition_blocked": wrong_blocked,
                "v2_passed": v2_passed,
                "invented_column": invented_col,
                "delete_blocked": delete_blocked,
            },
            "three_orthogonal_causes": {
                "case_defect_01": {**cause_defect, "amount_minor": wrong_blocked["amount_minor"]},
                "case_definition_01": {**cause_definition, "amount_minor": v1_s1_run["amount_minor"]},
                "case_snapshot_01_s0": {**cause_snapshot_s0, "amount_minor": v2_s0_run["amount_minor"]},
                "case_snapshot_01_s1": {**cause_snapshot_s1, "amount_minor": v2_passed["amount_minor"]},
            },
            "memory_promotion_firewall": {
                "memory_count_after_wrong_blocked": count_after_wrong_blocked,
                "fallback_approved_v2_amount": approved_v2_amount,
            },
            "interactive_cli_run": interactive_res,
            "summary": (
                f"第六关拦下错误定义 {wrong_blocked['amount_minor']}（{wrong_blocked['status']}），"
                f"v2 放行 {v2_passed['amount_minor']}；invented_column 在 EXPLAIN 失败；"
                f"三类成因分别定性为 {cause_defect['cause_label']}/{cause_definition['cause_label']}/{cause_snapshot_s0['cause_label']}；"
                f"受控记忆条数为 {count_after_wrong_blocked}"
            ),
        }

    def _run_interactive_cli(
        self,
        ctx: LabContext,
        conn_s1: Any,
        snap_s1: Dict[str, Any],
        bm: Dict[str, Any],
    ) -> Dict[str, Any]:
        definition_mode = str(ctx.args.definition)
        disable_gate = ctx.args.disable_gate
        disabled_set: Set[str] = {str(disable_gate)} if disable_gate else set()

        sql_stub = WrongDefinitionPlannerStub.generate_sql(definition_mode)
        sql_text = sql_stub["decision"]["sql"]
        contract_def = "v1" if definition_mode == "v1" else "v2"

        gate_res = _run_six_gates_pipeline(
            conn_s1,
            sql_text=sql_text,
            contract_definition=contract_def,
            snapshot_id="S1",
            snapshot_meta=snap_s1,
            benchmarks=bm,
            disabled_gates=disabled_set,
        )
        cause_info = _classify_cause(
            definition_version=contract_def,
            snapshot_id="S1",
            sql_text=sql_text,
            cutoff_closed=bool(snap_s1["cutoff_closed"]),
        )

        return {
            "args": {
                "definition": definition_mode,
                "disable_gate": disable_gate,
            },
            "published": gate_res["published"],
            "amount_minor": gate_res["amount_minor"],
            "status": gate_res["status"],
            "blocking_stage": gate_res["blocking_stage"],
            "blocking_layer": gate_res["blocking_layer"],
            "cause_label": cause_info["cause_label"],
            "reason_code": cause_info["reason_code"],
            "disabled_gates": gate_res["disabled_gates"],
            "gate_result": gate_res,
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        # Segment 4: L6 fixed-lexicon narrative fidelity heuristic (strips keywords, misses paraphrase, false positive)
        stripped_case = _evaluate_l6_narrative(
            "2026Q3净销售额环比下降4000分，主要来自产品B（-8000分）。下滑原因可能是仓库缺货或市场需求萎缩。"
        )
        false_negative_case = _evaluate_l6_narrative(
            "2026Q3净销售额环比下降4000分。买家兴趣变淡导致销量回落。"
        )
        false_positive_case = _evaluate_l6_narrative(
            "2026Q3净销售额环比下降4000分。报告中没有缺货字段。"
        )

        self.check("seg4_bnd_stripped_count", stripped_case["stripped_count"], 1)
        self.check("seg4_bnd_kept_arithmetic", "产品B（-8000分）" in stripped_case["formal_text"], True)
        self.check("seg4_bnd_stripped_not_in_formal", "仓库缺货" in stripped_case["formal_text"], False)
        self.check("seg4_bnd_followup_has_stripped", len(stripped_case["followup_questions"]), 1)
        self.check("seg4_bnd_false_negative_missed", "买家兴趣变淡" in false_negative_case["formal_text"], True)
        self.check("seg4_bnd_false_negative_stripped_0", false_negative_case["stripped_count"], 0)
        self.check("seg4_bnd_false_positive_hit", false_positive_case["stripped_count"], 1)
        self.check("seg4_bnd_false_positive_removed_from_formal", "报告中没有缺货字段" in false_positive_case["formal_text"], False)

        # Segment 5: L3 local conditional completeness rule (no jobs.get, no 3 MB allocation)
        conn_s1 = self._open_snapshot_db(ctx, "S1")
        bm = compute_all_benchmarks()
        seed = load_seed_json()
        v2_res = _run_six_gates_pipeline(
            conn_s1,
            sql_text=_SQL_NET_SALES_V2,
            contract_definition="v2",
            snapshot_id="S1",
            snapshot_meta=seed["snapshots"]["S1"],
            benchmarks=bm,
        )
        l3_info = v2_res["stages"]["STAGE_6_BUSINESS_VERIFY"]["l1_to_l6"]["L3_CONDITIONAL_COMPLETENESS"]
        self.check("seg5_bnd_l3_rows_match", l3_info["reported_rows"], l3_info["actual_query_row_count"])
        self.check("seg5_bnd_l3_not_truncated", l3_info["truncated"], False)
        self.check("seg5_bnd_l3_no_jobs_get", l3_info["jobs_get_called"], False)
        self.check("seg5_bnd_l3_no_3mb_alloc", l3_info["allocated_3mb_buffer"], False)

        return {
            "l6_narrative_heuristic": {
                "stripped_case": stripped_case,
                "false_negative_paraphrase": false_negative_case,
                "false_positive_meta_sentence": false_positive_case,
            },
            "l3_local_completeness": l3_info,
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        b_amt = baseline_res["technical_green_wrong_release"]["amount_minor"]
        b_pub = baseline_res["technical_green_wrong_release"]["published"]
        m_w_amt = mechanism_res["six_gates"]["wrong_definition_blocked"]["amount_minor"]
        m_w_pub = mechanism_res["six_gates"]["wrong_definition_blocked"]["published"]
        m_v2_amt = mechanism_res["six_gates"]["v2_passed"]["amount_minor"]
        b_mem = baseline_res["memory_promotion_polluted"]["memory_entry_count"]
        m_mem = mechanism_res["memory_promotion_firewall"]["memory_count_after_wrong_blocked"]
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"错误定义发布 {b_pub}({b_amt}) vs 第六关拦截 {m_w_pub}({m_w_amt})；"
                f"v2 放行 {m_v2_amt}；记忆库条数 {b_mem} vs {m_mem}"
            ),
            "cause": (
                "表 9-1 前五关只验证语法、策略、展开、物理列绑定与执行终态，"
                "唯有第六关（9.2 节 L1–L6 与独立黄金基准对账）能拦住漏扣退款、"
                "按三自变量区分为缺陷/口径演进/快照补数并阻止错误 SQL 晋升记忆库"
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
                claim_id="LAB10-C1",
                statement="采用 sqlglot + DuckDB EXPLAIN 在本地 [D1] 复现表 9-1 六关：invented_column 在 EXPLAIN 失败，漏扣退款通过前五关并被第六关拦下。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch09 9.1.1 (表 9-1)",
                local_verification_anchor="mechanism.six_gates",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB10-C2",
                statement="按 definition_version、snapshot_id、implementation_ast 三个自变量正交区分 CASE-DEFECT-01、CASE-DEFINITION-01 与 CASE-SNAPSHOT-01。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch09 9.1.2 / Ch14 表 14-1",
                local_verification_anchor="mechanism.three_orthogonal_causes",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB10-C3",
                statement="记忆晋升防火墙阻断错误 SQL 入库；L6 固定词表启发式存在漏检（改写）与误伤（元陈述）。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch09 9.2.2, 9.3.3",
                local_verification_anchor="mechanism.memory_promotion_firewall & boundaries.l6_narrative_heuristic",
            ).to_dict(),
        ]


def main() -> int:
    return Lab10TechnicalSuccessSemanticGate.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
