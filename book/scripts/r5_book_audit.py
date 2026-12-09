#!/usr/bin/env python3
"""
Config-driven R5+ manuscript & SVG quality auditor for the 5-book series.

Zero external dependencies (Python 3.10+ standard library only).
Produces a per-chapter and SVG quantitative baseline or delta report covering:
  - Total characters & prose-only characters
  - Long prose paragraphs (> max_prose_paragraph_chars)
  - Long fenced code blocks (> max_code_block_lines)
  - ALL_CAPS_ENUM identifiers in prose
  - Jargon / rigid phrasing hits (from config audit.jargon_terms)
  - Overused abstract noun quotas (from config audit.quota_terms)
  - Internal research / export leak hits (from config audit.leak_patterns)
  - Formulaic chapter openings ("八股开篇")
  - Taxonomy "number soup" density ("N维/M层/K态")
  - SVG XML validity, jargon hits, and leak hits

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
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


ALL_CAPS_ENUM_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
NUMBER_SOUP_RE = re.compile(r"[二三四五六七八九十两双][维层道类态级路轴环重步轨面]")
FORMULAIC_OPENING_PATTERNS = [
    re.compile(r"(?:本章|本节).{0,40}(?:先从|先剖析|先围绕).{0,160}(?:随后|再).{0,160}(?:最后以|最后通过|最后演练)"),
    re.compile(r"然而[，,]?一旦(?:进入|面临|面对|跨入|越过|扩展到)"),
]


@dataclass
class DocAuditResult:
    label: str
    rel_path: str
    total_chars: int = 0
    prose_chars: int = 0
    long_paragraphs: list[tuple[int, str]] = field(default_factory=list)
    long_code_blocks: list[tuple[int, int]] = field(default_factory=list)
    all_caps_enums: Counter[str] = field(default_factory=Counter)
    jargon_hits: Counter[str] = field(default_factory=Counter)
    quota_hits: dict[str, int] = field(default_factory=dict)
    leak_hits: Counter[str] = field(default_factory=Counter)
    formulaic_opening: bool = False
    number_soup_count: int = 0
    figure_refs: list[str] = field(default_factory=list)


@dataclass
class SvgAuditResult:
    rel_path: str
    xml_ok: bool
    xml_error: str = ""
    jargon_hits: Counter[str] = field(default_factory=Counter)
    leak_hits: Counter[str] = field(default_factory=Counter)


def strip_inline_code(text: str) -> str:
    return re.sub(r"`[^`\n]+`", " ", text)


def analyze_markdown(
    text: str,
    label: str,
    rel_path: str,
    audit_cfg: dict[str, Any],
) -> DocAuditResult:
    res = DocAuditResult(label=label, rel_path=rel_path, total_chars=len(text))
    max_para = int(audit_cfg.get("max_prose_paragraph_chars", 180))
    max_code = int(audit_cfg.get("max_code_block_lines", 15))
    jargon_terms: list[str] = list(audit_cfg.get("jargon_terms", []))
    quota_terms: dict[str, int] = dict(audit_cfg.get("quota_terms", {}))
    leak_res = [re.compile(p) for p in audit_cfg.get("leak_patterns", [])]

    lines = text.splitlines()
    in_code = False
    code_start_line = 0
    code_lines = 0
    non_code_lines: list[str] = []

    para_buf: list[str] = []

    def flush_para() -> None:
        if not para_buf:
            return
        joined = "".join(s.strip() for s in para_buf)
        para_buf.clear()
        if not joined:
            return
        # Count visible length (strip markdown emphasis markers only)
        visible = re.sub(r"[*_`]", "", joined)
        if len(visible) > max_para:
            preview = visible[:50] + ("..." if len(visible) > 50 else "")
            res.long_paragraphs.append((len(visible), preview))

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            flush_para()
            if not in_code:
                in_code = True
                code_start_line = idx
                code_lines = 0
            else:
                if code_lines > max_code:
                    res.long_code_blocks.append((code_start_line, code_lines))
                in_code = False
            continue

        if in_code:
            code_lines += 1
            continue

        non_code_lines.append(line)

        for m in re.finditer(r"!\[[^\]]*\]\(([^)]+\.svg)\)", line):
            res.figure_refs.append(m.group(1))

        # Identify plain prose paragraphs (exclude headings, lists, tables, quotes, images, hr)
        is_structural = (
            not stripped
            or stripped.startswith("#")
            or stripped.startswith(">")
            or stripped.startswith("|")
            or stripped.startswith("---")
            or stripped.startswith("***")
            or stripped.startswith("![")
            or bool(re.match(r"^[-*+]\s+", stripped))
            or bool(re.match(r"^\d+\.\s+", stripped))
            or stripped.startswith("<a ")
        )
        if is_structural:
            flush_para()
        else:
            para_buf.append(stripped)

    flush_para()

    prose_all = "\n".join(non_code_lines)
    res.prose_chars = len(prose_all)

    # Check formulaic opening in the opening window (first 1200 chars of non-code text)
    opening_window = prose_all[:1200]
    for pat in FORMULAIC_OPENING_PATTERNS:
        if pat.search(opening_window):
            res.formulaic_opening = True
            break

    # Leak patterns scan full non-code text (including inline code like `[X1, D1]`)
    for pat in leak_res:
        for m in pat.finditer(prose_all):
            res.leak_hits[m.group(0)] += 1

    # Enum scan on non-code prose (including inline backticks, since enums often sit in `...`)
    for m in ALL_CAPS_ENUM_RE.finditer(prose_all):
        res.all_caps_enums[m.group(0)] += 1

    # Jargon, quota, and number soup scan non-code text with inline code stripped
    prose_no_inline = strip_inline_code(prose_all)
    for term in jargon_terms:
        cnt = prose_no_inline.count(term)
        if cnt:
            res.jargon_hits[term] += cnt

    for term in quota_terms:
        res.quota_hits[term] = prose_no_inline.count(term)

    res.number_soup_count = len(NUMBER_SOUP_RE.findall(prose_no_inline))
    return res


def analyze_svg(
    svg_text: str,
    rel_path: str,
    audit_cfg: dict[str, Any],
) -> SvgAuditResult:
    jargon_terms: list[str] = list(audit_cfg.get("jargon_terms", []))
    leak_res = [re.compile(p) for p in audit_cfg.get("leak_patterns", [])]
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        return SvgAuditResult(rel_path=rel_path, xml_ok=False, xml_error=str(exc))

    res = SvgAuditResult(rel_path=rel_path, xml_ok=True)
    chunks: list[str] = []
    for elem in root.iter():
        local = elem.tag.split("}", 1)[-1]
        if local in {"title", "desc", "text", "tspan"}:
            t = "".join(elem.itertext()).strip()
            if t:
                chunks.append(t)
    joined = "\n".join(chunks)

    for term in jargon_terms:
        cnt = joined.count(term)
        if cnt:
            res.jargon_hits[term] += cnt
    for pat in leak_res:
        for m in pat.finditer(joined):
            res.leak_hits[m.group(0)] += 1
    return res


def run_self_test() -> int:
    cfg = {
        "max_prose_paragraph_chars": 80,
        "max_code_block_lines": 5,
        "jargon_terms": ["门禁", "闭环", "静默", "受控"],
        "quota_terms": {"边界": 2},
        "leak_patterns": [r"\[(?:G1|X1|D1)(?:[,/\s]+(?:G1|X1|D1))*\]"],
    }
    sample_md = (
        "# 第 1 章 测试\n\n"
        "然而，一旦进入生产环境，系统会在门禁与闭环处静默失真，"
        "本章先从五维边界与六层边界切入，随后分析受控流程，最后以演练收束。"
        "这里再追加一句凑足超过八十个汉字的长段落用于验证长段告警触发 `PROVISIONAL_OPEN` [X1, D1]。\n\n"
        "```python\n"
        "a = 1\nb = 2\nc = 3\nd = 4\ne = 5\nf = 6\n"
        "```\n"
    )
    res = analyze_markdown(sample_md, "Ch01", "book/chapters/ch01.md", cfg)
    assert len(res.long_paragraphs) == 1, f"Expected 1 long paragraph, got {res.long_paragraphs}"
    assert len(res.long_code_blocks) == 1 and res.long_code_blocks[0][1] == 6
    assert res.all_caps_enums["PROVISIONAL_OPEN"] == 1
    assert res.jargon_hits["门禁"] == 1 and res.jargon_hits["闭环"] == 1
    assert res.quota_hits["边界"] == 2
    assert res.leak_hits["[X1, D1]"] == 1
    assert res.formulaic_opening is True
    assert res.number_soup_count == 2  # 五维, 六层

    svg_sample = '<svg xmlns="http://www.w3.org/2000/svg"><text>核验门禁 [G1]</text></svg>'
    sres = analyze_svg(svg_sample, "fig_01.svg", cfg)
    assert sres.xml_ok and sres.jargon_hits["门禁"] == 1 and sres.leak_hits["[G1]"] == 1

    print("[PASS] r5_book_audit self-test passed (markdown + SVG metrics).")
    return 0


def run_audit(repo_root: Path, config_path: Path, report_path: Path | None) -> int:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    paths_cfg = cfg["paths"]
    struct_cfg = cfg["structure"]
    audit_cfg = cfg["audit"]

    docs: list[DocAuditResult] = []

    # Frontmatter
    fm_rel = paths_cfg.get("frontmatter")
    if fm_rel:
        fm_path = repo_root / fm_rel
        if fm_path.exists():
            docs.append(analyze_markdown(fm_path.read_text(encoding="utf-8"), "Frontmatter", fm_rel, audit_cfg))

    # Part intros
    for p in struct_cfg.get("parts", []):
        intro_rel = p.get("intro_file")
        if intro_rel and (repo_root / intro_rel).exists():
            docs.append(
                analyze_markdown((repo_root / intro_rel).read_text(encoding="utf-8"), p["no"], intro_rel, audit_cfg)
            )

    # Chapters
    ch_dir = repo_root / paths_cfg["chapters_dir"]
    ch_tpl = paths_cfg["chapter_filename_template"]
    ch_count = int(struct_cfg["chapter_count"])
    chapter_docs: list[DocAuditResult] = []
    for num in range(1, ch_count + 1):
        fname = ch_tpl.format(num=num)
        ch_path = ch_dir / fname
        rel = f"{paths_cfg['chapters_dir']}/{fname}"
        if not ch_path.exists():
            print(f"[ERROR] Missing chapter file: {ch_path}")
            return 1
        d = analyze_markdown(ch_path.read_text(encoding="utf-8"), f"Ch{num:02d}", rel, audit_cfg)
        chapter_docs.append(d)
        docs.append(d)

    # SVGs
    fig_dir = repo_root / paths_cfg["figures_dir"]
    fig_glob = struct_cfg.get("figure_glob", "*.svg")
    svg_results: list[SvgAuditResult] = []
    for sp in sorted(fig_dir.glob(fig_glob)):
        rel = f"{paths_cfg['figures_dir']}/{sp.name}"
        svg_results.append(analyze_svg(sp.read_text(encoding="utf-8"), rel, audit_cfg))

    # Aggregate totals
    total_jargon = Counter()
    total_leaks = Counter()
    total_enums = Counter()
    total_long_paras = 0
    total_long_codes = 0
    total_formulaic = 0
    total_num_soup = 0
    for d in docs:
        total_jargon.update(d.jargon_hits)
        total_leaks.update(d.leak_hits)
        total_enums.update(d.all_caps_enums)
        total_long_paras += len(d.long_paragraphs)
        total_long_codes += len(d.long_code_blocks)
        if d.label.startswith("Ch") and d.formulaic_opening:
            total_formulaic += 1
        total_num_soup += d.number_soup_count

    svg_xml_errs = [s for s in svg_results if not s.xml_ok]
    svg_jargon = Counter()
    svg_leaks = Counter()
    for s in svg_results:
        svg_jargon.update(s.jargon_hits)
        svg_leaks.update(s.leak_hits)

    print(f"=== R5+ Book Audit: {cfg['title']} ({cfg['book_id']}) ===")
    print(f"Chapters audited:        {len(chapter_docs)} / {ch_count}")
    print(f"Total prose chars:       {sum(d.prose_chars for d in chapter_docs):,}")
    print(f"Long paragraphs (>180c): {total_long_paras}")
    print(f"Long code blocks (>15L): {total_long_codes}")
    print(f"Formulaic openings:      {total_formulaic} / {len(chapter_docs)}")
    print(f"Number-soup hits:        {total_num_soup}")
    print(f"Jargon hits (prose):     {sum(total_jargon.values())}")
    print(f"Leak tag hits (prose):   {sum(total_leaks.values())}")
    print(f"ALL_CAPS_ENUM hits:      {sum(total_enums.values())} ({len(total_enums)} unique)")
    print(f"SVGs audited:            {len(svg_results)} (XML errors: {len(svg_xml_errs)})")
    print(f"SVG jargon / leak hits:  {sum(svg_jargon.values())} / {sum(svg_leaks.values())}")

    if report_path:
        quota_keys = list(audit_cfg.get("quota_terms", {}).keys())
        quota_hdr = " | ".join(f"`{k}`(≤{audit_cfg['quota_terms'][k]})" for k in quota_keys)
        try:
            config_display = config_path.relative_to(repo_root).as_posix()
        except ValueError:
            config_display = config_path.name
        lines = [
            f"# 《{cfg['title']}》R5+ 量化体检报告",
            "",
            f"由 `book/scripts/r5_book_audit.py` 基于 `{config_display}` 自动生成。",
            "",
            "## 1. 全书总览",
            "",
            f"* **扫描范围**：{len(chapter_docs)} 章正文 + 前言与篇导语 + {len(svg_results)} 幅 SVG",
            f"* **正文总字数（去代码块）**：{sum(d.prose_chars for d in chapter_docs):,}",
            f"* **超长段落（>{audit_cfg.get('max_prose_paragraph_chars', 180)} 字）**：{total_long_paras} 段",
            f"* **超长代码块（>{audit_cfg.get('max_code_block_lines', 15)} 行）**：{total_long_codes} 块",
            f"* **八股开篇命中章数**：{total_formulaic} / {len(chapter_docs)}",
            f"* **分类学“数字汤”命中**：{total_num_soup} 处",
            f"* **正文行话 / 内部泄漏标签 / 全大写枚举**：{sum(total_jargon.values())} / {sum(total_leaks.values())} / {sum(total_enums.values())}",
            f"* **SVG 质量体检**：{len(svg_results)} 幅（XML 报错 {len(svg_xml_errs)}，行话 {sum(svg_jargon.values())}，泄漏标签 {sum(svg_leaks.values())}）",
            "",
            "## 2. 逐章体检明细",
            "",
            f"| 模块 | 正文字数 | 超长段 | 长代码块 | 八股开篇 | 数字汤 | 行话 | 泄漏标签 | 大写枚举 | {quota_hdr} |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | " + " | ".join(":---:" for _ in quota_keys) + " |",
        ]
        for d in docs:
            q_vals = " | ".join(str(d.quota_hits.get(k, 0)) for k in quota_keys)
            f_mark = "是" if d.formulaic_opening else "-"
            lines.append(
                f"| `{d.label}` | {d.prose_chars:,} | {len(d.long_paragraphs)} | {len(d.long_code_blocks)} | "
                f"{f_mark} | {d.number_soup_count} | {sum(d.jargon_hits.values())} | "
                f"{sum(d.leak_hits.values())} | {sum(d.all_caps_enums.values())} | {q_vals} |"
            )

        lines.extend([
            "",
            "## 3. 正文高频行话排行（Top 20）",
            "",
            "| 词汇 | 出现次数 |",
            "| :--- | :---: |",
        ])
        for term, cnt in total_jargon.most_common(20):
            lines.append(f"| `{term}` | {cnt} |")

        if total_leaks:
            lines.extend([
                "",
                "## 4. 正文内部泄漏标签排行（Top 20）",
                "",
                "| 标签 | 出现次数 |",
                "| :--- | :---: |",
            ])
            for tag, cnt in total_leaks.most_common(20):
                lines.append(f"| `{tag}` | {cnt} |")

        if total_enums:
            lines.extend([
                "",
                "## 5. 正文全大写枚举串排行（Top 20）",
                "",
                "| 枚举标识 | 出现次数 |",
                "| :--- | :---: |",
            ])
            for enum_tok, cnt in total_enums.most_common(20):
                lines.append(f"| `{enum_tok}` | {cnt} |")

        lines.extend([
            "",
            "## 6. SVG 图稿残留统计",
            "",
            "| 图稿 | XML | 行话数 | 泄漏标签数 | 命中详情 |",
            "| :--- | :---: | :---: | :---: | :--- |",
        ])
        for s in svg_results:
            details = ", ".join(
                [f"{k}:{v}" for k, v in s.jargon_hits.most_common(5)]
                + [f"leak({k}):{v}" for k, v in s.leak_hits.most_common(5)]
            ) or "-"
            lines.append(
                f"| `{Path(s.rel_path).name}` | {'OK' if s.xml_ok else 'ERR'} | "
                f"{sum(s.jargon_hits.values())} | {sum(s.leak_hits.values())} | {details} |"
            )

        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Audit report written: {report_path}")

    return 1 if svg_xml_errs else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Config-driven R5+ book & SVG quality auditor")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-tests")
    parser.add_argument("--config", help="Path to book-r5-config.json")
    parser.add_argument("--report", help="Optional output Markdown audit report path")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Repository root directory",
    )
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.config:
        parser.error("--config is required unless --self-test is passed")

    repo_root = Path(args.repo_root).resolve()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (repo_root / config_path).resolve()
    report_path = None
    if args.report:
        rp = Path(args.report)
        report_path = rp if rp.is_absolute() else (repo_root / rp).resolve()
    return run_audit(repo_root, config_path, report_path)


if __name__ == "__main__":
    sys.exit(main())
