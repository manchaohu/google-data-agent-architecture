"""提交前核验编排：读请求 → 跑三类检查 → 汇总判定。

请求结构（见 ../SCHEMA.md）概要：
  {
    "caliber": {"cutoff_date": "YYYY-MM-DD", "cutoff_inclusive": true, ...},
    "clarifications": [{"id","release_effect"(BLOCK|DEFER|TRIAL_ONLY|NONE),"confirmed"?}],
    "candidates": [{"candidate_id","status","sql","probe_ids",
                    "values":[{"business_line","period","net_sales_cents","role"}],
                    "cutoff_probe": {...受控回放输入...}}],
    "release": {"decision","output_mode","gating_clarification_ids":[...]}
  }
汇总判定：任一检查 FAIL → 整体 rejected；无 FAIL 但有 INSUFFICIENT → needs_verification；
全部 PASS → accepted。
"""

from __future__ import annotations

from typing import Any, Dict, List

from . import PREFLIGHT_VERSION
from . import checks
from .checks import FAIL, INSUFFICIENT, PASS


def run_preflight(request: Dict[str, Any]) -> Dict[str, Any]:
    caliber = request.get("caliber", {})
    candidates = request.get("candidates", [])
    results: List[Dict[str, Any]] = []

    # 1) 逐候选：金额证据绑定 + 截止日检查
    per_candidate: Dict[str, List[Dict[str, Any]]] = {}
    for c in candidates:
        rs: List[Dict[str, Any]] = []
        rs.append(checks.check_amount_binding(c, caliber))
        rs.extend(checks.check_cutoff_for_candidate(c, caliber))
        per_candidate[c.get("candidate_id")] = rs
        results.extend(rs)

    # 2) 条件试算交付检查
    delivery = checks.check_trial_delivery(request, per_candidate)
    results.append(delivery)

    # 3) 发布决策检查
    release = checks.check_release_decision(request, per_candidate, delivery)
    results.append(release)

    statuses = [r["status"] for r in results]
    if FAIL in statuses:
        overall = "rejected"
    elif INSUFFICIENT in statuses:
        overall = "needs_verification"
    else:
        overall = "accepted"

    return {
        "preflight_version": PREFLIGHT_VERSION,
        "overall": overall,
        "counts": {s: statuses.count(s) for s in (PASS, FAIL, INSUFFICIENT)},
        "caliber": caliber,
        "release": request.get("release", {}),
        "checks": results,
    }


def format_report(outcome: Dict[str, Any]) -> str:
    L = [f"提交前核验结果：{outcome['overall']}  （{outcome['preflight_version']}）",
         f"计数：PASS={outcome['counts'][PASS]} FAIL={outcome['counts'][FAIL]} INSUFFICIENT={outcome['counts'][INSUFFICIENT]}",
         ""]
    for r in outcome["checks"]:
        tag = {"PASS": "通过", "FAIL": "失败", "INSUFFICIENT": "证据不足(待核验)"}[r["status"]]
        cid = f" 候选={r['candidate_id']}" if r.get("candidate_id") else ""
        pr = f" 探查={','.join(r['probe_ids'])}" if r.get("probe_ids") else ""
        L.append(f"[{tag}] {r['check']}{cid}{pr}")
        L.append(f"      {r['reason']}")
    return "\n".join(L)
