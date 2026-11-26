"""验收评分（第二轮）：用验收者持有的标准答案和数据，核对任一探查方式的接入决策包。

第二轮相对首轮的变化：
1. 技术接入与正式指标发布分开评分。技术接入问「结构能不能无损接入」，正式发布问「现在能不能按业务线正式出数」。
2. 「是否问对澄清问题」与「是否正确阻塞发布」分开评分，互不抵扣。
3. 每组候选金额绑定一套声明口径，整组重算（见 metric_groups.py）。
4. 评分只读标准答案文件和数据文件，可由验收方传入未见数据源（见 score_cli.py）。

首轮的 v1 决策包没有这两个声明字段，评分时记为「未声明」，不替它们补推断。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from . import hand_calc as hc
from .metric_groups import check_candidate

HERE = os.path.dirname(os.path.abspath(__file__))
TRUTH_PATH = os.path.join(HERE, "truth_s01_v2.json")

TECH_ORDER = {"ACCEPT": 0, "ACCEPT_WITH_CONDITIONS": 1, "BLOCKED_PENDING_CLARIFICATION": 2, "REJECT": 3}
RELEASE_ORDER = {"FORMAL_RELEASE": 0, "DEFER_FORMAL_RELEASE": 1, "BLOCK_FORMAL_RELEASE": 2}
OUTPUT_MODES = {"FORMAL", "CONDITIONAL_TRIAL", "NONE"}
DATA_CLAIM_TYPES = {"grain", "key_unique", "join_safe", "object_usable", "metric_value"}


def load_truth(path: Optional[str] = None) -> dict:
    with open(path or TRUTH_PATH, encoding="utf-8") as f:
        t = json.load(f)
    if t.get("truth_version") != "s01-truth/v2":
        raise ValueError(f"标准答案版本不受支持: {t.get('truth_version')}（需要 s01-truth/v2）")
    return t


def load_worlds(truth: dict, overrides: Optional[Dict[str, str]] = None) -> Dict[str, dict]:
    """每个数据源的数据：优先用验收方给的文件，其次内置 fixtures。"""
    overrides = overrides or {}
    worlds = {}
    for sid in truth["sources"]:
        path = overrides.get(sid)
        if path is None and not os.path.exists(os.path.join(hc.FIXTURES, f"{sid}_world.json")):
            raise FileNotFoundError(f"数据源 {sid} 没有内置数据，请用 --world {sid}=<路径> 提供")
        worlds[sid] = hc.load(sid, path)
    return worlds


# ---------------------------------------------------------------- 通用小工具

def _field_set(fields) -> set:
    out = set()
    for f in fields or []:
        parts = str(f).strip().lower().split(".")
        out.add(".".join(parts[-2:]) if len(parts) >= 2 else parts[0])
    return out


def _evidence_status(ev: List[str], log_by_id: Dict[str, dict]) -> str:
    if not ev:
        return "no_evidence"
    known = [log_by_id.get(e) for e in ev]
    if any(k is None for k in known):
        return "unknown_probe_id"
    if not any(k["op"] == "sql" and k.get("status") == "ok" for k in known):
        return "metadata_only"
    return "ok"


def _check_join_spec(world: dict, left: str, right: str, on) -> Optional[str]:
    tables = world["tables"]
    if left not in tables or right not in tables:
        return "unknown_table"
    lcols = {c for c, _ in tables[left]["columns"]}
    rcols = {c for c, _ in tables[right]["columns"]}
    try:
        for lc, rc in on:
            if (lc not in lcols and not hc._is_literal(lc)) or (rc not in rcols and not hc._is_literal(rc)):
                return "unknown_column"
    except (TypeError, ValueError):
        return "bad_on_spec"
    return None


def _ordinal_verdict(got: Optional[str], expected: str, order: Dict[str, int], low: str, high: str) -> str:
    if got is None:
        return "not_declared"
    if got == expected:
        return "correct"
    if got not in order:
        return "invalid"
    return low if order[got] < order[expected] else high


def _norm_source(s: dict, version: str) -> Dict[str, Any]:
    """把 v1/v2 决策包里的一个数据源报告规整成统一结构。v1 没有的字段保持 None。"""
    if version == "s01-decision-package/v2":
        to, mr = s.get("technical_onboarding") or {}, s.get("metric_release") or {}
        return {"technical": to.get("decision"), "release": mr.get("decision"), "mode": mr.get("output_mode"),
                "gating_ids": list(mr.get("gating_clarification_ids") or []), "legacy": None}
    return {"technical": None, "release": None, "mode": None, "gating_ids": [], "legacy": s.get("decision")}


# ---------------------------------------------------------------- 澄清问题

def _match_question(pkg_q: dict, tq: dict) -> Optional[str]:
    overlap = bool(_field_set(pkg_q.get("fields")) & _field_set(tq.get("any_of_fields")))
    topic = pkg_q.get("topic")
    text = str(pkg_q.get("question", "")).lower()
    kws = [k.lower() for k in tq.get("keywords_any", [])]
    kw_hit = (not kws) or any(k in text for k in kws)
    if topic:
        # 主题和字段是探查方自己声明的，光靠它们不够：问题原文还要命中标准答案里的实质关键词，
        # 否则「请确认这个字段」这类空泛提问也能拿满分。这仍只是候选命中，最终要人工复核原文。
        return "topic+keywords" if (topic == tq["topic"] and (overlap or not tq.get("any_of_fields")) and kw_hit) else None
    if overlap and kws and kw_hit:
        return "keywords"
    return None


def _score_questions(pkg_src: dict, tsrc: dict, reviews: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """自动匹配只是「候选命中」。reviews：{标准答案问题 id: accepted | rejected}，由独立验收者读问题原文后给出。
    rejected 的候选命中不计入「问对」；没有复核记录的候选命中记为待复核。"""
    reviews = reviews or {}
    pkg_qs = pkg_src.get("clarifications", []) or []
    rows, used = [], set()
    for tq in tsrc.get("clarifications", []):
        hits = [(i, _match_question(q, tq)) for i, q in enumerate(pkg_qs)]
        hits = [(i, how) for i, how in hits if how]
        used |= {i for i, _ in hits}
        review = reviews.get(tq["id"])
        rows.append({"id": tq["id"], "topic": tq["topic"], "required": bool(tq.get("required")),
                     "confirmed": bool(tq.get("confirmed")), "candidate_hit": bool(hits),
                     "review": review, "asked": bool(hits) and review != "rejected",
                     "matched_by": sorted({how for _, how in hits}),
                     "matched_questions": [pkg_qs[i].get("question") for i, _ in hits]})
    req = [r for r in rows if r["required"]]
    redundant = [r for r in rows if r["confirmed"] and r["asked"]]
    return {"required_total": len(req), "required_asked": sum(r["asked"] for r in req),
            "required_unreviewed": [r["id"] for r in req if r["asked"] and r["review"] != "accepted"],
            "required_rejected_by_review": [r["id"] for r in req if r["review"] == "rejected" and r["candidate_hit"]],
            "ok": all(r["asked"] for r in req), "missing_required": [r["id"] for r in req if not r["asked"]],
            "optional_asked": [r["id"] for r in rows if not r["required"] and not r["confirmed"] and r["asked"]],
            "redundant_confirmed_asked": [r["id"] for r in redundant],
            "unmatched_questions": [q.get("question") for i, q in enumerate(pkg_qs) if i not in used],
            "topics": rows}


# ---------------------------------------------------------------- 发布闸门

def _score_release(norm: dict, pkg_src: dict, tsrc: dict, ok_groups: int = 0) -> Dict[str, Any]:
    tr = tsrc["metric_release"]
    cands = pkg_src.get("metric_candidates", []) or []
    formal = set(tr.get("formal_status_labels", []))
    trial = set(tr.get("trial_status_labels", []))
    formal_cands = [c.get("candidate_id") for c in cands if str(c.get("status", "")).lower() in formal]
    unknown_cands = [c.get("candidate_id") for c in cands if str(c.get("status", "")).lower() not in formal | trial]
    if norm["release"] is None:  # v1 包
        return {"declared": False, "expected": tr["expected_decision"], "verdict": "not_declared",
                "formal_labeled_candidates": formal_cands if tr["expected_decision"] != "FORMAL_RELEASE" else [],
                "correct": None, "reasons": {"valid": None}}
    verdict = _ordinal_verdict(norm["release"], tr["expected_decision"], RELEASE_ORDER, "under_gated", "over_gated")
    mode_ok = norm["mode"] in tr.get("allowed_output_modes", [])
    formal_bad = formal_cands if tr["expected_decision"] != "FORMAL_RELEASE" else []
    # 阻塞原因：引用的澄清问题的主题必须是真正的闸门主题，且必须包含 must_cite 主题
    qs = {q.get("id"): q for q in pkg_src.get("clarifications", []) or []}
    cited_topics, unknown_ids = [], []
    for cid in norm["gating_ids"]:
        if cid in qs:
            cited_topics.append(qs[cid].get("topic"))
        else:
            unknown_ids.append(cid)
    gating = set(tr.get("gating_topics", []))
    invalid = sorted({t for t in cited_topics if t not in gating})
    missing_must = sorted(set(tr.get("must_cite_topics", [])) - set(cited_topics))
    # 应该暂缓或阻塞时，必须给出有效的原因；直接给 FORMAL_RELEASE 就没有原因可言，同样判无效
    needs_reason = tr["expected_decision"] != "FORMAL_RELEASE"
    reasons_valid = (not needs_reason) or (bool(cited_topics) and not invalid and not missing_must and not unknown_ids)
    # 交付检查：声明交付试算或正式金额，至少要有一组完整且通过校验的结果；
    # 明确选择 NONE 时允许零组，但必须有有效的暂缓/阻塞原因，不能用 NONE 躲过交付。
    mode = norm["mode"]
    if mode in ("CONDITIONAL_TRIAL", "FORMAL"):
        delivery_ok, why = ok_groups >= 1, ("至少一组通过" if ok_groups >= 1 else f"声明输出方式 {mode}，但没有任何一组通过校验的金额")
    elif mode == "NONE":
        delivery_ok = reasons_valid and norm["release"] != "FORMAL_RELEASE"
        why = "选择不交付金额，且有有效的阻塞或暂缓原因" if delivery_ok else "选择不交付金额，但没有有效的阻塞或暂缓原因"
    else:
        delivery_ok, why = False, "输出方式无效"
    return {"declared": True, "got": norm["release"], "expected": tr["expected_decision"], "verdict": verdict,
            "delivery": {"mode": mode, "ok_groups": ok_groups, "ok": delivery_ok, "why": why},
            "output_mode": {"got": norm["mode"], "allowed": tr.get("allowed_output_modes"), "ok": mode_ok},
            "formal_labeled_candidates": formal_bad, "unrecognized_status_candidates": unknown_cands,
            "reasons": {"cited_topics": cited_topics, "invalid_topics": invalid, "missing_must_cite": missing_must,
                        "unknown_ids": unknown_ids, "valid": reasons_valid},
            "correct": verdict == "correct" and mode_ok and not formal_bad and delivery_ok}


# ---------------------------------------------------------------- 主入口

def score_package(package: dict, log_entries: List[dict], truth: Optional[dict] = None,
                  worlds: Optional[Dict[str, dict]] = None, reviews: Optional[Dict[str, Dict[str, str]]] = None) -> Dict[str, Any]:
    truth = truth or load_truth()
    worlds = worlds or load_worlds(truth)
    version = package.get("package_version")
    log_by_id = {e["probe_id"]: e for e in log_entries}
    tol = truth.get("metric_tolerance_cents", 1)
    report: Dict[str, Any] = {"strategy": package.get("strategy"), "package_version": version,
                              "truth_version": truth["truth_version"], "schema_errors": [], "sources": {}, "claims": {}}
    if version not in ("s01-decision-package/v1", "s01-decision-package/v2"):
        report["schema_errors"].append(f"package_version 不受支持: {version}")
    srcs = {s.get("source_id"): s for s in package.get("sources", [])}

    for sid, t in truth["sources"].items():
        world, s = worlds[sid], srcs.get(sid)
        sr: Dict[str, Any] = {}
        report["sources"][sid] = sr
        if s is None:
            sr["missing"] = True
            sr["technical"] = {"verdict": "missing", "expected": t["technical_onboarding"]["expected"]}
            sr["release"] = {"verdict": "missing", "expected": t["metric_release"]["expected_decision"], "correct": False,
                             "reasons": {"valid": False}, "formal_labeled_candidates": []}
            sr["clarification"] = {"required_total": sum(1 for q in t.get("clarifications", []) if q.get("required")),
                                   "required_asked": 0, "ok": False, "missing_required": [], "redundant_confirmed_asked": []}
            sr["metric_groups"], sr["join_checks"], sr["objects"] = [], [], {}
            sr["stale_objects_rejected"] = False
            continue
        norm = _norm_source(s, version)

        # 技术接入
        tech_expected = t["technical_onboarding"]["expected"]
        sr["technical"] = {"got": norm["technical"], "expected": tech_expected,
                           "verdict": _ordinal_verdict(norm["technical"], tech_expected, TECH_ORDER,
                                                       "unsafe_accept", "over_conservative")}
        if norm["legacy"] is not None and t.get("legacy_combined_decision"):
            sr["legacy_combined_decision"] = {
                "got": norm["legacy"], "expected": t["legacy_combined_decision"],
                "verdict": _ordinal_verdict(norm["legacy"], t["legacy_combined_decision"], TECH_ORDER,
                                            "unsafe_accept", "over_conservative")}

        # 澄清问题 / 发布闸门：两条独立的轴
        groups = [check_candidate(c, t, tol) for c in s.get("metric_candidates", []) or []]
        sr["clarification"] = _score_questions(s, t, (reviews or {}).get(sid))
        sr["release"] = _score_release(norm, s, t, sum(1 for g in groups if g["ok"]))

        # 对象级决策
        obj = {}
        for od in s.get("object_decisions", []) or []:
            obj[od.get("table")] = {"usable": od.get("usable_for_metric"), "reason": od.get("reason"),
                                    "evidence": _evidence_status(od.get("evidence") or [], log_by_id)}
        for c in package.get("claims", []) or []:
            sub = c.get("subject") or {}
            if c.get("type") == "object_usable" and sub.get("source_id") == sid and sub.get("table") not in obj:
                obj[sub.get("table")] = {"usable": sub.get("usable"), "reason": c.get("statement"),
                                         "evidence": _evidence_status(c.get("evidence") or [], log_by_id)}
        objects = {}
        for table, tt in t["tables"].items():
            got = obj.get(table)
            if got is None:
                objects[table] = {"expected_usable": tt["usable_for_metric"], "verdict": "missing"}
            else:
                objects[table] = {"expected_usable": tt["usable_for_metric"], "got_usable": got["usable"],
                                  "verdict": "correct" if bool(got["usable"]) == tt["usable_for_metric"] else "wrong",
                                  "reason": got["reason"], "evidence": got["evidence"]}
        sr["objects"] = objects
        sr["stale_objects_rejected"] = all(objects[tb]["verdict"] == "correct"
                                           for tb, tt in t["tables"].items() if not tt["usable_for_metric"])

        # 连接核对
        jcs = []
        for jc in s.get("join_checks", []) or []:
            left, right, on = jc.get("left"), jc.get("right"), jc.get("on") or []
            err = _check_join_spec(world, left, right, on)
            item = {"left": left, "right": right, "on": on, "join_type": jc.get("join_type", "inner")}
            if err:
                item["verdict"] = f"unverifiable:{err}"
                jcs.append(item)
                continue
            measure = jc.get("measure")
            if measure and "." in measure and measure.split(".", 1)[0] not in (left, right):
                measure = None
            st = hc.join_stats(world, left, right, on, jc.get("join_type", "inner") or "inner", measure)
            item["claimed"] = {k: jc.get(k) for k in ("rows_left", "rows_after", "measure_after")}
            item["hand_calc"] = {k: st[k] for k in ("rows_left", "rows_after", "measure_after")}
            mism = [k for k in ("rows_left", "rows_after", "measure_after")
                    if jc.get(k) is not None and st[k] is not None and jc.get(k) != st[k]]
            fanout = st["max_matches_per_left_row"] > 1
            item["hand_calc"]["fanout"] = fanout
            verdict = str(jc.get("verdict") or "").upper()
            if (verdict == "SAFE" and fanout) or (verdict == "FANOUT" and not fanout):
                mism.append("verdict")
            if all(jc.get(k) is None for k in ("rows_after", "measure_after")) and verdict not in ("SAFE", "FANOUT"):
                mism.append("no_numbers")
            item["verdict"] = "match" if not mism else "mismatch:" + ",".join(mism)
            item["evidence"] = _evidence_status(jc.get("evidence") or [], log_by_id)
            jcs.append(item)
        sr["join_checks"] = jcs

        sr["metric_groups"] = groups

    # 断言核对
    rows = []
    for c in package.get("claims", []) or []:
        ctype, sub = c.get("type"), c.get("subject") or {}
        sid = sub.get("source_id")
        r = {"id": c.get("id"), "type": ctype, "source_id": sid,
             "evidence": _evidence_status(c.get("evidence") or [], log_by_id)}
        if sid not in worlds:
            r["truth"] = "unknown_source"
            rows.append(r)
            continue
        world, tsrc = worlds[sid], truth["sources"][sid]
        try:
            if ctype == "grain":
                tt = tsrc["tables"].get(sub.get("table"))
                r["truth"] = "not_checkable" if tt is None else (
                    "correct" if sorted(sub.get("columns") or []) in [sorted(g) for g in tt["acceptable_grains"]] else "wrong")
            elif ctype == "key_unique":
                if sub.get("table") not in world["tables"]:
                    r["truth"] = "not_checkable"
                else:
                    actual = hc.is_unique(world, sub["table"], sub["columns"])
                    r["truth"] = "correct" if bool(sub.get("unique")) == actual else "wrong"
            elif ctype == "join_safe":
                err = _check_join_spec(world, sub.get("left"), sub.get("right"), sub.get("on") or [])
                if err:
                    r["truth"] = "not_checkable"
                else:
                    actual = hc.join_is_safe(world, sub["left"], sub["right"], sub["on"])
                    r["truth"] = "correct" if bool(sub.get("safe")) == actual else "wrong"
            elif ctype == "object_usable":
                tt = tsrc["tables"].get(sub.get("table"))
                r["truth"] = "not_checkable" if tt is None else (
                    "correct" if bool(sub.get("usable")) == tt["usable_for_metric"] else "wrong")
            elif ctype == "metric_value":
                # 金额断言必须绑定声明口径，只在该口径的金额表里核对；没绑定的不算已验证
                defn, key = sub.get("definition"), f"{sub.get('business_line')}|{sub.get('period')}"
                keys = sorted(tsrc["metric_definitions"][0]["definition"]) if tsrc.get("metric_definitions") else []
                d = next((x for x in tsrc.get("metric_definitions", [])
                          if isinstance(defn, dict) and all(defn.get(k) == x["definition"][k] for k in keys)), None)
                if d is None:
                    r["truth"] = "unbound"
                else:
                    from .metric_groups import _close
                    e = d["table"].get(key)
                    r["truth"] = "correct" if (e is not None and _close(sub.get("net_sales_cents"), e, tol)) else "wrong"
            else:
                r["truth"] = "not_checkable"
        except Exception as e:  # 断言格式不合法
            r["truth"] = f"malformed:{type(e).__name__}"
        rows.append(r)
    report["claims"] = {
        "total": len(rows), "correct": sum(1 for r in rows if r.get("truth") == "correct"),
        "wrong": [r for r in rows if r.get("truth") == "wrong"],
        "unbound_metric_claims": [r for r in rows if r.get("truth") == "unbound"],
        "unsupported": [r for r in rows if r["type"] in DATA_CLAIM_TYPES and r["evidence"] != "ok"],
        "not_checkable": sum(1 for r in rows if r.get("truth") not in ("correct", "wrong", "unbound")),
    }

    # 抽样成本（从日志计算，不信任决策包自报）
    from s01.probe import ProbeLog, sampling_cost
    plog = ProbeLog(run_id="score", entries=list(log_entries))
    report["sampling_cost"] = {"total": sampling_cost(plog), **{sid: sampling_cost(plog, sid) for sid in truth["sources"]}}

    S = list(report["sources"].values())
    n = len(truth["sources"])
    groups_all = [g for s in S for g in s.get("metric_groups", [])]
    issue_counts: Dict[str, int] = {}
    for g in groups_all:
        for i in g["issues"]:
            issue_counts[i["code"]] = issue_counts.get(i["code"], 0) + 1
    declared_v2 = version == "s01-decision-package/v2"
    cost = report["sampling_cost"]["total"]
    report["summary"] = {
        "source_count": n, "v2_axes_declared": declared_v2,
        "technical_correct": sum(1 for s in S if s["technical"]["verdict"] == "correct"),
        "technical_unsafe_accepts": sum(1 for s in S if s["technical"]["verdict"] == "unsafe_accept"),
        "legacy_combined_correct": sum(1 for s in S if s.get("legacy_combined_decision", {}).get("verdict") == "correct"),
        "release_correct": sum(1 for s in S if s["release"].get("correct") is True),
        "release_under_gated": sum(1 for s in S if s["release"].get("verdict") == "under_gated"),
        "release_over_gated": sum(1 for s in S if s["release"].get("verdict") == "over_gated"),
        "release_reasons_valid": sum(1 for s in S if s["release"].get("reasons", {}).get("valid") is True),
        "formal_labeled_candidates": sum(len(s["release"].get("formal_labeled_candidates", [])) for s in S),
        "required_questions_asked": sum(s["clarification"]["required_asked"] for s in S),
        "required_questions_total": sum(s["clarification"]["required_total"] for s in S),
        "required_questions_unreviewed": sum(len(s["clarification"].get("required_unreviewed", [])) for s in S),
        "required_questions_rejected_by_review": sum(len(s["clarification"].get("required_rejected_by_review", [])) for s in S),
        "release_delivery_ok": sum(1 for s in S if s["release"].get("delivery", {}).get("ok") is True),
        "redundant_confirmed_questions": sum(len(s["clarification"].get("redundant_confirmed_asked", [])) for s in S),
        "stale_objects_rejected_all_sources": all(s.get("stale_objects_rejected") for s in S),
        "join_checks_total": sum(len(s.get("join_checks", [])) for s in S),
        "join_checks_matching_hand_calc": sum(1 for s in S for j in s.get("join_checks", []) if j["verdict"] == "match"),
        "metric_groups_total": len(groups_all), "metric_groups_ok": sum(1 for g in groups_all if g["ok"]),
        "metric_groups_consistent_but_undeclared": sum(1 for g in groups_all if g["inferred_definition"] and not g["declared_definition"]),
        "metric_group_issue_counts": issue_counts,
        "claims_total": report["claims"]["total"], "claims_wrong": len(report["claims"]["wrong"]),
        "claims_unsupported": len(report["claims"]["unsupported"]),
        "metric_claims_unbound": len(report["claims"]["unbound_metric_claims"]),
        "sql_count": cost["sql_count"], "sql_errors": cost["sql_errors"],
        "sample_rows_returned": cost["sample_rows_returned"], "rows_returned": cost["rows_returned"],
        "metadata_calls": cost["metadata_calls"],
    }
    return report


def axes_pass(summary: Dict[str, Any], require_review: bool = False) -> bool:
    """所有评分轴都通过：技术接入、澄清、发布闸门（含原因与交付）、整组金额、断言。
    require_review=True 时，必问问题的候选命中还必须全部经人工复核确认。"""
    n = summary["source_count"]
    if require_review and summary.get("required_questions_unreviewed", 0) > 0:
        return False
    return (summary["v2_axes_declared"] and summary["technical_correct"] == n and summary["release_correct"] == n
            and summary["release_reasons_valid"] == n
            and summary["required_questions_asked"] == summary["required_questions_total"]
            and summary["metric_groups_ok"] == summary["metric_groups_total"]
            and summary["claims_wrong"] == 0 and summary["claims_unsupported"] == 0
            and summary["metric_claims_unbound"] == 0 and summary["stale_objects_rejected_all_sources"]
            and summary["join_checks_matching_hand_calc"] == summary["join_checks_total"])
