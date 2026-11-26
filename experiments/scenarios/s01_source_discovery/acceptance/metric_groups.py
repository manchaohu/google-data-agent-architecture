"""候选金额的整组校验：每组候选金额绑定一套声明口径，按该口径整组重算后比对。

只读标准答案里的 metric_definitions（每套口径的完整金额表），不依赖内置数据，外部验收方换数据源时同样适用。

问题代码（issues）：
- NO_DEFINITION_DECLARED      没有声明完整口径，数值无法绑定到任何一套口径
- UNKNOWN_DEFINITION          声明的口径不在标准答案的口径集合里
- DECLARED_DEFINITION_WRONG   整组数值恰好等于另一套口径，但声明的是别的口径（金额对、口径标签错）
- MIXED_DEFINITIONS           每个数值单独看都是某套口径下的合法值，但整组不属于任何一套口径
- VALUE_MISMATCH              存在不属于任何口径的数值
- INCOMPLETE_GROUP            缺少期间内的行
- UNKNOWN_ROWS                出现标准答案里没有的（业务线, 期间）
- DUPLICATE_ROWS              同一（业务线, 期间）出现多次
- OUT_OF_SCOPE_NOT_MARKED_DIAGNOSTIC  比较期间之外的数值（例如 Q4）没有标成 diagnostic
- DIAGNOSTIC_VALUE_WRONG      标成 diagnostic 的数值与声明口径下的重算值不符
- DIAGNOSTIC_ROLE_IN_SCOPE    比较期间内的数值被标成 diagnostic
- CHANGE_MISMATCH             候选里给出的期间变化与其数值不一致
- TRIAL_DIMENSION_NOT_DECLARED  业务线映射未确认时，试算必须声明实际使用的维度字段（例如 sales_doc.segment）
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

Cell = Tuple[str, str]


def _k(b: Any, p: Any) -> str:
    return f"{b}|{p}"


def _close(declared: Any, expected: Any, tol: float) -> bool:
    try:
        d = float(declared)
    except (TypeError, ValueError):
        return False
    if isinstance(expected, int):
        return d == expected
    return abs(d - float(expected)) <= tol


def _eq_opt(declared: Any, expected: Any, tol: float) -> bool:
    if declared is None or expected is None:
        return declared is None and expected is None
    return _close(declared, expected, tol)


def _split(key: str) -> Cell:
    b, p = key.rsplit("|", 1)
    return b, p


def _def_id(d: Dict[str, str]) -> str:
    return "/".join(f"{k}={d[k]}" for k in sorted(d))


def check_candidate(cand: Dict[str, Any], src_truth: Dict[str, Any], tol: float = 1) -> Dict[str, Any]:
    defs: List[Dict[str, Any]] = src_truth.get("metric_definitions", [])
    scope = list(src_truth.get("metric_scope_periods") or [])
    param_keys = sorted(defs[0]["definition"]) if defs else []
    issues: List[Dict[str, Any]] = []

    def add(code: str, **detail):
        issues.append({"code": code, **detail})

    # 1) 声明口径
    declared = cand.get("definition")
    decl = None
    if isinstance(declared, dict) and all(k in declared for k in param_keys) and param_keys:
        decl = next((d for d in defs if all(d["definition"][k] == declared[k] for k in param_keys)), None)
        if decl is None:
            add("UNKNOWN_DEFINITION", declared=declared)
    else:
        add("NO_DEFINITION_DECLARED", declared=declared)

    # 2) 拆分数值：结果 / 诊断，期间内 / 期间外
    results: Dict[str, Any] = {}
    diag: Dict[str, Any] = {}
    seen = set()
    for v in cand.get("values", []) or []:
        key = _k(v.get("business_line"), v.get("period"))
        target = diag if v.get("role") == "diagnostic" else results
        if (id(target), key) in seen:
            add("DUPLICATE_ROWS", cell=key)
        seen.add((id(target), key))
        target[key] = v.get("net_sales_cents")
    in_scope = {k: v for k, v in results.items() if _split(k)[1] in scope}
    out_scope = {k: v for k, v in results.items() if _split(k)[1] not in scope}
    if out_scope:
        add("OUT_OF_SCOPE_NOT_MARKED_DIAGNOSTIC", cells=sorted(out_scope))
    for k in diag:
        if _split(k)[1] in scope:
            add("DIAGNOSTIC_ROLE_IN_SCOPE", cell=k)

    def exp_scope(d):
        return {k: v for k, v in d["table"].items() if _split(k)[1] in scope}

    def full_match(d) -> bool:
        e = exp_scope(d)
        return set(e) == set(in_scope) and all(_close(in_scope[k], e[k], tol) for k in e)

    def cell_defs(key: str, value: Any) -> List[str]:
        return [_def_id(d["definition"]) for d in defs if key in d["table"] and _close(value, d["table"][key], tol)]

    matched = [_def_id(d["definition"]) for d in defs if in_scope and full_match(d)]
    inferred = matched[0] if (decl is None and len(matched) == 1) else None

    # 3) 整组比对
    if decl is not None and not full_match(decl):
        e = exp_scope(decl)
        missing = sorted(set(e) - set(in_scope))
        extra = sorted(set(in_scope) - set(e))
        wrong = sorted(k for k in set(e) & set(in_scope) if not _close(in_scope[k], e[k], tol))
        if missing:
            add("INCOMPLETE_GROUP", missing=missing)
        if extra:
            add("UNKNOWN_ROWS", cells=extra)
        if wrong or extra:
            if not missing and not extra and matched:
                add("DECLARED_DEFINITION_WRONG", declared=_def_id(decl["definition"]), values_match=matched)
            else:
                bad = [k for k in sorted(in_scope) if not cell_defs(k, in_scope[k])]
                if bad:
                    add("VALUE_MISMATCH", cells=bad)
                elif wrong:
                    add("MIXED_DEFINITIONS", cells={k: cell_defs(k, in_scope[k]) for k in wrong},
                        declared=_def_id(decl["definition"]))
    elif decl is None and not matched and in_scope:
        bad = [k for k in sorted(in_scope) if not cell_defs(k, in_scope[k])]
        if bad:
            add("VALUE_MISMATCH", cells=bad)
        else:
            add("MIXED_DEFINITIONS", cells={k: cell_defs(k, in_scope[k]) for k in sorted(in_scope)})

    # 4) 诊断值
    for k, v in diag.items():
        ok = False
        if decl is not None:
            ok = k in decl["table"] and _close(v, decl["table"][k], tol)
        elif matched:
            ok = any(k in d["table"] and _close(v, d["table"][k], tol) for d in defs
                     if _def_id(d["definition"]) in matched)
        else:
            ok = bool(cell_defs(k, v))
        if not ok:
            add("DIAGNOSTIC_VALUE_WRONG", cell=k, value=v)

    # 4b) 试算维度：业务线映射未确认时，按原始分群字段试算，必须在候选里写明维度字段和「客户分群试算」标注
    td = src_truth.get("trial_dimension")
    if td:
        got = str(cand.get("dimension_field") or "").lower()
        if got != td["field"].lower() or td.get("label_contains", "") not in str(cand.get("dimension_label") or ""):
            add("TRIAL_DIMENSION_NOT_DECLARED", expected=td, got={"dimension_field": cand.get("dimension_field"),
                                                                 "dimension_label": cand.get("dimension_label")})

    # 5) 期间变化
    base = decl or next((d for d in defs if _def_id(d["definition"]) == inferred), None)
    if base is not None and len(scope) == 2 and cand.get("changes_q2_to_q3"):
        for ch in cand["changes_q2_to_q3"]:
            b = ch.get("business_line")
            e2, e3 = base["table"].get(_k(b, scope[0])), base["table"].get(_k(b, scope[1]))
            d2, d3, dc = ch.get("q2"), ch.get("q3"), ch.get("change_cents")
            ok = _eq_opt(d2, e2, tol) and _eq_opt(d3, e3, tol)
            if dc is not None:
                ok = ok and _close(dc, (e3 or 0) - (e2 or 0), tol + 1)
            if not ok:
                add("CHANGE_MISMATCH", business_line=b, declared=[d2, d3, dc], expected=[e2, e3])

    return {"candidate_id": cand.get("candidate_id"), "status": cand.get("status"),
            "declared_definition": declared if isinstance(declared, dict) else None,
            "inferred_definition": inferred, "values_match_definitions": matched,
            "in_scope_cells": len(in_scope), "diagnostic_cells": len(diag),
            "ok": not issues, "issues": issues}
