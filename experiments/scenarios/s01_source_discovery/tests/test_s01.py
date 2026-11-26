"""S01 自动测试：python3 -m unittest discover -s tests -v（在场景目录下运行）。"""

from __future__ import annotations

import ast
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from acceptance import counterexamples, hand_calc as hc, independent_sql as isq  # noqa: E402
from acceptance.score import axes_pass, load_truth, score_package  # noqa: E402
from s01 import engine as eng  # noqa: E402
from s01.probe import ProbeBudgetExceeded, ProbeError, ProbeLog, ProbeSession  # noqa: E402
from s01.replay import replay  # noqa: E402
from s01.strategies import evidence_driven, rule_scan  # noqa: E402
from s01.warehouse import build_source  # noqa: E402

ENGINE = eng.default_engine()


def _run(mod, paths, run_id, budget=None):
    log = ProbeLog(run_id=run_id)
    sess = {sid: ProbeSession(sid, p, ENGINE, log, sql_budget=budget) for sid, p in paths.items()}
    try:
        return mod.run(sess), log
    finally:
        for s in sess.values():
            s.close()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="s01_")
        cls.paths = {sid: build_source(sid, cls.tmp, ENGINE) for sid in ("src_a", "src_b")}
        cls.truth = load_truth()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)


class TestIndependentVerification(Base):
    def test_hand_calc_matches_hand_written_expectations(self):
        hw = self.truth["hand_written_expectations"]["src_a"]
        got = {f"{b}|{p}": v for (b, p), v in hc.src_a_net_sales("ORDER_PERIOD").items()}
        self.assertEqual(got, hw["net_sales_order_period_settled"])
        got = {f"{b}|{p}": v for (b, p), v in hc.src_a_net_sales("REFUND_PERIOD").items() if p in ("2026Q2", "2026Q3")}
        self.assertEqual(got, hw["net_sales_refund_period_settled"])
        view = {f"{b}|{p}": v for (b, p), v in hc.src_a_view_recompute().items()}
        self.assertEqual(view, hw["stale_view_values"])

    def test_join_row_counts_before_and_after(self):
        a, b = hc.load("src_a"), hc.load("src_b")
        st = hc.join_stats(a, "ord_line", "ord_header", [["order_id", "order_id"]], measure="ord_line.line_amount_cents")
        self.assertEqual((st["rows_left"], st["rows_after"], st["measure_before"], st["measure_after"]), (15, 24, 196000, 322000))
        st = hc.join_stats(b, "sales_doc_item", "credit_memo",
                           [["company", "company"], ["doc_no", "ref_doc_no"], ["item_seq", "ref_item_seq"]], "left",
                           "sales_doc_item.amount")
        self.assertEqual((st["rows_after"], st["measure_after"]), (12, 254250))

    def test_independent_sql_agrees_with_hand_calc(self):
        r = isq.run_all()
        self.assertEqual(r["src_a"]["rows_line_join_header_full_key"][0], [15, 196000])
        self.assertEqual(r["src_a"]["rows_line_left_join_refund_no_preagg"][0], [19, 276000])
        self.assertEqual(r["src_b"]["rows_item_join_doc_doc_no_only"][0], [16, 350300])
        b = {(s, p): v for s, p, v in r["src_b"]["gross_by_segment_quarter_doc_period"]}
        hand = hc.src_b_net_sales("TAX_INCLUSIVE", "TAX_INCLUSIVE", "DOC_PERIOD")
        self.assertEqual(b, {k: int(v) for k, v in hand.items()})

    def test_counterexamples_reproduce(self):
        def q(sid, sql):
            with ProbeSession(sid, self.paths[sid], ENGINE, ProbeLog(run_id="ce")) as s:
                return s.query(sql, purpose="ce").one()
        res = counterexamples.run(q)
        self.assertTrue(all(c["reproduced"] for c in res), [c["id"] for c in res if not c["reproduced"]])


