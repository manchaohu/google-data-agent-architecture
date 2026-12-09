#!/usr/bin/env python3
"""
Config-driven R5+ Manuscript Diagnostic Auditor (Step 0 & Midpoint Checker).

Scans front matter, part intros, and all chapters defined in book-r5-config.json
to produce objective per-chapter quality metrics before and after each rewrite wave:
  - Prose character count & long-paragraph count (> max_prose_paragraph_chars)
  - Cookie-cutter opening detection (e.g., "在原型/传统...然而...本章先...随后...最后...")
  - High-frequency jargon & rigid-tone counts
  - Quota-term counts (e.g., "边界", "契约")
  - Taxonomy "number soup" hits (e.g., "六平面", "五路分流", "七层闭环")
  - Internal evidence/export leaks ([G1], [X1, D1], 【官方披露】, docs.google.com, etc.)
  - ALL_CAPS_ENUM token count in prose & markdown escape pollution
  - Code block count & oversized code blocks (> max_code_block_lines)
  - SVG figure anchor count & missing-file verification

Usage:
  python3 book/scripts/r5_book_audit.py --self-test
  python3 book/scripts/r5_book_audit.py --config book/planning/r5/book-r5-config.json
  python3 book/scripts/r5_book_audit.py --config book/planning/r5/book-r5-config.json --report book/planning/r5/STEP0-BASELINE-AUDIT.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


CODE_FENCE_RE = re.compile(r"```[\s\S]*?```", flags=re.MULTILINE)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
IMG_LINK_RE = re.compile(r"!\[([^\]]+)\]\(([^)]+\.svg)\)")
ALL_CAPS_ENUM_RE = re.compile(r"\b[A-Z][A-Z0-9]{2,}_[A-Z0-9_]{2,}\b")
TAXONOMY_SOUP_RE = re.compile(
    r"[三四五六七八九十两双][大维层道类步轴级态重项个路元]"
    r"(?:平面|架构|模型|维度|门禁|关卡|防线|状态|主线|对象|视角|分流|漏斗|裁决|校验|闭环|原则|体系|矩阵|标尺)"
)
COOKIE_CUTTER_OPENING_PATTERNS = [
    re.compile(r"本章先[\s\S]{0,180}随后[\s\S]{0,180}最后"),
    re.compile(r"在(?:传统|原型|早期|轻量化)[\s\S]{0,220}(?:然而|但是|但在)[\s\S]{0,120}(?:一旦|进入|面对)"),
]
ESCAPE_POLLUTION_RE = re.compile(r"(\\\*\\\*|\\\$|[A-Za-z0-9]\\_[A-Za-z0-9])")


@dataclass
class DocMetrics:
    label: str
    rel_path: str
    prose_chars: int
    long_paragraphs: int
    max_para_chars: int
    cookie_cutter_opening: bool
    jargon_total: int
    top_jargon: str
    quota_hits: dict[str, int]
    taxonomy_soup_hits: int
    leak_hits: int
    all_caps_enums: int
    escape_pollution: int
    code_blocks: int
    oversized_code_blocks: int
    max_code_lines: int
    figures: int
    missing_figures: list[str]


def split_prose_and_code(md_text: str) -> tuple[str, list[str]]:
    """Separate fenced code blocks from prose without altering line structure inside blocks."""
    code_blocks: list[str] = []

    def _collect(m: re.Match[str]) -> str:
        code_blocks.append(m.group(0))
        return "\n"

    prose = CODE_FENCE_RE.sub(_collect, md_text)
    return prose, code_blocks


def count_prose_paragraphs(prose: str, threshold: int) -> tuple[int, int]:
    """Count non-table, non-heading, non-list prose paragraphs exceeding threshold chars."""
    long_count = 0
    max_len = 0
    for block in re.split(r"\n\s*\n", prose):
        s = block.strip()
        if not s:
            continue
        first = s.splitlines()[0].lstrip()
        if (
            first.startswith("#")
            or first.startswith("|")
            or first.startswith(">")
            or first.startswith("![")
            or first.startswith("---")
            or re.match(r"^([-*]|\d+\.)\s+", first)
        ):
            continue
        flat = re.sub(r"\s+", "", s)
        n = len(flat)
        if n > max_len:
            max_len = n
        if n > threshold:
            long_count += 1
    return long_count, max_len


def audit_markdown_text(
    md_text: str,
    label: str,
    rel_path: str,
    doc_dir: Path | None,
    audit_cfg: dict[str, Any],
    jargon_global: Counter[str],
) -> DocMetrics:
    max_para_threshold = int(audit_cfg.get("max_prose_paragraph_chars", 180))
    max_code_threshold = int(audit_cfg.get("max_code_block_lines", 15))
    jargon_terms: list[str] = list(audit_cfg.get("jargon_terms", []))
    quota_terms: dict[str, int] = dict(audit_cfg.get("quota_terms", {}))
    leak_regexes = [re.compile(p) for p in audit_cfg.get("leak_patterns", [])]

    prose, code_blocks = split_prose_and_code(md_text)
    prose_no_inline_code = INLINE_CODE_RE.sub("", prose)
    prose_chars = len(re.sub(r"\s+", "", prose))

    long_paras, max_para = count_prose_paragraphs(prose, max_para_threshold)

    # Opening check (first 900 chars of prose)
    opening_window = prose[:900]
    cookie_cutter = any(p.search(opening_window) for p in COOKIE_CUTTER_OPENING_PATTERNS)

    # Jargon counts
    jargon_local: Counter[str] = Counter()
    for term in jargon_terms:
        cnt = prose_no_inline_code.count(term)
        if cnt > 0:
            jargon_local[term] = cnt
            jargon_global[term] += cnt
    top_jargon = ", ".join(f"{k}:{v}" for k, v in jargon_local.most_common(4)) if jargon_local else "—"

    # Quota terms
    quota_hits = {t: prose_no_inline_code.count(t) for t in quota_terms}

    # Taxonomy number soup
    soup_hits = len(TAXONOMY_SOUP_RE.findall(prose_no_inline_code))

    # Internal evidence/export leaks (check prose including inline code because `[X1, D1]` is backticked!)
    leak_hits = sum(len(rx.findall(prose)) for rx in leak_regexes)

    # ALL_CAPS_ENUM count in prose (including inline code mentions)
    all_caps_enums = len(ALL_CAPS_ENUM_RE.findall(prose))

    # Escape pollution outside code fences
    escape_pollution = len(ESCAPE_POLLUTION_RE.findall(prose_no_inline_code))

    # Code blocks
    max_code_lines = 0
    oversized_code = 0
    for blk in code_blocks:
        lines = blk.splitlines()
        body_lines = max(0, len(lines) - 2)
        if body_lines > max_code_lines:
            max_code_lines = body_lines
        if body_lines > max_code_threshold:
            oversized_code += 1

    # Figure anchors
    figs = IMG_LINK_RE.findall(prose)
    missing_figs: list[str] = []
    if doc_dir is not None:
        for _alt, rel in figs:
            if not (doc_dir / rel).resolve().exists():
                missing_figs.append(rel)

    return DocMetrics(
        label=label,
        rel_path=rel_path,
        prose_chars=prose_chars,
        long_paragraphs=long_paras,
        max_para_chars=max_para,
        cookie_cutter_opening=cookie_cutter,
        jargon_total=sum(jargon_local.values()),
        top_jargon=top_jargon,
        quota_hits=quota_hits,
        taxonomy_soup_hits=soup_hits,
        leak_hits=leak_hits,
        all_caps_enums=all_caps_enums,
        escape_pollution=escape_pollution,
        code_blocks=len(code_blocks),
        oversized_code_blocks=oversized_code,
        max_code_lines=max_code_lines,
        figures=len(figs),
        missing_figures=missing_figs,
    )


def run_self_test() -> int:
    sample = (
        "# 第 1 章 示例\n\n"
        "在传统原型阶段一切都很顺畅。然而一旦进入生产环境就会暴露缺陷。"
        "本章先剖析六平面架构与五路分流门禁，随后拆解闭环链路，最后收束。\n\n"
        "这是一段包含内部标签 `[X1, D1]` 与全大写枚举 `PROVISIONAL_OPEN`、"
        "转义污染 `\\*\\*` 和 `INFORMATION\\_SCHEMA` 的短段，严禁静默落盘。\n\n"
        "```python\n" + "\n".join(f"x_{i} = {i}" for i in range(18)) + "\n```\n"
    )
    cfg = {
        "max_prose_paragraph_chars": 80,
        "max_code_block_lines": 15,
        "jargon_terms": ["门禁", "闭环", "链路", "严禁", "静默", "落盘", "剖析", "拆解"],
        "quota_terms": {"边界": 5},
        "leak_patterns": [r"\[(?:G1|G2|X1|D1|U)(?:[,\s]+(?:G1|G2|X1|D1|U))*\]"],
    }
    global_c: Counter[str] = Counter()
    m = audit_markdown_text(sample, "ch01", "ch01.md", None, cfg, global_c)
    assert m.cookie_cutter_opening, "Expected cookie-cutter opening detection"
    assert m.jargon_total == 8, f"Expected 8 jargon hits, got {m.jargon_total}"
    assert m.taxonomy_soup_hits >= 2, f"Expected >=2 taxonomy soup hits, got {m.taxonomy_soup_hits}"
    assert m.leak_hits == 1, f"Expected 1 leak hit, got {m.leak_hits}"
    assert m.all_caps_enums == 1, f"Expected 1 enum hit, got {m.all_caps_enums}"
    assert m.oversized_code_blocks == 1 and m.max_code_lines == 18
    assert m.escape_pollution >= 1
    print("[PASS] r5_book_audit self-test (all detectors verified)")
    return 0


def run_audit(repo_root: Path, config_path: Path, report_path: Path | None) -> int:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    paths = cfg["paths"]
    structure = cfg["structure"]
    audit_cfg = cfg["audit"]

    targets: list[tuple[str, Path]] = []
    fm = paths.get("frontmatter")
    if fm:
        targets.append(("FrontMatter", repo_root / fm))

    for part in structure.get("parts", []):
        intro = part.get("intro_file")
        if intro:
            targets.append((part["no"], repo_root / intro))

    ch_dir = repo_root / paths["chapters_dir"]
    ch_tpl = paths["chapter_filename_template"]
    for num in range(1, int(structure["chapter_count"]) + 1):
        targets.append((f"Ch{num:02d}", ch_dir / ch_tpl.format(num=num)))

    jargon_global: Counter[str] = Counter()
    results: list[DocMetrics] = []
    missing_docs: list[str] = []

    for label, p in targets:
        if not p.exists():
            missing_docs.append(str(p.relative_to(repo_root)))
            continue
        raw = p.read_text(encoding="utf-8")
        rel = str(p.relative_to(repo_root)).replace("\\", "/")
        results.append(audit_markdown_text(raw, label, rel, p.parent, audit_cfg, jargon_global))

    total_chars = sum(r.prose_chars for r in results)
    total_long = sum(r.long_paragraphs for r in results)
    total_cookie = sum(1 for r in results if r.cookie_cutter_opening)
    total_jargon = sum(r.jargon_total for r in results)
    total_soup = sum(r.taxonomy_soup_hits for r in results)
    total_leaks = sum(r.leak_hits for r in results)
    total_enums = sum(r.all_caps_enums for r in results)
    total_escapes = sum(r.escape_pollution for r in results)
    total_over_code = sum(r.oversized_code_blocks for r in results)
    total_figs = sum(r.figures for r in results)
    all_missing_figs = [(r.label, f) for r in results for f in r.missing_figures]

    print(f"=== R5+ Book Audit: {cfg['title']} ({len(results)} docs) ===")
    print(f"Prose chars:            {total_chars:,}")
    print(f"Long paragraphs:        {total_long} (threshold > {audit_cfg.get('max_prose_paragraph_chars', 180)} chars)")
    print(f"Cookie-cutter openings: {total_cookie} / {len(results)}")
    print(f"Jargon/tone hits:       {total_jargon}")
    print(f"Taxonomy number-soup:   {total_soup}")
    print(f"Internal/export leaks:  {total_leaks}")
    print(f"ALL_CAPS_ENUM in prose: {total_enums}")
    print(f"Escape pollution hits:  {total_escapes}")
    print(f"Code blocks > 15 lines: {total_over_code}")
    print(f"Figures referenced:     {total_figs} (missing files: {len(all_missing_figs)})")
    if jargon_global:
        top10 = ", ".join(f"{k}={v}" for k, v in jargon_global.most_common(10))
        print(f"Top 10 jargon terms:    {top10}")

    if report_path is not None:
        quota_keys = list(audit_cfg.get("quota_terms", {}).keys())
        quota_hdr = " | ".join(f"{k}" for k in quota_keys)
        quota_sep = " | ".join(":---:" for _ in quota_keys)
        lines = [
            f"# 《{cfg['title']}》R5+ 书稿量化体检报告",
            "",
            f"本报告由 `book/scripts/r5_book_audit.py` 基于 `{config_path.name}` 自动生成。",
            "",
            "## 1. 全书基线总览",
            "",
            f"* **扫描文档数**：{len(results)}（缺失文档：{len(missing_docs)}）",
            f"* **正文总字数（去代码块）**：{total_chars:,}",
            f"* **超长自然段（>{audit_cfg.get('max_prose_paragraph_chars', 180)} 字）**：{total_long} 段",
            f"* **八股开篇命中数**：{total_cookie} / {len(results)}",
            f"* **高频黑话与紧绷词命中总数**：{total_jargon}",
            f"* **分类学数字汤命中总数**：{total_soup}",
            f"* **内部证据码 / 导出残留总数**：{total_leaks}",
            f"* **正文全大写枚举串总数**：{total_enums}",
            f"* **Markdown 转义污染数**：{total_escapes}",
            f"* **超长代码块（>{audit_cfg.get('max_code_block_lines', 15)} 行）**：{total_over_code}",
            f"* **插图引用总数**：{total_figs}（缺失文件：{len(all_missing_figs)}）",
            "",
            "## 2. 逐章 / 逐篇体检明细",
            "",
            f"| 文档 | 字数 | 长段 | 八股开篇 | 黑话 | 数字汤 | 内部泄露 | 枚举串 | 转义 | 超长代码 | 插图 | {quota_hdr} | 高频黑话 Top4 |",
            f"| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | {quota_sep} | :--- |",
        ]
        for r in results:
            q_vals = " | ".join(str(r.quota_hits.get(k, 0)) for k in quota_keys)
            cc = "是" if r.cookie_cutter_opening else "—"
            lines.append(
                f"| `{r.label}` | {r.prose_chars:,} | {r.long_paragraphs} | {cc} | "
                f"{r.jargon_total} | {r.taxonomy_soup_hits} | {r.leak_hits} | "
                f"{r.all_caps_enums} | {r.escape_pollution} | {r.oversized_code_blocks} | "
                f"{r.figures} | {q_vals} | {r.top_jargon} |"
            )

        lines.extend([
            "",
            "## 3. 全书黑话频次排行",
            "",
            "| 词汇 | 全书命中次数 |",
            "| :--- | :---: |",
        ])
        for term, cnt in jargon_global.most_common():
            lines.append(f"| `{term}` | {cnt} |")

        if all_missing_figs:
            lines.extend(["", "## 4. 缺失图稿告警", ""])
            for lbl, f in all_missing_figs:
                lines.append(f"* `{lbl}` 引用了不存在的图稿：`{f}`")

        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nAudit report written: {report_path}")

    return 1 if (missing_docs or all_missing_figs) else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Config-driven R5+ book manuscript auditor")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    parser.add_argument("--config", help="Path to book-r5-config.json")
    parser.add_argument("--report", help="Optional Markdown report output path")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Repository root directory",
    )
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.config:
        parser.error("--config is required unless --self-test is specified")

    repo_root = Path(args.repo_root).resolve()
    config_path = (repo_root / args.config).resolve() if not Path(args.config).is_absolute() else Path(args.config)
    report_path = None
    if args.report:
        report_path = (repo_root / args.report).resolve() if not Path(args.report).is_absolute() else Path(args.report)
    return run_audit(repo_root, config_path, report_path)


if __name__ == "__main__":
    sys.exit(main())
