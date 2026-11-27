"""Pure compiler for the Mini Dataform educational simulator."""

from __future__ import annotations

from datetime import timedelta
import re
import time
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from ..benchmarks import canonical_sha256
from .clock import coerce_clock
from .models import (
    ActionType,
    CodeCompilationConfig,
    CompilationAction,
    CompilationResult,
    CompilationWarning,
    DryRunResult,
    InvocationConfig,
    MiniDataformCompileError,
    MiniDataformCyclicDependencyError,
    MiniDataformUnresolvedRefError,
    Target,
)

_VAR_MACRO_RE = re.compile(r"\$\{\s*var\s*\(\s*(['\"])([^'\"]+)\1\s*\)\s*\}")
_SELF_MACRO_RE = re.compile(r"\$\{\s*self\s*\(\s*\)\s*\}")
_REF_MACRO_RE = re.compile(
    r"\$\{\s*ref\s*\(\s*(['\"])([^'\"]+)\1(?:\s*,\s*(['\"])([^'\"]+)\3)?\s*\)\s*\}"
)
_WHEN_START_RE = re.compile(r"\$\{\s*when\s*\(")
_WHEN_COND_RE = re.compile(r"incremental\s*\(\s*\)\s*,")


def _apply_schema_suffix(base_schema: str, suffix: Optional[str]) -> str:
    clean = (suffix or "").strip()
    if not clean:
        return base_schema
    return f"{base_schema}_{clean.lstrip('_')}"


def _expand_when_incremental(
    sql_str: str,
    *,
    action_name: str,
    action_type: ActionType,
    include_incremental: bool,
) -> Tuple[str, bool]:
    """Expand or strip ${when(incremental(), '<fragment>')} macros, returning (sql, found_flag)."""
    out: List[str] = []
    pos = 0
    n = len(sql_str)
    found = False

    while pos < n:
        match = _WHEN_START_RE.search(sql_str, pos)
        if match is None:
            out.append(sql_str[pos:])
            break

        out.append(sql_str[pos : match.start()])
        cursor = match.end()
        while cursor < n and sql_str[cursor].isspace():
            cursor += 1

        cond_match = _WHEN_COND_RE.match(sql_str, cursor)
        if cond_match is None:
            raise MiniDataformCompileError(
                f"Action {action_name!r} has unsupported ${{when(...)}} condition; only incremental() is supported",
                reason_code="INVALID_WHEN_MACRO",
            )
        cursor = cond_match.end()
        while cursor < n and sql_str[cursor].isspace():
            cursor += 1

        if cursor >= n or sql_str[cursor] not in ("'", '"', "`"):
            raise MiniDataformCompileError(
                f"Action {action_name!r} ${{when(incremental(), ...)}} requires a quoted SQL fragment string",
                reason_code="INVALID_WHEN_MACRO",
            )
        quote_ch = sql_str[cursor]
        cursor += 1

        frag_chars: List[str] = []
        closed = False
        while cursor < n:
            ch = sql_str[cursor]
            if ch == "\\" and cursor + 1 < n and sql_str[cursor + 1] in ("\\", quote_ch):
                frag_chars.append(sql_str[cursor + 1])
                cursor += 2
                continue
            if ch == quote_ch:
                closed = True
                cursor += 1
                break
            frag_chars.append(ch)
            cursor += 1

        if not closed:
            raise MiniDataformCompileError(
                f"Action {action_name!r} has unterminated ${{when(incremental(), ...)}} string literal",
                reason_code="INVALID_WHEN_MACRO",
            )

        while cursor < n and sql_str[cursor].isspace():
            cursor += 1
        if cursor >= n or sql_str[cursor] != ")":
            raise MiniDataformCompileError(
                f"Action {action_name!r} has malformed ${{when(incremental(), ...)}}: missing ')'",
                reason_code="INVALID_WHEN_MACRO",
            )
        cursor += 1
        while cursor < n and sql_str[cursor].isspace():
            cursor += 1
        if cursor >= n or sql_str[cursor] != "}":
            raise MiniDataformCompileError(
                f"Action {action_name!r} has malformed ${{when(incremental(), ...)}}: missing '}}'",
                reason_code="INVALID_WHEN_MACRO",
            )
        cursor += 1

        if action_type != ActionType.INCREMENTAL:
            raise MiniDataformCompileError(
                f"Action {action_name!r} of type {action_type.value!r} cannot use ${{when(incremental(), ...)}}",
                reason_code="INVALID_INCREMENTAL_MACRO",
            )

        found = True
        if include_incremental:
            out.append("".join(frag_chars))
        pos = cursor

    return "".join(out).strip(), found


