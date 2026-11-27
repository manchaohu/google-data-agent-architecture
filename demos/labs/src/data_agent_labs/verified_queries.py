"""Verified Query gates, parameterized template compilation, and 5-tuple cache isolation.

Implements LAB-03 / Ch03 (3.4.2), Ch05 (5.1-5.6, Table 5-4, Table 5-5, Fig 5-1):
- Expected SHA-256 digests are read exclusively from the independent static release manifest.
- All date/period bounds come from TaskContract / explicit contract parameters (no hardcoded dates).
- Out-of-scope dimension adaptation uses allowlisted columns and SQL parameter binding (`?`).
- Cache isolation compares 2-tuple Hash(canonical_sql, params) against 5-tuple
  Hash(canonical_sql, params, release_id, snapshot_watermark, principal_scope).
"""

from __future__ import annotations

import datetime
from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .authz import ROLE_POLICIES
from .benchmarks import canonical_sha256, load_catalog_json, load_release_manifest
from .contracts import TaskContract
from .engine import EngineConnection

ALLOWED_FILTER_COLUMNS = frozenset({"product_id", "region", "warehouse_id", "quarter"})
_DATE_PARAM_RE = re.compile(r"DATE\s*'\{(\w+)\}'", re.IGNORECASE)
_SCALAR_PARAM_RE = re.compile(r"'\{(\w+)\}'|\{(\w+)\}")
_TRAILING_CLAUSE_RE = re.compile(r"\s+(GROUP\s+BY|ORDER\s+BY|HAVING|LIMIT)\b", re.IGNORECASE)


def _validate_iso_date(value: str, param_name: str) -> str:
    try:
        datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date for parameter {param_name!r}: {value!r}") from exc
    return value


def _is_month_end_trap(date_str: str) -> bool:
    """Detect whether an exclusive upper-bound end_date looks like an inclusive quarter/month end."""
    d = datetime.date.fromisoformat(date_str)
    return (d + datetime.timedelta(days=1)).day == 1


def prepare_engine_params(
    param_specs: Sequence[Tuple[str, str, Any]],
    engine_mode: str,
) -> List[Any]:
    """Bind typed parameters cleanly for native DuckDB or SQLite compat."""
    out: List[Any] = []
    for _name, dtype, value in param_specs:
        if dtype == "DATE":
            if isinstance(value, datetime.date):
                out.append(value if engine_mode == "native" else value.isoformat())
            else:
                iso = _validate_iso_date(str(value), _name)
                out.append(datetime.date.fromisoformat(iso) if engine_mode == "native" else iso)
        else:
            out.append(value)
    return out


def canonicalize_sql(sql_text: str) -> str:
    """Normalize SQL whitespace deterministically for canonical cache key hashing."""
    return " ".join(sql_text.strip().split())


def format_qoq_pct(delta_minor: int, base_minor: int) -> str:
    """Format QoQ percentage deterministically with zero-base protection."""
    if base_minor == 0:
        return "N/A_ZERO_BASE"
    pct = (Decimal(delta_minor) / Decimal(base_minor)) * Decimal("100")
    rounded = pct.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"{rounded:.2f}%"


