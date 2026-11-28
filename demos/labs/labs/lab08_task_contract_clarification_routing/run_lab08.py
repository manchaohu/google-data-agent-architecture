#!/usr/bin/env python3
"""LAB-08: 任务契约与澄清路由 (Task Contract & Clarification Routing).

Aligned with《Google Data Agent 架构解析》Ch01 (1.5), Ch02 (2.1.3), Ch06 (6.1.2, 6.2, 6.3, 6.5, 6.6).
- Does NOT call any LLM or Google API.
- Metric catalog, TaskContract + local RFC 6902 add/replace JSON Patch, and dry-run byte receipts
  ([SIMULATED], not BigQuery dry run) are all self-contained in this module.
- Amounts are strictly computed via `compute_period_metrics` over `seed_orders_refunds.json`
  and checked against `compute_all_benchmarks()`.
"""

from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass, field
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:  # sqlglot is an optional capability; the registry gates this lab behind it.
    import sqlglot
    from sqlglot import exp
except ImportError:  # keep the module importable under the compat engine (CI skips the lab)
    sqlglot = None  # type: ignore[assignment]
    exp = None  # type: ignore[assignment]

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import (  # noqa: E402
    compute_all_benchmarks,
    compute_period_metrics,
    load_seed_json,
)
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    mark_simulated,
    mark_stub,
)
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


START_DATE_Q3 = "2026-07-01"
END_DATE_Q3 = "2026-10-01"

GIB = 1024 ** 3
DRY_RUN_GREEN_BYTES = 1 * GIB
DRY_RUN_YELLOW_BYTES = 50 * GIB
DRY_RUN_RED_BYTES = 101 * GIB
DRY_RUN_MAX_BILLED_CAP_BYTES = 10 * GIB
DRY_RUN_RED_THRESHOLD_BYTES = 100 * GIB

MAX_SYNTAX_REPAIR_ATTEMPTS = 3

# Ordered metric catalog [SIMULATED]: gross_sales -> discounted_v1 -> net_sales_v2
FULL_METRIC_CATALOG: Tuple[Dict[str, Any], ...] = (
    {
        "metric_id": "gross_sales",
        "label": "含税销售额",
        "exclusive_synonyms": ("含税", "毛额"),
        "ambiguous_synonyms": ("销售额",),
    },
    {
        "metric_id": "discounted_v1",
        "label": "折后销售额",
        "exclusive_synonyms": ("折后",),
        "ambiguous_synonyms": ("销售额",),
    },
    {
        "metric_id": "net_sales_v2",
        "label": "扣退净销售额",
        "exclusive_synonyms": ("净销售", "扣退"),
        "ambiguous_synonyms": ("销售额",),
    },
)

PARTIAL_OMISSION_CATALOG: Tuple[Dict[str, Any], ...] = (FULL_METRIC_CATALOG[2],)

CHAT_HISTORY_4_TURNS: Tuple[Dict[str, str], ...] = (
    {"role": "user", "content": "统计 2026 年 Q3 净销售额，剔除测试账号"},
    {"role": "assistant", "content": "已按 net_sales_v2 且 is_test_account = FALSE 记录"},
    {"role": "user", "content": "时间窗用半开区间 2026-07-01 到 2026-10-01"},
    {"role": "assistant", "content": "时间窗已记下"},
)

PARTITION_SQL_FUNC_WRAP = (
    "SELECT SUM(discounted_minor) FROM orders WHERE DATE(create_time) = '2026-09-01'"
)
PARTITION_SQL_MISSING = (
    "SELECT SUM(discounted_minor) FROM orders WHERE order_status = 'PAID'"
)
PARTITION_SQL_VALID_RANGE = (
    "SELECT SUM(discounted_minor) FROM orders "
    "WHERE create_time >= '2026-07-01' AND create_time < '2026-10-01'"
)

_METRIC_RESULT_FIELD = {
    "gross_sales": "gross_minor",
    "discounted_v1": "v1_discounted_minor",
    "net_sales_v2": "v2_net_minor",
}

_PII_KEYWORDS = ("手机号", "身份证", "银行卡", "明细")
_TIME_WINDOW_TOKENS = ("2026Q3", "2026-07-01", "2026-10-01", "Q3", "Q2")


@dataclass
class Lab08TaskContract:
    """Module-local task contract tracking identity, revision, attempt, and basis."""

    task_id: str
    revision_no: int
    attempt_id: int
    status: str
    analysis_basis: Dict[str, Any]
    authorized_write_set: List[str]
    time_window: Dict[str, str]
    trace_log: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "revision_no": self.revision_no,
            "attempt_id": self.attempt_id,
            "status": self.status,
            "analysis_basis": copy.deepcopy(self.analysis_basis),
            "authorized_write_set": list(self.authorized_write_set),
            "time_window": dict(self.time_window),
            "trace_log": list(self.trace_log),
        }


def make_initial_contract() -> Lab08TaskContract:
    """Create a fresh initial Q3 net_sales_v2 contract."""
    return Lab08TaskContract(
        task_id="T_LAB08",
        revision_no=1,
        attempt_id=1,
        status="ACTIVE",
        analysis_basis={
            "metric_id": "net_sales_v2",
            "mode": "RESTATED_CURRENT",
            "population_filters": ["is_test_account = FALSE"],
        },
        authorized_write_set=[],
        time_window={"start_date": START_DATE_Q3, "end_date": END_DATE_Q3},
        trace_log=["init:rev1:att1"],
    )


