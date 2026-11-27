#!/usr/bin/env python3
"""Minimal example lab (LAB-00) used solely to exercise the lab_base framework.

Not part of OFFICIAL_LABS.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Any, Dict

_LABS_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs.benchmarks import compute_all_benchmarks  # noqa: E402
from data_agent_labs.contracts import (  # noqa: E402
    ClaimAnnotation,
    EvidenceSupportType,
    mark_simulated,
    mark_stub,
)
from data_agent_labs.engine import build_warehouse_db  # noqa: E402
from data_agent_labs.lab_base import BaseLab, LabContext  # noqa: E402


class ExampleQueryStub:
    """Deterministic [STUB] planner used only in LAB-00 framework smoke check."""

    @staticmethod
    def build_sql(use_preagg: bool) -> Dict[str, Any]:
        if use_preagg:
            sql = (
                "WITH r AS (SELECT line_id, SUM(refund_minor) AS refund_minor "
                "FROM sales_refunds WHERE refund_status = 'settled' GROUP BY line_id) "
                "SELECT SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor "
                "FROM sales_orders s LEFT JOIN r ON s.line_id = r.line_id "
                "WHERE s.quarter = '2026Q3' AND s.status = 'paid'"
            )
            return mark_stub("ExampleQueryStub", sql, rule_basis="pre_aggregate_refunds")
        sql = (
            "SELECT SUM(s.discounted_minor - COALESCE(r.refund_minor, 0)) AS net_minor "
            "FROM sales_orders s LEFT JOIN sales_refunds r ON s.line_id = r.line_id "
            "WHERE s.quarter = '2026Q3' AND s.status = 'paid'"
        )
        return mark_stub("ExampleQueryStub", sql, rule_basis="naive_direct_join")


class Lab00Example(BaseLab):
    lab_id = "LAB-00"
    title = "框架自检示例 (Framework Smoke Example)"
    folder_name = "lab00_example"
    book_chapters = ("Framework",)
    required_capabilities = ()

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--snapshot",
            choices=["S0", "S1"],
            default="S1",
            help="Warehouse snapshot for smoke query (default: S1)",
        )
        parser.add_argument(
            "--inject-fail",
            action="store_true",
            help="Intentionally fail an assertion to verify FAIL reporting",
        )

    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        db_file = str(ctx.temp_dir / "smoke_baseline.db")
        with build_warehouse_db(
            db_file, snapshot_id=ctx.args.snapshot, engine=ctx.capabilities.engine_mode
        ) as conn:
            stub_out = ExampleQueryStub.build_sql(use_preagg=False)
            rows = conn.execute_dicts(stub_out["decision"])
        naive_val = int(rows[0]["net_minor"])
        expected_naive = 25000 if ctx.args.snapshot == "S0" else 35000
        self.check("baseline_naive_matches_expected", naive_val, expected_naive)
        return {
            "snapshot": ctx.args.snapshot,
            "stub": stub_out,
            "delivered_value_minor": naive_val,
            "summary": f"直接 JOIN 得到 {naive_val} 分",
        }

    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        bm = compute_all_benchmarks()
        db_file = str(ctx.temp_dir / "smoke_mech.db")
        with build_warehouse_db(
            db_file, snapshot_id=ctx.args.snapshot, engine=ctx.capabilities.engine_mode
        ) as conn:
            stub_out = ExampleQueryStub.build_sql(use_preagg=True)
            rows = conn.execute_dicts(stub_out["decision"])
        gov_val = int(rows[0]["net_minor"])
        oracle = (
            bm["q3_v2_net_s0_minor"]
            if ctx.args.snapshot == "S0"
            else bm["q3_v2_net_s1_minor"]
        )
        expected = oracle + 1 if ctx.args.inject_fail else oracle
        self.check("mechanism_matches_oracle", gov_val, expected)
        return {
            "snapshot": ctx.args.snapshot,
            "stub": stub_out,
            "delivered_value_minor": gov_val,
            "oracle_minor": oracle,
            "simulated_scan": mark_simulated("estimated_scan_bytes", 12000, unit="bytes"),
            "summary": f"预聚合 CTE 得到 {gov_val} 分（基准 {oracle} 分）",
            "difference": f"消除了 1:N 扇出偏差（基准 {oracle} 分）",
            "cause": "ExampleQueryStub 按规则先按 line_id 预聚合退款",
        }

    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        # Verify read-only enforcement on temp database created during baseline
        ro_target = ctx.temp_dir / "smoke_mech.db"
        blocked = False
        try:
            with ctx.open_sql_db(str(ro_target), read_only=True) as ro_conn:
                ro_conn.execute("DELETE FROM sales_orders WHERE line_id = 'L1'")
        except Exception:
            blocked = True
        self.check_true("readonly_blocks_write", blocked)
        return {
            "readonly_write_blocked": blocked,
            "summary": "只读连接阻断 DELETE 语句",
        }

    def evidence_annotations(self, ctx, baseline_res, mechanism_res, boundaries_res):
        return [
            ClaimAnnotation(
                claim_id="LAB00-C1",
                statement="框架公共基类在原生 DuckDB 与兼容降级层上返回一致的整数分字典结构",
                support_type=EvidenceSupportType.X1,
                book_section="Framework",
                local_verification_anchor="fetch_dicts & BaseLab.check",
            ).to_dict()
        ]


if __name__ == "__main__":
    sys.exit(Lab00Example.cli_main())
