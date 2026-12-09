#!/usr/bin/env python3
"""
Config-driven, XML-preserving R5+ visual terminology synchronizer.

Generalizes the battle-tested R5-VIS synchronizer across multi-book repositories.
Supports both:
  - layout="single": one SVG directory (e.g., book/figures/fig_*.svg)
  - layout="dual_mono_color": paired monochrome + color SVGs with 100% text-parity checks

Safety guarantees:
  - Modifies ONLY text content inside SVG <title>, <desc>, <text>, <tspan> nodes;
    NEVER re-serializes XML namespaces, coordinates, colors, or style attributes.
  - Preserves multi-space SVG column alignment (space cleanup matches single spaces only).
  - Validates XML well-formedness on every SVG via xml.etree.ElementTree.
  - Tracks approximate CJK display-width deltas and flags expansions > +1.05 CJK chars.
  - Strictly idempotent: running --apply twice yields zero changes on the second pass.

Usage:
  python3 book/scripts/sync_r5_visual_terminology.py --self-test
  python3 book/scripts/sync_r5_visual_terminology.py --config book/planning/r5/book-r5-config.json --check
  python3 book/scripts/sync_r5_visual_terminology.py --config book/planning/r5/book-r5-config.json --apply
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


STANDALONE_AGENT_RE = re.compile(
    r"(?<!Operations )"
    r"(?<!Data )"
    r"(?<!Coding )"
    r"(?<![A-Za-z0-9_-])"
    r"Agent"
    r"(?![A-Za-z0-9_-])"
    r"(?!\s+(?:Skills|Harness|Card|Skill|Extension|Kit))"
)

AGENT_NOUN_PATTERN = r"(?:分析|执行|构建|维护型|工程型|探索型|消费)?智能体"
CJK_SPACE_BEFORE_AGENT_RE = re.compile(rf"([\u4e00-\u9fff])(?<! ) (?! )({AGENT_NOUN_PATTERN})")
CJK_SPACE_AFTER_AGENT_RE = re.compile(rf"({AGENT_NOUN_PATTERN})(?<! ) (?! )([\u4e00-\u9fff])")
CJK_SPACE_AFTER_APPROVAL_RE = re.compile(r"(审批动作)(?<! ) (?! )([\u4e00-\u9fff])")
CJK_CJK_SPACE_RE = re.compile(r"([\u4e00-\u9fff])(?<! ) (?! )([\u4e00-\u9fff])")

SVG_TEXT_ELEMENT_RE = re.compile(r"(<(title|desc|text)\b[^>]*>)(.*?)(</\2>)", flags=re.DOTALL)
INNER_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
IMG_LINE_RE = re.compile(r"^(!\[)(图\s*\d+-\d+[^\]]*)(\]\(([^)]+\.svg)\))$")


@dataclass
class WidthWarning:
    file_rel: str
    before: str
    after: str
    delta_cjk: float


def approx_cjk_width(text: str) -> float:
    width = 0.0
    for ch in text:
        code = ord(ch)
        if (
            0x4E00 <= code <= 0x9FFF
            or 0x3000 <= code <= 0x303F
            or 0xFF00 <= code <= 0xFFEF
            or 0x2014 <= code <= 0x2026
        ):
            width += 1.0
        else:
            width += 0.52
    return width


def transform_svg_text(
    text: str,
    filename: str,
    sync_cfg: dict[str, Any],
    compiled_regex_rules: list[tuple[re.Pattern[str], str, str]],
    counter: Counter[str],
) -> str:
    out = text

    for rx, repl, label in compiled_regex_rules:
        out2, n = rx.subn(repl, out)
        if n > 0:
            out = out2
            counter[f"[regex] {label}"] += n

    file_rules: dict[str, list[list[str]]] = sync_cfg.get("file_specific_svg_rules", {})
    for old, new in file_rules.get(filename, []):
        if old in out:
            n = out.count(old)
            out = out.replace(old, new)
            counter[f"[file:{filename}] {old} -> {new}"] += n

    for old, new in sync_cfg.get("global_svg_literal_rules", []):
        if old in out:
            n = out.count(old)
            out = out.replace(old, new)
            counter[f"{old} -> {new}"] += n

    if sync_cfg.get("convert_standalone_agent", False) and "Agent" in out:
        out2, n = STANDALONE_AGENT_RE.subn("智能体", out)
        if n > 0:
            out = out2
            counter["Agent -> 智能体"] += n

    if "智能体" in out:
        out = CJK_SPACE_BEFORE_AGENT_RE.sub(r"\1\2", out)
        out = CJK_SPACE_AFTER_AGENT_RE.sub(r"\1\2", out)
    if "审批动作" in out:
        out = CJK_SPACE_AFTER_APPROVAL_RE.sub(r"\1\2", out)

    return out


def process_svg_content(
    svg_text: str,
    filename: str,
    file_rel: str,
    sync_cfg: dict[str, Any],
    compiled_regex_rules: list[tuple[re.Pattern[str], str, str]],
    counter: Counter[str],
    width_warnings: list[WidthWarning],
    width_warn_threshold: float = 1.05,
) -> str:
    def repl_element(m: re.Match[str]) -> str:
        open_tag, tag_name, inner, close_tag = m.group(1), m.group(2), m.group(3), m.group(4)
        parts = INNER_TAG_SPLIT_RE.split(inner)
        new_parts = []
        changed = False
        for part in parts:
            if not part or part.startswith("<"):
                new_parts.append(part)
                continue
            updated = transform_svg_text(part, filename, sync_cfg, compiled_regex_rules, counter)
            if updated != part:
                changed = True
                if tag_name == "text":
                    delta = approx_cjk_width(updated) - approx_cjk_width(part)
                    if delta > width_warn_threshold:
                        width_warnings.append(
                            WidthWarning(
                                file_rel=file_rel,
                                before=part.strip(),
                                after=updated.strip(),
                                delta_cjk=delta,
                            )
                        )
            new_parts.append(updated)
        if not changed:
            return m.group(0)
        return open_tag + "".join(new_parts) + close_tag

    return SVG_TEXT_ELEMENT_RE.sub(repl_element, svg_text)


def extract_svg_text_nodes(svg_text: str) -> list[str]:
    root = ET.fromstring(svg_text)
    texts: list[str] = []
    for elem in root.iter():
        local = elem.tag.split("}", 1)[-1]
        if local in {"title", "desc", "text", "tspan"}:
            t = "".join(elem.itertext()).strip()
            if t:
                texts.append(f"{local}:{t}")
    return texts


def transform_caption(caption: str, sync_cfg: dict[str, Any], counter: Counter[str]) -> str:
    out = caption
    for old, new in sync_cfg.get("caption_rules", []):
        if old in out:
            n = out.count(old)
            out = out.replace(old, new)
            counter[f"[caption] {old} -> {new}"] += n
    if "智能体" in out:
        out = CJK_SPACE_BEFORE_AGENT_RE.sub(r"\1\2", out)
        out = CJK_SPACE_AFTER_AGENT_RE.sub(r"\1\2", out)
    out = CJK_CJK_SPACE_RE.sub(r"\1\2", out)
    return out


def process_markdown_captions(
    md_text: str,
    sync_cfg: dict[str, Any],
    counter: Counter[str],
) -> tuple[str, list[tuple[str, str]], dict[str, str]]:
    new_lines: list[str] = []
    diffs: list[tuple[str, str]] = []
    captions_by_stem: dict[str, str] = {}

    for line in md_text.splitlines():
        m = IMG_LINE_RE.match(line)
        if not m:
            new_lines.append(line)
            continue
        prefix, cap, suffix, rel_path = m.group(1), m.group(2), m.group(3), m.group(4)
        cap_norm = re.sub(r"^图(\d+-\d+)", r"图 \1", cap)
        if cap_norm != cap:
            counter["[caption] 图XX-Y -> 图 XX-Y"] += 1
        cap_new = transform_caption(cap_norm, sync_cfg, counter)
        new_line = f"{prefix}{cap_new}{suffix}"
        if new_line != line:
            diffs.append((cap, cap_new))
        stem = Path(os.path.basename(rel_path)).stem
        captions_by_stem[stem] = cap_new
        new_lines.append(new_line)

    trailing = "\n" if md_text.endswith("\n") else ""
    return "\n".join(new_lines) + trailing, diffs, captions_by_stem


def sync_figure_registry(
    registry_text: str,
    caption_by_stem: dict[str, str],
    counter: Counter[str],
) -> tuple[str, int]:
    new_lines: list[str] = []
    updated_rows = 0
    row_re = re.compile(r"^(\|\s*`([^`]+)`\s*\|\s*[^|]+\|\s*)([^|]+?)(\s*\|.*)$")
    for line in registry_text.splitlines():
        m = row_re.match(line)
        if not m:
            new_lines.append(line)
            continue
        head, fig_id, old_cap, tail = m.group(1), m.group(2), m.group(3).strip(), m.group(4)
        target_cap = caption_by_stem.get(fig_id)
        if target_cap and target_cap != old_cap:
            new_lines.append(f"{head}{target_cap}{tail}")
            updated_rows += 1
            counter["[registry] caption synced"] += 1
        else:
            new_lines.append(line)
    trailing = "\n" if registry_text.endswith("\n") else ""
    return "\n".join(new_lines) + trailing, updated_rows


def compile_regex_rules(sync_cfg: dict[str, Any]) -> list[tuple[re.Pattern[str], str, str]]:
    compiled = []
    for item in sync_cfg.get("svg_regex_rules", []):
        compiled.append((re.compile(item["pattern"]), item["replacement"], item.get("label", item["pattern"])))
    return compiled


def run_self_test() -> int:
    sync_cfg = {
        "svg_regex_rules": [
            {
                "pattern": r"\s*\(落实\s*R\d+-\d+\)",
                "replacement": "",
                "label": "strip R1-XX",
            },
            {
                "pattern": r"\s*\[(?:G1|G2|X1|D1)(?:[,/\s]+(?:G1|G2|X1|D1))*\]",
                "replacement": "",
                "label": "strip [G1/D1]",
            },
        ],
        "file_specific_svg_rules": {},
        "global_svg_literal_rules": [
            ["AI 增强基线", "AI 增强方案"],
            ["门禁", "关卡"],
            ["受控 Action", "审批动作"],
            ["执行 Agent", "执行智能体"],
        ],
        "convert_standalone_agent": True,
        "caption_rules": [
            ["INFORMATION\\_SCHEMA.JOBS", "INFORMATION_SCHEMA.JOBS"],
            ["门禁", "关卡"],
        ],
    }
    compiled = compile_regex_rules(sync_cfg)
    c: Counter[str] = Counter()
    sample = (
        '<svg xmlns="http://www.w3.org/2000/svg"><g data-role="Agent-gate">'
        "<text>人工裁决门禁 G1 (落实 R1-05) [D1]</text>"
        "<text>W × A3 AI 增强基线</text>"
        "<text>Data / 执行 Agent     履约 / BI</text>"
        "<text>受控 Action 契约与 Agent Skills</text>"
        "</g></svg>"
    )
    out1 = process_svg_content(sample, "Sample.svg", "Sample.svg", sync_cfg, compiled, c, [])
    ET.fromstring(out1)
    assert 'data-role="Agent-gate"' in out1
    assert "人工裁决关卡 G1</text>" in out1, out1
    assert "AI 增强方案" in out1, out1
    assert "执行智能体     履约" in out1, out1
    assert "审批动作契约与 Agent Skills" in out1, out1

    # Idempotency check
    c2: Counter[str] = Counter()
    out2 = process_svg_content(out1, "Sample.svg", "Sample.svg", sync_cfg, compiled, c2, [])
    assert out2 == out1 and not c2, f"Not idempotent: {c2}"

    # Caption-only scope check
    md = (
        "# 第 13 章\n\n"
        "正文里的 门禁 不应被图注脚本改动。\n\n"
        "![图13-1：BigQuery INFORMATION\\_SCHEMA.JOBS 审计门禁](../figures/fig_13_01.svg)\n"
    )
    md_out, diffs, stems = process_markdown_captions(md, sync_cfg, Counter())
    assert "正文里的 门禁 不应被图注脚本改动。" in md_out
    assert "![图 13-1：BigQuery INFORMATION_SCHEMA.JOBS 审计关卡](../figures/fig_13_01.svg)" in md_out
    assert len(diffs) == 1 and "fig_13_01" in stems
    print("[PASS] sync_r5_visual_terminology self-test (6 invariants verified)")
    return 0


def run_sync(repo_root: Path, config_path: Path, apply_changes: bool) -> int:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    paths = cfg["paths"]
    structure = cfg["structure"]
    sync_cfg = cfg["visual_sync"]
    compiled_regex = compile_regex_rules(sync_cfg)

    fig_dir = repo_root / paths["figures_dir"]
    color_dir = (repo_root / paths["color_figures_dir"]) if paths.get("color_figures_dir") else None
    layout = sync_cfg.get("layout", "dual_mono_color" if color_dir else "single")
    fig_glob = structure.get("figure_glob", "*.svg")
    expected_figs = int(structure.get("expected_figure_count", 0))

    primary_svgs = sorted(fig_dir.glob(fig_glob))
    if expected_figs and len(primary_svgs) != expected_figs:
        print(f"[ERROR] Expected {expected_figs} SVGs in {fig_dir}; found {len(primary_svgs)}")
        return 1

    counter: Counter[str] = Counter()
    width_warnings: list[WidthWarning] = []
    changed_svgs: list[str] = []
    xml_errors: list[str] = []
    parity_errors: list[str] = []

    total_svg_files = len(primary_svgs) * (2 if layout == "dual_mono_color" else 1)

    for primary_path in primary_svgs:
        fname = primary_path.name
        rel_primary = str(primary_path.relative_to(repo_root)).replace("\\", "/")
        raw_primary = primary_path.read_text(encoding="utf-8")
        new_primary = process_svg_content(
            raw_primary, fname, rel_primary, sync_cfg, compiled_regex, counter, width_warnings
        )
        try:
            primary_nodes = extract_svg_text_nodes(new_primary)
        except ET.ParseError as exc:
            xml_errors.append(f"{rel_primary}: {exc}")
            primary_nodes = []

        if new_primary != raw_primary:
            changed_svgs.append(rel_primary)
            if apply_changes:
                primary_path.write_text(new_primary, encoding="utf-8")

        if layout == "dual_mono_color":
            if color_dir is None or not (color_dir / fname).exists():
                parity_errors.append(f"Missing color pair: {fname}")
                continue
            color_path = color_dir / fname
            rel_color = str(color_path.relative_to(repo_root)).replace("\\", "/")
            raw_color = color_path.read_text(encoding="utf-8")
            new_color = process_svg_content(
                raw_color, fname, rel_color, sync_cfg, compiled_regex, counter, []
            )
            try:
                color_nodes = extract_svg_text_nodes(new_color)
            except ET.ParseError as exc:
                xml_errors.append(f"{rel_color}: {exc}")
                color_nodes = []

            if primary_nodes != color_nodes:
                parity_errors.append(f"{fname}: mono/color text mismatch ({len(primary_nodes)} vs {len(color_nodes)})")
            if new_color != raw_color:
                changed_svgs.append(rel_color)
                if apply_changes:
                    color_path.write_text(new_color, encoding="utf-8")

    # Process captions across chapters + extra caption_files (e.g., front-matter.md)
    caption_targets: list[Path] = []
    for extra in sync_cfg.get("caption_files", []):
        p = repo_root / extra
        if p.exists():
            caption_targets.append(p)
    ch_dir = repo_root / paths["chapters_dir"]
    ch_tpl = paths["chapter_filename_template"]
    for num in range(1, int(structure["chapter_count"]) + 1):
        caption_targets.append(ch_dir / ch_tpl.format(num=num))

    changed_md_files: list[str] = []
    caption_diffs_all: list[tuple[str, str, str]] = []
    captions_by_stem: dict[str, str] = {}

    for md_path in caption_targets:
        if not md_path.exists():
            continue
        raw_md = md_path.read_text(encoding="utf-8")
        new_md, diffs, stems = process_markdown_captions(raw_md, sync_cfg, counter)
        captions_by_stem.update(stems)
        if new_md != raw_md:
            rel_md = str(md_path.relative_to(repo_root)).replace("\\", "/")
            changed_md_files.append(rel_md)
            for old_c, new_c in diffs:
                caption_diffs_all.append((md_path.name, old_c, new_c))
            if apply_changes:
                md_path.write_text(new_md, encoding="utf-8")

    # Optional Figure Registry sync
    registry_rows = 0
    reg_rel = paths.get("figure_registry")
    if reg_rel and (repo_root / reg_rel).exists():
        reg_path = repo_root / reg_rel
        reg_raw = reg_path.read_text(encoding="utf-8")
        reg_new, registry_rows = sync_figure_registry(reg_raw, captions_by_stem, counter)
        if apply_changes and reg_new != reg_raw:
            reg_path.write_text(reg_new, encoding="utf-8")

    mode_str = "APPLY" if apply_changes else "CHECK (dry-run)"
    print(f"=== R5+ Visual Sync: {cfg['title']} [{mode_str}] ===")
    print(f"Layout:                {layout}")
    print(f"SVGs changed:          {len(changed_svgs)} / {total_svg_files}")
    print(f"Markdown files changed:{len(changed_md_files)} ({len(caption_diffs_all)} captions)")
    print(f"Unique captions found: {len(captions_by_stem)}")
    if reg_rel:
        print(f"Registry rows synced:  {registry_rows}")
    print(f"XML parse errors:      {len(xml_errors)}")
    print(f"Parity errors:         {len(parity_errors)}")
    print(f"Width warnings (>+1):  {len(width_warnings)}")

    if xml_errors:
        print("\n[XML ERRORS]")
        for e in xml_errors:
            print("  -", e)
    if parity_errors:
        print("\n[PARITY ERRORS]")
        for e in parity_errors:
            print("  -", e)
    if caption_diffs_all:
        print("\n[CAPTION CHANGES]")
        for fname, old_c, new_c in caption_diffs_all:
            print(f"  - {fname}: {old_c}  ==>  {new_c}")
    if width_warnings:
        print("\n[WIDTH EXPANSION WARNINGS]")
        for w in width_warnings:
            print(f"  - {w.file_rel} (+{w.delta_cjk:.1f} CJK): '{w.before}' -> '{w.after}'")

    report_rel = paths.get("visual_sync_report")
    if apply_changes and report_rel and not xml_errors and not parity_errors:
        report_path = repo_root / report_rel
        lines = [
            f"# 《{cfg['title']}》波次四视觉术语同步审计报告",
            "",
            f"本报告由 `book/scripts/sync_r5_visual_terminology.py --config {config_path.name} --apply` 自动生成。",
            "",
            "## 1. 执行摘要",
            "",
            f"* **图稿模式**：`{layout}`",
            f"* **SVG 改动数**：{len(changed_svgs)} / {total_svg_files}",
            f"* **图注改动数**：{len(caption_diffs_all)} 条（涉及 {len(changed_md_files)} 个 Markdown 文件；共检出 {len(captions_by_stem)} 处唯一图锚点）",
            f"* **XML 合法性校验**：{total_svg_files} / {total_svg_files} 全部通过（0 报错）",
            f"* **宽度增幅预警（> +1.05 汉字宽）**：{len(width_warnings)} 处",
            "",
            "## 2. 术语替换频次统计",
            "",
            "| 替换规则 | 命中次数 |",
            "| :--- | :---: |",
        ]
        for rule, cnt in counter.most_common():
            lines.append(f"| `{rule}` | {cnt} |")

        if caption_diffs_all:
            lines.extend([
                "",
                "## 3. 图注改动明细",
                "",
                "| 文件 | 原图注 | 同步后图注 |",
                "| :--- | :--- | :--- |",
            ])
            for fname, old_c, new_c in caption_diffs_all:
                lines.append(f"| `{fname}` | {old_c} | {new_c} |")

        if width_warnings:
            lines.extend([
                "",
                "## 4. 宽度增幅目视抽检清单",
                "",
                "| 图稿 | 宽度增幅（约汉字数） | 原文本 | 替换后文本 |",
                "| :--- | :---: | :--- | :--- |",
            ])
            for w in width_warnings:
                lines.append(f"| `{w.file_rel}` | +{w.delta_cjk:.1f} | `{w.before}` | `{w.after}` |")

        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nAudit report written: {report_path}")

    return 1 if (xml_errors or parity_errors) else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Config-driven R5+ visual terminology synchronizer")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true", help="Run built-in unit self-test")
    group.add_argument("--check", action="store_true", help="Dry-run audit without modifying files")
    group.add_argument("--apply", action="store_true", help="Apply sync to SVGs and captions")
    parser.add_argument("--config", help="Path to book-r5-config.json")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Repository root directory",
    )
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.config:
        parser.error("--config is required for --check / --apply")

    repo_root = Path(args.repo_root).resolve()
    config_path = (repo_root / args.config).resolve() if not Path(args.config).is_absolute() else Path(args.config)
    return run_sync(repo_root, config_path, apply_changes=args.apply)


if __name__ == "__main__":
    sys.exit(main())
