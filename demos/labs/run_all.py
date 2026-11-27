#!/usr/bin/env python3
"""Unified CLI runner reading experiments exclusively from data_agent_labs.registry."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time
import traceback
from typing import Any, Dict, List, Optional, Sequence

_LABS_ROOT = Path(__file__).resolve().parent
for _p in (str(_LABS_ROOT), str(_LABS_ROOT / "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_agent_labs import BOOK_COMMIT, BOOK_VERSION  # noqa: E402
from data_agent_labs.engine import detect_engine, format_engine_banner  # noqa: E402
from data_agent_labs.lab_base import ensure_utf8_stdio  # noqa: E402
from data_agent_labs.registry import LabSpec, list_labs, load_lab_class  # noqa: E402


def execute_suite(
    specs: Sequence[LabSpec],
    *,
    output_root: Path,
    engine: Optional[str] = None,
    clean: bool = False,
) -> Tuple[Dict[str, Any], int]:
    """Run all requested LabSpecs without aborting on individual failures."""
    ensure_utf8_stdio()
    if clean and output_root.exists():
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True, exist_ok=True)

    caps = detect_engine(engine)
    print(format_engine_banner(caps))

    results: Dict[str, Any] = {}
    t_start = time.perf_counter()

    for spec in specs:
        lab_out = output_root / spec.folder_name
        t0 = time.perf_counter()
        missing_caps = sorted(set(spec.required_capabilities) - caps.available_capabilities())
        if missing_caps:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            skip_reason = (
                f"Missing required engine capabilities {missing_caps} in {caps.engine_label}"
            )
            results[spec.lab_id] = {
                "title": spec.title,
                "book_chapters": list(spec.book_chapters),
                "status": "SKIP",
                "all_assertions_passed": None,
                "elapsed_ms": elapsed_ms,
                "skip_reason": skip_reason,
                "evidence_path": f"outputs/{spec.folder_name}/{spec.lab_id.lower().replace('-', '')}_evidence.json",
            }
            print(f"[SKIP] {spec.lab_id}: {spec.title} -> {skip_reason}")
            continue
        try:
            lab_cls = load_lab_class(spec)
            report = lab_cls().run(output_dir=lab_out, engine=caps.engine_mode)
            status = report["status"]
            elapsed_ms = report.get("elapsed_ms", round((time.perf_counter() - t0) * 1000.0, 2))
            entry: Dict[str, Any] = {
                "title": spec.title,
                "book_chapters": list(spec.book_chapters),
                "status": status,
                "all_assertions_passed": report.get("all_assertions_passed"),
                "elapsed_ms": elapsed_ms,
                "evidence_path": f"outputs/{spec.folder_name}/{spec.lab_id.lower().replace('-', '')}_evidence.json",
            }
            if status == "SKIP":
                entry["skip_reason"] = report.get("skip_reason", "")
                print(f"[SKIP] {spec.lab_id}: {spec.title} -> {entry['skip_reason']}")
            elif status == "PASS":
                summary = report.get("assertions_summary", {})
                print(
                    f"[PASS] {spec.lab_id}: {spec.title} "
                    f"({summary.get('passed', 0)}/{summary.get('total', 0)} assertions, {elapsed_ms} ms)"
                )
            else:
                failed_names = [a["name"] for a in report.get("assertions", []) if not a["passed"]]
                entry["failed_assertions"] = failed_names
                print(
                    f"[FAIL] {spec.lab_id}: {spec.title} "
                    f"(failed={failed_names}, {elapsed_ms} ms)"
                )
            results[spec.lab_id] = entry
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            results[spec.lab_id] = {
                "title": spec.title,
                "book_chapters": list(spec.book_chapters),
                "status": "FAIL",
                "all_assertions_passed": False,
                "elapsed_ms": elapsed_ms,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(limit=5),
            }
            print(f"[FAIL] {spec.lab_id}: {spec.title} (exception: {type(exc).__name__}: {exc})")

    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    passed_count = sum(1 for v in results.values() if v["status"] == "PASS")
    failed_count = sum(1 for v in results.values() if v["status"] == "FAIL")
    skipped_count = sum(1 for v in results.values() if v["status"] == "SKIP")

    summary_payload: Dict[str, Any] = {
        "book_commit": BOOK_COMMIT,
        "book_version": BOOK_VERSION,
        "python_version": sys.version.split()[0],
        "engine": caps.to_dict(),
        "labs_executed": len(specs),
        "labs_passed": passed_count,
        "labs_failed": failed_count,
        "labs_skipped": skipped_count,
        "total_elapsed_ms": total_ms,
        "results": results,
    }
    summary_path = output_root / "summary_evidence.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary_payload, f, ensure_ascii=False, indent=2, default=str)

    print(
        f"\n=== SUMMARY: total={len(specs)}, PASS={passed_count}, FAIL={failed_count}, "
        f"SKIP={skipped_count} in {total_ms} ms (summary: {summary_path}) ==="
    )
    return summary_payload, (1 if failed_count > 0 else 0)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ensure_utf8_stdio()
    all_available = list_labs(include_example=True)
    official = list_labs(include_example=False)

    parser = argparse.ArgumentParser(description="Run Google Data Agent Architecture Companion Labs")
    parser.add_argument(
        "--lab",
        choices=[s.lab_id for s in all_available] + ["ALL"],
        default="ALL",
        help="Run a single lab ID or ALL official labs (default: ALL)",
    )
    parser.add_argument(
        "--include-example",
        action="store_true",
        help="Include LAB-00 framework example when running ALL",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove output root directory before running",
    )
    parser.add_argument(
        "--engine",
        choices=["auto", "native", "compat"],
        default=None,
        help="SQL engine mode (default: auto)",
    )
    parser.add_argument(
        "--output-root",
        default=str(_LABS_ROOT / "outputs"),
        help="Root directory for generated evidence files",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.lab == "ALL":
        targets = list_labs(include_example=args.include_example)
    else:
        targets = [s for s in all_available if s.lab_id == args.lab]

    if not targets and not official:
        print("[INFO] No official labs registered yet; writing empty summary_evidence.json.")

    _, exit_code = execute_suite(
        targets,
        output_root=Path(args.output_root),
        engine=args.engine,
        clean=args.clean,
    )
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
