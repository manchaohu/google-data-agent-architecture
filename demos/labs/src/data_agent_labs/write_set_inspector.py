"""Static AST write-set and dual-target inspector for Mini Dataform compilations (LAB-11).

Aligned with Ch10.2-10.3 and Table 10-2:
- Dual-target sandbox isolation check (canonicalTarget vs physical target)
- sqlglot AST scan (DuckDB dialect) catching hardcoded DML/DDL target bypasses
- Declared source awareness (ActionType.DECLARATION reads are allowed)
- String-literal dynamic SQL blindspot detection (DYNAMIC_SQL_NOT_VISIBLE)
"""

from __future__ import annotations

import re
from typing import Any, Dict, FrozenSet, Iterable, List, Optional, Set, Tuple

from .mini_dataform.compiler import dry_run
from .mini_dataform.models import ActionType, CompilationAction, CompilationResult, InvocationConfig

_DYNAMIC_DML_RE = re.compile(r"\b(DELETE|INSERT|UPDATE|DROP|ALTER|CREATE|MERGE|TRUNCATE)\b", re.IGNORECASE)


def _extract_table_ref(tbl_node: Any) -> Tuple[str, str, str]:
    db = (getattr(tbl_node, "db", None) or "").strip().lower()
    name = (getattr(tbl_node, "name", None) or "").strip().lower()
    qualified = f"{db}.{name}" if db else name
    return db, name, qualified


def _collect_write_and_read_tables(stmt: Any) -> Tuple[List[Tuple[str, str, str]], List[Tuple[str, str, str]], List[str]]:
    """Walk one sqlglot AST statement, separating DML/DDL write targets, scoped reads, and string literals."""
    from sqlglot import exp

    write_expr_types: List[type] = [
        exp.Delete,
        exp.Insert,
        exp.Update,
        exp.Drop,
        exp.Create,
        exp.Alter,
        exp.Merge,
    ]
    trunc_cls = getattr(exp, "TruncateTable", None)
    if isinstance(trunc_cls, type):
        write_expr_types.append(trunc_cls)

    write_table_ids: Set[int] = set()
    write_targets: List[Tuple[str, str, str]] = []
    read_tables: List[Tuple[str, str, str]] = []
    string_literals: List[str] = []

    def _record_write_table(tbl: Any) -> None:
        if isinstance(tbl, exp.Schema):
            tbl = tbl.this
        if isinstance(tbl, exp.Table) and (tbl.name or "").strip():
            write_table_ids.add(id(tbl))
            write_targets.append(_extract_table_ref(tbl))

    for wnode in stmt.find_all(*write_expr_types):
        _record_write_table(getattr(wnode, "this", None))
        for tbl in wnode.args.get("tables") or ():
            _record_write_table(tbl)

    def _walk_reads(node: Any, visible_ctes: FrozenSet[str]) -> None:
        if node is None or not isinstance(node, exp.Expression):
            return

        if isinstance(node, (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.Subquery)):
            local_ctes = set(visible_ctes)
            with_clause = node.args.get("with_")
            if with_clause is not None:
                for cte in getattr(with_clause, "expressions", []) or []:
                    _walk_reads(cte.this, frozenset(local_ctes))
                    if cte.alias_or_name:
                        local_ctes.add(cte.alias_or_name.lower())
            scoped = frozenset(local_ctes)
            for arg_key, arg_val in node.args.items():
                if arg_key == "with_":
                    continue
                if isinstance(arg_val, list):
                    for item in arg_val:
                        _walk_reads(item, scoped)
                elif isinstance(arg_val, exp.Expression):
                    _walk_reads(arg_val, scoped)
            return

        if isinstance(node, exp.Literal) and getattr(node, "is_string", False):
            string_literals.append(str(node.this))
            return

        if isinstance(node, exp.Table):
            if id(node) in write_table_ids:
                return
            tname = (node.name or "").strip().lower()
            tdb = (node.db or "").strip().lower()
            if not tname:
                return
            if not tdb and tname in visible_ctes:
                return
            read_tables.append((tdb, tname, f"{tdb}.{tname}" if tdb else tname))
            return

        for arg_val in node.args.values():
            if isinstance(arg_val, list):
                for item in arg_val:
                    _walk_reads(item, visible_ctes)
            elif isinstance(arg_val, exp.Expression):
                _walk_reads(arg_val, visible_ctes)

    _walk_reads(stmt, frozenset())
    return write_targets, read_tables, string_literals


def _action_sql_variants(action: CompilationAction) -> List[str]:
    if action.action_type == ActionType.DECLARATION:
        return []
    candidates: List[str] = []
    if action.action_type == ActionType.INCREMENTAL:
        for sql_text in (action.full_refresh_sql, action.incremental_sql, action.expanded_sql):
            if sql_text and sql_text not in candidates:
                candidates.append(sql_text)
    elif action.action_type == ActionType.OPERATIONS:
        for q in action.queries:
            if q and q not in candidates:
                candidates.append(q)
    elif action.expanded_sql:
        candidates.append(action.expanded_sql)
    return candidates