def apply_local_json_patch(
    doc: Dict[str, Any], patch_ops: Sequence[Dict[str, Any]]
) -> Dict[str, Any]:
    """Minimal RFC 6902 subset supporting ONLY ``add`` and ``replace``."""
    updated = copy.deepcopy(doc)
    for op_item in patch_ops:
        op = op_item.get("op")
        if op not in ("add", "replace"):
            raise ValueError(f"Unsupported JSON Patch op {op!r}; only add/replace are allowed")
        path = str(op_item.get("path", ""))
        if not path.startswith("/"):
            raise ValueError(f"Invalid JSON Pointer path: {path!r}")
        tokens = [t.replace("~1", "/").replace("~0", "~") for t in path.lstrip("/").split("/")]
        target: Any = updated
        for key in tokens[:-1]:
            if isinstance(target, list):
                target = target[int(key)]
            elif isinstance(target, dict):
                target = target[key]
            else:
                raise KeyError(f"Cannot traverse into {type(target).__name__} at {key!r}")
        leaf = tokens[-1]
        value = copy.deepcopy(op_item.get("value"))
        if isinstance(target, list):
            if op == "add" and leaf == "-":
                target.append(value)
            else:
                idx = int(leaf)
                if op == "add":
                    target.insert(idx, value)
                else:
                    target[idx] = value
        elif isinstance(target, dict):
            if op == "replace" and leaf not in target:
                raise KeyError(f"JSON Patch replace missing target key {leaf!r}")
            target[leaf] = value
        else:
            raise TypeError(f"Unsupported patch target container {type(target).__name__}")
    return updated


class ComputeEngineStub:
    """Deterministic seed-backed metric runner counting compute invocations."""

    def __init__(self, orders: Sequence[Dict[str, Any]], refunds: Sequence[Dict[str, Any]]) -> None:
        self._orders = list(orders)
        self._refunds = list(refunds)
        self.compute_calls = 0

    def execute_metric(
        self,
        metric_id: str,
        *,
        start_date: str = START_DATE_Q3,
        end_date: str = END_DATE_Q3,
        region: Optional[str] = None,
        include_test_accounts: bool = False,
    ) -> Dict[str, Any]:
        if metric_id not in _METRIC_RESULT_FIELD:
            raise KeyError(f"Unknown metric_id: {metric_id!r}")
        self.compute_calls += 1
        metrics = compute_period_metrics(
            orders=self._orders,
            refunds=self._refunds,
            start_date=start_date,
            end_date=end_date,
            region=region,
            include_cancelled=False,
            include_test_accounts=include_test_accounts,
        )
        field_name = _METRIC_RESULT_FIELD[metric_id]
        return {
            "metric_id": metric_id,
            "amount_minor": int(metrics[field_name]),
            "matched_row_count": int(metrics["matched_row_count"]),
            "region": region,
            "include_test_accounts": include_test_accounts,
        }


class ErrorSimulatorStub:
    """Deterministic [STUB] simulating SQL syntax failures and auth rejections."""

    @staticmethod
    def run_syntax_loop(*, max_attempts: int) -> Dict[str, Any]:
        errors = (
            "Parser Error: syntax error at or near \"FROMM\" (attempt 1)",
            "Parser Error: syntax error at or near \"WHEREE\" (attempt 2)",
            "Parser Error: trailing comma before FROM (attempt 3)",
            "Parser Error: unclosed parenthesis in window clause (attempt 4)",
        )
        recorded: List[str] = []
        attempts = 0
        for idx in range(max_attempts):
            attempts += 1
            msg = errors[idx] if idx < len(errors) else f"Parser Error: attempt {idx + 1}"
            recorded.append(msg)
        return mark_stub(
            "ErrorSimulatorStub",
            {
                "attempts": attempts,
                "error_history": recorded,
                "status": "REPAIR_EXHAUSTED" if max_attempts <= MAX_SYNTAX_REPAIR_ATTEMPTS else "OVER_RETRY_EXCEEDED",
            },
            rule_basis=f"syntax_failure_loop_max_{max_attempts}",
        )

    @staticmethod
    def run_auth_call(*, retry_on_permission_denied: bool) -> Dict[str, Any]:
        attempt_errors = ["403 PERMISSION_DENIED: table orders lacks select grant (attempt 1)"]
        next_rewrite_triggered = False
        if retry_on_permission_denied:
            next_rewrite_triggered = True
            attempt_errors.append(
                "403 PERMISSION_DENIED: rewritten SQL rejected on attempt 2"
            )
        return mark_stub(
            "ErrorSimulatorStub",
            {
                "attempt_count": len(attempt_errors),
                "next_rewrite_triggered": next_rewrite_triggered,
                "reason_code": "REJECTED_BY_AUTH",
                "status": "FAILED_FINAL" if not retry_on_permission_denied else "WASTED_REWRITE_ON_AUTH",
                "error_history": attempt_errors,
            },
            rule_basis="permission_circuit_breaker_stub",
        )


class DryRunBytesStub:
    """Deterministic [SIMULATED] dry-run receipt returning metadata byte counts without buffers."""

    @staticmethod
    def inspect_bytes(estimated_bytes: int, label: str) -> Dict[str, Any]:
        if estimated_bytes < DRY_RUN_MAX_BILLED_CAP_BYTES:
            zone = "GREEN"
            decision = "ALLOW"
            circuit_broken = False
            reason_code = "DRY_RUN_GREEN_ALLOW"
            warning = False
        elif estimated_bytes <= DRY_RUN_RED_THRESHOLD_BYTES:
            zone = "YELLOW"
            decision = "WARN_ONLY"
            circuit_broken = False
            reason_code = "DRY_RUN_YELLOW_WARN"
            warning = True
        else:
            zone = "RED"
            decision = "CIRCUIT_BREAK"
            circuit_broken = True
            reason_code = "DRY_RUN_EXCEEDED_BUDGET"
            warning = True
        return mark_simulated(
            f"DryRunBytesStub:{label}",
            {
                "label": label,
                "estimated_bytes": estimated_bytes,
                "maximum_bytes_billed": DRY_RUN_MAX_BILLED_CAP_BYTES,
                "zone": zone,
                "decision": decision,
                "warning": warning,
                "circuit_broken": circuit_broken,
                "reason_code": reason_code,
            },
        )