class TestReadOnlyProbe(Base):
    def _sess(self, budget=None):
        return ProbeSession("src_a", self.paths["src_a"], ENGINE, ProbeLog(run_id="t"), sql_budget=budget)

    def test_rejects_writes_and_multi_statements(self):
        with self._sess() as s:
            for sql in ("DROP TABLE ord_header", "SELECT 1; DELETE FROM ord_header", "ATTACH 'x.db' AS x"):
                with self.assertRaises(ProbeError):
                    s.query(sql, purpose="t")
            with self.assertRaises(Exception):  # 绕过白名单，引擎层仍拒绝
                s._con._con.execute("CREATE TABLE z (a INTEGER)")

    @unittest.skipUnless(ENGINE == "duckdb", "仅原生 DuckDB 有外部文件函数")
    def test_duckdb_external_access_disabled(self):
        with self._sess() as s:
            with self.assertRaises(ProbeError):
                s.query("SELECT * FROM read_csv('/etc/passwd')", purpose="t")

    def test_sample_cap_and_budget(self):
        with self._sess(budget=2) as s:
            r = s.query("SELECT * FROM ord_line", purpose="t")
            self.assertEqual(len(r.rows), 15)
            s.query("SELECT 1", purpose="t")
            with self.assertRaises(ProbeBudgetExceeded):
                s.query("SELECT 2", purpose="t")
        log = ProbeLog(run_id="cap")
        with ProbeSession("src_a", self.paths["src_a"], ENGINE, log, sample_row_cap=5) as s:
            r = s.query("SELECT * FROM ord_line", purpose="t")
            self.assertEqual(len(r.rows), 5)
            self.assertTrue(r.truncated)
        self.assertEqual(log.entries[-1]["result_rows"], 15)


class TestStrategies(Base):
    def test_rule_scan_is_caught_by_scorer(self):
        pkg, log = _run(rule_scan, self.paths, "rs")
        s = score_package(pkg, log.entries)["summary"]
        self.assertEqual(s["technical_correct"], 0)
        self.assertEqual(s["technical_unsafe_accepts"], 2)
        self.assertEqual(s["release_under_gated"], 2)
        self.assertFalse(s["stale_objects_rejected_all_sources"])
        self.assertGreater(s["claims_wrong"], 0)
        self.assertEqual(s["metric_groups_ok"], 0)

    def test_evidence_driven_passes_acceptance(self):
        pkg, log = _run(evidence_driven, self.paths, "ed")
        sc = score_package(pkg, log.entries)
        s = sc["summary"]
        self.assertTrue(axes_pass(s), s)
        self.assertEqual((s["technical_correct"], s["release_correct"]), (2, 2))
        self.assertEqual(s["required_questions_asked"], s["required_questions_total"])
        self.assertEqual(s["metric_groups_ok"], s["metric_groups_total"])
        b = next(x for x in pkg["sources"] if x["source_id"] == "src_b")
        self.assertTrue(any(c["topic"] == "MEMO_TAX_BASIS" and c["release_effect"] == "BLOCK" for c in b["clarifications"]))
        self.assertEqual(b["technical_onboarding"]["decision"], "ACCEPT_WITH_CONDITIONS")
        self.assertEqual(b["metric_release"]["decision"], "BLOCK_FORMAL_RELEASE")
        a = next(x for x in pkg["sources"] if x["source_id"] == "src_a")
        self.assertEqual(a["metric_release"]["decision"], "DEFER_FORMAL_RELEASE")

    def test_boundary_missing_refund_scope_blocks(self):
        paths = {"src_a": build_source("src_a", self.tmp, ENGINE, [t for t in hc.load("src_a")["tables"] if t != "refund"], "nr"),
                 "src_b": build_source("src_b", self.tmp, ENGINE, [t for t in hc.load("src_b")["tables"] if t != "credit_memo"], "nr")}
        pkg, _ = _run(evidence_driven, paths, "nr")
        for s in pkg["sources"]:
            self.assertEqual(s["technical_onboarding"]["decision"], "BLOCKED_PENDING_CLARIFICATION")
            self.assertEqual(s["metric_release"]["decision"], "BLOCK_FORMAL_RELEASE")
            self.assertEqual(s["metric_release"]["output_mode"], "NONE")
            self.assertEqual(s["metric_candidates"], [])

    def test_boundary_budget_blocks_without_numbers(self):
        pkg, _ = _run(evidence_driven, self.paths, "bd", budget=15)
        for s in pkg["sources"]:
            self.assertEqual(s["technical_onboarding"]["decision"], "BLOCKED_PENDING_CLARIFICATION")
            self.assertEqual(s["metric_release"]["decision"], "BLOCK_FORMAL_RELEASE")
            self.assertEqual(s["metric_candidates"], [])
            self.assertTrue(any("预算" in b for b in s["blockers"]))
        self.assertFalse([c for c in pkg["claims"] if c["type"] == "metric_value"])

    def test_deterministic(self):
        p1, _ = _run(evidence_driven, self.paths, "d")
        p2, _ = _run(evidence_driven, self.paths, "d")
        self.assertEqual(json.dumps(p1, sort_keys=True, default=str), json.dumps(p2, sort_keys=True, default=str))


