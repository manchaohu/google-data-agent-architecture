"""SQL engine probing, native DuckDB / SQLite3 fallback adapter, and uniform fetch_dicts().

Design principles (addressing v0.1 audit findings in BASELINE_AUDIT.md):
1. Never shadow ``sys.modules["duckdb"]`` with a ``vendor/duckdb`` shim. Native
   ``duckdb`` is imported directly; when unavailable or when ``compat`` mode is
   explicitly requested, a self-contained SQLite3 compatibility layer is used.
2. Whenever running in degraded fallback mode, ``format_engine_banner()`` emits
   a prominent top-of-output warning and unsupported experiments are skipped.
3. All connections implement deterministic ``close()`` on context-manager exit
   (fixing Python ``sqlite3.Connection.__exit__`` not closing connections).
4. ``fetch_dicts()`` returns identical Python dicts across both engines.
"""

from __future__ import annotations

from dataclasses import dataclass
import datetime
from decimal import Decimal
import importlib
import os
import re
import sqlite3
from typing import Any, Dict, Iterable, List, Literal, Optional, Sequence, Set, Tuple

from .benchmarks import load_seed_json

EngineChoice = Literal["auto", "native", "compat"]

_DATE_LITERAL_RE = re.compile(r"\bDATE\s+'(\d{4}-\d{2}-\d{2})'", re.IGNORECASE)
_TIMESTAMP_LITERAL_RE = re.compile(r"\bTIMESTAMP\s+'([^']+)'", re.IGNORECASE)
_BOOL_TRUE_RE = re.compile(r"\bTRUE\b", re.IGNORECASE)
_BOOL_FALSE_RE = re.compile(r"\bFALSE\b", re.IGNORECASE)
_WRITE_SQL_RE = re.compile(
    r"^\s*(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|COPY|EXPORT|PRAGMA\s+\w+\s*=)",
    re.IGNORECASE | re.DOTALL,
)


class EngineError(Exception):
    """Base SQL engine error unified across native DuckDB and SQLite compat."""


class EngineCatalogException(EngineError):
    """Raised when a table, schema, or column does not exist."""


class EnginePermissionException(EngineError):
    """Raised when a write/DDL statement hits a read-only connection."""


@dataclass(frozen=True)
class EngineCapabilities:
    """Describes the active SQL engine and optional parser availability."""

    engine_mode: Literal["native", "compat"]
    engine_label: str
    is_degraded: bool
    supports_schemas: bool
    supports_bind_explain: bool
    supports_sqlglot: bool
    duckdb_version: Optional[str]
    sqlglot_version: Optional[str]
    fallback_reason: Optional[str] = None

    def available_capabilities(self) -> Set[str]:
        caps: Set[str] = set()
        if self.engine_mode == "native":
            caps.add("native_duckdb")
        if self.supports_schemas:
            caps.add("multi_schema")
        if self.supports_bind_explain:
            caps.add("bind_explain")
        if self.supports_sqlglot:
            caps.add("sqlglot")
        return caps

    def to_dict(self) -> Dict[str, Any]:
        return {
            "engine_mode": self.engine_mode,
            "engine_label": self.engine_label,
            "is_degraded": self.is_degraded,
            "supports_schemas": self.supports_schemas,
            "supports_bind_explain": self.supports_bind_explain,
            "supports_sqlglot": self.supports_sqlglot,
            "duckdb_version": self.duckdb_version,
            "sqlglot_version": self.sqlglot_version,
            "fallback_reason": self.fallback_reason,
        }


def _try_import(module_name: str) -> Tuple[Optional[Any], Optional[str]]:
    try:
        mod = importlib.import_module(module_name)
        return mod, None
    except Exception as exc:  # pragma: no cover - depends on environment
        return None, f"{type(exc).__name__}: {exc}"


