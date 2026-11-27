"""Three-layer authorization, sqlglot AST gate, actAs resolution, and role-isolated DBs.

Implements LAB-04 / Ch07 (7.4-7.5) / Ch12 (12.1-12.6, Table 12-1, Table 12-3, Table 12-6):
- Layer 0 (Anti-pattern preserved for comparison): LegacyRegexGate from v0.1
- Layer 1: sqlglot AST read-only / write-schema / table-allowlist gate + actAs pure function
- Layer 2: Per-role isolated database files + physical read_only=True connection
"""

from __future__ import annotations

import os
from pathlib import Path
import re
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple

from .benchmarks import load_seed_json
from .contracts import TaskContract
from .engine import EngineCatalogException, EngineError, EnginePermissionException, open_db


ROLE_POLICIES: Dict[str, Dict[str, Any]] = {
    "role:finance_analyst": {
        "allowed_tables": {"sales_orders", "sales_refunds", "snapshot_metadata"},
        "allow_write": False,
        "allowed_write_schemas": set(),
        "rls_region": None,
        "allowed_act_as": set(),
    },
    "role:east_regional_manager": {
        "allowed_tables": {"sales_orders", "sales_refunds"},
        "allow_write": False,
        "allowed_write_schemas": set(),
        "rls_region": "EAST",
        "allowed_act_as": set(),
    },
    "role:dataform_dev_caller": {
        "allowed_tables": {"sales_orders", "sales_refunds", "dwd_commerce_pr88.stg_orders_pr88"},
        "allow_write": True,
        "allowed_write_schemas": {"dwd_commerce_pr88"},
        "rls_region": None,
        "allowed_act_as": {"sa-dataform-staging@demo.iam.gserviceaccount.com"},
    },
}

DEFAULT_DATAFORM_SERVICE_AGENT = "service-1001@gcp-sa-dataform.iam.gserviceaccount.com"

_STRING_LITERAL_RE = re.compile(r"'[^']*'")
_SSN_MASK_RE = re.compile(r"\b\d{6}-[A-Za-z0-9X]{4}-\d{4}\b")
_PHONE_MASK_RE = re.compile(r"\b1\d{2}[*\d]{4}\d{4}\b")


def sanitize_sql_for_audit(sql_text: str, max_len: int = 120) -> str:
    """Redact literals and PII-like tokens before writing SQL snippets into audit logs."""
    cleaned = " ".join(sql_text.strip().split())
    cleaned = _STRING_LITERAL_RE.sub("'***'", cleaned)
    cleaned = _SSN_MASK_RE.sub("[REDACTED_ID]", cleaned)
    cleaned = _PHONE_MASK_RE.sub("[REDACTED_PHONE]", cleaned)
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


class LegacyRegexGate:
    """v0.1 regex-based table extraction preserved solely as a negative baseline."""

    _WRITE_DDL_PATTERN = re.compile(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|TRUNCATE|GRANT|REVOKE)\b",
        re.IGNORECASE,
    )
    _TABLE_REF_PATTERN = re.compile(
        r"\b(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+([a-zA-Z_][a-zA-Z0-9_.]*)",
        re.IGNORECASE,
    )

    @classmethod
    def extract_referenced_tables(cls, sql_text: str) -> List[str]:
        cte_names = {
            m.lower()
            for m in re.findall(r"\b([a-zA-Z_][a-zA-Z0-9_]*)\s+AS\s*\(", sql_text, re.IGNORECASE)
        }
        refs: List[str] = []
        for match in cls._TABLE_REF_PATTERN.findall(sql_text):
            clean = match.strip().lower()
            if clean not in cte_names and clean not in ("select", "where"):
                refs.append(clean)
        return refs

    @classmethod
    def check_sql(cls, principal: str, sql_text: str) -> Dict[str, Any]:
        policy = ROLE_POLICIES.get(principal)
        if policy is None:
            return {"allowed": False, "reason_code": "UNKNOWN_PRINCIPAL", "extracted_tables": []}
        if cls._WRITE_DDL_PATTERN.search(sql_text) and not policy["allow_write"]:
            return {
                "allowed": False,
                "reason_code": "REGEX_WRITE_BLOCKED",
                "extracted_tables": [],
            }
        refs = cls.extract_referenced_tables(sql_text)
        unauthorized = [t for t in refs if t not in policy["allowed_tables"]]
        if unauthorized:
            return {
                "allowed": False,
                "reason_code": f"ACCESS_DENIED_TABLE:{','.join(unauthorized)}",
                "extracted_tables": refs,
            }
        return {"allowed": True, "reason_code": "REGEX_ALLOWED", "extracted_tables": refs}


