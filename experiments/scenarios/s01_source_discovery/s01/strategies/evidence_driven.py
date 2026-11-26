"""候选机制：按疑点逐步补证据的确定性探查流程。

每个疑点（hypothesis）先由元数据或名称提出，再用最少的 SQL 求证；结论只写有探查证据的部分，
不能由数据判定的口径写成澄清问题，必要时阻塞接入。名称只用来提出疑点和排序，不作为结论依据，
但以下三处属于按名称推断、并在决策包中显式标注：
- 状态标签的有效性词表（paid/settled/released 视为有效，cancelled/rejected/voided 视为无效，其余待澄清）；
- 码表类型与子表的对应在码值覆盖无法区分时，按名称相似度选择；
- 业务线字段按词表（bu/business/biz/line）识别，识别不到即阻塞。

第二轮（决策包 v2）把一个数据源的结论拆成两个决策：
- 技术接入：键、粒度、连接和过期对象能否用数据验证。验证不完整（缺退款对象、预算用完）才阻塞。
- 正式指标发布：由未确认的澄清问题决定。BLOCK 类（业务线映射、贷项税基等）阻塞正式出数；
  DEFER 类（退款归属期间、比较期间、截止日等）暂缓；TRIAL_ONLY 类（折扣、贷项生效状态等）只给条件试算。
业务方已确认的答案通过 confirmations 传入（{主题: 取值}），已确认的问题不再提出，候选口径只保留该答案。
"""

from __future__ import annotations

import itertools
import json
import re
from fractions import Fraction
from typing import Any, Dict, List, Optional, Tuple

from ..package import PackageBuilder
from ..probe import ProbeBudgetExceeded, ProbeSession

NUMERIC_RE = re.compile(r"INT|DOUBLE|DECIMAL|NUMERIC|REAL|FLOAT", re.I)
KEYLIKE_NUMERIC_RE = re.compile(r"(_id|_no|_seq|^seq|^id)$")
AMOUNT_PRIORITY = re.compile(r"amount|amt|cents")
NOT_PRIMARY_AMOUNT = re.compile(r"price|unit|tax|discount|disc")
QTY_RE = re.compile(r"^(qty|quantity)$")
PRICE_RE = re.compile(r"price")
DISCOUNT_RE = re.compile(r"discount|disc")
TAX_RE = re.compile(r"tax")
BUSINESS_LINE_RE = re.compile(r"(^|_)(bu|business|biz|line_of_business|lob)(_|$)")
DERIVED_NAME_RE = re.compile(r"hist|legacy|rpt|report|summary|agg|_v$")
EFFECTIVE_LABELS = {"paid", "settled", "released", "completed", "active", "posted", "approved"}
EXCLUDED_LABELS = {"cancelled", "canceled", "rejected", "voided", "void", "reversed", "deleted"}
LOW_CARD = 5