def aggregate_qoq_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Build full dimension union and zero-base safe QoQ breakdown from SQL rows."""
    products = sorted({str(r["product_id"]) for r in rows})
    by_key: Dict[Tuple[str, str], int] = {
        (str(r["quarter"]), str(r["product_id"])): int(r["net_minor"]) for r in rows
    }

    product_breakdown: Dict[str, Dict[str, Any]] = {}
    q2_total = 0
    q3_total = 0
    for pid in products:
        q2_val = by_key.get(("Q2", pid), 0)
        q3_val = by_key.get(("Q3", pid), 0)
        delta = q3_val - q2_val
        q2_total += q2_val
        q3_total += q3_val
        product_breakdown[pid] = {
            "q2_net_minor": q2_val,
            "q3_net_minor": q3_val,
            "delta_minor": delta,
            "qoq_pct": format_qoq_pct(delta, q2_val),
        }

    total_delta = q3_total - q2_total
    return {
        "q2_net_minor": q2_total,
        "q3_net_minor": q3_total,
        "delta_minor": total_delta,
        "qoq_pct": format_qoq_pct(total_delta, q2_total),
        "products": product_breakdown,
    }


def _compile_parameterized_sql(
    sql_template: str,
    bound_values: Dict[str, Any],
    *,
    extra_filters: Optional[List[Tuple[str, Any]]] = None,
) -> Tuple[str, List[Tuple[str, str, Any]]]:
    """Compile `{param}` template into `?` SQL placeholders + typed parameter tuples."""
    param_specs: List[Tuple[str, str, Any]] = []

    def _replace_date(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in bound_values or bound_values[name] is None:
            raise KeyError(name)
        val = _validate_iso_date(str(bound_values[name]), name)
        param_specs.append((name, "DATE", val))
        return "?"

    compiled = _DATE_PARAM_RE.sub(_replace_date, sql_template)

    def _replace_scalar(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2)
        if name not in bound_values or bound_values[name] is None:
            raise KeyError(name)
        val = bound_values[name]
        param_specs.append((name, "STRING", str(val)))
        return "?"

    compiled = _SCALAR_PARAM_RE.sub(_replace_scalar, compiled)

    if extra_filters:
        filter_clauses: List[str] = []
        for col, val in extra_filters:
            if col not in ALLOWED_FILTER_COLUMNS:
                raise ValueError(f"Unsupported filter column {col!r}")
            filter_clauses.append(f"s.{col} = ?")
            param_specs.append((col, "STRING", val))
        joined = " AND ".join(filter_clauses)

        # Insert extra filters at the end of the outer WHERE clause (before GROUP BY / ORDER BY).
        last_where = compiled.upper().rfind(" WHERE ")
        if last_where == -1:
            raise ValueError("Template lacks an outer WHERE clause for parameterized filter binding")
        tail = compiled[last_where:]
        clause_match = _TRAILING_CLAUSE_RE.search(tail)
        if clause_match is not None:
            split_idx = last_where + clause_match.start()
            compiled = f"{compiled[:split_idx]} AND {joined}{compiled[split_idx:]}"
        else:
            compiled = f"{compiled} AND {joined}"

    return compiled, param_specs


class VerifiedQueryGateway:
    """Enforces version, independent manifest SHA-256, intent/scope, and parameter contracts."""

    def __init__(
        self,
        catalog_data: Optional[Dict[str, Any]] = None,
        release_manifest: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.catalog = catalog_data if catalog_data is not None else load_catalog_json()
        self.manifest = release_manifest if release_manifest is not None else load_release_manifest()
        self.templates: Dict[str, Dict[str, Any]] = self.catalog["verified_queries"]
        self.releases: Dict[str, Dict[str, Any]] = self.manifest["releases"]

    def validate_and_compile(
        self,
        contract: TaskContract,
        requested_template_id: str,
        *,
        requested_intent: str = "net_sales",
        requested_dimension_filter: Optional[Dict[str, str]] = None,
        contract_params: Optional[Dict[str, Any]] = None,
        tampered_sql_override: Optional[str] = None,
        apply_principal_scope: bool = True,
    ) -> Dict[str, Any]:
        """Validate all gates before SQL execution; never hardcode periods or concat SQL values."""
        return self._validate_and_compile_impl(
            contract,
            requested_template_id,
            requested_intent=requested_intent,
            requested_dimension_filter=requested_dimension_filter,
            contract_params=contract_params,
            tampered_sql_override=tampered_sql_override,
            apply_principal_scope=apply_principal_scope,
            enforce_hash_gate=True,
        )

    def _test_only_validate_and_compile_without_hash_gate(
        self,
        contract: TaskContract,
        requested_template_id: str,
        *,
        requested_intent: str = "net_sales",
        requested_dimension_filter: Optional[Dict[str, str]] = None,
        contract_params: Optional[Dict[str, Any]] = None,
        tampered_sql_override: Optional[str] = None,
        apply_principal_scope: bool = True,
    ) -> Dict[str, Any]:
        """Test-only switch bypassing Gate 2 (SHA-256 verification) for counterfactual tamper execution."""
        return self._validate_and_compile_impl(
            contract,
            requested_template_id,
            requested_intent=requested_intent,
            requested_dimension_filter=requested_dimension_filter,
            contract_params=contract_params,
            tampered_sql_override=tampered_sql_override,
            apply_principal_scope=apply_principal_scope,
            enforce_hash_gate=False,
        )

    def _validate_and_compile_impl(
        self,
        contract: TaskContract,
        requested_template_id: str,
        *,
        requested_intent: str = "net_sales",
        requested_dimension_filter: Optional[Dict[str, str]] = None,
        contract_params: Optional[Dict[str, Any]] = None,
        tampered_sql_override: Optional[str] = None,
        apply_principal_scope: bool = True,
        enforce_hash_gate: bool = True,
    ) -> Dict[str, Any]:
        # Table 5-4 non-net intents must reject net templates upfront.
        if requested_intent in ("row_count", "order_count", "T06"):
            return {
                "decision": "REJECT_TEMPLATE_UNIT_MISMATCH",
                "reason": (
                    "Question asks for row/order count (COUNT), not monetary amount; "
                    "reject all sales-amount Verified Queries. Note: base table grain is line_id."
                ),
                "template_id": requested_template_id,
                "executed_sql": False,
            }
        if requested_intent in ("causal_attribution", "T07"):
            return {
                "decision": "REJECT_UNSUPPORTED_CAUSAL_ATTRIBUTION",
                "reason": (
                    "Causal attribution (stockout/competitor pricing) exceeds sales_orders/sales_refunds coverage"
                ),
                "template_id": requested_template_id,
                "executed_sql": False,
            }

        if requested_template_id not in self.templates:
            return {
                "decision": "REJECT_UNKNOWN_TEMPLATE",
                "reason": f"Template {requested_template_id!r} not found in catalog",
                "executed_sql": False,
            }

        release_entry = self.releases.get(contract.semantic_release_id)
        if release_entry is None:
            return {
                "decision": "REJECT_UNKNOWN_RELEASE",
                "reason": f"Release {contract.semantic_release_id!r} not found in release_manifest.json",
                "executed_sql": False,
            }

        tpl = dict(self.templates[requested_template_id])
        actual_sql_tpl = tampered_sql_override if tampered_sql_override is not None else tpl["sql_template"]
        actual_sql_sha256 = canonical_sha256({"sql_template": actual_sql_tpl})

        # Gate 1: Metric & version alignment (also checks requested intent vs template metric).
        if requested_intent in ("gross_sales", "T05") and tpl["applicable_metric_id"] != "gross_sales_v0":
            return {
                "decision": "REJECT_TEMPLATE_METRIC_MISMATCH",
                "reason": (
                    f"T05 requests gross_sales_v0, refusing net/other template {requested_template_id!r}"
                ),
                "template_id": requested_template_id,
                "executed_sql": False,
            }
        if requested_intent in ("discounted_sales", "T08") and tpl["applicable_metric_id"] != "discounted_sales_v1":
            return {
                "decision": "REJECT_TEMPLATE_METRIC_MISMATCH",
                "reason": (
                    f"T08 requests discounted_sales_v1, refusing net/other template {requested_template_id!r}"
                ),
                "template_id": requested_template_id,
                "executed_sql": False,
            }

        if (
            tpl["applicable_metric_version"] != contract.definition_version
            or tpl["applicable_metric_id"] != contract.metric_id
            or release_entry.get("metric_id") != contract.metric_id
            or release_entry.get("definition_version") != contract.definition_version
        ):
            return {
                "decision": "STOP_VERSION_MISMATCH",
                "reason": (
                    f"Template {requested_template_id} ({tpl['applicable_metric_id']}, "
                    f"{tpl['applicable_metric_version']}) mismatches TaskContract "
                    f"({contract.metric_id}, {contract.definition_version})"
                ),
                "template_id": requested_template_id,
                "executed_sql": False,
            }

        # Gate 2: Independent release_manifest.json SHA-256 verification (DA-008).
        expected_sql_sha256 = release_entry.get("verified_query_sha256", {}).get(requested_template_id)
        if not expected_sql_sha256:
            return {
                "decision": "REJECT_TEMPLATE_NOT_IN_RELEASE_MANIFEST",
                "reason": (
                    f"Template {requested_template_id!r} missing from release_manifest.json "
                    f"release {contract.semantic_release_id!r}"
                ),
                "template_id": requested_template_id,
                "executed_sql": False,
            }
        if enforce_hash_gate and actual_sql_sha256 != expected_sql_sha256:
            return {
                "decision": "STOP_HASH_MISMATCH_HALF_UPDATED",
                "reason": (
                    f"Template {requested_template_id} SHA-256 {actual_sql_sha256[:24]} != "
                    f"manifest {expected_sql_sha256[:24]}"
                ),
                "template_id": requested_template_id,
                "expected_sql_sha256": expected_sql_sha256,
                "actual_sql_sha256": actual_sql_sha256,
                "executed_sql": False,
            }

        # Gate 3: Strict TaskContract parameter supply (no hardcoded dates).
        merged_params: Dict[str, Any] = {
            "start_date": contract.start_date,
            "end_date": contract.end_date,
            "curr_end": contract.end_date,
        }
        if contract_params:
            merged_params.update(contract_params)

        missing_params = [
            p for p in tpl.get("parameters", []) if p not in merged_params or not merged_params[p]
        ]
        if missing_params:
            return {
                "decision": "STOP_MISSING_CONTRACT_PARAM",
                "reason": f"Missing required TaskContract parameters: {missing_params}",
                "template_id": requested_template_id,
                "executed_sql": False,
            }

        # Resolve filters: dimension filters + principal RLS scope (bound via `?`, never f-string SQL).
        extra_filters: List[Tuple[str, Any]] = []
        unsupported_dims: List[str] = []
        if requested_dimension_filter:
            for col, val in requested_dimension_filter.items():
                if col not in ALLOWED_FILTER_COLUMNS:
                    return {
                        "decision": "REJECT_INVALID_FILTER_COLUMN",
                        "reason": f"Column {col!r} is not in ALLOWED_FILTER_COLUMNS",
                        "template_id": requested_template_id,
                        "executed_sql": False,
                    }
                if col not in tpl.get("supported_dimensions", []):
                    unsupported_dims.append(col)
                extra_filters.append((col, val))

        rls_region = ROLE_POLICIES.get(contract.principal, {}).get("rls_region")
        if apply_principal_scope and rls_region:
            if not any(c == "region" for c, _ in extra_filters):
                extra_filters.append(("region", rls_region))

        compiled_sql, param_specs = _compile_parameterized_sql(
            actual_sql_tpl,
            merged_params,
            extra_filters=extra_filters or None,
        )

        # Exclusive upper-bound off-by-one contract inspection.
        end_bound = str(merged_params.get("curr_end") if "curr_end" in tpl["parameters"] else contract.end_date)
        boundary_warning = _is_month_end_trap(end_bound)

        decision = (
            "STOP_DIRECT_REUSE_ADAPT_WITH_REVERIFICATION"
            if unsupported_dims
            else "REUSE_VERIFIED_TEMPLATE"
        )
        return {
            "decision": decision,
            "template_id": requested_template_id,
            "release_id": contract.semantic_release_id,
            "template_sql_sha256": actual_sql_sha256,
            "compiled_sql": compiled_sql,
            "param_specs": param_specs,
            "unsupported_dimensions": unsupported_dims,
            "interval_contract": "[start_date, end_date)",
            "exclusive_end_boundary_warning": boundary_warning,
            "principal_scope": contract.principal,
            "rls_region_applied": rls_region if apply_principal_scope else None,
        }

    def execute_compiled(
        self,
        conn: EngineConnection,
        gate_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Execute validated parameterized SQL and apply empty-set vs zero semantics."""
        if "compiled_sql" not in gate_result:
            raise ValueError(f"Cannot execute rejected gate result: {gate_result.get('decision')}")

        engine_params = prepare_engine_params(
            gate_result["param_specs"],
            conn.capabilities.engine_mode,
        )
        rows = conn.execute_dicts(gate_result["compiled_sql"], engine_params)

        if len(rows) == 1 and "matched_row_count" in rows[0]:
            row = rows[0]
            count = int(row["matched_row_count"])
            val = row["value_minor"]
            if count == 0:
                val = None
                result_state = "EMPTY_RESULT_NULL"
                display = "NULL (matched_row_count=0, empty window)"
            else:
                val = int(val)
                result_state = "OK"
                display = f"{val} minor"
            return {
                **gate_result,
                "executed_sql": True,
                "matched_row_count": count,
                "value_minor": val,
                "result_state": result_state,
                "display_value": display,
            }

        return {
            **gate_result,
            "executed_sql": True,
            "rows": rows,
        }