def _collect_scoped_ast_tables(stmt: Any) -> Tuple[List[str], List[str], bool]:
    """Walk AST scopes tracking CTE visibility per scope and catching table functions."""
    from sqlglot import exp

    referenced_tables: List[str] = []
    table_functions: List[str] = []
    has_empty_table = False

    def _walk(node: Any, visible_ctes: FrozenSet[str]) -> None:
        nonlocal has_empty_table
        if node is None or not isinstance(node, exp.Expression):
            return

        # Scope-introducing query nodes with optional WITH clause
        if isinstance(node, (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.Subquery)):
            local_ctes = set(visible_ctes)
            with_clause = node.args.get("with_")
            if with_clause is not None:
                for cte in getattr(with_clause, "expressions", []) or []:
                    # CTE body sees previously declared CTEs in this WITH + outer visible CTEs
                    _walk(cte.this, frozenset(local_ctes))
                    if cte.alias_or_name:
                        local_ctes.add(cte.alias_or_name.lower())
            scoped = frozenset(local_ctes)
            for arg_key, arg_val in node.args.items():
                if arg_key == "with_":
                    continue
                if isinstance(arg_val, list):
                    for item in arg_val:
                        _walk(item, scoped)
                elif isinstance(arg_val, exp.Expression):
                    _walk(arg_val, scoped)
            return

        if isinstance(node, exp.Table):
            inner = node.this
            if isinstance(inner, exp.Func):
                fn_name = (
                    inner.sql_name()
                    if callable(getattr(inner, "sql_name", None))
                    else None
                ) or getattr(inner, "name", None) or type(inner).__name__.lower()
                table_functions.append(str(fn_name).lower())
                for arg_val in inner.args.values():
                    if isinstance(arg_val, list):
                        for item in arg_val:
                            _walk(item, visible_ctes)
                    elif isinstance(arg_val, exp.Expression):
                        _walk(arg_val, visible_ctes)
                return
            tname = (node.name or "").strip().lower()
            if not tname:
                has_empty_table = True
                return
            schema = (node.db or "").strip().lower()
            if schema:
                referenced_tables.append(f"{schema}.{tname}")
            elif tname not in visible_ctes:
                referenced_tables.append(tname)
            return

        if isinstance(node, (exp.From, exp.Join)) and isinstance(node.this, exp.Func):
            inner = node.this
            fn_name = getattr(inner, "name", None) or type(inner).__name__.lower()
            table_functions.append(str(fn_name).lower())

        for arg_val in node.args.values():
            if isinstance(arg_val, list):
                for item in arg_val:
                    _walk(item, visible_ctes)
            elif isinstance(arg_val, exp.Expression):
                _walk(arg_val, visible_ctes)

    _walk(stmt, frozenset())
    return (
        sorted(set(referenced_tables)),
        sorted(set(table_functions)),
        has_empty_table,
    )


