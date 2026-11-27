"""Shared Mini Dataform simulator for LAB-11, LAB-12, and DEMO-02 (WI-20)."""

from __future__ import annotations

from .clock import FakeClock
from .compiler import compile_project, dry_run
from .executor import MiniDataformSimulator
from .wap import (
    WAP_DEFAULT_CANDIDATE_TABLE,
    WAP_DEFAULT_OBJECT_NAME,
    WAP_DEFAULT_PUBLIC_VIEW,
    WAP_POINTER_TABLE,
    WAP_PUBLIC_SCHEMA,
    WAP_STAGING_SCHEMA,
    WapPointerState,
    WapPublishManager,
    WapPublishResult,
)
from .models import (
    ActionExecutionRecord,
    ActionExecutionStatus,
    ActionType,
    CodeCompilationConfig,
    CompilationAction,
    CompilationResult,
    CompilationWarning,
    DryRunResult,
    InvocationConfig,
    MiniDataformCompileError,
    MiniDataformCyclicDependencyError,
    MiniDataformError,
    MiniDataformExecutionError,
    MiniDataformExpiredError,
    MiniDataformUnresolvedRefError,
    MiniDataformUnsupportedEngineError,
    TableSnapshot,
    Target,
    WorkflowInvocationResult,
)

from .wap import (
    WAP_DEFAULT_CANDIDATE_TABLE,
    WAP_DEFAULT_OBJECT_NAME,
    WAP_DEFAULT_PUBLIC_VIEW,
    WAP_POINTER_TABLE,
    WAP_PUBLIC_SCHEMA,
    WAP_STAGING_SCHEMA,
    WapPointerState,
    WapPublishManager,
    WapPublishResult,
)

__all__ = [
    "ActionExecutionRecord",
    "ActionExecutionStatus",
    "ActionType",
    "CodeCompilationConfig",
    "CompilationAction",
    "CompilationResult",
    "CompilationWarning",
    "DryRunResult",
    "FakeClock",
    "InvocationConfig",
    "MiniDataformCompileError",
    "MiniDataformCyclicDependencyError",
    "MiniDataformError",
    "MiniDataformExecutionError",
    "MiniDataformExpiredError",
    "MiniDataformSimulator",
    "MiniDataformUnresolvedRefError",
    "MiniDataformUnsupportedEngineError",
    "TableSnapshot",
    "Target",
    "WAP_DEFAULT_CANDIDATE_TABLE",
    "WAP_DEFAULT_OBJECT_NAME",
    "WAP_DEFAULT_PUBLIC_VIEW",
    "WAP_POINTER_TABLE",
    "WAP_PUBLIC_SCHEMA",
    "WAP_STAGING_SCHEMA",
    "WapPointerState",
    "WapPublishManager",
    "WapPublishResult",
    "WorkflowInvocationResult",
    "compile_project",
    "dry_run",
]