def q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def lit(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def quarter_expr(col: str) -> str:
    """'YYYY-MM-DD' → 'YYYYQn'。DuckDB 的 / 是浮点除法，这里用 CASE 保证两种引擎结果一致。"""
    m = f"CAST(substr({col},6,2) AS INTEGER)"
    return (f"(substr({col},1,4) || 'Q' || CASE WHEN {m} <= 3 THEN '1' WHEN {m} <= 6 THEN '2' "
            f"WHEN {m} <= 9 THEN '3' ELSE '4' END)")


def quarters_between(mn: str, mx: str) -> List[str]:
    """两个 'YYYY-MM-DD' 日期之间出现的全部自然季度，按时间排序。"""
    y, m = int(mn[:4]), int(mn[5:7])
    last = (int(mx[:4]), (int(mx[5:7]) - 1) // 3 + 1)
    out, cur = [], (y, (m - 1) // 3 + 1)
    while cur <= last:
        out.append(f"{cur[0]}Q{cur[1]}")
        cur = (cur[0] + (cur[1] // 4), cur[1] % 4 + 1)
    return out


def round_half_up(x: Fraction) -> int:
    sign = -1 if x < 0 else 1
    a = abs(x)
    return sign * int(a + Fraction(1, 2))


class Explorer:
    def __init__(self, sess: ProbeSession, pb: PackageBuilder, confirmations: Optional[Dict[str, str]] = None):
        self.conf = dict(confirmations or {})
        self.s = sess
        self.pb = pb
        self.sid = sess.source_id
        self.rep = pb.source(self.sid)
        self.rep["hypotheses"] = []
        self.t: Dict[str, Dict[str, Any]] = {}
        self.blockers: List[str] = []        # 阻塞正式发布的原因（BLOCK 类澄清）
        self.tech_blockers: List[str] = []   # 阻塞技术接入的原因（验证不完整）
        self.effects: Dict[str, str] = {}    # 澄清问题 id -> release_effect
        self.scope: List[str] = []
        self.conditions: List[str] = []
        self.unresolved: List[str] = []

    # ------------------------------------------------------------ 记录工具
    def hyp(self, hid: str, statement: str, status: str, evidence: List[str], detail: str = "") -> None:
        self.rep["hypotheses"].append({"id": hid, "statement": statement, "status": status,
                                       "evidence": [e for e in evidence if e], "detail": detail})

    def conclude(self, statement: str, evidence: List[str]) -> None:
        self.rep["verified_conclusions"].append({"statement": statement, "evidence": [e for e in evidence if e]})

    def clarify(self, cid: str, fields: List[str], question: str, options: List[str], impact: str,
                effect: str, evidence: List[str], topic: str) -> None:
        """effect：BLOCK 阻塞正式发布 | DEFER 暂缓正式发布 | TRIAL_ONLY 只给条件试算 | NONE。"""
        if topic in self.conf:  # 业务方已确认，不再提问
            return
        self.rep["clarifications"].append({"id": cid, "topic": topic, "fields": fields, "question": question,
                                           "options": options, "impact": impact, "release_effect": effect,
                                           "evidence": [e for e in evidence if e]})
        self.effects[cid] = effect
        if effect == "BLOCK":
            self.blockers.append(f"{cid}：{question}")

    def sql(self, sql: str, purpose: str, hid: Optional[str] = None):
        return self.s.query(sql, purpose=purpose, hypothesis=hid)

    # ------------------------------------------------------------ 阶段 0/1：元数据与表画像
    def stage_profile(self) -> None:
        for name in self.s.list_tables():
            cols = self.s.describe(name)
            desc_pid = self.s.log.entries[-1]["probe_id"]
            parts = ["COUNT(*)"]
            layout = []
            for c in cols:
                cn, numeric = c["name"], bool(NUMERIC_RE.search(c["type"]))
                parts += [f"COUNT(DISTINCT {q(cn)})", f"SUM(CASE WHEN {q(cn)} IS NULL THEN 1 ELSE 0 END)",
                          f"MIN({q(cn)})", f"MAX({q(cn)})"]
                if numeric:
                    parts.append(f"SUM(CASE WHEN {q(cn)} < 0 THEN 1 ELSE 0 END)")
                else:
                    parts.append(f"SUM(CASE WHEN {q(cn)} LIKE '____-__-__%' THEN 1 ELSE 0 END)")
                layout.append((cn, numeric))
            r = self.sql(f"SELECT {', '.join(parts)} FROM {q(name)}", f"表画像 {name}：行数、去重数、空值、取值范围")
            row = list(r.one())
            n = row[0] or 0
            info: Dict[str, Any] = {"rows": n, "desc_pid": desc_pid, "profile_pid": r.probe_id, "cols": {}}
            i = 1
            for cn, numeric in layout:
                d, nulls, mn, mx, extra = row[i:i + 5]
                i += 5
                ctype = "measure" if numeric and not KEYLIKE_NUMERIC_RE.search(cn) else (
                    "date" if (not numeric and n and extra == n) else "key_candidate")
                info["cols"][cn] = {"numeric": numeric, "distinct": d, "nulls": nulls or 0, "min": mn, "max": mx,
                                    "negatives": (extra or 0) if numeric else None, "class": ctype}
            self.t[name] = info

    def cols_of(self, table: str, cls: str) -> List[str]:
        return [c for c, v in self.t[table]["cols"].items() if v["class"] == cls]

    # ------------------------------------------------------------ 阶段 2：对象分类
    def stage_classify(self) -> None:
        for name, info in self.t.items():
            measures, dates = self.cols_of(name, "measure"), self.cols_of(name, "date")
            stamp = [d for d in dates if info["cols"][d]["distinct"] == 1 and info["rows"] > 1]
            if info["rows"] <= 20 and not measures and not dates:
                role = "code_table"
            elif measures and (stamp or DERIVED_NAME_RE.search(name)):
                role = "derived_summary"
            else:
                role = "fact"
            info["role"], info["stamp"] = role, (stamp[0] if stamp else None)
            why = {"code_table": "行数 ≤ 20、无金额列、无日期列",
                   "derived_summary": ("含金额列，且" + (f"列 {stamp[0]} 全表只有一个时间戳" if stamp else "名称像报表/视图")),
                   "fact": "含明细级候选键或日期"}[role]
            self.hyp(f"H-ROLE-{name}", f"{name} 是 {role}", "confirmed" if role != "derived_summary" or stamp else "inferred",
                     [info["profile_pid"]], why)

    # ------------------------------------------------------------ 阶段 3：粒度
    def _distinct_combo(self, table: str, combo: Tuple[str, ...], hid: str) -> Tuple[int, str]:
        cols = ", ".join(q(c) for c in combo)
        r = self.sql(f"SELECT COUNT(*) FROM (SELECT DISTINCT {cols} FROM {q(table)}) x",
                     f"粒度检验 {table}({', '.join(combo)})", hid)
        return r.scalar(), r.probe_id

    def stage_grain(self) -> None:
        for name, info in self.t.items():
            if info["role"] == "code_table":
                continue
            hid = f"H-GRAIN-{name}"
            n = info["rows"]
            if info["role"] == "derived_summary":
                dims = [c for c in self.cols_of(name, "key_candidate")] + \
                       [c for c in self.cols_of(name, "date") if c != info["stamp"]]
                d, pid = self._distinct_combo(name, tuple(dims), hid)
                info["grain"] = dims if d == n else []
                info["grain_pid"] = pid
                self.hyp(hid, f"汇总对象 {name} 的粒度是维度列 {dims}", "confirmed" if d == n else "refuted", [pid],
                         f"行数 {n}，维度组合去重 {d}")
                continue
            cands = [c for c in self.cols_of(name, "key_candidate") if info["cols"][c]["nulls"] == 0]
            found: List[Tuple[Tuple[str, ...], str]] = []
            for size in (1, 2, 3):
                for combo in itertools.combinations(cands, size):
                    prod = 1
                    for c in combo:
                        prod *= info["cols"][c]["distinct"] or 0
                    if prod < n:
                        continue
                    if size == 1:
                        if info["cols"][combo[0]]["distinct"] == n:
                            found.append((combo, info["profile_pid"]))
                        continue
                    d, pid = self._distinct_combo(name, combo, hid)
                    if d == n:
                        found.append((combo, pid))
                if found:
                    break
            if not found:
                info["grain"], info["grain_pid"] = [], None
                self.hyp(hid, f"{name} 存在 ≤ 3 列的唯一键", "undetermined", [info["profile_pid"]])
                self.unresolved.append(hid)
                continue
            found.sort(key=lambda x: -sum(1 for c in x[0] if re.search(r"(_id|_no|_seq|seq)$", c)))
            info["grain"], info["grain_pid"] = list(found[0][0]), found[0][1]
            info["alt_keys"] = [list(f[0]) for f in found[1:]]
            self.hyp(hid, f"{name} 的粒度是 {info['grain']}", "confirmed", [found[0][1]],
                     f"行数 {n} 等于该组合去重数" + (f"；另有唯一组合 {info['alt_keys']}" if info["alt_keys"] else ""))

    # ------------------------------------------------------------ 阶段 4：分区列与跨分区键重复
    def stage_partition(self) -> None:
        facts = [t for t, i in self.t.items() if i["role"] == "fact" and i.get("grain")]
        counts: Dict[str, int] = {}
        for t in facts:
            for c in self.t[t]["grain"]:
                ci = self.t[t]["cols"][c]
                if not ci["numeric"] and (ci["distinct"] or 0) <= LOW_CARD and len(self.t[t]["grain"]) > 1:
                    counts[c] = counts.get(c, 0) + 1
        self.partition = max(counts, key=counts.get) if counts and max(counts.values()) >= 2 else None
        if not self.partition:
            return
        p = self.partition
        for t in facts:
            g = self.t[t]["grain"]
            if p not in g:
                continue
            rest = [c for c in g if c != p]
            hid = f"H-PART-{t}"
            cols = ", ".join(q(c) for c in rest)
            r = self.sql(f"SELECT COUNT(*) FROM (SELECT {cols} FROM {q(t)} GROUP BY {cols} "
                         f"HAVING COUNT(DISTINCT {q(p)}) > 1) x", f"跨 {p} 键重复 {t}({', '.join(rest)})", hid)
            dup_keys = r.scalar()
            d, pid2 = self._distinct_combo(t, tuple(rest), hid)
            n = self.t[t]["rows"]
            self.rep["key_profiles"].append({"table": t, "columns": rest, "row_count": n, "distinct_count": d,
                                             "duplicate_rate": round((n - d) / n, 4) if n else None,
                                             "null_count": 0, "evidence": [pid2]})
            self.rep["key_profiles"].append({"table": t, "columns": g, "row_count": n, "distinct_count": n,
                                             "duplicate_rate": 0.0, "null_count": 0,
                                             "evidence": [self.t[t]["grain_pid"]]})
            unique = d == n
            self.pb.claim("key_unique", {"source_id": self.sid, "table": t, "columns": rest, "unique": unique},
                          f"{t} 去掉 {p} 后 {n} 行只有 {d} 个不同键，{dup_keys} 个键值在多个 {p} 下出现", [r.probe_id, pid2])
            self.hyp(hid, f"{t}.{'+'.join(rest)} 只在 {p} 内唯一", "confirmed" if not unique else "refuted",
                     [r.probe_id, pid2], f"{dup_keys} 个键值跨 {p} 重复")
            if not unique:
                self.conditions.append(f"{t} 的键必须带 {p}：({', '.join(g)})；单用 ({', '.join(rest)}) 有 {n - d} 行重复。")

    # ------------------------------------------------------------ 阶段 5：表间关系与连接倍增
    @staticmethod
    def _map_col(parent_col: str, child_cols: List[str]) -> Optional[str]:
        for c in (parent_col, f"ref_{parent_col}"):
            if c in child_cols:
                return c
        return None

    def primary_measure(self, table: str) -> Optional[str]:
        ms = self.cols_of(table, "measure")
        best = [m for m in ms if AMOUNT_PRIORITY.search(m) and not NOT_PRIMARY_AMOUNT.search(m)]
        return (best or ms or [None])[0]

    def stage_relationships(self) -> None:
        facts = [t for t, i in self.t.items() if i["role"] == "fact" and i.get("grain")]
        self.fks: List[Dict[str, Any]] = []
        for child in facts:
            ccols = list(self.t[child]["cols"])
            for parent in facts:
                if parent == child:
                    continue
                pg = self.t[parent]["grain"]
                mapping = [(self._map_col(g, ccols), g) for g in pg]
                if any(c is None for c, _ in mapping):
                    continue
                if set(c for c, _ in mapping) == set(self.t[child]["grain"]) and len(pg) == len(self.t[child]["grain"]):
                    continue  # 同粒度互指，不是父子关系
                self.fks.append({"child": child, "parent": parent, "on": [[c, g] for c, g in mapping]})
        for fk in self.fks:
            self._verify_fk(fk)
        # 父表选择：子表挂到粒度最大的父表
        self.parent_of: Dict[str, Dict[str, Any]] = {}
        for fk in self.fks:
            cur = self.parent_of.get(fk["child"])
            if cur is None or len(fk["on"]) > len(cur["on"]):
                self.parent_of[fk["child"]] = fk
        roots = [t for t in facts if t not in self.parent_of]
        self.header = roots[0] if len(roots) == 1 else None
        self.line = next((c for c, fk in self.parent_of.items() if fk["parent"] == self.header), None)
        self.refund = next((c for c, fk in self.parent_of.items() if fk["parent"] == self.line), None) if self.line else None
        roles = {self.header: "order_header（无父表）", self.line: "order_line（挂在头表下，含金额）",
                 self.refund: "refund_like（挂在行表下，含金额）"}
        for t, i in self.t.items():
            role = roles.get(t, i["role"])
            self.rep["entities"].append({"table": t, "role": role, "grain": i.get("grain") or [],
                                         "evidence": [i.get("grain_pid") or i["profile_pid"]]})
            if i.get("grain") and i["role"] != "code_table":
                self.pb.claim("grain", {"source_id": self.sid, "table": t, "columns": i["grain"]},
                              f"{t} 行数等于 ({', '.join(i['grain'])}) 去重数", [i["grain_pid"]])
        self.hyp("H-HIERARCHY", f"明细层级 {self.header} → {self.line} → {self.refund}",
                 "confirmed" if self.header and self.line else "undetermined",
                 [fk.get("pid") for fk in self.fks])

    def _join_cond(self, on, la="c", ra="p") -> str:
        return " AND ".join(f"{la}.{q(a)} = {ra}.{q(b)}" for a, b in on)

    def _verify_fk(self, fk: Dict[str, Any]) -> None:
        c, p, on = fk["child"], fk["parent"], fk["on"]
        hid = f"H-JOIN-{c}-{p}"
        cm = self.primary_measure(c)
        cond = self._join_cond(on)
        msel = f", SUM(c.{q(cm)})" if cm else ", NULL"
        mbefore = f"(SELECT SUM({q(cm)}) FROM {q(c)})" if cm else "NULL"
        r = self.sql(
            f"SELECT (SELECT COUNT(*) FROM {q(c)}), {mbefore}, COUNT(*){msel}, "
            f"(SELECT COUNT(*) FROM {q(c)} c WHERE NOT EXISTS (SELECT 1 FROM {q(p)} p WHERE {cond})) "
            f"FROM {q(c)} c JOIN {q(p)} p ON {cond}", f"连接校验 {c}→{p} 全键：行数、金额、孤儿行", hid)
        rows_c, m_before, rows_after, m_after, orphans = r.one()
        fk["pid"] = r.probe_id
        fk["orphans"] = orphans
        self.rep["join_checks"].append({
            "left": c, "right": p, "on": on, "join_type": "inner", "rows_left": rows_c, "rows_after": rows_after,
            "measure": f"{c}.{cm}" if cm else None, "measure_before": m_before, "measure_after": m_after,
            "verdict": "SAFE" if rows_after == rows_c else ("ORPHANS" if rows_after < rows_c else "FANOUT"),
            "evidence": [r.probe_id]})
        self.pb.claim("join_safe", {"source_id": self.sid, "left": c, "right": p, "on": on, "safe": rows_after <= rows_c},
                      f"{c}→{p} 按全键连接 {rows_c} 行 → {rows_after} 行，孤儿 {orphans}", [r.probe_id])
        if orphans:
            self.conditions.append(f"{c} 有 {orphans} 行在 {p} 找不到父记录，接入前确认处理方式。")
        # 反事实：去掉分区列
        part = getattr(self, "partition", None)
        if part and any(b == part for _, b in on):
            on2 = [[a, b] for a, b in on if b != part]
            cond2 = self._join_cond(on2)
            r2 = self.sql(f"SELECT COUNT(*){msel} FROM {q(c)} c JOIN {q(p)} p ON {cond2}",
                          f"反事实：{c}→{p} 不带 {part} 连接", hid)
            ra, ma = r2.one()
            self.rep["join_checks"].append({
                "left": c, "right": p, "on": on2, "join_type": "inner", "rows_left": rows_c, "rows_after": ra,
                "measure": f"{c}.{cm}" if cm else None, "measure_before": m_after, "measure_after": ma,
                "verdict": "FANOUT" if ra > rows_c else "SAFE", "evidence": [r2.probe_id]})
            self.pb.claim("join_safe", {"source_id": self.sid, "left": c, "right": p, "on": on2, "safe": ra <= rows_c},
                          f"不带 {part} 时 {rows_c} 行 → {ra} 行", [r2.probe_id])
            self.hyp(hid + "-PART", f"{c}→{p} 漏掉 {part} 会跨分区重复", "confirmed" if ra > rows_c else "refuted",
                     [r2.probe_id], f"{rows_c} → {ra} 行；金额 {m_after} → {ma}")
        # 1:N 方向：父表金额在连接子表后是否被重复
        child_keys = ", ".join(q(a) for a, _ in on)
        r3 = self.sql(f"SELECT MAX(n), COUNT(*) FROM (SELECT {child_keys}, COUNT(*) AS n FROM {q(c)} GROUP BY {child_keys}) x",
                      f"每个父记录对应的 {c} 行数上限", hid)
        max_n, parents_with_child = r3.one()
        fk["max_children"] = max_n
        pm = self.primary_measure(p)
        if (max_n or 0) > 1 and pm:
            r4 = self.sql(f"SELECT (SELECT COUNT(*) FROM {q(p)}), (SELECT SUM({q(pm)}) FROM {q(p)}), COUNT(*), SUM(p.{q(pm)}) "
                          f"FROM {q(p)} p LEFT JOIN {q(c)} c ON {cond}", f"一对多：{p} LEFT JOIN {c} 不预聚合", hid)
            rp, mp, ra, ma = r4.one()
            self.rep["join_checks"].append({
                "left": p, "right": c, "on": [[b, a] for a, b in on], "join_type": "left", "rows_left": rp,
                "rows_after": ra, "measure": f"{p}.{pm}", "measure_before": mp, "measure_after": ma,
                "verdict": "FANOUT", "evidence": [r4.probe_id]})
            self.pb.claim("join_safe", {"source_id": self.sid, "left": p, "right": c, "on": [[b, a] for a, b in on],
                                        "safe": False},
                          f"{p} 每行最多对应 {max_n} 条 {c}，直接连接 {rp} 行 → {ra} 行，金额 {mp} → {ma}", [r3.probe_id, r4.probe_id])
            self.conditions.append(f"{c} 必须先按 ({', '.join(a for a, _ in on)}) 预聚合再连接 {p}；"
                                   f"直接连接使 {p}.{pm} 从 {mp} 变成 {ma}。")
            self.hyp(hid + "-1N", f"{p}:{c} 为一对多，需要预聚合", "confirmed", [r3.probe_id, r4.probe_id],
                     f"单个父记录最多 {max_n} 条子记录")

    # ------------------------------------------------------------ 阶段 6：码表与同名异义
    def stage_code_tables(self) -> None:
        self.code_refs: Dict[Tuple[str, str], Dict[str, Any]] = {}
        codes = [t for t, i in self.t.items() if i["role"] == "code_table"]
        for ct in codes:
            ci = self.t[ct]
            ccols = list(ci["cols"])
            label = next((c for c in reversed(ccols) if ci["cols"][c]["distinct"] == ci["rows"]), ccols[-1])
            rlab = self.sql(f"SELECT * FROM {q(ct)} ORDER BY {', '.join(str(i + 1) for i in range(len(ccols)))}", f"读取码表 {ct}（{ci['rows']} 行）", f"H-CODE-{ct}")
            ci["rows_data"] = rlab.dicts()
            ci["label_col"], ci["rows_pid"] = label, rlab.probe_id
            for t, i in self.t.items():
                if i["role"] != "fact":
                    continue
                for col, cinfo in i["cols"].items():
                    if cinfo["class"] != "key_candidate" or cinfo["numeric"] or col in (i.get("grain") or []):
                        continue
                    if (cinfo["distinct"] or 0) > LOW_CARD:
                        continue
                    values = sorted({str(x) for x in self._distinct_values(t, col)})
                    for kc in ccols:
                        if kc == label:
                            continue
                        kvals = {str(r[kc]) for r in ci["rows_data"]}
                        if values and set(values) <= kvals:
                            self._typed_code_ref(t, col, ct, kc, values)
                            break

    def _distinct_values(self, t: str, col: str) -> List[Any]:
        key = ("dv", t, col)
        cache = self.__dict__.setdefault("_dv", {})
        if key not in cache:
            r = self.sql(f"SELECT DISTINCT {q(col)} FROM {q(t)} ORDER BY 1", f"{t}.{col} 取值（低基数列）",
                         f"H-CODE-{t}.{col}")
            cache[key] = ([x[0] for x in r.rows], r.probe_id)
        return cache[key][0]

    def _dv_pid(self, t: str, col: str) -> str:
        return self._dv[("dv", t, col)][1]

    def _typed_code_ref(self, t: str, col: str, ct: str, kc: str, values: List[str]) -> None:
        ci = self.t[ct]
        hid = f"H-CODE-{t}.{col}"
        others = [c for c in ci["cols"] if c not in (kc, ci["label_col"])]
        unique_alone = len({str(r[kc]) for r in ci["rows_data"]}) == ci["rows"]
        ref = {"table": t, "col": col, "code_table": ct, "code_col": kc, "disc_col": None, "disc_value": None}
        evidence = [ci["rows_pid"], self._dv_pid(t, col)]
        if not unique_alone and others:
            disc = others[0]
            covering = []
            for dv in sorted({r[disc] for r in ci["rows_data"]}):
                kv = {str(r[kc]) for r in ci["rows_data"] if r[disc] == dv}
                if set(values) <= kv:
                    covering.append(dv)
            if len(covering) == 1:
                chosen, how = covering[0], "码值覆盖唯一"
            else:
                def sim(a: str, b: str) -> int:
                    a, b = a.lower(), b.lower()
                    return max((k for k in range(1, min(len(a), len(b)) + 1) if a[:k] == b[:k]), default=0)
                chosen = max(covering, key=lambda d: max(sim(d, t), sim(d, col)))
                how = f"码值同时被 {covering} 覆盖，按名称相似度选 {chosen}（推断）"
            ref["disc_col"], ref["disc_value"], ref["how"] = disc, chosen, how
            cond_untyped = f"c.{q(col)} = s.{q(kc)}"
            r = self.sql(f"SELECT (SELECT COUNT(*) FROM {q(t)}), COUNT(*), "
                         f"SUM(CASE WHEN s.{q(disc)} = {lit(chosen)} THEN 1 ELSE 0 END) "
                         f"FROM {q(t)} c JOIN {q(ct)} s ON {cond_untyped}", f"码表连接 {t}.{col}→{ct}：只按码值 vs 带类型", hid)
            n, untyped, typed = r.one()
            evidence.append(r.probe_id)
            self.rep["join_checks"].append({"left": t, "right": ct, "on": [[col, kc]], "join_type": "inner",
                                            "rows_left": n, "rows_after": untyped, "measure": None,
                                            "measure_before": None, "measure_after": None,
                                            "verdict": "FANOUT" if untyped > n else "SAFE", "evidence": [r.probe_id]})
            self.rep["join_checks"].append({"left": t, "right": ct, "on": [[col, kc], [lit(chosen), disc]],
                                            "join_type": "inner", "rows_left": n, "rows_after": typed, "measure": None,
                                            "measure_before": None, "measure_after": None,
                                            "verdict": "SAFE" if typed == n else "OTHER", "evidence": [r.probe_id]})
            self.pb.claim("join_safe", {"source_id": self.sid, "left": t, "right": ct, "on": [[col, kc]], "safe": untyped <= n},
                          f"只按 {kc} 连接 {n} 行 → {untyped} 行", [r.probe_id])
            self.pb.claim("key_unique", {"source_id": self.sid, "table": ct, "columns": [kc], "unique": False},
                          f"{ct}.{kc} 在不同 {disc} 下重复", [ci["rows_pid"]])
            self.conditions.append(f"{t}.{col} 连接 {ct} 时必须带 {disc} = '{chosen}'；只按 {kc} 连接行数 {n} → {untyped}。")
            if not ci.get("grain"):
                ci["grain"], ci["grain_pid"] = [disc, kc], ci["rows_pid"]
                self.pb.claim("grain", {"source_id": self.sid, "table": ct, "columns": [disc, kc]},
                              f"{ct} 按 ({disc}, {kc}) 唯一", [ci["rows_pid"]])
            self.hyp(hid, f"{t}.{col} 引用 {ct}.{kc}，需按 {disc} 区分含义", "confirmed", evidence, how)
        else:
            if not ci.get("grain"):
                ci["grain"], ci["grain_pid"] = [kc], ci["rows_pid"]
                self.pb.claim("grain", {"source_id": self.sid, "table": ct, "columns": [kc]}, f"{ct} 按 {kc} 唯一",
                              [ci["rows_pid"]])
            self.hyp(hid, f"{t}.{col} 引用 {ct}.{kc}", "confirmed", evidence, "码值全部被覆盖，码列单独唯一")
        rows = [r for r in ci["rows_data"] if ref["disc_col"] is None or r[ref["disc_col"]] == ref["disc_value"]]
        ref["labels"] = {str(r[kc]): str(r[ci["label_col"]]) for r in rows}
        ref["evidence"] = evidence
        self.code_refs[(t, col)] = ref
        for e in self.rep["entities"]:
            if e["table"] == ct:
                e["grain"] = ci["grain"]

    def status_of(self, table: str) -> Optional[Dict[str, Any]]:
        for (t, col), ref in self.code_refs.items():
            if t == table:
                labels = ref["labels"]
                eff = [k for k, v in labels.items() if v.lower() in EFFECTIVE_LABELS]
                exc = [k for k, v in labels.items() if v.lower() in EXCLUDED_LABELS]
                amb = [k for k in labels if k not in eff and k not in exc]
                if eff:
                    return {**ref, "effective": eff, "excluded": exc, "ambiguous": amb}
        return None

    # ------------------------------------------------------------ 阶段 7：金额语义
    def stage_measures(self) -> None:
        self.sales_basis = None
        self.tax_rate: Optional[Fraction] = None
        self.discount_col = None
        line, refund = self.line, self.refund
        if not line:
            return
        li = self.t[line]
        amt = self.primary_measure(line)
        ms = self.cols_of(line, "measure")
        qty = next((m for m in ms if QTY_RE.search(m)), None)
        price = next((m for m in ms if PRICE_RE.search(m)), None)
        disc = next((m for m in ms if DISCOUNT_RE.search(m)), None)
        tax = next((m for m in ms if TAX_RE.search(m)), None)
        self.line_amount, self.discount_col, self.tax_col = amt, disc, tax
        hid = f"H-MEASURE-{line}"
        checks = [f"COUNT(*)"]
        if qty and price:
            checks.append(f"SUM(CASE WHEN {q(amt)} = {q(qty)} * {q(price)} THEN 1 ELSE 0 END)")
        if disc:
            checks.append(f"SUM(CASE WHEN {q(disc)} >= 0 AND {q(disc)} <= {q(amt)} THEN 1 ELSE 0 END)")
        if tax:
            checks += [f"MIN({q(tax)} * 1.0 / ({q(amt)} - {q(tax)}))", f"MAX({q(tax)} * 1.0 / ({q(amt)} - {q(tax)}))",
                       f"MIN({q(tax)} * 1.0 / {q(amt)})", f"MAX({q(tax)} * 1.0 / {q(amt)})"]
        r = self.sql(f"SELECT {', '.join(checks)} FROM {q(line)}", f"金额列关系 {line}", hid)
        row = list(r.one())
        n = row.pop(0)
        if qty and price:
            ok = row.pop(0)
            if ok == n:
                self.conclude(f"{line}.{amt} = {qty} × {price}（{ok}/{n} 行），是折前金额", [r.probe_id])
        if disc:
            ok = row.pop(0)
            if ok == n:
                self.conclude(f"{line}.{disc} 在 0 与 {amt} 之间（{ok}/{n} 行），净额需扣减折扣", [r.probe_id])
                self.conditions.append(f"行净额 = {line}.{amt} − {line}.{disc}。")
        else:
            self.clarify(f"{self.sid.upper()}-DISCOUNT", [f"{line}.{amt}"],
                         f"{self.sid} 没有折扣字段。{line}.{amt} 是否已经是折后金额？如果不是，折扣记录在哪里？",
                         ["已是折后金额", "折扣在其他系统，需补接入"], "无法量化：数据中没有折扣信息", "TRIAL_ONLY", [li["desc_pid"]], "DISCOUNT_APPLIED")
        if tax:
            a_min, a_max, b_min, b_max = row[:4]
            if a_min is not None and abs(a_max - a_min) < 1e-9:
                self.sales_basis = "TAX_INCLUSIVE"
                self.tax_rate = Fraction(a_min).limit_denominator(1000)
                self.conclude(f"{line}.{amt} 含税：{tax} / ({amt} − {tax}) 在全部行恒为 {float(self.tax_rate):.4f}", [r.probe_id])
                self.hyp(hid + "-TAX", f"{line}.{amt} 含税", "confirmed", [r.probe_id], f"税率 {self.tax_rate}")
            elif b_min is not None and abs(b_max - b_min) < 1e-9:
                self.sales_basis = "TAX_EXCLUSIVE"
                self.tax_rate = Fraction(b_min).limit_denominator(1000)
                self.conclude(f"{line}.{amt} 不含税：{tax} / {amt} 恒为 {float(self.tax_rate):.4f}", [r.probe_id])
            else:
                self.hyp(hid + "-TAX", f"{line}.{amt} 的税基", "undetermined", [r.probe_id])
        if refund:
            ra = self.primary_measure(refund)
            self.refund_amount = ra
            rinfo = self.t[refund]["cols"][ra]
            sign = "negative" if rinfo["negatives"] == self.t[refund]["rows"] else (
                "positive" if rinfo["negatives"] == 0 else "mixed")
            self.refund_sign = sign
            self.conclude(f"{refund}.{ra} 全部为{'负' if sign == 'negative' else '正' if sign == 'positive' else '正负混合'}数"
                          f"（{rinfo['min']} 至 {rinfo['max']}）", [self.t[refund]["profile_pid"]])
            if sign == "mixed":
                self.clarify(f"{self.sid.upper()}-REFUND-SIGN", [f"{refund}.{ra}"], f"{refund}.{ra} 正负混合，各代表什么？",
                             [], "无法量化", "BLOCK", [self.t[refund]["profile_pid"]], "REFUND_SIGN")
            rtax = [m for m in self.cols_of(refund, "measure") if TAX_RE.search(m)]
            if tax and not rtax:
                fk = self.parent_of[refund]
                cond = self._join_cond(fk["on"])
                r2 = self.sql(f"SELECT c.{q(ra)}, p.{q(amt)}, p.{q(tax)} FROM {q(refund)} c JOIN {q(line)} p ON {cond} ORDER BY 1",
                              f"{refund}.{ra} 与原行含税/不含税金额对照", f"H-MEASURE-{refund}")
                incl_int = 0
                full_gross = 0
                for m, g, tx in r2.rows:
                    if self.tax_rate and (Fraction(abs(m)) / (1 + self.tax_rate)).denominator == 1:
                        incl_int += 1
                    if abs(m) == g:
                        full_gross += 1
                self.memo_basis_undetermined = True
                self.hyp(f"H-MEASURE-{refund}-TAX", f"{refund}.{ra} 的税基可由数据判定", "refuted", [r2.probe_id],
                         f"{refund} 无税额列；{len(r2.rows)} 笔中 {incl_int} 笔按含税换算得整数分，{full_gross} 笔等于原行含税全额，"
                         "两种税基都与数据相容")
                self.clarify(f"{self.sid.upper()}-REFUND-TAX-BASIS", [f"{refund}.{ra}"],
                             f"{refund}.{ra} 是含税金额还是不含税金额？表中没有税额列，"
                             f"{len(r2.rows)} 笔里只有 {incl_int} 笔能按 {float(self.tax_rate or 0):.0%} 税率拆出整数分。",
                             ["含税", "不含税", "按单据类型不同"], "见本源各备选口径的金额差", "BLOCK", [r2.probe_id],
                             "MEMO_TAX_BASIS")
        self.has_tax = bool(tax)
        if tax:
            self.clarify(f"{self.sid.upper()}-SALES-REPORTING-TAX", [f"{line}.{amt}", f"{line}.{tax}"],
                         f"净销售额对外报告按含税还是不含税口径？{line}.{amt} 含税，{tax} 单独给出。",
                         ["含税", "不含税"], "见本源各备选口径的金额差", "DEFER", [r.probe_id], "SALES_REPORTING_TAX_BASIS")

    # ------------------------------------------------------------ 阶段 8：状态、期间与业务线
    def stage_semantics(self) -> None:
        h, line, refund = self.header, self.line, self.refund
        if not h:
            return
        self.header_status = self.status_of(h)
        self.refund_status = self.status_of(refund) if refund else None
        hs = self.header_status
        if hs:
            self.conclude(f"{h}.{hs['col']} 有效值 {hs['effective']}（{', '.join(hs['labels'][k] for k in hs['effective'])}），"
                          f"排除 {hs['excluded']}", hs["evidence"])
            if hs["ambiguous"]:
                vals = ", ".join(f"{k}={hs['labels'][k]}" for k in hs["ambiguous"])
                self.clarify(f"{self.sid.upper()}-HEADER-STATUS", [f"{h}.{hs['col']}"],
                             f"状态 {vals} 的单据是否计入已成交？", ["计入", "不计入"], "见状态分布", "TRIAL_ONLY", hs["evidence"],
                             "HEADER_STATUS_UNCLEAR")
        dates = self.cols_of(h, "date")
        self.header_date = dates[0] if dates else None
        if refund:
            rdates = self.cols_of(refund, "date")
            self.refund_date = rdates[0] if rdates else None
            if self.refund_status is None:
                st = [c for c in self.t[refund]["cols"] if re.search(r"status|state", c)]
                if not st:
                    self.clarify(f"{self.sid.upper()}-REFUND-EFFECTIVE", [f"{refund}.{self.refund_amount}"],
                                 f"{refund} 没有状态字段。表中每一笔是否都已生效、都应扣减？", ["全部扣减", "另有审批状态来源"],
                                 "全部扣减时按本源备选口径计", "TRIAL_ONLY", [self.t[refund]["desc_pid"]],
                                 "REFUND_EFFECTIVE_STATUS")
            elif self.refund_status["ambiguous"]:
                rs = self.refund_status
                vals = ", ".join(f"{k}={rs['labels'][k]}" for k in rs["ambiguous"])
                self.clarify(f"{self.sid.upper()}-REFUND-STATUS", [f"{refund}.{rs['col']}"],
                             f"状态为 {vals} 的退款是否扣减？", ["只扣有效退款", "有效与待处理都扣"], "见备选口径金额差",
                             "TRIAL_ONLY", rs["evidence"], "PENDING_REFUND")
        # 业务线
        dims = [c for c, v in self.t[h]["cols"].items() if v["class"] == "key_candidate" and not v["numeric"]
                and c not in (self.t[h].get("grain") or []) and (h, c) not in self.code_refs and (v["distinct"] or 0) <= LOW_CARD]
        bl = [c for c in dims if BUSINESS_LINE_RE.search(c)]
        self.bl_col = bl[0] if bl else None
        if self.bl_col:
            self.hyp("H-BUSINESS-LINE", f"业务线 = {h}.{self.bl_col}", "inferred", [self.t[h]["profile_pid"]],
                     "列名属于业务线词表；取值无字典说明")
            self.conditions.append(f"业务线取 {h}.{self.bl_col}（按列名推断，请业务方确认取值清单）。")
        else:
            cand = dims[0] if dims else None
            self.bl_col_candidate = cand
            vals = self._distinct_values(h, cand) if cand else []
            self.hyp("H-BUSINESS-LINE", f"{self.sid} 有业务线字段", "undetermined",
                     [self.t[h]["profile_pid"]] + ([self._dv_pid(h, cand)] if cand else []),
                     f"头表维度列 {dims} 都不在业务线词表内")
            self.clarify(f"{self.sid.upper()}-BUSINESS-LINE", [f"{h}.{cand}"] if cand else [],
                         f"{self.sid} 没有明确的业务线字段。{h}.{cand}（取值 {', '.join(map(str, vals))}）是业务线吗？"
                         "如果不是，业务线映射在哪里？", ["是业务线", "是客户分群或其他维度，另给映射"],
                         "决定按什么维度出数", "BLOCK", [self._dv_pid(h, cand)] if cand else [],
                         "BUSINESS_LINE_MAPPING")
        # 期间
        if self.header_date:
            hd = self.t[h]["cols"][self.header_date]
            ev = [self.t[h]["profile_pid"]]
            span = f"{h}.{self.header_date} 范围 {hd['min']} 至 {hd['max']}"
            if refund and self.refund_date:
                rd = self.t[refund]["cols"][self.refund_date]
                span += f"；{refund}.{self.refund_date} 范围 {rd['min']} 至 {rd['max']}"
                ev.append(self.t[refund]["profile_pid"])
            self.conclude(span, ev)
            self.data_max_date = hd["max"]
            self.scope = quarters_between(str(hd["min"])[:10], str(hd["max"])[:10])[-2:]
            win = " 与 ".join(reversed(self.scope))
            self.clarify(f"{self.sid.upper()}-WINDOW", [f"{h}.{self.header_date}"],
                         f"「变化」比较哪两个期间？数据覆盖 {hd['min']} 至 {hd['max']}，默认按自然季度比较 {win}。",
                         [f"{win}（自然季度）", "按财务日历"], "改变全部数值", "DEFER", ev, "COMPARISON_WINDOW")
            if refund and self.refund_date:
                rd = self.t[refund]["cols"][self.refund_date]
                self.clarify(f"{self.sid.upper()}-REFUND-ATTRIBUTION", [f"{refund}.{self.refund_date}", f"{h}.{self.header_date}"],
                             f"{refund} 计入原单据日期所在期间，还是 {self.refund_date} 所在期间？",
                             ["原单据期间（会追溯改写已出数期间）", "退款发生期间"], "见本源备选口径金额差", "DEFER", ev,
                             "REFUND_ATTRIBUTION")
                if str(rd["max"])[:10] > str(hd["max"])[:10]:
                    self.clarify(f"{self.sid.upper()}-CUTOFF", [f"{refund}.{self.refund_date}", f"{h}.{self.header_date}"],
                                 f"数值以哪天为数据截止日？最晚单据 {hd['max']}，{refund} 最晚到 {rd['max']}，"
                                 "季末之后仍在产生针对本期单据的退款，不同截止日得到不同数值。",
                                 ["截止到季末", "截止到最新退款日", "冻结到约定日期"], "按退款期间归属时，季末之后的退款落入下一季度",
                                 "DEFER", ev, "CUTOFF_DATE")

    # ------------------------------------------------------------ 阶段 9：指标备选口径
    def stage_metric(self) -> None:
        h, line, refund = self.header, self.line, self.refund
        if not (h and line and self.header_date):
            self.tech_blockers.append("未识别出头表-行表结构或单据日期，无法计算净销售额。")
            return
        if not refund:
            self.tech_blockers.append("未发现退款/贷项对象。净销售额需要扣减退款，请确认退款数据位置或补充访问授权。")
            self.hyp("H-REFUND-OBJECT", "访问范围内存在退款对象", "refuted",
                     [self.t[h]["desc_pid"]] + [self.t[t]["desc_pid"] for t in self.t])
            return
        dim = self.bl_col or getattr(self, "bl_col_candidate", None)
        if not dim:
            return
        hs, rs = self.header_status, self.refund_status
        hfk, lfk = self.parent_of[line], self.parent_of[refund]
        hcond = self._join_cond(hfk["on"], "l", "h")
        hwhere = f"h.{q(hs['col'])} IN ({', '.join(lit(v) for v in hs['effective'])})" if hs else "1=1"
        hq = quarter_expr(f"h.{q(self.header_date)}")
        net_line = f"l.{q(self.line_amount)}" + (f" - l.{q(self.discount_col)}" if self.discount_col else "")
        tax_sel = f", SUM(l.{q(self.tax_col)})" if self.tax_col else ", 0"
        r1 = self.sql(f"SELECT h.{q(dim)}, {hq}, SUM({net_line}){tax_sel} FROM {q(line)} l JOIN {q(h)} h ON {hcond} "
                      f"WHERE {hwhere} GROUP BY 1, 2 ORDER BY 1, 2", "有效销售按业务线与季度汇总（全键连接）", "H-METRIC")
        # 退款先预聚合到行粒度，再挂到头表
        lkeys = [a for a, _ in lfk["on"]]
        hmap = {b: a for a, b in hfk["on"]}  # 行表列 -> 头表列
        rcond = " AND ".join(f"h.{q(hmap[b])} = x.{q(a)}" for a, b in lfk["on"] if b in hmap)
        status_sel = f", c.{q(rs['col'])}" if rs else ", 'ALL'"
        status_grp = f", c.{q(rs['col'])}" if rs else ""
        rq = quarter_expr(f"c.{q(self.refund_date)}") if self.refund_date else "'NA'"
        pre = (f"SELECT {', '.join('c.' + q(k) for k in lkeys)}{status_sel} AS st, {rq} AS rq, SUM(c.{q(self.refund_amount)}) AS amt "
               f"FROM {q(refund)} c GROUP BY {', '.join('c.' + q(k) for k in lkeys)}{status_grp}, {rq}")
        r2 = self.sql(f"SELECT h.{q(dim)}, {hq}, x.rq, x.st, SUM(x.amt) FROM ({pre}) x JOIN {q(h)} h ON {rcond} "
                      f"WHERE {hwhere} GROUP BY 1, 2, 3, 4 ORDER BY 1, 2, 3, 4",
                      "退款按行预聚合后挂到头表：业务线 × 原单据季度 × 退款季度 × 状态", "H-METRIC")
        sales = {(b, p): (v, tx) for b, p, v, tx in r1.rows}
        refunds = [(b, p, rqq, str(st), v) for b, p, rqq, st, v in r2.rows]
        alts = []
        if self.has_tax:
            memo_opts = (self.conf["MEMO_TAX_BASIS"],) if "MEMO_TAX_BASIS" in self.conf else ("TAX_EXCLUSIVE", "TAX_INCLUSIVE")
            for sb, mb, at in itertools.product(("TAX_EXCLUSIVE", "TAX_INCLUSIVE"), memo_opts, ("DOC_PERIOD", "REFUND_PERIOD")):
                alts.append({"sales_basis": sb, "refund_basis": mb, "attribution": at, "statuses": None})
        else:
            stat_opts = [None]
            if rs:
                stat_opts = [tuple(rs["effective"]), tuple(rs["effective"] + rs["ambiguous"])] if rs["ambiguous"] else [tuple(rs["effective"])]
            for at, st in itertools.product(("DOC_PERIOD", "REFUND_PERIOD"), stat_opts):
                alts.append({"sales_basis": None, "refund_basis": None, "attribution": at, "statuses": st})
        sign = -1 if self.refund_sign == "positive" else 1
        rate = self.tax_rate or Fraction(0)
        for a in alts:
            vals: Dict[Tuple[str, str], Fraction] = {}
            for (b, p), (v, tx) in sales.items():
                base = Fraction(v)
                if a["sales_basis"] == "TAX_EXCLUSIVE" and self.sales_basis == "TAX_INCLUSIVE":
                    base -= Fraction(tx)
                vals[(b, p)] = vals.get((b, p), Fraction(0)) + base
            for b, p, rqq, st, v in refunds:
                if a["statuses"] is not None and st not in a["statuses"]:
                    continue
                if rs and st in rs["excluded"]:
                    continue
                amt = Fraction(v) * sign
                if a["sales_basis"] == "TAX_EXCLUSIVE" and a["refund_basis"] == "TAX_INCLUSIVE":
                    amt = amt / (1 + rate)
                elif a["sales_basis"] == "TAX_INCLUSIVE" and a["refund_basis"] == "TAX_EXCLUSIVE":
                    amt = amt * (1 + rate)
                period = p if a["attribution"] == "DOC_PERIOD" else rqq
                vals[(b, period)] = vals.get((b, period), Fraction(0)) + amt
            a["values"] = {k: round_half_up(v) for k, v in vals.items()}
        def label(a):
            parts = ["退款计入原单据期间" if a["attribution"] == "DOC_PERIOD" else "退款计入退款日期期间"]
            if a["sales_basis"]:
                parts.append(f"销售{'含税' if a['sales_basis'] == 'TAX_INCLUSIVE' else '不含税'}")
                parts.append(f"贷项金额视为{'含税' if a['refund_basis'] == 'TAX_INCLUSIVE' else '不含税'}")
            if a["statuses"] is not None and rs:
                parts.append("扣减状态 " + "/".join(rs["labels"][s] for s in a["statuses"]))
            if self.discount_col:
                parts.append(f"扣 {self.discount_col}")
            if hs:
                parts.append("头表状态 " + "/".join(hs["labels"][s] for s in hs["effective"]))
            if not self.discount_col:
                parts.append("假设：金额已是折后金额（数据源没有折扣字段，未经确认）")
            if rs is None:
                parts.append("假设：全部退款/贷项均已生效（数据源没有状态字段，未经确认）")
            parts.append("按全键连接、退款先按行预聚合")
            return parts
        ev = [r1.probe_id, r2.probe_id]
        scope = self.scope or sorted({p for _, p in sales})[-2:]
        attr_name = {"DOC_PERIOD": "ORIGINAL_DOC_PERIOD", "REFUND_PERIOD": "REFUND_EVENT_PERIOD"}
        for i, a in enumerate(alts):
            cid = f"{self.sid}_alt{i + 1}"
            definition = {"period_attribution": attr_name[a["attribution"]]}
            if self.has_tax:
                definition.update({"sales_tax_basis": a["sales_basis"], "memo_tax_basis": a["refund_basis"]})
            if rs and rs["ambiguous"]:
                definition["pending_refund"] = "INCLUDE" if a["statuses"] and set(rs["ambiguous"]) <= set(a["statuses"]) else "EXCLUDE"
            # 比较期间内的数值是结果；期间之外（例如退款按发生期间归属时落入的下一季度）只作跨期诊断
            values = [{"business_line": b, "period": p, "net_sales_cents": v,
                       "role": "result" if p in scope else "diagnostic"} for (b, p), v in sorted(a["values"].items())]
            changes = []
            if len(scope) == 2:
                for b in sorted({b for b, _ in a["values"]}):
                    q2, q3 = a["values"].get((b, scope[0])), a["values"].get((b, scope[1]))
                    changes.append({"business_line": b, "from": scope[0], "to": scope[1], "q2": q2, "q3": q3,
                                    "change_cents": (q3 or 0) - (q2 or 0) if q2 is not None or q3 is not None else None,
                                    "note": f"{scope[0]} 无数据" if q2 is None else ""})
            a["candidate_id"], a["changes"], a["definition"] = cid, changes, definition
            self.rep["metric_candidates"].append({"candidate_id": cid, "status": "trial", "definition": definition,
                                                  "scope_periods": scope, "assumptions": label(a), "values": values,
                                                  "dimension_field": f"{h}.{dim}",
                                                  "dimension_label": ("客户分群试算（业务线映射未确认，维度保留原始字段）"
                                                                      if not self.bl_col else "业务线（按列名推断，待确认）"),
                                                  "changes_q2_to_q3": changes, "evidence": ev})
            if i < 2:
                for v in values:
                    if v["role"] == "result":
                        self.pb.claim("metric_value", {"source_id": self.sid, "business_line": v["business_line"],
                                                       "period": v["period"], "net_sales_cents": v["net_sales_cents"],
                                                       "status": "trial", "definition": definition},
                                      f"{cid}：{'；'.join(label(a))}", ev)
        self.alts = alts
        if rs and rs["ambiguous"]:
            amb = [x for x in refunds if x[3] in rs["ambiguous"]]
            imp = ", ".join(f"{b} {p} {sign * v:+d} 分" for b, p, _, _, v in amb)
            for c in self.rep["clarifications"]:
                if c["id"].endswith("REFUND-STATUS"):
                    c["impact"] = f"扣减待处理退款的影响：{imp}"
        att = [a for a in alts if a["sales_basis"] in (None, "TAX_EXCLUSIVE") and a["refund_basis"] in (None, "TAX_EXCLUSIVE")
               and (a["statuses"] is None or not rs or len(a["statuses"]) == len(rs["effective"]))]
        doc = next((a for a in att if a["attribution"] == "DOC_PERIOD"), None)
        rp = next((a for a in att if a["attribution"] == "REFUND_PERIOD"), None)
        if doc and rp:
            diffs = "; ".join(f"{c1['business_line']} 变化 {c1['change_cents']:+d} vs {c2['change_cents']:+d} 分"
                              for c1, c2 in zip(doc["changes"], rp["changes"]))
            for c in self.rep["clarifications"]:
                if c["id"].endswith("REFUND-ATTRIBUTION"):
                    c["impact"] = f"原单据期间 vs 退款期间（{doc['candidate_id']} vs {rp['candidate_id']}）：{diffs}"
        if self.has_tax:
            ex = [a for a in alts if a["attribution"] == "DOC_PERIOD" and a["sales_basis"] == "TAX_EXCLUSIVE"]
            if len(ex) == 2:
                d = "; ".join(f"{k[0]} {k[1]}: {ex[0]['values'][k]} vs {ex[1]['values'][k]}" for k in sorted(ex[0]["values"])
                              if ex[0]["values"][k] != ex[1]["values"].get(k))
                for c in self.rep["clarifications"]:
                    if c["id"].endswith("REFUND-TAX-BASIS"):
                        c["impact"] = f"不含税口径下，贷项视为不含税 vs 含税（分）：{d}"

    # ------------------------------------------------------------ 阶段 10：汇总对象新鲜度与重算
    def stage_derived(self) -> None:
        for name, info in self.t.items():
            if info["role"] != "derived_summary":
                continue
            hid = f"H-DERIVED-{name}"
            stamp = info["stamp"]
            ev = [info["profile_pid"]]
            stale = False
            reason = []
            stamp_val = info["cols"][stamp]["max"] if stamp else None
            base_max = getattr(self, "data_max_date", None)
            if stamp_val and base_max and str(stamp_val)[:10] < str(base_max):
                stale = True
                reason.append(f"{stamp} = {stamp_val} 早于明细最大日期 {base_max}")
            r = self.sql(f"SELECT * FROM {q(name)} ORDER BY 1, 2", f"读取汇总对象 {name}", hid)
            ev.append(r.probe_id)
            match = self._recompute_derived(name, info, r.dicts(), stamp_val)
            if match:
                ev += match["evidence"]
                reason.append(match["text"])
            usable = not stale and bool(match and match.get("current"))
            if not match:
                reason.append("无法用明细按任何备选口径重算出该对象的值")
            self.rep["object_decisions"].append({"table": name, "usable_for_metric": usable, "reason": "；".join(reason),
                                                 "evidence": ev})
            self.pb.claim("object_usable", {"source_id": self.sid, "table": name, "usable": usable}, "；".join(reason), ev)
            self.hyp(hid, f"{name} 可作为本指标来源", "confirmed" if usable else "refuted", ev, "；".join(reason))

    def _recompute_derived(self, name, info, rows, stamp_val) -> Optional[Dict[str, Any]]:
        h, line = self.header, self.line
        if not (h and line and self.header_date and stamp_val):
            return None
        dims = info.get("grain") or []
        meas = self.cols_of(name, "measure")
        if not meas or len(dims) != 2:
            return None
        mcol = meas[0]
        bl_dim = next((d for d in dims if d in self.t[h]["cols"]), None)
        per_dim = next((d for d in dims if d != bl_dim), None)
        if not bl_dim or not per_dim:
            return None
        sample = str(rows[0][per_dim]) if rows else ""
        if re.match(r"^\d{4}Q[1-4]$", sample):
            pexpr = quarter_expr(f"h.{q(self.header_date)}")
        elif re.match(r"^\d{4}-\d{2}$", sample):
            pexpr = f"substr(h.{q(self.header_date)}, 1, 7)"
        else:
            return None
        cutoff = str(stamp_val)[:10]
        got = {(str(r[bl_dim]), str(r[per_dim])): r[mcol] for r in rows}
        hs = self.header_status
        hcond = self._join_cond(self.parent_of[line]["on"], "l", "h")
        hwhere = f"h.{q(hs['col'])} IN ({', '.join(lit(v) for v in hs['effective'])})" if hs else "1=1"
        variants = [("含税毛额、不扣折扣与退款", f"l.{q(self.line_amount)}", False)]
        net_line = f"l.{q(self.line_amount)}" + (f" - l.{q(self.discount_col)}" if self.discount_col else "") + \
                   (f" - l.{q(self.tax_col)}" if self.tax_col and self.sales_basis == "TAX_INCLUSIVE" else "")
        variants.append(("行净额（扣折扣）、扣截止日前有效退款、退款计入原单据期间", net_line, True))
        for text, expr, with_refund in variants:
            sql = (f"SELECT h.{q(bl_dim)}, {pexpr}, SUM({expr}) FROM {q(line)} l JOIN {q(h)} h ON {hcond} "
                   f"WHERE {hwhere} AND h.{q(self.header_date)} < {lit(cutoff)} GROUP BY 1, 2 ORDER BY 1, 2")
            r = self.sql(sql, f"按截止日 {cutoff} 重算 {name}：{text}", f"H-DERIVED-{name}")
            calc = {(str(b), str(p)): v for b, p, v in r.rows}
            evid = [r.probe_id]
            if with_refund and self.refund and self.refund_date:
                rfk = self.parent_of[self.refund]
                lmap = {b: a for a, b in self.parent_of[line]["on"]}
                rc = " AND ".join(f"h.{q(lmap[b])} = c.{q(a)}" for a, b in rfk["on"] if b in lmap)
                rs = self.refund_status
                rwhere = f" AND c.{q(rs['col'])} IN ({', '.join(lit(v) for v in rs['effective'])})" if rs else ""
                sign = "-" if getattr(self, "refund_sign", "positive") == "positive" else "+"
                r2 = self.sql(f"SELECT h.{q(bl_dim)}, {pexpr}, SUM(c.{q(self.refund_amount)}) FROM {q(self.refund)} c "
                              f"JOIN {q(h)} h ON {rc} WHERE {hwhere}{rwhere} AND h.{q(self.header_date)} < {lit(cutoff)} "
                              f"AND c.{q(self.refund_date)} < {lit(cutoff)} GROUP BY 1, 2 ORDER BY 1, 2",
                              f"按截止日 {cutoff} 重算 {name}：截止日前有效退款", f"H-DERIVED-{name}")
                evid.append(r2.probe_id)
                for b, p, v in r2.rows:
                    k = (str(b), str(p))
                    calc[k] = calc.get(k, 0) + (-v if sign == "-" else v)
            if calc == got:
                return {"evidence": evid, "current": with_refund,
                        "text": f"其值等于按截止日 {cutoff} 用明细重算的「{text}」，是该时点的快照"
                                + ("" if with_refund else "，且口径不扣退款")}
        return None

    # ------------------------------------------------------------ 决策
    def decide(self) -> None:
        rep = self.rep
        for t, i in self.t.items():
            if i["role"] in ("fact", "code_table") and not any(o["table"] == t for o in rep["object_decisions"]):
                usable = bool(i.get("grain"))
                rep["object_decisions"].append({"table": t, "usable_for_metric": usable,
                                                "reason": "明细或码表，按接入条件使用" if usable else "粒度未确定",
                                                "evidence": [i.get("grain_pid") or i["profile_pid"]]})
                self.pb.claim("object_usable", {"source_id": self.sid, "table": t, "usable": usable},
                              "明细或码表，按接入条件使用", [i.get("grain_pid") or i["profile_pid"]])
        if self.unresolved:
            self.tech_blockers.append(f"未解决的疑点：{', '.join(self.unresolved)}")
        rep["blockers"] = self.tech_blockers + self.blockers
        conditions = list(dict.fromkeys(self.conditions))
        to, mr = rep["technical_onboarding"], rep["metric_release"]
        to["conditions"] = conditions
        qs = rep["clarifications"]
        has_values = bool(rep["metric_candidates"])
        # 技术接入：只看结构能否用数据验证
        if self.tech_blockers:
            to["decision"] = "BLOCKED_PENDING_CLARIFICATION"
            to["reason"] = "结构验证不完整：" + "；".join(self.tech_blockers)
        elif conditions or qs:
            to["decision"] = "ACCEPT_WITH_CONDITIONS"
            to["reason"] = "键、粒度、连接倍增和过期对象都已用数据验证，可按接入条件无损读取；口径问题不影响技术接入。"
        else:
            to["decision"] = "ACCEPT"
            to["reason"] = "未发现需要处理的疑点。"
        # 正式指标发布：由未确认的澄清问题决定
        by = lambda e: [c["id"] for c in qs if c["release_effect"] == e]
        if self.tech_blockers:
            mr.update(decision="BLOCK_FORMAL_RELEASE", output_mode="NONE", gating_clarification_ids=[],
                      reason="技术接入未完成，不输出金额。")
        elif by("BLOCK"):
            mr.update(decision="BLOCK_FORMAL_RELEASE", output_mode="CONDITIONAL_TRIAL" if has_values else "NONE",
                      gating_clarification_ids=by("BLOCK"),
                      reason="存在阻塞正式出数的未确认口径：" + "；".join(self.blockers) + "。金额只作条件试算。")
        elif by("DEFER") or by("TRIAL_ONLY"):
            ids = by("DEFER") or by("TRIAL_ONLY")
            mr.update(decision="DEFER_FORMAL_RELEASE", output_mode="CONDITIONAL_TRIAL" if has_values else "NONE",
                      gating_clarification_ids=ids,
                      reason=f"{len(ids)} 个口径问题未确认前暂缓正式发布；已给出 {len(rep['metric_candidates'])} 套声明口径的条件试算。")
        else:
            mr.update(decision="FORMAL_RELEASE", output_mode="FORMAL", gating_clarification_ids=[],
                      reason="没有未确认的口径问题。")
            for m in rep["metric_candidates"]:
                m["status"] = "formal"

    def run(self) -> None:
        stages = [self.stage_profile, self.stage_classify, self.stage_grain, self.stage_partition,
                  self.stage_relationships, self.stage_code_tables, self.stage_measures, self.stage_semantics,
                  self.stage_metric, self.stage_derived]
        done = []
        try:
            for st in stages:
                st()
                done.append(st.__name__)
        except ProbeBudgetExceeded as e:
            pending = [s.__name__ for s in stages if s.__name__ not in done]
            self.tech_blockers.append(f"探查预算用完（{e}），未完成阶段：{', '.join(pending)}。不输出金额结论。")
            self.rep["metric_candidates"] = []
            self.pb.package["claims"] = [c for c in self.pb.package["claims"]
                                         if not (c["type"] == "metric_value" and c["subject"].get("source_id") == self.sid)]
        self.rep["stages_completed"] = done
        self.decide()


def run(sessions: Dict[str, ProbeSession], confirmations: Optional[Dict[str, Dict[str, str]]] = None) -> dict:
    """confirmations：{source_id: {主题: 取值}}，业务方已确认的答案。"""
    pb = PackageBuilder("evidence_driven")
    for sid in sorted(sessions):
        Explorer(sessions[sid], pb, (confirmations or {}).get(sid)).run()
    pb.package["notes"] = ("按疑点逐步补证据：每条结论引用探查日志；名称只用于提出疑点，"
                           "状态有效性词表、码表类型的名称相似度选择和业务线词表三处为推断，已在 hypotheses 中标注。"
                           + ("业务方已确认：" + json.dumps(confirmations, ensure_ascii=False) if confirmations else ""))
    return pb.package