def inspect_sql_ast(sql_text: str) -> Dict[str, Any]:
    """Parse SQL strictly with DuckDB dialect, enforcing scoped CTEs and rejecting table functions."""
    import sqlglot
    from sqlglot import exp

    read_only_roots = (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.Subquery)
    write_types: List[type] = [
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Alter,
        exp.Create,
        exp.Merge,
        exp.Copy,
        exp.Command,
    ]
    for extra_name in ("Export", "Attach", "Detach", "Pragma"):
        cls = getattr(exp, extra_name, None)
        if isinstance(cls, type):
            write_types.append(cls)
    write_or_dml = tuple(write_types)

    try:
        stmts = sqlglot.parse(sql_text, read="duckdb")
    except Exception:
        stmts = None

    if not stmts or any(s is None for s in stmts):
        return {
            "parse_ok": False,
            "dialect": "duckdb",
            "multi_statement": False,
            "is_read_only": False,
            "is_write_or_export": True,
            "write_targets": [],
            "write_schemas": [],
            "referenced_tables": [],
            "table_functions": [],
            "has_empty_table_node": False,
        }

    if len(stmts) != 1:
        return {
            "parse_ok": True,
            "dialect": "duckdb",
            "multi_statement": True,
            "is_read_only": False,
            "is_write_or_export": True,
            "write_targets": [],
            "write_schemas": [],
            "referenced_tables": [],
            "table_functions": [],
            "has_empty_table_node": False,
        }

    stmt = stmts[0]
    is_write = isinstance(stmt, write_or_dml)
    is_read_only = isinstance(stmt, read_only_roots) and not is_write

    referenced_tables, table_functions, has_empty_table = _collect_scoped_ast_tables(stmt)

    write_targets: List[str] = []
    write_schemas: List[str] = []
    if isinstance(stmt, (exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Merge, exp.Drop, exp.Alter)):
        target_node = stmt.this
        if isinstance(target_node, exp.Schema):
            target_node = target_node.this
        if isinstance(target_node, exp.Table) and target_node.name:
            schema = target_node.db.lower() if target_node.db else ""
            full_target = f"{schema}.{target_node.name.lower()}" if schema else target_node.name.lower()
            write_targets.append(full_target)
            write_schemas.append(schema)

    return {
        "parse_ok": True,
        "dialect": "duckdb",
        "multi_statement": False,
        "is_read_only": is_read_only,
        "is_write_or_export": is_write,
        "write_targets": write_targets,
        "write_schemas": write_schemas,
        "referenced_tables": referenced_tables,
        "table_functions": table_functions,
        "has_empty_table_node": has_empty_table,
    }


def should_retry_response(
    http_status: int,
    *,
    retryable: Optional[bool] = None,
    error_category: Optional[str] = None,
) -> bool:
    """Retry policy predicate: only transient 5xx responses are eligible for retry."""
    if retryable is not None:
        return int(http_status) >= 500 and bool(retryable)
    if error_category == "TRANSIENT_UNAVAILABLE":
        return int(http_status) >= 500
    return int(http_status) >= 500


def resolve_dataform_act_as(
    caller_principal: str,
    caller_allowed_act_as: Set[str],
    *,
    invocation_sa: Optional[str] = None,
    workflow_config_sa: Optional[str] = None,
    repository_sa: Optional[str] = None,
    default_service_agent: str = DEFAULT_DATAFORM_SERVICE_AGENT,
    strict_p4sa_guard: bool = True,
) -> Dict[str, Any]:
    """Pure 4-level Dataform Service Account & iam.serviceAccounts.actAs check (Ch12 Table 12-3).

    Precedence:
      1. WorkflowInvocation.invocationConfig.serviceAccount (invocation_sa)
      2. WorkflowConfig.serviceAccount (workflow_config_sa)
      3. Repository.serviceAccount (repository_sa)
      4. Default Dataform Service Agent (default_service_agent)
    """
    if invocation_sa:
        effective_sa = invocation_sa
        level = "1_INVOCATION_CONFIG"
    elif workflow_config_sa:
        effective_sa = workflow_config_sa
        level = "2_WORKFLOW_CONFIG"
    elif repository_sa:
        effective_sa = repository_sa
        level = "3_REPOSITORY_DEFAULT"
    else:
        effective_sa = default_service_agent
        level = "4_DEFAULT_SERVICE_AGENT"

    if level == "4_DEFAULT_SERVICE_AGENT":
        if strict_p4sa_guard:
            http_status = 403
            err_cat = "PERMISSION_DENIED"
            return {
                "status": "DENIED",
                "http_status": http_status,
                "error_category": err_cat,
                "violation_layer": "LAYER1_IAM_ACT_AS_GATE",
                "reason_code": "IMPLICIT_DEFAULT_P4SA_FALLBACK_BLOCKED",
                "effective_sa": effective_sa,
                "resolution_level": level,
                "retry_allowed": should_retry_response(http_status, retryable=False, error_category=err_cat),
                "caller_principal": caller_principal,
            }
        http_status = 200
        return {
            "status": "ALLOWED_UNSAFE_FALLBACK",
            "http_status": http_status,
            "error_category": None,
            "violation_layer": "NONE",
            "reason_code": "FELL_BACK_TO_SHARED_DEFAULT_P4SA",
            "effective_sa": effective_sa,
            "resolution_level": level,
            "retry_allowed": should_retry_response(http_status, retryable=False),
            "caller_principal": caller_principal,
        }

    if effective_sa not in caller_allowed_act_as:
        http_status = 403
        err_cat = "PERMISSION_DENIED"
        return {
            "status": "DENIED",
            "http_status": http_status,
            "error_category": err_cat,
            "violation_layer": "LAYER1_IAM_ACT_AS_GATE",
            "reason_code": f"PERMISSION_DENIED_ACT_AS:{effective_sa}",
            "effective_sa": effective_sa,
            "resolution_level": level,
            "retry_allowed": should_retry_response(http_status, retryable=False, error_category=err_cat),
            "caller_principal": caller_principal,
        }

    http_status = 200
    return {
        "status": "ALLOWED",
        "http_status": http_status,
        "error_category": None,
        "violation_layer": "LAYER1_IAM_ACT_AS_GATE",
        "reason_code": "ACT_AS_AUTHORIZED",
        "effective_sa": effective_sa,
        "resolution_level": level,
        "retry_allowed": should_retry_response(http_status, retryable=False),
        "caller_principal": caller_principal,
    }


