"""确定性回放：在新建的只读数仓上逐条重放探查日志，比对结果摘要。

用途：证明真实 Agent 运行时看到的数据与本次构建的数仓一致，且日志中每条成功 SQL 的结果可复现。
"""

from __future__ import annotations

import json
from typing import Any, Dict

from .engine import ReadOnlyConnection
from .probe import ProbeLog, result_sha256


def _key(row) -> str:
    return json.dumps(list(row), ensure_ascii=False, default=str)


def _same_multiset(entry: Dict[str, Any], rows) -> bool:
    if entry.get("result_rows") != entry.get("rows_returned") or len(rows) != entry.get("result_rows"):
        return False
    return sorted(_key(r) for r in rows) == sorted(_key(r) for r in entry.get("rows", []))


def replay(log: ProbeLog, warehouse_paths: Dict[str, str], engine: str) -> Dict[str, Any]:
    cons = {sid: ReadOnlyConnection(engine, p) for sid, p in warehouse_paths.items()}
    stats = {"engine": engine, "sql_ok_entries": 0, "reproduced": 0, "hash_mismatch": [], "replay_error": [],
             "reproduced_order_insensitive": [], "logged_errors_still_error": 0, "logged_errors_now_ok": [], "metadata_entries": 0, "metadata_match": 0}
    try:
        for e in log.entries:
            con = cons.get(e["source_id"])
            if con is None:
                continue
            if e["op"] == "list_tables":
                stats["metadata_entries"] += 1
                stats["metadata_match"] += int(con.list_tables() == e["result"])
                continue
            if e["op"] == "describe":
                stats["metadata_entries"] += 1
                got = con.describe(e["table"])
                stats["metadata_match"] += int([c["name"] for c in got] == [c["name"] for c in e["result"]])
                continue
            if e.get("status") != "ok":
                try:
                    con.query(e["sql"])
                    stats["logged_errors_now_ok"].append(e["probe_id"])
                except Exception:
                    stats["logged_errors_still_error"] += 1
                continue
            stats["sql_ok_entries"] += 1
            try:
                cols, rows = con.query(e["sql"])
            except Exception as ex:
                stats["replay_error"].append({"probe_id": e["probe_id"], "error": f"{type(ex).__name__}: {str(ex)[:160]}"})
                continue
            if result_sha256(cols, rows) == e["result_sha256"]:
                stats["reproduced"] += 1
            elif _same_multiset(e, rows):
                # 没有 ORDER BY 的查询，引擎可按任意顺序返回；日志里保存了完整结果时按多重集比对
                stats["reproduced"] += 1
                stats["reproduced_order_insensitive"].append(e["probe_id"])
            else:
                stats["hash_mismatch"].append(e["probe_id"])
    finally:
        for c in cons.values():
            c.close()
    stats["all_reproduced"] = stats["reproduced"] == stats["sql_ok_entries"]
    return stats