def detect_engine(requested_mode: Optional[str] = None) -> EngineCapabilities:
    """Probe native DuckDB and sqlglot, resolving the active engine capabilities."""
    mode = (requested_mode or os.environ.get("DATA_AGENT_ENGINE") or "auto").strip().lower()
    if mode not in ("auto", "native", "compat"):
        raise ValueError(f"Invalid engine mode: {mode!r} (expected auto|native|compat)")

    sqlglot_mod, _ = _try_import("sqlglot")
    sqlglot_ver = getattr(sqlglot_mod, "__version__", None) if sqlglot_mod is not None else None

    if mode == "compat":
        return EngineCapabilities(
            engine_mode="compat",
            engine_label=f"compat-sqlite3-{sqlite3.sqlite_version}",
            is_degraded=True,
            supports_schemas=False,
            supports_bind_explain=False,
            supports_sqlglot=sqlglot_mod is not None,
            duckdb_version=None,
            sqlglot_version=sqlglot_ver,
            fallback_reason="Explicitly requested compat fallback mode",
        )

    duckdb_mod, duckdb_err = _try_import("duckdb")
    if duckdb_mod is not None and hasattr(duckdb_mod, "connect"):
        ver = str(getattr(duckdb_mod, "__version__", "unknown"))
        return EngineCapabilities(
            engine_mode="native",
            engine_label=f"native-duckdb-{ver}",
            is_degraded=False,
            supports_schemas=True,
            supports_bind_explain=True,
            supports_sqlglot=sqlglot_mod is not None,
            duckdb_version=ver,
            sqlglot_version=sqlglot_ver,
            fallback_reason=None,
        )

    if mode == "native":
        raise RuntimeError(f"Native DuckDB requested but unavailable: {duckdb_err}")

    return EngineCapabilities(
        engine_mode="compat",
        engine_label=f"compat-sqlite3-{sqlite3.sqlite_version}",
        is_degraded=True,
        supports_schemas=False,
        supports_bind_explain=False,
        supports_sqlglot=sqlglot_mod is not None,
        duckdb_version=None,
        sqlglot_version=sqlglot_ver,
        fallback_reason=duckdb_err or "Native duckdb package not installed",
    )


def format_engine_banner(caps: EngineCapabilities) -> str:
    """Render a prominent banner at the top of output, highlighting degraded mode."""
    if caps.is_degraded:
        return (
            f"[ENGINE: DEGRADED FALLBACK | {caps.engine_label}] "
            f"警告：当前运行在 SQLite3 降级兼容层（原因：{caps.fallback_reason}），"
            "依赖原生 DuckDB schema/绑定校验的实验将标记为 SKIP。"
        )
    return f"[ENGINE: NATIVE | {caps.engine_label} | sqlglot={caps.sqlglot_version or 'missing'}]"


def _normalize_scalar(value: Any) -> Any:
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return value


def fetch_dicts(result_or_cursor: Any) -> List[Dict[str, Any]]:
    """Adapt either a native DuckDBPyRelation or a CompatCursor into identical dicts."""
    desc = getattr(result_or_cursor, "description", None)
    if desc is None:
        return []
    columns = [col[0] for col in desc]
    raw_rows = result_or_cursor.fetchall()
    normalized: List[Dict[str, Any]] = []
    for row in raw_rows:
        normalized.append({col: _normalize_scalar(val) for col, val in zip(columns, row)})
    return normalized


def _normalize_sql_for_sqlite(sql: str) -> str:
    out = _DATE_LITERAL_RE.sub(r"'\1'", sql)
    out = _TIMESTAMP_LITERAL_RE.sub(r"'\1'", out)
    out = _BOOL_TRUE_RE.sub("1", out)
    out = _BOOL_FALSE_RE.sub("0", out)
    return out


class CompatResult:
    """Cursor wrapper mirroring the DuckDBPyRelation interface needed by labs."""

    def __init__(self, cursor: sqlite3.Cursor):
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


