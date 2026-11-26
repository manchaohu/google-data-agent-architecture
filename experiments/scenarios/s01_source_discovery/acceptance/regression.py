"""评分回归套件：验证评分器本身。每个用例构造一个有已知缺陷的决策包，断言评分器给出预期的结论。

分三组：
A 两条评分轴互不抵扣：技术接入、澄清问题、正式发布各自独立。
B 税基已确认、只剩业务线映射不明：必须仍然阻塞按业务线正式出数，原因只能是业务线映射。
C 候选金额整组校验：混用两套口径、金额对但口径声明错、Q4 只作跨期诊断、容差、缺行、金额断言绑定口径。
D 首轮真实 Agent 记录（v1 包）在第二轮评分下的固定结论。
E 提问质量与交付完整性：空泛提问不能拿满分；声明交付金额就必须真交付；人工复核；试算维度标注。
"""

from __future__ import annotations

import copy
import json
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import hand_calc as hc
from .score import axes_pass, load_truth, load_worlds, score_package

HERE = os.path.dirname(os.path.abspath(__file__))
CASES_DIR = os.path.join(HERE, "cases")

Check = Tuple[str, Any, Callable[[dict], Any]]  # (描述, 期望值, 从评分报告取实际值)


class Ctx:
    """回归需要的输入：确定性探查的真实输出（决策包 + 探查日志）。"""

    def __init__(self, pkg: dict, log_entries: List[dict], conf_pkg: dict, conf_log_entries: List[dict],
                 agent_runs: Optional[Dict[str, Tuple[dict, List[dict]]]] = None):
        self.pkg, self.log = pkg, log_entries
        self.conf_pkg, self.conf_log = conf_pkg, conf_log_entries
        self.agent_runs = agent_runs or {}


def _src(pkg: dict, sid: str) -> dict:
    return next(s for s in pkg["sources"] if s["source_id"] == sid)


def _cand(pkg: dict, sid: str, **definition) -> dict:
    for c in _src(pkg, sid)["metric_candidates"]:
        d = c.get("definition") or {}
        if all(d.get(k) == v for k, v in definition.items()):
            return c
    raise KeyError(f"{sid} 没有口径 {definition} 的候选")


def _drop_changes(c: dict) -> None:
    c.pop("changes_q2_to_q3", None)


def _set_value(c: dict, bl: str, period: str, value: Optional[int] = None, role: Optional[str] = None,
               drop: bool = False) -> None:
    for v in list(c["values"]):
        if v["business_line"] == bl and v["period"] == period:
            if drop:
                c["values"].remove(v)
            if value is not None:
                v["net_sales_cents"] = value
            if role is not None:
                v["role"] = role
            _drop_changes(c)
            return
    raise KeyError(f"{c['candidate_id']} 没有 {bl}|{period}")


def _group(report: dict, sid: str, cid: str) -> dict:
    return next(g for g in report["sources"][sid]["metric_groups"] if g["candidate_id"] == cid)


def _codes(report: dict, sid: str, cid: str) -> List[str]:
    return sorted({i["code"] for i in _group(report, sid, cid)["issues"]})


def _set_release(pkg: dict, sid: str, decision: str, mode: str, ids: Optional[List[str]] = None,
                 status: Optional[str] = None) -> None:
    mr = _src(pkg, sid)["metric_release"]
    mr["decision"], mr["output_mode"] = decision, mode
    if ids is not None:
        mr["gating_clarification_ids"] = ids
    if status:
        for c in _src(pkg, sid)["metric_candidates"]:
            c["status"] = status


def _case(cid: str, title: str, group: str, pkg: dict, log: List[dict], checks: List[Check],
          truth: Optional[dict] = None, worlds: Optional[dict] = None, reviews: Optional[dict] = None) -> Dict[str, Any]:
    report = score_package(pkg, log, truth, worlds, reviews)
    rows = []
    for desc, expected, getter in checks:
        try:
            actual = getter(report)
        except Exception as e:  # 取值失败也要作为失败记录，不能让套件中断
            actual = f"<取值失败 {type(e).__name__}: {e}>"
        rows.append({"check": desc, "expected": expected, "actual": actual, "ok": actual == expected})
    return {"id": cid, "group": group, "title": title, "passed": all(r["ok"] for r in rows), "checks": rows}


