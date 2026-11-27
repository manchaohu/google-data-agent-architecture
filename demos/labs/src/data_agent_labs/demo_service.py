"""End-to-End Thin Service & Real L1-L6 Verification Pipeline (DEMO-01).

Revises v0.1 issues per LAB_PLAN Section 7.1:
- L1, L2, L3 perform real AST / job-control-plane checks (never hardcoded True).
- Authorization runs statically via AstPolicyGate (no duplicate SQL execution).
- Cross-process interruption uses os._exit(42) and recovers via LAB-01 WAL + jobs.get.
- Separates context_budget_chars from contract.sim_budget_tokens.
- Computes conclusions and L6 narrative dynamically from input seed_data so replacing
  the dataset (e.g. L4 refund = 3000) never crashes or returns stale text.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from .authz import ROLE_POLICIES, inspect_sql_ast
from .benchmarks import (
    canonical_sha256,
    compute_period_metrics,
    compute_qoq_breakdown,
    load_catalog_json,
    load_release_manifest,
    load_seed_json,
)
from .catalog_context import LocalCatalogContextGateway
from .contracts import (
    ReadinessState,
    ReleaseLineageStatus,
    TaskContract,
    TaskLifecycleStage,
    mark_simulated,
)
from .lab_base import ManagedSQLiteConnection
from .recovery import LocalBackendJobControlPlane, SQLiteTaskStateStore
from .revision_ledger import AppendOnlyRevisionLedger, FiveStateDataReadinessGate
from .stubs.demo_stub import NarrativeDraftStub
from .verified_queries import VerifiedQueryGateway, prepare_engine_params

_CAUSAL_PHRASE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("warehouse_stockout", re.compile(r"(仓库)?缺货")),
    ("competitor_price_cut", re.compile(r"竞品(降价|促销)?")),
    ("demand_shrink", re.compile(r"需求萎缩")),
    ("stockout_en", re.compile(r"\bstockout\b", re.IGNORECASE)),
    ("competitor_en", re.compile(r"\bcompetitor\b", re.IGNORECASE)),
)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？])\s*|(?<=[.!?;])\s+")


class AstPolicyGate:
    """Purely static AST authorization gate (zero SQL execution, eliminating duplicate runs)."""

    @staticmethod
    def check_sql(principal: str, sql_text: str) -> Dict[str, Any]:
        policy = ROLE_POLICIES.get(principal)
        if policy is None:
            return {
                "allowed": False,
                "reason_code": f"UNKNOWN_PRINCIPAL:{principal}",
                "violation_layer": "LAYER1_IDENTITY_GATE",
            }
        ast_info = inspect_sql_ast(sql_text)
        if not ast_info["parse_ok"]:
            return {
                "allowed": False,
                "reason_code": "AST_PARSE_REJECTED",
                "violation_layer": "LAYER1_AST_SYNTAX_GATE",
            }
        if ast_info["multi_statement"]:
            return {
                "allowed": False,
                "reason_code": "MULTI_STATEMENT_FORBIDDEN",
                "violation_layer": "LAYER1_AST_READONLY_GATE",
            }
        if ast_info.get("table_functions") or ast_info.get("has_empty_table_node"):
            return {
                "allowed": False,
                "reason_code": "TABLE_FUNCTION_OR_EMPTY_TABLE_FORBIDDEN",
                "violation_layer": "LAYER1_AST_TABLE_FUNCTION_GATE",
            }
        if ast_info["is_write_or_export"] or not ast_info["is_read_only"]:
            if not policy["allow_write"]:
                return {
                    "allowed": False,
                    "reason_code": "WRITE_OR_EXPORT_FORBIDDEN_IN_READONLY_TASK",
                    "violation_layer": "LAYER1_AST_READONLY_GATE",
                }
        allowed_tables = set(policy["allowed_tables"])
        unauthorized = sorted(set(ast_info["referenced_tables"]) - allowed_tables)
        if unauthorized:
            return {
                "allowed": False,
                "reason_code": f"ACCESS_DENIED_TABLE:{','.join(unauthorized)}",
                "violation_layer": "LAYER1_AST_TABLE_ACL_GATE",
            }
        return {
            "allowed": True,
            "reason_code": "AST_POLICY_AUTHORIZED",
            "violation_layer": "LAYER1_AST_POLICY_GATE",
            "referenced_tables": sorted(ast_info["referenced_tables"]),
            "rls_region": policy.get("rls_region"),
        }


def verify_l1_contract_alignment(
    sql_text: str,
    allowed_tables: Set[str],
    *,
    require_paid_filter: bool = True,
    require_date_window: bool = True,
) -> Dict[str, Any]:
    """L1: Real AST verification of table scope, read-only mode, date window, and status predicate."""
    ast_info = inspect_sql_ast(sql_text)
    if not ast_info["parse_ok"] or not ast_info["is_read_only"]:
        return {
            "l1_passed": False,
            "reason": "L1_PARSE_OR_WRITE_VIOLATION",
            "ast_info": ast_info,
        }

    refs = set(ast_info["referenced_tables"])
    disallowed = sorted(refs - allowed_tables)
    if disallowed:
        return {
            "l1_passed": False,
            "reason": f"L1_TABLE_OUT_OF_CONTRACT:{','.join(disallowed)}",
            "referenced_tables": sorted(refs),
        }

    from sqlglot import exp
    import sqlglot

    tree = sqlglot.parse_one(sql_text, read=ast_info["dialect"] if ast_info["dialect"] != "generic" else None)
    where_sql = " ".join(w.sql() for w in tree.find_all(exp.Where)).lower()
    has_paid_filter = "status" in where_sql and "paid" in where_sql
    has_date_window = "sale_date" in where_sql and ">=" in where_sql and "<" in where_sql

    if require_paid_filter and not has_paid_filter:
        return {"l1_passed": False, "reason": "L1_MISSING_PAID_STATUS_FILTER"}
    if require_date_window and not has_date_window:
        return {"l1_passed": False, "reason": "L1_MISSING_HALF_OPEN_DATE_WINDOW"}

    return {
        "l1_passed": True,
        "reason": "L1_CONTRACT_AND_SCOPE_VERIFIED",
        "referenced_tables": sorted(refs),
        "has_paid_filter": has_paid_filter,
        "has_date_window": has_date_window,
    }


def verify_l2_pre_agg_and_precision(sql_text: str) -> Dict[str, Any]:
    """L2: Real AST check verifying 1:N sales_refunds is pre-aggregated by line_id before JOIN."""
    ast_info = inspect_sql_ast(sql_text)
    if not ast_info["parse_ok"]:
        return {"l2_passed": False, "reason": "L2_SQL_PARSE_FAILED"}

    from sqlglot import exp
    import sqlglot

    tree = sqlglot.parse_one(sql_text, read=ast_info["dialect"] if ast_info["dialect"] != "generic" else None)
    refs = set(ast_info["referenced_tables"])

    preagg_checked: Optional[bool] = None
    if "sales_refunds" in refs and "sales_orders" in refs:
        # Check that sales_refunds is aggregated inside a CTE or subquery with GROUP BY line_id
        preagg_ok = False
        for scope_node in list(tree.find_all(exp.CTE)) + list(tree.find_all(exp.Subquery)):
            scope_tables = {t.name.lower() for t in scope_node.find_all(exp.Table) if t.name}
            if "sales_refunds" in scope_tables:
                grp = scope_node.find(exp.Group)
                if grp is not None and "line_id" in grp.sql().lower():
                    preagg_ok = True
                    break
        preagg_checked = preagg_ok
        if not preagg_ok:
            return {
                "l2_passed": False,
                "reason": "L2_UNPREAGGREGATED_FANOUT_JOIN",
                "referenced_tables": sorted(refs),
            }

    # Check outer projection aliases/columns enforce _minor precision and disallow float division
    proj_names = [e.alias_or_name.lower() for e in getattr(tree, "expressions", []) if e.alias_or_name]
    has_minor_output = any(name.endswith("_minor") for name in proj_names)
    has_float_div = any(
        isinstance(div.expression, exp.Literal) and "." in str(div.expression.this)
        for expr in getattr(tree, "expressions", [])
        for div in expr.find_all(exp.Div)
    )
    uses_minor_unit = has_minor_output and not has_float_div
    if not uses_minor_unit:
        return {
            "l2_passed": False,
            "reason": "L2_MISSING_MINOR_UNIT_COLUMN",
            "projection_names": proj_names,
            "has_float_div": has_float_div,
        }

    return {
        "l2_passed": True,
        "reason": "L2_PRE_AGG_AND_MINOR_PRECISION_VERIFIED",
        "refund_preaggregated": preagg_checked,
        "uses_minor_unit": uses_minor_unit,
    }


def verify_l3_job_and_completeness(
    job_meta: Optional[Dict[str, Any]],
    query_results: Optional[Dict[str, Any]],
    expected_sql_text: str,
    *,
    max_rows_limit: int = 1000,
) -> Dict[str, Any]:
    """L3: Real control-plane verification via jobs_get & jobs_get_query_results."""
    if not job_meta or not query_results:
        return {"l3_passed": False, "reason": "L3_MISSING_JOB_RECEIPT"}
    if job_meta.get("state") != "DONE" or job_meta.get("error_detail") is not None:
        return {"l3_passed": False, "reason": f"L3_JOB_NOT_DONE:{job_meta.get('state')}"}
    if not query_results.get("jobComplete"):
        return {"l3_passed": False, "reason": "L3_QUERY_NOT_COMPLETE"}

    expected_hash = canonical_sha256({"sql": " ".join(expected_sql_text.split())})
    if job_meta.get("sql_ast_sha256") != expected_hash:
        return {"l3_passed": False, "reason": "L3_SQL_DIGEST_MISMATCH"}

    returned_rows = len(query_results.get("rows", []))
    total_rows = int(query_results.get("totalRows", 0))
    if returned_rows != total_rows:
        return {
            "l3_passed": False,
            "reason": f"L3_RESULT_TRUNCATED:returned={returned_rows}!=total={total_rows}",
        }
    if total_rows >= max_rows_limit:
        return {
            "l3_passed": False,
            "reason": f"L3_ROW_LIMIT_EXCEEDED:{total_rows}>={max_rows_limit}",
        }

    return {
        "l3_passed": True,
        "reason": "L3_JOB_DONE_AND_UNTRUNCATED",
        "job_id": job_meta.get("job_id"),
        "returned_rows": returned_rows,
        "total_rows": total_rows,
        "sql_ast_sha256": job_meta.get("sql_ast_sha256"),
    }


def post_process_qoq_l5(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """L5: Deterministic Python post-processing with union zero-fill, zero-base guard, and conservation."""
    q2_map: Dict[str, int] = {}
    q3_map: Dict[str, int] = {}
    for r in rows:
        pid = str(r["product_id"])
        if r["quarter"] in ("Q2", "基期"):
            q2_map[pid] = int(r["net_minor"])
        else:
            q3_map[pid] = int(r["net_minor"])

    all_products = sorted(set(q2_map.keys()) | set(q3_map.keys()))
    breakdown: Dict[str, Dict[str, Any]] = {}
    sum_q2 = 0
    sum_q3 = 0
    sum_prod_deltas = 0

    for pid in all_products:
        v2 = q2_map.get(pid, 0)
        v3 = q3_map.get(pid, 0)
        d = v3 - v2
        sum_q2 += v2
        sum_q3 += v3
        sum_prod_deltas += d
        if v2 == 0:
            pct_str = "N/A_ZERO_BASE"
        else:
            pct = (Decimal(d) / Decimal(v2)) * Decimal("100")
            pct_str = f"{pct.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}%"
        breakdown[pid] = {
            "q2_net_minor": v2,
            "q3_net_minor": v3,
            "delta_minor": d,
            "qoq_pct": pct_str,
        }

    total_delta = sum_q3 - sum_q2
    conservation_ok = sum_prod_deltas == total_delta
    if sum_q2 == 0:
        total_pct = "N/A_ZERO_BASE"
    else:
        pct_val = (Decimal(total_delta) / Decimal(sum_q2)) * Decimal("100")
        total_pct = f"{pct_val.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}%"

    return {
        "q2_total_net_minor": sum_q2,
        "q3_total_net_minor": sum_q3,
        "total_delta_minor": total_delta,
        "total_qoq_pct": total_pct,
        "product_contributions": breakdown,
        "l5_conservation_passed": conservation_ok,
    }


def verify_l6_narrative(draft_text: str, derived: Dict[str, Any]) -> Dict[str, Any]:
    """L6: Numeric fidelity check + causal-claim stripping directly on generated text (R1-05)."""
    # 1. Strip any sentence containing unverified external causal phrases
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(draft_text.strip()) if s.strip()]
    kept: List[str] = []
    stripped_claims: List[str] = []
    followup_hypotheses: List[str] = []

    for sent in sentences:
        matched_tags = [tag for tag, pat in _CAUSAL_PHRASE_PATTERNS if pat.search(sent)]
        if matched_tags:
            stripped_claims.append(f"STRIPPED_R1_05({','.join(matched_tags)}): {sent}")
            followup_hypotheses.append(
                f"待验证假设（需补充库存与竞品价格数据后核实）：{sent}"
            )
        else:
            kept.append(sent)

    clean_text = " ".join(kept)

    # 2. Verify numeric fidelity against derived dict (zero drift between numbers in text & derived)
    expected_minor_tokens = {
        str(int(derived["q2_total_net_minor"])),
        str(int(derived["q3_total_net_minor"])),
    }
    found_minor_tokens = set(re.findall(r"(\d+)\s*分", clean_text))
    found_pct_tokens = re.findall(r"([+-]?\d+\.\d{2}%)", clean_text)
    numeric_fidelity_ok = (
        expected_minor_tokens.issubset(found_minor_tokens)
        and str(derived["total_qoq_pct"]) in found_pct_tokens
    )

    return {
        "l6_passed": numeric_fidelity_ok,
        "numeric_fidelity_passed": numeric_fidelity_ok,
        "verified_narrative": clean_text,
        "stripped_unverified_causal_claims": stripped_claims,
        "followup_questions": followup_hypotheses,
    }


class DataAgentThinService:
    """End-to-end thin service coordinating all 6 planes cleanly without double SQL execution."""

    def __init__(
        self,
        state_db_path: str,
        warehouse_db_path: str,
        *,
        seed_data: Optional[Dict[str, Any]] = None,
        catalog_data: Optional[Dict[str, Any]] = None,
        manifest_data: Optional[Dict[str, Any]] = None,
        engine: str = "auto",
    ) -> None:
        self.state_db_path = state_db_path
        self.warehouse_db_path = warehouse_db_path
        self.engine = engine

        self.seed = seed_data if seed_data is not None else load_seed_json()
        self.catalog = catalog_data if catalog_data is not None else load_catalog_json()
        self.manifest = manifest_data if manifest_data is not None else load_release_manifest()

        self.task_store = SQLiteTaskStateStore(state_db_path)
        self.job_cp = LocalBackendJobControlPlane(state_db_path, warehouse_db_path, engine=engine)
        self.ctx_gateway = LocalCatalogContextGateway(self.catalog)
        self.vq_gateway = VerifiedQueryGateway(self.catalog, self.manifest)
        self.rev_ledger = AppendOnlyRevisionLedger(state_db_path)
        self._init_service_runs_table()

    def _connect(self) -> ManagedSQLiteConnection:
        return ManagedSQLiteConnection(self.state_db_path)

    def _init_service_runs_table(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS service_runs (
                    run_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    lifecycle_stage TEXT NOT NULL,
                    release_status TEXT NOT NULL,
                    context_version TEXT,
                    job_id TEXT,
                    result_json TEXT,
                    evidence_pack_json TEXT
                )
                """
            )

    def _save_run_record(
        self,
        run_id: str,
        task_id: str,
        stage: TaskLifecycleStage,
        release_status: ReleaseLineageStatus,
        context_version: Optional[str],
        job_id: Optional[str],
        result_obj: Optional[Dict[str, Any]],
        evidence_obj: Dict[str, Any],
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO service_runs (
                    run_id, task_id, lifecycle_stage, release_status,
                    context_version, job_id, result_json, evidence_pack_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    lifecycle_stage = excluded.lifecycle_stage,
                    release_status = excluded.release_status,
                    context_version = excluded.context_version,
                    job_id = excluded.job_id,
                    result_json = excluded.result_json,
                    evidence_pack_json = excluded.evidence_pack_json
                """,
                (
                    run_id,
                    task_id,
                    stage.value,
                    release_status.value,
                    context_version,
                    job_id,
                    json.dumps(result_obj, ensure_ascii=False) if result_obj else None,
                    json.dumps(evidence_obj, ensure_ascii=False),
                ),
            )

    def prepare_qoq_execution_plan(
        self,
        contract: TaskContract,
        *,
        caller_permissions: Sequence[str],
        context_budget_chars: int = 4000,
        override_sql: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Run Context Supply, Verified Query Compile, Static AST Authz, and L1/L2 AST checks (0 SQL runs)."""
        ctx = self.ctx_gateway.lookup_governed_context(
            context_set_name="finance-cs",
            caller_permissions=caller_permissions,
            context_budget_chars=context_budget_chars,
            all_schema_fields=False,
            include_join_links=True,
        )
        if ctx["status"] != "READY_GOVERNED_CONTEXT":
            return {
                "ready": False,
                "stage": TaskLifecycleStage(ctx["stage"]),
                "context_gate": ctx,
                "context_version": ctx.get("context_version"),
            }

        if override_sql is not None:
            sql_to_run = override_sql
            sql_params: List[Any] = []
        else:
            vq_gate = self.vq_gateway.validate_and_compile(
                contract,
                "vq_net_sales_qoq_v2",
                contract_params={
                    "base_start": "2026-04-01",
                    "split_date": "2026-07-01",
                    "curr_end": contract.end_date,
                },
                # Service enforces principal RLS scope explicitly when role requires it
                apply_principal_scope=True,
            )
            if "compiled_sql" not in vq_gate:
                return {
                    "ready": False,
                    "stage": TaskLifecycleStage.FAILED_SEMANTICS,
                    "vq_gate": vq_gate,
                    "context_version": ctx["context_version"],
                }
            sql_to_run = vq_gate["compiled_sql"]
            sql_params = prepare_engine_params(vq_gate["param_specs"], self.engine)

        # Static AST Policy Gate ONLY (no duplicate SQL execution!)
        authz_check = AstPolicyGate.check_sql(contract.principal, sql_to_run)
        if not authz_check["allowed"]:
            return {
                "ready": False,
                "stage": TaskLifecycleStage.REJECTED_POLICY,
                "authz_check": authz_check,
                "context_version": ctx["context_version"],
            }

        allowed_tables = set(ROLE_POLICIES[contract.principal]["allowed_tables"])
        l1 = verify_l1_contract_alignment(
            sql_to_run,
            allowed_tables,
            require_paid_filter=(override_sql is None),
            require_date_window=(override_sql is None),
        )
        l2 = verify_l2_pre_agg_and_precision(sql_to_run)
        if not l1["l1_passed"] or not l2["l2_passed"]:
            return {
                "ready": False,
                "stage": TaskLifecycleStage.FAILED_SEMANTICS,
                "l1_result": l1,
                "l2_result": l2,
                "context_version": ctx["context_version"],
            }

        return {
            "ready": True,
            "context_gate": ctx,
            "context_version": ctx["context_version"],
            "sql": sql_to_run,
            "sql_params": sql_params,
            "authz_check": authz_check,
            "l1_result": l1,
            "l2_result": l2,
        }

    def submit_task(
        self,
        run_id: str,
        contract: TaskContract,
        caller_permissions: Sequence[str],
        *,
        context_budget_chars: int = 4000,
        snapshot_id: str = "S1",
        override_sql: Optional[str] = None,
        include_unverified_causal_draft: bool = True,
    ) -> Dict[str, Any]:
        """Service Operation 1: Execute full governed pipeline with strictly 1 backend SQL call."""
        plan = self.prepare_qoq_execution_plan(
            contract,
            caller_permissions=caller_permissions,
            context_budget_chars=context_budget_chars,
            override_sql=override_sql,
        )
        if not plan["ready"]:
            stage = plan["stage"]
            if stage == TaskLifecycleStage.REJECTED_POLICY:
                self.task_store.save_task_plan(
                    contract, [{"step": "AUTHZ_DENIED"}], TaskLifecycleStage.REJECTED_POLICY
                )
            self._save_run_record(
                run_id,
                contract.task_id,
                stage,
                ReleaseLineageStatus.UNRELEASED,
                plan.get("context_version"),
                None,
                None,
                {"run_id": run_id, **plan},
            )
            return self.get_run_status(run_id)

        planned_job_id = f"job_{contract.task_id}_rev{contract.revision_no}"
        self.task_store.save_task_plan(
            contract,
            [{"step": "EXECUTE_QOQ_SQL", "planned_job_id": planned_job_id}],
            TaskLifecycleStage.RUNNING,
            active_attempt_id=run_id,
        )
        self.task_store.register_attempt_wal(
            attempt_id=run_id,
            task_id=contract.task_id,
            revision_no=contract.revision_no,
            planned_job_id=planned_job_id,
            status="WAL_REGISTERED",
        )
        self._save_run_record(
            run_id,
            contract.task_id,
            TaskLifecycleStage.RUNNING,
            ReleaseLineageStatus.UNRELEASED,
            plan["context_version"],
            planned_job_id,
            None,
            {"run_id": run_id, "planned_job_id": planned_job_id},
        )
        self.job_cp.submit_or_execute_job(
            job_id=planned_job_id,
            task_id=contract.task_id,
            attempt_id=run_id,
            sql_text=plan["sql"],
            sql_params=plan["sql_params"],
            allow_duplicate_without_idempotency=False,
        )

        return self._complete_verification_and_publish(
            run_id=run_id,
            contract=contract,
            context_version=plan["context_version"],
            context_budget_chars=context_budget_chars,
            planned_job_id=planned_job_id,
            expected_sql=plan["sql"],
            l1_result=plan["l1_result"],
            l2_result=plan["l2_result"],
            snapshot_id=snapshot_id,
            reconciled_from_recovery=False,
            include_unverified_causal_draft=include_unverified_causal_draft,
        )

    def recover_interrupted_run(
        self,
        run_id: str,
        contract: TaskContract,
        *,
        expected_sql: str,
        context_version: Optional[str] = None,
        context_budget_chars: int = 4000,
        snapshot_id: str = "S1",
        include_unverified_causal_draft: bool = True,
    ) -> Dict[str, Any]:
        """Reconcile an abruptly crashed cross-process worker via jobs.get BEFORE marking reconciled."""
        summary = self.task_store.get_task_summary(contract.task_id, revision_no=contract.revision_no)
        attempt_rec = next((a for a in summary["attempts"] if a["attempt_id"] == run_id), None)
        if attempt_rec is None or not attempt_rec["planned_job_id"]:
            raise RuntimeError(f"Missing WAL attempt or planned_job_id for {run_id}")

        resolved_context_version = context_version
        if resolved_context_version is None:
            with self._connect() as conn:
                existing_row = conn.execute(
                    "SELECT context_version FROM service_runs WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
            if existing_row and existing_row["context_version"]:
                resolved_context_version = str(existing_row["context_version"])
        if not resolved_context_version:
            raise ValueError(f"Missing persisted context_version for interrupted run {run_id}")

        planned_job_id = attempt_rec["planned_job_id"]
        # M-7: Inspect backend job state FIRST before marking attempt reconciled
        job_meta = self.job_cp.jobs_get(planned_job_id)
        q_res = self.job_cp.jobs_get_query_results(planned_job_id)
        if job_meta is None or job_meta.get("state") != "DONE" or not (q_res and q_res.get("jobComplete")):
            self.task_store.update_attempt(
                run_id,
                status="RECOVERY_JOB_NOT_DONE",
                reconciled=False,
                error_detail=f"backend_state={job_meta.get('state') if job_meta else 'MISSING'}",
            )
            self.task_store.update_task_stage(
                contract.task_id,
                TaskLifecycleStage.FAILED_SEMANTICS,
                revision_no=contract.revision_no,
            )
            self._save_run_record(
                run_id,
                contract.task_id,
                TaskLifecycleStage.FAILED_SEMANTICS,
                ReleaseLineageStatus.UNRELEASED,
                resolved_context_version,
                planned_job_id,
                None,
                {"run_id": run_id, "planned_job_id": planned_job_id, "job_meta": job_meta},
            )
            return self.get_run_status(run_id)

        l1 = verify_l1_contract_alignment(
            expected_sql,
            set(ROLE_POLICIES[contract.principal]["allowed_tables"]),
        )
        l2 = verify_l2_pre_agg_and_precision(expected_sql)
        self.task_store.update_attempt(run_id, status="RECONCILED_FROM_BACKEND_DONE", reconciled=True)

        return self._complete_verification_and_publish(
            run_id=run_id,
            contract=contract,
            context_version=resolved_context_version,
            context_budget_chars=context_budget_chars,
            planned_job_id=planned_job_id,
            expected_sql=expected_sql,
            l1_result=l1,
            l2_result=l2,
            snapshot_id=snapshot_id,
            reconciled_from_recovery=True,
            include_unverified_causal_draft=include_unverified_causal_draft,
        )

    def _complete_verification_and_publish(
        self,
        *,
        run_id: str,
        contract: TaskContract,
        context_version: str,
        context_budget_chars: int,
        planned_job_id: str,
        expected_sql: str,
        l1_result: Dict[str, Any],
        l2_result: Dict[str, Any],
        snapshot_id: str,
        reconciled_from_recovery: bool,
        include_unverified_causal_draft: bool,
    ) -> Dict[str, Any]:
        job_meta = self.job_cp.jobs_get(planned_job_id)
        q_res = self.job_cp.jobs_get_query_results(planned_job_id)
        l3_result = verify_l3_job_and_completeness(job_meta, q_res, expected_sql)

        snap_meta = self.seed["snapshots"][snapshot_id]
        l4_readiness = FiveStateDataReadinessGate.evaluate(
            contract, snapshot_id, snap_meta, catalog_data=self.catalog
        )

        raw_rows = q_res["rows"] if q_res else []
        derived = post_process_qoq_l5(raw_rows)

        # Dynamic oracle computed directly from loaded seed_data (supports swapped datasets!)
        refund_key = {"S0": "refund_events_s0", "S1": "refund_events_s1", "S2": "refund_events_s2"}[
            snapshot_id
        ]
        rls_region = ROLE_POLICIES[contract.principal]["rls_region"]
        orders_scoped = [
            o
            for o in self.seed["sales_orders"]
            if rls_region is None or o.get("region") == rls_region
        ]
        oracle_qoq = compute_qoq_breakdown(orders_scoped, self.seed[refund_key])
        oracle_match = (
            derived["q2_total_net_minor"] == oracle_qoq["q2_net_minor"]
            and derived["q3_total_net_minor"] == oracle_qoq["q3_net_minor"]
            and derived["total_delta_minor"] == oracle_qoq["delta_minor"]
        )

        # Generate conclusion dynamically from derived numbers & strip causal speculation in L6
        draft_stub = NarrativeDraftStub.draft_qoq_narrative(
            derived, include_unverified_causal=include_unverified_causal_draft
        )
        l6_result = verify_l6_narrative(draft_stub["decision"]["draft_text"], derived)
        derived["l6_verified_narrative"] = l6_result["verified_narrative"]
        derived["l6_stripped_unverified_causal_claims"] = l6_result[
            "stripped_unverified_causal_claims"
        ]
        derived["followup_questions"] = l6_result["followup_questions"]

        all_gates_ok = (
            l1_result["l1_passed"]
            and l2_result["l2_passed"]
            and l3_result["l3_passed"]
            and derived["l5_conservation_passed"]
            and oracle_match
            and l6_result["l6_passed"]
        )

        if not all_gates_ok or l4_readiness["readiness_state"] in (
            ReadinessState.REVIEW_REQUIRED.value,
            ReadinessState.UNKNOWN.value,
            ReadinessState.EVIDENCE_MISMATCH.value,
        ):
            stage = TaskLifecycleStage.FAILED_SEMANTICS
            release_status = ReleaseLineageStatus.UNRELEASED
        elif l4_readiness["readiness_state"] == ReadinessState.INCOMPLETE.value:
            stage = TaskLifecycleStage.COMPLETED
            release_status = ReleaseLineageStatus(l4_readiness["target_lineage_status"])
        else:
            stage = TaskLifecycleStage.COMPLETED
            release_status = ReleaseLineageStatus.FORMAL_RELEASED

        snap_sha = canonical_sha256(
            {"orders": self.seed["sales_orders"], "refunds": self.seed[refund_key]}
        )

        evidence_pack: Dict[str, Any] = {
            "run_id": run_id,
            "task_id": contract.task_id,
            "context_version": context_version,
            "semantic_release_id": contract.semantic_release_id,
            "snapshot_id": snapshot_id,
            "snapshot_sha256": snap_sha,
            "job_id": planned_job_id,
            "reconciled_from_recovery": reconciled_from_recovery,
            "physical_tool_calls": self.job_cp.count_physical_executions(contract.task_id),
            "budget_separation": {
                "context_budget_chars": context_budget_chars,
                "sim_budget_tokens": mark_simulated("sim_budget_tokens", contract.sim_budget_tokens, unit="tokens"),
                "sim_budget_bytes": mark_simulated("sim_budget_bytes", contract.sim_budget_bytes, unit="bytes"),
            },
            "narrative_draft_stub": draft_stub,
            "readiness_gate": l4_readiness,
            "l1_l6_verification": {
                "l1_contract_alignment": l1_result,
                "l2_pre_agg_precision": l2_result,
                "l3_job_completeness": l3_result,
                "l4_readiness_state": l4_readiness["readiness_state"],
                "l5_conservation_passed": derived["l5_conservation_passed"],
                "l5_oracle_match": oracle_match,
                "l6_narrative_verification": l6_result,
            },
        }
        evidence_pack["evidence_pack_sha256"] = canonical_sha256(evidence_pack)

        if release_status in (
            ReleaseLineageStatus.FORMAL_RELEASED,
            ReleaseLineageStatus.PRELIMINARY_RELEASED,
        ):
            pub_rec, created_new = self.task_store.publish_once(
                task_id=contract.task_id,
                revision_no=contract.revision_no,
                job_id=planned_job_id,
                result_payload=derived,
                evidence_payload=evidence_pack,
                enforce_idempotency=True,
            )
            evidence_pack["publication_id"] = pub_rec["publication_id"]
            evidence_pack["created_new_publication"] = created_new
            evidence_pack["publication_count"] = self.task_store.get_task_summary(
                contract.task_id, revision_no=contract.revision_no
            )["publication_count"]
            self.rev_ledger.append_release(
                release_record_id=f"rev_{contract.task_id}_{run_id}_r{contract.revision_no}",
                task_id=contract.task_id,
                attempt_id=run_id,
                report_period=contract.report_period,
                analysis_basis=contract.analysis_basis,
                semantic_release_id=contract.semantic_release_id,
                definition_version=contract.definition_version,
                metric_id=contract.metric_id,
                snapshot_id=snapshot_id,
                snapshot_sha256=snap_sha,
                as_of_timestamp=snap_meta["as_of_timestamp"],
                readiness_evidence_id=snap_meta["readiness_evidence_id"],
                verification_status=(
                    "PASSED_PRELIMINARY"
                    if release_status == ReleaseLineageStatus.PRELIMINARY_RELEASED
                    else "PASSED_FORMAL"
                ),
                release_lineage_status=release_status.value,
                delivered_value_minor=derived["q3_total_net_minor"],
                result_digest=canonical_sha256(raw_rows),
                revision_reason_code="FORMAL_END_TO_END_DELIVERY",
                diff_evidence_ref="checks/demo01_qoq_verified",
            )
        else:
            evidence_pack["publication_id"] = None
            evidence_pack["created_new_publication"] = False
            evidence_pack["publication_count"] = self.task_store.get_task_summary(
                contract.task_id, revision_no=contract.revision_no
            )["publication_count"]

        self.task_store.update_task_stage(contract.task_id, stage, revision_no=contract.revision_no)
        self._save_run_record(
            run_id,
            contract.task_id,
            stage,
            release_status,
            context_version,
            planned_job_id,
            derived,
            evidence_pack,
        )
        return self.get_run_status(run_id)

    def get_run_status(self, run_id: str) -> Dict[str, Any]:
        """Service Operation 2: Query run status by `run_id`."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT run_id, task_id, lifecycle_stage, release_status, context_version, job_id "
                "FROM service_runs WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            if not row:
                raise KeyError(f"Run ID not found: {run_id}")
            return dict(row)

    def get_run_result_and_evidence(self, run_id: str) -> Dict[str, Any]:
        """Service Operation 3: Read verified result and evidence package by `run_id`."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM service_runs WHERE run_id = ?", (run_id,)).fetchone()
            if not row:
                raise KeyError(f"Run ID not found: {run_id}")
            return {
                "run_id": row["run_id"],
                "task_id": row["task_id"],
                "lifecycle_stage": row["lifecycle_stage"],
                "release_status": row["release_status"],
                "context_version": row["context_version"],
                "job_id": row["job_id"],
                "result": json.loads(row["result_json"]) if row["result_json"] else None,
                "evidence_pack": json.loads(row["evidence_pack_json"]),
            }
