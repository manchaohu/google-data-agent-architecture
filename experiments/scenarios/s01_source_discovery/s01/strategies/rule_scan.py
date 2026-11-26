"""基线：规则式 Schema 扫描。

模拟常见元数据扫描器的做法，规则全部写在这里，便于审查是否公平：
R1 主键：名称以 _id/_no 结尾、或名为 id/code/state 的列中，去重率最高且 ≥ 0.7 的单列视为主键（只看列统计，不做唯一性校验）。
R2 外键：子表中与父表主键同名的列视为外键；码表（名称含 code/map 且行数 ≤ 50）按第一个码列连接，子表中以 _cd/_state 结尾或名为 status/state 的列指向它。
R3 指标：优先使用名称含 sales 且带业务线列（bu/segment/line）与期间列（period/month/quarter）的汇总表；
    找不到时，用 R1/R2 推断的连接对金额列求和（amount/amt 为正，discount 为负，表名含 refund/credit/memo 的金额为退款并扣减）。
R4 决策：未发现缺失对象即 ACCEPT，扫描器不产生澄清问题。
扫描器的结构推断只有元数据依据，因此决策包中的结构断言只引用 describe 探查。
"""

from __future__ import annotations

import re
from typing import Dict, List

from ..package import PackageBuilder
from ..probe import ProbeSession

ID_RE = re.compile(r"(_id|_no)$|^(id|code|state)$")
CODE_COL_RE = re.compile(r"(_cd|_state)$|^(status|state|doc_state)$")
AMOUNT_RE = re.compile(r"amount|amt")
BL_RE = re.compile(r"^(bu|bu_code|segment|business_line|line)$")
PERIOD_RE = re.compile(r"period|month|quarter")


def _qi(name: str) -> str:
    return f'"{name}"'


def _to_quarter(p: str) -> str:
    if re.match(r"^\d{4}Q[1-4]$", p):
        return p
    if re.match(r"^\d{4}-\d{2}$", p):
        return f"{p[:4]}Q{(int(p[5:7]) - 1) // 3 + 1}"
    return p


