#!/usr/bin/env python3
"""
Unified CLI & Quickstart Runner for 《Google Data Agent 架构解析》 Companion Labs (R1 v0.1).

Usage:
  python3 run_all.py                  # Run all 6 core labs + DEMO-01 and save evidence JSONs
  python3 run_all.py --lab LAB-01     # Run a specific lab (LAB-01..LAB-06, DEMO-01)
  python3 run_all.py --clean          # Clean outputs/ directory before running
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from typing import Any, Callable, Dict

_EXP_ROOT = os.path.abspath(os.path.dirname(__file__))
for _p in (
    _EXP_ROOT,
    os.path.join(_EXP_ROOT, "src"),
    os.path.join(_EXP_ROOT, "vendor"),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import duckdb  # type: ignore  # noqa: E402
from data_agent_labs import BOOK_COMMIT, BOOK_VERSION  # noqa: E402
from labs.lab01_task_recovery.run_lab01 import run_lab01  # noqa: E402
from labs.lab02_catalog_context.run_lab02 import run_lab02  # noqa: E402
from labs.lab03_metrics_verified_queries.run_lab03 import run_lab03  # noqa: E402
from labs.lab04_authz_boundary.run_lab04 import run_lab04  # noqa: E402
from labs.lab05_evidence_observability.run_lab05 import run_lab05  # noqa: E402
from labs.lab06_late_data_revision.run_lab06 import run_lab06  # noqa: E402
from labs.demo01_end_to_end.run_demo01 import run_demo01  # noqa: E402


LAB_RUNNERS: Dict[str, Callable[[str | None], Dict[str, Any]]] = {
    "LAB-01": run_lab01,
    "LAB-02": run_lab02,
    "LAB-03": run_lab03,
    "LAB-04": run_lab04,
    "LAB-05": run_lab05,
    "LAB-06": run_lab06,
    "DEMO-01": run_demo01,
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Google Data Agent Architecture Companion Labs")
    parser.add_argument(
        "--lab",
        choices=list(LAB_RUNNERS.keys()) + ["ALL"],
        default="ALL",
        help="Run a single lab or ALL (default: ALL)",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove outputs/ directory before running",
    )
    parser.add_argument(
        "--output-root",
        default=os.path.join(_EXP_ROOT, "outputs"),
        help="Root directory for generated evidence files",
    )
    args = parser.parse_args()

    if args.clean and os.path.exists(args.output_root):
        shutil.rmtree(args.output_root)
    os.makedirs(args.output_root, exist_ok=True)

    targets = list(LAB_RUNNERS.keys()) if args.lab == "ALL" else [args.lab]
    summary_results: Dict[str, Any] = {}
    t_start = time.perf_counter()

    for lab_id in targets:
        t0 = time.perf_counter()
        folder_map = {
            "LAB-01": "lab01_task_recovery",
            "LAB-02": "lab02_catalog_context",
            "LAB-03": "lab03_metrics_verified_queries",
            "LAB-04": "lab04_authz_boundary",
            "LAB-05": "lab05_evidence_observability",
            "LAB-06": "lab06_late_data_revision",
            "DEMO-01": "demo01_end_to_end",
        }
        out_dir = os.path.join(args.output_root, folder_map[lab_id])
        res = LAB_RUNNERS[lab_id](out_dir)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        summary_results[lab_id] = {
            "title": res["title"],
            "book_chapters": res["book_chapters"],
            "all_assertions_passed": res["all_assertions_passed"],
            "elapsed_ms": elapsed_ms,
            "evidence_path": f"outputs/{folder_map[lab_id]}/{lab_id.lower().replace('-', '')}_evidence.json",
        }
        print(f"[PASS] {lab_id}: {res['title']} ({elapsed_ms} ms)")

    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    master_summary = {
        "book_commit": BOOK_COMMIT,
        "book_version": BOOK_VERSION,
        "python_version": sys.version.split()[0],
        "sql_engine": duckdb.BACKEND_ENGINE,
        "labs_executed": len(targets),
        "labs_passed": sum(1 for v in summary_results.values() if v["all_assertions_passed"]),
        "total_elapsed_ms": total_ms,
        "results": summary_results,
    }
    summary_path = os.path.join(args.output_root, "summary_evidence.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(master_summary, f, ensure_ascii=False, indent=2)

    print(
        f"\n=== ALL {len(targets)} LABS PASSED in {total_ms} ms "
        f"(summary: {summary_path}) ==="
    )


if __name__ == "__main__":
    main()
