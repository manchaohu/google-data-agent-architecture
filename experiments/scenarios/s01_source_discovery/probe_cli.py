#!/usr/bin/env python3
"""真实 Agent 使用的只读探查入口。每次调用追加一条探查日志（JSONL）。

  python3 probe_cli.py --log probes.jsonl --source src_a tables
  python3 probe_cli.py --log probes.jsonl --source src_a describe ord_header
  python3 probe_cli.py --log probes.jsonl --source src_a sql "SELECT COUNT(*) FROM ord_header" --purpose "行数"

数仓文件位置由 --warehouse-dir 指定（默认 ./warehouse）。查询返回行数上限 20，SQL 总预算默认每个数据源 80 次。
"""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from s01.engine import default_engine  # noqa: E402
from s01.probe import ProbeBudgetExceeded, ProbeError, ProbeLog, ProbeSession  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True)
    ap.add_argument("--source", required=True, help="数据源编号，对应 <warehouse-dir>/<source>_full.duckdb（或 .sqlite）")
    ap.add_argument("--warehouse-dir", default=os.path.join(HERE, "warehouse"))
    ap.add_argument("--engine", default=None)
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--budget", type=int, default=80)
    ap.add_argument("--actor", default="agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tables")
    d = sub.add_parser("describe")
    d.add_argument("table")
    s = sub.add_parser("sql")
    s.add_argument("sql")
    s.add_argument("--purpose", required=True)
    a = ap.parse_args(argv)

    engine = a.engine or default_engine()
    suffix = ".duckdb" if engine == "duckdb" else ".sqlite"
    db_path = os.path.join(a.warehouse_dir, f"{a.source}_full{suffix}")
    if os.path.exists(a.log):
        log = ProbeLog.load_jsonl(a.log)
        log.jsonl_path = a.log
        if a.run_id and log.entries and log.run_id != a.run_id:
            print(json.dumps({"error": "run_id 与已有日志不一致"}, ensure_ascii=False))
            return 2
    else:
        log = ProbeLog(run_id=a.run_id or "agent", jsonl_path=a.log)
    sess = ProbeSession(a.source, db_path, engine, log, sql_budget=a.budget, actor=a.actor)
    try:
        if a.cmd == "tables":
            out = {"probe_id": None, "tables": sess.list_tables()}
        elif a.cmd == "describe":
            out = {"probe_id": None, "columns": sess.describe(a.table)}
        else:
            r = sess.query(a.sql, purpose=a.purpose)
            out = {"probe_id": r.probe_id, "columns": r.columns, "rows": [list(x) for x in r.rows],
                   "truncated": r.truncated}
        out["probe_id"] = log.entries[-1]["probe_id"]
        print(json.dumps(out, ensure_ascii=False, default=str))
        return 0
    except ProbeBudgetExceeded as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        return 3
    except ProbeError as e:
        print(json.dumps({"probe_id": e.probe_id, "error": str(e)}, ensure_ascii=False))
        return 1
    except Exception as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))
        return 1
    finally:
        sess.close()


if __name__ == "__main__":
    sys.exit(main())