def inspect_compilation_write_set(
    compilation: CompilationResult,
    *,
    invocation_config: Optional[InvocationConfig] = None,
    require_sandbox_isolation: bool = True,
    allowed_write_schemas: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Inspect a CompilationResult for sandbox schema isolation, AST hardcoded bypasses, and dynamic SQL blindspots."""
    import sqlglot

    dry_res = dry_run(compilation, invocation_config)

    declared_sources: Set[str] = set()
    known_canonical_qualified: Set[str] = set()
    inferred_sandbox_schemas: Set[str] = set()

    for act in compilation.actions:
        if act.action_type == ActionType.DECLARATION:
            declared_sources.add(act.name.lower())
            declared_sources.add(act.canonical_target.name.lower())
            declared_sources.add(act.canonical_target.qualified_name.lower())
            declared_sources.add(act.canonical_target.full_name.lower())
        else:
            known_canonical_qualified.add(act.canonical_target.qualified_name.lower())
            if act.target.schema.lower() != act.canonical_target.schema.lower():
                inferred_sandbox_schemas.add(act.target.schema.lower())

    explicit_allowed_schemas = (
        {s.strip().lower() for s in allowed_write_schemas}
        if allowed_write_schemas is not None
        else None
    )
    active_allowed_schemas = (
        explicit_allowed_schemas if explicit_allowed_schemas is not None else inferred_sandbox_schemas
    )

    violations: List[Dict[str, Any]] = []
    blindspots: List[Dict[str, Any]] = []
    discovered_writes: Set[str] = set()
    discovered_reads: Set[str] = set()

    for action_name in dry_res.selected_targets:
        act = compilation.get_action(action_name)
        if act.action_type == ActionType.DECLARATION:
            continue

        canon_schema = act.canonical_target.schema.lower()
        phys_schema = act.target.schema.lower()

        if require_sandbox_isolation and phys_schema == canon_schema:
            violations.append(
                {
                    "action_name": act.name,
                    "reason_code": "SANDBOX_TARGET_NOT_ISOLATED",
                    "canonical_target": act.canonical_target.qualified_name,
                    "physical_target": act.target.qualified_name,
                    "detail": (
                        f"Physical schema {act.target.schema!r} equals canonical schema "
                        f"{act.canonical_target.schema!r}; schemaSuffix isolation is required."
                    ),
                }
            )
        elif explicit_allowed_schemas is not None and phys_schema not in explicit_allowed_schemas:
            violations.append(
                {
                    "action_name": act.name,
                    "reason_code": "WRITE_SCHEMA_NOT_ALLOWED",
                    "canonical_target": act.canonical_target.qualified_name,
                    "physical_target": act.target.qualified_name,
                    "detail": f"Physical schema {act.target.schema!r} is outside allowed write schemas.",
                }
            )

        allowed_read_refs: Set[str] = {
            act.target.qualified_name.lower(),
            *(d.qualified_name.lower() for d in act.dependency_targets),
            *declared_sources,
        }

        for sql_text in _action_sql_variants(act):
            try:
                parsed_stmts = sqlglot.parse(sql_text, read="duckdb")
            except Exception as exc:
                violations.append(
                    {
                        "action_name": act.name,
                        "reason_code": "AST_PARSE_ERROR",
                        "detail": f"sqlglot failed to parse SQL: {type(exc).__name__}: {exc}",
                    }
                )
                continue

            for stmt in parsed_stmts:
                if stmt is None:
                    continue
                w_targets, r_tables, literals = _collect_write_and_read_tables(stmt)

                stmt_ast_refs: Set[str] = set()
                for w_db, w_name, w_qual in w_targets:
                    discovered_writes.add(w_qual)
                    stmt_ast_refs.add(w_qual)
                    is_self = w_qual == act.target.qualified_name.lower()
                    is_sandbox = (
                        bool(w_db)
                        and w_db in active_allowed_schemas
                        and w_db != canon_schema
                    )
                    if not (is_self or is_sandbox):
                        violations.append(
                            {
                                "action_name": act.name,
                                "reason_code": "HARDCODED_TARGET_BYPASS",
                                "ast_target": w_qual,
                                "expected_target": act.target.qualified_name,
                                "detail": (
                                    f"Hardcoded DML/DDL write target {w_qual!r} bypasses "
                                    f"sandbox isolation ({act.target.qualified_name!r})."
                                ),
                            }
                        )

                for r_db, r_name, r_qual in r_tables:
                    discovered_reads.add(r_qual)
                    stmt_ast_refs.add(r_qual)
                    if r_qual in allowed_read_refs or (not r_db and r_name in declared_sources):
                        continue
                    violations.append(
                        {
                            "action_name": act.name,
                            "reason_code": "UNDECLARED_SOURCE_READ",
                            "ast_target": r_qual,
                            "detail": (
                                f"Referenced read table {r_qual!r} is neither declared via "
                                f"declaration nor referenced via ${{ref(...)}}."
                            ),
                        }
                    )

                for lit in literals:
                    lit_lower = lit.lower()
                    hidden_targets = [
                        ct
                        for ct in sorted(known_canonical_qualified)
                        if ct in lit_lower and ct not in stmt_ast_refs
                    ]
                    if hidden_targets and _DYNAMIC_DML_RE.search(lit):
                        blindspots.append(
                            {
                                "action_name": act.name,
                                "reason_code": "DYNAMIC_SQL_NOT_VISIBLE",
                                "hidden_targets": hidden_targets,
                                "literal_preview": lit[:120],
                                "detail": (
                                    "Production target appears only inside a string literal; "
                                    "static AST write-set inspection has no visibility into dynamic SQL."
                                ),
                            }
                        )

    approved = len(violations) == 0
    if violations:
        reason_code = str(violations[0]["reason_code"])
        review_result = reason_code
    elif blindspots:
        reason_code = "WRITE_SET_OK"
        review_result = str(blindspots[0]["reason_code"])
    else:
        reason_code = "WRITE_SET_OK"
        review_result = "WRITE_SET_OK"

    return {
        "approved": approved,
        "reason_code": reason_code,
        "review_result": review_result,
        "violations": violations,
        "blindspots": blindspots,
        "ast_write_targets": sorted(discovered_writes),
        "ast_read_tables": sorted(discovered_reads),
        "declared_sources": sorted(declared_sources),
        "dry_run": dry_res.to_dict(),
    }
