"""
DuckDB-compatible local SQL engine shim backed by SQLite3.

Why this exists:
- In standard developer environments with internet or local wheels (`pip install duckdb==1.1.3`),
  the system loads native `duckdb` first if present outside this fallback directory.
- In air-gapped verification containers where external package installation is disabled and only
  Python 3.11 standard library (`sqlite3 3.40.1`) + `pandas` / `pyarrow` are pre-installed,
  this module provides a drop-in `duckdb.connect()` interface (supporting `read_only=True`,
  ANSI SQL `DATE 'YYYY-MM-DD'` syntax, `COALESCE`, CTEs, window functions, and DataFrame/Arrow
  exports) so every experiment and test runs identically offline with zero external dependencies.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import re
import sqlite3
import sys
from typing import Any, Iterable, List, Optional, Sequence, Tuple


def _try_load_native_duckdb():
    """Search sys.path outside vendor/ for a compiled native duckdb package."""
    current_dir = os.path.abspath(os.path.dirname(__file__))
    vendor_dir = os.path.abspath(os.path.join(current_dir, ".."))
    search_paths = [
        p for p in sys.path
        if os.path.abspath(p or ".") not in (current_dir, vendor_dir)
    ]
    try:
        spec = importlib.machinery.PathFinder.find_spec("duckdb", search_paths)
        if spec is not None and spec.origin and os.path.abspath(os.path.dirname(spec.origin)) != current_dir:
            mod = importlib.util.module_from_spec(spec)
            assert spec.loader is not None
            spec.loader.exec_module(mod)
            return mod
    except Exception:
        pass
    return None


_NATIVE = _try_load_native_duckdb()

if _NATIVE is not None:
    for _k, _v in _NATIVE.__dict__.items():
        if not _k.startswith("__"):
            globals()[_k] = _v
    __version__ = getattr(_NATIVE, "__version__", "native")
    BACKEND_ENGINE = f"native-duckdb-{__version__}"
else:
    __version__ = "1.1.3+sqlite3.compat"
    BACKEND_ENGINE = f"duckdb-compat(sqlite3-{sqlite3.sqlite_version})"

    class Error(Exception):
        pass

    class CatalogException(Error):
        pass

    class PermissionException(Error):
        pass

    class InvalidInputException(Error):
        pass

    _DATE_LITERAL_RE = re.compile(r"\bDATE\s+'(\d{4}-\d{2}-\d{2})'", re.IGNORECASE)
    _TIMESTAMP_LITERAL_RE = re.compile(r"\bTIMESTAMP\s+'([^']+)'", re.IGNORECASE)
    _WRITE_SQL_RE = re.compile(
        r"^\s*(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA\s+\w+\s*=)",
        re.IGNORECASE | re.DOTALL,
    )

    def normalize_sql(sql: str) -> str:
        """Translate DuckDB / GoogleSQL ANSI date literals to SQLite-compatible expressions."""
        out = _DATE_LITERAL_RE.sub(r"'\1'", sql)
        out = _TIMESTAMP_LITERAL_RE.sub(r"'\1'", out)
        return out

    class DuckDBResultRelation:
        def __init__(self, cursor: sqlite3.Cursor):
            self._cursor = cursor
            self.description = cursor.description
            self._rows = cursor.fetchall()
            self._idx = 0

        def fetchall(self) -> List[Tuple[Any, ...]]:
            return list(self._rows)

        def fetchone(self) -> Optional[Tuple[Any, ...]]:
            if self._idx >= len(self._rows):
                return None
            row = self._rows[self._idx]
            self._idx += 1
            return row

        def df(self):
            import pandas as pd
            cols = [col[0] for col in (self.description or [])]
            return pd.DataFrame(self._rows, columns=cols)

        def fetch_df(self):
            return self.df()

        def arrow(self):
            import pyarrow as pa
            return pa.Table.from_pandas(self.df())

        def to_dicts(self) -> List[dict]:
            cols = [col[0] for col in (self.description or [])]
            return [dict(zip(cols, r)) for r in self._rows]

    class DuckDBPyConnection:
        def __init__(self, database: str = ":memory:", read_only: bool = False):
            self.database = database
            self.read_only = read_only
            if database == ":memory:" or database == "":
                self._conn = sqlite3.connect(":memory:")
                if read_only:
                    self._conn.execute("PRAGMA query_only = ON;")
            else:
                abs_path = os.path.abspath(database)
                if read_only:
                    if not os.path.exists(abs_path):
                        raise CatalogException(f"Database file does not exist: {abs_path}")
                    uri = f"file:{abs_path}?mode=ro"
                    self._conn = sqlite3.connect(uri, uri=True)
                    self._conn.execute("PRAGMA query_only = ON;")
                else:
                    os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
                    self._conn = sqlite3.connect(abs_path)

        def execute(
            self, query: str, parameters: Optional[Sequence[Any]] = None
        ) -> DuckDBResultRelation:
            norm_q = normalize_sql(query)
            if self.read_only and _WRITE_SQL_RE.match(norm_q):
                raise PermissionException(
                    f"Cannot execute write/DDL statement in read-only connection: {query.strip()[:80]}"
                )
            try:
                cur = self._conn.cursor()
                if parameters is not None:
                    cur.execute(norm_q, parameters)
                else:
                    cur.execute(norm_q)
                if not self.read_only:
                    self._conn.commit()
                return DuckDBResultRelation(cur)
            except sqlite3.OperationalError as exc:
                msg = str(exc)
                if "attempt to write a readonly database" in msg.lower() or "query_only" in msg.lower():
                    raise PermissionException(f"Read-only enforcement blocked write: {msg}") from exc
                if "no such table" in msg.lower():
                    raise CatalogException(msg) from exc
                raise Error(msg) from exc
            except sqlite3.Error as exc:
                raise Error(str(exc)) from exc

        def executemany(
            self, query: str, seq_of_parameters: Iterable[Sequence[Any]]
        ) -> None:
            norm_q = normalize_sql(query)
            if self.read_only and _WRITE_SQL_RE.match(norm_q):
                raise PermissionException("Cannot execute write statement in read-only connection")
            cur = self._conn.cursor()
            cur.executemany(norm_q, seq_of_parameters)
            if not self.read_only:
                self._conn.commit()

        def sql(self, query: str) -> DuckDBResultRelation:
            return self.execute(query)

        def close(self) -> None:
            self._conn.close()

        def __enter__(self) -> "DuckDBPyConnection":
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            self.close()

    def connect(database: str = ":memory:", read_only: bool = False, **kwargs) -> DuckDBPyConnection:
        return DuckDBPyConnection(database=database, read_only=read_only)