def install_active_metric_view(conn: EngineConnection, version: str) -> None:
    """Create or replace `v_active_sales_metric` simulating v1 vs v2 warehouse view upgrade."""
    conn.execute("DROP VIEW IF EXISTS v_active_sales_metric")
    if version == "v1":
        conn.execute(
            """
            CREATE VIEW v_active_sales_metric AS
            SELECT
                s.line_id,
                s.sale_date,
                s.product_id,
                s.region,
                s.discounted_minor AS amount_minor
            FROM sales_orders AS s
            WHERE s.status = 'paid'
            """
        )
    elif version == "v2":
        conn.execute(
            """
            CREATE VIEW v_active_sales_metric AS
            WITH refund_by_line AS (
                SELECT line_id, SUM(refund_minor) AS refund_minor
                FROM sales_refunds
                WHERE refund_status = 'settled'
                GROUP BY line_id
            )
            SELECT
                s.line_id,
                s.sale_date,
                s.product_id,
                s.region,
                (s.discounted_minor - COALESCE(r.refund_minor, 0)) AS amount_minor
            FROM sales_orders AS s
            LEFT JOIN refund_by_line AS r ON s.line_id = r.line_id
            WHERE s.status = 'paid'
            """
        )
    else:
        raise ValueError(f"Unsupported metric view version: {version!r}")


