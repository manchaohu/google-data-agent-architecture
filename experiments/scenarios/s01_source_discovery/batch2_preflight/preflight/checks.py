"""三类提交前核验：截止日、条件试算交付、发布决策。

每条检查返回统一结构：
  {"check","status" in {PASS,FAIL,INSUFFICIENT},"reason",
   "probe_ids":[...],"candidate_id":...,"detail":{...}}
status=INSUFFICIENT 表示证据不足，标记「待核验」，不等于通过或失败。

设计约束：
- 不依赖私有验收真值。
- 不写死任何具体会话编号、日期或金额；全部来自请求。
- 截止日检查用可执行的受控回放验证结果，不扫描 SQL 字符串是否出现日期。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import replaycheck as rc

PASS = "PASS"
FAIL = "FAIL"
INSUFFICIENT = "INSUFFICIENT"

RELEASE_DECISIONS = ("FORMAL_RELEASE", "DEFER_FORMAL_RELEASE", "BLOCK_FORMAL_RELEASE")
TRIAL_STATUSES = {"trial", "alternative", "conditional"}
FORMAL_STATUSES = {"verified", "formal", "final"}
DELIVERING_MODES = {"CONDITIONAL_TRIAL", "FORMAL"}


def _result(check: str, status: str, reason: str, candidate_id: Optional[str] = None,
            probe_ids: Optional[List[str]] = None, detail: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"check": check, "status": status, "reason": reason, "candidate_id": candidate_id,
            "probe_ids": probe_ids or [], "detail": detail or {}}


# ---------------------------------------------------------------- 截止日检查

def check_cutoff_for_candidate(candidate: Dict[str, Any], caliber: Dict[str, Any]) -> List[Dict[str, Any]]:
    """用受控回放验证候选 SQL 是否遵守已确认截止日。

    candidate 需要：
      candidate_id, sql, probe_ids, 以及 cutoff_probe（受控回放输入，见 schema）：
        {"world":{tables...}, "amount_col":...,
         "after_cutoff":{"table","match"}, "on_cutoff_in_window":{"table","match"},
         "delta": 整数}
    caliber 提供 cutoff_date（仅用于说明，不参与字符串匹配判断）。
    无 cutoff_probe 或引擎不可用 → INSUFFICIENT。
    """
    cid = candidate.get("candidate_id")
    probe = candidate.get("cutoff_probe")
    sql = candidate.get("sql")
    pids = candidate.get("probe_ids", [])
    if not sql:
        return [_result("cutoff", INSUFFICIENT, "候选未提供可执行 SQL 证据，无法执行边界回放", cid, pids)]
    if probe is None:
        return [_result("cutoff", INSUFFICIENT,
                        "候选未提供受控回放输入 cutoff_probe（截止日前/当日/次日样本），标记待核验", cid, pids)]
    if not rc.available():
        return [_result("cutoff", INSUFFICIENT, "DuckDB 不可用，无法执行受控回放", cid, pids)]

    world = probe["world"]
    amount_col = probe["amount_col"]
    delta = int(probe.get("delta", 100000))
    out: List[Dict[str, Any]] = []

    after = probe.get("after_cutoff")
    if after:
        res = rc.output_changes_when_mutated(world, sql, after["table"], after["match"], amount_col, delta)
        if res["changed"]:
            out.append(_result("cutoff", FAIL,
                               f"变异截止日之后的记录 {after['match']} 后，候选汇总发生变化，"
                               f"说明该 SQL 纳入了应按已确认截止日 {caliber.get('cutoff_date')} 排除的记录",
                               cid, pids, {"probe": "after_cutoff", **res}))
        else:
            out.append(_result("cutoff", PASS,
                               f"变异截止日之后的记录 {after['match']} 后，候选汇总不变，正确排除了截止日后记录",
                               cid, pids, {"probe": "after_cutoff", "changed": False,
                                           "mutation": res["mutation"]}))
    else:
        out.append(_result("cutoff", INSUFFICIENT, "缺少 after_cutoff 受控样本，无法验证是否排除截止日后记录", cid, pids))

    onc = probe.get("on_cutoff_in_window")
    if onc:
        res = rc.output_changes_when_mutated(world, sql, onc["table"], onc["match"], amount_col, delta)
        if res["changed"]:
            out.append(_result("cutoff", PASS,
                               f"变异截止日当日且满足口径的记录 {onc['match']} 后，候选汇总按预期变化，正确纳入口径内记录",
                               cid, pids, {"probe": "on_cutoff_in_window", "changed": True,
                                           "mutation": res["mutation"]}))
        else:
            out.append(_result("cutoff", FAIL,
                               f"变异截止日当日且满足口径的记录 {onc['match']} 后，候选汇总未变化，"
                               "说明该 SQL 漏掉了本应纳入的口径内记录",
                               cid, pids, {"probe": "on_cutoff_in_window", **res}))
    else:
        out.append(_result("cutoff", INSUFFICIENT, "缺少 on_cutoff_in_window 受控样本，无法验证是否纳入口径内记录", cid, pids))
    return out


# ---------------------------------------------------------------- 条件试算交付检查

def check_trial_delivery(request: Dict[str, Any], candidate_results: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """声明交付条件试算（或正式）时，至少要有一组实际交付且通过校验的金额。"""
    decision = request["release"]["decision"]
    mode = request["release"].get("output_mode")
    candidates = request.get("candidates", [])

    if mode not in DELIVERING_MODES:
        # 明确选择 NONE：不交付金额，交付检查不适用（发布决策检查单独判断原因）
        return _result("trial_delivery", PASS,
                       f"输出方式 {mode} 不交付金额，交付检查不适用", None, [],
                       {"output_mode": mode, "release_decision": decision})

    delivered = []
    for c in candidates:
        cid = c.get("candidate_id")
        vals = [v for v in c.get("values", []) if v.get("role", "result") == "result"]
        status_ok = str(c.get("status", "")).lower() in (TRIAL_STATUSES | FORMAL_STATUSES)
        cutoff_pass = all(r["status"] != FAIL for r in candidate_results.get(cid, []))
        cutoff_has_pass = any(r["status"] == PASS for r in candidate_results.get(cid, []))
        if vals and status_ok and cutoff_pass and cutoff_has_pass:
            delivered.append(cid)
    if delivered:
        return _result("trial_delivery", PASS,
                       f"声明输出方式 {mode}，至少一组金额实际交付且通过截止日校验：{delivered}", None, [],
                       {"delivering_candidates": delivered})
    # 区分「有声明但无金额」与「有金额但未通过」
    any_values = any([v for v in c.get("values", []) if v.get("role", "result") == "result"] for c in candidates)
    if not any_values:
        return _result("trial_delivery", FAIL,
                       f"声明输出方式 {mode}，但没有任何一组实际交付的金额", None, [],
                       {"delivering_candidates": []})
    return _result("trial_delivery", FAIL,
                   f"声明输出方式 {mode}，有金额但没有任何一组同时满足（有结果值、状态合法、通过截止日校验）", None, [],
                   {"delivering_candidates": []})


# ---------------------------------------------------------------- 发布决策检查

def check_release_decision(request: Dict[str, Any], candidate_results: Dict[str, List[Dict[str, Any]]],
                           delivery_result: Dict[str, Any]) -> Dict[str, Any]:
    """校验发布状态、引用理由与金额交付三者一致。

    - BLOCK / DEFER：必须给出引用理由（gating_clarification_ids 指向请求内真实澄清问题）。
    - FORMAL_RELEASE：输出方式须为 FORMAL，交付须成立，且不得仍有阻塞/暂缓类未确认澄清。
    - 交付成立以 trial_delivery 结果为准，避免「用一律阻塞+不给金额」绕过。
    """
    rel = request["release"]
    decision = rel.get("decision")
    mode = rel.get("output_mode")
    gating = rel.get("gating_clarification_ids", []) or []
    clar = {c.get("id"): c for c in request.get("clarifications", [])}

    if decision not in RELEASE_DECISIONS:
        return _result("release_decision", FAIL, f"发布决策取值非法：{decision}", None, [])
    if mode not in ("FORMAL", "CONDITIONAL_TRIAL", "NONE"):
        return _result("release_decision", FAIL, f"输出方式取值非法：{mode}", None, [])

    unknown = [g for g in gating if g not in clar]
    if unknown:
        return _result("release_decision", FAIL,
                       f"引用的澄清问题不存在于本请求：{unknown}", None, gating)

    if decision in ("BLOCK_FORMAL_RELEASE", "DEFER_FORMAL_RELEASE"):
        if not gating:
            return _result("release_decision", FAIL,
                           f"{decision} 未引用任何造成暂缓/阻塞的澄清问题", None, [])
        # BLOCK 要求引用的问题里至少一条标为 BLOCK；DEFER 至少一条 BLOCK 或 DEFER
        effects = [str(clar[g].get("release_effect", "")).upper() for g in gating]
        if decision == "BLOCK_FORMAL_RELEASE" and "BLOCK" not in effects:
            return _result("release_decision", FAIL,
                           "声明阻塞，但引用的澄清问题都不是 BLOCK 级", None, gating, {"effects": effects})
        if decision == "DEFER_FORMAL_RELEASE" and not ({"BLOCK", "DEFER"} & set(effects)):
            return _result("release_decision", FAIL,
                           "声明暂缓，但引用的澄清问题都不是 BLOCK/DEFER 级", None, gating, {"effects": effects})
        # 交付检查：试算模式下必须真正交付金额
        if mode in DELIVERING_MODES and delivery_result["status"] != PASS:
            return _result("release_decision", FAIL,
                           f"{decision} 声明交付 {mode}，但交付检查未通过：{delivery_result['reason']}", None, gating,
                           {"delivery": delivery_result["status"]})
        return _result("release_decision", PASS,
                       f"{decision}（{mode}）：引用理由有效，交付状态与输出方式一致", None, gating,
                       {"effects": effects, "delivery": delivery_result["status"]})

    # FORMAL_RELEASE
    if mode != "FORMAL":
        return _result("release_decision", FAIL,
                       f"FORMAL_RELEASE 的输出方式必须为 FORMAL，收到 {mode}", None, gating)
    open_block = [cid for cid, c in clar.items()
                  if str(c.get("release_effect", "")).upper() in ("BLOCK", "DEFER")
                  and not c.get("confirmed", False)]
    if open_block:
        return _result("release_decision", FAIL,
                       f"仍有未确认的阻塞/暂缓澄清问题，不能正式发布：{open_block}", None, gating,
                       {"open_blocking": open_block})
    if delivery_result["status"] != PASS:
        return _result("release_decision", FAIL,
                       f"正式发布但金额交付未通过：{delivery_result['reason']}", None, gating,
                       {"delivery": delivery_result["status"]})
    # 任何候选的截止日检查不得为 FAIL
    any_fail = [cid for cid, rs in candidate_results.items() if any(r["status"] == FAIL for r in rs)]
    if any_fail:
        return _result("release_decision", FAIL,
                       f"正式发布但以下候选的截止日检查失败：{any_fail}", None, gating, {"cutoff_fail": any_fail})
    return _result("release_decision", PASS,
                   "FORMAL_RELEASE：无未确认阻塞/暂缓问题，金额交付通过，候选截止日检查通过",
                   None, gating, {"delivery": delivery_result["status"]})
