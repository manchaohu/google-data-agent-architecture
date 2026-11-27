"""Deterministic rule stubs for LAB-05 observability & retry cost modeling ([STUB])."""

from __future__ import annotations

from typing import Any, Dict, List

from ..contracts import mark_stub


class UnlinkedTurnLoggerStub:
    """Simulates native single-turn conversation export lacking job/SQL linkage.

    Mirrors Ch13 13.1.1 / 13.3: native BigQuery export logs `session_id` per turn
    without `task_id`, `attempt_id`, `job_id`, or `generatedSql`.
    """

    @staticmethod
    def log_turn(question: str, final_text: str, session_id: str = "sess_unlinked_01") -> Dict[str, Any]:
        return mark_stub(
            "UnlinkedTurnLoggerStub",
            {
                "session_id": session_id,
                "question": question,
                "assistant_response": final_text,
                "task_id": None,
                "attempt_id": None,
                "job_id": None,
                "generated_sql": None,
                "job_labels": None,
                "traceable_to_warehouse_job": False,
            },
            rule_basis="Native turn-level text logger omits task_id/attempt_id/job_id/generatedSql",
        )


class RetryLoopPlannerStub:
    """Simulates a multi-attempt SQL retry loop causing cumulative scan inflation.

    Implements Ch13 13.4.1 (800 + 600 + 150 GB = 1.55 TB across 3 retries vs 1500 prompt tokens).
    """

    _ATTEMPT_TEMPLATES: List[Dict[str, Any]] = [
        {
            "attempt_no": 1,
            "reason": "Missing partition filter on sale_date -> full historical scan",
            "status": "REJECTED_OR_FAILED_SEMANTICS",
        },
        {
            "attempt_no": 2,
            "reason": "Direct 1:N join without refund pre-aggregation -> fan-out check failed",
            "status": "FAILED_CONSERVATION_CHECK",
        },
        {
            "attempt_no": 3,
            "reason": "Partitioned CTE pre-aggregation query -> passed L1-L6",
            "status": "SUCCEEDED",
        },
    ]

    @classmethod
    def plan_retries(cls, retry_scan_series_gb: List[int], retries: int) -> Dict[str, Any]:
        if retries < 1:
            raise ValueError(f"retries must be >= 1, got {retries}")
        attempts: List[Dict[str, Any]] = []
        for idx in range(retries):
            scan_gb = (
                int(retry_scan_series_gb[idx])
                if idx < len(retry_scan_series_gb)
                else int(retry_scan_series_gb[-1])
            )
            tpl = (
                cls._ATTEMPT_TEMPLATES[idx]
                if idx < len(cls._ATTEMPT_TEMPLATES)
                else {
                    "attempt_no": idx + 1,
                    "reason": "Additional bounded retry attempt with partition filter",
                    "status": "SUCCEEDED",
                }
            )
            attempts.append(
                {
                    "attempt_id": f"att_{idx + 1:02d}",
                    "attempt_no": idx + 1,
                    "scan_gb_simulated": scan_gb,
                    "reason": tpl["reason"],
                    "outcome": tpl["status"],
                }
            )
        return mark_stub(
            "RetryLoopPlannerStub",
            {"retries": retries, "attempts": attempts},
            rule_basis="Deterministic multi-attempt retry sequence modeling Ch13 13.4.1 scan waste",
        )
