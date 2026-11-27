"""DuckDB-backed DAG executor, assertion gating, incremental MERGE/INSERT, and snapshot restore."""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Mapping, Optional, Tuple

from ..engine import EngineConnection
from .clock import coerce_clock
from .compiler import (
    compile_project,
    effective_dependency_map,
    resolve_target_selector,
    select_subgraph,
)
from .models import (
    ActionExecutionRecord,
    ActionExecutionStatus,
    ActionType,
    CodeCompilationConfig,
    CompilationAction,
    CompilationResult,
    InvocationConfig,
    MiniDataformError,
    MiniDataformExecutionError,
    MiniDataformExpiredError,
    MiniDataformUnsupportedEngineError,
    TableSnapshot,
    WorkflowInvocationResult,
)

_SNAPSHOT_SCHEMA = "_mini_dataform_snapshots"
_SAFE_IDENT_RE = re.compile(r"[^A-Za-z0-9_]+")


class MiniDataformSimulator:
    """Executes compiled Mini Dataform DAGs on a native DuckDB connection."""

    def __init__(self, conn: EngineConnection, *, clock: Optional[object] = None) -> None:
        caps = conn.capabilities
        if caps.engine_mode != "native" or not caps.supports_schemas:
            raise MiniDataformUnsupportedEngineError(
                f"Mini Dataform simulator requires native DuckDB multi-schema capability; "
                f"compat mode ({caps.engine_label}) is unsupported."
            )
        self.conn = conn
        self.clock = clock
        self._clock_fn = coerce_clock(clock)
        self._invocation_seq = 0
        self._snapshot_seq = 0
        self._snapshots_by_id: Dict[str, TableSnapshot] = {}
        self._snapshots_by_invocation: Dict[str, List[TableSnapshot]] = {}

    def compile(
        self,
        project_def: Mapping[str, object],
        config: Optional[CodeCompilationConfig] = None,
        *,
        non_hermetic: bool = False,
        git_commit_sha: Optional[str] = None,
    ) -> CompilationResult:
        """Compile project_def using this simulator's configured clock."""
        return compile_project(
            project_def,
            config,
            clock=self.clock,
            non_hermetic=non_hermetic,
            git_commit_sha=git_commit_sha,
        )

    @staticmethod
    def _effective_dependency_map(
        compilation: CompilationResult,
    ) -> Dict[str, Tuple[str, ...]]:
        """Build effective DAG edges including action-level assertion gating."""
        return effective_dependency_map(compilation)

    @staticmethod
    def _resolve_target_selector(
        selector: str, compilation: CompilationResult
    ) -> str:
        return resolve_target_selector(selector, compilation)

    def _select_subgraph(
        self,
        compilation: CompilationResult,
        invocation_cfg: InvocationConfig,
        eff_deps: Mapping[str, Tuple[str, ...]],
    ) -> Tuple[str, ...]:
        return select_subgraph(compilation, invocation_cfg, eff_deps)

    def _object_type_in_duckdb(self, schema: str, table_name: str) -> Optional[str]:
        rows = self.conn.execute_dicts(
            "SELECT table_type FROM information_schema.tables "
            "WHERE table_schema = ? AND table_name = ?",
            (schema, table_name),
        )
        if not rows:
            return None
        return str(rows[0]["table_type"])

    def _view_definition_in_duckdb(self, schema: str, view_name: str) -> Optional[str]:
        rows = self.conn.execute_dicts(
            "SELECT view_definition FROM information_schema.views "
            "WHERE table_schema = ? AND table_name = ?",
            (schema, view_name),
        )
        if not rows or rows[0].get("view_definition") is None:
            return None
        return str(rows[0]["view_definition"])

    def _capture_pre_action_snapshot(
        self,
        *,
        invocation_id: str,
        step_index: int,
        action: CompilationAction,
    ) -> Optional[TableSnapshot]:
        if action.action_type not in (
            ActionType.TABLE,
            ActionType.INCREMENTAL,
            ActionType.OPERATIONS,
            ActionType.VIEW,
        ):
            return None

        target = action.target
        obj_type = self._object_type_in_duckdb(target.schema, target.name)
        self._snapshot_seq += 1
        snap_id = f"snap_{self._snapshot_seq:04d}"
        captured_at = self._clock_fn().isoformat()

        if action.action_type == ActionType.VIEW:
            if obj_type == "VIEW":
                view_def = self._view_definition_in_duckdb(target.schema, target.name)
                snap = TableSnapshot(
                    snapshot_id=snap_id,
                    invocation_id=invocation_id,
                    step_index=step_index,
                    action_name=action.name,
                    target_key=target.qualified_name,
                    schema=target.schema,
                    table_name=target.name,
                    existed_before=True,
                    object_type=obj_type,
                    snapshot_table=None,
                    captured_at=captured_at,
                    row_count=None,
                    view_definition=view_def,
                )
            else:
                snap = TableSnapshot(
                    snapshot_id=snap_id,
                    invocation_id=invocation_id,
                    step_index=step_index,
                    action_name=action.name,
                    target_key=target.qualified_name,
                    schema=target.schema,
                    table_name=target.name,
                    existed_before=False,
                    object_type=obj_type,
                    snapshot_table=None,
                    captured_at=captured_at,
                    row_count=None,
                    view_definition=None,
                )
        elif obj_type == "BASE TABLE":
            self.conn.execute(f"CREATE SCHEMA IF NOT EXISTS {_SNAPSHOT_SCHEMA}")
            safe_name = _SAFE_IDENT_RE.sub("_", target.qualified_name)
            snap_table = f"{_SNAPSHOT_SCHEMA}.s{self._snapshot_seq:04d}_{safe_name}"
            self.conn.execute(
                f"CREATE OR REPLACE TABLE {snap_table} AS SELECT * FROM {target.qualified_name}"
            )
            row_count = int(
                self.conn.execute_dicts(f"SELECT COUNT(*) AS cnt FROM {snap_table}")[0]["cnt"]
            )
            snap = TableSnapshot(
                snapshot_id=snap_id,
                invocation_id=invocation_id,
                step_index=step_index,
                action_name=action.name,
                target_key=target.qualified_name,
                schema=target.schema,
                table_name=target.name,
                existed_before=True,
                object_type=obj_type,
                snapshot_table=snap_table,
                captured_at=captured_at,
                row_count=row_count,
                view_definition=None,
            )
        else:
            snap = TableSnapshot(
                snapshot_id=snap_id,
                invocation_id=invocation_id,
                step_index=step_index,
                action_name=action.name,
                target_key=target.qualified_name,
                schema=target.schema,
                table_name=target.name,
                existed_before=False,
                object_type=obj_type,
                snapshot_table=None,
                captured_at=captured_at,
                row_count=None,
                view_definition=None,
            )

        self._snapshots_by_id[snap_id] = snap
        self._snapshots_by_invocation.setdefault(invocation_id, []).append(snap)
        return snap

    def _run_action_sql(
        self,
        action: CompilationAction,
        invocation_cfg: InvocationConfig,
        *,
        merge_failpoint: Optional[str] = None,
    ) -> Tuple[int, Optional[int], str, str]:
        """Execute a single compiled action against DuckDB, returning execution metrics."""
        if action.action_type == ActionType.DECLARATION:
            return 0, None, "DECLARATION_NOOP", ""

        target = action.target
        qname = target.qualified_name
        self.conn.execute(f"CREATE SCHEMA IF NOT EXISTS {target.schema}")

        if action.action_type == ActionType.VIEW:
            ddl = f"CREATE OR REPLACE VIEW {qname} AS {action.expanded_sql}"
            self.conn.execute(ddl)
            return 0, None, "CREATE_OR_REPLACE_VIEW", ddl

        if action.action_type == ActionType.TABLE:
            ddl = f"CREATE OR REPLACE TABLE {qname} AS {action.expanded_sql}"
            self.conn.execute(ddl)
            cnt = int(self.conn.execute_dicts(f"SELECT COUNT(*) AS cnt FROM {qname}")[0]["cnt"])
            return cnt, None, "CREATE_OR_REPLACE_TABLE", ddl

        if action.action_type == ActionType.INCREMENTAL:
            existing_type = self._object_type_in_duckdb(target.schema, target.name)
            use_full_refresh = (
                existing_type != "BASE TABLE"
                or invocation_cfg.fully_refresh_incremental_tables_enabled
            )
            if use_full_refresh:
                selected_sql = (
                    action.full_refresh_sql
                    if action.full_refresh_sql is not None
                    else action.expanded_sql
                )
            else:
                selected_sql = (
                    action.incremental_sql
                    if action.incremental_sql is not None
                    else action.expanded_sql
                )

            stage_name = "__mdf_stage"
            self.conn.execute(f"CREATE OR REPLACE TEMP TABLE {stage_name} AS {selected_sql}")
            try:
                stage_cnt = int(
                    self.conn.execute_dicts(f"SELECT COUNT(*) AS cnt FROM {stage_name}")[0]["cnt"]
                )
                if use_full_refresh:
                    ddl = f"CREATE OR REPLACE TABLE {qname} AS SELECT * FROM {stage_name}"
                    self.conn.execute(ddl)
                    return (
                        stage_cnt,
                        None,
                        "FULL_REFRESH_CREATE_OR_REPLACE",
                        f"-- full_refresh\n{selected_sql}\n-- materialized: {ddl}",
                    )

                if invocation_cfg.incremental_write_mode == "insert":
                    dml = f"INSERT INTO {qname} SELECT * FROM {stage_name}"
                    self.conn.execute(dml)
                    return (
                        stage_cnt,
                        None,
                        "INSERT_APPEND",
                        f"-- incremental_insert\n{selected_sql}\n-- materialized: {dml}",
                    )

                if not action.unique_key:
                    raise MiniDataformExecutionError(
                        f"Incremental action {action.name!r} requires non-empty uniqueKey for MERGE mode",
                        reason_code="MISSING_UNIQUE_KEY",
                    )

                key_cols = ", ".join(action.unique_key)
                dup_rows = self.conn.execute_dicts(
                    f"SELECT 1 FROM {stage_name} GROUP BY {key_cols} HAVING COUNT(*) > 1 LIMIT 1"
                )
                if dup_rows:
                    raise MiniDataformExecutionError(
                        f"Incremental MERGE for {action.name!r} failed: duplicate uniqueKey {list(action.unique_key)} in source stage",
                        reason_code="MERGE_DUPLICATE_SOURCE_KEY",
                    )

                join_cond = " AND ".join(
                    f"tgt.{k} IS NOT DISTINCT FROM src.{k}" for k in action.unique_key
                )
                # DuckDB 1.1.3 does not support native MERGE INTO syntax, so emulate
                # atomic uniqueKey MERGE using transactional DELETE ... USING + INSERT.
                del_sql = f"DELETE FROM {qname} AS tgt USING {stage_name} AS src WHERE {join_cond}"
                ins_sql = f"INSERT INTO {qname} SELECT * FROM {stage_name}"
                self.conn.execute("BEGIN TRANSACTION")
                try:
                    self.conn.execute(del_sql)
                    if merge_failpoint == "after_delete":
                        raise MiniDataformExecutionError(
                            f"Injected MERGE failpoint 'after_delete' on {action.name!r}",
                            reason_code="MERGE_FAILPOINT",
                        )
                    self.conn.execute(ins_sql)
                    self.conn.execute("COMMIT")
                except Exception:
                    try:
                        self.conn.execute("ROLLBACK")
                    except Exception:
                        pass
                    raise
                return (
                    stage_cnt,
                    None,
                    "UNIQUE_KEY_MERGE",
                    f"-- incremental_merge\n{selected_sql}\n-- materialized: {del_sql}; {ins_sql}",
                )
            finally:
                try:
                    self.conn.execute(f"DROP TABLE IF EXISTS {stage_name}")
                except Exception:
                    pass

        if action.action_type == ActionType.ASSERTION:
            ddl = f"CREATE OR REPLACE VIEW {qname} AS {action.expanded_sql}"
            self.conn.execute(ddl)
            violations = int(
                self.conn.execute_dicts(f"SELECT COUNT(*) AS cnt FROM {qname}")[0]["cnt"]
            )
            return violations, violations, "ASSERTION_VIEW_CHECK", ddl

        if action.action_type == ActionType.OPERATIONS:
            executed: List[str] = []
            for stmt in action.queries:
                self.conn.execute(stmt)
                executed.append(stmt)
            return len(executed), None, "OPERATIONS_SCRIPT", "; ".join(executed)

        raise MiniDataformExecutionError(f"Unsupported action type: {action.action_type}")

    def execute(
        self,
        compilation: CompilationResult,
        invocation_config: Optional[InvocationConfig] = None,
        *,
        fail_at_step: Optional[int] = None,
        cancel_at_step: Optional[int] = None,
        should_cancel: Optional[
            Callable[[int, CompilationAction, Mapping[str, ActionExecutionRecord]], bool]
        ] = None,
        allow_expired: bool = False,
        merge_failpoint: Optional[str] = None,
    ) -> WorkflowInvocationResult:
        """Execute a compiled DAG (or InvocationConfig subgraph) on DuckDB."""
        if merge_failpoint is not None and merge_failpoint != "after_delete":
            raise ValueError(
                f"Unsupported merge_failpoint {merge_failpoint!r}; expected None or 'after_delete'"
            )
        now_dt = self._clock_fn()
        if not allow_expired and compilation.is_expired(now_dt):
            raise MiniDataformExpiredError(
                f"CompilationResult {compilation.compilation_id} expired at "
                f"{compilation.expires_at.isoformat()} (current clock {now_dt.isoformat()})"
            )

        cfg = invocation_config or InvocationConfig()
        eff_deps = self._effective_dependency_map(compilation)
        ordered_names = self._select_subgraph(compilation, cfg, eff_deps)
        selected_set = set(ordered_names)

        self._invocation_seq += 1
        invocation_id = f"inv-{self._invocation_seq:04d}"
        started_at = now_dt.isoformat()

        records: Dict[str, ActionExecutionRecord] = {}
        ordered_records: List[ActionExecutionRecord] = []
        for idx, name in enumerate(ordered_names, start=1):
            act = compilation.get_action(name)
            rec = ActionExecutionRecord(
                step_index=idx,
                action_name=name,
                action_type=act.action_type,
                target=act.target,
                status=ActionExecutionStatus.PENDING,
                state_history=[ActionExecutionStatus.PENDING.value],
            )
            records[name] = rec
            ordered_records.append(rec)

        snapshots: List[TableSnapshot] = []
        cancelled = False
        has_failure = False

        for rec in ordered_records:
            idx = rec.step_index
            act = compilation.get_action(rec.action_name)

            if (cancel_at_step is not None and idx == cancel_at_step) or (
                should_cancel is not None and should_cancel(idx, act, records)
            ):
                cancelled = True
                for rem in ordered_records[idx - 1 :]:
                    rem.status = ActionExecutionStatus.CANCELLED
                    rem.state_history.append(ActionExecutionStatus.CANCELLED.value)
                    rem.error_message = "Workflow invocation cancelled before action start"
                break

            upstream_blocked = [
                d
                for d in eff_deps[act.name]
                if d in selected_set
                and records[d].status
                in (
                    ActionExecutionStatus.FAILED,
                    ActionExecutionStatus.SKIPPED,
                    ActionExecutionStatus.CANCELLED,
                )
            ]
            if upstream_blocked:
                rec.status = ActionExecutionStatus.SKIPPED
                rec.state_history.append(ActionExecutionStatus.SKIPPED.value)
                rec.error_message = f"Skipped due to upstream non-success: {', '.join(upstream_blocked)}"
                continue

            rec.status = ActionExecutionStatus.RUNNING
            rec.state_history.append(ActionExecutionStatus.RUNNING.value)

            snap = self._capture_pre_action_snapshot(
                invocation_id=invocation_id,
                step_index=idx,
                action=act,
            )
            if snap is not None:
                snapshots.append(snap)
                rec.snapshot_id = snap.snapshot_id

            if fail_at_step is not None and idx == fail_at_step:
                has_failure = True
                rec.status = ActionExecutionStatus.FAILED
                rec.state_history.append(ActionExecutionStatus.FAILED.value)
                rec.error_message = f"Injected failure at step {idx} ({act.name})"
                continue

            try:
                rows_affected, violations, strategy, exec_sql = self._run_action_sql(
                    act,
                    cfg,
                    merge_failpoint=merge_failpoint,
                )
                rec.rows_affected = rows_affected
                rec.violation_count = violations
                rec.write_strategy = strategy
                rec.executed_sql = exec_sql

                if act.action_type == ActionType.ASSERTION and (violations or 0) > 0:
                    has_failure = True
                    rec.status = ActionExecutionStatus.FAILED
                    rec.state_history.append(ActionExecutionStatus.FAILED.value)
                    rec.error_message = (
                        f"Assertion {act.name!r} failed with {violations} violating row(s)"
                    )
                else:
                    rec.status = ActionExecutionStatus.SUCCEEDED
                    rec.state_history.append(ActionExecutionStatus.SUCCEEDED.value)
            except MiniDataformError as exc:
                has_failure = True
                rec.status = ActionExecutionStatus.FAILED
                rec.state_history.append(ActionExecutionStatus.FAILED.value)
                rec.error_code = exc.reason_code
                rec.error_message = f"[{exc.reason_code}] {type(exc).__name__}: {exc}"
            except Exception as exc:
                has_failure = True
                rec.status = ActionExecutionStatus.FAILED
                rec.state_history.append(ActionExecutionStatus.FAILED.value)
                rec.error_code = type(exc).__name__
                rec.error_message = f"{type(exc).__name__}: {exc}"

        finished_at = self._clock_fn().isoformat()
        first_error_code: Optional[str] = None
        first_error_message: Optional[str] = None
        for rec in ordered_records:
            if rec.status == ActionExecutionStatus.FAILED:
                first_error_code = rec.error_code
                first_error_message = rec.error_message
                break

        if cancelled:
            final_status = "CANCELLED"
        elif has_failure:
            final_status = "FAILED"
        else:
            final_status = "SUCCEEDED"

        return WorkflowInvocationResult(
            invocation_id=invocation_id,
            compilation_hash=compilation.content_hash,
            status=final_status,
            selected_targets=ordered_names,
            action_records=tuple(ordered_records),
            snapshots=tuple(snapshots),
            started_at=started_at,
            finished_at=finished_at,
            cancelled=cancelled,
            error_code=first_error_code,
            error_message=first_error_message,
        )

    def list_snapshots(
        self, invocation_id: Optional[str] = None
    ) -> Tuple[TableSnapshot, ...]:
        """Return captured pre-action table snapshots (optionally filtered by invocation)."""
        if invocation_id is not None:
            return tuple(self._snapshots_by_invocation.get(invocation_id, ()))
        return tuple(self._snapshots_by_id.values())

    def restore_snapshot(self, snapshot_id: str) -> str:
        """Restore a single target table or view to a captured pre-action snapshot."""
        snap = self._snapshots_by_id.get(snapshot_id)
        if snap is None:
            raise KeyError(f"Unknown snapshot_id: {snapshot_id!r}")
        qname = f"{snap.schema}.{snap.table_name}"
        if snap.existed_before:
            self.conn.execute(f"CREATE SCHEMA IF NOT EXISTS {snap.schema}")
            if snap.view_definition is not None:
                view_sql = snap.view_definition.strip().rstrip(";")
                if re.match(r"^\s*CREATE\s+VIEW\b", view_sql, re.IGNORECASE):
                    ddl = re.sub(
                        r"^\s*CREATE\s+VIEW\b",
                        "CREATE OR REPLACE VIEW",
                        view_sql,
                        count=1,
                        flags=re.IGNORECASE,
                    )
                elif re.match(r"^\s*CREATE\s+OR\s+REPLACE\s+VIEW\b", view_sql, re.IGNORECASE):
                    ddl = view_sql
                else:
                    ddl = f"CREATE OR REPLACE VIEW {qname} AS {view_sql}"
                self.conn.execute(ddl)
            elif snap.snapshot_table is not None:
                self.conn.execute(
                    f"CREATE OR REPLACE TABLE {qname} AS SELECT * FROM {snap.snapshot_table}"
                )
        else:
            cur_type = self._object_type_in_duckdb(snap.schema, snap.table_name)
            if cur_type == "VIEW":
                self.conn.execute(f"DROP VIEW IF EXISTS {qname}")
            else:
                self.conn.execute(f"DROP TABLE IF EXISTS {qname}")
        return qname

    def restore_before_invocation(self, invocation_id: str) -> List[str]:
        """Restore all tables and views touched by an invocation back to earliest pre-run snapshots."""
        snaps = self._snapshots_by_invocation.get(invocation_id, ())
        earliest_by_target: Dict[str, TableSnapshot] = {}
        for snap in snaps:
            if snap.target_key not in earliest_by_target:
                earliest_by_target[snap.target_key] = snap

        restored: List[str] = []
        for snap in earliest_by_target.values():
            restored.append(self.restore_snapshot(snap.snapshot_id))
        return restored

    def drop_snapshots(self, invocation_id: str) -> List[str]:
        """Drop _mini_dataform_snapshots copies for invocation_id and clear metadata without altering target tables."""
        snaps = self._snapshots_by_invocation.pop(invocation_id, [])
        dropped: List[str] = []
        for snap in snaps:
            if snap.snapshot_table is not None:
                self.conn.execute(f"DROP TABLE IF EXISTS {snap.snapshot_table}")
                dropped.append(snap.snapshot_table)
            self._snapshots_by_id.pop(snap.snapshot_id, None)
        return dropped