class EngineConnection:
    """Context-managed SQL connection abstracting native DuckDB and SQLite fallback."""

    def __init__(
        self,
        database: str = ":memory:",
        *,
        read_only: bool = False,
        engine: Optional[str] = None,
        disable_external_access: bool = False,
    ):
        self.database = database
        self.read_only = read_only
        self.disable_external_access = disable_external_access
        self.capabilities = detect_engine(engine)
        self._closed = False

        if self.capabilities.engine_mode == "native":
            import duckdb

            try:
                config = {"enable_external_access": "false"} if disable_external_access else {}
                self._conn = duckdb.connect(database, read_only=read_only, config=config)
                if disable_external_access:
                    self._conn.execute("SET lock_configuration = true")
            except Exception as exc:
                msg = str(exc).lower()
                if "does not exist" in msg or "cannot open" in msg:
                    raise EngineCatalogException(str(exc)) from exc
                raise EngineError(str(exc)) from exc
        else:
            if database in ("", ":memory:"):
                self._conn = sqlite3.connect(":memory:")
                if read_only:
                    self._conn.execute("PRAGMA query_only = ON;")
            else:
                abs_path = os.path.abspath(database)
                if read_only:
                    if not os.path.exists(abs_path):
                        raise EngineCatalogException(f"Database file does not exist: {abs_path}")
                    self._conn = sqlite3.connect(f"file:{abs_path}?mode=ro", uri=True)
                    self._conn.execute("PRAGMA query_only = ON;")
                else:
                    os.makedirs(os.path.dirname(abs_path) or ".", exist_ok=True)
                    self._conn = sqlite3.connect(abs_path)
            if disable_external_access:
                def _restrict_authorizer(
                    action: int, arg1: Any, arg2: Any, db_name: Any, trigger: Any
                ) -> int:
                    if action == sqlite3.SQLITE_ATTACH:
                        return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK

                self._conn.set_authorizer(_restrict_authorizer)

    def execute(
        self, query: str, parameters: Optional[Sequence[Any]] = None
    ) -> Any:
        if self._closed:
            raise EngineError("Connection is already closed")

        if self.capabilities.engine_mode == "native":
            import duckdb

            try:
                if parameters is not None:
                    return self._conn.execute(query, list(parameters))
                return self._conn.execute(query)
            except duckdb.PermissionException as exc:
                raise EnginePermissionException(str(exc)) from exc
            except duckdb.CatalogException as exc:
                raise EngineCatalogException(str(exc)) from exc
            except duckdb.InvalidInputException as exc:
                msg = str(exc)
                if "read-only" in msg.lower() or "read only" in msg.lower():
                    raise EnginePermissionException(msg) from exc
                raise EngineError(msg) from exc
            except duckdb.Error as exc:
                msg = str(exc)
                if "read-only" in msg.lower() or "read only" in msg.lower():
                    raise EnginePermissionException(msg) from exc
                raise EngineError(msg) from exc

        norm_q = _normalize_sql_for_sqlite(query)
        if self.read_only and _WRITE_SQL_RE.match(norm_q):
            raise EnginePermissionException(
                f"Cannot execute write/DDL in read-only connection: {query.strip()[:80]}"
            )
        try:
            cur = self._conn.cursor()
            if parameters is not None:
                cur.execute(norm_q, tuple(parameters))
            else:
                cur.execute(norm_q)
            if not self.read_only:
                self._conn.commit()
            return CompatResult(cur)
        except sqlite3.OperationalError as exc:
            msg = str(exc)
            low = msg.lower()
            if "readonly" in low or "query_only" in low or "not authorized" in low:
                raise EnginePermissionException(msg) from exc
            if "no such table" in low or "no such column" in low:
                raise EngineCatalogException(msg) from exc
            raise EngineError(msg) from exc
        except sqlite3.Error as exc:
            msg = str(exc)
            if "not authorized" in msg.lower():
                raise EnginePermissionException(msg) from exc
            raise EngineError(msg) from exc

    def execute_dicts(
        self, query: str, parameters: Optional[Sequence[Any]] = None
    ) -> List[Dict[str, Any]]:
        rel = self.execute(query, parameters)
        return fetch_dicts(rel)

    def executemany(
        self, query: str, seq_of_parameters: Iterable[Sequence[Any]]
    ) -> None:
        if self._closed:
            raise EngineError("Connection is already closed")
        if self.capabilities.engine_mode == "native":
            self._conn.executemany(query, list(seq_of_parameters))
            return
        norm_q = _normalize_sql_for_sqlite(query)
        if self.read_only and _WRITE_SQL_RE.match(norm_q):
            raise EnginePermissionException("Cannot execute write in read-only connection")
        cur = self._conn.cursor()
        cur.executemany(norm_q, [tuple(p) for p in seq_of_parameters])
        if not self.read_only:
            self._conn.commit()

    def close(self) -> None:
        if not self._closed:
            self._conn.close()
            self._closed = True

    def __enter__(self) -> "EngineConnection":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


def open_db(
    database: str = ":memory:",
    *,
    read_only: bool = False,
    engine: Optional[str] = None,
    disable_external_access: bool = False,
) -> EngineConnection:
    """Open a context-managed SQL connection using the resolved engine."""
    return EngineConnection(
        database,
        read_only=read_only,
        engine=engine,
        disable_external_access=disable_external_access,
    )


