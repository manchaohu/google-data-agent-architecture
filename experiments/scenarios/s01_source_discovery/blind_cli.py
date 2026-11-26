#!/usr/bin/env python3
"""独立盲测工具链：验收方带自己的未见数据源，构建数仓、跑确定性探查、给真实 Agent 打包、回放日志。

  # 1. 用验收方的数据文件构建只读数仓（数据格式与 fixtures/*.json 相同）
  python3 blind_cli.py build --world src_x=/path/src_x_world.json --out /tmp/blind/wh

  # 2a. 跑确定性探查（候选流程或基线），写出 package.json / probes.jsonl / decision_package.md
  python3 blind_cli.py run --strategy evidence_driven --warehouse-dir /tmp/blind/wh --source src_x --out /tmp/blind/det
  #     业务方已确认的答案：--confirmations conf.json，内容形如 {"src_x": {"MEMO_TAX_BASIS": "TAX_INCLUSIVE"}}

  # 2b. 或者给真实 Agent 打一个自包含的工作目录，让它自行探查并写 package.json
  python3 blind_cli.py kit --warehouse-dir /tmp/blind/wh --source src_x --out /tmp/blind/agent_kit

  # 3. 回放日志：在同一数仓上重放探查日志，确认结果摘要一致
  python3 blind_cli.py replay --warehouse-dir /tmp/blind/wh --source src_x --probes /tmp/blind/det/probes.jsonl

评分用 score_cli.py。验收方的标准答案和数据不要放进 kit 目录。
退出码：0 成功；1 回放不一致；2 输入有误。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from typing import Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from s01 import engine as eng  # noqa: E402
from s01.package import render_markdown, validate  # noqa: E402
from s01.probe import ProbeLog, ProbeSession  # noqa: E402
from s01.replay import replay  # noqa: E402
from s01.strategies import evidence_driven, rule_scan  # noqa: E402
from s01.warehouse import build_from_world  # noqa: E402

STRATEGIES = {"evidence_driven": evidence_driven, "rule_scan": rule_scan}


def _engine(name: str) -> str:
    e = eng.default_engine() if name == "auto" else name
    if e not in eng.available_engines():
        raise ValueError(f"引擎 {e} 不可用；可用引擎：{eng.available_engines()}")
    return e


def _db_path(wh: str, sid: str, engine: str) -> str:
    p = os.path.join(wh, f"{sid}_full{eng.file_suffix(engine)}")
    if not os.path.exists(p):
        raise FileNotFoundError(f"找不到数仓文件 {p}；先运行 build，或检查 --engine")
    return p


def cmd_build(a) -> int:
    engine = _engine(a.engine)
    for w in a.world:
        sid, _, path = w.partition("=")
        if not path:
            raise ValueError(f"--world 需要 SID=PATH 格式：{w}")
        with open(path, encoding="utf-8") as f:
            world = json.load(f)
        if "tables" not in world:
            raise ValueError(f"{path} 缺少 tables")
        out = build_from_world(world, sid, a.out, engine)
        print(json.dumps({"source": sid, "warehouse": out, "engine": engine, "tables": {
            t: len(spec["rows"]) for t, spec in world["tables"].items()}}, ensure_ascii=False))
    return 0


def cmd_run(a) -> int:
    engine = _engine(a.engine)
    log = ProbeLog(run_id=a.run_id or a.strategy)
    sessions: Dict[str, ProbeSession] = {
        sid: ProbeSession(sid, _db_path(a.warehouse_dir, sid, engine), engine, log, sql_budget=a.sql_budget,
                          actor=a.strategy) for sid in a.source}
    conf = None
    if a.confirmations:
        with open(a.confirmations, encoding="utf-8") as f:
            conf = json.load(f)
    try:
        mod = STRATEGIES[a.strategy]
        pkg = mod.run(sessions, conf) if a.strategy == "evidence_driven" else mod.run(sessions)
    finally:
        for s in sessions.values():
            s.close()
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "package.json"), "w", encoding="utf-8") as f:
        json.dump(pkg, f, ensure_ascii=False, indent=2, default=str)
    with open(os.path.join(a.out, "probes.jsonl"), "w", encoding="utf-8") as f:
        for e in log.entries:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
    with open(os.path.join(a.out, "decision_package.md"), "w", encoding="utf-8") as f:
        f.write(render_markdown(pkg, log, f"接入决策包：{a.strategy}"))
    errs = validate(pkg, log)
    print(json.dumps({"out": a.out, "engine": engine, "sql": sum(1 for e in log.entries if e["op"] == "sql"),
                      "validation_errors": errs}, ensure_ascii=False))
    return 0


def cmd_kit(a) -> int:
    engine = _engine(a.engine)
    os.makedirs(os.path.join(a.out, "s01"), exist_ok=True)
    wh = os.path.join(a.out, "warehouse")
    os.makedirs(wh, exist_ok=True)
    for f in ("__init__.py", "engine.py", "probe.py"):
        shutil.copy(os.path.join(HERE, "s01", f), os.path.join(a.out, "s01", f))
    shutil.copy(os.path.join(HERE, "probe_cli.py"), a.out)
    shutil.copy(os.path.join(HERE, "agent_runs", "PACKAGE_SCHEMA_V2.md"), a.out)
    with open(os.path.join(HERE, "agent_runs", "TASK_CARD_V2.md"), encoding="utf-8") as f:
        card = f.read().replace("{SOURCES}", "、".join(f"`{s}`" for s in a.source))
    with open(os.path.join(a.out, "TASK_CARD_V2.md"), "w", encoding="utf-8") as f:
        f.write(card)
    for sid in a.source:
        shutil.copy(_db_path(a.warehouse_dir, sid, engine), wh)
    print(json.dumps({"kit": a.out, "sources": a.source, "engine": engine,
                      "next": f"在 {a.out} 里让 Agent 只通过 probe_cli.py 探查（--log probes.jsonl --run-id <编号> --source <源>），"
                              "写出 package.json；然后用 score_cli.py 评分"}, ensure_ascii=False))
    return 0


def cmd_replay(a) -> int:
    engine = _engine(a.engine)
    log = ProbeLog.load_jsonl(a.probes)
    paths = {sid: _db_path(a.warehouse_dir, sid, engine) for sid in a.source}
    rp = replay(log, paths, engine)
    print(json.dumps({k: rp[k] for k in ("engine", "sql_ok_entries", "reproduced", "hash_mismatch", "replay_error",
                                         "metadata_entries", "metadata_match", "all_reproduced")}, ensure_ascii=False))
    return 0 if rp["all_reproduced"] and rp["metadata_match"] == rp["metadata_entries"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--world", action="append", required=True, metavar="SID=PATH")
    b.add_argument("--out", required=True)
    b.add_argument("--engine", default="auto", choices=["auto", "duckdb", "sqlite"])
    r = sub.add_parser("run")
    r.add_argument("--strategy", required=True, choices=sorted(STRATEGIES))
    r.add_argument("--warehouse-dir", required=True)
    r.add_argument("--source", action="append", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--confirmations", default=None)
    r.add_argument("--sql-budget", type=int, default=None)
    r.add_argument("--run-id", default=None)
    r.add_argument("--engine", default="auto", choices=["auto", "duckdb", "sqlite"])
    k = sub.add_parser("kit")
    k.add_argument("--warehouse-dir", required=True)
    k.add_argument("--source", action="append", required=True)
    k.add_argument("--out", required=True)
    k.add_argument("--engine", default="auto", choices=["auto", "duckdb", "sqlite"])
    p = sub.add_parser("replay")
    p.add_argument("--warehouse-dir", required=True)
    p.add_argument("--source", action="append", required=True)
    p.add_argument("--probes", required=True)
    p.add_argument("--engine", default="auto", choices=["auto", "duckdb", "sqlite"])
    a = ap.parse_args(argv)
    try:
        return {"build": cmd_build, "run": cmd_run, "kit": cmd_kit, "replay": cmd_replay}[a.cmd](a)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as e:
        print(f"输入有误：{type(e).__name__}: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
