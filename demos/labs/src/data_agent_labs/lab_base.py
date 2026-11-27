"""Base framework for Data Agent architecture companion labs (LAB_PLAN Section 5.3)."""

from __future__ import annotations

from abc import ABC, abstractmethod
import argparse
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import BOOK_COMMIT, BOOK_VERSION
from .benchmarks import get_labs_root
from .engine import EngineCapabilities, EngineConnection, detect_engine, format_engine_banner, open_db


def ensure_utf8_stdio() -> None:
    """Force UTF-8 stdout/stderr on Windows PowerShell and Linux."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


class ManagedSQLiteConnection:
    """Context-managed sqlite3 wrapper that closes the underlying file handle on exit."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        if db_path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(db_path)) or ".", exist_ok=True)
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._closed = False

    def execute(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        return self._conn.execute(sql, params)

    def executescript(self, sql_script: str) -> sqlite3.Cursor:
        return self._conn.executescript(sql_script)

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        if not self._closed:
            self._conn.close()
            self._closed = True

    def __enter__(self) -> "ManagedSQLiteConnection":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is None:
            self._conn.commit()
        else:
            self._conn.rollback()
        self.close()


@dataclass
class LabContext:
    """Per-run execution context handling args, temp workspace, and resource cleanup."""

    args: argparse.Namespace
    capabilities: EngineCapabilities
    output_dir: Path
    temp_dir: Path
    _closeables: List[Any] = field(default_factory=list)

    def register_closeable(self, obj: Any) -> Any:
        self._closeables.append(obj)
        return obj

    def open_sql_db(
        self, database: str = ":memory:", *, read_only: bool = False
    ) -> EngineConnection:
        conn = open_db(
            database,
            read_only=read_only,
            engine=self.capabilities.engine_mode,
        )
        return self.register_closeable(conn)

    def open_sqlite(self, db_path: str) -> ManagedSQLiteConnection:
        conn = ManagedSQLiteConnection(db_path)
        return self.register_closeable(conn)

    def cleanup(self) -> None:
        for obj in reversed(self._closeables):
            close_fn = getattr(obj, "close", None)
            if callable(close_fn):
                try:
                    close_fn()
                except Exception:
                    pass
        self._closeables.clear()


class BaseLab(ABC):
    """Abstract base class enforcing baseline/mechanism/boundaries + computed assertions."""

    lab_id: str = ""
    title: str = ""
    folder_name: str = ""
    book_chapters: Tuple[str, ...] = ()
    required_capabilities: Tuple[str, ...] = ()
    evidence_filename: Optional[str] = None

    def __init__(self) -> None:
        self._assertions: List[Dict[str, Any]] = []

    def register_args(self, parser: argparse.ArgumentParser) -> None:
        """Override in subclasses to expose 2-4 educational CLI parameters."""

    @abstractmethod
    def baseline(self, ctx: LabContext) -> Dict[str, Any]:
        """Run the flawed baseline without the target control mechanism."""

    @abstractmethod
    def mechanism(self, ctx: LabContext) -> Dict[str, Any]:
        """Run the governed mechanism on the same dataset."""

    @abstractmethod
    def boundaries(self, ctx: LabContext) -> Dict[str, Any]:
        """Demonstrate mechanism limits, bypass conditions, or failure edges."""

    def explain_comparison(
        self,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Optional hook returning human-readable diff and root-cause summary."""
        return {
            "baseline_summary": baseline_res.get("summary", ""),
            "mechanism_summary": mechanism_res.get("summary", ""),
            "difference": mechanism_res.get("difference", ""),
            "cause": mechanism_res.get("cause", ""),
        }

    def evidence_annotations(
        self,
        ctx: LabContext,
        baseline_res: Dict[str, Any],
        mechanism_res: Dict[str, Any],
        boundaries_res: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Optional hook returning ClaimAnnotation dicts."""
        return []

    def check(
        self,
        name: str,
        actual: Any,
        expected: Any,
        *,
        comparator: str = "eq",
        detail: str = "",
    ) -> bool:
        """Record a computed assertion without using bare ``assert``."""
        comparators: Dict[str, Callable[[Any, Any], bool]] = {
            "eq": lambda a, b: a == b,
            "ne": lambda a, b: a != b,
            "gt": lambda a, b: a > b,
            "ge": lambda a, b: a >= b,
            "lt": lambda a, b: a < b,
            "le": lambda a, b: a <= b,
            "in": lambda a, b: a in b,
            "contains": lambda a, b: b in a,
        }
        if comparator not in comparators:
            raise ValueError(f"Unsupported comparator: {comparator!r}")
        try:
            passed = bool(comparators[comparator](actual, expected))
        except Exception as exc:
            passed = False
            detail = f"{detail} (comparison error: {exc})".strip()

        self._assertions.append(
            {
                "name": name,
                "comparator": comparator,
                "actual": actual,
                "expected": expected,
                "passed": passed,
                "detail": detail,
            }
        )
        return passed

    def check_true(self, name: str, condition: bool, *, detail: str = "") -> bool:
        return self.check(name, bool(condition), True, comparator="eq", detail=detail)

    def build_parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description=f"{self.lab_id}: {self.title}")
        parser.add_argument(
            "--output-dir",
            default=None,
            help="Directory to write structured evidence JSON",
        )
        parser.add_argument(
            "--engine",
            choices=["auto", "native", "compat"],
            default=None,
            help="SQL engine mode (default: auto, or DATA_AGENT_ENGINE env var)",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            dest="json_output",
            help="Print full structured evidence JSON instead of console table",
        )
        self.register_args(parser)
        return parser

    def _default_output_dir(self) -> Path:
        folder = self.folder_name or self.lab_id.lower().replace("-", "")
        return get_labs_root() / "outputs" / folder

    def _evidence_file_name(self) -> str:
        if self.evidence_filename:
            return self.evidence_filename
        return f"{self.lab_id.lower().replace('-', '')}_evidence.json"

    def run(
        self,
        *,
        output_dir: Optional[str | Path] = None,
        engine: Optional[str] = None,
        argv: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        ensure_utf8_stdio()
        self._assertions = []

        parser = self.build_parser()
        args = parser.parse_args(list(argv) if argv is not None else [])
        if output_dir is not None:
            args.output_dir = str(output_dir)
        if engine is not None:
            args.engine = engine

        resolved_out = Path(args.output_dir) if args.output_dir else self._default_output_dir()
        resolved_out.mkdir(parents=True, exist_ok=True)

        caps = detect_engine(args.engine)
        missing_caps = sorted(set(self.required_capabilities) - caps.available_capabilities())

        t0 = time.perf_counter()
        if missing_caps:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            report: Dict[str, Any] = {
                "lab_id": self.lab_id,
                "title": self.title,
                "book_commit": BOOK_COMMIT,
                "book_version": BOOK_VERSION,
                "book_chapters": list(self.book_chapters),
                "engine": caps.to_dict(),
                "engine_banner": format_engine_banner(caps),
                "status": "SKIP",
                "skip_reason": (
                    f"Missing required engine capabilities {missing_caps} "
                    f"in {caps.engine_label}"
                ),
                "all_assertions_passed": None,
                "assertions": [],
                "elapsed_ms": elapsed_ms,
            }
            self._write_evidence(resolved_out, report)
            return report

        with tempfile.TemporaryDirectory(prefix=f"{self.lab_id.lower()}_") as tmp_path:
            ctx = LabContext(
                args=args,
                capabilities=caps,
                output_dir=resolved_out,
                temp_dir=Path(tmp_path),
            )
            try:
                baseline_res = self.baseline(ctx)
                mechanism_res = self.mechanism(ctx)
                boundaries_res = self.boundaries(ctx)
                comparison = self.explain_comparison(baseline_res, mechanism_res, boundaries_res)
                annotations = self.evidence_annotations(
                    ctx, baseline_res, mechanism_res, boundaries_res
                )
            finally:
                ctx.cleanup()

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        assertions = list(self._assertions)
        passed_count = sum(1 for a in assertions if a["passed"])
        all_passed = bool(assertions) and passed_count == len(assertions)

        report = {
            "lab_id": self.lab_id,
            "title": self.title,
            "book_commit": BOOK_COMMIT,
            "book_version": BOOK_VERSION,
            "book_chapters": list(self.book_chapters),
            "engine": caps.to_dict(),
            "engine_banner": format_engine_banner(caps),
            "status": "PASS" if all_passed else "FAIL",
            "all_assertions_passed": all_passed,
            "assertions_summary": {
                "passed": passed_count,
                "total": len(assertions),
            },
            "assertions": assertions,
            "baseline": baseline_res,
            "mechanism": mechanism_res,
            "boundaries": boundaries_res,
            "comparison": comparison,
            "evidence_annotations": annotations,
            "elapsed_ms": elapsed_ms,
        }
        self._write_evidence(resolved_out, report)
        return report

    def _write_evidence(self, output_dir: Path, report: Dict[str, Any]) -> Path:
        out_file = output_dir / self._evidence_file_name()
        with out_file.open("w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2, default=str)
        return out_file

    def format_console_report(self, report: Dict[str, Any]) -> str:
        lines: List[str] = [
            report["engine_banner"],
            f"=== {report['lab_id']}: {report['title']} [{report['status']}] ({report['elapsed_ms']} ms) ===",
        ]
        if report["status"] == "SKIP":
            lines.append(f"SKIP_REASON: {report['skip_reason']}")
            return "\n".join(lines)

        comp = report.get("comparison", {})
        lines.extend(
            [
                "",
                "+----------+--------------------------------------------------------------+",
                f"| 基线     | {str(comp.get('baseline_summary', ''))[:60]:<60} |",
                f"| 机制     | {str(comp.get('mechanism_summary', ''))[:60]:<60} |",
                f"| 差异     | {str(comp.get('difference', ''))[:60]:<60} |",
                f"| 原因     | {str(comp.get('cause', ''))[:60]:<60} |",
                "+----------+--------------------------------------------------------------+",
            ]
        )
        if comp.get("baseline_summary"):
            lines.append(f"基线详情: {comp['baseline_summary']}")
        if comp.get("mechanism_summary"):
            lines.append(f"机制详情: {comp['mechanism_summary']}")
        if comp.get("difference"):
            lines.append(f"差异详情: {comp['difference']}")
        if comp.get("cause"):
            lines.append(f"原因详情: {comp['cause']}")

        lines.append("")
        summary = report["assertions_summary"]
        lines.append(f"断言结果: {summary['passed']}/{summary['total']} 通过")
        for a in report["assertions"]:
            tag = "PASS" if a["passed"] else "FAIL"
            lines.append(
                f"  [{tag}] {a['name']}: actual={a['actual']!r} ({a['comparator']}) expected={a['expected']!r}"
            )
        return "\n".join(lines)

    @classmethod
    def cli_main(cls, argv: Optional[Sequence[str]] = None) -> int:
        ensure_utf8_stdio()
        lab = cls()
        parser = lab.build_parser()
        effective_argv = list(sys.argv[1:]) if argv is None else list(argv)
        args = parser.parse_args(effective_argv)
        report = lab.run(argv=effective_argv)
        if getattr(args, "json_output", False):
            print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
        else:
            print(lab.format_console_report(report))
        return 1 if report["status"] == "FAIL" else 0
