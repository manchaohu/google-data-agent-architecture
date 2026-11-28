#!/usr/bin/env python3
"""Capture a pinned, offline-replayable snapshot of Data Agent Kit (DAK) artifacts.

Outputs (written to --out, default: ../fixtures):
  dak_artifact_manifest.json   plugin version, git commit, MCP topology, hooks, per-skill size metrics
  dak_remote_tools_list.json   unauthenticated `tools/list` responses from every remote MCP endpoint

Only the Python standard library is used. Remote capture needs Node.js (the DAK
stdio proxy is a Node bundle) and outbound HTTPS; it does NOT need gcloud/ADC.
Run inside Linux or WSL:

  git clone https://github.com/GoogleCloudPlatform/data-agent-kit-plugin.git /tmp/dak
  git -C /tmp/dak checkout 716f429
  python3 capture_dak_snapshot.py --plugin /tmp/dak --region us-central1

Use --skip-remote to rebuild only the artifact manifest (fully offline).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

PROTOCOL_VERSION = "2025-06-18"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(plugin: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(plugin), *args], capture_output=True, text=True, check=True).stdout.strip()


def split_frontmatter(text: str) -> tuple[str, str]:
    m = re.match(r"^---\n(.*?)\n---\n?", text, flags=re.S)
    if not m:
        return "", text
    return m.group(1), text[m.end():]


def skill_metrics(plugin: pathlib.Path) -> list[dict]:
    rows = []
    for skill_dir in sorted((plugin / "skills").iterdir()):
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            continue
        raw = skill_md.read_bytes()
        frontmatter, body = split_frontmatter(raw.decode("utf-8"))
        name = re.search(r"^name:\s*(\S+)", frontmatter, flags=re.M)
        version = re.search(r"^\s+version:\s*(\S+)", frontmatter, flags=re.M)
        refs = [p for p in skill_dir.rglob("*") if p.is_file() and p != skill_md]
        rows.append({
            "skill": skill_dir.name,
            "name": name.group(1) if name else None,
            "skill_version": version.group(1) if version else None,
            # L1 = frontmatter (name + description) the host keeps resident
            "l1_frontmatter_bytes": len(frontmatter.encode("utf-8")),
            # L2 = full SKILL.md read on activation
            "l2_skill_md_bytes": len(raw),
            "l2_body_bytes": len(body.encode("utf-8")),
            # L3 = every other file in the skill directory, loaded on demand
            "l3_file_count": len(refs),
            "l3_total_bytes": sum(p.stat().st_size for p in refs),
            "l3_files": sorted(str(p.relative_to(skill_dir)) for p in refs),
            "skill_md_sha256": sha256_bytes(raw),
        })
    return rows


def mcp_topology(plugin: pathlib.Path, region: str) -> list[dict]:
    servers = json.loads((plugin / "mcp.json").read_text())["mcpServers"]
    rows = []
    for name, spec in servers.items():
        args = spec.get("args", [])
        is_proxy = any("mcp_proxy_bundle" in a for a in args)
        rows.append({
            "server": name,
            "transport": spec.get("type"),
            "kind": "stdio_proxy_to_remote" if is_proxy else "local_stdio",
            "remote_url_template": args[-1] if is_proxy else None,
            "remote_url": args[-1].replace("$GCP_REGION", region) if is_proxy else None,
            "env_keys": sorted(spec.get("env", {}).keys()),
        })
    return rows


def capture_tools_list(plugin: pathlib.Path, server: dict, timeout_s: int) -> dict:
    proxy = plugin / "mcp" / "bin" / "mcp_proxy_bundle.cjs"
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                    "clientInfo": {"name": "dak-snapshot", "version": "0.1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    stdin = "".join(json.dumps(m) + "\n" for m in msgs)
    env = dict(os.environ)
    env.pop("GOOGLE_APPLICATION_CREDENTIALS", None)  # capture the unauthenticated discovery surface
    env["X_GOOG_PROXY_HEADERS"] = json.dumps({"User-Agent": "datacloud.other"})
    # Keep stdin open long enough for the proxy to answer, then close it.
    cmd = f"(cat; sleep {timeout_s // 2}) | timeout {timeout_s} node '{proxy}' '{server['remote_url']}'"
    proc = subprocess.run(["bash", "-c", cmd], input=stdin, capture_output=True, text=True, env=env)
    init, tools, error = None, None, None
    for line in proc.stdout.splitlines():
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if msg.get("id") == 1:
            init = msg.get("result")
        elif msg.get("id") == 2:
            tools = (msg.get("result") or {}).get("tools")
            error = msg.get("error")
    stderr_lines = [l for l in proc.stderr.splitlines() if l.strip()]
    return {
        "server": server["server"],
        "remote_url": server["remote_url"],
        "server_info": (init or {}).get("serverInfo"),
        "protocol_version": (init or {}).get("protocolVersion"),
        "credentials_present": False,
        "tool_count": len(tools) if tools is not None else None,
        "tools": tools,
        "error": error,
        "proxy_stderr_sample": stderr_lines[:3],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plugin", required=True, type=pathlib.Path, help="path to a data-agent-kit-plugin checkout")
    ap.add_argument("--region", default="us-central1")
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parent.parent / "fixtures")
    ap.add_argument("--timeout", type=int, default=12)
    ap.add_argument("--skip-remote", action="store_true")
    a = ap.parse_args()

    plugin = a.plugin.resolve()
    a.out.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    topology = mcp_topology(plugin, a.region)
    hooks = {}
    for rel in ("hooks.json", ".claude-plugin/hooks.json", ".codex-plugin/hooks.json"):
        p = plugin / rel
        if p.is_file():
            hooks[rel] = {"sha256": sha256_bytes(p.read_bytes()), "content": json.loads(p.read_text())}

    manifest = {
        "captured_at_utc": now,
        "source_repo": "https://github.com/GoogleCloudPlatform/data-agent-kit-plugin",
        "license": "Apache-2.0",
        "git_commit": git(plugin, "rev-parse", "HEAD"),
        "git_commit_date": git(plugin, "log", "-1", "--format=%cI"),
        "git_tags_at_or_before": git(plugin, "tag", "--merged", "HEAD").split(),
        "plugin_json": json.loads((plugin / "plugin.json").read_text()),
        "region_used_for_templates": a.region,
        "mcp_servers": topology,
        "hooks": hooks,
        "skills": skill_metrics(plugin),
    }
    (a.out / "dak_artifact_manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n")
    print(f"manifest: {len(topology)} MCP servers, {len(manifest['skills'])} skills")

    if not a.skip_remote:
        results = []
        for server in topology:
            if server["kind"] != "stdio_proxy_to_remote":
                continue
            r = capture_tools_list(plugin, server, a.timeout)
            print(f"  {r['server']:<20} {r['tool_count']} tools")
            results.append(r)
        snapshot = {
            "captured_at_utc": now,
            "dak_git_commit": manifest["git_commit"],
            "client_protocol_version": PROTOCOL_VERSION,
            "credentials_present": False,
            "note": "tools/list was answered by Google-hosted remote MCP endpoints without any ADC/OAuth credentials.",
            "servers": results,
        }
        # One server per line keeps the 2.9 MB file diffable without pretty-printing every schema node.
        body = json.dumps({k: v for k, v in snapshot.items() if k != "servers"}, ensure_ascii=False)[:-1]
        lines = [json.dumps(s, ensure_ascii=False, separators=(",", ":")) for s in results]
        text = body + ',"servers":[\n' + ",\n".join(lines) + "\n]}\n"
        (a.out / "dak_remote_tools_list.json").write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
