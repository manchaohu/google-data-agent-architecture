"""Immutable models, enums, and domain exceptions for the Mini Dataform simulator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from types import MappingProxyType
from typing import Any, Dict, Iterable, Literal, Mapping, Optional, Tuple


class MiniDataformError(Exception):
    """Base error raised by the Mini Dataform simulator."""

    def __init__(self, message: str, *, reason_code: str = "MINI_DATAFORM_ERROR") -> None:
        super().__init__(message)
        self.reason_code = reason_code


class MiniDataformCompileError(MiniDataformError):
    """Raised when project compilation fails validation or macro expansion."""

    def __init__(self, message: str, *, reason_code: str = "COMPILATION_ERROR") -> None:
        super().__init__(message, reason_code=reason_code)


class MiniDataformCyclicDependencyError(MiniDataformCompileError):
    """Raised when the compiled action DAG contains a dependency cycle."""

    def __init__(self, message: str) -> None:
        super().__init__(message, reason_code="CYCLIC_DEPENDENCY")


class MiniDataformUnresolvedRefError(MiniDataformCompileError):
    """Raised when a ${ref(...)} macro points to an unknown target."""

    def __init__(self, message: str) -> None:
        super().__init__(message, reason_code="UNRESOLVED_REFERENCE")


class MiniDataformExpiredError(MiniDataformError):
    """Raised when attempting to execute a CompilationResult older than 24 hours."""

    def __init__(self, message: str) -> None:
        super().__init__(message, reason_code="COMPILATION_EXPIRED")


class MiniDataformExecutionError(MiniDataformError):
    """Raised when workflow execution configuration or SQL runtime invariants fail."""

    def __init__(self, message: str, *, reason_code: str = "EXECUTION_ERROR") -> None:
        super().__init__(message, reason_code=reason_code)


class MiniDataformUnsupportedEngineError(MiniDataformError):
    """Raised when native DuckDB multi-schema capability is unavailable (compat mode)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, reason_code="UNSUPPORTED_COMPAT_ENGINE")


class ActionType(str, Enum):
    """Supported Dataform-like action types in the educational subset."""

    TABLE = "table"
    INCREMENTAL = "incremental"
    VIEW = "view"
    ASSERTION = "assertion"
    OPERATIONS = "operations"
    DECLARATION = "declaration"


