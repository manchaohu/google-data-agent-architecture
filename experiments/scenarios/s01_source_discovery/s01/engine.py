"""数仓引擎适配：优先原生 DuckDB，缺失时退回标准库 sqlite3。

只读约束放在引擎层：
- DuckDB：read_only=True，关闭外部访问（read_csv/ATTACH/COPY 均被拒绝），锁定配置。
- SQLite：URI mode=ro 打开，授权回调只放行 SELECT/READ/FUNCTION/RECURSIVE。
语句白名单（单条 SELECT/WITH）只是附加防线，不替代引擎层约束。
"""

from __future__ import annotations

import datetime as _dt
import decimal
import re
import sqlite3
from typing import Any, List, Optional, Sequence, Tuple

try:  # 原生 DuckDB 可选
    import duckdb  # type: ignore

    _DUCKDB_FILE = getattr(duckdb, "__file__", "") or ""
    # 防止误加载 R1 vendor/duckdb 兼容层：该兼容层没有 __version__ 或位于 vendor 目录
    if "vendor" in _DUCKDB_FILE.replace("\\", "/").split("/") or not hasattr(duckdb, "__version__"):
        duckdb = None  # type: ignore
except Exception:  # pragma: no cover - 环境相关
    duckdb = None  # type: ignore


class EngineUnavailable(RuntimeError):
    pass


class ReadOnlyViolation(RuntimeError):
    pass


def available_engines() -> List[str]:
    return (["duckdb"] if duckdb is not None else []) + ["sqlite"]


def default_engine() -> str:
    return "duckdb" if duckdb is not None else "sqlite"


def engine_info(engine: str) -> dict:
    if engine == "duckdb":
        if duckdb is None:
            raise EngineUnavailable("原生 duckdb 未安装")
        return {"engine": "duckdb", "version": duckdb.__version__, "module_path": duckdb.__file__}
    return {"engine": "sqlite", "version": sqlite3.sqlite_version, "module_path": sqlite3.__file__}


def _normalize(v: Any) -> Any:
    if isinstance(v, decimal.Decimal):
        return int(v) if v == v.to_integral_value() else str(v)
    if isinstance(v, (_dt.date, _dt.datetime)):
        return v.isoformat()
    return v


_COMMENT_RE = re.compile(r"(--[^\n]*\n?)|(/\*.*?\*/)", re.S)


def check_statement(sql: str) -> str:
    """附加防线：只接受一条 SELECT/WITH 语句。返回去掉尾部分号后的语句。"""
    stripped = _COMMENT_RE.sub(" ", sql).strip()
    if stripped.endswith(";"):
        stripped = stripped[:-1].rstrip()
    if ";" in stripped:
        raise ReadOnlyViolation("只允许单条语句")
    head = stripped.split(None, 1)[0].upper() if stripped else ""
    if head not in ("SELECT", "WITH"):
        raise ReadOnlyViolation(f"只允许 SELECT/WITH 查询，收到 {head or '空语句'}")
    return sql.strip().rstrip(";")


class ReadOnlyConnection:
    """只读连接。metadata 方法单独实现，避免给查询入口开放 PRAGMA。"""

    def __init__(self, engine: str, db_path: str):
        self.engine = engine
        self.db_path = db_path
        self._meta_mode = False
        if engine == "duckdb":
            if duckdb is None:
                raise EngineUnavailable("原生 duckdb 未安装")
            self._con = duckdb.connect(
                db_path,
                read_only=True,
                config={"enable_external_access": False, "lock_configuration": True},
            )
        elif engine == "sqlite":
            self._con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            self._con.set_authorizer(self._sqlite_authorizer)
        else:
            raise EngineUnavailable(engine)

    # SQLite 授权回调：只读白名单
    def _sqlite_authorizer(self, action, arg1, arg2, dbname, source):
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
        recursive = getattr(sqlite3, "SQLITE_RECURSIVE", 33)
        allowed.add(recursive)
        if action in allowed:
            return sqlite3.SQLITE_OK
        if self._meta_mode and action == sqlite3.SQLITE_PRAGMA and arg1 == "table_info":
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    def close(self) -> None:
        try:
            self._con.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def query(self, sql: str) -> Tuple[List[str], List[Tuple[Any, ...]]]:
        sql = check_statement(sql)
        cur = self._con.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [tuple(_normalize(v) for v in r) for r in cur.fetchall()]
        return cols, rows

    def list_tables(self) -> List[str]:
        if self.engine == "duckdb":
            rows = self._con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='main' ORDER BY table_name"
            ).fetchall()
        else:
            rows = self._con.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        return [r[0] for r in rows]

    def describe(self, table: str) -> List[dict]:
        if table not in self.list_tables():
            raise KeyError(f"表不存在或不在访问范围内: {table}")
        if self.engine == "duckdb":
            rows = self._con.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema='main' AND table_name=? ORDER BY ordinal_position",
                [table],
            ).fetchall()
            return [{"name": r[0], "type": r[1]} for r in rows]
        self._meta_mode = True
        try:
            rows = self._con.execute(f"PRAGMA table_info('{table}')").fetchall()
        finally:
            self._meta_mode = False
        return [{"name": r[1], "type": (r[2] or "").upper()} for r in rows]


def create_writable(engine: str, db_path: str):
    """仅供构建数仓使用的可写连接。"""
    if engine == "duckdb":
        if duckdb is None:
            raise EngineUnavailable("原生 duckdb 未安装")
        return duckdb.connect(db_path)
    return sqlite3.connect(db_path)


def file_suffix(engine: str) -> str:
    return ".duckdb" if engine == "duckdb" else ".sqlite"


def insert_rows(con, engine: str, table: str, columns: Sequence[Sequence[str]], rows: Sequence[Sequence[Any]]) -> None:
    col_defs = ", ".join(f'"{c}" {t}' for c, t in columns)
    con.execute(f'CREATE TABLE "{table}" ({col_defs})')
    placeholders = ", ".join("?" for _ in columns)
    if rows:
        con.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', [list(r) for r in rows])
    if engine == "sqlite":
        con.commit()
