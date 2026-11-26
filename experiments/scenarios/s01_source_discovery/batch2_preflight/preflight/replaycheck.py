"""受控数据回放：在原型自建的只读 DuckDB 上执行候选 SQL，用变异探测边界行为。

核心思路（截止日检查）：
不去扫描 SQL 字符串里有没有日期，而是在受控数据上**执行**候选 SQL 两次并比较：
  1) 变异一条「截止日之后」（按已确认口径应被排除）的记录的金额；
  2) 变异一条「截止日当日且满足口径」（应被纳入）的记录的金额。
若候选 SQL 的输出在情形 1 发生变化 → 说明它纳入了本不该计入的截止日后记录（失败）。
若在情形 2 发生变化 → 说明它正确响应了口径内记录（符合预期）。
两种受控数据集都由调用方在请求里提供（见 schema），原型不写死任何具体数据。

复用冻结场景的 s01.engine 与 s01.warehouse：只读连接、单语句 SELECT/WITH 白名单、
从 world(tables->{columns,rows}) 构建数仓。
"""

from __future__ import annotations

import copy
import os
import sys
import tempfile
from typing import Any, Dict, List, Optional, Tuple

# 复用冻结场景目录下的 s01 工具（engine / warehouse），不复制其逻辑。
_SCENARIO_DIR = os.environ.get("S01_SCENARIO_DIR")
if not _SCENARIO_DIR:
    # 默认指向本仓库内冻结评分器所在的场景目录（batch2_preflight 的上一级）。
    _here = os.path.dirname(os.path.abspath(__file__))
    _SCENARIO_DIR = os.path.abspath(os.path.join(_here, "..", ".."))
if _SCENARIO_DIR not in sys.path:
    sys.path.insert(0, _SCENARIO_DIR)

from s01 import engine as eng  # noqa: E402
from s01.engine import ReadOnlyConnection, check_statement  # noqa: E402
from s01.warehouse import build_from_world  # noqa: E402


class ReplayError(RuntimeError):
    pass


def available() -> bool:
    return "duckdb" in eng.available_engines()


def _build(world: Dict[str, Any], out_dir: str, tag: str, engine: str) -> str:
    return build_from_world(world, "preflight", out_dir, engine, tag=tag)


def run_sql(world: Dict[str, Any], sql: str, engine: str = "duckdb") -> Tuple[List[str], List[Tuple[Any, ...]]]:
    """在由 world 构建的只读数仓上执行单条 SELECT/WITH，返回 (列, 行)。"""
    check_statement(sql)  # 附加防线：拒绝非 SELECT/WITH 或多语句
    with tempfile.TemporaryDirectory(prefix="pf_") as d:
        path = _build(world, d, "w", engine)
        with ReadOnlyConnection(engine, path) as con:
            return con.query(sql)


def _rows_as_sorted(cols: List[str], rows: List[Tuple[Any, ...]]) -> List[Tuple[Any, ...]]:
    return sorted(tuple(r) for r in rows)


def _find_row(world: Dict[str, Any], table: str, match: Dict[str, Any]) -> Tuple[List[str], int]:
    spec = world["tables"][table]
    names = [c[0] for c in spec["columns"]]
    idx_by_name = {n: i for i, n in enumerate(names)}
    for ri, row in enumerate(spec["rows"]):
        if all(row[idx_by_name[k]] == v for k, v in match.items()):
            return names, ri
    raise ReplayError(f"受控数据 {table} 中找不到匹配 {match} 的行")


def mutate_amount(world: Dict[str, Any], table: str, match: Dict[str, Any], amount_col: str, delta: int) -> Dict[str, Any]:
    """返回一个把指定行的金额列加上 delta 的 world 副本（不改原对象）。"""
    w = copy.deepcopy(world)
    names, ri = _find_row(w, table, match)
    ci = names.index(amount_col)
    row = list(w["tables"][table]["rows"][ri])
    row[ci] = (row[ci] or 0) + delta
    w["tables"][table]["rows"][ri] = row
    return w


def output_changes_when_mutated(world: Dict[str, Any], sql: str, table: str, match: Dict[str, Any],
                                amount_col: str, delta: int, engine: str = "duckdb") -> Dict[str, Any]:
    """在受控数据上执行 sql；再把指定行金额 +delta 后重执行；比较输出是否变化。"""
    base_cols, base_rows = run_sql(world, sql, engine)
    w2 = mutate_amount(world, table, match, amount_col, delta)
    mut_cols, mut_rows = run_sql(w2, sql, engine)
    changed = _rows_as_sorted(base_cols, base_rows) != _rows_as_sorted(mut_cols, mut_rows)
    return {
        "changed": changed,
        "baseline": {"columns": base_cols, "rows": [list(r) for r in base_rows]},
        "mutated": {"columns": mut_cols, "rows": [list(r) for r in mut_rows]},
        "mutation": {"table": table, "match": match, "amount_col": amount_col, "delta": delta},
    }
