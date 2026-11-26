#!/usr/bin/env python3
"""会话结束后归档原始证据，并计算成本与完成状态。

  python3 collect_session.py --work /tmp/sessions/R3 --archive archive/R3 \
      [--final-response final.md] [--model-config "文本"] [--tokens "不可见"] [--status-note "文本"]
"""
import argparse, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
SC = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, SC)
from s01.package import validate  # noqa: E402
from s01.probe import ProbeLog, sampling_cost  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True); ap.add_argument("--archive", required=True)
    ap.add_argument("--final-response", default=None); ap.add_argument("--model-config", default="不可见")
    ap.add_argument("--tokens", default="不可见"); ap.add_argument("--status-note", default="")
    ap.add_argument("--end-epoch", type=float, default=None)
    a = ap.parse_args()
    prep = json.load(open(a.work + ".meta/prepared.json", encoding="utf-8"))
    os.makedirs(a.archive, exist_ok=True)
    shutil.copy(a.work + ".meta/prompt.md", os.path.join(a.archive, "prompt.md"))
    rec = {k: prep[k] for k in ("run_id", "group", "dataset", "kit_sha256", "prompt_sha256", "confirmed_block", "prepared_at_utc")}
    pk, lg = os.path.join(a.work, "package.json"), os.path.join(a.work, "probes.jsonl")
    reasons = []
    pkg, log = None, None
    if os.path.exists(lg):
        shutil.copy(lg, os.path.join(a.archive, "probes.jsonl"))
        log = ProbeLog.load_jsonl(lg)
    else:
        reasons.append("缺 probes.jsonl")
    if os.path.exists(pk):
        shutil.copy(pk, os.path.join(a.archive, "package.json"))
        try:
            pkg = json.load(open(pk, encoding="utf-8"))
        except json.JSONDecodeError as e:
            reasons.append(f"package.json 不是合法 JSON：{e}")
    else:
        reasons.append("缺 package.json")
    errs = validate(pkg, log) if (pkg and log) else []
    if errs:
        reasons.append(f"决策包校验失败 {len(errs)} 项：{errs[:3]}")
    cost = sampling_cost(log) if log else None
    per_source = {}
    if log:
        for sid in sorted({e["source_id"] for e in log.entries}):
            per_source[sid] = sampling_cost(log, sid)
    if a.final_response and os.path.exists(a.final_response):
        shutil.copy(a.final_response, os.path.join(a.archive, "final_response.md"))
    end = a.end_epoch or time.time()
    status = "completed" if not reasons else "failed_or_incomplete"
    rec.update({"completion_status": status, "failure_reasons": reasons, "status_note": a.status_note,
                "wall_seconds": round(end - prep["prepared_epoch"], 1),
                "wall_seconds_note": "从 prepare_session 到 collect_session，含编排开销，只用于粗比较",
                "sql_total": cost["sql_count"] if cost else None, "sql_ok": (cost["sql_count"] - cost["sql_errors"]) if cost else None,
                "sql_failed": cost["sql_errors"] if cost else None, "metadata_calls": cost["metadata_calls"] if cost else None,
                "rows_returned": cost["rows_returned"] if cost else None, "per_source_cost": per_source,
                "model_config_visible": a.model_config, "tokens": a.tokens,
                "work_dir_files": sorted(os.listdir(a.work))})
    json.dump(rec, open(os.path.join(a.archive, "session_record.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps({k: rec[k] for k in ("run_id", "completion_status", "failure_reasons", "sql_total", "sql_failed", "wall_seconds")}, ensure_ascii=False))
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
