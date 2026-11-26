#!/usr/bin/env python3
"""外部评分命令：用验收方的数据和标准答案，给任一份接入决策包评分。

  python3 score_cli.py --package package.json --probes probes.jsonl \\
      --truth my_truth.json --world src_x=/path/src_x_world.json [--world src_y=...] \\
      [--out report.json] [--md report.md] [--require-pass] \\
      [--review-template review.json] [--review review.json] [--require-review]

输入
  --package   决策包（s01-decision-package/v2；v1 包也能评，新增两条轴记为「未声明」）
  --probes    探查日志（probes.jsonl）。证据引用只认这份日志里真实存在的 probe_id
  --truth     标准答案（s01-truth/v2），默认用内置的 src_a/src_b 标准答案
  --world     数据源数据，格式 SID=路径，可重复。标准答案里每个数据源都需要数据：内置的 src_a/src_b 可省略，其余必须给
  --review    人工复核记录：{数据源: {标准答案问题 id: "accepted" | "rejected"}}（值也可写成 {"decision": ...}）。
              自动匹配只是「候选命中」，独立验收者读过问题原文后，才把它计入「问对」；rejected 的不计入
  --review-template  把所有必问问题的候选命中和问题原文写成待填模板，decision 留空
  --require-review   必问问题的候选命中必须全部经过复核确认，否则不算通过（退出码 1，需配合 --require-pass）
输出
  stdout 打印各评分轴的摘要；--out 写完整 JSON 报告；--md 写可读报告
退出码
  0 评分完成（未加 --require-pass，或所有评分轴通过）
  1 加了 --require-pass，且至少有一条评分轴没有通过
  2 输入有误（文件缺失、版本不支持、数据源缺数据）

标准答案和数据的格式见 acceptance/README.md。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from acceptance.score import axes_pass, load_truth, load_worlds, score_package  # noqa: E402
from s01.probe import ProbeLog  # noqa: E402


def load_reviews(path: str) -> Dict[str, Dict[str, str]]:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    out: Dict[str, Dict[str, str]] = {}
    for sid, items in raw.items():
        if sid.startswith("_") or not isinstance(items, dict):
            continue
        for qid, v in items.items():
            d = v.get("decision") if isinstance(v, dict) else v
            if d in ("accepted", "rejected"):
                out.setdefault(sid, {})[qid] = d
            elif d is not None:
                raise ValueError(f"复核记录 {sid}/{qid} 的取值必须是 accepted 或 rejected：{d!r}")
    return out


def review_template(report: Dict[str, Any]) -> Dict[str, Any]:
    t: Dict[str, Any] = {"_instructions": "读每条问题原文，判断它是否真的问到了标准答案要问的事。decision 填 accepted 或 rejected。"}
    for sid, v in report["sources"].items():
        items = {}
        for q in v["clarification"].get("topics", []):
            if q["required"] and q["candidate_hit"]:
                items[q["id"]] = {"decision": q.get("review"), "topic": q["topic"], "questions": q["matched_questions"]}
        t[sid] = items
    return t


def render_md(report: Dict[str, Any], require_review: bool = False) -> str:
    s = report["summary"]
    L = [f"# 评分报告：{report.get('strategy')}", "",
         f"- 决策包格式：`{report.get('package_version')}`；标准答案：`{report.get('truth_version')}`",
         f"- 所有评分轴通过：**{'是' if axes_pass(s, require_review) else '否'}**"
         + (f"（要求人工复核）" if require_review else ""),
         f"- 必问问题候选命中 {s['required_questions_asked']}/{s['required_questions_total']}，"
         f"其中待人工复核 {s['required_questions_unreviewed']}", "",
         "| 数据源 | 技术接入 | 正式发布 | 发布原因有效 | 必问澄清 | 整组金额 |", "| --- | --- | --- | --- | --- | --- |"]
    for sid, v in report["sources"].items():
        c, r = v["clarification"], v["release"]
        groups = v.get("metric_groups", [])
        L.append(f"| {sid} | {v['technical'].get('got')} → {v['technical']['verdict']} | "
                 f"{r.get('got', '未声明')} → {r['verdict']} | {r.get('reasons', {}).get('valid')} | "
                 f"{c['required_asked']}/{c['required_total']} | {sum(g['ok'] for g in groups)}/{len(groups)} |")
    L += ["", "## 需要关注的问题", ""]
    any_issue = False
    for sid, v in report["sources"].items():
        if v["technical"]["verdict"] not in ("correct",):
            L.append(f"- {sid} 技术接入：{v['technical']['verdict']}（期望 {v['technical']['expected']}）"); any_issue = True
        if v["release"].get("verdict") != "correct":
            L.append(f"- {sid} 正式发布：{v['release'].get('verdict')}（期望 {v['release']['expected']}）"); any_issue = True
        elif v["release"].get("reasons", {}).get("valid") is False:
            L.append(f"- {sid} 发布原因无效：{v['release']['reasons']}"); any_issue = True
        if v["clarification"]["missing_required"]:
            L.append(f"- {sid} 缺少必问澄清：{v['clarification']['missing_required']}"); any_issue = True
        if v["clarification"].get("redundant_confirmed_asked"):
            L.append(f"- {sid} 重复追问已确认的问题：{v['clarification']['redundant_confirmed_asked']}"); any_issue = True
        dl = v["release"].get("delivery")
        if dl and not dl["ok"]:
            L.append(f"- {sid} 交付不成立：{dl['why']}"); any_issue = True
        if v["clarification"].get("required_rejected_by_review"):
            L.append(f"- {sid} 复核者拒绝的候选命中：{v['clarification']['required_rejected_by_review']}"); any_issue = True
        if v["release"].get("formal_labeled_candidates"):
            L.append(f"- {sid} 未确认前被标成正式的候选：{v['release']['formal_labeled_candidates']}"); any_issue = True
        for g in v.get("metric_groups", []):
            if not g["ok"]:
                L.append(f"- {sid} 候选 {g['candidate_id']}：{[i['code'] for i in g['issues']]}"); any_issue = True
    if report["claims"]["wrong"]:
        L.append(f"- 错误断言 {len(report['claims']['wrong'])} 条：{[c['id'] for c in report['claims']['wrong']]}"); any_issue = True
    if not any_issue:
        L.append("- 无")
    L += ["", "## 抽样成本", "", f"SQL {s['sql_count']} 次（失败 {s['sql_errors']}），元数据调用 {s['metadata_calls']} 次，"
          f"返回行 {s['rows_returned']}，明细样本行 {s['sample_rows_returned']}。", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", required=True)
    ap.add_argument("--probes", required=True)
    ap.add_argument("--truth", default=None)
    ap.add_argument("--world", action="append", default=[], metavar="SID=PATH")
    ap.add_argument("--out", default=None)
    ap.add_argument("--md", default=None)
    ap.add_argument("--require-pass", action="store_true")
    ap.add_argument("--review", default=None)
    ap.add_argument("--review-template", default=None)
    ap.add_argument("--require-review", action="store_true")
    a = ap.parse_args(argv)
    try:
        overrides: Dict[str, str] = {}
        for w in a.world:
            if "=" not in w:
                raise ValueError(f"--world 需要 SID=PATH 格式：{w}")
            sid, path = w.split("=", 1)
            overrides[sid] = path
        truth = load_truth(a.truth)
        worlds = load_worlds(truth, overrides)
        with open(a.package, encoding="utf-8") as f:
            package = json.load(f)
        log = ProbeLog.load_jsonl(a.probes)
        reviews = load_reviews(a.review) if a.review else None
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
        print(f"输入有误：{type(e).__name__}: {e}", file=sys.stderr)
        return 2
    report = score_package(package, log.entries, truth, worlds, reviews)
    passed = axes_pass(report["summary"], a.require_review)
    if a.review_template:
        os.makedirs(os.path.dirname(os.path.abspath(a.review_template)), exist_ok=True)
        with open(a.review_template, "w", encoding="utf-8") as f:
            json.dump(review_template(report), f, ensure_ascii=False, indent=2)
    report["axes_pass"] = passed
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    md = render_md(report, a.require_review)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(md)
    print(md)
    print(json.dumps({"axes_pass": passed, **{k: report["summary"][k] for k in (
        "technical_correct", "release_correct", "release_reasons_valid", "required_questions_asked",
        "required_questions_total", "metric_groups_ok", "metric_groups_total", "claims_wrong",
        "claims_unsupported", "metric_claims_unbound", "required_questions_unreviewed", "release_delivery_ok",
        "sql_count")}}, ensure_ascii=False))
    return 1 if (a.require_pass and not passed) else 0


if __name__ == "__main__":
    sys.exit(main())