def _split_sql_statements(sql_text: str) -> Tuple[str, ...]:
    """Split semicolon-delimited SQL statements without breaking quoted strings or comments."""
    statements: List[str] = []
    buf: List[str] = []
    in_single = False
    in_double = False
    in_line_comment = False
    in_block_comment = False
    i = 0
    n = len(sql_text)

    while i < n:
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < n else ""

        if in_line_comment:
            buf.append(ch)
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            buf.append(ch)
            if ch == "*" and nxt == "/":
                buf.append(nxt)
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if not in_single and not in_double:
            if ch == "-" and nxt == "-":
                buf.append("--")
                in_line_comment = True
                i += 2
                continue
            if ch == "/" and nxt == "*":
                buf.append("/*")
                in_block_comment = True
                i += 2
                continue
            if ch == ";":
                stmt = "".join(buf).strip()
                if stmt:
                    statements.append(stmt)
                buf = []
                i += 1
                continue

        if ch == "'" and not in_double:
            if in_single and nxt == "'":
                buf.append("''")
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double

        buf.append(ch)
        i += 1

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return tuple(statements)


def _topological_sort(
    order_hint: Sequence[str],
    deps_by_name: Mapping[str, Tuple[str, ...]],
) -> Tuple[str, ...]:
    """Deterministically topologically sort actions, raising on cycles."""
    rank = {name: idx for idx, name in enumerate(order_hint)}
    in_degree: Dict[str, int] = {name: 0 for name in order_hint}
    dependents: Dict[str, List[str]] = {name: [] for name in order_hint}

    for name in order_hint:
        seen_deps = set(deps_by_name.get(name, ()))
        in_degree[name] = len(seen_deps)
        for dep in seen_deps:
            dependents[dep].append(name)

    ready = sorted([n for n, deg in in_degree.items() if deg == 0], key=lambda n: rank[n])
    ordered: List[str] = []

    while ready:
        cur = ready.pop(0)
        ordered.append(cur)
        for child in dependents[cur]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                ready.append(child)
        ready.sort(key=lambda n: rank[n])

    if len(ordered) != len(order_hint):
        blocked = [n for n in order_hint if n not in ordered]
        raise MiniDataformCyclicDependencyError(
            f"Cyclic dependency detected among actions: {', '.join(blocked)}"
        )
    return tuple(ordered)


