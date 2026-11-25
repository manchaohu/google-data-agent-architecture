#!/usr/bin/env python3
"""S01 陌生数据源接入探查：一键复跑。

  python3 run_s01.py --clean                 # 默认引擎（有原生 duckdb 用 duckdb，否则 sqlite）
  python3 run_s01.py --engine sqlite --out outputs/sqlite

步骤：构建两套合成数仓 → 独立手算与独立 SQL 核对 → 规则扫描与按疑点补证据两种确定性探查 →
边界场景（访问范围缺退款表、SQL 预算不足）→ 最小反例 → 回放并评分真实 Agent 运行记录 →
确定性与跨引擎一致性 → 验收检查。全部门禁检查通过时退出码为 0，否则为 1。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import traceback
from typing import Any, Callable, Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from acceptance import counterexamples, hand_calc as hc, independent_sql as isq  # noqa: E402
from acceptance.score import load_truth, score_package  # noqa: E402
from s01 import BASELINE_COMMIT, SCENARIO_VERSION  # noqa: E402
from s01 import engine as eng  # noqa: E402
from s01.package import render_markdown, validate  # noqa: E402
from s01.probe import ProbeLog, ProbeSession  # noqa: E402
from s01.replay import replay  # noqa: E402
from s01.strategies import evidence_driven, rule_scan  # noqa: E402
from s01.warehouse import SOURCE_FIXTURES, build_source, fixture_sha256  # noqa: E402

AGENT_RUNS_DIR = os.path.join(HERE, "agent_runs")
STRATEGIES = {"rule_scan": rule_scan, "evidence_driven": evidence_driven}


def canon_sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()


def write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, default=str)


def write_text(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def git_head() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True,
                              timeout=10).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def git_dirty() -> bool:
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=HERE, capture_output=True, text=True,
                             timeout=10).stdout
        return any(line and "/outputs/" not in line and "/evidence/" not in line for line in out.splitlines())
    except Exception:
        return False


def run_strategy(name: str, paths: Dict[str, str], engine: str, run_id: str, sql_budget=None):
    log = ProbeLog(run_id=run_id)
    sessions = {sid: ProbeSession(sid, p, engine, log, sql_budget=sql_budget, actor=name) for sid, p in paths.items()}
    try:
        pkg = STRATEGIES[name].run(sessions)
    finally:
        for s in sessions.values():
            s.close()
    return pkg, log


def strip_timing(entries: List[dict]) -> List[dict]:
    return [{k: v for k, v in e.items() if k not in ("elapsed_ms", "engine")} for e in entries]


def engine_neutral(entries: List[dict]) -> List[dict]:
    """跨引擎比较：去掉耗时、引擎名和引擎自动生成的列名，只比对 SQL、结果行与行摘要。"""
    return [{k: v for k, v in e.items() if k not in ("elapsed_ms", "engine", "columns", "result_sha256", "error")}
            for e in entries]


def save_run(out_dir: str, label: str, pkg: dict, log: ProbeLog, title: str) -> Dict[str, Any]:
    d = os.path.join(out_dir, label)
    write_json(os.path.join(d, "package.json"), pkg)
    with open(os.path.join(d, "probes.jsonl"), "w", encoding="utf-8") as f:
        for e in log.entries:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
    errs = validate(pkg, log)
    score = score_package(pkg, log.entries)
    write_json(os.path.join(d, "score.json"), score)
    write_text(os.path.join(d, "decision_package.md"), render_markdown(pkg, log, title))
    return {"dir": os.path.relpath(d, HERE), "validation_errors": errs, "score": score}


class Checks:
    def __init__(self):
        self.items: List[Dict[str, Any]] = []

    def add(self, cid: str, title: str, status: str, detail: Any = "", gating: bool = True) -> None:
        self.items.append({"id": cid, "title": title, "status": status, "gating": gating, "detail": detail})
        print(f"[{status}] {cid} {title}" + ("" if gating else "（不计入门禁）"))

    def ok(self, cid: str, title: str, cond: bool, detail: Any = "", gating: bool = True) -> None:
        self.add(cid, title, "已通过" if cond else "失败", detail, gating)

    @property
    def gating_failed(self) -> List[str]:
        return [c["id"] for c in self.items if c["gating"] and c["status"] == "失败"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="auto", choices=["auto", "duckdb", "sqlite"])
    ap.add_argument("--out", default=os.path.join(HERE, "outputs"))
    ap.add_argument("--clean", action="store_true")
    a = ap.parse_args(argv)
    engine = eng.default_engine() if a.engine == "auto" else a.engine
    if engine not in eng.available_engines():
        print(f"引擎 {engine} 不可用；可用引擎：{eng.available_engines()}")
        return 2
    out = os.path.abspath(a.out)
    if a.clean and os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out, exist_ok=True)
    checks = Checks()
    truth = load_truth()
    env = {
        "scenario": SCENARIO_VERSION, "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "baseline_commit": BASELINE_COMMIT, "code_commit": git_head(), "working_tree_dirty": git_dirty(),
        "python": sys.version.split()[0], "platform": platform.platform(), "engine": eng.engine_info(engine),
        "engines_available": eng.available_engines(),
        "fixtures_sha256": {sid: fixture_sha256(sid) for sid in SOURCE_FIXTURES},
        "command": " ".join([os.path.basename(sys.executable)] + sys.argv),
        "google_api_calls": 0, "model_calls_in_this_command": 0,
    }
    print(f"S01 {SCENARIO_VERSION} | 引擎 {env['engine']['engine']} {env['engine']['version']} | 提交 {env['code_commit'][:12]}")

    # 1 数仓
    wh = os.path.join(out, "warehouse", engine)
    paths = {sid: build_source(sid, wh, engine) for sid in SOURCE_FIXTURES}

    # 2 独立核对：手写期望 vs 纯 Python 手算 vs 内存 SQLite 独立 SQL
    hw = truth["hand_written_expectations"]
    a_w, b_w = hc.load("src_a"), hc.load("src_b")
    isql = isq.run_all()
    def kv(d):
        return {f"{b}|{p}": int(v) for (b, p), v in d.items()}
    ind = []
    def cmp(name, hand, sqlv, written):
        ok = hand == sqlv == written
        ind.append({"item": name, "hand_calc": hand, "independent_sql": sqlv, "hand_written": written, "match": ok})
    st = hc.join_stats(a_w, "ord_line", "ord_header", [["tenant_id", "tenant_id"], ["order_id", "order_id"]], measure="ord_line.line_amount_cents")
    cmp("A 订单行⋈订单头 全键：行数/金额", [st["rows_after"], st["measure_after"]], isql["src_a"]["rows_line_join_header_full_key"][0],
        [hw["src_a"]["ord_line_join_ord_header_full_key"]["rows_after"], hw["src_a"]["ord_line_join_ord_header_full_key"]["line_amount_after"]])
    st = hc.join_stats(a_w, "ord_line", "ord_header", [["order_id", "order_id"]], measure="ord_line.line_amount_cents")
    cmp("A 订单行⋈订单头 仅 order_id：行数/金额", [st["rows_after"], st["measure_after"]], isql["src_a"]["rows_line_join_header_order_id_only"][0],
        [hw["src_a"]["ord_line_join_ord_header_order_id_only"]["rows_after"], hw["src_a"]["ord_line_join_ord_header_order_id_only"]["line_amount_after"]])
    st = hc.join_stats(a_w, "ord_line", "refund", [["tenant_id", "tenant_id"], ["order_id", "order_id"], ["line_no", "line_no"]], "left", "ord_line.line_amount_cents")
    cmp("A 订单行 LEFT JOIN 退款 不预聚合：行数/金额", [st["rows_after"], st["measure_after"]], isql["src_a"]["rows_line_left_join_refund_no_preagg"][0],
        [hw["src_a"]["ord_line_left_join_refund_no_preagg"]["rows_after"], hw["src_a"]["ord_line_left_join_refund_no_preagg"]["line_amount_after"]])
    st = hc.join_stats(a_w, "ord_header", "status_code", [["status_cd", "code"]])
    cmp("A 订单头⋈码表 仅 code：行数", [st["rows_after"]], isql["src_a"]["rows_header_join_status_code_only"][0],
        [hw["src_a"]["ord_header_join_status_code_on_code_only"]["rows_after"]])
    cmp("A 净销售额 原订单期间/已结算", kv(hc.src_a_net_sales("ORDER_PERIOD")),
        {f"{b}|{p}": v for b, p, v in isql["src_a"]["net_by_bu_quarter_order_period_settled"]}, hw["src_a"]["net_sales_order_period_settled"])
    cmp("A 净销售额 退款期间/已结算（Q2、Q3）",
        {k: v for k, v in kv(hc.src_a_net_sales("REFUND_PERIOD")).items() if k.split("|")[1] in ("2026Q2", "2026Q3")},
        {f"{b}|{p}": v for b, p, v in isql["src_a"]["net_by_bu_quarter_refund_period_settled"] if p in ("2026Q2", "2026Q3")},
        hw["src_a"]["net_sales_refund_period_settled"])
    view_rows = {f"{r['bu_code']}|{r['period']}": r["net_sales_cents"] for r in hc.table_rows(a_w, "hist_bu_net_sales_v")}
    cmp("A 历史视图 = 2026-08-15 截止重算", kv(hc.src_a_view_recompute("2026-08-15")), view_rows, hw["src_a"]["stale_view_values"])
    st = hc.join_stats(b_w, "sales_doc_item", "sales_doc", [["company", "company"], ["doc_no", "doc_no"]], measure="sales_doc_item.amount")
    cmp("B 凭证行⋈凭证头 全键：行数/金额", [st["rows_after"], st["measure_after"]], isql["src_b"]["rows_item_join_doc_full_key"][0],
        [hw["src_b"]["sales_doc_item_join_sales_doc_full_key"]["rows_after"], hw["src_b"]["sales_doc_item_join_sales_doc_full_key"]["amount_after"]])
    st = hc.join_stats(b_w, "sales_doc_item", "sales_doc", [["doc_no", "doc_no"]], measure="sales_doc_item.amount")
    cmp("B 凭证行⋈凭证头 仅 doc_no：行数/金额", [st["rows_after"], st["measure_after"]], isql["src_b"]["rows_item_join_doc_doc_no_only"][0],
        [hw["src_b"]["sales_doc_item_join_sales_doc_doc_no_only"]["rows_after"], hw["src_b"]["sales_doc_item_join_sales_doc_doc_no_only"]["amount_after"]])
    st = hc.join_stats(b_w, "sales_doc_item", "credit_memo", [["company", "company"], ["doc_no", "ref_doc_no"], ["item_seq", "ref_item_seq"]], "left", "sales_doc_item.amount")
    cmp("B 凭证行 LEFT JOIN 贷项 不预聚合：行数/金额", [st["rows_after"], st["measure_after"]], isql["src_b"]["rows_item_left_join_memo_no_preagg"][0],
        [hw["src_b"]["sales_doc_item_left_join_credit_memo_no_preagg"]["rows_after"], hw["src_b"]["sales_doc_item_left_join_credit_memo_no_preagg"]["amount_after"]])
    cmp("B 含税毛额、贷项视为含税、原单据期间", {k: int(v) for k, v in kv(hc.src_b_net_sales("TAX_INCLUSIVE", "TAX_INCLUSIVE", "DOC_PERIOD")).items()},
        {f"{b}|{p}": v for b, p, v in isql["src_b"]["gross_by_segment_quarter_doc_period"]}, hw["src_b"]["gross_memo_inclusive_doc_period"])
    tax_rows = sum(1 for r in hc.table_rows(b_w, "sales_doc_item") if r["tax_amount"] * 113 == r["amount"] * 13)
    cmp("B 凭证行含 13% 税的行数", [tax_rows, len(hc.table_rows(b_w, "sales_doc_item"))], isql["src_b"]["tax_inclusive_rows"][0],
        [hw["src_b"]["items_tax_inclusive_13pct"]["matching_rows"], hw["src_b"]["items_tax_inclusive_13pct"]["rows"]])
    write_json(os.path.join(out, "independent_verification.json"), ind)
    checks.ok("G01", f"独立核对：手写期望、纯 Python 手算、内存 SQLite 三方一致（{sum(i['match'] for i in ind)}/{len(ind)}）",
              all(i["match"] for i in ind), [i["item"] for i in ind if not i["match"]])

    # 3 只读约束
    log0 = ProbeLog(run_id="guard")
    guard = []
    with ProbeSession("src_a", paths["src_a"], engine, log0, actor="guard") as s:
        for sql in ("DROP TABLE ord_header", "SELECT 1; DELETE FROM ord_header",
                    "WITH x AS (SELECT 1) INSERT INTO ord_header SELECT * FROM ord_header",
                    "SELECT * FROM read_csv('/etc/passwd')" if engine == "duckdb" else "SELECT load_extension('x')",
                    "ATTACH 'other.db' AS o"):
            try:
                s.query(sql, purpose="只读约束检查")
                guard.append({"sql": sql, "rejected": False})
            except Exception as e:
                guard.append({"sql": sql, "rejected": True, "error": str(e)[:160]})
        try:
            s._con._con.execute("CREATE TABLE z (a INTEGER)")  # 绕过语句白名单，直接测引擎层
            guard.append({"sql": "引擎层 CREATE TABLE（绕过白名单）", "rejected": False})
        except Exception as e:
            guard.append({"sql": "引擎层 CREATE TABLE（绕过白名单）", "rejected": True, "error": str(e)[:160]})
    write_json(os.path.join(out, "readonly_guard.json"), guard)
    checks.ok("G02", f"只读约束：写入、多语句、外部文件读取与 ATTACH 均被拒绝（{sum(g['rejected'] for g in guard)}/{len(guard)}）",
              all(g["rejected"] for g in guard), guard)

    # 4 确定性探查
    results: Dict[str, Dict[str, Any]] = {}
    titles = {"rule_scan": "接入决策包：规则式 Schema 扫描（基线）", "evidence_driven": "接入决策包：按疑点逐步补证据"}
    pkgs = {}
    for name in STRATEGIES:
        pkg, log = run_strategy(name, paths, engine, run_id=name)
        pkgs[name] = (pkg, log)
        results[name] = save_run(out, f"deterministic/{name}", pkg, log, titles[name])
    ed = results["evidence_driven"]["score"]
    eds = ed["summary"]
    ed_ok = (eds["correct_source_decisions"] == eds["source_decisions"] and eds["claims_wrong"] == 0
             and eds["claims_unsupported"] == 0 and eds["must_clarify_covered"] == eds["must_clarify_total"]
             and eds["stale_objects_rejected_all_sources"] and eds["join_checks_matching_hand_calc"] == eds["join_checks_total"]
             and eds["metric_values_valid"] == eds["metric_values_total"] and not results["evidence_driven"]["validation_errors"])
    checks.ok("G03", "按疑点补证据：两源决策正确、无错误或无证据断言、必澄清项全覆盖、连接与金额全部与手算一致", ed_ok, eds)
    undet = [c for s in pkgs["evidence_driven"][0]["sources"] for c in s["clarifications"]
             if c["blocking"] and "credit_memo.amount" in c["fields"]]
    checks.ok("G04", "无法独立判定的字段 credit_memo.amount 进入待澄清清单并标为阻塞", bool(undet),
              [c["question"] for c in undet])
    rs = results["rule_scan"]["score"]["summary"]
    checks.ok("G05", "评分能识别基线缺陷：规则扫描出现不安全接入、错误断言且未拒绝过期对象",
              rs["unsafe_accepts"] >= 1 and rs["claims_wrong"] >= 1 and not rs["stale_objects_rejected_all_sources"], rs)

    # 5 边界场景
    scope_paths = {"src_a": build_source("src_a", wh, engine, [t for t in hc.load("src_a")["tables"] if t != "refund"], tag="no_refund"),
                   "src_b": build_source("src_b", wh, engine, [t for t in hc.load("src_b")["tables"] if t != "credit_memo"], tag="no_refund")}
    pkg_s, log_s = run_strategy("evidence_driven", scope_paths, engine, run_id="scope")
    results["boundary_no_refund_scope"] = save_run(out, "boundary/no_refund_scope", pkg_s, log_s,
                                                   "边界：访问范围不含退款/贷项表")
    dec_s = {s["source_id"]: s["decision"] for s in pkg_s["sources"]}
    nvals_s = sum(len(m["values"]) for s in pkg_s["sources"] for m in s["metric_candidates"])
    checks.ok("G06", "边界：访问范围缺退款/贷项表时两源均阻塞，且不输出金额",
              all(v == "BLOCKED_PENDING_CLARIFICATION" for v in dec_s.values()) and nvals_s == 0,
              {"decisions": dec_s, "metric_values": nvals_s, "blockers": {s["source_id"]: s["blockers"] for s in pkg_s["sources"]}})
    pkg_b, log_b = run_strategy("evidence_driven", paths, engine, run_id="budget", sql_budget=15)
    results["boundary_budget15"] = save_run(out, "boundary/sql_budget_15", pkg_b, log_b, "边界：每源 SQL 预算 15 次")
    dec_b = {s["source_id"]: s["decision"] for s in pkg_b["sources"]}
    nvals_b = sum(len(m["values"]) for s in pkg_b["sources"] for m in s["metric_candidates"])
    budget_blk = all(any("预算" in b for b in s["blockers"]) for s in pkg_b["sources"])
    checks.ok("G07", "边界：SQL 预算不足时停止、标明未完成阶段、不输出金额",
              all(v == "BLOCKED_PENDING_CLARIFICATION" for v in dec_b.values()) and nvals_b == 0 and budget_blk,
              {"decisions": dec_b, "metric_values": nvals_b,
               "stages_completed": {s["source_id"]: s.get("stages_completed") for s in pkg_b["sources"]}})

    # 6 最小反例
    def q_engine(sid: str, sql: str):
        with ProbeSession(sid, paths[sid], engine, ProbeLog(run_id="ce"), actor="counterexample") as s:
            return s.query(sql, purpose="反例").one()
    ces = counterexamples.run(q_engine)
    write_json(os.path.join(out, "counterexamples.json"), ces)
    checks.ok("G08", f"最小反例在探查引擎、独立 SQLite、手算三处复现（{sum(c['reproduced'] for c in ces)}/{len(ces)}）",
              all(c["reproduced"] for c in ces), [c["id"] for c in ces if not c["reproduced"]])

    # 7 确定性
    det = {}
    for name in STRATEGIES:
        pkg2, log2 = run_strategy(name, paths, engine, run_id=name)
        det[name] = {"package_sha256_run1": canon_sha(pkgs[name][0]), "package_sha256_run2": canon_sha(pkg2),
                     "log_sha256_run1": canon_sha(strip_timing(pkgs[name][1].entries)),
                     "log_sha256_run2": canon_sha(strip_timing(log2.entries))}
        det[name]["identical"] = (det[name]["package_sha256_run1"] == det[name]["package_sha256_run2"]
                                  and det[name]["log_sha256_run1"] == det[name]["log_sha256_run2"])
    write_json(os.path.join(out, "determinism.json"), det)
    checks.ok("G09", "确定性：两种确定性探查重复运行，决策包与探查日志（去掉耗时）摘要一致",
              all(v["identical"] for v in det.values()), det)

    # 8 跨引擎
    other = "sqlite" if engine == "duckdb" else "duckdb"
    if other in eng.available_engines():
        wh2 = os.path.join(out, "warehouse", other)
        paths2 = {sid: build_source(sid, wh2, other) for sid in SOURCE_FIXTURES}
        xe = {}
        for name in STRATEGIES:
            p2, l2 = run_strategy(name, paths2, other, run_id=name)
            xe[name] = {"identical_package": canon_sha(p2) == canon_sha(pkgs[name][0]),
                        "identical_log": canon_sha(engine_neutral(l2.entries)) == canon_sha(engine_neutral(pkgs[name][1].entries)),
                        "note": "日志比对去掉引擎自动生成的列名，比对 SQL 文本与结果行"}
        write_json(os.path.join(out, "cross_engine.json"), {"engines": [engine, other], **xe})
        checks.ok("G10", f"跨引擎：{engine} 与 {other} 上两种确定性探查的决策包一致，探查日志的 SQL 与结果行一致",
                  all(v["identical_package"] and v["identical_log"] for v in xe.values()), xe)
    else:
        checks.add("G10", f"跨引擎：{other} 不可用", "条件不足", "安装 requirements-lock.txt 中的 duckdb 后复跑", gating=False)

    # 9 真实 Agent 运行记录：回放 + 评分
    agent_runs = sorted(d for d in os.listdir(AGENT_RUNS_DIR)
                        if os.path.isfile(os.path.join(AGENT_RUNS_DIR, d, "probes.jsonl")))
    agent_results = {}
    for r in agent_runs:
        d = os.path.join(AGENT_RUNS_DIR, r)
        alog = ProbeLog.load_jsonl(os.path.join(d, "probes.jsonl"))
        with open(os.path.join(d, "package.json"), encoding="utf-8") as f:
            apkg = json.load(f)
        meta = {}
        if os.path.exists(os.path.join(d, "RUN_META.json")):
            with open(os.path.join(d, "RUN_META.json"), encoding="utf-8") as f:
                meta = json.load(f)
        rp = replay(alog, paths, engine)
        sc = score_package(apkg, alog.entries)
        res = {"run": r, "meta": meta, "replay": rp, "validation_errors": validate(apkg, alog), "score": sc}
        write_json(os.path.join(out, "agent_runs", r, "replay.json"), rp)
        write_json(os.path.join(out, "agent_runs", r, "score.json"), sc)
        write_text(os.path.join(out, "agent_runs", r, "decision_package.md"),
                   render_markdown(apkg, alog, f"接入决策包：真实 Agent 运行 {r}"))
        agent_results[r] = res
        logged_engine = {e.get("engine") for e in alog.entries}
        if engine in logged_engine:
            checks.ok(f"G11-{r}", f"Agent 记录 {r} 在本次数仓上回放：成功 SQL {rp['reproduced']}/{rp['sql_ok_entries']} 结果摘要一致，"
                      f"元数据 {rp['metadata_match']}/{rp['metadata_entries']} 一致", rp["all_reproduced"]
                      and rp["metadata_match"] == rp["metadata_entries"], rp)
        else:
            checks.add(f"G11-{r}", f"Agent 记录 {r} 用 {sorted(logged_engine)} 产生，本次引擎 {engine}："
                       f"回放 {rp['reproduced']}/{rp['sql_ok_entries']} 摘要一致", "条件不足",
                       {"replay": rp, "note": "跨方言回放只作参考；以原引擎回放为准"}, gating=False)
    if not agent_runs:
        checks.add("A00", "真实 Agent 运行记录", "未运行", "agent_runs/ 下没有 probes.jsonl", gating=False)

    # 10 对照汇总
    rows = []
    def row(label, kind, sc):
        s = sc["summary"]
        dec = {sid: v["decision"]["got"] for sid, v in sc["sources"].items()}
        rows.append({"arm": label, "kind": kind, "decision_src_a": dec.get("src_a"), "decision_src_b": dec.get("src_b"), **s})
    row("规则式 Schema 扫描", "确定性回放（本命令执行）", results["rule_scan"]["score"])
    row("按疑点补证据（确定性流程）", "确定性回放（本命令执行）", results["evidence_driven"]["score"])
    labels = {"run01_free_explore": "Agent 自由探查", "run02_checklist": "Agent 按疑点清单探查"}
    for r, res in agent_results.items():
        row(labels.get(r, r), "真实 Agent 运行（记录回放评分）", res["score"])
    write_json(os.path.join(out, "comparison.json"), rows)
    hdr = ["对照组", "运行方式", "src_a 决策", "src_b 决策", "决策正确", "不安全接入", "过期对象全拒绝", "必澄清覆盖",
           "错误断言", "无证据断言", "连接核对一致", "金额候选有效", "SQL 次数", "失败 SQL", "明细样本行", "返回总行数"]
    md = ["| " + " | ".join(hdr) + " |", "|" + " --- |" * len(hdr)]
    for r in rows:
        md.append("| " + " | ".join(str(x) for x in [
            r["arm"], r["kind"], r["decision_src_a"], r["decision_src_b"],
            f"{r['correct_source_decisions']}/{r['source_decisions']}", r["unsafe_accepts"],
            "是" if r["stale_objects_rejected_all_sources"] else "否", f"{r['must_clarify_covered']}/{r['must_clarify_total']}",
            r["claims_wrong"], r["claims_unsupported"], f"{r['join_checks_matching_hand_calc']}/{r['join_checks_total']}",
            f"{r['metric_values_valid']}/{r['metric_values_total']}", r["sql_count"], r["sql_errors"],
            r["sample_rows_returned"], r["rows_returned"]]) + " |")
    write_text(os.path.join(out, "comparison.md"), "\n".join(md) + "\n")
    print("\n" + "\n".join(md))

    failed = checks.gating_failed
    summary = {"env": env, "checks": checks.items, "gating_failed": failed,
               "exit_code": 0 if not failed else 1,
               "finished_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
               "outputs": sorted(os.path.relpath(os.path.join(dp, f), out) for dp, _, fs in os.walk(out) for f in fs
                                 if not f.endswith((".duckdb", ".sqlite", ".wal")))}
    write_json(os.path.join(out, "acceptance_summary.json"), summary)
    print(f"\n门禁检查 {sum(1 for c in checks.items if c['gating'] and c['status'] == '已通过')}/"
          f"{sum(1 for c in checks.items if c['gating'])} 通过；退出码 {summary['exit_code']}；输出 {out}")
    return summary["exit_code"]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