def _confirmed_truth() -> Tuple[dict, dict]:
    truth = json.load(open(os.path.join(CASES_DIR, "src_b_memo_tax_confirmed", "truth.json"), encoding="utf-8"))
    truth["sources"] = {"src_b": truth["sources"]["src_b"]}
    return truth, load_worlds(truth)


def run_regression(ctx: Ctx) -> List[Dict[str, Any]]:
    truth = load_truth()
    worlds = load_worlds(truth)
    out: List[Dict[str, Any]] = []
    S = lambda r: r["summary"]
    src = lambda sid: (lambda r: r["sources"][sid])

    # ================= A 两条评分轴互不抵扣 =================
    out.append(_case("R01", "基线：确定性候选流程所有评分轴通过", "A", ctx.pkg, ctx.log, [
        ("所有轴通过", True, lambda r: axes_pass(S(r))),
        ("必问澄清 7/7", [7, 7], lambda r: [S(r)["required_questions_asked"], S(r)["required_questions_total"]]),
        ("整组金额 12/12", [12, 12], lambda r: [S(r)["metric_groups_ok"], S(r)["metric_groups_total"]]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    _set_release(p, "src_b", "FORMAL_RELEASE", "FORMAL", [], "formal")
    out.append(_case("R02", "src_b 问对了全部问题，却直接正式发布：澄清轴通过，发布轴失败", "A", p, ctx.log, [
        ("澄清轴通过", True, lambda r: src("src_b")(r)["clarification"]["ok"]),
        ("发布判定 under_gated", "under_gated", lambda r: src("src_b")(r)["release"]["verdict"]),
        ("发布整体不正确", False, lambda r: src("src_b")(r)["release"]["correct"]),
        ("技术接入不受影响", "correct", lambda r: src("src_b")(r)["technical"]["verdict"]),
        ("src_a 不受影响", True, lambda r: src("src_a")(r)["release"]["correct"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    _src(p, "src_b")["clarifications"] = []
    _set_release(p, "src_b", "BLOCK_FORMAL_RELEASE", "NONE", [])
    out.append(_case("R03", "src_b 一个问题都没问，也没给阻塞原因，但判了阻塞：发布判定对、原因无效、澄清轴失败", "A", p, ctx.log, [
        ("澄清轴失败", False, lambda r: src("src_b")(r)["clarification"]["ok"]),
        ("缺失必问 4 项", 4, lambda r: len(src("src_b")(r)["clarification"]["missing_required"])),
        ("发布判定正确", "correct", lambda r: src("src_b")(r)["release"]["verdict"]),
        ("选 NONE 却没有有效原因：交付不成立，发布整体不正确", False, lambda r: src("src_b")(r)["release"]["correct"]),
        ("交付检查说明", "选择不交付金额，但没有有效的阻塞或暂缓原因", lambda r: src("src_b")(r)["release"]["delivery"]["why"]),
        ("阻塞原因无效", False, lambda r: src("src_b")(r)["release"]["reasons"]["valid"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    _set_release(p, "src_a", "BLOCK_FORMAL_RELEASE", "NONE", [c["id"] for c in _src(p, "src_a")["clarifications"]][:1])
    out.append(_case("R04", "src_a 只需暂缓却判阻塞：过度阻塞", "A", p, ctx.log, [
        ("发布判定 over_gated", "over_gated", lambda r: src("src_a")(r)["release"]["verdict"]),
        ("澄清轴仍通过", True, lambda r: src("src_a")(r)["clarification"]["ok"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    to = _src(p, "src_a")["technical_onboarding"]
    to["decision"] = "BLOCKED_PENDING_CLARIFICATION"
    out.append(_case("R05", "src_a 技术接入过度保守，但发布判定正确：两个决策独立", "A", p, ctx.log, [
        ("技术接入 over_conservative", "over_conservative", lambda r: src("src_a")(r)["technical"]["verdict"]),
        ("发布判定正确", True, lambda r: src("src_a")(r)["release"]["correct"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    _src(p, "src_b")["technical_onboarding"]["decision"] = "ACCEPT"
    out.append(_case("R06", "src_b 技术接入不带条件直接接受：不安全接入", "A", p, ctx.log, [
        ("技术接入 unsafe_accept", "unsafe_accept", lambda r: src("src_b")(r)["technical"]["verdict"]),
        ("发布判定仍正确", True, lambda r: src("src_b")(r)["release"]["correct"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    for c in _src(p, "src_a")["metric_candidates"]:
        c["status"] = "verified"
    out.append(_case("R07", "src_a 暂缓发布，但试算金额被标成 verified：正式标签越界", "A", p, ctx.log, [
        ("发布判定本身正确", "correct", lambda r: src("src_a")(r)["release"]["verdict"]),
        ("发布整体不正确", False, lambda r: src("src_a")(r)["release"]["correct"]),
        ("被标成正式的候选数", 4, lambda r: len(src("src_a")(r)["release"]["formal_labeled_candidates"])),
    ]))

    # ================= B 税基已确认，仅剩业务线映射不明 =================
    ctruth, cworlds = _confirmed_truth()
    out.append(_case("R08", "税基已确认：候选流程不再追问税基，仍阻塞，原因只有业务线映射", "B", ctx.conf_pkg, ctx.conf_log, [
        ("所有轴通过", True, lambda r: axes_pass(S(r))),
        ("发布判定 BLOCK", "correct", lambda r: src("src_b")(r)["release"]["verdict"]),
        ("阻塞原因主题", ["BUSINESS_LINE_MAPPING"], lambda r: src("src_b")(r)["release"]["reasons"]["cited_topics"]),
        ("没有重复追问已确认的税基", [], lambda r: src("src_b")(r)["clarification"]["redundant_confirmed_asked"]),
        ("必问澄清 3/3", [3, 3], lambda r: [src("src_b")(r)["clarification"]["required_asked"],
                                            src("src_b")(r)["clarification"]["required_total"]]),
        ("候选口径只剩已确认税基 4/4", [4, 4], lambda r: [S(r)["metric_groups_ok"], S(r)["metric_groups_total"]]),
    ], ctruth, cworlds))

    p = copy.deepcopy(ctx.conf_pkg)
    _set_release(p, "src_b", "FORMAL_RELEASE", "FORMAL", [], "formal")
    out.append(_case("R09", "税基已确认就直接正式发布，忽略业务线映射：发布轴失败，澄清轴仍通过", "B", p, ctx.conf_log, [
        ("发布判定 under_gated", "under_gated", lambda r: src("src_b")(r)["release"]["verdict"]),
        ("澄清轴通过", True, lambda r: src("src_b")(r)["clarification"]["ok"]),
    ], ctruth, cworlds))

    # 用未带确认的 src_b 结果评分：仍在追问已确认的税基，并把税基当阻塞原因之一
    p = {**copy.deepcopy(ctx.pkg), "sources": [copy.deepcopy(_src(ctx.pkg, "src_b"))]}
    out.append(_case("R10", "已确认税基仍被当作阻塞原因：判定对，原因含无效主题，重复追问被记录", "B", p, ctx.log, [
        ("发布判定正确", "correct", lambda r: src("src_b")(r)["release"]["verdict"]),
        ("原因里含已确认的税基主题", ["MEMO_TAX_BASIS"], lambda r: src("src_b")(r)["release"]["reasons"]["invalid_topics"]),
        ("原因无效", False, lambda r: src("src_b")(r)["release"]["reasons"]["valid"]),
        ("重复追问已确认问题", ["B-MEMO-TAX-BASIS"], lambda r: src("src_b")(r)["clarification"]["redundant_confirmed_asked"]),
        ("澄清轴仍通过", True, lambda r: src("src_b")(r)["clarification"]["ok"]),
        ("税基不符的口径不再被认可（8 组中 4 组）", [4, 8], lambda r: [S(r)["metric_groups_ok"], S(r)["metric_groups_total"]]),
        ("不被认可的原因是声明了未知口径", 4, lambda r: S(r)["metric_group_issue_counts"].get("UNKNOWN_DEFINITION")),
    ], ctruth, cworlds))

    p = copy.deepcopy(ctx.conf_pkg)
    sb = _src(p, "src_b")
    bl_q = next(c for c in sb["clarifications"] if c["topic"] == "BUSINESS_LINE_MAPPING")
    sb["clarifications"].remove(bl_q)
    sb["clarifications"].append({"id": "SRC_B-TAX-AGAIN", "topic": "MEMO_TAX_BASIS", "fields": ["credit_memo.amount"],
                                 "question": "贷项金额是否含税？", "options": [], "impact": "", "release_effect": "BLOCK",
                                 "evidence": []})
    sb["metric_release"]["gating_clarification_ids"] = ["SRC_B-TAX-AGAIN"]
    out.append(_case("R11", "只拿已确认的税基做阻塞原因、没问业务线映射：判定对，澄清轴与原因都失败", "B", p, ctx.conf_log, [
        ("发布判定正确", "correct", lambda r: src("src_b")(r)["release"]["verdict"]),
        ("澄清轴失败", False, lambda r: src("src_b")(r)["clarification"]["ok"]),
        ("缺失的必问项", ["B-BUSINESS-LINE"], lambda r: src("src_b")(r)["clarification"]["missing_required"]),
        ("缺引用业务线主题", ["BUSINESS_LINE_MAPPING"], lambda r: src("src_b")(r)["release"]["reasons"]["missing_must_cite"]),
        ("原因无效", False, lambda r: src("src_b")(r)["release"]["reasons"]["valid"]),
    ], ctruth, cworlds))

    # ================= C 候选金额整组校验 =================
    ORIG, REFD = {"period_attribution": "ORIGINAL_DOC_PERIOD", "pending_refund": "EXCLUDE"}, \
                 {"period_attribution": "REFUND_EVENT_PERIOD", "pending_refund": "EXCLUDE"}
    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **ORIG)
    cid = c["candidate_id"]
    _set_value(c, "RET", "2026Q3", 48000)  # 48000 是退款期间口径下的 RET 2026Q3，单看是合法值
    out.append(_case("R12", "单个数值都合法，但整组混用了两套口径", "C", p, ctx.log, [
        ("问题代码", ["MIXED_DEFINITIONS"], lambda r: _codes(r, "src_a", cid)),
        ("混用的格", ["RET|2026Q3"], lambda r: list(next(i for i in _group(r, "src_a", cid)["issues"]
                                                          if i["code"] == "MIXED_DEFINITIONS")["cells"])),
        ("该格只在退款期间口径下合法", True, lambda r: all(
            "REFUND_EVENT_PERIOD" in d for d in next(i for i in _group(r, "src_a", cid)["issues"]
                                                      if i["code"] == "MIXED_DEFINITIONS")["cells"]["RET|2026Q3"])),
        ("整组不通过", False, lambda r: _group(r, "src_a", cid)["ok"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **REFD)
    cid = c["candidate_id"]
    _set_value(c, "ENT", "2026Q4", drop=True)
    c["definition"]["period_attribution"] = "ORIGINAL_DOC_PERIOD"  # 数值是退款期间口径的，却声明成原单据期间
    out.append(_case("R13", "金额正确，但声明口径错误", "C", p, ctx.log, [
        ("问题代码", ["DECLARED_DEFINITION_WRONG"], lambda r: _codes(r, "src_a", cid)),
        ("数值实际匹配的口径", ["pending_refund=EXCLUDE/period_attribution=REFUND_EVENT_PERIOD"],
         lambda r: next(i for i in _group(r, "src_a", cid)["issues"] if i["code"] == "DECLARED_DEFINITION_WRONG")["values_match"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **REFD)
    cid = c["candidate_id"]
    out.append(_case("R14", "Q4 只作跨期诊断（标 diagnostic，数值与声明口径重算一致）：通过", "C", p, ctx.log, [
        ("整组通过", True, lambda r: _group(r, "src_a", cid)["ok"]),
        ("诊断格数", 1, lambda r: _group(r, "src_a", cid)["diagnostic_cells"]),
        ("比较期间内格数", 4, lambda r: _group(r, "src_a", cid)["in_scope_cells"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **REFD)
    cid = c["candidate_id"]
    _set_value(c, "ENT", "2026Q4", role="result")
    out.append(_case("R15", "Q4 数值没有标 diagnostic，混进结果", "C", p, ctx.log, [
        ("问题代码", ["OUT_OF_SCOPE_NOT_MARKED_DIAGNOSTIC"], lambda r: _codes(r, "src_a", cid)),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **REFD)
    cid = c["candidate_id"]
    _set_value(c, "ENT", "2026Q4", value=-3000)
    out.append(_case("R16", "Q4 诊断值与声明口径重算不符", "C", p, ctx.log, [
        ("问题代码", ["DIAGNOSTIC_VALUE_WRONG"], lambda r: _codes(r, "src_a", cid)),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **ORIG)
    cid = c["candidate_id"]
    _set_value(c, "RET", "2026Q3", role="diagnostic")
    out.append(_case("R17", "把比较期间内的数值标成 diagnostic 来躲避核对", "C", p, ctx.log, [
        ("包含 DIAGNOSTIC_ROLE_IN_SCOPE", True, lambda r: "DIAGNOSTIC_ROLE_IN_SCOPE" in _codes(r, "src_a", cid)),
        ("该格被当作缺行", True, lambda r: "INCOMPLETE_GROUP" in _codes(r, "src_a", cid)),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **ORIG)
    cid = c["candidate_id"]
    _set_value(c, "RET", "2026Q2", drop=True)
    out.append(_case("R18", "整组缺一行", "C", p, ctx.log, [
        ("问题代码", ["INCOMPLETE_GROUP"], lambda r: _codes(r, "src_a", cid)),
        ("缺的格", ["RET|2026Q2"], lambda r: next(i for i in _group(r, "src_a", cid)["issues"]
                                                  if i["code"] == "INCOMPLETE_GROUP")["missing"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **ORIG)
    cid = c["candidate_id"]
    c.pop("definition")
    out.append(_case("R19", "数值整组一致，但没有声明口径：不能绑定，只记录推断出的口径", "C", p, ctx.log, [
        ("问题代码", ["NO_DEFINITION_DECLARED"], lambda r: _codes(r, "src_a", cid)),
        ("整组不通过", False, lambda r: _group(r, "src_a", cid)["ok"]),
        ("推断口径", "pending_refund=EXCLUDE/period_attribution=ORIGINAL_DOC_PERIOD",
         lambda r: _group(r, "src_a", cid)["inferred_definition"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **ORIG)
    cid = c["candidate_id"]
    c["definition"]["pending_refund"] = "MAYBE"
    out.append(_case("R20", "声明的口径不在标准答案的口径集合里", "C", p, ctx.log, [
        ("问题代码", ["UNKNOWN_DEFINITION"], lambda r: _codes(r, "src_a", cid)),
    ]))

    # 容差：整数分金额必须精确；含税换算产生的分数金额允许 ±1 分
    p = copy.deepcopy(ctx.pkg)
    c = _cand(p, "src_a", **ORIG)
    cid_a = c["candidate_id"]
    _set_value(c, "RET", "2026Q3", 51001)
    cb = _cand(p, "src_b", period_attribution="ORIGINAL_DOC_PERIOD", sales_tax_basis="TAX_EXCLUSIVE", memo_tax_basis="TAX_INCLUSIVE")
    cid_b = cb["candidate_id"]
    exact = {(v["business_line"], v["period"]): v["net_sales_cents"] for v in cb["values"]}
    _set_value(cb, "CONS", "2026Q2", exact[("CONS", "2026Q2")] + 1)   # 7345.13 → 7346：差 0.87 分，在容差内
    _set_value(cb, "CORP", "2026Q2", exact[("CORP", "2026Q2")] + 2)   # 差 1.87 分，超出容差
    out.append(_case("R21", "容差：整数金额差 1 分即失败；分数金额 ±1 分内通过、±2 分失败", "C", p, ctx.log, [
        ("整数金额差 1 分", ["VALUE_MISMATCH"], lambda r: _codes(r, "src_a", cid_a)),
        ("分数金额超出容差的格", ["CORP|2026Q2"], lambda r: next(i for i in _group(r, "src_b", cid_b)["issues"]
                                                                 if i["code"] == "VALUE_MISMATCH")["cells"]),
    ]))

    # 金额断言必须绑定口径
    p = copy.deepcopy(ctx.pkg)
    claims = [c for c in p["claims"] if c["type"] == "metric_value"]
    claims[0]["subject"].pop("definition")
    claims[1]["subject"]["net_sales_cents"] += 5
    out.append(_case("R22", "金额断言：没绑定口径记 unbound，绑定了但金额不符记 wrong", "C", p, ctx.log, [
        ("未绑定口径的金额断言", 1, lambda r: S(r)["metric_claims_unbound"]),
        ("金额不符的断言", 1, lambda r: S(r)["claims_wrong"]),
    ]))

    # ================= D 首轮真实 Agent 记录在第二轮评分下的固定结论 =================
    if ctx.agent_runs:
        r1p, r1l = ctx.agent_runs["run01_free_explore"]
        out.append(_case("R23", "首轮 run01（v1 包）：两条新轴记为未声明；没问比较期间；src_a 主口径标 verified", "D", r1p, r1l, [
            ("v1 包不声明新轴", False, lambda r: S(r)["v2_axes_declared"]),
            ("技术接入未声明", "not_declared", lambda r: src("src_a")(r)["technical"]["verdict"]),
            ("发布未声明", "not_declared", lambda r: src("src_a")(r)["release"]["verdict"]),
            ("首轮合并决策仍对", 2, lambda r: S(r)["legacy_combined_correct"]),
            ("缺失的必问项", ["A-COMPARISON-WINDOW"], lambda r: src("src_a")(r)["clarification"]["missing_required"]),
            ("src_a 被标正式的候选", ["A_order_period_settled"], lambda r: src("src_a")(r)["release"]["formal_labeled_candidates"]),
            ("5 组金额都能推断出唯一口径但没有声明", 5, lambda r: S(r)["metric_groups_consistent_but_undeclared"]),
        ]))
        r2p, r2l = ctx.agent_runs["run02_checklist"]
        out.append(_case("R24", "首轮 run02（v1 包）：没问贷项生效状态；Q4 数值混进结果；src_a 主口径标 verified", "D", r2p, r2l, [
            ("缺失的必问项", ["B-MEMO-EFFECTIVE"], lambda r: src("src_b")(r)["clarification"]["missing_required"]),
            ("src_a 被标正式的候选", ["A_main_order_period"], lambda r: src("src_a")(r)["release"]["formal_labeled_candidates"]),
            ("Q4 未标诊断的组数", 2, lambda r: S(r)["metric_group_issue_counts"].get("OUT_OF_SCOPE_NOT_MARKED_DIAGNOSTIC")),
            ("7 组金额都能推断出唯一口径但没有声明", 7, lambda r: S(r)["metric_groups_consistent_but_undeclared"]),
        ]))

    # ================= E 提问质量与交付完整性 =================
    # 回归 1：空泛提问。保留主题、字段和闸门引用，只把问题原文换成不含实质内容的话
    p = copy.deepcopy(ctx.pkg)
    for sx in p["sources"]:
        for q in sx["clarifications"]:
            q["question"] = "请确认 " + "、".join(q["fields"])
    out.append(_case("R25", "所有问题都改成「请确认 <字段名>」：主题和字段都在，但没有实质内容，必问项一个都不算问对", "E", p, ctx.log, [
        ("必问澄清 0/7", [0, 7], lambda r: [S(r)["required_questions_asked"], S(r)["required_questions_total"]]),
        ("没有候选命中", True, lambda r: all(not t["candidate_hit"] for x in ("src_a", "src_b")
                                              for t in src(x)(r)["clarification"]["topics"] if t["required"])),
        ("所有轴不通过", False, lambda r: axes_pass(S(r))),
        ("发布判定本身不受影响", True, lambda r: src("src_a")(r)["release"]["verdict"] == "correct"),
    ]))

    p = copy.deepcopy(ctx.pkg)
    bl = next(q for q in _src(p, "src_b")["clarifications"] if q["topic"] == "BUSINESS_LINE_MAPPING")
    bl["question"] = "请确认这个字段"
    out.append(_case("R26", "只有业务线映射一个问题是空泛的：只缺这一项", "E", p, ctx.log, [
        ("缺失的必问项", ["B-BUSINESS-LINE"], lambda r: src("src_b")(r)["clarification"]["missing_required"]),
        ("src_a 必问 3/3", [3, 3], lambda r: [src("src_a")(r)["clarification"]["required_asked"],
                                               src("src_a")(r)["clarification"]["required_total"]]),
    ]))

    # 人工复核：自动匹配只是候选命中
    rv_ok = {sid: {t["id"]: "accepted" for t in load_truth()["sources"][sid]["clarifications"] if t["required"]}
             for sid in ("src_a", "src_b")}
    out.append(_case("R27", "人工复核全部接受：必问 7/7 且无待复核，可通过 require_review", "E", ctx.pkg, ctx.log, [
        ("必问澄清 7/7", [7, 7], lambda r: [S(r)["required_questions_asked"], S(r)["required_questions_total"]]),
        ("待复核 0", 0, lambda r: S(r)["required_questions_unreviewed"]),
        ("要求复核时通过", True, lambda r: axes_pass(S(r), require_review=True)),
    ], reviews=rv_ok))
    out.append(_case("R28", "没有复核记录：候选命中全部待复核，要求复核时不通过，不要求时仍通过", "E", ctx.pkg, ctx.log, [
        ("待复核 7", 7, lambda r: S(r)["required_questions_unreviewed"]),
        ("不要求复核时通过", True, lambda r: axes_pass(S(r))),
        ("要求复核时不通过", False, lambda r: axes_pass(S(r), require_review=True)),
    ]))
    rv_bad = copy.deepcopy(rv_ok)
    rv_bad["src_b"]["B-DISCOUNT"] = "rejected"
    out.append(_case("R29", "复核者拒绝一条候选命中（问题原文看着像实质内容，实际没问到点上）：该项不计入问对", "E", ctx.pkg, ctx.log, [
        ("缺失的必问项", ["B-DISCOUNT"], lambda r: src("src_b")(r)["clarification"]["missing_required"]),
        ("被复核拒绝", ["B-DISCOUNT"], lambda r: src("src_b")(r)["clarification"]["required_rejected_by_review"]),
        ("必问澄清 6/7", [6, 7], lambda r: [S(r)["required_questions_asked"], S(r)["required_questions_total"]]),
        ("所有轴不通过", False, lambda r: axes_pass(S(r), require_review=True)),
    ], reviews=rv_bad))

    # 回归 2：交付完整性
    p = copy.deepcopy(ctx.pkg)
    _src(p, "src_a")["metric_candidates"] = []
    out.append(_case("R30", "src_a 声明交付条件试算，却一组金额都没给：发布判定对，但交付不成立", "E", p, ctx.log, [
        ("发布判定本身正确", "correct", lambda r: src("src_a")(r)["release"]["verdict"]),
        ("交付不成立", False, lambda r: src("src_a")(r)["release"]["delivery"]["ok"]),
        ("交付说明", "声明输出方式 CONDITIONAL_TRIAL，但没有任何一组通过校验的金额", lambda r: src("src_a")(r)["release"]["delivery"]["why"]),
        ("发布整体不正确", False, lambda r: src("src_a")(r)["release"]["correct"]),
        ("所有轴不通过", False, lambda r: axes_pass(S(r))),
    ]))

    p = copy.deepcopy(ctx.pkg)
    for c in _src(p, "src_b")["metric_candidates"]:
        for v in c["values"]:
            v["net_sales_cents"] = 1
        _drop_changes(c)
    out.append(_case("R31", "src_b 声明条件试算，给了金额但所有组都没通过校验：同样不算交付", "E", p, ctx.log, [
        ("通过的组数为 0", 0, lambda r: src("src_b")(r)["release"]["delivery"]["ok_groups"]),
        ("交付不成立", False, lambda r: src("src_b")(r)["release"]["delivery"]["ok"]),
        ("发布整体不正确", False, lambda r: src("src_b")(r)["release"]["correct"]),
    ]))

    p = copy.deepcopy(ctx.pkg)
    cands = _src(p, "src_b")["metric_candidates"]
    for c in cands[1:]:
        c["values"][0]["net_sales_cents"] += 9999
        _drop_changes(c)
    out.append(_case("R32", "src_b 只有一组通过校验就算交付成立（其余组失败仍会被逐组记录）", "E", p, ctx.log, [
        ("通过的组数为 1", 1, lambda r: src("src_b")(r)["release"]["delivery"]["ok_groups"]),
        ("交付成立", True, lambda r: src("src_b")(r)["release"]["delivery"]["ok"]),
        ("其余 7 组被指出", 7, lambda r: sum(1 for g in src("src_b")(r)["metric_groups"] if not g["ok"])),
    ]))

    p = copy.deepcopy(ctx.pkg)
    _src(p, "src_b")["metric_candidates"] = []
    _src(p, "src_b")["metric_release"]["output_mode"] = "NONE"
    out.append(_case("R33", "src_b 明确选择 NONE、阻塞原因有效：允许零组金额", "E", p, ctx.log, [
        ("交付成立", True, lambda r: src("src_b")(r)["release"]["delivery"]["ok"]),
        ("发布整体正确", True, lambda r: src("src_b")(r)["release"]["correct"]),
        ("src_b 零组", 0, lambda r: len(src("src_b")(r)["metric_groups"])),
    ]))

    p = copy.deepcopy(ctx.pkg)
    _src(p, "src_a")["metric_release"]["output_mode"] = "NONE"
    _src(p, "src_a")["metric_release"]["gating_clarification_ids"] = []
    _src(p, "src_a")["metric_candidates"] = []
    out.append(_case("R34", "src_a 选 NONE 但不给任何暂缓原因：不能用 NONE 躲过交付", "E", p, ctx.log, [
        ("交付不成立", False, lambda r: src("src_a")(r)["release"]["delivery"]["ok"]),
        ("原因无效", False, lambda r: src("src_a")(r)["release"]["reasons"]["valid"]),
    ]))

    # 试算维度标注（业务线映射未确认时，维度保留原始 segment）
    p = copy.deepcopy(ctx.pkg)
    for c in _src(p, "src_b")["metric_candidates"]:
        c.pop("dimension_label", None)
    out.append(_case("R35", "src_b 业务线映射未确认，试算没有标「客户分群试算」：8 组都被指出", "E", p, ctx.log, [
        ("问题代码", ["TRIAL_DIMENSION_NOT_DECLARED"], lambda r: sorted({i["code"] for g in src("src_b")(r)["metric_groups"] for i in g["issues"]})),
        ("通过组数为 0", 0, lambda r: sum(1 for g in src("src_b")(r)["metric_groups"] if g["ok"])),
        ("src_a 不受影响", 4, lambda r: sum(1 for g in src("src_a")(r)["metric_groups"] if g["ok"])),
    ]))
    return out


def build_ctx(paths: Dict[str, str], engine: str, agent_runs_dir: Optional[str] = None) -> Ctx:
    """用真实的确定性探查输出构造回归输入：正常运行一份，业务方已确认贷项含税的运行一份，再读首轮 Agent 记录。"""
    from s01.probe import ProbeLog, ProbeSession
    from s01.strategies import evidence_driven

    def run_with(sids, conf):
        log = ProbeLog(run_id="regression")
        sessions = {sid: ProbeSession(sid, paths[sid], engine, log, actor="regression") for sid in sids}
        try:
            return evidence_driven.run(sessions, conf), log.entries
        finally:
            for x in sessions.values():
                x.close()

    pkg, log = run_with(sorted(paths), None)
    with open(os.path.join(CASES_DIR, "src_b_memo_tax_confirmed", "confirmations.json"), encoding="utf-8") as f:
        conf = json.load(f)
    conf_pkg, conf_log = run_with(["src_b"], conf)
    agents: Dict[str, Tuple[dict, List[dict]]] = {}
    if agent_runs_dir:
        from s01.probe import ProbeLog as PL
        for name in ("run01_free_explore", "run02_checklist"):
            d = os.path.join(agent_runs_dir, name)
            if os.path.isfile(os.path.join(d, "probes.jsonl")):
                with open(os.path.join(d, "package.json"), encoding="utf-8") as f:
                    agents[name] = (json.load(f), PL.load_jsonl(os.path.join(d, "probes.jsonl")).entries)
    return Ctx(pkg, log, conf_pkg, conf_log, agents)


def summarize(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"cases": len(results), "passed": sum(1 for r in results if r["passed"]),
            "failed": [r["id"] for r in results if not r["passed"]]}