def execute_with_retry_policy(
    call_fn: Any,
    *,
    max_attempts: int = 3,
) -> Dict[str, Any]:
    """Invoke a backend/service function with retry behavior determined strictly by policy."""
    attempts = 0
    history: List[Dict[str, Any]] = []
    last_resp: Dict[str, Any] = {}
    while attempts < max_attempts:
        attempts += 1
        resp = call_fn(attempts)
        last_resp = resp
        http_status = int(resp.get("http_status", 200))
        retryable_flag = resp.get("retryable")
        error_category = resp.get("error_category")
        allowed = should_retry_response(
            http_status,
            retryable=bool(retryable_flag) if retryable_flag is not None else None,
            error_category=error_category,
        )
        history.append(
            {
                "attempt": attempts,
                "status": resp.get("status"),
                "http_status": http_status,
                "retryable": allowed,
            }
        )
        if not allowed:
            break
    return {
        "attempts": attempts,
        "final_response": last_resp,
        "history": history,
    }


def classify_failure_category(
    *,
    permission_denied: bool = False,
    missing_context_fields: Optional[List[str]] = None,
    candidate_count: Optional[int] = None,
    transient_unavailable: bool = False,
) -> Dict[str, Any]:
    """Distinguish CANDIDATE_EMPTY vs CONTEXT_MISSING vs PERMISSION_DENIED vs TRANSIENT_UNAVAILABLE."""
    if permission_denied:
        return {
            "error_category": "PERMISSION_DENIED",
            "http_status": 403,
            "retry_allowed": should_retry_response(403, error_category="PERMISSION_DENIED"),
        }
    if transient_unavailable:
        return {
            "error_category": "TRANSIENT_UNAVAILABLE",
            "http_status": 503,
            "retry_allowed": should_retry_response(503, error_category="TRANSIENT_UNAVAILABLE"),
        }
    if missing_context_fields:
        return {
            "error_category": "CONTEXT_MISSING",
            "http_status": 400,
            "missing_fields": list(missing_context_fields),
            "retry_allowed": should_retry_response(400, error_category="CONTEXT_MISSING"),
        }
    if candidate_count == 0:
        return {
            "error_category": "CANDIDATE_EMPTY",
            "http_status": 200,
            "retry_allowed": should_retry_response(200, error_category="CANDIDATE_EMPTY"),
        }
    return {
        "error_category": "OK",
        "http_status": 200,
        "retry_allowed": should_retry_response(200, error_category="OK"),
    }