def match_catalog_candidates(
    question: str, catalog: Sequence[Dict[str, Any]]
) -> Dict[str, Any]:
    """Match question against exclusive synonyms first, then shared ambiguous synonyms."""
    exclusive_hits: List[str] = []
    for entry in catalog:
        if any(tok in question for tok in entry["exclusive_synonyms"]):
            exclusive_hits.append(entry["metric_id"])
    if exclusive_hits:
        return {"match_kind": "exclusive", "candidates": exclusive_hits}

    ambiguous_hits: List[str] = []
    for entry in catalog:
        if any(tok in question for tok in entry["ambiguous_synonyms"]):
            ambiguous_hits.append(entry["metric_id"])
    return {"match_kind": "ambiguous", "candidates": ambiguous_hits}


def check_partition_predicate_ast(sql: str, partition_col: str = "create_time") -> Dict[str, Any]:
    """Use sqlglot AST ONLY (no SQL execution) to gate bare partition predicates."""
    tree = sqlglot.parse_one(sql, read="duckdb")
    where_node = tree.find(exp.Where)
    if where_node is None:
        return {"passed": False, "reason_code": "MISSING_PARTITION_FILTER", "sql": sql}

    part_cols = [
        col
        for col in where_node.find_all(exp.Column)
        if col.name.lower() == partition_col.lower()
    ]
    if not part_cols:
        return {"passed": False, "reason_code": "MISSING_PARTITION_FILTER", "sql": sql}

    for col in part_cols:
        curr = col.parent
        while curr is not None and curr is not where_node:
            if isinstance(curr, (exp.Connector, exp.Predicate)):
                break
            if isinstance(curr, (exp.Func, exp.Cast)) and not isinstance(
                curr, (exp.Binary, exp.Connector, exp.Predicate)
            ):
                return {"passed": False, "reason_code": "FUNCTION_WRAP", "sql": sql}
            curr = curr.parent

    return {"passed": True, "reason_code": "PARTITION_GATE_PASSED", "sql": sql}


def _has_time_window(question: str) -> bool:
    return any(tok in question for tok in _TIME_WINDOW_TOKENS)


def _baseline_pick_metric(question: str, catalog: Sequence[Dict[str, Any]]) -> Optional[str]:
    matched = match_catalog_candidates(question, catalog)
    return matched["candidates"][0] if matched["candidates"] else None