def compile_project(
    project_def: Mapping[str, Any],
    config: Optional[CodeCompilationConfig] = None,
    *,
    clock: Optional[object] = None,
    non_hermetic: bool = False,
    git_commit_sha: Optional[str] = None,
) -> CompilationResult:
    """Compile a mini Dataform JSON definition into an immutable CompilationResult.

    Pure and hermetic by default (``non_hermetic=False``): identical ``project_def``
    and ``config`` always produce the exact same ``content_hash`` regardless of clock
    time, while ``compiled_at`` / ``expires_at`` still capture the 24-hour TTL window.
    When ``non_hermetic=True`` (baseline counterexample), the clock reading is mixed
    into compiled SQL metadata and ``content_hash`` so consecutive compilations diverge.
    """
    effective_cfg = CodeCompilationConfig.from_project_defaults(
        project_def.get("default_config"), config
    )
    clock_fn = coerce_clock(clock)
    compiled_at = clock_fn()
    expires_at = compiled_at + timedelta(hours=24)

    non_hermetic_sample: Optional[str] = None
    if non_hermetic:
        if clock is None:
            non_hermetic_sample = f"{compiled_at.isoformat()}#{time.perf_counter_ns()}"
        else:
            non_hermetic_sample = compiled_at.isoformat()

    raw_actions = list(project_def.get("actions") or ())
    if not raw_actions:
        raise MiniDataformCompileError("Project contains no actions")

    # Pass 1: build targets and lookup indexes
    action_specs: List[Dict[str, Any]] = []
    by_name: Dict[str, Dict[str, Any]] = {}
    by_canonical_qualified: Dict[str, Dict[str, Any]] = {}
    by_target_name: Dict[str, List[Dict[str, Any]]] = {}

    for raw in raw_actions:
        cfg_block = dict(raw.get("config") or {})
        action_name = str(raw.get("name") or cfg_block.get("name") or "").strip()
        if not action_name:
            raise MiniDataformCompileError("Action is missing a 'name' field")
        if action_name in by_name:
            raise MiniDataformCompileError(f"Duplicate action name: {action_name!r}")

        raw_type = str(cfg_block.get("type", "")).strip().lower()
        try:
            action_type = ActionType(raw_type)
        except ValueError as exc:
            raise MiniDataformCompileError(
                f"Unsupported action type {raw_type!r} on action {action_name!r}"
            ) from exc

        base_schema = cfg_block.get("schema")
        if not base_schema:
            if action_type == ActionType.ASSERTION and effective_cfg.assertion_schema:
                base_schema = effective_cfg.assertion_schema
            else:
                base_schema = effective_cfg.default_schema

        model_name = str(cfg_block.get("name") or action_name)
        canonical_target = Target(
            database=str(cfg_block.get("database") or effective_cfg.default_database),
            schema=str(base_schema),
            name=model_name,
        )
        if action_type == ActionType.DECLARATION:
            # Declarations point to read-only external source tables and are never sandbox-suffixed.
            physical_target = canonical_target
        else:
            physical_target = Target(
                database=canonical_target.database,
                schema=_apply_schema_suffix(canonical_target.schema, effective_cfg.schema_suffix),
                name=f"{effective_cfg.table_prefix or ''}{canonical_target.name}",
            )

        spec = {
            "raw": raw,
            "name": action_name,
            "action_type": action_type,
            "cfg_block": cfg_block,
            "canonical_target": canonical_target,
            "target": physical_target,
        }
        action_specs.append(spec)
        by_name[action_name] = spec
        by_canonical_qualified[canonical_target.qualified_name] = spec
        by_target_name.setdefault(model_name, []).append(spec)

    def _resolve_ref(arg1: str, arg2: Optional[str], caller: str) -> Dict[str, Any]:
        if arg2 is not None:
            key = f"{arg1}.{arg2}"
            if key in by_canonical_qualified:
                return by_canonical_qualified[key]
            raise MiniDataformUnresolvedRefError(
                f"Action {caller!r} references unknown target ${{ref({arg1!r}, {arg2!r})}}"
            )
        if arg1 in by_name:
            return by_name[arg1]
        candidates = by_target_name.get(arg1, [])
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            raise MiniDataformCompileError(
                f"Ambiguous ${{ref({arg1!r})}} in {caller!r}; qualify with schema"
            )
        raise MiniDataformUnresolvedRefError(
            f"Action {caller!r} references unknown target ${{ref({arg1!r})}}"
        )

    def _expand_sql(sql_str: str, owner_spec: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
        deps_found: List[Dict[str, Any]] = []
        seen_dep_names: set[str] = set()

        def _replace_var(match: re.Match[str]) -> str:
            var_name = match.group(2)
            if var_name not in effective_cfg.vars:
                raise MiniDataformCompileError(
                    f"Action {owner_spec['name']!r} references undefined var {var_name!r}",
                    reason_code="UNDEFINED_VAR",
                )
            return str(effective_cfg.vars[var_name])

        def _replace_ref(match: re.Match[str]) -> str:
            arg1 = match.group(2)
            arg2 = match.group(4)
            dep_spec = _resolve_ref(arg1, arg2, owner_spec["name"])
            dep_name = dep_spec["name"]
            if dep_name not in seen_dep_names:
                seen_dep_names.add(dep_name)
                deps_found.append(dep_spec)
            return dep_spec["target"].qualified_name

        step1 = _VAR_MACRO_RE.sub(_replace_var, sql_str)
        step2 = _SELF_MACRO_RE.sub(owner_spec["target"].qualified_name, step1)
        step3 = _REF_MACRO_RE.sub(_replace_ref, step2)
        return step3, deps_found

    # Pass 2: expand macros & construct CompilationAction nodes
    compiled_actions: List[CompilationAction] = []
    warnings: List[CompilationWarning] = []
    deps_map: Dict[str, Tuple[str, ...]] = {}
    declaration_order: List[str] = []

    for spec in action_specs:
        raw = spec["raw"]
        cfg_block = spec["cfg_block"]
        action_name = spec["name"]
        action_type = spec["action_type"]
        declaration_order.append(action_name)

        raw_queries = raw.get("queries")
        if raw_queries is not None:
            raw_sql = ";\n".join(str(q).strip() for q in raw_queries if str(q).strip())
        else:
            raw_sql = str(raw.get("sql", "")).strip()

        full_refresh_sql: Optional[str] = None
        incremental_sql: Optional[str] = None
        if action_type == ActionType.INCREMENTAL:
            full_raw, has_when_inc = _expand_when_incremental(
                raw_sql,
                action_name=action_name,
                action_type=action_type,
                include_incremental=False,
            )
            inc_raw, _ = _expand_when_incremental(
                raw_sql,
                action_name=action_name,
                action_type=action_type,
                include_incremental=True,
            )
            if not has_when_inc:
                warnings.append(
                    CompilationWarning(
                        action_name=action_name,
                        reason_code="INCREMENTAL_DEGENERATED_TO_FULL",
                        message=(
                            f"Incremental action {action_name!r} lacks ${{when(incremental(), ...)}}; "
                            f"every run will scan the full source."
                        ),
                    )
                )
            full_refresh_sql, full_deps = _expand_sql(full_raw, spec)
            incremental_sql, inc_deps = _expand_sql(inc_raw, spec)
            found_deps: List[Dict[str, Any]] = []
            seen_dep_names: set[str] = set()
            for dep in (*full_deps, *inc_deps):
                if dep["name"] not in seen_dep_names:
                    seen_dep_names.add(dep["name"])
                    found_deps.append(dep)
            if non_hermetic_sample is not None:
                prefix_comment = f"-- non_hermetic_compiled_at={non_hermetic_sample}\n"
                full_refresh_sql = f"{prefix_comment}{full_refresh_sql}"
                incremental_sql = f"{prefix_comment}{incremental_sql}"
            expanded_sql = incremental_sql
        else:
            checked_raw, _ = _expand_when_incremental(
                raw_sql,
                action_name=action_name,
                action_type=action_type,
                include_incremental=False,
            )
            expanded_sql, found_deps = _expand_sql(checked_raw, spec)
            if non_hermetic_sample is not None and action_type != ActionType.DECLARATION:
                expanded_sql = f"-- non_hermetic_compiled_at={non_hermetic_sample}\n{expanded_sql}"

        if action_type == ActionType.OPERATIONS:
            queries = _split_sql_statements(expanded_sql)
        else:
            queries = (expanded_sql,) if expanded_sql else ()

        dep_names = tuple(d["name"] for d in found_deps)
        dep_targets = tuple(d["target"] for d in found_deps)
        deps_map[action_name] = dep_names

        target_table = cfg_block.get("targetTable")
        if target_table is not None:
            target_table = str(target_table)

        unique_key = tuple(str(k) for k in (cfg_block.get("uniqueKey") or ()))

        compiled_actions.append(
            CompilationAction(
                name=action_name,
                action_type=action_type,
                canonical_target=spec["canonical_target"],
                target=spec["target"],
                dependency_targets=dep_targets,
                dependency_names=dep_names,
                expanded_sql=expanded_sql,
                queries=queries,
                raw_sql=raw_sql,
                full_refresh_sql=full_refresh_sql,
                incremental_sql=incremental_sql,
                unique_key=unique_key,
                depend_on_dependency_assertions=bool(
                    cfg_block.get("dependOnDependencyAssertions", False)
                ),
                target_table=target_table,
                description=str(cfg_block.get("description", "")),
                config=cfg_block,
            )
        )

    execution_order = _topological_sort(declaration_order, deps_map)
    project_id = str(project_def.get("project_id", "mini_dataform_project"))

    hash_payload: Dict[str, Any] = {
        "project_id": project_id,
        "git_commit_sha": git_commit_sha,
        "is_hermetic": not non_hermetic,
        "codeCompilationConfig": effective_cfg.to_dict(),
        "execution_order": list(execution_order),
        "actions": [a.to_dict() for a in compiled_actions],
    }
    if non_hermetic_sample is not None:
        hash_payload["non_hermetic_clock_sample"] = non_hermetic_sample

    content_hash = canonical_sha256(hash_payload)
    compilation_id = f"cr-{content_hash.split(':', 1)[1][:12]}"

    return CompilationResult(
        project_id=project_id,
        content_hash=content_hash,
        compilation_id=compilation_id,
        compiled_at=compiled_at,
        expires_at=expires_at,
        is_hermetic=not non_hermetic,
        config=effective_cfg,
        actions=tuple(compiled_actions),
        execution_order=execution_order,
        warnings=tuple(warnings),
        git_commit_sha=git_commit_sha,
        non_hermetic_clock_sample=non_hermetic_sample,
    )


def effective_dependency_map(compilation: CompilationResult) -> Dict[str, Tuple[str, ...]]:
    """Build effective DAG edges including action-level assertion gating."""
    actions_by_name = {a.name: a for a in compilation.actions}
    assertions = [a for a in compilation.actions if a.action_type == ActionType.ASSERTION]

    assertion_targets_by_dep: Dict[str, List[str]] = {}
    for act in assertions:
        matched_upstreams = set(act.dependency_names)
        if act.target_table:
            for cand in compilation.actions:
                if act.target_table in (
                    cand.name,
                    cand.canonical_target.name,
                    cand.canonical_target.qualified_name,
                    cand.target.name,
                    cand.target.qualified_name,
                ):
                    matched_upstreams.add(cand.name)
        for up_name in matched_upstreams:
            assertion_targets_by_dep.setdefault(up_name, []).append(act.name)

    eff: Dict[str, Tuple[str, ...]] = {}
    for act in compilation.actions:
        deps = list(act.dependency_names)
        if act.depend_on_dependency_assertions and act.action_type != ActionType.ASSERTION:
            for dep_name in act.dependency_names:
                for assert_name in assertion_targets_by_dep.get(dep_name, ()):
                    if assert_name != act.name and assert_name not in deps:
                        deps.append(assert_name)
        eff[act.name] = tuple(deps)
    return {k: eff[k] for k in actions_by_name}


def resolve_target_selector(selector: str, compilation: CompilationResult) -> str:
    """Resolve action name or canonical/physical target name inside CompilationResult."""
    for act in compilation.actions:
        if selector in (
            act.name,
            act.canonical_target.qualified_name,
            act.canonical_target.full_name,
            act.target.qualified_name,
            act.target.full_name,
        ):
            return act.name
    raise MiniDataformCompileError(
        f"Unknown included target {selector!r} in CompilationResult {compilation.compilation_id!r}"
    )


def select_subgraph(
    compilation: CompilationResult,
    invocation_cfg: InvocationConfig,
    eff_deps: Optional[Mapping[str, Tuple[str, ...]]] = None,
) -> Tuple[str, ...]:
    """Select topologically sorted action subgraph matching InvocationConfig."""
    deps_lookup = eff_deps if eff_deps is not None else effective_dependency_map(compilation)
    if not invocation_cfg.included_targets:
        selected = set(compilation.execution_order)
    else:
        selected = {
            resolve_target_selector(sel, compilation)
            for sel in invocation_cfg.included_targets
        }

        if invocation_cfg.transitive_dependencies_included:
            queue = list(selected)
            while queue:
                cur = queue.pop(0)
                for dep in deps_lookup.get(cur, ()):
                    if dep not in selected:
                        selected.add(dep)
                        queue.append(dep)

        if invocation_cfg.transitive_dependents_included:
            rev: Dict[str, List[str]] = {a.name: [] for a in compilation.actions}
            for act_name, deps in deps_lookup.items():
                for dep in deps:
                    rev.setdefault(dep, []).append(act_name)
            queue = list(selected)
            while queue:
                cur = queue.pop(0)
                for child in rev.get(cur, ()):
                    if child not in selected:
                        selected.add(child)
                        queue.append(child)

    sub_order_hint = [n for n in compilation.execution_order if n in selected]
    sub_deps = {
        n: tuple(d for d in deps_lookup[n] if d in selected)
        for n in sub_order_hint
    }
    return _topological_sort(sub_order_hint, sub_deps)


def dry_run(
    compilation: CompilationResult,
    invocation_config: Optional[InvocationConfig] = None,
) -> DryRunResult:
    """Compute write-impact preview without opening a DB connection or executing SQL."""
    cfg = invocation_config or InvocationConfig()
    eff_deps = effective_dependency_map(compilation)
    ordered_names = select_subgraph(compilation, cfg, eff_deps)

    overwritten_tables: List[Target] = []
    view_targets: List[Target] = []
    assertion_targets: List[Target] = []
    operations_targets: List[Target] = []
    declaration_targets: List[Target] = []

    for name in ordered_names:
        act = compilation.get_action(name)
        if act.action_type in (ActionType.TABLE, ActionType.INCREMENTAL):
            overwritten_tables.append(act.target)
        elif act.action_type == ActionType.VIEW:
            view_targets.append(act.target)
        elif act.action_type == ActionType.ASSERTION:
            assertion_targets.append(act.target)
        elif act.action_type == ActionType.OPERATIONS:
            operations_targets.append(act.target)
        elif act.action_type == ActionType.DECLARATION:
            declaration_targets.append(act.target)

    return DryRunResult(
        compilation_id=compilation.compilation_id,
        compilation_hash=compilation.content_hash,
        selected_targets=ordered_names,
        overwritten_tables=tuple(overwritten_tables),
        view_targets=tuple(view_targets),
        assertion_targets=tuple(assertion_targets),
        operations_targets=tuple(operations_targets),
        declaration_targets=tuple(declaration_targets),
        executed_sql_count=0,
    )
