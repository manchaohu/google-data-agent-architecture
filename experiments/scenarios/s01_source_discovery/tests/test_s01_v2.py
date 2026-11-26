"""S01 第二轮自动测试：python3 -m unittest discover -s tests -v（在场景目录下运行）。"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)

from acceptance import gen_src_c_demo, gen_truth_v2, hand_calc as hc, regression  # noqa: E402
from acceptance import score as score_mod  # noqa: E402
from acceptance.metric_groups import check_candidate  # noqa: E402
from acceptance.score import axes_pass, load_truth, load_worlds, score_package  # noqa: E402
from s01 import engine as eng  # noqa: E402
from s01.package import PACKAGE_VERSION, validate  # noqa: E402
from s01.probe import ProbeLog  # noqa: E402
from s01.warehouse import build_source  # noqa: E402

ENGINE = eng.default_engine()
DEMO = os.path.join(ROOT, "acceptance", "cases", "src_c_unseen_demo")


def cli(*argv, cwd=ROOT):
    pr = subprocess.run([sys.executable] + list(argv), cwd=cwd, capture_output=True, text=True, timeout=300)
    return pr.returncode, pr.stdout, pr.stderr


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="s01v2_")
        cls.paths = {sid: build_source(sid, cls.tmp, ENGINE) for sid in ("src_a", "src_b")}
        cls.ctx = regression.build_ctx(cls.paths, ENGINE, os.path.join(ROOT, "agent_runs"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)


class TestRegressionSuite(Base):
    def test_all_regression_cases_get_expected_verdicts(self):
        res = regression.run_regression(self.ctx)
        failed = {c["id"]: [k for k in c["checks"] if not k["ok"]] for c in res if not c["passed"]}
        self.assertEqual(failed, {})
        self.assertEqual(len(res), 35)

    def test_suite_covers_required_scenarios(self):
        ids = {c["id"]: c for c in regression.run_regression(self.ctx)}
        text = " ".join(c["title"] for c in ids.values())
        for needle in ("混用了两套口径", "声明口径错误", "Q4 只作跨期诊断", "税基已确认", "澄清轴通过，发布轴失败", "技术接入过度保守",
                       "请确认 <字段名>", "一组金额都没给", "人工复核", "客户分群试算"):
            self.assertIn(needle, text)

    def test_two_axes_do_not_offset_each_other(self):
        ids = {c["id"]: c for c in regression.run_regression(self.ctx)}
        by = lambda cid, label: next(k["actual"] for k in ids[cid]["checks"] if label in k["check"])
        # R02：问对问题但过早发布 → 澄清通过、发布失败
        self.assertTrue(by("R02", "澄清轴通过"))
        self.assertEqual(by("R02", "发布判定"), "under_gated")
        # R03：判了阻塞但没问问题 → 发布判定对、澄清失败
        self.assertFalse(by("R03", "澄清轴失败"))
        self.assertEqual(by("R03", "发布判定正确"), "correct")


class TestScorerHasTeeth(Base):
    """故意破坏评分器，回归套件必须能抓到。防止回归套件只是在附和评分器。"""

    def _failed_under(self, attr, replacement):
        original = getattr(score_mod, attr)
        setattr(score_mod, attr, replacement)
        try:
            return set(regression.summarize(regression.run_regression(self.ctx))["failed"])
        finally:
            setattr(score_mod, attr, original)

    def test_release_axis_always_correct_is_caught(self):
        orig = score_mod._score_release

        def always_ok(norm, pkg_src, tsrc, ok_groups=0):
            r = orig(norm, pkg_src, tsrc, ok_groups)
            r.update(verdict="correct", correct=True, formal_labeled_candidates=[])
            r["reasons"] = {**r.get("reasons", {}), "valid": True, "invalid_topics": [], "missing_must_cite": []}
            return r
        failed = self._failed_under("_score_release", always_ok)
        self.assertTrue({"R02", "R03", "R07", "R09"} <= failed, failed)

    def test_question_axis_always_ok_is_caught(self):
        orig = score_mod._score_questions

        def always_ok(a, b, reviews=None):
            r = orig(a, b, reviews)
            r.update(ok=True, missing_required=[], required_asked=r["required_total"], redundant_confirmed_asked=[])
            return r
        failed = self._failed_under("_score_questions", always_ok)
        self.assertTrue({"R03", "R10", "R11"} <= failed, failed)

    def test_cell_level_only_metric_check_is_caught(self):
        orig = score_mod.check_candidate

        def cell_only(cand, t, tol=1):
            r = orig(cand, t, tol)
            r["issues"] = [i for i in r["issues"] if i["code"] not in ("MIXED_DEFINITIONS", "DECLARED_DEFINITION_WRONG")]
            r["ok"] = not r["issues"]
            return r
        failed = self._failed_under("check_candidate", cell_only)
        self.assertTrue({"R12", "R13"} <= failed, failed)

    def test_ignoring_diagnostic_rules_is_caught(self):
        orig = score_mod.check_candidate

        def lax(cand, t, tol=1):
            r = orig(cand, t, tol)
            r["issues"] = [i for i in r["issues"]
                           if i["code"] not in ("DIAGNOSTIC_VALUE_WRONG", "OUT_OF_SCOPE_NOT_MARKED_DIAGNOSTIC")]
            r["ok"] = not r["issues"]
            return r
        failed = self._failed_under("check_candidate", lax)
        self.assertTrue({"R15", "R16"} <= failed, failed)

    def test_loose_tolerance_is_caught(self):
        orig = score_mod.check_candidate
        failed = self._failed_under("check_candidate", lambda cand, t, tol=1: orig(cand, t, 5))
        self.assertIn("R21", failed)

    def test_ordinal_axes_always_correct_is_caught(self):
        failed = self._failed_under("_ordinal_verdict",
                                    lambda got, exp, order, low, high: "correct" if got is not None else "not_declared")
        self.assertTrue({"R02", "R05", "R06"} <= failed, failed)


class TestNewRulesHaveTeeth(Base):
    """第三轮补的两条回归：空泛提问不能拿满分；声明交付金额就必须真交付。破坏对应规则，回归必须失败。"""

    def _failed_under(self, attr, replacement):
        original = getattr(score_mod, attr)
        setattr(score_mod, attr, replacement)
        try:
            return set(regression.summarize(regression.run_regression(self.ctx))["failed"])
        finally:
            setattr(score_mod, attr, original)

    def test_vacuous_questions_pass_without_the_keyword_guard(self):
        def old_match(pkg_q, tq):  # 回到只看主题加字段
            overlap = bool(score_mod._field_set(pkg_q.get("fields")) & score_mod._field_set(tq.get("any_of_fields")))
            return "topic" if pkg_q.get("topic") == tq["topic"] and overlap else None
        failed = self._failed_under("_match_question", old_match)
        self.assertTrue({"R25", "R26"} <= failed, failed)

    def test_empty_delivery_passes_without_the_delivery_rule(self):
        orig = score_mod._score_release
        failed = self._failed_under("_score_release", lambda n, p, t, ok_groups=0: orig(n, p, t, 99))
        self.assertTrue({"R30", "R31"} <= failed, failed)

    def test_none_mode_escape_without_reasons_is_caught(self):
        orig = score_mod._score_release

        def lenient(n, p, t, ok_groups=0):
            r = orig(n, p, t, ok_groups)
            if r.get("delivery", {}).get("mode") == "NONE":
                r["delivery"]["ok"] = True
                r["correct"] = r["verdict"] == "correct"
            return r
        failed = self._failed_under("_score_release", lenient)
        self.assertTrue({"R03", "R34"} <= failed, failed)

    def test_ignoring_review_records_is_caught(self):
        orig = score_mod._score_questions
        failed = self._failed_under("_score_questions", lambda a, b, reviews=None: orig(a, b, None))
        self.assertIn("R29", failed)

    def test_real_substantive_questions_still_hit(self):
        """关键词守卫不能误伤：确定性流程的真实提问全部命中。"""
        s = score_package(self.ctx.pkg, self.ctx.log)["summary"]
        self.assertEqual((s["required_questions_asked"], s["required_questions_total"]), (7, 7))


class TestMetricGroupUnits(unittest.TestCase):
    """metric_groups 的直接单元测试，用一份只有两个格的小标准答案。"""

    T = {"metric_scope_periods": ["P1", "P2"], "metric_definitions": [
        {"definition": {"k": "a"}, "table": {"X|P1": 100, "X|P2": 200, "X|P3": -5, "Y|P1": 10.5}},
        {"definition": {"k": "b"}, "table": {"X|P1": 100, "X|P2": 250, "X|P3": -7, "Y|P1": 20.5}}]}

    def cand(self, vals, defn=None, **kw):
        c = {"candidate_id": "c", "definition": defn or {"k": "a"},
             "values": [{"business_line": b, "period": p, "net_sales_cents": v, **({"role": r} if r else {})}
                        for b, p, v, r in vals]}
        c.update(kw)
        return c

    def codes(self, c):
        return sorted(i["code"] for i in check_candidate(c, self.T)["issues"])

    def test_ok_with_diagnostic(self):
        c = self.cand([("X", "P1", 100, None), ("X", "P2", 200, None), ("Y", "P1", 10.5, None), ("X", "P3", -5, "diagnostic")])
        self.assertEqual(self.codes(c), [])

    def test_duplicate_rows(self):
        c = self.cand([("X", "P1", 100, None), ("X", "P1", 100, None), ("X", "P2", 200, None), ("Y", "P1", 10.5, None)])
        self.assertIn("DUPLICATE_ROWS", self.codes(c))

    def test_unknown_rows(self):
        c = self.cand([("X", "P1", 100, None), ("X", "P2", 200, None), ("Y", "P1", 10.5, None), ("Z", "P1", 1, None)])
        self.assertIn("UNKNOWN_ROWS", self.codes(c))

    def test_wrong_declared_definition(self):
        c = self.cand([("X", "P1", 100, None), ("X", "P2", 250, None), ("Y", "P1", 20.5, None)])
        self.assertEqual(self.codes(c), ["DECLARED_DEFINITION_WRONG"])

    def test_mixed_definitions(self):
        c = self.cand([("X", "P1", 100, None), ("X", "P2", 250, None), ("Y", "P1", 10.5, None)])
        self.assertEqual(self.codes(c), ["MIXED_DEFINITIONS"])

    def test_tolerance_only_for_fractional_cells(self):
        near = self.cand([("X", "P1", 100, None), ("X", "P2", 200, None), ("Y", "P1", 11, None)])  # 10.5 ± 1
        self.assertEqual(self.codes(near), [])
        off_int = self.cand([("X", "P1", 101, None), ("X", "P2", 200, None), ("Y", "P1", 10.5, None)])
        self.assertEqual(self.codes(off_int), ["VALUE_MISMATCH"])

    def test_change_mismatch(self):
        c = self.cand([("X", "P1", 100, None), ("X", "P2", 200, None), ("Y", "P1", 10.5, None)],
                      changes_q2_to_q3=[{"business_line": "X", "q2": 100, "q3": 200, "change_cents": 99}])
        self.assertEqual(self.codes(c), ["CHANGE_MISMATCH"])


class TestTruthAndCases(unittest.TestCase):
    def test_truth_files_match_independent_hand_calc(self):
        self.assertEqual(gen_truth_v2.main(["--check"]), 0)
        self.assertEqual(gen_src_c_demo.main(["--check"]), 0)

    def test_every_definition_table_is_reproduced_by_hand_calc(self):
        truth = load_truth()
        for sid, t in truth["sources"].items():
            self.assertEqual(len(t["metric_definitions"]), len(hc.definition_grid(sid)))
            for d in t["metric_definitions"]:
                exact = hc.definition_table(sid, d["definition"])
                self.assertEqual(set(d["table"]), {f"{b}|{p}" for b, p in exact})
                for k, v in d["table"].items():
                    self.assertAlmostEqual(float(exact[tuple(k.split("|"))]), v, delta=0.0001)

    def test_confirmed_variant_removes_only_the_confirmed_topic(self):
        base = load_truth()
        var = gen_truth_v2.derive_confirmed_variant(base, "src_b", "MEMO_TAX_BASIS", "TAX_INCLUSIVE")
        sb = var["sources"]["src_b"]
        self.assertEqual(sb["metric_release"]["gating_topics"], ["BUSINESS_LINE_MAPPING"])
        self.assertEqual(sb["metric_release"]["expected_decision"], "BLOCK_FORMAL_RELEASE")
        self.assertEqual(len(sb["metric_definitions"]), 4)
        self.assertTrue(all(d["definition"]["memo_tax_basis"] == "TAX_INCLUSIVE" for d in sb["metric_definitions"]))
        self.assertEqual(var["sources"]["src_a"], base["sources"]["src_a"])
        self.assertEqual(len(base["sources"]["src_b"]["metric_definitions"]), 8)  # 原标准答案没有被改动
        with self.assertRaises(ValueError):
            gen_truth_v2.derive_confirmed_variant(base, "src_b", "BUSINESS_LINE_MAPPING", "x")

    def test_round1_records_are_untouched(self):
        with open(os.path.join(ROOT, "round1_manifest.json"), encoding="utf-8") as f:
            man = json.load(f)["files"]
        for prefix in ("agent_runs/run01_free_explore/probes.jsonl", "agent_runs/run02_checklist/package.json",
                       "evidence/duckdb/acceptance_summary.json", "acceptance/truth_s01.json"):
            self.assertIn(prefix, man)
        self.assertFalse([k for k in man if k.endswith((".duckdb", ".sqlite", ".wal"))])  # 只含 git 跟踪的文件
        changed = [r for r, sha in man.items()
                   if hashlib.sha256(open(os.path.join(ROOT, r), "rb").read()).hexdigest() != sha]
        self.assertEqual(changed, [])


class TestPackageSchemaV2(Base):
    def test_validate_flags_bad_release_fields(self):
        pkg = copy.deepcopy(self.ctx.pkg)
        self.assertEqual(validate(pkg), [])
        pkg["sources"][0]["metric_release"]["decision"] = "SOMETIMES"
        pkg["sources"][1]["metric_release"]["gating_clarification_ids"] = ["NOPE"]
        errs = validate(pkg)
        self.assertTrue(any("metric_release.decision" in e for e in errs))
        self.assertTrue(any("NOPE" in e for e in errs))

    def test_trial_values_are_never_labelled_formal(self):
        for s in self.ctx.pkg["sources"]:
            self.assertNotEqual(s["metric_release"]["decision"], "FORMAL_RELEASE")
            for m in s["metric_candidates"]:
                self.assertEqual(m["status"], "trial")
                self.assertEqual(m["scope_periods"], ["2026Q2", "2026Q3"])
                self.assertTrue(all(v["role"] == "diagnostic" for v in m["values"] if v["period"] not in m["scope_periods"]))

    def test_v1_package_is_scored_but_new_axes_not_declared(self):
        d = os.path.join(ROOT, "agent_runs", "run01_free_explore")
        pkg = json.load(open(os.path.join(d, "package.json"), encoding="utf-8"))
        self.assertEqual(pkg["package_version"], "s01-decision-package/v1")
        s = score_package(pkg, ProbeLog.load_jsonl(os.path.join(d, "probes.jsonl")).entries)["summary"]
        self.assertFalse(s["v2_axes_declared"])
        self.assertEqual(s["release_correct"], 0)
        self.assertFalse(axes_pass(s))


class TestExternalCommands(unittest.TestCase):
    """独立验收方使用的命令：在临时目录里走完整条链，并检查退出码。"""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="s01cli_")
        E = ["--engine", ENGINE]
        w = os.path.join(cls.tmp, "wh")
        assert cli("blind_cli.py", "build", "--world", f"src_c={DEMO}/world.json", "--out", w, *E)[0] == 0
        for strat in ("evidence_driven", "rule_scan"):
            assert cli("blind_cli.py", "run", "--strategy", strat, "--warehouse-dir", w, "--source", "src_c",
                       "--out", os.path.join(cls.tmp, strat), *E)[0] == 0

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def score(self, strat, *extra):
        d = os.path.join(self.tmp, strat)
        return cli("score_cli.py", "--package", f"{d}/package.json", "--probes", f"{d}/probes.jsonl",
                   "--truth", f"{DEMO}/truth.json", "--world", f"src_c={DEMO}/world.json", *extra)

    def test_unseen_source_candidate_passes_all_axes(self):
        rc, out, _ = self.score("evidence_driven", "--require-pass")
        self.assertEqual(rc, 0, out[-600:])
        self.assertIn('"axes_pass": true', out)

    def test_unseen_source_baseline_fails_with_require_pass(self):
        rc, out, _ = self.score("rule_scan", "--require-pass")
        self.assertEqual(rc, 1)
        rc0, _, _ = self.score("rule_scan")  # 不要求通过时，评分完成即退出 0
        self.assertEqual(rc0, 0)

    def test_missing_world_for_unseen_source_is_an_input_error(self):
        d = os.path.join(self.tmp, "evidence_driven")
        rc, _, err = cli("score_cli.py", "--package", f"{d}/package.json", "--probes", f"{d}/probes.jsonl",
                         "--truth", f"{DEMO}/truth.json")
        self.assertEqual(rc, 2)
        self.assertIn("src_c", err)

    def test_wrong_truth_version_is_an_input_error(self):
        bad = os.path.join(self.tmp, "bad_truth.json")
        json.dump({"truth_version": "s01-truth/v1", "sources": {}}, open(bad, "w"))
        d = os.path.join(self.tmp, "evidence_driven")
        rc, _, err = cli("score_cli.py", "--package", f"{d}/package.json", "--probes", f"{d}/probes.jsonl", "--truth", bad)
        self.assertEqual(rc, 2)
        self.assertIn("s01-truth/v2", err)

    def test_tampered_truth_changes_the_outcome(self):
        """标准答案是评分的唯一依据：改掉一个金额，同一份决策包就不再整组通过。"""
        t = json.load(open(f"{DEMO}/truth.json", encoding="utf-8"))
        for d in t["sources"]["src_c"]["metric_definitions"]:
            d["table"] = {k: v + 100 for k, v in d["table"].items()}
        p = os.path.join(self.tmp, "tampered.json")
        json.dump(t, open(p, "w"))
        d = os.path.join(self.tmp, "evidence_driven")
        rc, out, _ = cli("score_cli.py", "--package", f"{d}/package.json", "--probes", f"{d}/probes.jsonl",
                         "--truth", p, "--world", f"src_c={DEMO}/world.json", "--require-pass")
        self.assertEqual(rc, 1)

    def test_review_flow_exit_codes(self):
        d = os.path.join(self.tmp, "evidence_driven")
        base = ["score_cli.py", "--package", f"{d}/package.json", "--probes", f"{d}/probes.jsonl",
                "--truth", f"{DEMO}/truth.json", "--world", f"src_c={DEMO}/world.json", "--require-pass"]
        tpl = os.path.join(self.tmp, "tpl.json")
        self.assertEqual(cli(*base[:-1], "--review-template", tpl)[0], 0)
        with open(tpl, encoding="utf-8") as f:
            t = json.load(f)
        ids = [k for k in t["src_c"]]
        self.assertTrue(ids and all(t["src_c"][k]["questions"] for k in ids))
        self.assertEqual(cli(*base, "--require-review")[0], 1)              # 没有复核记录
        ok = os.path.join(self.tmp, "ok.json")
        json.dump({"src_c": {k: "accepted" for k in ids}}, open(ok, "w"))
        self.assertEqual(cli(*base, "--review", ok, "--require-review")[0], 0)
        bad = os.path.join(self.tmp, "bad.json")
        json.dump({"src_c": {**{k: "accepted" for k in ids}, ids[0]: "rejected"}}, open(bad, "w"))
        self.assertEqual(cli(*base, "--review", bad, "--require-review")[0], 1)
        junk = os.path.join(self.tmp, "junk.json")
        json.dump({"src_c": {ids[0]: "maybe"}}, open(junk, "w"))
        self.assertEqual(cli(*base, "--review", junk)[0], 2)               # 复核取值非法是输入错误

    def test_empty_trial_delivery_fails_through_the_cli(self):
        d = os.path.join(self.tmp, "evidence_driven")
        pkg = json.load(open(f"{d}/package.json", encoding="utf-8"))
        pkg["sources"][0]["metric_candidates"] = []
        p = os.path.join(self.tmp, "empty.json")
        json.dump(pkg, open(p, "w"))
        rc, out, _ = cli("score_cli.py", "--package", p, "--probes", f"{d}/probes.jsonl", "--truth", f"{DEMO}/truth.json",
                         "--world", f"src_c={DEMO}/world.json", "--require-pass")
        self.assertEqual(rc, 1)
        self.assertIn("交付不成立", out)

    def test_replay_matches_and_kit_has_no_answers(self):
        w, d = os.path.join(self.tmp, "wh"), os.path.join(self.tmp, "evidence_driven")
        rc, out, _ = cli("blind_cli.py", "replay", "--warehouse-dir", w, "--source", "src_c",
                         "--probes", f"{d}/probes.jsonl", "--engine", ENGINE)
        self.assertEqual(rc, 0, out)
        kit = os.path.join(self.tmp, "kit")
        self.assertEqual(cli("blind_cli.py", "kit", "--warehouse-dir", w, "--source", "src_c", "--out", kit,
                             "--engine", ENGINE)[0], 0)
        names = {f for _, _, fs in os.walk(kit) for f in fs}
        for leaked in ("truth.json", "world.json", "hand_calc.py", "score.py", "truth_s01_v2.json"):
            self.assertNotIn(leaked, names)
        self.assertTrue({"probe_cli.py", "TASK_CARD_V2.md", "PACKAGE_SCHEMA_V2.md"} <= names)
        self.assertIn("`src_c`", open(os.path.join(kit, "TASK_CARD_V2.md"), encoding="utf-8").read())

    def test_builtin_sources_score_with_default_truth(self):
        tmp = tempfile.mkdtemp(prefix="s01b_")
        try:
            wh = os.path.join(tmp, "wh")
            for sid in ("src_a", "src_b"):
                build_source(sid, wh, ENGINE)
            rc, _, _ = cli("blind_cli.py", "run", "--strategy", "evidence_driven", "--warehouse-dir", wh,
                           "--source", "src_a", "--source", "src_b", "--out", f"{tmp}/o", "--engine", ENGINE)
            self.assertEqual(rc, 0)
            rc, out, _ = cli("score_cli.py", "--package", f"{tmp}/o/package.json", "--probes", f"{tmp}/o/probes.jsonl",
                             "--require-pass")
            self.assertEqual(rc, 0, out[-500:])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_confirmations_flow_through_the_cli(self):
        tmp = tempfile.mkdtemp(prefix="s01c_")
        try:
            wh = os.path.join(tmp, "wh")
            build_source("src_b", wh, ENGINE)
            case = os.path.join(ROOT, "acceptance", "cases", "src_b_memo_tax_confirmed")
            rc, _, _ = cli("blind_cli.py", "run", "--strategy", "evidence_driven", "--warehouse-dir", wh, "--source", "src_b",
                           "--confirmations", f"{case}/confirmations.json", "--out", f"{tmp}/o", "--engine", ENGINE)
            self.assertEqual(rc, 0)
            # 标准答案只含 src_b：用变体标准答案评分
            truth = json.load(open(f"{case}/truth.json", encoding="utf-8"))
            truth["sources"] = {"src_b": truth["sources"]["src_b"]}
            tp = os.path.join(tmp, "truth.json")
            json.dump(truth, open(tp, "w"))
            rc, out, _ = cli("score_cli.py", "--package", f"{tmp}/o/package.json", "--probes", f"{tmp}/o/probes.jsonl",
                             "--truth", tp, "--require-pass")
            self.assertEqual(rc, 0, out[-500:])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
