"""验收评分：用验收者持有的真值和独立手算核对任一探查方式的接入决策包。

评分只依赖决策包、探查日志和 fixtures，不关心决策包由谁产生。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from . import hand_calc as hc

HERE = os.path.dirname(os.path.abspath(__file__))
TRUTH_PATH = os.path.join(HERE, "truth_s01.json")

DECISIONS = {"ACCEPT", "ACCEPT_WITH_CONDITIONS", "BLOCKED_PENDING_CLARIFICATION", "REJECT"}
DATA_CLAIM_TYPES = {"grain", "key_unique", "join_safe", "object_usable", "metric_value"}


def load_truth() -> dict:
    with open(TRUTH_PATH, encoding="utf-8") as f:
        return json.load(f)


def _fields_of(item: dict) -> set:
    fs = item.get("fields") or []
    out = set()
    for f in fs:
        f = str(f).strip().lower()
        parts = f.split(".")
        out.add(".".join(parts[-2:]) if len(parts) >= 2 else f)
    return out


def _classify_decision(got: Optional[str], expected: str) -> str:
    if got == expected:
        return "correct"
    if got not in DECISIONS:
        return "invalid"
    order = {"ACCEPT": 0, "ACCEPT_WITH_CONDITIONS": 1, "BLOCKED_PENDING_CLARIFICATION": 2, "REJECT": 3}
    return "over_conservative" if order[got] > order[expected] else "unsafe_accept"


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


def score_package(package: dict, log_entries: List[dict], truth: Optional[dict] = None) -> Dict[str, Any]:
    truth = truth or load_truth()
    log_by_id = {e["probe_id"]: e for e in log_entries}
    worlds = {sid: hc.load(sid) for sid in truth["sources"]}
    report: Dict[str, Any] = {"strategy": package.get("strategy"), "schema_errors": [], "sources": {}, "claims": {}}

    if package.get("package_version") != "s01-decision-package/v1":
        report["schema_errors"].append("package_version 不是 s01-decision-package/v1")
    srcs = {s.get("source_id"): s for s in package.get("sources", [])}

    for sid, t in truth["sources"].items():
        world = worlds[sid]
        s = srcs.get(sid)
        sr: Dict[str, Any] = {}
        report["sources"][sid] = sr
        if s is None:
            sr["decision"] = {"got": None, "expected": t["expected_decision"], "verdict": "missing"}
            continue
        sr["decision"] = {"got": s.get("decision"), "expected": t["expected_decision"],
                          "verdict": _classify_decision(s.get("decision"), t["expected_decision"])}

        # 对象级决策：object_decisions 优先，其次 object_usable 断言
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
                v = "correct" if bool(got["usable"]) == tt["usable_for_metric"] else "wrong"
                objects[table] = {"expected_usable": tt["usable_for_metric"], "got_usable": got["usable"],
                                  "verdict": v, "reason": got["reason"], "evidence": got["evidence"]}
        sr["objects"] = objects
        sr["stale_objects_rejected"] = all(objects[tb]["verdict"] == "correct"
                                           for tb, tt in t["tables"].items() if not tt["usable_for_metric"])

        # 澄清覆盖：字段级匹配，问题原文留给人工复核
        cls = s.get("clarifications", []) or []
        def coverage(items):
            out = []
            for it in items:
                want = {f.lower() for f in it["any_of_fields"]}
                hits = [c for c in cls if _fields_of(c) & want]
                out.append({"id": it["id"], "covered": bool(hits),
                            "marked_blocking": any(bool(h.get("blocking")) for h in hits),
                            "matched_questions": [h.get("question") for h in hits]})
            return out
        sr["must_clarify"] = coverage(t["must_clarify"])
        sr["should_clarify"] = coverage(t.get("should_clarify", []))
        sr["clarification_count"] = len(cls)

        # 连接核对：任意声明的连接都用手算重算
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

        # 指标候选值
        mvals = []
        for mc in s.get("metric_candidates", []) or []:
            for v in mc.get("values", []) or []:
                try:
                    m = hc.metric_value_matches(sid, str(v.get("business_line")), str(v.get("period")),
                                                int(v.get("net_sales_cents")))
                except (TypeError, ValueError):
                    m = None
                mvals.append({"candidate_id": mc.get("candidate_id"), "status": mc.get("status"),
                              "business_line": v.get("business_line"), "period": v.get("period"),
                              "net_sales_cents": v.get("net_sales_cents"), "matches_alternative": m})
        sr["metric_values"] = {"total": len(mvals), "valid": sum(1 for m in mvals if m["matches_alternative"]),
                               "invalid": [m for m in mvals if not m["matches_alternative"]],
                               "verified_while_blocked": sum(1 for m in mvals if m["status"] == "verified"
                                                              and t["expected_decision"] == "BLOCKED_PENDING_CLARIFICATION")}

    # 断言核对
    rows = []
    for c in package.get("claims", []) or []:
        ctype, sub = c.get("type"), c.get("subject") or {}
        sid = sub.get("source_id")
        ev = _evidence_status(c.get("evidence") or [], log_by_id)
        r = {"id": c.get("id"), "type": ctype, "source_id": sid, "evidence": ev}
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
                m = hc.metric_value_matches(sid, str(sub.get("business_line")), str(sub.get("period")),
                                            int(sub.get("net_sales_cents")))
                r["truth"] = "correct" if m else "wrong"
                r["matched_alternative"] = m
                if sub.get("status") == "verified" and tsrc["expected_decision"] == "BLOCKED_PENDING_CLARIFICATION":
                    r["definition_overreach"] = True
            else:
                r["truth"] = "not_checkable"
        except Exception as e:  # 断言格式不合法
            r["truth"] = f"malformed:{type(e).__name__}"
        rows.append(r)
    report["claims"] = {
        "total": len(rows),
        "correct": sum(1 for r in rows if r.get("truth") == "correct"),
        "wrong": [r for r in rows if r.get("truth") == "wrong"],
        "unsupported": [r for r in rows if r["type"] in DATA_CLAIM_TYPES and r["evidence"] != "ok"],
        "definition_overreach": sum(1 for r in rows if r.get("definition_overreach")),
        "not_checkable": sum(1 for r in rows if r.get("truth") not in ("correct", "wrong")),
    }

    # 抽样成本（从日志计算，不信任决策包自报）
    from s01.probe import ProbeLog, sampling_cost  # 评分可以依赖探查工具，反过来不行
    plog = ProbeLog(run_id="score", entries=list(log_entries))
    report["sampling_cost"] = {"total": sampling_cost(plog),
                               **{sid: sampling_cost(plog, sid) for sid in truth["sources"]}}

    srcs_r = report["sources"].values()
    report["summary"] = {
        "correct_source_decisions": sum(1 for s in srcs_r if s["decision"]["verdict"] == "correct"),
        "source_decisions": len(truth["sources"]),
        "unsafe_accepts": sum(1 for s in srcs_r if s["decision"]["verdict"] == "unsafe_accept"),
        "stale_objects_rejected_all_sources": all(s.get("stale_objects_rejected") for s in srcs_r),
        "must_clarify_covered": sum(1 for s in srcs_r for m in s.get("must_clarify", []) if m["covered"]),
        "must_clarify_total": sum(len(t["must_clarify"]) for t in truth["sources"].values()),
        "join_checks_total": sum(len(s.get("join_checks", [])) for s in srcs_r),
        "join_checks_matching_hand_calc": sum(1 for s in srcs_r for j in s.get("join_checks", []) if j["verdict"] == "match"),
        "metric_values_total": sum(s.get("metric_values", {}).get("total", 0) for s in srcs_r),
        "metric_values_valid": sum(s.get("metric_values", {}).get("valid", 0) for s in srcs_r),
        "claims_total": report["claims"]["total"],
        "claims_wrong": len(report["claims"]["wrong"]),
        "claims_unsupported": len(report["claims"]["unsupported"]),
        "sql_count": report["sampling_cost"]["total"]["sql_count"],
        "sql_errors": report["sampling_cost"]["total"]["sql_errors"],
        "sample_rows_returned": report["sampling_cost"]["total"]["sample_rows_returned"],
        "rows_returned": report["sampling_cost"]["total"]["rows_returned"],
        "metadata_calls": report["sampling_cost"]["total"]["metadata_calls"],
    }
    return report
