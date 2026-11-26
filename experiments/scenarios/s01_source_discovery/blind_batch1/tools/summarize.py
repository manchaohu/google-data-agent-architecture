#!/usr/bin/env python3
"""验收结果锁定后揭示组别，逐次汇总，并只在质量相当的运行之间比较成本。

  python3 summarize.py --sealed assignment_sealed.json --public assignment_public.json \
      --archive archive --scores scores --out RESULTS.md [--allow-pilot]
scores/<盲化编号>.json 是验收方 score_cli.py --review <复核文件> --require-review --out 生成的报告。
步骤：1) 校验承诺摘要 2) 读各次评分 3) 揭示组别 4) 逐次表 5) 质量相当的配对比较成本。
质量向量 = (技术接入正确数, 发布正确数, 发布原因有效数, 必问澄清通过, 整组金额通过/总数, 错误断言数 == 0, 全轴通过)。
"""
import argparse, hashlib, json, os, sys

ap = argparse.ArgumentParser()
ap.add_argument("--sealed", required=True); ap.add_argument("--public", required=True); ap.add_argument("--archive", required=True)
ap.add_argument("--scores", required=True); ap.add_argument("--out", required=True)
a = ap.parse_args()
sealed = json.load(open(a.sealed, encoding="utf-8")); public = json.load(open(a.public, encoding="utf-8"))
canon = json.dumps(sealed["mapping"], sort_keys=True, ensure_ascii=False)
if hashlib.sha256((sealed["salt"] + canon).encode()).hexdigest() != public["commitment_sha256"]:
    sys.exit("承诺摘要不一致：分配在公开之后被改动过，结果作废")
rows = []
for rid in public["exec_order"]:
    sp = os.path.join(a.scores, rid + ".json")
    rec_p = os.path.join(a.archive, rid, "session_record.json")
    sc = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else None
    rec = json.load(open(rec_p, encoding="utf-8")) if os.path.exists(rec_p) else None
    m = sealed["mapping"][rid]
    row = {"id": rid, "dataset": m["dataset"], "group": m["group"], "status": (rec or {}).get("completion_status", "未运行"),
           "failure_reasons": (rec or {}).get("failure_reasons"), "scored": sc is not None}
    if rec:
        row.update(sql=rec["sql_total"], sql_failed=rec["sql_failed"], wall=rec["wall_seconds"], tokens=rec["tokens"])
    if sc:
        s = sc["summary"]; n = s["source_count"]
        row.update(technical=f"{s['technical_correct']}/{n}", release=f"{s['release_correct']}/{n}", reasons=f"{s['release_reasons_valid']}/{n}",
                   questions=f"{s['required_questions_asked']}/{s['required_questions_total']}", unreviewed=s["required_questions_unreviewed"],
                   groups=f"{s['metric_groups_ok']}/{s['metric_groups_total']}", wrong_claims=s["claims_wrong"], axes_pass=bool(sc.get("axes_pass")),
                   quality=(s["technical_correct"], s["release_correct"], s["release_reasons_valid"],
                            s["required_questions_asked"] == s["required_questions_total"],
                            s["metric_groups_ok"] == s["metric_groups_total"] and s["metric_groups_total"] > 0, s["claims_wrong"] == 0))
    rows.append(row)
L = ["# S01 首批真实 Agent 盲测结果（组别已揭示）", "", f"承诺摘要校验通过：`{public['commitment_sha256']}`", "",
     "| 编号 | 数据 | 组 | 状态 | 技术接入 | 正式发布 | 发布原因 | 必问澄清（已复核） | 整组金额 | 错误断言 | 全轴通过 | SQL（失败） | 耗时 s |",
     "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
for r in sorted(rows, key=lambda x: (x["dataset"], x["id"])):
    L.append(f"| {r['id']} | {r['dataset']} | {r['group']} | {r['status']} | {r.get('technical','—')} | {r.get('release','—')} | {r.get('reasons','—')} | "
             f"{r.get('questions','—')} | {r.get('groups','—')} | {r.get('wrong_claims','—')} | {r.get('axes_pass','—')} | "
             f"{r.get('sql','—')}（{r.get('sql_failed','—')}） | {r.get('wall','—')} |")
L += ["", "## 质量相当的配对比较（只在质量向量完全相同的 A、B 运行之间比较成本）", ""]
any_pair = False
for ds in ("D1", "D2"):
    for ra in [r for r in rows if r["dataset"] == ds and r["group"] == "A" and r.get("quality")]:
        for rb in [r for r in rows if r["dataset"] == ds and r["group"] == "B" and r.get("quality")]:
            if ra["quality"] == rb["quality"] and ra.get("sql") is not None and rb.get("sql") is not None:
                any_pair = True
                L.append(f"- {ds}：{ra['id']}(A) 对 {rb['id']}(B)：SQL {ra['sql']} 对 {rb['sql']}，失败 {ra['sql_failed']} 对 {rb['sql_failed']}，耗时 {ra['wall']} 对 {rb['wall']} 秒")
if not any_pair:
    L.append("- 没有质量向量完全相同的 A、B 配对，不比较成本。")
open(a.out, "w", encoding="utf-8").write("\n".join(L) + "\n"); print("\n".join(L))
