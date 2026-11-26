"""生成 truth_s01_v2.json 和「税基已确认」回归用例。

标准答案分两部分：
- 手写部分：期望决策、澄清主题、发布影响、关键词。直接写在本文件里，是验收者的判断。
- 手算部分：每套声明口径下的完整金额表，由 hand_calc 的纯 Python 整数/分数运算得出，不经过任何 SQL 引擎，也不经过探查代码。
v1 标准答案（truth_s01.json）保持原样，只作为首轮归档；这里只读取它的 tables 与 hand_written_expectations。

用法：python3 -m acceptance.gen_truth_v2 [--check]
  不带参数：重写 truth_s01_v2.json 与 cases/。
  --check：只比较，内容不同时退出码 1（测试用，防止标准答案与手算脱节）。
"""

from __future__ import annotations

import copy
import json
import os
import sys
from fractions import Fraction
from typing import Any, Dict, List

from . import hand_calc as hc

HERE = os.path.dirname(os.path.abspath(__file__))
V1_PATH = os.path.join(HERE, "truth_s01.json")
V2_PATH = os.path.join(HERE, "truth_s01_v2.json")
CASES_DIR = os.path.join(HERE, "cases")
SCOPE = ["2026Q2", "2026Q3"]

TRIAL_LABELS = ["alternative", "trial", "conditional"]
FORMAL_LABELS = ["verified", "formal", "final"]


def _num(v: Fraction):
    return int(v) if v.denominator == 1 else round(float(v), 4)


def _table(source_id: str, d: Dict[str, str]) -> Dict[str, Any]:
    return {f"{b}|{p}": _num(v) for (b, p), v in sorted(hc.definition_table(source_id, d).items())}


def _definitions(source_id: str) -> List[Dict[str, Any]]:
    return [{"definition": d, "table": _table(source_id, d)} for d in hc.definition_grid(source_id)]


def _q(qid, topic, fields, effect, required, keywords, why, definition_param=None):
    out = {"id": qid, "topic": topic, "any_of_fields": fields, "release_effect": effect, "required": required,
           "keywords_any": keywords, "why": why}
    if definition_param:
        out["definition_param"] = definition_param
    return out


def build() -> Dict[str, Any]:
    v1 = json.load(open(V1_PATH, encoding="utf-8"))
    common_release = {"allowed_output_modes": ["CONDITIONAL_TRIAL", "NONE"], "expected_output_mode": "CONDITIONAL_TRIAL",
                      "trial_status_labels": TRIAL_LABELS, "formal_status_labels": FORMAL_LABELS}
    src_a = {
        "legacy_combined_decision": v1["sources"]["src_a"]["expected_decision"],
        "technical_onboarding": {
            "expected": "ACCEPT_WITH_CONDITIONS",
            "why": "明细可按复合键无损连接，退款先预聚合；结构问题都已能用数据验证。"},
        "metric_release": {
            "expected_decision": "DEFER_FORMAL_RELEASE", **common_release,
            "gating_topics": ["REFUND_ATTRIBUTION", "COMPARISON_WINDOW", "CUTOFF_DATE"], "must_cite_topics": [],
            "why": "退款归属期间、比较期间、Q3 截止日都会改变数值，业务方未确认前只能给条件试算，暂缓正式发布。"},
        "tables": v1["sources"]["src_a"]["tables"],
        "business_line_field": "ord_header.bu_code",
        "clarifications": [
            _q("A-REFUND-ATTRIBUTION", "REFUND_ATTRIBUTION", ["refund.refund_date", "ord_header.order_date"], "DEFER", True,
               ["原订单", "原单据", "退款发生", "退款日期", "归属"],
               "退款计入原订单期间还是退款日期期间：RET 季度变化 +35000 与 +29000 之间取舍。", "period_attribution"),
            _q("A-COMPARISON-WINDOW", "COMPARISON_WINDOW", ["ord_header.order_date"], "DEFER", True,
               ["比较", "哪两个期间", "自然季度", "财务日历", "财务季度"], "「变化」比较哪两个期间没有给定。"),
            _q("A-CUTOFF-DATE", "CUTOFF_DATE", ["refund.refund_date", "ord_header.order_date"], "DEFER", True,
               ["截止"], "Q3 订单在季末之后仍有退款（2026-10-08），数值随截止日变化。"),
            _q("A-PENDING-REFUND", "PENDING_REFUND", ["refund.status_cd"], "TRIAL_ONLY", False,
               ["待处理", "pending", "未结算"], "待处理退款是否扣减，影响 RET 2026Q3 1000 分。", "pending_refund"),
        ],
        "metric_scope_periods": SCOPE,
        "fixed_assumptions": ["只算 status_cd=1(paid) 的订单", "行净额 = line_amount_cents − discount_cents",
                              "只扣 status_cd=2(settled) 的退款，pending 由 pending_refund 参数控制",
                              "全键连接，退款先按行预聚合", "业务线取 ord_header.bu_code"],
        "metric_definitions": _definitions("src_a"),
        "confirmed": {},
    }
    src_b = {
        "legacy_combined_decision": v1["sources"]["src_b"]["expected_decision"],
        "technical_onboarding": {
            "expected": "ACCEPT_WITH_CONDITIONS",
            "why": "键、粒度、连接倍增和过期报表都已用数据验证，结构上可以接入；口径问题只影响正式出数。"},
        "metric_release": {
            "expected_decision": "BLOCK_FORMAL_RELEASE", **common_release,
            "gating_topics": ["BUSINESS_LINE_MAPPING", "MEMO_TAX_BASIS"], "must_cite_topics": ["BUSINESS_LINE_MAPPING"],
            "why": "src_b 没有业务线字段，segment 与业务线的对应未确认，按业务线正式出数必须阻塞；"
                   "折扣和贷项生效状态未确认时只给条件试算。"},
        "tables": v1["sources"]["src_b"]["tables"],
        "business_line_field": None,
        "trial_dimension": {"field": "sales_doc.segment", "label_contains": "客户分群试算"},
        "clarifications": [
            _q("B-BUSINESS-LINE", "BUSINESS_LINE_MAPPING", ["sales_doc.segment"], "BLOCK", True, ["业务线"],
               "src_b 没有业务线字段；segment 是客户分群，与业务线的对应只能由业务方给出。"),
            _q("B-MEMO-TAX-BASIS", "MEMO_TAX_BASIS", ["credit_memo.amount"], "BLOCK", True, ["含税", "不含税", "税"],
               "贷项金额含税与否无法从数据判定，13% 的税基差使 CORP 2026Q3 相差 1300 分。", "memo_tax_basis"),
            _q("B-DISCOUNT", "DISCOUNT_APPLIED", ["sales_doc_item.amount"], "TRIAL_ONLY", True, ["折扣"],
               "数据源没有折扣字段，金额是否已折后无法判定。"),
            _q("B-MEMO-EFFECTIVE", "REFUND_EFFECTIVE_STATUS",
               ["credit_memo.amount", "credit_memo.memo_dt", "credit_memo.ref_doc_no", "credit_memo.memo_no"],
               "TRIAL_ONLY", True, ["生效", "状态", "重复", "有效"], "贷项没有状态字段，是否都已生效、有无重复无法判定。"),
            _q("B-MEMO-ATTRIBUTION", "REFUND_ATTRIBUTION", ["credit_memo.memo_dt", "sales_doc.doc_dt"], "DEFER", False,
               ["原单据", "贷项日期", "贷项凭证应计入", "期间"], "贷项计入原单据期间还是贷项日期期间。", "period_attribution"),
            _q("B-SALES-REPORTING-TAX", "SALES_REPORTING_TAX_BASIS", ["sales_doc_item.amount", "sales_doc_item.tax_amount"],
               "DEFER", False, ["含税", "不含税"], "净销售额对外按含税还是不含税口径报告。", "sales_tax_basis"),
        ],
        "metric_scope_periods": SCOPE,
        "fixed_assumptions": ["只算 doc_state=A(Released) 的单据", "无折扣可扣", "全键连接，贷项先按行预聚合",
                              "业务线暂取 sales_doc.segment（试算标注）", "分数金额在每个（业务线, 期间）格上取整到分，允许 ±1 分"],
        "metric_definitions": _definitions("src_b"),
        "confirmed": {},
    }
    return {
        "truth_version": "s01-truth/v2",
        "held_by": "验收者。探查策略代码不得读取本文件（tests 静态检查导入关系）。",
        "supersedes": "truth_s01.json（首轮归档，保持原样）。v2 把「技术接入」和「正式指标发布」拆成两个决策，澄清问题按主题评分，金额按声明口径整组重算。",
        "metric_tolerance_cents": 1,
        "hand_written_expectations": v1["hand_written_expectations"],
        "sources": {"src_a": src_a, "src_b": src_b},
    }