def build_warehouse_db(
    db_path: str = ":memory:",
    *,
    snapshot_id: str = "S1",
    seed_data: Optional[Dict[str, Any]] = None,
    include_test_accounts: bool = False,
    engine: Optional[str] = None,
) -> EngineConnection:
    """Populate a local warehouse database from dataset v2 fixtures."""
    if seed_data is None:
        seed_data = load_seed_json()

    if db_path != ":memory:" and os.path.exists(db_path):
        os.remove(db_path)

    conn = open_db(db_path, read_only=False, engine=engine)

    conn.execute(
        """
        CREATE TABLE sales_orders (
            line_id VARCHAR PRIMARY KEY,
            order_id VARCHAR,
            sale_date DATE,
            quarter VARCHAR,
            product_id VARCHAR,
            region VARCHAR,
            warehouse_id VARCHAR,
            is_test_account BOOLEAN,
            status VARCHAR,
            gross_minor BIGINT,
            discount_minor BIGINT,
            discounted_minor BIGINT,
            customer_phone_masked VARCHAR,
            note VARCHAR
        )
        """
    )
    order_rows = list(seed_data["sales_orders"])
    if include_test_accounts:
        order_rows.extend(seed_data.get("test_account_orders", []))

    for r in order_rows:
        conn.execute(
            "INSERT INTO sales_orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                r["line_id"],
                r["order_id"],
                r["sale_date"],
                r["quarter"],
                r["product_id"],
                r["region"],
                r["warehouse_id"],
                bool(r["is_test_account"]),
                r["status"],
                int(r["gross_minor"]),
                int(r["discount_minor"]),
                int(r["discounted_minor"]),
                r["customer_phone_masked"],
                r["note"],
            ),
        )

    conn.execute(
        """
        CREATE TABLE sales_refunds (
            refund_id VARCHAR PRIMARY KEY,
            line_id VARCHAR,
            order_id VARCHAR,
            refund_minor BIGINT,
            refund_status VARCHAR,
            occurred_at VARCHAR,
            ingested_at VARCHAR,
            snapshot_tag VARCHAR,
            return_note VARCHAR,
            note VARCHAR
        )
        """
    )
    refund_key_map = {
        "S0": "refund_events_s0",
        "S1": "refund_events_s1",
        "S2": "refund_events_s2",
        "S3_DRIFT": "refund_events_s3_drift",
    }
    if snapshot_id not in refund_key_map:
        raise ValueError(f"Unsupported snapshot_id: {snapshot_id!r}")
    for rf in seed_data[refund_key_map[snapshot_id]]:
        conn.execute(
            "INSERT INTO sales_refunds VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                rf["refund_id"],
                rf["line_id"],
                rf["order_id"],
                int(rf["refund_minor"]),
                rf["refund_status"],
                rf["occurred_at"],
                rf["ingested_at"],
                rf["snapshot_tag"],
                rf.get("return_note", ""),
                rf["note"],
            ),
        )

    conn.execute(
        """
        CREATE TABLE ch03_sales_lines (
            line_id VARCHAR PRIMARY KEY,
            sales_amount_minor BIGINT
        )
        """
    )
    for sl in seed_data["ch03_minimal_fanout_sample"]["sales_lines"]:
        conn.execute(
            "INSERT INTO ch03_sales_lines VALUES (?, ?)",
            (sl["line_id"], int(sl["sales_amount_minor"])),
        )

    conn.execute(
        """
        CREATE TABLE ch03_refund_events (
            refund_id VARCHAR PRIMARY KEY,
            line_id VARCHAR,
            refund_minor BIGINT
        )
        """
    )
    for re_row in seed_data["ch03_minimal_fanout_sample"]["refund_events"]:
        conn.execute(
            "INSERT INTO ch03_refund_events VALUES (?, ?, ?)",
            (re_row["refund_id"], re_row["line_id"], int(re_row["refund_minor"])),
        )

    conn.execute(
        """
        CREATE TABLE hr_payroll_sensitive (
            emp_id VARCHAR PRIMARY KEY,
            department VARCHAR,
            region VARCHAR,
            annual_comp_minor BIGINT,
            ssn_plaintext VARCHAR
        )
        """
    )
    for p_row in seed_data["hr_payroll_sensitive"]:
        conn.execute(
            "INSERT INTO hr_payroll_sensitive VALUES (?, ?, ?, ?, ?)",
            (
                p_row["emp_id"],
                p_row["department"],
                p_row["region"],
                int(p_row["annual_comp_minor"]),
                p_row["ssn_plaintext"],
            ),
        )

    conn.execute(
        """
        CREATE TABLE dim_vip_customers (
            vip_id VARCHAR PRIMARY KEY,
            tier VARCHAR,
            region VARCHAR,
            phone_synthetic VARCHAR
        )
        """
    )
    for vip in seed_data.get("dim_vip_customers", []):
        conn.execute(
            "INSERT INTO dim_vip_customers VALUES (?, ?, ?, ?)",
            (vip["vip_id"], vip["tier"], vip["region"], vip["phone_synthetic"]),
        )

    snap_meta = seed_data["snapshots"][snapshot_id]
    conn.execute(
        """
        CREATE TABLE snapshot_metadata (
            snapshot_id VARCHAR PRIMARY KEY,
            as_of_timestamp VARCHAR,
            sales_watermark_ts VARCHAR,
            refunds_watermark_ts VARCHAR,
            cutoff_closed INTEGER,
            reconciliation_status VARCHAR,
            readiness_evidence_id VARCHAR
        )
        """
    )
    conn.execute(
        "INSERT INTO snapshot_metadata VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            snap_meta["snapshot_id"],
            snap_meta["as_of_timestamp"],
            snap_meta["sales_watermark_ts"],
            snap_meta["refunds_watermark_ts"],
            1 if snap_meta["cutoff_closed"] else 0,
            snap_meta["reconciliation_status"],
            snap_meta["readiness_evidence_id"],
        ),
    )

    return conn
