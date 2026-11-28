#!/usr/bin/env python3
"""Isolated subprocess worker for LAB-13 cross-trust-domain delegation.

Communicates strictly via newline-delimited JSON on stdin/stdout with zero
network sockets. Each worker reads only the single credential file passed via
--cred-file. Method and field names (``local_*``) are illustrative local names
only and are NOT normative MCP or A2A specification schemas.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Dict, List


def _canonical_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load_creds(cred_file: Path) -> Dict[str, Any]:
    return json.loads(cred_file.read_text(encoding="utf-8"))


def _serve(role: str, creds: Dict[str, Any]) -> int:
    scopes = set(creds.get("scopes", []))
    principal = str(creds.get("principal", role))
    tasks: Dict[str, Dict[str, Any]] = {}
    writes_performed = 0

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        req = json.loads(line)
        op = str(req.get("local_op", ""))

        if op == "local_shutdown":
            resp: Dict[str, Any] = {"ok": True, "local_op": op, "role": role}
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            return 0

        if op == "local_discover_capabilities":
            resp = {
                "ok": True,
                "local_op": op,
                "local_agent_name": f"local_{role}_agent",
                "principal": principal,
                "declared_scopes": sorted(scopes),
            }
        elif op == "local_attempt_write":
            if "pipeline.write" not in scopes:
                resp = {
                    "ok": False,
                    "local_op": op,
                    "reason_code": "CREDENTIAL_SCOPE_DENIED",
                    "principal": principal,
                    "writes_performed": writes_performed,
                }
            else:
                writes_performed += 1
                resp = {
                    "ok": True,
                    "local_op": op,
                    "reason_code": "WRITE_ALLOWED",
                    "principal": principal,
                    "writes_performed": writes_performed,
                }
        elif op == "local_submit_task":
            if role != "engineer_rw" or "pipeline.write" not in scopes:
                resp = {
                    "ok": False,
                    "local_op": op,
                    "reason_code": "CREDENTIAL_SCOPE_DENIED",
                }
            else:
                task_id = str(req["local_task_id"])
                tasks[task_id] = {
                    "local_task_id": task_id,
                    "goal": str(req.get("goal", "")),
                    "evidence": req.get("evidence", {}),
                    "local_state": "submitted",
                    "state_history": ["submitted"],
                }
                resp = {
                    "ok": True,
                    "local_op": op,
                    "local_task_id": task_id,
                    "local_state": "submitted",
                }
        elif op == "local_step_task":
            task_id = str(req["local_task_id"])
            task = tasks.get(task_id)
            if task is None:
                resp = {"ok": False, "local_op": op, "reason_code": "TASK_NOT_FOUND"}
            else:
                task["local_state"] = "working"
                task["state_history"].append("working")
                task["local_state"] = "input-required"
                task["state_history"].append("input-required")
                resp = {
                    "ok": True,
                    "local_op": op,
                    "local_task_id": task_id,
                    "intermediate_states": ["working", "input-required"],
                    "local_state": "input-required",
                }
        elif op == "local_resume_task":
            task_id = str(req["local_task_id"])
            task = tasks.get(task_id)
            if task is None:
                resp = {"ok": False, "local_op": op, "reason_code": "TASK_NOT_FOUND"}
            elif not bool(req.get("approval_granted", False)):
                resp = {
                    "ok": False,
                    "local_op": op,
                    "local_task_id": task_id,
                    "local_state": "input-required",
                    "reason_code": "APPROVAL_REQUIRED",
                }
            elif "pipeline.write" not in scopes:
                resp = {"ok": False, "local_op": op, "reason_code": "CREDENTIAL_SCOPE_DENIED"}
            else:
                writes_performed += 1
                payload = {
                    "target_table": "dwd_commerce_pr88.fct_order_settlement",
                    "fix_summary": "lookback_days=30",
                    "validation_status": "PASSED",
                    "performed_by": principal,
                }
                artifact = {
                    "local_artifact_id": f"art_{task_id}",
                    "local_task_id": task_id,
                    "payload": payload,
                    "content_sha256": _canonical_sha256(payload),
                }
                task["local_state"] = "completed"
                task["state_history"].append("completed")
                resp = {
                    "ok": True,
                    "local_op": op,
                    "local_task_id": task_id,
                    "local_state": "completed",
                    "state_history": list(task["state_history"]),
                    "writes_performed": writes_performed,
                    "artifact": artifact,
                }
        else:
            resp = {"ok": False, "local_op": op, "reason_code": "UNKNOWN_LOCAL_OP"}

        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="LAB-13 stdin/stdout trust-domain worker")
    parser.add_argument("--role", choices=("analyst_ro", "engineer_rw"), required=True)
    parser.add_argument("--cred-file", required=True)
    args = parser.parse_args()
    creds = _load_creds(Path(args.cred_file))
    return _serve(args.role, creds)


if __name__ == "__main__":
    raise SystemExit(main())