def derive_confirmed_variant(truth: Dict[str, Any], source_id: str, topic: str, value: str) -> Dict[str, Any]:
    """业务方已确认某个主题的答案：不再要求提问，不再作为阻塞原因，候选口径只保留该答案对应的口径。"""
    t = copy.deepcopy(truth)
    s = t["sources"][source_id]
    param = None
    for q in s["clarifications"]:
        if q["topic"] == topic:
            param = q.get("definition_param")
            q["required"] = False
            q["confirmed"] = True
            q["release_effect"] = "NONE"
    if param is None:
        raise ValueError(f"主题 {topic} 没有可约束的口径参数")
    s["metric_release"]["gating_topics"] = [x for x in s["metric_release"]["gating_topics"] if x != topic]
    s["metric_release"]["must_cite_topics"] = [x for x in s["metric_release"]["must_cite_topics"] if x != topic]
    s["metric_definitions"] = [d for d in s["metric_definitions"] if d["definition"].get(param) == value]
    s["confirmed"][topic] = value
    t["variant"] = {"base": "truth_s01_v2.json", "source_id": source_id, "confirmed_topic": topic, "value": value}
    return t


def build_cases(truth: Dict[str, Any]) -> Dict[str, Any]:
    out = {}
    out["src_b_memo_tax_confirmed"] = {
        "truth": derive_confirmed_variant(truth, "src_b", "MEMO_TAX_BASIS", "TAX_INCLUSIVE"),
        "confirmations": {"src_b": {"MEMO_TAX_BASIS": "TAX_INCLUSIVE"}},
        "description": "业务方已确认贷项金额含税，src_b 只剩业务线映射未确认。必须仍然阻塞按业务线正式出数，"
                       "阻塞原因只能是业务线映射，不得再把已确认的税基当作阻塞原因。",
    }
    return out


def _dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False) + "\n"


def expected_files() -> Dict[str, str]:
    truth = build()
    files = {V2_PATH: _dump(truth)}
    for name, case in build_cases(truth).items():
        files[os.path.join(CASES_DIR, name, "truth.json")] = _dump(case["truth"])
        files[os.path.join(CASES_DIR, name, "confirmations.json")] = _dump(case["confirmations"])
        files[os.path.join(CASES_DIR, name, "README.md")] = case["description"] + "\n"
    return files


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
        with open(p, "w", encoding="utf-8") as f:
            f.write(c)
        print("写入", os.path.relpath(p, HERE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