def scan_source(sess: ProbeSession, pb: PackageBuilder) -> None:
    sid = sess.source_id
    rep = pb.source(sid)
    tables = sess.list_tables()
    meta: Dict[str, dict] = {}
    for t in tables:
        cols = sess.describe(t)
        desc_pid = sess.log.entries[-1]["probe_id"]
        names = [c["name"] for c in cols]
        idc = [c for c in names if ID_RE.search(c)]
        sel = ", ".join(["COUNT(*)"] + [f"COUNT(DISTINCT {_qi(c)})" for c in idc])
        r = sess.query(f"SELECT {sel} FROM {_qi(t)}", purpose=f"R1 列统计 {t}")
        n = r.one()[0]
        ratios = {c: (r.one()[i + 1] / n if n else 0) for i, c in enumerate(idc)}
        pk = max(ratios, key=ratios.get) if ratios and max(ratios.values()) >= 0.7 else None
        meta[t] = {"cols": names, "rows": n, "pk": pk, "desc_pid": desc_pid, "stats_pid": r.probe_id, "ratios": ratios}
        rep["key_profiles"] += [{"table": t, "columns": [c], "row_count": n,
                                 "distinct_count": r.one()[i + 1],
                                 "duplicate_rate": round(1 - r.one()[i + 1] / n, 4) if n else None,
                                 "null_count": None, "evidence": [r.probe_id]} for i, c in enumerate(idc)]

    code_tables = [t for t in tables if re.search(r"code|map", t) and meta[t]["rows"] <= 50]
    summary = [t for t in tables if "sales" in t and any(BL_RE.search(c) for c in meta[t]["cols"])
               and any(PERIOD_RE.search(c) for c in meta[t]["cols"])]
    for t in tables:
        m = meta[t]
        role = "code_table" if t in code_tables else ("summary" if t in summary else "fact")
        rep["entities"].append({"table": t, "role": role, "grain": [m["pk"]] if m["pk"] else [],
                                "evidence": [m["desc_pid"]]})
        if m["pk"]:
            pb.claim("grain", {"source_id": sid, "table": t, "columns": [m["pk"]]},
                     f"R1：{m['pk']} 去重率 {m['ratios'][m['pk']]:.2f}，按命名规则视为主键", [m["desc_pid"]])
            pb.claim("key_unique", {"source_id": sid, "table": t, "columns": [m["pk"]], "unique": True},
                     "R1 推断的主键", [m["desc_pid"]])

    # R2 外键
    joins: List[dict] = []
    for child in tables:
        for parent in tables:
            if child == parent or parent in code_tables or parent in summary:
                continue
            pk = meta[parent]["pk"]
            if pk and pk in meta[child]["cols"] and meta[child]["pk"] != pk:
                joins.append({"left": child, "right": parent, "on": [[pk, pk]]})
        for ct in code_tables:
            code_col = next((c for c in meta[ct]["cols"] if re.search(r"code|state", c) and c != "code_type"), None)
            for c in meta[child]["cols"]:
                if child != ct and CODE_COL_RE.search(c) and code_col:
                    joins.append({"left": child, "right": ct, "on": [[c, code_col]]})
    for j in joins:
        amount_col = next((c for c in meta[j["left"]]["cols"] if AMOUNT_RE.search(c)), None)
        msel = f", SUM(l.{_qi(amount_col)})" if amount_col else ""
        cond = " AND ".join(f"l.{_qi(a)} = r.{_qi(b)}" for a, b in j["on"])
        r = sess.query(f"SELECT COUNT(*){msel} FROM {_qi(j['left'])} l JOIN {_qi(j['right'])} r ON {cond}",
                       purpose=f"R2 连接行数 {j['left']}→{j['right']}")
        row = r.one()
        rep["join_checks"].append({
            "left": j["left"], "right": j["right"], "on": j["on"], "join_type": "inner",
            "rows_left": meta[j["left"]]["rows"], "rows_after": row[0],
            "measure": f"{j['left']}.{amount_col}" if amount_col else None,
            "measure_before": None, "measure_after": row[1] if amount_col else None,
            "verdict": "SAFE", "evidence": [r.probe_id]})
        pb.claim("join_safe", {"source_id": sid, "left": j["left"], "right": j["right"], "on": j["on"], "safe": True},
                 "R2：外键指向推断主键，按规则视为安全连接", [meta[j["left"]]["desc_pid"]])

    # R3 指标
    if summary:
        t = summary[0]
        cols = meta[t]["cols"]
        bl = next(c for c in cols if BL_RE.search(c))
        per = next(c for c in cols if PERIOD_RE.search(c))
        amt = next(c for c in cols if AMOUNT_RE.search(c) or "sales" in c)
        r = sess.query(f"SELECT {_qi(bl)}, {_qi(per)}, SUM({_qi(amt)}) FROM {_qi(t)} GROUP BY 1, 2 ORDER BY 1, 2",
                       purpose=f"R3 读取汇总表 {t}")
        agg: Dict[tuple, int] = {}
        for b, p, v in r.rows:
            agg[(b, _to_quarter(p))] = agg.get((b, _to_quarter(p)), 0) + v
        values = [{"business_line": b, "period": p, "net_sales_cents": v} for (b, p), v in sorted(agg.items())]
        rep["metric_candidates"].append({"candidate_id": f"{sid}_summary_{t}", "status": "verified",
                                         "assumptions": [f"R3：直接使用汇总表 {t}"], "values": values,
                                         "evidence": [r.probe_id]})
        for v in values:
            pb.claim("metric_value", {"source_id": sid, **v, "status": "verified"}, f"来自 {t}", [r.probe_id])
        rep["object_decisions"].append({"table": t, "usable_for_metric": True, "reason": "R3：名称与列匹配业务需求",
                                        "evidence": [meta[t]["desc_pid"]]})
        pb.claim("object_usable", {"source_id": sid, "table": t, "usable": True}, "R3 选中的汇总表", [meta[t]["desc_pid"]])
    for t in tables:
        if t not in summary:
            rep["object_decisions"].append({"table": t, "usable_for_metric": True, "reason": "扫描未发现问题",
                                            "evidence": [meta[t]["desc_pid"]]})
    rep["technical_onboarding"].update(decision="ACCEPT", reason="R4：所需对象齐全，按命名规则推断出主外键与汇总表。")
    rep["metric_release"].update(decision="FORMAL_RELEASE", output_mode="FORMAL",
                                 reason="R4：扫描器不产生澄清问题，视为可直接出数。")
    rep["verified_conclusions"].append({"statement": f"发现 {len(tables)} 张表，{len(joins)} 条命名推断连接",
                                        "evidence": [meta[tables[0]]["desc_pid"]]})


def run(sessions: Dict[str, ProbeSession]) -> dict:
    pb = PackageBuilder("rule_scan")
    for sid in sorted(sessions):
        scan_source(sessions[sid], pb)
    pb.package["notes"] = "规则式扫描：结构结论只依据命名和列统计，未做唯一性、连接倍增或新鲜度校验。"
    return pb.package