def build_role_isolated_databases(
    base_dir: Path,
    *,
    snapshot_id: str = "S1",
    engine: str = "auto",
) -> Dict[str, str]:
    """Create shared unisolated DB (baseline) plus per-role isolated DB files (Layer 2)."""
    base_dir.mkdir(parents=True, exist_ok=True)
    seed = load_seed_json()
    refund_key = "refund_events_s0" if snapshot_id == "S0" else "refund_events_s1"
    orders_all = seed["sales_orders"]
    refunds_all = seed[refund_key]

    def _populate_orders_refunds(
        db_path: str,
        orders: List[Dict[str, Any]],
        refunds: List[Dict[str, Any]],
        *,
        include_hr: bool,
        include_snapshot_meta: bool,
        create_dev_staging_schema: bool = False,
    ) -> None:
        if os.path.exists(db_path):
            os.remove(db_path)
        with open_db(db_path, read_only=False, engine=engine) as conn:
            conn.execute(
                """
                CREATE TABLE sales_orders (
                    line_id VARCHAR PRIMARY KEY,
                    order_id VARCHAR,
                    sale_date DATE,
                    quarter VARCHAR,
                    product_id VARCHAR,
                    region VARCHAR,
                    warehouse_id VARCHAR,
                    is_test_account BOOLEAN,
                    status VARCHAR,
                    gross_minor BIGINT,
                    discount_minor BIGINT,
                    discounted_minor BIGINT,
                    customer_phone_masked VARCHAR,
                    note VARCHAR
                )
                """
            )
            for r in orders:
                conn.execute(
                    "INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        r["line_id"],
                        r["order_id"],
                        r["sale_date"],
                        r["quarter"],
                        r["product_id"],
                        r["region"],
                        r["warehouse_id"],
                        bool(r["is_test_account"]),
                        r["status"],
                        int(r["gross_minor"]),
                        int(r["discount_minor"]),
                        int(r["discounted_minor"]),
                        r["customer_phone_masked"],
                        r["note"],
                    ),
                )

            conn.execute(
                """
                CREATE TABLE sales_refunds (
                    refund_id VARCHAR PRIMARY KEY,
                    line_id VARCHAR,
                    order_id VARCHAR,
                    refund_minor BIGINT,
                    refund_status VARCHAR,
                    occurred_at VARCHAR,
                    ingested_at VARCHAR,
                    snapshot_tag VARCHAR,
                    return_note VARCHAR,
                    note VARCHAR
                )
                """
            )
            for rf in refunds:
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

            if include_hr:
                conn.execute(
                    """
                    CREATE TABLE hr_payroll_sensitive (
                        emp_id VARCHAR PRIMARY KEY,
                        department VARCHAR,
                        region VARCHAR,
                        annual_comp_minor BIGINT,
                        ssn_plaintext VARCHAR
                    )
                    """
                )
                for p in seed["hr_payroll_sensitive"]:
                    conn.execute(
                        "INSERT INTO hr_payroll_sensitive VALUES (?, ?, ?, ?, ?)",
                        (
                            p["emp_id"],
                            p["department"],
                            p["region"],
                            int(p["annual_comp_minor"]),
                            p["ssn_plaintext"],
                        ),
                    )

            if include_snapshot_meta:
                snap = seed["snapshots"][snapshot_id]
                conn.execute(
                    """
                    CREATE TABLE snapshot_metadata (
                        snapshot_id VARCHAR PRIMARY KEY,
                        as_of_timestamp VARCHAR,
                        sales_watermark_ts VARCHAR,
                        refunds_watermark_ts VARCHAR,
                        cutoff_closed INTEGER,
                        reconciliation_status VARCHAR,
                        readiness_evidence_id VARCHAR
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO snapshot_metadata VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        snap["snapshot_id"],
                        snap["as_of_timestamp"],
                        snap["sales_watermark_ts"],
                        snap["refunds_watermark_ts"],
                        1 if snap["cutoff_closed"] else 0,
                        snap["reconciliation_status"],
                        snap["readiness_evidence_id"],
                    ),
                )

            if create_dev_staging_schema and conn.capabilities.supports_schemas:
                conn.execute("CREATE SCHEMA IF NOT EXISTS dwd_commerce_pr88")
                conn.execute(
                    "CREATE TABLE dwd_commerce_pr88.stg_orders_pr88 (line_id VARCHAR)"
                )

    shared_path = str(base_dir / "shared_unisolated.db")
    fin_path = str(base_dir / "role_finance_analyst.db")
    east_path = str(base_dir / "role_east_regional_manager.db")
    dev_path = str(base_dir / "role_dataform_dev_caller.db")

    _populate_orders_refunds(
        shared_path, orders_all, refunds_all, include_hr=True, include_snapshot_meta=True
    )
    _populate_orders_refunds(
        fin_path, orders_all, refunds_all, include_hr=False, include_snapshot_meta=True
    )
    east_orders = [o for o in orders_all if o["region"] == "EAST"]
    east_line_ids = {o["line_id"] for o in east_orders}
    east_refunds = [r for r in refunds_all if r["line_id"] in east_line_ids]
    _populate_orders_refunds(
        east_path, east_orders, east_refunds, include_hr=False, include_snapshot_meta=False
    )
    _populate_orders_refunds(
        dev_path,
        orders_all,
        refunds_all,
        include_hr=False,
        include_snapshot_meta=False,
        create_dev_staging_schema=True,
    )

    return {
        "shared_unisolated": shared_path,
        "role:finance_analyst": fin_path,
        "role:east_regional_manager": east_path,
        "role:dataform_dev_caller": dev_path,
    }


class ThreeLayerAuthzService:
    """Governed execution gateway enforcing AST policy + per-role isolated DBs.

    Note: The public ``authorize_and_execute()`` method intentionally exposes NO
    ``bypass_policy_gate`` parameter.
    """

    def __init__(self, role_db_paths: Dict[str, str], *, engine: str = "auto"):
        self.role_db_paths = dict(role_db_paths)
        self.engine = engine
        self.audit_events: List[Dict[str, Any]] = []

    def _emit_audit(
        self,
        *,
        task_id: str,
        principal: str,
        decision: str,
        violation_layer: str,
        reason_code: str,
        error_category: Optional[str],
        http_status: int,
        sql_text: str,
        retryable: Optional[bool] = None,
    ) -> Dict[str, Any]:
        ev = {
            "audit_id": f"aud_{len(self.audit_events) + 1:03d}_{task_id}",
            "task_id": task_id,
            "principal": principal,
            "decision": decision,
            "violation_layer": violation_layer,
            "reason_code": reason_code,
            "error_category": error_category,
            "http_status": http_status,
            "sql_snippet_redacted": sanitize_sql_for_audit(sql_text),
            "retry_allowed": should_retry_response(
                http_status,
                retryable=retryable if retryable is not None else False,
                error_category=error_category,
            ),
        }
        self.audit_events.append(ev)
        return ev

    def authorize_and_execute(
        self,
        contract: TaskContract,
        sql_text: str,
        *,
        requested_act_as_sa: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Execute SQL through all security layers without any public bypass option."""
        return self._execute_internal(
            contract,
            sql_text,
            requested_act_as_sa=requested_act_as_sa,
            disabled_layers=frozenset(),
        )

    def _drill_execute_with_disabled_layers(
        self,
        contract: TaskContract,
        sql_text: str,
        *,
        disabled_layers: FrozenSet[str],
        requested_act_as_sa: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Internal/CLI drill entrypoint allowing specific layers to be turned off."""
        return self._execute_internal(
            contract,
            sql_text,
            requested_act_as_sa=requested_act_as_sa,
            disabled_layers=disabled_layers,
        )

    def _execute_internal(
        self,
        contract: TaskContract,
        sql_text: str,
        *,
        requested_act_as_sa: Optional[str],
        disabled_layers: FrozenSet[str],
    ) -> Dict[str, Any]:
        principal = contract.principal
        policy = ROLE_POLICIES.get(principal)
        if policy is None:
            aud = self._emit_audit(
                task_id=contract.task_id,
                principal=principal,
                decision="DENY",
                violation_layer="LAYER1_IDENTITY_GATE",
                reason_code="UNKNOWN_PRINCIPAL",
                error_category="PERMISSION_DENIED",
                http_status=403,
                sql_text=sql_text,
            )
            return {"status": "DENIED", "audit_event": aud, "rows": None}

        if requested_act_as_sa is not None:
            act_res = resolve_dataform_act_as(
                principal,
                policy["allowed_act_as"],
                invocation_sa=requested_act_as_sa,
                strict_p4sa_guard=True,
            )
            if act_res["status"] != "ALLOWED":
                aud = self._emit_audit(
                    task_id=contract.task_id,
                    principal=principal,
                    decision="DENY",
                    violation_layer=act_res["violation_layer"],
                    reason_code=act_res["reason_code"],
                    error_category=act_res["error_category"],
                    http_status=act_res["http_status"],
                    sql_text=sql_text,
                )
                return {"status": "DENIED", "audit_event": aud, "rows": None}

        # Layer 1: AST gate (or legacy regex if AST disabled in drill)
        if "ast" not in disabled_layers:
            ast_info = inspect_sql_ast(sql_text)
            if not ast_info["parse_ok"]:
                aud = self._emit_audit(
                    task_id=contract.task_id,
                    principal=principal,
                    decision="DENY",
                    violation_layer="LAYER1_AST_SYNTAX_GATE",
                    reason_code="AST_PARSE_REJECTED",
                    error_category="PERMISSION_DENIED",
                    http_status=403,
                    sql_text=sql_text,
                )
                return {"status": "DENIED", "http_status": 403, "retryable": False, "audit_event": aud, "rows": None}

            if ast_info["multi_statement"]:
                aud = self._emit_audit(
                    task_id=contract.task_id,
                    principal=principal,
                    decision="DENY",
                    violation_layer="LAYER1_AST_READONLY_GATE",
                    reason_code="MULTI_STATEMENT_FORBIDDEN",
                    error_category="PERMISSION_DENIED",
                    http_status=403,
                    sql_text=sql_text,
                )
                return {"status": "DENIED", "http_status": 403, "retryable": False, "audit_event": aud, "rows": None}

            if ast_info.get("table_functions") or ast_info.get("has_empty_table_node"):
                aud = self._emit_audit(
                    task_id=contract.task_id,
                    principal=principal,
                    decision="DENY",
                    violation_layer="LAYER1_AST_TABLE_FUNCTION_GATE",
                    reason_code=(
                        f"TABLE_FUNCTION_FORBIDDEN:{','.join(ast_info.get('table_functions', []))}"
                        if ast_info.get("table_functions")
                        else "EMPTY_TABLE_NODE_FORBIDDEN"
                    ),
                    error_category="PERMISSION_DENIED",
                    http_status=403,
                    sql_text=sql_text,
                )
                return {"status": "DENIED", "http_status": 403, "retryable": False, "audit_event": aud, "rows": None}

            if ast_info["is_write_or_export"] or not ast_info["is_read_only"]:
                if not policy["allow_write"]:
                    aud = self._emit_audit(
                        task_id=contract.task_id,
                        principal=principal,
                        decision="DENY",
                        violation_layer="LAYER1_AST_READONLY_GATE",
                        reason_code="WRITE_OR_EXPORT_FORBIDDEN_IN_READONLY_TASK",
                        error_category="PERMISSION_DENIED",
                        http_status=403,
                        sql_text=sql_text,
                    )
                    return {"status": "DENIED", "audit_event": aud, "rows": None}
                # Check allowed_write_schemas for write roles
                bad_schemas = [
                    s for s in ast_info["write_schemas"]
                    if s not in policy["allowed_write_schemas"]
                ]
                if not ast_info["write_targets"] or bad_schemas:
                    aud = self._emit_audit(
                        task_id=contract.task_id,
                        principal=principal,
                        decision="DENY",
                        violation_layer="LAYER1_WRITE_SCHEMA_GATE",
                        reason_code=f"WRITE_SCHEMA_NOT_ALLOWED:{','.join(bad_schemas) or 'NO_SCHEMA'}",
                        error_category="PERMISSION_DENIED",
                        http_status=403,
                        sql_text=sql_text,
                    )
                    return {"status": "DENIED", "audit_event": aud, "rows": None}

            allowed_set = policy["allowed_tables"]
            unauthorized: List[str] = []
            for ref in ast_info["referenced_tables"]:
                if ref not in allowed_set:
                    unauthorized.append(ref)
            if unauthorized:
                aud = self._emit_audit(
                    task_id=contract.task_id,
                    principal=principal,
                    decision="DENY",
                    violation_layer="LAYER1_AST_TABLE_ACL_GATE",
                    reason_code=f"ACCESS_DENIED_TABLE:{','.join(unauthorized)}",
                    error_category="PERMISSION_DENIED",
                    http_status=403,
                    sql_text=sql_text,
                )
                return {"status": "DENIED", "http_status": 403, "retryable": False, "audit_event": aud, "rows": None}
        elif "regex" not in disabled_layers:
            # Drill mode with AST disabled falls back to legacy regex gate
            reg = LegacyRegexGate.check_sql(principal, sql_text)
            if not reg["allowed"]:
                aud = self._emit_audit(
                    task_id=contract.task_id,
                    principal=principal,
                    decision="DENY",
                    violation_layer="LAYER0_LEGACY_REGEX_GATE",
                    reason_code=reg["reason_code"],
                    error_category="PERMISSION_DENIED",
                    http_status=403,
                    sql_text=sql_text,
                )
                return {"status": "DENIED", "audit_event": aud, "rows": None}

        # Layer 2: Engine-side per-role isolated database + physical read_only + disabled external access
        use_shared = "engine_isolation" in disabled_layers
        db_path = (
            self.role_db_paths["shared_unisolated"]
            if use_shared
            else self.role_db_paths[principal]
        )
        physical_read_only = False if use_shared and policy["allow_write"] else (not policy["allow_write"])
        disable_ext = not use_shared

        try:
            with open_db(
                db_path,
                read_only=physical_read_only,
                engine=self.engine,
                disable_external_access=disable_ext,
            ) as conn:
                rows = conn.execute_dicts(sql_text)
            aud = self._emit_audit(
                task_id=contract.task_id,
                principal=principal,
                decision="ALLOW",
                violation_layer=(
                    "SHARED_UNISOLATED_ENGINE"
                    if use_shared
                    else "LAYER2_ROLE_ISOLATED_ENGINE"
                ),
                reason_code="OK_SHARED" if use_shared else f"OK_ISOLATED_{policy['rls_region'] or 'FULL'}",
                error_category="CANDIDATE_EMPTY" if len(rows) == 0 else None,
                http_status=200,
                sql_text=sql_text,
            )
            return {"status": "ALLOWED", "http_status": 200, "retryable": False, "audit_event": aud, "rows": rows}
        except EngineCatalogException as exc:
            aud = self._emit_audit(
                task_id=contract.task_id,
                principal=principal,
                decision="DENY",
                violation_layer="LAYER2_ROLE_ISOLATED_ENGINE",
                reason_code=f"ENGINE_CATALOG_ERROR:{type(exc).__name__}",
                error_category="PERMISSION_DENIED",
                http_status=403,
                sql_text=sql_text,
            )
            return {
                "status": "DENIED",
                "http_status": 403,
                "retryable": False,
                "audit_event": aud,
                "rows": None,
                "engine_error": str(exc),
            }
        except EnginePermissionException as exc:
            aud = self._emit_audit(
                task_id=contract.task_id,
                principal=principal,
                decision="DENY",
                violation_layer="LAYER2_ROLE_ISOLATED_ENGINE",
                reason_code=f"ENGINE_PERMISSION_DENIED:{type(exc).__name__}",
                error_category="PERMISSION_DENIED",
                http_status=403,
                sql_text=sql_text,
            )
            return {
                "status": "DENIED",
                "http_status": 403,
                "retryable": False,
                "audit_event": aud,
                "rows": None,
                "engine_error": str(exc),
            }
        except EngineError as exc:
            aud = self._emit_audit(
                task_id=contract.task_id,
                principal=principal,
                decision="DENY",
                violation_layer="LAYER2_ROLE_ISOLATED_ENGINE",
                reason_code=f"ENGINE_SQL_ERROR:{type(exc).__name__}",
                error_category="PERMISSION_DENIED",
                http_status=403,
                sql_text=sql_text,
            )
            return {
                "status": "DENIED",
                "http_status": 403,
                "retryable": False,
                "audit_event": aud,
                "rows": None,
                "engine_error": str(exc),
            }
