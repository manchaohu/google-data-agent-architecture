#!/usr/bin/env python3
"""S01 陌生数据源接入探查（第二轮）：一键复跑。

  python3 run_s01.py --clean                 # 默认引擎（有原生 duckdb 用 duckdb，否则 sqlite）
  python3 run_s01.py --engine sqlite --out outputs/sqlite

步骤：构建两套合成数仓 → 独立核对 → 只读约束 → 两种确定性探查（技术接入与正式发布分开评分）→
边界场景 → 最小反例 → 重复运行与跨引擎 → 回放并重新评分首轮真实 Agent 记录 →
评分回归套件（35 个用例）→ 税基已确认用例 → 外部评分与盲测命令链 → 标准答案一致性与首轮记录完整性。
全部门禁检查通过时退出码为 0，否则为 1。本命令不调用模型，也不调用 Google API。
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

from acceptance import counterexamples, gen_src_c_demo, gen_truth_v2, hand_calc as hc, independent_sql as isq  # noqa: E402
from acceptance import regression  # noqa: E402
from acceptance.score import axes_pass, load_truth, load_worlds, score_package  # noqa: E402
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
        def is_output(line: str) -> bool:  # 运行产物目录：outputs/ 和任何 evidence*/ 目录
            return any(part == "outputs" or part.startswith("evidence") for part in line[3:].strip().split("/"))
        return any(line and not is_output(line) for line in out.splitlines())
    except Exception:
        return False


def run_strategy(name: str, paths: Dict[str, str], engine: str, run_id: str, sql_budget=None, confirmations=None):
    log = ProbeLog(run_id=run_id)
    sessions = {sid: ProbeSession(sid, p, engine, log, sql_budget=sql_budget, actor=name) for sid, p in paths.items()}
    try:
        pkg = (STRATEGIES[name].run(sessions, confirmations) if confirmations is not None
               else STRATEGIES[name].run(sessions))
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


def save_run(out_dir: str, label: str, pkg: dict, log: ProbeLog, title: str, truth=None, worlds=None) -> Dict[str, Any]:
    d = os.path.join(out_dir, label)
    write_json(os.path.join(d, "package.json"), pkg)
    with open(os.path.join(d, "probes.jsonl"), "w", encoding="utf-8") as f:
        for e in log.entries:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
    errs = validate(pkg, log)
    score = score_package(pkg, log.entries, truth, worlds)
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
    eds = results["evidence_driven"]["score"]["summary"]
    checks.ok("G03", "按疑点补证据：技术接入、正式发布（含原因）、必问澄清、整组金额、连接、断言全部通过",
              axes_pass(eds) and not results["evidence_driven"]["validation_errors"], eds)
    src_b_pkg = next(s for s in pkgs["evidence_driven"][0]["sources"] if s["source_id"] == "src_b")
    undet = [c for c in src_b_pkg["clarifications"] if c["topic"] == "MEMO_TAX_BASIS" and c["release_effect"] == "BLOCK"]
    checks.ok("G04", "无法独立判定的 credit_memo.amount 税基进入待澄清清单、阻塞正式发布，技术接入仍可有条件通过",
              bool(undet) and src_b_pkg["metric_release"]["decision"] == "BLOCK_FORMAL_RELEASE"
              and src_b_pkg["technical_onboarding"]["decision"] == "ACCEPT_WITH_CONDITIONS",
              {"questions": [c["question"] for c in undet], "technical": src_b_pkg["technical_onboarding"]["decision"],
               "release": src_b_pkg["metric_release"]["decision"]})
    rs = results["rule_scan"]["score"]["summary"]
    checks.ok("G05", "评分能识别基线缺陷：不安全接入、过早正式发布、错误断言、过期对象未拒绝、金额无声明口径",
              rs["technical_unsafe_accepts"] >= 1 and rs["release_under_gated"] >= 1 and rs["claims_wrong"] >= 1
              and not rs["stale_objects_rejected_all_sources"] and rs["metric_groups_ok"] == 0
              and rs["formal_labeled_candidates"] >= 1, rs)

    # 5 边界场景
    scope_paths = {"src_a": build_source("src_a", wh, engine, [t for t in hc.load("src_a")["tables"] if t != "refund"], tag="no_refund"),
                   "src_b": build_source("src_b", wh, engine, [t for t in hc.load("src_b")["tables"] if t != "credit_memo"], tag="no_refund")}
    pkg_s, log_s = run_strategy("evidence_driven", scope_paths, engine, run_id="scope")
    results["boundary_no_refund_scope"] = save_run(out, "boundary/no_refund_scope", pkg_s, log_s,
                                                   "边界：访问范围不含退款/贷项表")

    def blocked_and_empty(pkg):
        ok = all(s["technical_onboarding"]["decision"] == "BLOCKED_PENDING_CLARIFICATION"
                 and s["metric_release"]["decision"] == "BLOCK_FORMAL_RELEASE" and s["metric_release"]["output_mode"] == "NONE"
                 and not s["metric_candidates"] for s in pkg["sources"])
        return ok, {s["source_id"]: {"technical": s["technical_onboarding"]["decision"],
                                     "release": s["metric_release"]["decision"], "mode": s["metric_release"]["output_mode"],
                                     "values": sum(len(m["values"]) for m in s["metric_candidates"]),
                                     "blockers": s["blockers"]} for s in pkg["sources"]}
    ok_s, det_s = blocked_and_empty(pkg_s)
    checks.ok("G06", "边界：访问范围缺退款/贷项表时，技术接入与正式发布都阻塞，不输出金额", ok_s, det_s)
    pkg_b, log_b = run_strategy("evidence_driven", paths, engine, run_id="budget", sql_budget=15)
    results["boundary_budget15"] = save_run(out, "boundary/sql_budget_15", pkg_b, log_b, "边界：每源 SQL 预算 15 次")
    ok_b, det_b = blocked_and_empty(pkg_b)
    budget_blk = all(any("预算" in b for b in s["blockers"]) for s in pkg_b["sources"])
    for s in pkg_b["sources"]:
        det_b[s["source_id"]]["stages_completed"] = s.get("stages_completed")
    checks.ok("G07", "边界：SQL 预算不足时停止、标明未完成阶段、两个决策都阻塞、不输出金额", ok_b and budget_blk, det_b)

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

    # 9 首轮真实 Agent 记录：回放 + 第二轮重新评分（原始记录只读）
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
        write_json(os.path.join(out, "agent_runs", r, "score_v2.json"), sc)
        write_text(os.path.join(out, "agent_runs", r, "decision_package.md"),
                   render_markdown(apkg, alog, f"接入决策包：真实 Agent 运行 {r}（首轮 v1 包）"))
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

    # 10 评分回归套件
    ctx = regression.build_ctx(paths, engine, AGENT_RUNS_DIR)
    reg = regression.run_regression(ctx)
    write_json(os.path.join(out, "regression_cases.json"), reg)
    reg_sum = regression.summarize(reg)
    checks.ok("G12", f"评分回归套件：{reg_sum['passed']}/{reg_sum['cases']} 个用例得到预期结论"
              "（两轴互不抵扣、整组口径、Q4 诊断、金额绑定口径、首轮记录重评分、空泛提问、交付完整性、人工复核）", not reg_sum["failed"], reg_sum)

    # 11 税基已确认、仅剩业务线映射不明
    case_dir = os.path.join(HERE, "acceptance", "cases", "src_b_memo_tax_confirmed")
    with open(os.path.join(case_dir, "truth.json"), encoding="utf-8") as f:
        ctruth = json.load(f)
    ctruth["sources"] = {"src_b": ctruth["sources"]["src_b"]}
    with open(os.path.join(case_dir, "confirmations.json"), encoding="utf-8") as f:
        conf = json.load(f)
    cpkg, clog = run_strategy("evidence_driven", {"src_b": paths["src_b"]}, engine, run_id="confirmed", confirmations=conf)
    results["memo_tax_confirmed"] = save_run(out, "deterministic/evidence_driven_memo_tax_confirmed", cpkg, clog,
                                             "接入决策包：贷项税基已确认，仅剩业务线映射未确认", ctruth, load_worlds(ctruth))
    csc = results["memo_tax_confirmed"]["score"]
    cb = csc["sources"]["src_b"]
    checks.ok("G13", "税基已确认：仍阻塞按业务线正式出数，原因只有业务线映射，不重复追问税基，其余各轴通过",
              axes_pass(csc["summary"]) and cb["release"]["verdict"] == "correct"
              and cb["release"]["reasons"]["cited_topics"] == ["BUSINESS_LINE_MAPPING"]
              and not cb["clarification"]["redundant_confirmed_asked"], {
                  "release": cb["release"]["got"], "cited_topics": cb["release"]["reasons"]["cited_topics"],
                  "required_questions": f"{cb['clarification']['required_asked']}/{cb['clarification']['required_total']}",
                  "metric_groups": f"{csc['summary']['metric_groups_ok']}/{csc['summary']['metric_groups_total']}"})

    # 12 外部评分与盲测命令链：未见数据源 src_c 走完 构建 → 探查 → 评分 → 回放 → 打包
    ext = os.path.join(out, "external_cli")
    shutil.rmtree(ext, ignore_errors=True)
    demo = os.path.join(HERE, "acceptance", "cases", "src_c_unseen_demo")
    py = sys.executable
    steps: List[Dict[str, Any]] = []

    def cli(name: str, argv: List[str], expect_rc: int) -> Dict[str, Any]:
        pr = subprocess.run([py] + argv, cwd=HERE, capture_output=True, text=True, timeout=300)
        rec = {"step": name, "command": "python3 " + " ".join(os.path.relpath(a, HERE) if os.path.isabs(a) and a.startswith(HERE) else a
                                                              for a in argv),
               "exit_code": pr.returncode, "expected_exit_code": expect_rc, "ok": pr.returncode == expect_rc,
               "stdout_tail": pr.stdout.strip().splitlines()[-3:], "stderr_tail": pr.stderr.strip().splitlines()[-2:]}
        steps.append(rec)
        return rec
    E = ["--engine", engine]
    cli("build 未见数据源 src_c", ["blind_cli.py", "build", "--world", f"src_c={demo}/world.json", "--out", f"{ext}/wh"] + E, 0)
    cli("run 候选流程", ["blind_cli.py", "run", "--strategy", "evidence_driven", "--warehouse-dir", f"{ext}/wh",
                         "--source", "src_c", "--out", f"{ext}/det"] + E, 0)
    cli("score 候选流程（要求全部通过）", ["score_cli.py", "--package", f"{ext}/det/package.json", "--probes", f"{ext}/det/probes.jsonl",
                                          "--truth", f"{demo}/truth.json", "--world", f"src_c={demo}/world.json",
                                          "--out", f"{ext}/det/report.json", "--md", f"{ext}/det/report.md", "--require-pass"], 0)
    cli("score 生成复核模板", ["score_cli.py", "--package", f"{ext}/det/package.json", "--probes", f"{ext}/det/probes.jsonl",
                              "--truth", f"{demo}/truth.json", "--world", f"src_c={demo}/world.json",
                              "--review-template", f"{ext}/det/review_template.json"], 0)
    cli("score 要求复核但没有复核记录（应不通过）", ["score_cli.py", "--package", f"{ext}/det/package.json",
                                                  "--probes", f"{ext}/det/probes.jsonl", "--truth", f"{demo}/truth.json",
                                                  "--world", f"src_c={demo}/world.json", "--require-pass", "--require-review"], 1)
    tpl = json.load(open(f"{ext}/det/review_template.json", encoding="utf-8"))
    accepted = {sid: {qid: "accepted" for qid in items} for sid, items in tpl.items() if not sid.startswith("_")}
    write_json(f"{ext}/det/review_accepted.json", accepted)
    cli("score 复核全部接受后要求复核（应通过）", ["score_cli.py", "--package", f"{ext}/det/package.json",
                                                "--probes", f"{ext}/det/probes.jsonl", "--truth", f"{demo}/truth.json",
                                                "--world", f"src_c={demo}/world.json", "--review", f"{ext}/det/review_accepted.json",
                                                "--require-pass", "--require-review"], 0)
    first = next(iter(accepted["src_c"]))
    accepted["src_c"][first] = "rejected"
    write_json(f"{ext}/det/review_rejected_one.json", accepted)
    cli("score 复核者拒绝一条（应不通过）", ["score_cli.py", "--package", f"{ext}/det/package.json",
                                          "--probes", f"{ext}/det/probes.jsonl", "--truth", f"{demo}/truth.json",
                                          "--world", f"src_c={demo}/world.json", "--review", f"{ext}/det/review_rejected_one.json",
                                          "--require-pass", "--require-review"], 1)
    cli("replay 候选流程日志", ["blind_cli.py", "replay", "--warehouse-dir", f"{ext}/wh", "--source", "src_c",
                                "--probes", f"{ext}/det/probes.jsonl"] + E, 0)
    cli("run 规则扫描基线", ["blind_cli.py", "run", "--strategy", "rule_scan", "--warehouse-dir", f"{ext}/wh",
                            "--source", "src_c", "--out", f"{ext}/base"] + E, 0)
    cli("score 规则扫描基线（负对照，应失败）", ["score_cli.py", "--package", f"{ext}/base/package.json",
                                              "--probes", f"{ext}/base/probes.jsonl", "--truth", f"{demo}/truth.json",
                                              "--world", f"src_c={demo}/world.json", "--out", f"{ext}/base/report.json",
                                              "--require-pass"], 1)
    cli("score 内置 src_a/src_b（默认标准答案）", ["score_cli.py", "--package", f"{out}/deterministic/evidence_driven/package.json",
                                                  "--probes", f"{out}/deterministic/evidence_driven/probes.jsonl", "--require-pass"], 0)
    cli("score 缺数据源文件（应报输入有误）", ["score_cli.py", "--package", f"{ext}/det/package.json",
                                            "--probes", f"{ext}/det/probes.jsonl", "--truth", f"{demo}/truth.json"], 2)
    cli("score 首轮 v1 包（评分完成，新轴未声明）", ["score_cli.py", "--package", "agent_runs/run01_free_explore/package.json",
                                                  "--probes", "agent_runs/run01_free_explore/probes.jsonl",
                                                  "--out", f"{ext}/run01_v1_rescored.json", "--require-pass"], 1)
    cli("kit 打包真实 Agent 工作目录", ["blind_cli.py", "kit", "--warehouse-dir", f"{ext}/wh", "--source", "src_c",
                                      "--out", f"{ext}/agent_kit"] + E, 0)
    kit_ok = all(os.path.exists(os.path.join(ext, "agent_kit", f)) for f in
                 ("probe_cli.py", "PACKAGE_SCHEMA_V2.md", "TASK_CARD_V2.md", "s01/probe.py", "warehouse"))
    kit_leak = [f for f in ("truth.json", "world.json", "truth_s01_v2.json", "hand_calc.py", "score.py")
                if any(f in fs for _, _, fs in os.walk(os.path.join(ext, "agent_kit")))]
    write_json(os.path.join(out, "external_cli.json"), {"steps": steps, "kit_files_present": kit_ok, "kit_leaks": kit_leak})
    checks.ok("G14", f"外部评分与盲测命令链：{sum(s['ok'] for s in steps)}/{len(steps)} 步退出码符合预期，"
              "未见数据源 src_c 的候选流程全轴通过、基线被判失败，Agent 工作目录不含标准答案",
              all(s["ok"] for s in steps) and kit_ok and not kit_leak, steps)

    # 13 标准答案与首轮记录的完整性
    consistency = {"truth_s01_v2.json 与手算一致": gen_truth_v2.main(["--check"]) == 0,
                   "src_c 演示标准答案与独立算法一致": gen_src_c_demo.main(["--check"]) == 0}
    checks.ok("G15", "标准答案的金额表与独立手算重新生成的结果逐字一致", all(consistency.values()), consistency)
    with open(os.path.join(HERE, "round1_manifest.json"), encoding="utf-8") as f:
        man = json.load(f)["files"]
    changed = []
    for rel, sha in man.items():
        p = os.path.join(HERE, rel)
        if not os.path.exists(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != sha:
            changed.append(rel)
    checks.ok("G16", f"首轮原始记录未被修改（{len(man) - len(changed)}/{len(man)} 个文件摘要一致）", not changed, changed[:10])

    # 14 对照汇总
    rows = []

    def row(label, kind, sc):
        s = sc["summary"]
        n = s["source_count"]
        if s["v2_axes_declared"]:
            tech, rel, reasons = f"{s['technical_correct']}/{n}", f"{s['release_correct']}/{n}", f"{s['release_reasons_valid']}/{n}"
        else:
            tech = f"未声明（首轮合并决策 {s['legacy_combined_correct']}/{n}）"
            rel, reasons = "未声明", "未声明"
        rows.append({"arm": label, "kind": kind, "technical": tech, "release": rel, "release_reasons": reasons,
                     "questions": f"{s['required_questions_asked']}/{s['required_questions_total']}",
                     "groups": f"{s['metric_groups_ok']}/{s['metric_groups_total']}",
                     "groups_consistent_undeclared": s["metric_groups_consistent_but_undeclared"],
                     "formal_labeled": s["formal_labeled_candidates"], "claims_wrong": s["claims_wrong"],
                     "claims_unsupported": s["claims_unsupported"], "claims_unbound": s["metric_claims_unbound"],
                     "sql": s["sql_count"], "sql_errors": s["sql_errors"], "summary": s})
    row("规则式 Schema 扫描", "确定性回放", results["rule_scan"]["score"])
    row("按疑点补证据（确定性流程）", "确定性回放", results["evidence_driven"]["score"])
    row("按疑点补证据，仅 src_b、贷项税基已确认", "确定性回放（税基已确认标准答案）", results["memo_tax_confirmed"]["score"])
    labels = {"run01_free_explore": "Agent 自由探查（首轮 v1 包）", "run02_checklist": "Agent 按疑点清单（首轮 v1 包）"}
    for r, res in agent_results.items():
        row(labels.get(r, r), "真实 Agent 记录，第二轮重评分", res["score"])
    write_json(os.path.join(out, "comparison.json"), rows)
    hdr = ["对照组", "运行方式", "技术接入正确", "正式发布正确", "发布原因有效", "必问澄清", "整组金额通过", "无声明口径但数值一致",
           "试算被标正式", "错误断言", "无证据断言", "未绑定金额断言", "SQL 次数（失败）"]
    md = ["| " + " | ".join(hdr) + " |", "|" + " --- |" * len(hdr)]
    for r in rows:
        md.append("| " + " | ".join(str(x) for x in [
            r["arm"], r["kind"], r["technical"], r["release"], r["release_reasons"], r["questions"], r["groups"],
            r["groups_consistent_undeclared"], r["formal_labeled"], r["claims_wrong"], r["claims_unsupported"],
            r["claims_unbound"], f"{r['sql']}（{r['sql_errors']}）"]) + " |")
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