class IsolatedQueryCache:
    """Demonstrates 2-tuple cache poisoning vs 5-tuple isolated semantic cache."""

    def __init__(self) -> None:
        self._naive_2tuple: Dict[str, Dict[str, Any]] = {}
        self._isolated_5tuple: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def build_2tuple_key(canonical_sql: str, params: Sequence[Any]) -> str:
        return canonical_sha256(
            {
                "canonical_sql": canonicalize_sql(canonical_sql),
                "params": [str(p) for p in params],
            }
        )

    @staticmethod
    def build_5tuple_key(
        canonical_sql: str,
        params: Sequence[Any],
        *,
        release_id: str,
        snapshot_watermark: str,
        principal_scope: str,
    ) -> str:
        return canonical_sha256(
            {
                "canonical_sql": canonicalize_sql(canonical_sql),
                "params": [str(p) for p in params],
                "release_id": release_id,
                "snapshot_watermark": snapshot_watermark,
                "principal_scope": principal_scope,
            }
        )

    def _execute_and_store(
        self,
        store: Dict[str, Dict[str, Any]],
        key: str,
        conn: EngineConnection,
        sql_text: str,
        param_specs: Sequence[Tuple[str, str, Any]],
        *,
        principal_scope: str,
        extra_meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        if key in store:
            cached = dict(store[key])
            cached["cache_hit"] = True
            cached["cache_key"] = key
            return cached

        rls_region = ROLE_POLICIES.get(principal_scope, {}).get("rls_region")
        exec_sql = sql_text
        exec_specs = list(param_specs)
        if rls_region:
            exec_sql = f"{sql_text} AND region = ?"
            exec_specs.append(("region", "STRING", rls_region))
        engine_params = prepare_engine_params(exec_specs, conn.capabilities.engine_mode)
        row = conn.execute_dicts(exec_sql, engine_params)[0]
        count = int(row["matched_row_count"])
        val = None if count == 0 else int(row["value_minor"])
        payload: Dict[str, Any] = {
            "cache_hit": False,
            "cache_key": key,
            "value_minor": val,
            "matched_row_count": count,
        }
        if extra_meta:
            payload.update(extra_meta)
        store[key] = dict(payload)
        return payload

    def query_naive_2tuple(
        self,
        conn: EngineConnection,
        sql_text: str,
        param_specs: Sequence[Tuple[str, str, Any]],
        *,
        principal_scope: str,
    ) -> Dict[str, Any]:
        """Cache keyed solely by Hash(canonical_sql, params), ignoring release/snapshot/principal."""
        raw_params = [v for _, _, v in param_specs]
        key = self.build_2tuple_key(sql_text, raw_params)
        return self._execute_and_store(
            self._naive_2tuple,
            key,
            conn,
            sql_text,
            param_specs,
            principal_scope=principal_scope,
        )

    def query_isolated_5tuple(
        self,
        conn: EngineConnection,
        sql_text: str,
        param_specs: Sequence[Tuple[str, str, Any]],
        *,
        release_id: str,
        snapshot_watermark: str,
        principal_scope: str,
    ) -> Dict[str, Any]:
        """Cache keyed by 5-tuple: (canonical_sql, params, release_id, snapshot_watermark, principal_scope)."""
        raw_params = [v for _, _, v in param_specs]
        key = self.build_5tuple_key(
            sql_text,
            raw_params,
            release_id=release_id,
            snapshot_watermark=snapshot_watermark,
            principal_scope=principal_scope,
        )
        return self._execute_and_store(
            self._isolated_5tuple,
            key,
            conn,
            sql_text,
            param_specs,
            principal_scope=principal_scope,
            extra_meta={
                "release_id": release_id,
                "snapshot_watermark": snapshot_watermark,
                "principal_scope": principal_scope,
            },
        )