class ActionExecutionStatus(str, Enum):
    """Execution states of an action inside a WorkflowInvocation (Appendix A: SKIPPED)."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    SKIPPED = "SKIPPED"


@dataclass(frozen=True)
class Target:
    """Logical canonicalTarget or physical target descriptor."""

    database: str
    schema: str
    name: str

    @property
    def qualified_name(self) -> str:
        """Return schema-qualified identifier executable inside DuckDB."""
        return f"{self.schema}.{self.name}"

    @property
    def full_name(self) -> str:
        """Return three-part database.schema.name descriptor."""
        return f"{self.database}.{self.schema}.{self.name}"

    def to_dict(self) -> Dict[str, str]:
        return {"database": self.database, "schema": self.schema, "name": self.name}


@dataclass(frozen=True)
class CodeCompilationConfig:
    """Compilation overrides mirroring Dataform CodeCompilationConfig."""

    DEFAULT_DATABASE = "mini_commerce_dw"
    DEFAULT_SCHEMA = "dwd_commerce"

    default_database: Optional[str] = None
    default_schema: Optional[str] = None
    assertion_schema: Optional[str] = None
    schema_suffix: Optional[str] = None
    table_prefix: Optional[str] = None
    vars: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "vars", MappingProxyType(dict(self.vars or {})))

    @classmethod
    def from_project_defaults(
        cls,
        default_cfg: Optional[Mapping[str, Any]] = None,
        override: Optional["CodeCompilationConfig"] = None,
    ) -> "CodeCompilationConfig":
        """Build effective config from project defaults and optional caller overrides.

        Field-level precedence: explicit non-None override > project default > class default.
        ``vars`` are merged by key (override keys overwrite project default keys).
        """
        defaults = default_cfg or {}

        def _pick_str(override_val: Optional[str], default_key: str, fallback: str) -> str:
            if override_val is not None:
                return str(override_val)
            if default_key in defaults and defaults[default_key] is not None:
                return str(defaults[default_key])
            return fallback

        def _pick_opt_str(override_val: Optional[str], default_key: str) -> Optional[str]:
            if override_val is not None:
                return str(override_val)
            if default_key in defaults and defaults[default_key] is not None:
                return str(defaults[default_key])
            return None

        merged_vars: Dict[str, Any] = dict(defaults.get("vars") or {})
        if override is not None and override.vars:
            merged_vars.update(dict(override.vars))

        return cls(
            default_database=_pick_str(
                override.default_database if override is not None else None,
                "defaultDatabase",
                cls.DEFAULT_DATABASE,
            ),
            default_schema=_pick_str(
                override.default_schema if override is not None else None,
                "defaultSchema",
                cls.DEFAULT_SCHEMA,
            ),
            assertion_schema=_pick_opt_str(
                override.assertion_schema if override is not None else None,
                "assertionSchema",
            ),
            schema_suffix=_pick_str(
                override.schema_suffix if override is not None else None,
                "schemaSuffix",
                "",
            ),
            table_prefix=_pick_str(
                override.table_prefix if override is not None else None,
                "tablePrefix",
                "",
            ),
            vars=merged_vars,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "defaultDatabase": (
                self.default_database if self.default_database is not None else self.DEFAULT_DATABASE
            ),
            "defaultSchema": (
                self.default_schema if self.default_schema is not None else self.DEFAULT_SCHEMA
            ),
            "assertionSchema": self.assertion_schema,
            "schemaSuffix": self.schema_suffix if self.schema_suffix is not None else "",
            "tablePrefix": self.table_prefix if self.table_prefix is not None else "",
            "vars": {k: self.vars[k] for k in sorted(self.vars)},
        }


@dataclass(frozen=True)
class CompilationAction:
    """Immutable compiled action node with dual targets and expanded SQL."""

    name: str
    action_type: ActionType
    canonical_target: Target
    target: Target
    dependency_targets: Tuple[Target, ...]
    dependency_names: Tuple[str, ...]
    expanded_sql: str
    queries: Tuple[str, ...]
    raw_sql: str
    full_refresh_sql: Optional[str] = None
    incremental_sql: Optional[str] = None
    unique_key: Tuple[str, ...] = ()
    depend_on_dependency_assertions: bool = False
    target_table: Optional[str] = None
    description: str = ""
    config: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "config", MappingProxyType(dict(self.config)))

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "name": self.name,
            "action_type": self.action_type.value,
            "canonicalTarget": self.canonical_target.to_dict(),
            "target": self.target.to_dict(),
            "dependencyTargets": [d.to_dict() for d in self.dependency_targets],
            "dependencyNames": list(self.dependency_names),
            "expanded_sql": self.expanded_sql,
            "queries": list(self.queries),
            "uniqueKey": list(self.unique_key),
            "dependOnDependencyAssertions": self.depend_on_dependency_assertions,
            "targetTable": self.target_table,
            "description": self.description,
        }
        if self.full_refresh_sql is not None:
            payload["full_refresh_sql"] = self.full_refresh_sql
        if self.incremental_sql is not None:
            payload["incremental_sql"] = self.incremental_sql
        return payload


@dataclass(frozen=True)
class CompilationWarning:
    """Non-fatal compilation warning (e.g. incremental degenerated to full refresh)."""

    action_name: str
    reason_code: str
    message: str

    def to_dict(self) -> Dict[str, str]:
        return {
            "action_name": self.action_name,
            "reason_code": self.reason_code,
            "message": self.message,
        }


@dataclass(frozen=True)
class DryRunResult:
    """Zero-execution subgraph impact preview computed from a CompilationResult."""

    compilation_id: str
    compilation_hash: str
    selected_targets: Tuple[str, ...]
    overwritten_tables: Tuple[Target, ...]
    view_targets: Tuple[Target, ...]
    assertion_targets: Tuple[Target, ...]
    operations_targets: Tuple[Target, ...]
    declaration_targets: Tuple[Target, ...]
    executed_sql_count: int = 0

    @property
    def overwritten_table_count(self) -> int:
        return len(self.overwritten_tables)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "compilation_id": self.compilation_id,
            "compilation_hash": self.compilation_hash,
            "selected_targets": list(self.selected_targets),
            "overwritten_table_count": self.overwritten_table_count,
            "overwritten_tables": [t.qualified_name for t in self.overwritten_tables],
            "view_targets": [t.qualified_name for t in self.view_targets],
            "assertion_targets": [t.qualified_name for t in self.assertion_targets],
            "operations_targets": [t.qualified_name for t in self.operations_targets],
            "declaration_targets": [t.qualified_name for t in self.declaration_targets],
            "executed_sql_count": self.executed_sql_count,
        }


@dataclass(frozen=True)
class CompilationResult:
    """Immutable compiled graph snapshot with deterministic hash and 24h TTL."""

    project_id: str
    content_hash: str
    compilation_id: str
    compiled_at: datetime
    expires_at: datetime
    is_hermetic: bool
    config: CodeCompilationConfig
    actions: Tuple[CompilationAction, ...]
    execution_order: Tuple[str, ...]
    warnings: Tuple[CompilationWarning, ...] = ()
    git_commit_sha: Optional[str] = None
    non_hermetic_clock_sample: Optional[str] = None

    def get_action(self, name: str) -> CompilationAction:
        """Return compiled action by action name, raising KeyError if absent."""
        for act in self.actions:
            if act.name == name:
                return act
        raise KeyError(f"Unknown compiled action: {name!r}")

    def is_expired(self, at_time: datetime) -> bool:
        """Return True if at_time meets or exceeds the 24-hour expiration timestamp."""
        return at_time >= self.expires_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_id": self.project_id,
            "content_hash": self.content_hash,
            "compilation_id": self.compilation_id,
            "compiled_at": self.compiled_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "is_hermetic": self.is_hermetic,
            "git_commit_sha": self.git_commit_sha,
            "codeCompilationConfig": self.config.to_dict(),
            "execution_order": list(self.execution_order),
            "actions": [a.to_dict() for a in self.actions],
            "warnings": [w.to_dict() for w in self.warnings],
        }


@dataclass(frozen=True)
class InvocationConfig:
    """Subgraph selection and write-mode controls for workflow execution."""

    included_targets: Tuple[str, ...] = ()
    transitive_dependencies_included: bool = False
    transitive_dependents_included: bool = False
    fully_refresh_incremental_tables_enabled: bool = False
    incremental_write_mode: Literal["merge", "insert"] = "merge"

    def __post_init__(self) -> None:
        if isinstance(self.included_targets, str):
            object.__setattr__(self, "included_targets", (self.included_targets,))
        else:
            object.__setattr__(self, "included_targets", tuple(self.included_targets))
        if self.incremental_write_mode not in ("merge", "insert"):
            raise ValueError(
                f"incremental_write_mode must be 'merge' or 'insert', got {self.incremental_write_mode!r}"
            )


@dataclass(frozen=True)
class TableSnapshot:
    """Metadata for a pre-action snapshot captured for Time Travel approximation."""

    snapshot_id: str
    invocation_id: str
    step_index: int
    action_name: str
    target_key: str
    schema: str
    table_name: str
    existed_before: bool
    object_type: Optional[str]
    snapshot_table: Optional[str]
    captured_at: str
    row_count: Optional[int]
    view_definition: Optional[str] = None


@dataclass
class ActionExecutionRecord:
    """Runtime execution trace for one action in a WorkflowInvocation."""

    step_index: int
    action_name: str
    action_type: ActionType
    target: Target
    status: ActionExecutionStatus
    state_history: list[str]
    rows_affected: int = 0
    violation_count: Optional[int] = None
    write_strategy: Optional[str] = None
    snapshot_id: Optional[str] = None
    executed_sql: str = ""
    error_code: Optional[str] = None
    error_message: Optional[str] = None


@dataclass
class WorkflowInvocationResult:
    """Execution outcome across all scheduled actions in one invocation."""

    invocation_id: str
    compilation_hash: str
    status: str
    selected_targets: Tuple[str, ...]
    action_records: Tuple[ActionExecutionRecord, ...]
    snapshots: Tuple[TableSnapshot, ...]
    started_at: str
    finished_at: str
    cancelled: bool = False
    error_code: Optional[str] = None
    error_message: Optional[str] = None

    def get_record(self, action_name: str) -> ActionExecutionRecord:
        """Return ActionExecutionRecord for action_name."""
        for rec in self.action_records:
            if rec.action_name == action_name:
                return rec
        raise KeyError(f"Action {action_name!r} was not scheduled in invocation {self.invocation_id}")

    def status_by_action(self) -> Dict[str, ActionExecutionStatus]:
        """Return mapping of action_name -> final ActionExecutionStatus."""
        return {rec.action_name: rec.status for rec in self.action_records}
