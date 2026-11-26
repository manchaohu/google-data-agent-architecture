"""从 fixtures 构建两套合成数仓文件。访问范围通过只写入范围内的表实现（物理最小授权）。"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Dict, Iterable, Optional

from . import engine as eng

SCENARIO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FIXTURE_DIR = os.path.join(SCENARIO_DIR, "fixtures")
SOURCE_FIXTURES = {
    "src_a": os.path.join(FIXTURE_DIR, "src_a_world.json"),
    "src_b": os.path.join(FIXTURE_DIR, "src_b_world.json"),
}


def load_world(source_id: str) -> dict:
    with open(SOURCE_FIXTURES[source_id], encoding="utf-8") as f:
        return json.load(f)


def fixture_sha256(source_id: str) -> str:
    with open(SOURCE_FIXTURES[source_id], "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def build_from_world(world: dict, source_id: str, out_dir: str, engine: str,
                     include_tables: Optional[Iterable[str]] = None, tag: str = "full") -> str:
    """从任意数据源描述（与 fixtures 同格式：tables -> {columns, rows}）构建只读探查用的数仓文件。"""
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{source_id}_{tag}{eng.file_suffix(engine)}")
    for p in (path, path + ".wal"):
        if os.path.exists(p):
            os.remove(p)
    keep = set(include_tables) if include_tables is not None else None
    con = eng.create_writable(engine, path)
    try:
        for table, spec in world["tables"].items():
            if keep is not None and table not in keep:
                continue
            eng.insert_rows(con, engine, table, spec["columns"], spec["rows"])
    finally:
        con.close()
    return path


def build_source(
    source_id: str,
    out_dir: str,
    engine: str,
    include_tables: Optional[Iterable[str]] = None,
    tag: str = "full",
) -> str:
    return build_from_world(load_world(source_id), source_id, out_dir, engine, include_tables, tag)


def build_all(out_dir: str, engine: str) -> Dict[str, str]:
    return {sid: build_source(sid, out_dir, engine) for sid in SOURCE_FIXTURES}
