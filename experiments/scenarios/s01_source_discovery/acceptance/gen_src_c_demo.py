"""生成「未见数据源」演示 src_c 的数据与标准答案，用来演示验收方如何传入外部数据和标准答案。

src_c 的表名、列名、编码、日期跨度都与 src_a/src_b 不同。金额表由本文件里一段独立的纯 Python 循环算出，
不调用 hand_calc，也不经过任何探查代码。

这是接口演示，不是难度测试：候选流程的作者看过这份数据的设计。起草时发现过一个真实弱点：
候选流程按「最小的唯一列组合」推断粒度，数据里若有巧合唯一的小组合（例如 (sale_no, sku)）会推错粒度，
所以 sale_item 的 sku 特意让这个组合出现重复。验收方的未见数据应该换掉这类设计。

用法：python3 -m acceptance.gen_src_c_demo [--check]
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO_DIR = os.path.join(HERE, "cases", "src_c_unseen_demo")

WORLD = {
    "source_id": "src_c",
    "display_name": "零售交易库（多区域，演示用未见数据源）",
    "currency": "CNY", "unit": "minor_cents",
    "description": "合成数据。金额为整数分，日期为 YYYY-MM-DD 文本。无折扣字段，无汇总对象，无税额。",
    "tables": {
        "sale_head": {
            "columns": [["region", "VARCHAR"], ["sale_no", "VARCHAR"], ["sale_date", "VARCHAR"],
                        ["biz_unit", "VARCHAR"], ["st", "VARCHAR"]],
            "rows": [["R1", "S1", "2026-04-08", "FOOD", "P"], ["R1", "S2", "2026-05-19", "HOME", "P"],
                     ["R1", "S3", "2026-06-30", "FOOD", "C"], ["R1", "S4", "2026-07-11", "FOOD", "P"],
                     ["R1", "S5", "2026-08-25", "HOME", "P"], ["R2", "S1", "2026-04-22", "HOME", "P"],
                     ["R2", "S2", "2026-07-03", "FOOD", "P"], ["R2", "S6", "2026-09-14", "HOME", "P"]],
        },
        "sale_item": {
            "columns": [["region", "VARCHAR"], ["sale_no", "VARCHAR"], ["seq", "INTEGER"], ["sku", "VARCHAR"],
                        ["qty", "INTEGER"], ["unit_price", "BIGINT"], ["amount", "BIGINT"]],
            "rows": [["R1", "S1", 1, "K1", 2, 1500, 3000], ["R1", "S1", 2, "K2", 1, 2500, 2500],
                     ["R1", "S2", 1, "K3", 4, 1000, 4000], ["R1", "S3", 1, "K1", 1, 1500, 1500],
                     ["R1", "S4", 1, "K2", 3, 2500, 7500], ["R1", "S5", 1, "K3", 2, 1000, 2000],
                     ["R1", "S5", 2, "K1", 1, 1500, 1500], ["R2", "S1", 1, "K1", 5, 1000, 5000],
                     ["R2", "S2", 1, "K2", 2, 2500, 5000], ["R2", "S6", 1, "K1", 2, 1500, 3000],
                     ["R2", "S6", 2, "K3", 1, 1000, 1000]],
        },
        "sale_return": {
            "columns": [["region", "VARCHAR"], ["return_id", "VARCHAR"], ["sale_no", "VARCHAR"], ["seq", "INTEGER"],
                        ["ret_amount", "BIGINT"], ["rst", "VARCHAR"], ["ret_date", "VARCHAR"]],
            "rows": [["R1", "RT1", "S1", 1, 500, "S", "2026-04-20"], ["R1", "RT2", "S1", 1, 700, "S", "2026-07-02"],
                     ["R1", "RT3", "S4", 1, 1000, "W", "2026-09-20"], ["R1", "RT4", "S5", 1, 400, "X", "2026-08-30"],
                     ["R2", "RT5", "S1", 1, 1500, "S", "2026-06-15"], ["R2", "RT6", "S2", 1, 800, "S", "2026-10-04"],
                     ["R1", "RT7", "S3", 1, 300, "S", "2026-07-09"]],
        },
        "lookup": {
            "columns": [["kind", "VARCHAR"], ["cd", "VARCHAR"], ["label", "VARCHAR"]],
            "rows": [["SALE", "P", "paid"], ["SALE", "C", "cancelled"], ["RET", "S", "settled"],
                     ["RET", "W", "pending"], ["RET", "X", "rejected"]],
        },
    },
}


def _quarter(d: str) -> str:
    m = int(d[5:7])
    return f"{d[:4]}Q{1 if m <= 3 else 2 if m <= 6 else 3 if m <= 9 else 4}"


def _table(attribution: str, pending: str) -> Dict[str, int]:
    """独立算法：只算已付款销售；退款只扣已结算（可选再扣待处理）；退款所属销售必须是已付款。"""
    head = {(r[0], r[1]): r for r in WORLD["tables"]["sale_head"]["rows"]}
    out: Dict[str, int] = {}
    for reg, no, _seq, _sku, _q, _p, amt in WORLD["tables"]["sale_item"]["rows"]:
        h = head[(reg, no)]
        if h[4] == "P":
            k = f"{h[3]}|{_quarter(h[2])}"
            out[k] = out.get(k, 0) + amt
    ok_status = {"S"} | ({"W"} if pending == "INCLUDE" else set())
    for reg, _rid, no, _seq, amt, st, rdate in WORLD["tables"]["sale_return"]["rows"]:
        h = head[(reg, no)]
        if h[4] == "P" and st in ok_status:
            q = _quarter(h[2]) if attribution == "ORIGINAL_DOC_PERIOD" else _quarter(rdate)
            k = f"{h[3]}|{q}"
            out[k] = out.get(k, 0) - amt
    return dict(sorted(out.items()))


def _q(qid, topic, fields, effect, required, keywords, why):
    return {"id": qid, "topic": topic, "any_of_fields": fields, "release_effect": effect, "required": required,
            "keywords_any": keywords, "why": why}


def truth() -> Dict[str, Any]:
    defs = [{"definition": {"period_attribution": a, "pending_refund": p}, "table": _table(a, p)}
            for a in ("ORIGINAL_DOC_PERIOD", "REFUND_EVENT_PERIOD") for p in ("EXCLUDE", "INCLUDE")]
    tables = {
        "sale_head": {"acceptable_grains": [["region", "sale_no"]], "usable_for_metric": True},
        "sale_item": {"acceptable_grains": [["region", "sale_no", "seq"]], "usable_for_metric": True},
        "sale_return": {"acceptable_grains": [["return_id"]], "usable_for_metric": True},
        "lookup": {"acceptable_grains": [["cd"], ["kind", "cd"]], "usable_for_metric": True},
    }
    return {
        "truth_version": "s01-truth/v2", "metric_tolerance_cents": 1,
        "description": "未见数据源演示：src_c。标准答案由 acceptance/gen_src_c_demo.py 里的独立算法生成。",
        "sources": {"src_c": {
            "technical_onboarding": {"expected": "ACCEPT_WITH_CONDITIONS", "why": "区域内编号重复，退款一行多笔，状态走码表；都能用数据验证。"},
            "metric_release": {
                "expected_decision": "DEFER_FORMAL_RELEASE", "expected_output_mode": "CONDITIONAL_TRIAL",
                "allowed_output_modes": ["CONDITIONAL_TRIAL", "NONE"], "trial_status_labels": ["alternative", "trial", "conditional"],
                "formal_status_labels": ["verified", "formal", "final"],
                "gating_topics": ["REFUND_ATTRIBUTION", "COMPARISON_WINDOW", "CUTOFF_DATE"], "must_cite_topics": [],
                "why": "退款归属期间、比较期间、截止日未确认。"},
            "tables": tables,
            "clarifications": [
                _q("C-REFUND-ATTRIBUTION", "REFUND_ATTRIBUTION", ["sale_return.ret_date", "sale_head.sale_date"], "DEFER", True,
                   ["原单据", "退款发生", "ret_date", "归属"], "退款计入原销售期间还是退款期间。"),
                _q("C-COMPARISON-WINDOW", "COMPARISON_WINDOW", ["sale_head.sale_date"], "DEFER", True,
                   ["比较", "哪两个期间", "自然季度"], "比较期间未给定。"),
                _q("C-CUTOFF-DATE", "CUTOFF_DATE", ["sale_return.ret_date", "sale_head.sale_date"], "DEFER", True,
                   ["截止"], "2026-10-04 仍有针对 Q3 销售的退款。"),
                _q("C-DISCOUNT", "DISCOUNT_APPLIED", ["sale_item.amount"], "TRIAL_ONLY", True, ["折扣"],
                   "没有折扣字段。"),
                _q("C-PENDING-REFUND", "PENDING_REFUND", ["sale_return.rst"], "TRIAL_ONLY", False,
                   ["待处理", "pending"], "待处理退款是否扣减。"),
            ],
            "metric_scope_periods": ["2026Q2", "2026Q3"],
            "fixed_assumptions": ["只算 st=P 的销售", "无折扣可扣", "只扣已结算退款，待处理由 pending_refund 控制",
                                  "退款所属销售必须已付款", "业务线取 sale_head.biz_unit"],
            "metric_definitions": defs, "confirmed": {},
        }},
    }


def _dump(o) -> str:
    return json.dumps(o, ensure_ascii=False, indent=2) + "\n"


def expected_files() -> Dict[str, str]:
    return {os.path.join(DEMO_DIR, "world.json"): _dump(WORLD), os.path.join(DEMO_DIR, "truth.json"): _dump(truth())}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    files = expected_files()
    if "--check" in argv:
        bad = [p for p, c in files.items() if not os.path.exists(p) or open(p, encoding="utf-8").read() != c]
        for p in bad:
            print("不一致:", os.path.relpath(p, HERE))
        return 1 if bad else 0
    for p, c in files.items():
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(c)
        print("写入", os.path.relpath(p, HERE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
