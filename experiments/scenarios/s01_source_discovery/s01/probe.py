"""受限探查会话：只读、样本行数上限、SQL 预算，每次调用写入探查日志。

探查日志是抽样成本与断言证据的唯一来源。决策包里的 evidence 字段引用日志中的 probe_id。
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .engine import ReadOnlyConnection

DEFAULT_SAMPLE_ROW_CAP = 20
_AGG_RE = re.compile(r"\b(COUNT|SUM|MIN|MAX|AVG)\s*\(|\bGROUP\s+BY\b", re.I)


class ProbeBudgetExceeded(RuntimeError):
    pass


def result_sha256(columns: List[str], rows: List[tuple]) -> str:
    payload = json.dumps({"c": columns, "r": [list(r) for r in rows]}, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def classify_sql(sql: str) -> str:
    """aggregate：结果是汇总统计；sample：直接返回明细行（计入样本量）。"""
    return "aggregate" if _AGG_RE.search(sql) else "sample"


@dataclass
class ProbeLog:
    run_id: str
    entries: List[Dict[str, Any]] = field(default_factory=list)
    jsonl_path: Optional[str] = None

    def next_id(self) -> str:
        return f"{self.run_id}:P{len(self.entries) + 1:03d}"

    def append(self, entry: Dict[str, Any]) -> None:
        self.entries.append(entry)
        if self.jsonl_path:
            with open(self.jsonl_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

    def ids(self) -> set:
        return {e["probe_id"] for e in self.entries}

    def by_id(self) -> Dict[str, Dict[str, Any]]:
        return {e["probe_id"]: e for e in self.entries}

    @classmethod
    def load_jsonl(cls, path: str) -> "ProbeLog":
        entries = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))
        run_id = entries[0]["probe_id"].split(":")[0] if entries else "empty"
        return cls(run_id=run_id, entries=entries)


def sampling_cost(log: ProbeLog, source_id: Optional[str] = None) -> Dict[str, Any]:
    es = [e for e in log.entries if source_id is None or e.get("source_id") == source_id]
    sql = [e for e in es if e["op"] == "sql"]
    ok = [e for e in sql if e.get("status") == "ok"]
    return {
        "metadata_calls": sum(1 for e in es if e["op"] in ("list_tables", "describe")),
        "sql_count": len(sql),
        "sql_errors": sum(1 for e in sql if e.get("status") != "ok"),
        "aggregate_sql": sum(1 for e in ok if e.get("kind") == "aggregate"),
        "sample_sql": sum(1 for e in ok if e.get("kind") == "sample"),
        "rows_returned": sum(e.get("rows_returned", 0) for e in ok),
        "sample_rows_returned": sum(e.get("rows_returned", 0) for e in ok if e.get("kind") == "sample"),
    }


class ProbeSession:
    def __init__(
        self,
        source_id: str,
        db_path: str,
        engine: str,
        log: ProbeLog,
        sample_row_cap: int = DEFAULT_SAMPLE_ROW_CAP,
        sql_budget: Optional[int] = None,
        actor: str = "unknown",
    ):
        self.source_id = source_id
        self.engine = engine
        self.log = log
        self.sample_row_cap = sample_row_cap
        self.sql_budget = sql_budget
        self.actor = actor
        self._con = ReadOnlyConnection(engine, db_path)

    def close(self) -> None:
        self._con.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @property
    def sql_used(self) -> int:
        return sum(1 for e in self.log.entries if e["op"] == "sql" and e.get("source_id") == self.source_id)

    def budget_left(self) -> Optional[int]:
        return None if self.sql_budget is None else self.sql_budget - self.sql_used

    def _record(self, op: str, **kw) -> Dict[str, Any]:
        entry = {"probe_id": self.log.next_id(), "source_id": self.source_id, "op": op, "actor": self.actor,
                 "engine": self.engine}
        entry.update(kw)
        self.log.append(entry)
        return entry

    def list_tables(self) -> List[str]:
        tables = self._con.list_tables()
        self._record("list_tables", result=tables)
        return tables

    def describe(self, table: str) -> List[dict]:
        cols = self._con.describe(table)
        self._record("describe", table=table, result=cols)
        return cols

    def query(self, sql: str, purpose: str, hypothesis: Optional[str] = None) -> "ProbeResult":
        if self.sql_budget is not None and self.sql_used >= self.sql_budget:
            raise ProbeBudgetExceeded(f"{self.source_id}: SQL 预算 {self.sql_budget} 已用完")
        t0 = time.perf_counter()
        try:
            cols, rows = self._con.query(sql)
        except Exception as e:  # 记录失败并上抛
            entry = self._record("sql", sql=sql, purpose=purpose, hypothesis=hypothesis, status="error",
                                 error=f"{type(e).__name__}: {str(e)[:300]}", kind=classify_sql(sql))
            raise ProbeError(entry["probe_id"], str(e)) from e
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 3)
        capped = rows[: self.sample_row_cap]
        entry = self._record(
            "sql", sql=sql, purpose=purpose, hypothesis=hypothesis, status="ok", kind=classify_sql(sql),
            columns=cols, rows=[list(r) for r in capped], rows_returned=len(capped), result_rows=len(rows),
            truncated=len(rows) > len(capped), result_sha256=result_sha256(cols, rows),
            rows_sha256=result_sha256([], rows), elapsed_ms=elapsed_ms,
        )
        return ProbeResult(entry["probe_id"], cols, capped, len(rows) > len(capped))


class ProbeError(RuntimeError):
    def __init__(self, probe_id: str, msg: str):
        super().__init__(msg)
        self.probe_id = probe_id


@dataclass
class ProbeResult:
    probe_id: str
    columns: List[str]
    rows: List[tuple]
    truncated: bool

    def one(self) -> tuple:
        return self.rows[0]

    def scalar(self) -> Any:
        return self.rows[0][0]

    def dicts(self) -> List[Dict[str, Any]]:
        return [dict(zip(self.columns, r)) for r in self.rows]
