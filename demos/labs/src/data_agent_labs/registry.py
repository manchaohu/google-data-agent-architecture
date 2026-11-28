"""Single authoritative registry of companion labs and demos."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
from typing import Dict, List, Optional, Tuple, Type

from .lab_base import BaseLab


@dataclass(frozen=True)
class LabSpec:
    """Metadata and entrypoint for an official experiment or framework smoke lab."""

    lab_id: str
    title: str
    folder_name: str
    module_path: str
    class_name: str
    book_chapters: Tuple[str, ...]
    required_capabilities: Tuple[str, ...] = ()
    is_official: bool = True


EXAMPLE_LAB_SPEC = LabSpec(
    lab_id="LAB-00",
    title="框架自检示例 (Framework Smoke Example)",
    folder_name="lab00_example",
    module_path="labs.lab00_example.run_lab00",
    class_name="Lab00Example",
    book_chapters=("Framework",),
    required_capabilities=(),
    is_official=False,
)


# Official experiments are registered incrementally as WI-10..WI-41 are completed.
OFFICIAL_LABS: Tuple[LabSpec, ...] = (
    LabSpec(
        lab_id="LAB-01",
        title="任务状态与断流恢复 (Task State & Crash Recovery)",
        folder_name="lab01_task_recovery",
        module_path="labs.lab01_task_recovery.run_lab01",
        class_name="Lab01TaskRecovery",
        book_chapters=("Ch02", "Ch06 (6.2)", "Ch08 (8.1.2, 8.3.1-8.3.3)", "Ch09 (9.3.1)"),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-02",
        title="目录知识与动态上下文 (Catalog Knowledge & Dynamic Context)",
        folder_name="lab02_catalog_context",
        module_path="labs.lab02_catalog_context.run_lab02",
        class_name="Lab02CatalogContext",
        book_chapters=("Ch03 (3.2-3.7)", "Ch04 (4.1-4.7, 表 4-4)"),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-03",
        title="指标口径、Verified Queries 与缓存隔离 (Metric Semantics, Verified Queries & Cache Isolation)",
        folder_name="lab03_metrics_verified_queries",
        module_path="labs.lab03_metrics_verified_queries.run_lab03",
        class_name="Lab03MetricsVerifiedQueries",
        book_chapters=("Ch03 (3.4.2)", "Ch05 (5.1-5.6, 表 5-4/5-5, 图 5-1)"),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-04",
        title="执行权限的三层边界 (Three-Layer Execution Authorization Boundary)",
        folder_name="lab04_authz_boundary",
        module_path="labs.lab04_authz_boundary.run_lab04",
        class_name="Lab04AuthzBoundary",
        book_chapters=("Ch07 (7.4, 7.5)", "Ch12 (12.1-12.6, 表 12-6)"),
        required_capabilities=("sqlglot",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-05",
        title="运行观测与成本防重账 (Runtime Observability & Anti-Double-Counting)",
        folder_name="lab05_evidence_observability",
        module_path="labs.lab05_evidence_observability.run_lab05",
        class_name="Lab05EvidenceObservability",
        book_chapters=("Ch09 (9.1-9.3, 9.6)", "Ch13 (13.1-13.5, 表 13-4, 图 13-2)"),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-06",
        title="迟到数据、口径升级与重述账本 (Late-Arriving Data, Metric Evolution & Revision Ledger)",
        folder_name="lab06_late_data_revision",
        module_path="labs.lab06_late_data_revision.run_lab06",
        class_name="Lab06LateDataRevision",
        book_chapters=("Ch05 (5.5.2)", "Ch14 (14.1-14.5, 表 14-3/14-4/14-6)"),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="DEMO-01",
        title="从业务问题到可追溯交付 (End-to-End Business Question to Verifiable Delivery)",
        folder_name="demo01_end_to_end",
        module_path="labs.demo01_end_to_end.run_demo01",
        class_name="Demo01EndToEnd",
        book_chapters=("Ch01", "Ch06-Ch09", "Ch12", "Ch13"),
        required_capabilities=("sqlglot",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-07",
        title="目录元数据写入的陷阱 (Catalog Metadata Write Traps)",
        folder_name="lab07_catalog_metadata_write",
        module_path="labs.lab07_catalog_metadata_write.run_lab07",
        class_name="Lab07CatalogMetadataWrite",
        book_chapters=("Ch03",),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-08",
        title="任务契约与澄清路由 (Task Contract & Clarification Routing)",
        folder_name="lab08_task_contract_clarification_routing",
        module_path="labs.lab08_task_contract_clarification_routing.run_lab08",
        class_name="Lab08TaskContractClarificationRouting",
        book_chapters=("Ch01", "Ch02", "Ch06"),
        required_capabilities=("sqlglot",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-09",
        title="流式执行证据与结果完整性 (Streaming Execution Evidence & Result Completeness)",
        folder_name="lab09_streaming_evidence_completeness",
        module_path="labs.lab09_streaming_evidence_completeness.run_lab09",
        class_name="Lab09StreamingEvidenceCompleteness",
        book_chapters=("Ch07",),
        required_capabilities=("sqlglot",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-10",
        title="技术全绿不等于业务正确 (Technical Green Is Not Business Correctness)",
        folder_name="lab10_technical_success_semantic_gate",
        module_path="labs.lab10_technical_success_semantic_gate.run_lab10",
        class_name="Lab10TechnicalSuccessSemanticGate",
        book_chapters=("Ch09",),
        required_capabilities=("sqlglot", "native_duckdb"),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-11",
        title="Dataform 隔离编译与写集审查 (Dataform Isolated Compilation & Write-Set Inspection)",
        folder_name="lab11_dataform_compile_writeset",
        module_path="labs.lab11_dataform_compile_writeset.run_lab11",
        class_name="Lab11DataformCompileWriteset",
        book_chapters=("Ch10 (10.2-10.3, 表 10-2)",),
        required_capabilities=("sqlglot", "native_duckdb"),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-12",
        title="断言门禁、部分失败与恢复 (Assertion Gates, Partial Failure & Recovery)",
        folder_name="lab12_assertion_gate_recovery",
        module_path="labs.lab12_assertion_gate_recovery.run_lab12",
        class_name="Lab12AssertionGateRecovery",
        book_chapters=("Ch08 (8.4)", "Ch10 (10.4-10.6)"),
        required_capabilities=("native_duckdb",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-13",
        title="工具粒度、渐进披露与协作边界 (Tool Granularity, Progressive Disclosure & Collaboration Boundaries)",
        folder_name="lab13_tool_granularity_collaboration",
        module_path="labs.lab13_tool_granularity_collaboration.run_lab13",
        class_name="Lab13ToolGranularityCollaboration",
        book_chapters=("Ch11 (11.3-11.5)",),
        required_capabilities=("sqlglot",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-14",
        title="间接提示注入与出口门禁 (Indirect Prompt Injection & Egress Gate)",
        folder_name="lab14_indirect_prompt_injection_egress",
        module_path="labs.lab14_indirect_prompt_injection_egress.run_lab14",
        class_name="Lab14IndirectPromptInjectionEgress",
        book_chapters=("Ch12",),
        required_capabilities=("sqlglot",),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-15",
        title="评测口径与漂移哨兵 (Evaluation Metrics & Drift Sentinel)",
        folder_name="lab15_eval_drift_sentinel",
        module_path="labs.lab15_eval_drift_sentinel.run_lab15",
        class_name="Lab15EvalDriftSentinel",
        book_chapters=("Ch13",),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="LAB-16",
        title="试点验收框架 T01–T15 (Pilot Acceptance Framework T01–T15)",
        folder_name="lab16_pilot_acceptance_framework",
        module_path="labs.lab16_pilot_acceptance_framework.run_lab16",
        class_name="Lab16PilotAcceptanceFramework",
        book_chapters=("Ch15",),
        required_capabilities=(),
        is_official=True,
    ),
    LabSpec(
        lab_id="DEMO-02",
        title="跨轨交接：从分析发现到管道修复与重述 (Cross-Track Handoff: Discovery to Pipeline Fix & Restatement)",
        folder_name="demo02_cross_track_handoff",
        module_path="labs.demo02_cross_track_handoff.run_demo02",
        class_name="Demo02CrossTrackHandoff",
        book_chapters=("Ch01", "Ch10", "Ch11", "Ch14"),
        required_capabilities=("sqlglot", "native_duckdb"),
        is_official=True,
    ),
)


def list_labs(*, include_example: bool = False) -> List[LabSpec]:
    specs = list(OFFICIAL_LABS)
    if include_example:
        specs.insert(0, EXAMPLE_LAB_SPEC)
    return specs


def get_lab_spec(lab_id: str, *, include_example: bool = True) -> LabSpec:
    for spec in list_labs(include_example=include_example):
        if spec.lab_id == lab_id:
            return spec
    raise KeyError(f"Unknown lab_id: {lab_id!r}")


def load_lab_class(spec: LabSpec) -> Type[BaseLab]:
    mod = importlib.import_module(spec.module_path)
    cls = getattr(mod, spec.class_name)
    if not isinstance(cls, type) or not issubclass(cls, BaseLab):
        raise TypeError(f"{spec.module_path}.{spec.class_name} must subclass BaseLab")
    return cls


def get_registry_index() -> Dict[str, LabSpec]:
    return {spec.lab_id: spec for spec in OFFICIAL_LABS}