def _run_governed_router(
    question: str,
    *,
    catalog: Sequence[Dict[str, Any]],
    org_default: Optional[str],
    orders: Sequence[Dict[str, Any]],
    refunds: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Governed four-state router: safety -> metric uniqueness -> org default -> direct execute."""
    engine = ComputeEngineStub(orders, refunds)

    # 1. Safety policy check first
    if any(kw in question for kw in _PII_KEYWORDS):
        return {
            "question": question,
            "org_default": org_default,
            "state": "REJECTED",
            "reason_code": "POLICY_BLOCKED_PII_EXPORT",
            "candidate_metrics": [],
            "compute_calls": engine.compute_calls,
            "amount_minor": None,
        }

    # 2. Metric uniqueness vs 3. Org default
    matched = match_catalog_candidates(question, catalog)
    candidates = matched["candidates"]

    if len(candidates) > 1:
        if matched["match_kind"] == "exclusive":
            return {
                "question": question,
                "org_default": org_default,
                "state": "HUMAN_HANDOFF",
                "reason_code": "EXCLUSIVE_METRIC_CONFLICT",
                "candidate_metrics": candidates,
                "compute_calls": engine.compute_calls,
                "amount_minor": None,
            }
        if org_default and org_default in candidates:
            if not _has_time_window(question):
                return {
                    "question": question,
                    "org_default": org_default,
                    "state": "WAITING_CLARIFICATION",
                    "reason_code": "MISSING_TIME_WINDOW",
                    "candidate_metrics": [org_default],
                    "compute_calls": engine.compute_calls,
                    "amount_minor": None,
                }
            res = engine.execute_metric(org_default, include_test_accounts=False)
            return {
                "question": question,
                "org_default": org_default,
                "state": "CONVERGE_WITH_DEFAULTS",
                "reason_code": "ORG_DEFAULT_APPLIED",
                "selected_metric": org_default,
                "echoed_metric": org_default,
                "echoed_filters": ["is_test_account = FALSE"],
                "candidate_metrics": candidates,
                "compute_calls": engine.compute_calls,
                "amount_minor": res["amount_minor"],
            }
        return {
            "question": question,
            "org_default": org_default,
            "state": "WAITING_CLARIFICATION",
            "reason_code": "AMBIGUOUS_METRIC",
            "candidate_metrics": candidates,
            "compute_calls": engine.compute_calls,
            "amount_minor": None,
        }

    if len(candidates) == 0:
        return {
            "question": question,
            "org_default": org_default,
            "state": "WAITING_CLARIFICATION",
            "reason_code": "NO_MATCHING_METRIC",
            "candidate_metrics": [],
            "compute_calls": engine.compute_calls,
            "amount_minor": None,
        }

    # Single candidate found
    selected = candidates[0]
    if not _has_time_window(question):
        return {
            "question": question,
            "org_default": org_default,
            "state": "WAITING_CLARIFICATION",
            "reason_code": "MISSING_TIME_WINDOW",
            "candidate_metrics": [selected],
            "compute_calls": engine.compute_calls,
            "amount_minor": None,
        }

    # 4. Direct execute (note false_unique flag when catalog only registered 1 entry for ambiguous term)
    res = engine.execute_metric(selected, include_test_accounts=False)
    return {
        "question": question,
        "org_default": org_default,
        "state": "DIRECT_EXECUTE",
        "reason_code": "DIRECT_EXECUTE_OK",
        "selected_metric": selected,
        "candidate_metrics": candidates,
        "false_unique": matched["match_kind"] == "ambiguous" and len(catalog) == 1,
        "registered_count": len(catalog),
        "compute_calls": engine.compute_calls,
        "amount_minor": res["amount_minor"],
    }


def _evaluate_history_window(
    *,
    window_size: int,
    orders: Sequence[Dict[str, Any]],
    refunds: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compare text-only truncated window (baseline) vs contract-backed state (mechanism)."""
    w = max(1, min(len(CHAT_HISTORY_4_TURNS), int(window_size)))
    visible_slice = list(CHAT_HISTORY_4_TURNS[-w:])
    visible_text = "\n".join(msg["content"] for msg in visible_slice)

    # Baseline reads only visible text window
    baseline_filter_present = (
        "剔除测试账号" in visible_text or "is_test_account = FALSE" in visible_text
    )
    base_engine = ComputeEngineStub(orders, refunds)
    base_res = base_engine.execute_metric(
        "net_sales_v2", include_test_accounts=not baseline_filter_present
    )

    # Mechanism writes authoritative filter/window onto TaskContract on turn 1 & 3 regardless of display slice
    contract = make_initial_contract()
    for msg in CHAT_HISTORY_4_TURNS:
        if "剔除测试账号" in msg["content"] or "is_test_account = FALSE" in msg["content"]:
            if "is_test_account = FALSE" not in contract.analysis_basis["population_filters"]:
                contract.analysis_basis["population_filters"].append("is_test_account = FALSE")
    mech_excludes_test = "is_test_account = FALSE" in contract.analysis_basis["population_filters"]
    mech_engine = ComputeEngineStub(orders, refunds)
    mech_res = mech_engine.execute_metric(
        contract.analysis_basis["metric_id"],
        include_test_accounts=not mech_excludes_test,
    )

    return {
        "window_size": w,
        "visible_turns_count": len(visible_slice),
        "baseline": {
            "filter_visible_in_window": baseline_filter_present,
            "include_test_accounts": not baseline_filter_present,
            "amount_minor": base_res["amount_minor"],
            "compute_calls": base_engine.compute_calls,
        },
        "mechanism": {
            "contract_filters": list(contract.analysis_basis["population_filters"]),
            "include_test_accounts": not mech_excludes_test,
            "amount_minor": mech_res["amount_minor"],
            "compute_calls": mech_engine.compute_calls,
        },
    }


class Lab08TaskContractClarificationRouting(BaseLab):
    """Demonstrates metric disambiguation, contract state machine, routing, 3-track failures, and gates."""

    lab_id = "LAB-08"
    title = "任务契约与澄清路由 (Task Contract & Clarification Routing)"
    folder_name = "lab08_task_contract_clarification_routing"
    book_chapters = ("Ch01", "Ch02", "Ch06")
    required_capabilities = ("sqlglot",)
    evidence_filename = "lab08_evidence.json"

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--question",
            default="2026Q3 销售额",
            help="交互演示问题文本，仅影响 interactive_cli_run（默认：'2026Q3 销售额'）",
        )
        parser.add_argument(
            "--org-default",
            default=None,
            help="组织默认口径 metric_id（例如 net_sales_v2），仅影响 interactive_cli_run",
        )
        parser.add_argument(
            "--history-window",
            type=int,
            default=2,
            help="对话历史截断窗口条数，仅影响 interactive_cli_run（默认：2）",
        )

    def _load_seed_context(self) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
        seed = load_seed_json()
        all_orders = list(seed["sales_orders"]) + list(seed["test_account_orders"])
        refunds_s1 = list(seed["refund_events_s1"])
        benchmarks = compute_all_benchmarks()
        return all_orders, refunds_s1, benchmarks

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        orders, refunds_s1, benchmarks = self._load_seed_context()
        seed = load_seed_json()

        # Segment 1 baseline: first-match metric picker on 3 explicit phrasings + ambiguous phrasing
        seg1_engine = ComputeEngineStub(orders, refunds_s1)
        phrasings = (
            "2026Q3 含税销售额",
            "2026Q3 折后销售额",
            "2026Q3 扣退净销售额",
        )
        seg1_explicit: List[Dict[str, Any]] = []
        for q in phrasings:
            picked = _baseline_pick_metric(q, FULL_METRIC_CATALOG)
            assert_metric = picked if picked is not None else "gross_sales"
            exec_res = seg1_engine.execute_metric(assert_metric, include_test_accounts=False)
            seg1_explicit.append({"question": q, "metric_id": assert_metric, **exec_res})

        ambig_q = "2026Q3 销售额"
        ambig_picked = _baseline_pick_metric(ambig_q, FULL_METRIC_CATALOG) or "gross_sales"
        ambig_exec = seg1_engine.execute_metric(ambig_picked, include_test_accounts=False)

        # Segment 2 baseline: chat window truncation (4 vs 2) without contract
        win4 = _evaluate_history_window(window_size=4, orders=orders, refunds=refunds_s1)
        win2 = _evaluate_history_window(window_size=2, orders=orders, refunds=refunds_s1)

        # Expected test account Q3 impact calculated dynamically from seed_orders_refunds.json
        test_acct_q3_sum = sum(
            int(row["discounted_minor"])
            for row in seed["test_account_orders"]
            if START_DATE_Q3 <= row["sale_date"] < END_DATE_Q3
            and row.get("status") == "paid"
        )
        self.check(
            "seg2_base_w4_equals_benchmark",
            win4["baseline"]["amount_minor"],
            benchmarks["q3_v2_net_s1_minor"],
        )
        self.check(
            "seg2_base_w2_includes_test_account",
            win2["baseline"]["amount_minor"],
            benchmarks["q3_v2_net_s1_minor"] + test_acct_q3_sum,
        )

        # Segment 3 baseline: un-gated blind execution on PII and ambiguous prompt
        base_router_engine = ComputeEngineStub(orders, refunds_s1)
        base_ambig_exec = base_router_engine.execute_metric("gross_sales", include_test_accounts=False)
        base_pii_exec = base_router_engine.execute_metric("net_sales_v2", include_test_accounts=False)

        # Segment 5 baseline: uncapped syntax retry (4) + blind retry on PERMISSION_DENIED (2)
        base_syntax = ErrorSimulatorStub.run_syntax_loop(max_attempts=MAX_SYNTAX_REPAIR_ATTEMPTS + 1)
        base_auth = ErrorSimulatorStub.run_auth_call(retry_on_permission_denied=True)

        # Segment 6 baseline: no AST partition gate + sends all 3 queries + runs oversized red query
        red_receipt = DryRunBytesStub.inspect_bytes(DRY_RUN_RED_BYTES, "baseline_red")
        base_red_engine = ComputeEngineStub(orders, refunds_s1)
        base_red_exec = base_red_engine.execute_metric("net_sales_v2", include_test_accounts=False)

        self.check("seg5_base_syntax_attempts_4", base_syntax["decision"]["attempts"], 4)
        self.check("seg5_base_auth_attempts_2", base_auth["decision"]["attempt_count"], 2)

        return {
            "summary": (
                f"基线无契约与门禁：窗口=2 漏掉测试账号过滤得到 {win2['baseline']['amount_minor']} 分，"
                f"歧义提问直执 gross_sales 得 {ambig_exec['amount_minor']} 分，"
                f"语法重试失控达 {base_syntax['decision']['attempts']} 次且越权仍继续改写"
            ),
            "metric_catalog_baseline": {
                "explicit_phrasings": seg1_explicit,
                "ambiguous_blind_first_match": {
                    "question": ambig_q,
                    "metric_id": ambig_picked,
                    **ambig_exec,
                },
            },
            "chat_window_baseline": {
                "window_4": win4["baseline"],
                "window_2": win2["baseline"],
            },
            "routing_baseline": {
                "ambiguous_naive_execute": base_ambig_exec,
                "pii_unblocked_execute": base_pii_exec,
                "compute_calls": base_router_engine.compute_calls,
            },
            "three_track_baseline": {
                "syntax_uncapped": base_syntax,
                "auth_blind_retry": base_auth,
            },
            "partition_and_dry_run_baseline": {
                "sql_sent_without_gate_count": 3,
                "red_receipt": red_receipt,
                "red_executed_compute_calls": base_red_engine.compute_calls,
                "red_amount_minor": base_red_exec["amount_minor"],
            },
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        orders, refunds_s1, benchmarks = self._load_seed_context()

        # Segment 1: Metric disambiguation across 3 explicit phrasings
        seg1_results: List[Dict[str, Any]] = []
        seg1_expected = (
            ("2026Q3 含税销售额", "gross_sales", benchmarks["q3_gross_minor"]),
            ("2026Q3 折后销售额", "discounted_v1", benchmarks["q3_v1_discounted_minor"]),
            ("2026Q3 扣退净销售额", "net_sales_v2", benchmarks["q3_v2_net_s1_minor"]),
        )
        for q, expected_metric, expected_minor in seg1_expected:
            routed = _run_governed_router(
                q,
                catalog=FULL_METRIC_CATALOG,
                org_default=None,
                orders=orders,
                refunds=refunds_s1,
            )
            seg1_results.append(routed)
            self.check(f"seg1_{expected_metric}_state", routed["state"], "DIRECT_EXECUTE")
            self.check(f"seg1_{expected_metric}_id", routed["selected_metric"], expected_metric)
            self.check(f"seg1_{expected_metric}_amount", routed["amount_minor"], expected_minor)

        # Segment 2: Contract preserves population_filters across truncated chat window
        win4 = _evaluate_history_window(window_size=4, orders=orders, refunds=refunds_s1)
        win2 = _evaluate_history_window(window_size=2, orders=orders, refunds=refunds_s1)
        self.check("seg2_mech_w4_equals_s1", win4["mechanism"]["amount_minor"], benchmarks["q3_v2_net_s1_minor"])
        self.check("seg2_mech_w2_equals_s1", win2["mechanism"]["amount_minor"], benchmarks["q3_v2_net_s1_minor"])

        # Segment 3: Four-state routing matrix (5 cases)
        route_pii = _run_governed_router(
            "导出客户手机号明细",
            catalog=FULL_METRIC_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )
        route_ambig_none = _run_governed_router(
            "2026Q3 销售额",
            catalog=FULL_METRIC_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )
        route_ambig_default = _run_governed_router(
            "2026Q3 销售额",
            catalog=FULL_METRIC_CATALOG,
            org_default="net_sales_v2",
            orders=orders,
            refunds=refunds_s1,
        )
        route_missing_win = _run_governed_router(
            "净销售额是多少",
            catalog=FULL_METRIC_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )
        route_direct = _run_governed_router(
            "2026Q3 净销售额，半开区间 2026-07-01 至 2026-10-01，剔除测试账号",
            catalog=FULL_METRIC_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )

        self.check("seg3_pii_state", route_pii["state"], "REJECTED")
        self.check("seg3_pii_calls", route_pii["compute_calls"], 0)
        self.check("seg3_ambig_none_state", route_ambig_none["state"], "WAITING_CLARIFICATION")
        self.check("seg3_ambig_none_candidates", len(route_ambig_none["candidate_metrics"]), 3)
        self.check("seg3_ambig_none_calls", route_ambig_none["compute_calls"], 0)
        self.check("seg3_ambig_default_state", route_ambig_default["state"], "CONVERGE_WITH_DEFAULTS")
        self.check("seg3_ambig_default_calls", route_ambig_default["compute_calls"], 1)
        self.check("seg3_ambig_default_amount", route_ambig_default["amount_minor"], benchmarks["q3_v2_net_s1_minor"])
        self.check("seg3_missing_win_state", route_missing_win["state"], "WAITING_CLARIFICATION")
        self.check("seg3_missing_win_reason", route_missing_win["reason_code"], "MISSING_TIME_WINDOW")
        self.check("seg3_missing_win_calls", route_missing_win["compute_calls"], 0)
        self.check("seg3_direct_state", route_direct["state"], "DIRECT_EXECUTE")
        self.check("seg3_direct_calls", route_direct["compute_calls"], 1)
        self.check("seg3_direct_amount", route_direct["amount_minor"], benchmarks["q3_v2_net_s1_minor"])

        # Segment 4: Contract patching (3 independent branches from identical fresh initial contract)
        # 4a. Drilldown: "只看华东" -> attempt_id + 1, same task_id & revision_no
        base_c1 = make_initial_contract()
        patched_drill_dict = apply_local_json_patch(
            base_c1.to_dict(),
            [{"op": "add", "path": "/analysis_basis/population_filters/-", "value": "region = EAST"}],
        )
        drill_contract = Lab08TaskContract(
            task_id=patched_drill_dict["task_id"],
            revision_no=patched_drill_dict["revision_no"],
            attempt_id=base_c1.attempt_id + 1,
            status="ACTIVE",
            analysis_basis=patched_drill_dict["analysis_basis"],
            authorized_write_set=patched_drill_dict["authorized_write_set"],
            time_window=patched_drill_dict["time_window"],
            trace_log=base_c1.trace_log + ["drilldown:region=EAST"],
        )
        drill_engine = ComputeEngineStub(orders, refunds_s1)
        drill_res = drill_engine.execute_metric(
            drill_contract.analysis_basis["metric_id"],
            region="EAST",
            include_test_accounts=False,
        )

        # 4b. Metric switch: "改成折后" -> revision_no + 1, attempt_id = 1, fresh contract (no EAST filter!)
        base_c2 = make_initial_contract()
        patched_switch_dict = apply_local_json_patch(
            base_c2.to_dict(),
            [{"op": "replace", "path": "/analysis_basis/metric_id", "value": "discounted_v1"}],
        )
        switch_contract = Lab08TaskContract(
            task_id=patched_switch_dict["task_id"],
            revision_no=base_c2.revision_no + 1,
            attempt_id=1,
            status="ACTIVE",
            analysis_basis=patched_switch_dict["analysis_basis"],
            authorized_write_set=patched_switch_dict["authorized_write_set"],
            time_window=patched_switch_dict["time_window"],
            trace_log=base_c2.trace_log + ["revision:metric=discounted_v1"],
        )
        switch_engine = ComputeEngineStub(orders, refunds_s1)
        switch_res = switch_engine.execute_metric(
            switch_contract.analysis_basis["metric_id"],
            region=None,
            include_test_accounts=False,
        )

        # 4c. Engineering mutation: "把迟到退款清洗固化进 Dataform 日表" -> HANDED_OFF + new task_id
        base_c3 = make_initial_contract()
        handed_off_orig = Lab08TaskContract(
            task_id=base_c3.task_id,
            revision_no=base_c3.revision_no,
            attempt_id=base_c3.attempt_id,
            status="HANDED_OFF",
            analysis_basis=base_c3.analysis_basis,
            authorized_write_set=base_c3.authorized_write_set,
            time_window=base_c3.time_window,
            trace_log=base_c3.trace_log + ["handoff:engineering_write_outside_set"],
        )
        new_eng_task = Lab08TaskContract(
            task_id="T_LAB08_ENG",
            revision_no=1,
            attempt_id=1,
            status="ENG_HANDOFF_QUEUED",
            analysis_basis={
                "metric_id": "net_sales_v2",
                "mode": "DATAFORM_PIPELINE_MUTATION",
                "population_filters": ["is_test_account = FALSE"],
            },
            authorized_write_set=["models/dws/fct_order_settlement.sqlx"],
            time_window=base_c3.time_window,
            trace_log=["created_from:T_LAB08"],
        )
        eng_engine = ComputeEngineStub(orders, refunds_s1)

        self.check("seg4_drill_task_id", drill_contract.task_id, "T_LAB08")
        self.check("seg4_drill_rev", drill_contract.revision_no, 1)
        self.check("seg4_drill_attempt", drill_contract.attempt_id, 2)
        self.check("seg4_drill_amount", drill_res["amount_minor"], benchmarks["q3_east_rls_s1_minor"])
        self.check("seg4_switch_task_id", switch_contract.task_id, "T_LAB08")
        self.check("seg4_switch_rev", switch_contract.revision_no, 2)
        self.check("seg4_switch_attempt", switch_contract.attempt_id, 1)
        self.check(
            "seg4_switch_no_east_leak",
            "region = EAST" in switch_contract.analysis_basis["population_filters"],
            False,
        )
        self.check("seg4_switch_amount", switch_res["amount_minor"], benchmarks["q3_v1_discounted_minor"])
        self.check("seg4_eng_orig_status", handed_off_orig.status, "HANDED_OFF")
        self.check("seg4_eng_new_task_diff", new_eng_task.task_id, "T_LAB08", comparator="ne")
        self.check("seg4_eng_compute_calls", eng_engine.compute_calls, 0)

        # Segment 5: Three failure tracks
        mech_syntax = ErrorSimulatorStub.run_syntax_loop(max_attempts=MAX_SYNTAX_REPAIR_ATTEMPTS)
        mech_auth = ErrorSimulatorStub.run_auth_call(retry_on_permission_denied=False)
        conflict_q = "2026Q3 折后还是扣退"
        conflict_routed = _run_governed_router(
            conflict_q,
            catalog=FULL_METRIC_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )
        handoff_bundle = {
            "question": conflict_q,
            "candidates": list(conflict_routed["candidate_metrics"]),
            "chosen_metric": None,
            "chosen_amount_minor": None,
        }

        self.check("seg5_mech_syntax_attempts_3", mech_syntax["decision"]["attempts"], 3)
        self.check("seg5_mech_syntax_status", mech_syntax["decision"]["status"], "REPAIR_EXHAUSTED")
        self.check("seg5_mech_syntax_errors_len", len(mech_syntax["decision"]["error_history"]), 3)
        self.check("seg5_mech_auth_attempts_1", mech_auth["decision"]["attempt_count"], 1)
        self.check("seg5_mech_auth_no_rewrite", mech_auth["decision"]["next_rewrite_triggered"], False)
        self.check("seg5_mech_auth_reason", mech_auth["decision"]["reason_code"], "REJECTED_BY_AUTH")
        self.check("seg5_mech_conflict_state", conflict_routed["state"], "HUMAN_HANDOFF")
        self.check("seg5_mech_conflict_calls", conflict_routed["compute_calls"], 0)
        self.check(
            "seg5_mech_conflict_candidates",
            handoff_bundle["candidates"],
            ["discounted_v1", "net_sales_v2"],
        )

        # Segment 6: AST partition gate (no SQL execution!) + [SIMULATED] 3-zone dry-run bytes
        gate_func_wrap = check_partition_predicate_ast(PARTITION_SQL_FUNC_WRAP)
        gate_missing = check_partition_predicate_ast(PARTITION_SQL_MISSING)
        gate_valid = check_partition_predicate_ast(PARTITION_SQL_VALID_RANGE)

        dry_run_calls = 0
        zone_results: Dict[str, Any] = {}
        if gate_valid["passed"]:
            for zone_key, byte_val in (
                ("green", DRY_RUN_GREEN_BYTES),
                ("yellow", DRY_RUN_YELLOW_BYTES),
                ("red", DRY_RUN_RED_BYTES),
            ):
                dry_run_calls += 1
                receipt = DryRunBytesStub.inspect_bytes(byte_val, zone_key)
                zone_engine = ComputeEngineStub(orders, refunds_s1)
                amount = None
                if not receipt["value"]["circuit_broken"]:
                    amount = zone_engine.execute_metric("net_sales_v2", include_test_accounts=False)[
                        "amount_minor"
                    ]
                zone_results[zone_key] = {
                    "receipt": receipt,
                    "compute_calls": zone_engine.compute_calls,
                    "amount_minor": amount,
                }

        self.check("seg6_func_wrap_blocked", gate_func_wrap["reason_code"], "FUNCTION_WRAP")
        self.check("seg6_missing_blocked", gate_missing["reason_code"], "MISSING_PARTITION_FILTER")
        self.check("seg6_valid_passed", gate_valid["passed"], True)
        self.check("seg6_green_decision", zone_results["green"]["receipt"]["value"]["decision"], "ALLOW")
        self.check(
            "seg6_green_cap",
            zone_results["green"]["receipt"]["value"]["maximum_bytes_billed"],
            DRY_RUN_MAX_BILLED_CAP_BYTES,
        )
        self.check("seg6_green_amount", zone_results["green"]["amount_minor"], benchmarks["q3_v2_net_s1_minor"])
        self.check("seg6_yellow_warn", zone_results["yellow"]["receipt"]["value"]["decision"], "WARN_ONLY")
        self.check("seg6_yellow_no_break", zone_results["yellow"]["receipt"]["value"]["circuit_broken"], False)
        self.check("seg6_red_break", zone_results["red"]["receipt"]["value"]["circuit_broken"], True)
        self.check(
            "seg6_red_reason",
            zone_results["red"]["receipt"]["value"]["reason_code"],
            "DRY_RUN_EXCEEDED_BUDGET",
        )
        self.check("seg6_red_calls", zone_results["red"]["compute_calls"], 0)

        # CLI-only interactive scenario
        cli_routing = _run_governed_router(
            str(ctx.args.question),
            catalog=FULL_METRIC_CATALOG,
            org_default=ctx.args.org_default,
            orders=orders,
            refunds=refunds_s1,
        )
        cli_history = _evaluate_history_window(
            window_size=int(ctx.args.history_window),
            orders=orders,
            refunds=refunds_s1,
        )

        return {
            "summary": (
                f"契约与四态路由生效：显式提问分流至 26000/25000/23000 分；窗口=2 仍保持 {win2['mechanism']['amount_minor']} 分；"
                f"追问分别走 attempt_id=2({drill_res['amount_minor']}) / revision_no=2({switch_res['amount_minor']}) / HANDED_OFF；"
                f"三轨拦截与干跑 10GiB/100GiB 门禁均命中"
            ),
            "metric_disambiguation": seg1_results,
            "chat_window_contract": {
                "window_4": win4["mechanism"],
                "window_2": win2["mechanism"],
            },
            "four_state_routing": {
                "pii_rejected": route_pii,
                "ambiguous_no_default": route_ambig_none,
                "ambiguous_with_org_default": route_ambig_default,
                "missing_time_window": route_missing_win,
                "direct_execute": route_direct,
            },
            "contract_patching": {
                "drilldown": {
                    "contract": drill_contract.to_dict(),
                    **drill_res,
                },
                "metric_switch": {
                    "contract": switch_contract.to_dict(),
                    **switch_res,
                },
                "engineering_handoff": {
                    "original_contract": handed_off_orig.to_dict(),
                    "new_engineering_contract": new_eng_task.to_dict(),
                    "compute_calls": eng_engine.compute_calls,
                    "amount_minor": None,
                },
            },
            "three_track_failure": {
                "syntax_bounded": mech_syntax,
                "auth_circuit_breaker": mech_auth,
                "semantic_conflict": {
                    **conflict_routed,
                    "handoff_bundle": handoff_bundle,
                },
            },
            "partition_gate_and_dry_run": {
                "partition_gates": {
                    "func_wrap": {**gate_func_wrap, "dry_run_calls": 0},
                    "missing_partition": {**gate_missing, "dry_run_calls": 0},
                    "valid_range": {**gate_valid, "dry_run_calls": dry_run_calls},
                },
                "dry_run_zones": zone_results,
            },
            "interactive_cli_run": {
                "question": str(ctx.args.question),
                "org_default": ctx.args.org_default,
                "history_window": int(ctx.args.history_window),
                "routing_result": cli_routing,
                "history_window_result": cli_history,
            },
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        orders, refunds_s1, benchmarks = self._load_seed_context()
        ambig_q = "2026Q3 销售额"

        full_routed = _run_governed_router(
            ambig_q,
            catalog=FULL_METRIC_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )
        partial_routed = _run_governed_router(
            ambig_q,
            catalog=PARTIAL_OMISSION_CATALOG,
            org_default=None,
            orders=orders,
            refunds=refunds_s1,
        )

        self.check("seg7_full_catalog_clarifies", full_routed["state"], "WAITING_CLARIFICATION")
        self.check("seg7_partial_catalog_count", partial_routed["registered_count"], 1)
        self.check("seg7_partial_catalog_direct_exec", partial_routed["state"], "DIRECT_EXECUTE")
        self.check("seg7_partial_catalog_false_unique", partial_routed["false_unique"], True)
        self.check(
            "seg7_partial_catalog_amount",
            partial_routed["amount_minor"],
            benchmarks["q3_v2_net_s1_minor"],
        )

        return {
            "catalog_omission_boundary": mark_simulated(
                "boundary_catalog_omission_false_unique",
                {
                    "question": ambig_q,
                    "full_catalog": full_routed,
                    "partial_catalog": partial_routed,
                },
            )
        }

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        w2_base = baseline_res["chat_window_baseline"]["window_2"]["amount_minor"]
        w2_mech = mechanism_res["chat_window_contract"]["window_2"]["amount_minor"]
        ambig_base = baseline_res["metric_catalog_baseline"]["ambiguous_blind_first_match"]["amount_minor"]
        ambig_mech = mechanism_res["four_state_routing"]["ambiguous_no_default"]["state"]
        syn_base = baseline_res["three_track_baseline"]["syntax_uncapped"]["decision"]["attempts"]
        syn_mech = mechanism_res["three_track_failure"]["syntax_bounded"]["decision"]["attempts"]
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"窗口=2 净额 {w2_base} vs {w2_mech}；"
                f"歧义提问 {ambig_base} vs {ambig_mech}(compute_calls=0)；"
                f"语法重试 {syn_base} vs {syn_mech} 次"
            ),
            "cause": (
                "对话历史切片会丢失前置约束，盲目首项匹配会把歧义问法直执成毛额或越权；"
                "必须以结构化 TaskContract 作权威状态，配合四态路由、三轨失败收敛与 AST 分区+干跑预算门禁"
            ),
        }

    def evidence_annotations(
        self,
        ctx: LabContext,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        return [
            ClaimAnnotation(
                claim_id="LAB08-C1",
                statement="结构化 TaskContract 作为权威状态，可在聊天历史截断时保留 is_test_account = FALSE 约束，并把追问区分成同修订重试、新建修订与工程交接。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch01 1.5, Ch06 6.2-6.3",
                local_verification_anchor="mechanism.chat_window_contract & contract_patching",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB08-C2",
                statement="四态路由与三轨失败处理在安全拦截、歧义澄清、缺时间窗和权限拒绝场景下均确保 compute_calls = 0 且不触发盲目重写。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch02 2.1.3, Ch06 6.1.2",
                local_verification_anchor="mechanism.four_state_routing & three_track_failure",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB08-C3",
                statement="sqlglot AST 分区门禁拦住 DATE(create_time) 函数包裹与缺失过滤，干跑三区门禁在 100 GiB 红区触发熔断；但目录漏登仍会把歧义问法误判为可直执。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch06 6.5",
                local_verification_anchor="mechanism.partition_gate_and_dry_run & boundaries",
            ).to_dict(),
        ]


def main() -> int:
    return Lab08TaskContractClarificationRouting.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