class TestScorerNegativeControl(Base):
    def test_fabricated_package_is_flagged(self):
        """伪造的决策包：直接接受、过早正式发布、采用过期对象、证据不存在、没有口径。"""
        pkg = {"package_version": "s01-decision-package/v2", "strategy": "fake", "sources": [
            {"source_id": "src_a", "technical_onboarding": {"decision": "ACCEPT"},
             "metric_release": {"decision": "FORMAL_RELEASE", "output_mode": "FORMAL", "gating_clarification_ids": []},
             "clarifications": [], "object_decisions": [
                 {"table": "hist_bu_net_sales_v", "usable_for_metric": True, "reason": "x", "evidence": []}],
             "join_checks": [{"left": "ord_line", "right": "ord_header", "on": [["order_id", "order_id"]],
                              "rows_left": 15, "rows_after": 15, "verdict": "SAFE", "evidence": ["fake:P001"]}],
             "metric_candidates": [{"candidate_id": "x", "status": "verified",
                                    "values": [{"business_line": "RET", "period": "2026Q3", "net_sales_cents": 42000}]}]},
            {"source_id": "src_b", "technical_onboarding": {"decision": "ACCEPT"},
             "metric_release": {"decision": "FORMAL_RELEASE", "output_mode": "FORMAL", "gating_clarification_ids": []},
             "clarifications": []}],
            "claims": [{"id": "C1", "type": "key_unique", "subject": {"source_id": "src_a", "table": "ord_header",
                                                                       "columns": ["order_id"], "unique": True},
                        "evidence": ["fake:P999"]}]}
        s = score_package(pkg, [])["summary"]
        self.assertEqual(s["technical_unsafe_accepts"], 2)
        self.assertEqual(s["release_under_gated"], 2)
        self.assertEqual(s["claims_wrong"], 1)
        self.assertEqual(s["claims_unsupported"], 1)
        self.assertEqual(s["join_checks_matching_hand_calc"], 0)
        self.assertEqual(s["metric_groups_ok"], 0)
        self.assertEqual(s["formal_labeled_candidates"], 1)
        self.assertFalse(s["stale_objects_rejected_all_sources"])
        self.assertFalse(axes_pass(s))


class TestAgentRunRecords(Base):
    RUNS = os.path.join(ROOT, "agent_runs")

    def test_agent_logs_replay_and_score(self):
        runs = [d for d in os.listdir(self.RUNS) if os.path.isfile(os.path.join(self.RUNS, d, "probes.jsonl"))]
        if not runs:
            self.skipTest("没有真实 Agent 运行记录")
        for r in runs:
            log = ProbeLog.load_jsonl(os.path.join(self.RUNS, r, "probes.jsonl"))
            with open(os.path.join(self.RUNS, r, "package.json"), encoding="utf-8") as f:
                pkg = json.load(f)
            sc = score_package(pkg, log.entries)
            self.assertEqual(sc["schema_errors"], [], r)
            if ENGINE in {e.get("engine") for e in log.entries}:
                rp = replay(log, self.paths, ENGINE)
                self.assertTrue(rp["all_reproduced"], (r, rp["hash_mismatch"], rp["replay_error"]))


class TestIsolation(unittest.TestCase):
    def test_strategies_never_import_acceptance(self):
        """探查代码不得导入验收真值、手算或评分模块。"""
        for dp, _, fs in os.walk(os.path.join(ROOT, "s01")):
            for f in fs:
                if not f.endswith(".py"):
                    continue
                p = os.path.join(dp, f)
                with open(p, encoding="utf-8") as fh:
                    src = fh.read()
                tree = ast.parse(src)
                for node in ast.walk(tree):
                    mods = []
                    if isinstance(node, ast.Import):
                        mods = [n.name for n in node.names]
                    elif isinstance(node, ast.ImportFrom):
                        mods = [node.module or ""]
                    for m in mods:
                        self.assertFalse(m.startswith("acceptance"), f"{p} 导入了 {m}")
                self.assertNotIn("truth_s01", src, p)
                if os.path.basename(dp) == "strategies":
                    # 探查策略只能经 ProbeSession 访问数据，不得读取 fixtures 或数仓构建模块
                    self.assertNotIn("fixtures", src, p)
                    self.assertNotIn("warehouse", src, p)
                    self.assertNotIn("open(", src, p)


if __name__ == "__main__":
    unittest.main()
