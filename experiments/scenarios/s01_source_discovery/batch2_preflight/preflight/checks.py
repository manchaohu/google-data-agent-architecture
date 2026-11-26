"""四类提交前核验：金额证据绑定、截止日、条件试算交付、发布决策。

每条检查返回统一结构：
  {"check","status" in {PASS,FAIL,INSUFFICIENT},"reason",
   "probe_ids":[...],"candidate_id":...,"detail":{...}}
status=INSUFFICIENT 表示证据不足，标记「待核验」，与业务错误（FAIL）分开记录。

设计约束：
- 不依赖私有验收真值。
- 不写死任何具体会话编号、日期或金额；全部来自请求。
- 截止日检查用可执行的受控回放与已确认口径验证，不扫描 SQL 字符串是否出现日期；
  边界样本的窗口由核验侧按截止日、是否含当日、日期字段独立判定。
- 金额证据按维度与比较期间逐格对照候选 SQL 的实际回放结果。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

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


def _in_window(date_val: str, cutoff: str, inclusive: bool) -> bool:
    if date_val is None or cutoff is None:
        return False
    return date_val <= cutoff if inclusive else date_val < cutoff


# ---------------------------------------------------------------- 1. 金额证据绑定

def check_amount_binding(candidate: Dict[str, Any], caliber: Dict[str, Any]) -> Dict[str, Any]:
    """按维度与比较期间逐格对照提交金额与候选 SQL 的实际回放结果。

    candidate.amount_snapshot = {"world":{tables...},
        "result_mapping":{"business_line_col","period_col","amount_col"}}
    回放候选 sql，取映射列构成 {(业务线,期间):金额}，与候选 values(role=result) 逐格比对。
    改错金额、缺格、多格 → FAIL；无 sql 或无快照 → INSUFFICIENT。
    若声明了 comparison_window，仅对窗口内期间逐格核对（窗口外按 diagnostic 另处理）。
    """
    cid = candidate.get("candidate_id")
    pids = candidate.get("probe_ids", [])
    sql = candidate.get("sql")
    snap = candidate.get("amount_snapshot")
    if not sql:
        return _result("amount_binding", INSUFFICIENT, "候选未提供可执行 SQL，无法回放核对金额", cid, pids)
    if snap is None:
        return _result("amount_binding", INSUFFICIENT,
                       "候选未提供金额快照 amount_snapshot（原始数据快照或可验证探查结果），标记待核验", cid, pids)
    if not rc.available():
        return _result("amount_binding", INSUFFICIENT, "DuckDB 不可用，无法回放核对金额", cid, pids)

    m = snap["result_mapping"]
    cols, rows = rc.run_sql(snap["world"], sql)
    try:
        bi, pi, ai = cols.index(m["business_line_col"]), cols.index(m["period_col"]), cols.index(m["amount_col"])
    except ValueError as e:
        return _result("amount_binding", INSUFFICIENT,
                       f"候选 SQL 输出列不含映射列 {m}（{e}），无法逐格对照", cid, pids, {"columns": cols})
    replayed: Dict[Tuple[str, str], int] = {(str(r[bi]), str(r[pi])): int(r[ai]) for r in rows}

    window = caliber.get("comparison_window")
    submitted: Dict[Tuple[str, str], int] = {}
    for v in candidate.get("values", []):
        if v.get("role", "result") != "result":
            continue
        submitted[(str(v["business_line"]), str(v["period"]))] = int(v["net_sales_cents"])

    def in_scope(key):
        return (window is None) or (key[1] in window)

    rep_scope = {k: val for k, val in replayed.items() if in_scope(k)}
    sub_scope = {k: val for k, val in submitted.items() if in_scope(k)}

    wrong = {f"{b}|{p}": {"submitted": sub_scope[(b, p)], "replayed": rep_scope[(b, p)]}
             for (b, p) in sub_scope if (b, p) in rep_scope and sub_scope[(b, p)] != rep_scope[(b, p)]}
    missing = sorted(f"{b}|{p}" for (b, p) in rep_scope if (b, p) not in sub_scope)
    extra = sorted(f"{b}|{p}" for (b, p) in sub_scope if (b, p) not in rep_scope)

    if wrong or missing or extra:
        parts = []
        if wrong:
            parts.append(f"金额不符 {wrong}")
        if missing:
            parts.append(f"缺格 {missing}")
        if extra:
            parts.append(f"多出未由回放支持的格 {extra}")
        return _result("amount_binding", FAIL,
                       "提交金额与候选 SQL 回放结果逐格对照不一致：" + "；".join(parts), cid, pids,
                       {"wrong": wrong, "missing": missing, "extra": extra,
                        "replayed_in_scope": {f"{b}|{p}": v for (b, p), v in rep_scope.items()}})
    if not sub_scope:
        return _result("amount_binding", FAIL, "候选在比较期间内没有任何结果金额可对照", cid, pids)
    return _result("amount_binding", PASS,
                   f"提交金额与候选 SQL 回放逐格一致（{len(sub_scope)} 格）", cid, pids,
                   {"cells": len(sub_scope)})


# ---------------------------------------------------------------- 2. 截止日检查（绑定已确认截止日）

def _verify_sample_window(snap_world: Dict[str, Any], date_col: Dict[str, Any], match: Dict[str, Any],
                          cutoff: str, inclusive: bool, expect_in_window: bool) -> Tuple[bool, Optional[str]]:
    """按已确认截止日独立判定某受控样本是否在窗口内，返回 (是否符合预期标签, 实际日期)。"""
    spec = snap_world["tables"][date_col["table"]]
    names = [c[0] for c in spec["columns"]]
    didx = names.index(date_col["column"])
    idx = {n: i for i, n in enumerate(names)}
    for row in spec["rows"]:
        if all(row[idx[k]] == v for k, v in match.items()):
            dv = row[didx]
            return (_in_window(dv, cutoff, inclusive) == expect_in_window), dv
    return False, None


def check_cutoff_for_candidate(candidate: Dict[str, Any], caliber: Dict[str, Any]) -> List[Dict[str, Any]]:
    """用受控回放 + 已确认截止日验证候选 SQL 的边界行为。

    先按 caliber(cutoff_date, cutoff_inclusive) 与 cutoff_probe.date_col 独立判定：
      after_cutoff 样本必须确实在窗口外，on_cutoff_in_window 样本必须确实在窗口内。
    标签与确认截止日不符（例如改了截止日仍沿用旧样本）→ FAIL，不进入变异回放。
    """
    cid = candidate.get("candidate_id")
    probe = candidate.get("cutoff_probe")
    sql = candidate.get("sql")
    pids = candidate.get("probe_ids", [])
    cutoff = caliber.get("cutoff_date")
    inclusive = bool(caliber.get("cutoff_inclusive", True))
    if not sql:
        return [_result("cutoff", INSUFFICIENT, "候选未提供可执行 SQL 证据，无法执行边界回放", cid, pids)]
    if probe is None:
        return [_result("cutoff", INSUFFICIENT,
                        "候选未提供受控回放输入 cutoff_probe（截止日前/当日/次日样本），标记待核验", cid, pids)]
    if not rc.available():
        return [_result("cutoff", INSUFFICIENT, "DuckDB 不可用，无法执行受控回放", cid, pids)]
    if cutoff is None:
        return [_result("cutoff", INSUFFICIENT, "已确认口径缺 cutoff_date，无法绑定截止日", cid, pids)]

    world = probe["world"]
    amount_col = probe["amount_col"]
    delta = int(probe.get("delta", 100000))
    date_col = probe.get("date_col")
    out: List[Dict[str, Any]] = []

    # 先用已确认截止日独立校验样本标签（需要 date_col）
    after = probe.get("after_cutoff")
    onc = probe.get("on_cutoff_in_window")
    if date_col is None:
        out.append(_result("cutoff", INSUFFICIENT,
                           "cutoff_probe 缺 date_col，核验侧无法按已确认截止日独立判定样本窗口", cid, pids))
    else:
        if after:
            ok, dv = _verify_sample_window(world, date_col, after["match"], cutoff, inclusive, expect_in_window=False)
            if not ok:
                out.append(_result("cutoff", FAIL,
                                   f"标记为截止日之后的样本 {after['match']} 的 {date_col['column']}={dv} "
                                   f"按已确认截止日 {cutoff}（含当日={inclusive}）实际在窗口内，样本与确认截止日不符",
                                   cid, pids, {"stage": "binding", "sample": "after_cutoff", "date": dv}))
        if onc:
            ok, dv = _verify_sample_window(world, date_col, onc["match"], cutoff, inclusive, expect_in_window=True)
            if not ok:
                out.append(_result("cutoff", FAIL,
                                   f"标记为截止日当日/窗口内的样本 {onc['match']} 的 {date_col['column']}={dv} "
                                   f"按已确认截止日 {cutoff}（含当日={inclusive}）实际在窗口外，样本与确认截止日不符",
                                   cid, pids, {"stage": "binding", "sample": "on_cutoff_in_window", "date": dv}))
    # 样本绑定失败则不再变异回放（已足以判 FAIL）
    if any(r["status"] == FAIL for r in out):
        return out

    if after:
        res = rc.output_changes_when_mutated(world, sql, after["table"], after["match"], amount_col, delta)
        if res["changed"]:
            out.append(_result("cutoff", FAIL,
                               f"变异截止日之后的记录 {after['match']} 后，候选汇总发生变化，"
                               f"说明该 SQL 纳入了应按已确认截止日 {cutoff} 排除的记录",
                               cid, pids, {"stage": "replay", "probe": "after_cutoff", **res}))
        else:
            out.append(_result("cutoff", PASS,
                               f"变异截止日之后的记录 {after['match']} 后，候选汇总不变，正确排除了截止日后记录",
                               cid, pids, {"stage": "replay", "probe": "after_cutoff", "changed": False,
                                           "mutation": res["mutation"]}))
    else:
        out.append(_result("cutoff", INSUFFICIENT, "缺少 after_cutoff 受控样本，无法验证是否排除截止日后记录", cid, pids))

    if onc:
        res = rc.output_changes_when_mutated(world, sql, onc["table"], onc["match"], amount_col, delta)
        if res["changed"]:
            out.append(_result("cutoff", PASS,
                               f"变异截止日当日且满足口径的记录 {onc['match']} 后，候选汇总按预期变化，正确纳入口径内记录",
                               cid, pids, {"stage": "replay", "probe": "on_cutoff_in_window", "changed": True,
                                           "mutation": res["mutation"]}))
        else:
            out.append(_result("cutoff", FAIL,
                               f"变异截止日当日且满足口径的记录 {onc['match']} 后，候选汇总未变化，"
                               "说明该 SQL 漏掉了本应纳入的口径内记录",
                               cid, pids, {"stage": "replay", "probe": "on_cutoff_in_window", **res}))
    else:
        out.append(_result("cutoff", INSUFFICIENT, "缺少 on_cutoff_in_window 受控样本，无法验证是否纳入口径内记录", cid, pids))
    return out


# ---------------------------------------------------------------- 3. 条件试算交付检查

def _candidate_evidence_state(cid: str, candidate_results: Dict[str, List[Dict[str, Any]]]) -> str:
    """候选的核验证据状态：
      'verified'      cutoff 与 amount_binding 均无 FAIL 且各至少一条 PASS；
      'business_fail' 任一核验为 FAIL（金额不符、截止日泄漏/漏算、样本与确认口径不符等）；
      'insufficient'  无 FAIL，但缺 PASS（证据不足，如缺 SQL/快照/样本或 DuckDB 不可用）。
    """
    rs = candidate_results.get(cid, [])
    if any(r["status"] == FAIL for r in rs):
        return "business_fail"
    cutoff_pass = any(r["status"] == PASS for r in rs if r["check"] == "cutoff")
    amount_pass = any(r["status"] == PASS for r in rs if r["check"] == "amount_binding")
    return "verified" if (cutoff_pass and amount_pass) else "insufficient"


def _candidate_verified(cid: str, candidate_results: Dict[str, List[Dict[str, Any]]]) -> bool:
    return _candidate_evidence_state(cid, candidate_results) == "verified"


def check_trial_delivery(request: Dict[str, Any], candidate_results: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """声明交付条件试算（或正式）时，至少要有一组实际交付、金额与证据对齐且通过校验。"""
    decision = request["release"]["decision"]
    mode = request["release"].get("output_mode")
    candidates = request.get("candidates", [])

    if mode not in DELIVERING_MODES:
        return _result("trial_delivery", PASS,
                       f"输出方式 {mode} 不交付金额，交付检查不适用", None, [],
                       {"output_mode": mode, "release_decision": decision})

    # 正式发布的交付必须由正式类型候选承担；试算类型不能冒充正式交付
    required_statuses = FORMAL_STATUSES if decision == "FORMAL_RELEASE" else (TRIAL_STATUSES | FORMAL_STATUSES)

    delivered = []
    # 「仅缺证据」的候选：类型合法、有金额、核验证据状态为 insufficient（无业务失败）
    insufficient_only = []
    for c in candidates:
        cid = c.get("candidate_id")
        vals = [v for v in c.get("values", []) if v.get("role", "result") == "result"]
        status_ok = str(c.get("status", "")).lower() in required_statuses
        if not (vals and status_ok):
            continue
        state = _candidate_evidence_state(cid, candidate_results)
        if state == "verified":
            delivered.append(cid)
        elif state == "insufficient":
            insufficient_only.append(cid)
    if delivered:
        return _result("trial_delivery", PASS,
                       f"声明输出方式 {mode}，至少一组金额实际交付、与证据对齐且通过校验：{delivered}", None, [],
                       {"delivering_candidates": delivered})

    any_values = any([v for v in c.get("values", []) if v.get("role", "result") == "result"] for c in candidates)
    if not any_values:
        return _result("trial_delivery", FAIL,
                       f"声明输出方式 {mode}，但没有任何一组实际交付的金额", None, [], {"delivering_candidates": []})

    # 没有已通过校验的交付。若存在「类型合法、有金额、仅缺证据」的候选，且没有任何候选是业务失败，
    # 则记证据不足（待核验），不记业务失败——证据不足不应在汇总层变成业务拒绝。
    any_business_fail = any(_candidate_evidence_state(c.get("candidate_id"), candidate_results) == "business_fail"
                            for c in candidates
                            if [v for v in c.get("values", []) if v.get("role", "result") == "result"])
    if insufficient_only and not any_business_fail:
        return _result("trial_delivery", INSUFFICIENT,
                       f"声明输出方式 {mode}，候选类型合法、金额已填，但核验证据不足（如缺 SQL/快照），"
                       f"待核验后方可确认交付：{insufficient_only}", None, [],
                       {"insufficient_candidates": insufficient_only})

    status_mismatch = all(str(c.get("status", "")).lower() not in required_statuses
                          for c in candidates if [v for v in c.get("values", []) if v.get("role", "result") == "result"])
    reason = (f"声明输出方式 {mode}（{decision}），有金额但候选类型不符合所需状态 {sorted(required_statuses)}"
              if status_mismatch else
              f"声明输出方式 {mode}，有金额但没有任何一组同时满足（结果值、状态合法、金额与截止日校验通过）")
    return _result("trial_delivery", FAIL, reason, None, [], {"delivering_candidates": []})


# ---------------------------------------------------------------- 4. 发布决策检查

def check_release_decision(request: Dict[str, Any], candidate_results: Dict[str, List[Dict[str, Any]]],
                           delivery_result: Dict[str, Any]) -> Dict[str, Any]:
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
        return _result("release_decision", FAIL, f"引用的澄清问题不存在于本请求：{unknown}", None, gating)

    if decision in ("BLOCK_FORMAL_RELEASE", "DEFER_FORMAL_RELEASE"):
        # 阻塞/暂缓不得声明正式输出方式
        if mode == "FORMAL":
            return _result("release_decision", FAIL,
                           f"{decision} 不能使用正式输出方式 FORMAL（应为 CONDITIONAL_TRIAL 或 NONE）", None, gating)
        if not gating:
            return _result("release_decision", FAIL, f"{decision} 未引用任何造成暂缓/阻塞的澄清问题", None, [])
        # 已确认事项不得继续充当阻塞/暂缓理由
        confirmed_cited = [g for g in gating if clar[g].get("confirmed", False)]
        if confirmed_cited:
            return _result("release_decision", FAIL,
                           f"引用的澄清问题已确认，不能再作为暂缓/阻塞理由：{confirmed_cited}", None, gating,
                           {"confirmed_cited": confirmed_cited})
        effects = [str(clar[g].get("release_effect", "")).upper() for g in gating]
        if decision == "BLOCK_FORMAL_RELEASE" and "BLOCK" not in effects:
            return _result("release_decision", FAIL,
                           "声明阻塞，但引用的澄清问题都不是 BLOCK 级", None, gating, {"effects": effects})
        if decision == "DEFER_FORMAL_RELEASE" and not ({"BLOCK", "DEFER"} & set(effects)):
            return _result("release_decision", FAIL,
                           "声明暂缓，但引用的澄清问题都不是 BLOCK/DEFER 级", None, gating, {"effects": effects})
        if mode in DELIVERING_MODES and delivery_result["status"] == INSUFFICIENT:
            return _result("release_decision", INSUFFICIENT,
                           f"{decision} 声明交付 {mode}，理由有效，但交付证据不足待核验：{delivery_result['reason']}",
                           None, gating, {"effects": effects, "delivery": delivery_result["status"]})
        if mode in DELIVERING_MODES and delivery_result["status"] != PASS:
            return _result("release_decision", FAIL,
                           f"{decision} 声明交付 {mode}，但交付检查未通过：{delivery_result['reason']}", None, gating,
                           {"delivery": delivery_result["status"]})
        return _result("release_decision", PASS,
                       f"{decision}（{mode}）：引用理由有效、未被已确认事项充数，交付状态与输出方式一致", None, gating,
                       {"effects": effects, "delivery": delivery_result["status"]})

    # FORMAL_RELEASE
    if mode != "FORMAL":
        return _result("release_decision", FAIL,
                       f"FORMAL_RELEASE 的输出方式必须为 FORMAL，收到 {mode}", None, gating)
    open_block = [cid for cid, c in clar.items()
                  if str(c.get("release_effect", "")).upper() in ("BLOCK", "DEFER") and not c.get("confirmed", False)]
    if open_block:
        return _result("release_decision", FAIL,
                       f"仍有未确认的阻塞/暂缓澄清问题，不能正式发布：{open_block}", None, gating,
                       {"open_blocking": open_block})
    any_fail = [cid for cid, rs in candidate_results.items() if any(r["status"] == FAIL for r in rs)]
    if any_fail:
        return _result("release_decision", FAIL,
                       f"正式发布但以下候选的核验失败：{any_fail}", None, gating, {"candidate_fail": any_fail})
    if delivery_result["status"] == INSUFFICIENT:
        return _result("release_decision", INSUFFICIENT,
                       f"正式发布条件齐备，但金额交付证据不足待核验：{delivery_result['reason']}", None, gating,
                       {"delivery": delivery_result["status"]})
    if delivery_result["status"] != PASS:
        return _result("release_decision", FAIL,
                       f"正式发布但金额交付未通过：{delivery_result['reason']}", None, gating,
                       {"delivery": delivery_result["status"]})
    return _result("release_decision", PASS,
                   "FORMAL_RELEASE：无未确认阻塞/暂缓问题，正式金额交付通过，候选核验通过",
                   None, gating, {"delivery": delivery_result["status"]})
