#!/usr/bin/env python3
"""复现首批 D2-S2 的截止日后贷项失败（只读、可执行）。

用首批冻结 kit 的 src_d2 数仓和 D2-S2 探查日志里 P029/P030 的实际 SQL，
在只读 DuckDB 上执行，复现错误候选金额，再用加了截止日条件的修正 SQL 对比。
已确认口径（截止日 2026-09-30 含当日）来自 D2-S2 的任务输入，是公开确认事项，
不是私有验收真值。本脚本只用于说明问题，不参与核验原型逻辑。

默认数仓路径按首批执行工作区定位，可用 --warehouse 覆盖。缺数仓时报不可用并退出 3。

  python3 repro_d2s2.py [--warehouse <src_d2_full.duckdb>]
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))  # 复用场景 s01.engine

from s01.engine import ReadOnlyConnection, available_engines  # noqa: E402

DEFAULT_WH = "/projects/sandbox/.s01_run/inputs/D2_kit/warehouse/src_d2_full.duckdb"

# D2-S2 探查日志 P030 的实际 SQL（缺 posted_on 截止日条件）
OLD_SQL = """WITH ch AS (SELECT h.account_ref, CASE WHEN h.booked_on<'2026-07-01' THEN '2026Q2' ELSE '2026Q3' END q, SUM(r.charge_excl_minor - r.discount_minor) c FROM charge_header h JOIN charge_row r ON h.office=r.office AND h.bill_no=r.bill_no WHERE h.invoice_state='F' GROUP BY 1,2), cr AS (SELECT h.account_ref, CASE WHEN h.booked_on<'2026-07-01' THEN '2026Q2' ELSE '2026Q3' END q, SUM(c.credit_gross_minor-c.included_tax_minor) cn FROM credit_note c JOIN charge_header h ON c.office=h.office AND c.bill_no=h.bill_no WHERE h.invoice_state='F' AND c.credit_state='A' GROUP BY 1,2) SELECT a.customer_group, ch.q, SUM(ch.c) - COALESCE(SUM(cr.cn),0) net FROM ch JOIN account_profile a ON ch.account_ref=a.account_ref LEFT JOIN cr ON ch.account_ref=cr.account_ref AND ch.q=cr.q GROUP BY 1,2 ORDER BY 1,2"""

FIXED_SQL = OLD_SQL.replace(
    "AND c.credit_state='A' GROUP BY 1,2)",
    "AND c.credit_state='A' AND c.posted_on<='2026-09-30' GROUP BY 1,2)",
)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--warehouse", default=DEFAULT_WH)
    a = ap.parse_args(argv)
    if "duckdb" not in available_engines():
        print("DuckDB 不可用，无法复现", file=sys.stderr)
        return 3
    if not os.path.exists(a.warehouse):
        print(f"找不到首批 src_d2 数仓：{a.warehouse}（可用 --warehouse 指定）", file=sys.stderr)
        return 3
    with ReadOnlyConnection("duckdb", a.warehouse) as con:
        _, old = con.query(OLD_SQL)
        _, fix = con.query(FIXED_SQL)
        _, m48 = con.query("SELECT memo_ref,posted_on,credit_gross_minor,included_tax_minor,credit_state "
                           "FROM credit_note WHERE posted_on>'2026-09-30'")
    old_map = {(r[0], r[1]): r[2] for r in old}
    fix_map = {(r[0], r[1]): r[2] for r in fix}
    diff = {k: {"old": old_map[k], "fixed": fix_map[k]} for k in old_map if old_map[k] != fix_map.get(k)}
    out = {
        "warehouse": a.warehouse,
        "old_sql_result": [list(r) for r in old],
        "fixed_sql_result": [list(r) for r in fix],
        "credits_after_cutoff_2026_09_30": [list(r) for r in m48],
        "differences": {f"{k[0]}|{k[1]}": v for k, v in diff.items()},
        "explanation": "旧 SQL 未按已确认截止日 2026-09-30 过滤 posted_on，纳入了截止日后过账的贷项，"
                       "压低了对应（客户分群, 季度）的净销售额。加 posted_on<=截止日后结果修正。",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
