#!/usr/bin/env python3
"""LAB-15: 评测口径与漂移哨兵 (Evaluation Metrics & Drift Sentinel).

Aligned with《Google Data Agent 架构解析》Ch13 (13.1.1, 13.1.2 drift, 13.2.3 seven-level funnel & canary sentinel).
- Does NOT call any LLM, Google API, Dataplex, Cloud Scheduler, Looker, or network endpoint.
- Synthetic 5-row conversation export log is self-contained and marked [SYNTHETIC] (not BigQuery export).
- Does NOT repeat LAB-05's 65 vs 35 SCRIPT parent-child double-counting demo.
- Tables for equivalence and fanout comparisons are loaded cleanly from `ch03_minimal_fanout_sample`;
  enum drift uses `refund_events_s3_drift` in memory only without modifying seed files.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import load_seed_json  # noqa: E402
from data_agent_labs.contracts import ClaimAnnotation, EvidenceSupportType  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


SYNTHETIC_EXPORT_ROWS: Tuple[Dict[str, Any], ...] = (
    {"conversation_id": "C1", "task_id": "T1", "attempt_id": 1, "session_id": "S1"},
    {"conversation_id": "C1", "task_id": "T1", "attempt_id": 2, "session_id": "S2"},
    {"conversation_id": "C1", "task_id": "T2", "attempt_id": 1, "session_id": "S3"},
    {"conversation_id": "C2", "task_id": "T3", "attempt_id": 1, "session_id": "S4"},
    {"conversation_id": "C2", "task_id": "T3", "attempt_id": 1, "session_id": "S5"},
)

ANTI_JOIN_SQL_LEFT_JOIN = (
    "SELECT s.line_id, s.sales_amount_minor "
    "FROM sales_lines s LEFT JOIN refund_events r ON s.line_id = r.line_id "
    "WHERE r.refund_id IS NULL"
)
ANTI_JOIN_SQL_NOT_EXISTS = (
    "SELECT s.line_id, s.sales_amount_minor "
    "FROM sales_lines s "
    "WHERE NOT EXISTS (SELECT 1 FROM refund_events r WHERE r.line_id = s.line_id)"
)

NET_SQL_PREAGG = (
    "SELECT CAST(SUM(s.sales_amount_minor - COALESCE(r.refund_sum, 0)) AS BIGINT) AS net_minor "
    "FROM sales_lines s "
    "LEFT JOIN ("
    "SELECT line_id, SUM(refund_minor) AS refund_sum FROM refund_events GROUP BY line_id"
    ") r ON s.line_id = r.line_id"
)
NET_SQL_FANOUT_NAIVE = (
    "SELECT CAST(SUM(s.sales_amount_minor) - SUM(COALESCE(r.refund_minor, 0)) AS BIGINT) AS net_minor "
    "FROM sales_lines s "
    "LEFT JOIN refund_events r ON s.line_id = r.line_id"
)


def _compare_result_sets(
    rows_a: Sequence[Tuple[Any, ...]],
    rows_b: Sequence[Tuple[Any, ...]],
    *,
    epsilon: float,
    diverged_code: str = "RESULT_SET_DIVERGED",
) -> Dict[str, Any]:
    """Row-order agnostic result-set comparison within numeric tolerance |a - b| <= epsilon."""
    norm_a = sorted(tuple(r) for r in rows_a)
    norm_b = sorted(tuple(r) for r in rows_b)
    if len(norm_a) != len(norm_b):
        return {"status": diverged_code, "equivalent": False, "max_abs_diff": None}

    max_diff = 0.0
    for ra, rb in zip(norm_a, norm_b):
        if len(ra) != len(rb):
            return {"status": diverged_code, "equivalent": False, "max_abs_diff": None}
        for va, vb in zip(ra, rb):
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                diff = abs(float(va) - float(vb))
                if diff > max_diff:
                    max_diff = diff
                if diff > epsilon:
                    return {
                        "status": diverged_code,
                        "equivalent": False,
                        "max_abs_diff": max_diff,
                    }
            elif va != vb:
                return {"status": diverged_code, "equivalent": False, "max_abs_diff": None}
    return {"status": "EQUIVALENT", "equivalent": True, "max_abs_diff": max_diff}


def _setup_fanout_tables(ctx: LabContext, fanout_sample: Dict[str, Any]) -> Any:
    conn = ctx.open_sql_db(":memory:")
    conn.execute("DROP TABLE IF EXISTS sales_lines")
    conn.execute("DROP TABLE IF EXISTS refund_events")
    conn.execute("CREATE TABLE sales_lines (line_id VARCHAR, sales_amount_minor BIGINT)")
    conn.execute(
        "CREATE TABLE refund_events (refund_id VARCHAR, line_id VARCHAR, refund_minor BIGINT)"
    )
    for row in fanout_sample["sales_lines"]:
        conn.execute(
            "INSERT INTO sales_lines VALUES (?, ?)",
            (str(row["line_id"]), int(row["sales_amount_minor"])),
        )
    for row in fanout_sample["refund_events"]:
        conn.execute(
            "INSERT INTO refund_events VALUES (?, ?, ?)",
            (str(row["refund_id"]), str(row["line_id"]), int(row["refund_minor"])),
        )
    return conn


def _evaluate_sql_equivalence_and_fanout(
    conn: Any, *, epsilon: float
) -> Dict[str, Any]:
    anti_1_rows = [
        (str(r[0]), int(r[1])) for r in conn.execute(ANTI_JOIN_SQL_LEFT_JOIN).fetchall()
    ]
    anti_2_rows = [
        (str(r[0]), int(r[1])) for r in conn.execute(ANTI_JOIN_SQL_NOT_EXISTS).fetchall()
    ]
    string_status = (
        "CONSISTENT"
        if ANTI_JOIN_SQL_LEFT_JOIN.strip() == ANTI_JOIN_SQL_NOT_EXISTS.strip()
        else "INCONSISTENT"
    )
    anti_cmp = _compare_result_sets(anti_1_rows, anti_2_rows, epsilon=epsilon)

    preagg_net = int(conn.execute(NET_SQL_PREAGG).fetchone()[0])
    fanout_net = int(conn.execute(NET_SQL_FANOUT_NAIVE).fetchone()[0])
    net_cmp = _compare_result_sets(
        [(preagg_net,)], [(fanout_net,)], epsilon=epsilon
    )
    return {
        "epsilon": float(epsilon),
        "anti_join": {
            "left_join_rows": [list(r) for r in anti_1_rows],
            "not_exists_rows": [list(r) for r in anti_2_rows],
            "string_match_status": string_status,
            "result_set_status": anti_cmp["status"],
        },
        "net_sales_fanout": {
            "preagg_net_minor": preagg_net,
            "fanout_net_minor": fanout_net,
            "abs_diff_minor": abs(fanout_net - preagg_net),
            "result_set_status": net_cmp["status"],
        },
    }


def _evaluate_enum_sentinel(
    ctx: LabContext,
    drift_rows: Sequence[Dict[str, Any]],
    *,
    inject_enum: str = "",
) -> Dict[str, Any]:
    """Run in-memory enum cardinality drift sentinel over refund_events_s3_drift."""
    settled_rows = [r for r in drift_rows if r.get("refund_status") == "settled"]
    injectable_rows = {
        str(r["refund_status"]): r
        for r in drift_rows
        if r.get("refund_status") != "settled"
    }

    injected = inject_enum.strip()
    active_rows = list(settled_rows)
    added_rows = 0
    unknown_enum = False

    if injected:
        if injected in injectable_rows:
            active_rows.append(injectable_rows[injected])
            added_rows = 1
        elif injected != "settled":
            unknown_enum = True

    conn = ctx.open_sql_db(":memory:")
    conn.execute("DROP TABLE IF EXISTS refund_events_s3_active")
    conn.execute(
        "CREATE TABLE refund_events_s3_active ("
        "refund_id VARCHAR, line_id VARCHAR, refund_minor BIGINT, refund_status VARCHAR)"
    )
    for row in active_rows:
        conn.execute(
            "INSERT INTO refund_events_s3_active VALUES (?, ?, ?, ?)",
            (
                str(row["refund_id"]),
                str(row["line_id"]),
                int(row["refund_minor"]),
                str(row["refund_status"]),
            ),
        )

    execution_error = False
    try:
        settled_total = int(
            conn.execute(
                "SELECT COALESCE(SUM(refund_minor), 0) FROM refund_events_s3_active "
                "WHERE refund_status = 'settled'"
            ).fetchone()[0]
        )
        full_total = int(
            conn.execute(
                "SELECT COALESCE(SUM(refund_minor), 0) FROM refund_events_s3_active"
            ).fetchone()[0]
        )
        enum_values = sorted(
            str(r[0])
            for r in conn.execute(
                "SELECT DISTINCT refund_status FROM refund_events_s3_active"
            ).fetchall()
        )
    except Exception:
        execution_error = True
        raise

    baseline_enum_set = ["settled"]
    cardinality = len(enum_values)
    under_counted = full_total - settled_total
    drift_detected = cardinality != len(baseline_enum_set) or enum_values != baseline_enum_set

    if unknown_enum:
        reason_code = "UNKNOWN_ENUM_VALUE"
        adjudication_reason = None
        new_metric_bucket = None
        rerun_golden = False
    elif drift_detected:
        reason_code = "ENUM_CARDINALITY_CHANGED"
        adjudication_reason = "HUMAN_ADJUDICATION_REQUIRED"
        new_metric_bucket = None
        rerun_golden = True
    else:
        reason_code = "NO_ENUM_DRIFT"
        adjudication_reason = None
        new_metric_bucket = None
        rerun_golden = False

    return {
        "inject_enum": injected,
        "added_rows": added_rows,
        "active_row_count": len(active_rows),
        "baseline_enum_set": baseline_enum_set,
        "observed_enum_set": enum_values,
        "cardinality": cardinality,
        "execution_error": execution_error,
        "settled_filtered_minor": settled_total,
        "full_total_minor": full_total,
        "under_counted_minor": under_counted,
        "alert_triggered": drift_detected,
        "rerun_golden": rerun_golden,
        "auto_merged_into_settled": False,
        "new_metric_bucket": new_metric_bucket,
        "reason_code": reason_code,
        "adjudication_reason_code": adjudication_reason,
    }


class Lab15EvalDriftSentinel(BaseLab):
    """Demonstrates session-grain metrics, result-set equivalence vs string match, and enum drift sentinel."""

    lab_id = "LAB-15"
    title = "评测口径与漂移哨兵 (Evaluation Metrics & Drift Sentinel)"
    folder_name = "lab15_eval_drift_sentinel"
    book_chapters = ("Ch13",)
    required_capabilities = ()
    evidence_filename = "lab15_evidence.json"

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--inject-enum",
            default="",
            help="在内存中注入新的退款枚举值（例如 PARTIAL_REFUNDED），仅影响 interactive_cli_run",
        )
        parser.add_argument(
            "--epsilon",
            type=float,
            default=1e-6,
            help="结果集数值等价绝对误差阈值（默认 1e-6），仅影响 interactive_cli_run",
        )

    def _compute_session_counts(self) -> Dict[str, Any]:
        rows = list(SYNTHETIC_EXPORT_ROWS)
        session_count = len({r["session_id"] for r in rows})
        conversation_count = len({r["conversation_id"] for r in rows})
        task_count = len({r["task_id"] for r in rows})
        attempt_count = len({(r["task_id"], int(r["attempt_id"])) for r in rows})
        return {
            "marker": "[SYNTHETIC]",
            "label": "[SYNTHETIC] conversation_export_rows",
            "rows": rows,
            "row_count": len(rows),
            "baseline_session_id_distinct": session_count,
            "conversation_count": conversation_count,
            "task_count": task_count,
            "attempt_count": attempt_count,
        }

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        seed = load_seed_json()
        counts = self._compute_session_counts()

        fanout_conn = _setup_fanout_tables(ctx, seed["ch03_minimal_fanout_sample"])
        default_sql_eval = _evaluate_sql_equivalence_and_fanout(fanout_conn, epsilon=1e-6)
        enum_uninjected = _evaluate_enum_sentinel(
            ctx, seed["refund_events_s3_drift"], inject_enum=""
        )

        self.check("seg1_base_session_distinct_5", counts["baseline_session_id_distinct"], 5)
        self.check(
            "seg2_base_antijoin_string_inconsistent",
            default_sql_eval["anti_join"]["string_match_status"],
            "INCONSISTENT",
        )
        self.check(
            "seg3_base_uninjected_settled_2000",
            enum_uninjected["settled_filtered_minor"],
            2000,
        )
        self.check("seg3_base_uninjected_cardinality_1", enum_uninjected["cardinality"], 1)

        return {
            "summary": (
                f"基线失真：COUNT(DISTINCT session_id)={counts['baseline_session_id_distinct']} 被当成会话数（真实仅 {counts['conversation_count']}）；"
                f"等价反连接字符串比对误判为 {default_sql_eval['anti_join']['string_match_status']}；"
                f"静默过滤 WHERE refund_status = 'settled' 在无哨兵时始终返回 {enum_uninjected['settled_filtered_minor']}"
            ),
            "session_granularity_baseline": {
                "synthetic_export": counts,
                "reported_conversation_count": counts["baseline_session_id_distinct"],
            },
            "string_match_baseline": {
                "anti_join_string_status": default_sql_eval["anti_join"]["string_match_status"],
                "left_join_rows": default_sql_eval["anti_join"]["left_join_rows"],
                "not_exists_rows": default_sql_eval["anti_join"]["not_exists_rows"],
            },
            "enum_baseline_uninjected": enum_uninjected,
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        seed = load_seed_json()
        fanout_sample = seed["ch03_minimal_fanout_sample"]
        drift_rows = seed["refund_events_s3_drift"]

        # Segment 1: 3-tier identity counts from the 5 [SYNTHETIC] export rows
        counts = self._compute_session_counts()
        self.check("seg1_mech_conv_2", counts["conversation_count"], 2)
        self.check("seg1_mech_task_3", counts["task_count"], 3)
        self.check("seg1_mech_attempt_4", counts["attempt_count"], 4)
        self.check(
            "seg1_base_ne_mech",
            counts["baseline_session_id_distinct"],
            counts["conversation_count"],
            comparator="ne",
        )

        # Segment 2: SQL string vs result-set equivalence & fanout divergence
        fanout_conn = _setup_fanout_tables(ctx, fanout_sample)
        eval_default_eps = _evaluate_sql_equivalence_and_fanout(fanout_conn, epsilon=1e-6)
        eval_loose_eps = _evaluate_sql_equivalence_and_fanout(fanout_conn, epsilon=10000.0)

        seed_sales_total = sum(int(r["sales_amount_minor"]) for r in fanout_sample["sales_lines"])
        seed_refund_total = sum(int(r["refund_minor"]) for r in fanout_sample["refund_events"])
        seed_expected_net = seed_sales_total - seed_refund_total
        refunded_ids = {r["line_id"] for r in fanout_sample["refund_events"]}
        seed_expected_antijoin = [
            [str(r["line_id"]), int(r["sales_amount_minor"])]
            for r in fanout_sample["sales_lines"]
            if r["line_id"] not in refunded_ids
        ]

        self.check(
            "seg2_antijoin_left_matches_seed",
            eval_default_eps["anti_join"]["left_join_rows"],
            seed_expected_antijoin,
        )
        self.check(
            "seg2_antijoin_not_exists_matches_seed",
            eval_default_eps["anti_join"]["not_exists_rows"],
            seed_expected_antijoin,
        )
        self.check("seg2_antijoin_locked_sl2_3000", eval_default_eps["anti_join"]["left_join_rows"], [["SL-2", 3000]])
        self.check(
            "seg2_antijoin_equiv_under_default_eps",
            eval_default_eps["anti_join"]["result_set_status"],
            "EQUIVALENT",
        )
        self.check(
            "seg2_preagg_matches_seed_10000",
            eval_default_eps["net_sales_fanout"]["preagg_net_minor"],
            seed_expected_net,
        )
        self.check("seg2_preagg_locked_10000", eval_default_eps["net_sales_fanout"]["preagg_net_minor"], 10000)
        self.check("seg2_fanout_locked_20000", eval_default_eps["net_sales_fanout"]["fanout_net_minor"], 20000)
        self.check(
            "seg2_fanout_diverged_default_eps",
            eval_default_eps["net_sales_fanout"]["result_set_status"],
            "RESULT_SET_DIVERGED",
        )
        self.check(
            "seg2_fanout_equiv_eps_10000",
            eval_loose_eps["net_sales_fanout"]["result_set_status"],
            "EQUIVALENT",
        )

        # Segment 3: Enum cardinality sentinel (baseline uninjected, PARTIAL_REFUNDED injected, unknown value)
        enum_uninjected = _evaluate_enum_sentinel(ctx, drift_rows, inject_enum="")
        enum_partial = _evaluate_enum_sentinel(
            ctx, drift_rows, inject_enum="PARTIAL_REFUNDED"
        )
        enum_unknown = _evaluate_enum_sentinel(
            ctx, drift_rows, inject_enum="CHARGEBACK_PENDING"
        )

        self.check("seg3_uninjected_card_1", enum_uninjected["cardinality"], 1)
        self.check("seg3_uninjected_alert_false", enum_uninjected["alert_triggered"], False)
        self.check("seg3_uninjected_settled_2000", enum_uninjected["settled_filtered_minor"], 2000)
        self.check("seg3_uninjected_full_2000", enum_uninjected["full_total_minor"], 2000)

        self.check("seg3_partial_exec_err_false", enum_partial["execution_error"], False)
        self.check("seg3_partial_settled_still_2000", enum_partial["settled_filtered_minor"], 2000)
        self.check("seg3_partial_full_2500", enum_partial["full_total_minor"], 2500)
        self.check("seg3_partial_undercount_500", enum_partial["under_counted_minor"], 500)
        self.check("seg3_partial_card_2", enum_partial["cardinality"], 2)
        self.check("seg3_partial_reason", enum_partial["reason_code"], "ENUM_CARDINALITY_CHANGED")
        self.check("seg3_partial_rerun_golden_true", enum_partial["rerun_golden"], True)
        self.check("seg3_partial_bucket_none", enum_partial["new_metric_bucket"], None)
        self.check(
            "seg3_partial_adjudication_reason",
            enum_partial["adjudication_reason_code"],
            "HUMAN_ADJUDICATION_REQUIRED",
        )
        self.check(
            "seg3_partial_no_auto_merge",
            enum_partial["auto_merged_into_settled"],
            False,
        )

        self.check("seg3_unknown_reason", enum_unknown["reason_code"], "UNKNOWN_ENUM_VALUE")
        self.check("seg3_unknown_added_0", enum_unknown["added_rows"], 0)
        self.check("seg3_unknown_card_1", enum_unknown["cardinality"], 1)

        # CLI-only interactive scenario
        cli_epsilon = float(ctx.args.epsilon)
        cli_sql_eval = _evaluate_sql_equivalence_and_fanout(fanout_conn, epsilon=cli_epsilon)
        cli_enum = _evaluate_enum_sentinel(
            ctx, drift_rows, inject_enum=str(ctx.args.inject_enum)
        )

        return {
            "summary": (
                f"三级口径与哨兵生效：5 行合成日志对应 conversation={counts['conversation_count']}/"
                f"task={counts['task_count']}/attempt={counts['attempt_count']}；"
                f"等价反连接判 EQUIVALENT、扇出 20000 vs 预聚合 10000 判 RESULT_SET_DIVERGED；"
                f"注入 PARTIAL_REFUNDED 时基数变 {enum_partial['cardinality']} 触发 "
                f"{enum_partial['reason_code']}（少算 {enum_partial['under_counted_minor']}，待 {enum_partial['adjudication_reason_code']}）"
            ),
            "session_granularity_mechanism": counts,
            "sql_equivalence_and_fanout": {
                "default_epsilon": eval_default_eps,
                "loose_epsilon_10000": eval_loose_eps,
            },
            "enum_cardinality_sentinel": {
                "uninjected": enum_uninjected,
                "injected_partial_refunded": enum_partial,
                "injected_unknown_enum": enum_unknown,
            },
            "interactive_cli_run": {
                "inject_enum_arg": str(ctx.args.inject_enum),
                "epsilon_arg": cli_epsilon,
                "sql_equivalence": cli_sql_eval,
                "enum_sentinel": cli_enum,
            },
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        boundary_payload = {
            "sentinel_cannot_classify_enum": True,
            "non_demonstrated_items": {
                "retrieval_binding": {
                    "name": "检索与绑定准确率 (Retrieval & Binding Recall@K)",
                    "demonstrated": False,
                },
                "ast_invariants": {
                    "name": "AST 结构不变量合规率 (AST Invariant Pass Rate)",
                    "demonstrated": False,
                },
                "trajectory_budget": {
                    "name": "轨迹收敛效率与预算合规率 (Trajectory Efficiency & Budget Compliance)",
                    "demonstrated": False,
                },
                "dataplex": {
                    "name": "Dataplex Data Profile 订阅",
                    "demonstrated": False,
                },
                "cloud_scheduler": {
                    "name": "Cloud Scheduler 定时金丝雀回归",
                    "demonstrated": False,
                },
                "looker": {
                    "name": "Looker 权威财务看板跨路径比对",
                    "demonstrated": False,
                },
            },
        }

        for key in (
            "retrieval_binding",
            "ast_invariants",
            "trajectory_budget",
            "dataplex",
            "cloud_scheduler",
            "looker",
        ):
            self.check(
                f"bnd_{key}_demonstrated_false",
                boundary_payload["non_demonstrated_items"][key]["demonstrated"],
                False,
            )

        return {"sentinel_and_scope_boundary": boundary_payload}

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        b_sess = baseline_res["session_granularity_baseline"]["reported_conversation_count"]
        m_conv = mechanism_res["session_granularity_mechanism"]["conversation_count"]
        b_str = baseline_res["string_match_baseline"]["anti_join_string_status"]
        m_eq = mechanism_res["sql_equivalence_and_fanout"]["default_epsilon"]["anti_join"][
            "result_set_status"
        ]
        partial = mechanism_res["enum_cardinality_sentinel"]["injected_partial_refunded"]
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": (
                f"会话数 {b_sess} vs {m_conv}；"
                f"等价反连接比对 {b_str} vs {m_eq}；"
                f"S3 新增枚举 settled 仅 {partial['settled_filtered_minor']} vs 全量 {partial['full_total_minor']}"
                f"（少算 {partial['under_counted_minor']}，触发 {partial['reason_code']}）"
            ),
            "cause": (
                "session_id 为单轮问答粒度、等价 SQL 文本不同而扇出 SQL 只从报错看不出虚增，"
                "且 WHERE refund_status = 'settled' 在新增枚举后仍无错返回旧值；"
                "必须用 conversation/task/attempt 三级标识、行序无关 ε 结果集比对与枚举基数哨兵并由人工裁决新口径"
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
                claim_id="LAB15-C1",
                statement="BigQuery 对话导出表 session_id 为单轮问答粒度；5 行合成日志用 COUNT(DISTINCT session_id) 得 5，而 conversation_id=2、task_id=3、(task_id, attempt_id)=4。",
                support_type=EvidenceSupportType.G1,
                book_section="Ch13 13.1.1",
                local_verification_anchor="baseline.session_granularity_baseline vs mechanism.session_granularity_mechanism",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB15-C2",
                statement="行序无关加 ε=1e-6 结果集比较可判等价反连接为 EQUIVALENT，并将扇出 20000 与预聚合 10000 判为 RESULT_SET_DIVERGED。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch13 13.2.3",
                local_verification_anchor="mechanism.sql_equivalence_and_fanout",
            ).to_dict(),
            ClaimAnnotation(
                claim_id="LAB15-C3",
                statement="注入 PARTIAL_REFUNDED 后 settled 过滤无报错少算 500，枚举哨兵以 ENUM_CARDINALITY_CHANGED 触发重跑并挂起 HUMAN_ADJUDICATION_REQUIRED；不演示另外三个离线维度及 Dataplex/Cloud Scheduler/Looker。",
                support_type=EvidenceSupportType.D1,
                book_section="Ch13 13.1.2 三类漂移, 13.2.3 金丝雀哨兵",
                local_verification_anchor="mechanism.enum_cardinality_sentinel & boundaries",
            ).to_dict(),
        ]


def main() -> int:
    return Lab15EvalDriftSentinel.cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
