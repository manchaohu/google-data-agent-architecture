#!/usr/bin/env python3
"""
Config-driven, XML-preserving R5+ visual terminology synchronizer.

Supports both single-directory SVG books (e.g. Data Agent / Cloud Agent /
Enterprise AI Architecture) and dual mono+color SVG books (e.g. Ontology).

Safety guarantees inherited from the Ontology Wave 4 audit:
  - Modifies ONLY text inside SVG <title>, <desc>, <text>, <tspan>; never alters
    XML attributes, namespaces, coordinates, colors, or styles.
  - Validates XML well-formedness on 100% of SVGs via xml.etree.ElementTree.
  - Enforces 100% mono/color text-node parity when layout == "dual".
  - Enforces multi-space preservation invariant: single-space cleanup NEVER
    collapses deliberate 2+ space SVG column alignment runs.
  - Tracks approximate CJK display-width expansion and flags deltas > +1.05 CJK.
  - Strictly idempotent: running --check after --apply reports 0 changes.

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
    r"(?<![A-Za-z0-9_-])"
    r"Agent"
    r"(?![A-Za-z0-9_-])"
    r"(?!\s+(?:Skills|Harness|Card|Skill|Extension))"
)

# Single-space-only cleanup: preserves 2+ consecutive spaces used for SVG column padding.
AGENT_NOUN_PATTERN = r"(?:分析|执行|构建|维护型|工程型|探索型|消费)?智能体"
CJK_SPACE_BEFORE_AGENT_RE = re.compile(
    rf"([\u4e00-\u9fff])(?<! ) (?! )({AGENT_NOUN_PATTERN})"
)
CJK_SPACE_AFTER_AGENT_RE = re.compile(
    rf"({AGENT_NOUN_PATTERN})(?<! ) (?! )([\u4e00-\u9fff])"
)
CJK_SPACE_AFTER_APPROVAL_RE = re.compile(r"(审批动作)(?<! ) (?! )([\u4e00-\u9fff])")
CJK_SINGLE_SPACE_CJK_RE = re.compile(r"([\u4e00-\u9fff])(?<! ) (?! )([\u4e00-\u9fff])")
MULTI_SPACE_RUN_RE = re.compile(r" {2,}")

SVG_TEXT_ELEMENT_RE = re.compile(
    r"(<(title|desc|text)\b[^>]*>)(.*?)(</\2>)",
    flags=re.DOTALL,
)
INNER_TAG_SPLIT_RE = re.compile(r"(<[^>]+>)")
CHAPTER_IMG_LINE_RE = re.compile(r"^(!\[)(图\s*\d+-\d+[^\]]*)(\]\(([^)]+\.svg)\))$")


@dataclass
class WidthWarning:
    file_rel: str
    before: str
    after: str
    delta_cjk: float


@dataclass
class SyncRules:
    svg_regex_rules: list[tuple[re.Pattern[str], str, str]]
    file_specific_svg_rules: dict[str, list[tuple[str, str]]]
    global_svg_literal_rules: list[tuple[str, str]]
    convert_standalone_agent: bool
    caption_rules: list[tuple[str, str]]


def load_rules(vs_cfg: dict[str, Any]) -> SyncRules:
    svg_regex_rules = [
        (re.compile(r["pattern"]), r["replacement"], r.get("label", r["pattern"]))
        for r in vs_cfg.get("svg_regex_rules", [])
    ]
    file_specific = {
        fname: [(pair[0], pair[1]) for pair in pairs]
        for fname, pairs in vs_cfg.get("file_specific_svg_rules", {}).items()
    }
    global_lit = [(pair[0], pair[1]) for pair in vs_cfg.get("global_svg_literal_rules", [])]
    caption_rules = [(pair[0], pair[1]) for pair in vs_cfg.get("caption_rules", [])]
    return SyncRules(
        svg_regex_rules=svg_regex_rules,
        file_specific_svg_rules=file_specific,
        global_svg_literal_rules=global_lit,
        convert_standalone_agent=bool(vs_cfg.get("convert_standalone_agent", False)),
        caption_rules=caption_rules,
    )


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


def transform_svg_text(text: str, filename: str, rules: SyncRules, counter: Counter[str]) -> str:
    out = text

    for pat, repl, label in rules.svg_regex_rules:
        out2, n = pat.subn(repl, out)
        if n > 0:
            out = out2
            counter[f"[regex] {label}"] += n

    for old, new in rules.file_specific_svg_rules.get(filename, []):
        if old in out:
            n = out.count(old)
            out = out.replace(old, new)
            counter[f"[file:{filename}] {old} -> {new}"] += n

    for old, new in rules.global_svg_literal_rules:
        if old in out:
            n = out.count(old)
            out = out.replace(old, new)
            counter[f"{old} -> {new}"] += n

    if rules.convert_standalone_agent and "Agent" in out:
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
    rules: SyncRules,
    counter: Counter[str],
    width_warnings: list[WidthWarning],
    multispace_violations: list[str],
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
            updated = transform_svg_text(part, filename, rules, counter)
            if updated != part:
                changed = True
                before_runs = MULTI_SPACE_RUN_RE.findall(part)
                after_runs = MULTI_SPACE_RUN_RE.findall(updated)
                if len(after_runs) < len(before_runs) or sum(len(r) for r in after_runs) < sum(len(r) for r in before_runs):
                    multispace_violations.append(
                        f"{file_rel}: multi-space padding altered: {part!r} -> {updated!r}"
                    )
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


def transform_caption(caption: str, rules: SyncRules, counter: Counter[str]) -> str:
    out = caption
    for old, new in rules.caption_rules:
        if old in out:
            n = out.count(old)
            out = out.replace(old, new)
            counter[f"[caption] {old} -> {new}"] += n
    if "智能体" in out:
        out = CJK_SPACE_BEFORE_AGENT_RE.sub(r"\1\2", out)
        out = CJK_SPACE_AFTER_AGENT_RE.sub(r"\1\2", out)
    out = CJK_SINGLE_SPACE_CJK_RE.sub(r"\1\2", out)
    return out


def process_markdown_captions(
    md_text: str,
    rules: SyncRules,
    counter: Counter[str],
) -> tuple[str, list[tuple[str, str]], dict[str, str]]:
    new_lines: list[str] = []
    diffs: list[tuple[str, str]] = []
    captions_by_file: dict[str, str] = {}

    for line in md_text.splitlines():
        m = CHAPTER_IMG_LINE_RE.match(line)
        if not m:
            new_lines.append(line)
            continue
        prefix, cap, suffix, rel_svg = m.group(1), m.group(2), m.group(3), m.group(4)
        cap_norm = re.sub(r"^图(\d+-\d+)", r"图 \1", cap)
        if cap_norm != cap:
            counter["[caption] 图XX-Y -> 图 XX-Y"] += 1
        cap_new = transform_caption(cap_norm, rules, counter)
        new_line = f"{prefix}{cap_new}{suffix}"
        if new_line != line:
            diffs.append((cap, cap_new))
        captions_by_file[os.path.basename(rel_svg)] = cap_new
        new_lines.append(new_line)

    trailing = "\n" if md_text.endswith("\n") else ""
    return "\n".join(new_lines) + trailing, diffs, captions_by_file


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


def run_self_test() -> int:
    rules = load_rules({
        "svg_regex_rules": [
            {"pattern": r"\s*\(落实\s*R\d+-\d+\)", "replacement": "", "label": "strip R1-XX"},
            {"pattern": r"\s*\[(?:G1|X1|D1)(?:[,/\s]+(?:G1|X1|D1))*\]", "replacement": "", "label": "strip [G1]"},
        ],
        "file_specific_svg_rules": {},
        "global_svg_literal_rules": [
            ["AI 增强基线", "AI 增强方案"],
            ["强基线", "传统方案"],
            ["受控 Action", "审批动作"],
            ["执行 Agent", "执行智能体"],
            ["门禁", "关卡"],
        ],
        "convert_standalone_agent": True,
        "caption_rules": [
            ["INFORMATION\\_SCHEMA.JOBS", "INFORMATION_SCHEMA.JOBS"],
            ["门禁", "关卡"],
        ],
    })

    # 1. Protected terms + regex tag stripping + regressions + 5-space preservation
    c: Counter[str] = Counter()
    w: list[WidthWarning] = []
    ms: list[str] = []
    sample = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 400">'
        '<g class="Agent" data-id="gate">'
        "<text>Agent2Agent 与 Agent Skills、Operations Agent 保留</text>"
        "<text>W × A3 AI 增强基线；门禁 (落实 R1-05) [G1, D1]</text>"
        "<text>Data / 执行 Agent     履约 / 售后</text>"
        "<text>受控 Action 契约；amount&gt;0</text>"
        "</g></svg>"
    )
    out1 = process_svg_content(sample, "Sample.svg", "Sample.svg", rules, c, w, ms)
    ET.fromstring(out1)
    assert not ms, f"Unexpected multi-space violation: {ms}"
    assert 'class="Agent" data-id="gate"' in out1
    assert "Agent2Agent 与 Agent Skills、Operations Agent 保留" in out1
    assert "AI 增强方案" in out1 and "增传统方案" not in out1
    assert "关卡</text>" in out1 and "R1-05" not in out1 and "[G1, D1]" not in out1
    assert "执行智能体     履约" in out1
    assert "审批动作契约；amount&gt;0" in out1

    # 2. Idempotency
    c2: Counter[str] = Counter()
    out2 = process_svg_content(out1, "Sample.svg", "Sample.svg", rules, c2, [], [])
    assert out2 == out1 and not c2, f"Not idempotent: {c2}"

    # 3. Caption-only scope
    c3: Counter[str] = Counter()
    md = (
        "# 第 13 章\n\n"
        "正文中的 门禁 不应由同步脚本修改。\n\n"
        "![图13-1：BigQuery INFORMATION\\_SCHEMA.JOBS 核验门禁](../figures/fig_13_01.svg)\n"
    )
    md_out, diffs, cmap = process_markdown_captions(md, rules, c3)
    assert "正文中的 门禁 不应由同步脚本修改。" in md_out
    assert "![图 13-1：BigQuery INFORMATION_SCHEMA.JOBS 核验关卡](../figures/fig_13_01.svg)" in md_out
    assert len(diffs) == 1 and "fig_13_01.svg" in cmap

    print("[PASS] sync_r5_visual_terminology self-test passed (all invariants verified).")
    return 0


def run_sync(repo_root: Path, config_path: Path, apply_changes: bool) -> int:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    paths_cfg = cfg["paths"]
    struct_cfg = cfg["structure"]
    vs_cfg = cfg["visual_sync"]
    rules = load_rules(vs_cfg)

    layout = vs_cfg.get("layout", "single")
    fig_dir = repo_root / paths_cfg["figures_dir"]
    color_dir = (repo_root / paths_cfg["color_figures_dir"]) if paths_cfg.get("color_figures_dir") else None
    fig_glob = struct_cfg.get("figure_glob", "*.svg")
    expected_figs = int(struct_cfg.get("expected_figure_count", 0))

    primary_svgs = sorted(fig_dir.glob(fig_glob))
    if expected_figs and len(primary_svgs) != expected_figs:
        print(f"[ERROR] Expected {expected_figs} SVGs in {fig_dir}; found {len(primary_svgs)}")
        return 1

    counter: Counter[str] = Counter()
    width_warnings: list[WidthWarning] = []
    multispace_violations: list[str] = []
    changed_svg_files: list[str] = []
    parity_errors: list[str] = []
    xml_errors: list[str] = []

    total_svg_slots = len(primary_svgs) * (2 if layout == "dual" else 1)

    for svg_path in primary_svgs:
        fname = svg_path.name
        rel_primary = f"{paths_cfg['figures_dir']}/{fname}"
        raw_primary = svg_path.read_text(encoding="utf-8")
        new_primary = process_svg_content(
            raw_primary, fname, rel_primary, rules, counter, width_warnings, multispace_violations
        )

        try:
            primary_nodes = extract_svg_text_nodes(new_primary)
        except ET.ParseError as exc:
            xml_errors.append(f"{rel_primary}: {exc}")
            primary_nodes = []

        if new_primary != raw_primary:
            changed_svg_files.append(rel_primary)
            if apply_changes:
                svg_path.write_text(new_primary, encoding="utf-8")

        if layout == "dual":
            if color_dir is None or not (color_dir / fname).exists():
                parity_errors.append(f"Missing color pair: {fname}")
                continue
            color_path = color_dir / fname
            rel_color = f"{paths_cfg['color_figures_dir']}/{fname}"
            raw_color = color_path.read_text(encoding="utf-8")
            new_color = process_svg_content(
                raw_color, fname, rel_color, rules, counter, [], multispace_violations
            )
            try:
                color_nodes = extract_svg_text_nodes(new_color)
            except ET.ParseError as exc:
                xml_errors.append(f"{rel_color}: {exc}")
                color_nodes = []
            if primary_nodes != color_nodes:
                parity_errors.append(f"{fname}: mono/color text mismatch ({len(primary_nodes)} vs {len(color_nodes)})")
            if new_color != raw_color:
                changed_svg_files.append(rel_color)
                if apply_changes:
                    color_path.write_text(new_color, encoding="utf-8")

    # Sync captions across chapters + configured caption_files (e.g. front-matter.md)
    md_targets: list[tuple[str, Path]] = []
    for extra_rel in vs_cfg.get("caption_files", []):
        p = repo_root / extra_rel
        if p.exists():
            md_targets.append((extra_rel, p))

    ch_dir = repo_root / paths_cfg["chapters_dir"]
    ch_tpl = paths_cfg["chapter_filename_template"]
    ch_count = int(struct_cfg["chapter_count"])
    for num in range(1, ch_count + 1):
        fname = ch_tpl.format(num=num)
        rel = f"{paths_cfg['chapters_dir']}/{fname}"
        md_targets.append((rel, ch_dir / fname))

    changed_md_files: list[str] = []
    caption_diffs_all: list[tuple[str, str, str]] = []
    caption_by_file: dict[str, str] = {}

    for rel, path in md_targets:
        raw_md = path.read_text(encoding="utf-8")
        new_md, diffs, cmap = process_markdown_captions(raw_md, rules, counter)
        caption_by_file.update(cmap)
        if new_md != raw_md:
            changed_md_files.append(rel)
            for old_c, new_c in diffs:
                caption_diffs_all.append((Path(rel).name, old_c, new_c))
            if apply_changes:
                path.write_text(new_md, encoding="utf-8")

    # Optional Figure-Registry sync
    registry_updated_rows = 0
    reg_rel = paths_cfg.get("figure_registry")
    if reg_rel and (repo_root / reg_rel).exists():
        reg_path = repo_root / reg_rel
        reg_raw = reg_path.read_text(encoding="utf-8")
        caption_by_stem = {Path(k).stem: v for k, v in caption_by_file.items()}
        reg_new, registry_updated_rows = sync_figure_registry(reg_raw, caption_by_stem, counter)
        if apply_changes and reg_new != reg_raw:
            reg_path.write_text(reg_new, encoding="utf-8")

    mode_str = "APPLY" if apply_changes else "CHECK (dry-run)"
    print(f"=== R5+ Visual Sync [{mode_str}]: {cfg['title']} ===")
    print(f"SVGs changed:          {len(changed_svg_files)} / {total_svg_slots}")
    print(f"Captions embedded:     {len(caption_by_file)} (expected: {expected_figs})")
    print(f"Markdown files changed:{len(changed_md_files)} ({len(caption_diffs_all)} captions)")
    print(f"Registry rows synced:  {registry_updated_rows}")
    print(f"XML parse errors:      {len(xml_errors)}")
    print(f"Mono/color mismatches: {len(parity_errors)}")
    print(f"Multi-space violations:{len(multispace_violations)}")
    print(f"Width warnings (>+1):  {len(width_warnings)}")

    for heading, items in [
        ("XML ERRORS", xml_errors),
        ("PARITY ERRORS", parity_errors),
        ("MULTI-SPACE VIOLATIONS", multispace_violations),
    ]:
        if items:
            print(f"\n[{heading}]")
            for item in items:
                print("  -", item)

    if caption_diffs_all:
        print("\n[CAPTION CHANGES]")
        for fname, old_c, new_c in caption_diffs_all:
            print(f"  - {fname}: {old_c}  ==>  {new_c}")

    if width_warnings:
        print("\n[WIDTH EXPANSION WARNINGS (inspect in rendered 16K PDF)]")
        for w in width_warnings:
            print(f"  - {w.file_rel} (+{w.delta_cjk:.1f} CJK): '{w.before}' -> '{w.after}'")

    has_errors = bool(xml_errors or parity_errors or multispace_violations)
    report_rel = paths_cfg.get("visual_sync_report")
    if apply_changes and not has_errors and report_rel:
        report_path = repo_root / report_rel
        lines = [
            f"# 《{cfg['title']}》波次四（R5-VIS）视觉术语同步审计报告",
            "",
            f"本报告由 `book/scripts/sync_r5_visual_terminology.py --config {config_path.name} --apply` 自动生成。",
            "",
            "## 1. 执行摘要",
            "",
            f"* **SVG 改动数**：{len(changed_svg_files)} / {total_svg_slots}（模式：`{layout}`）",
            f"* **图注改动数**：{len(caption_diffs_all)} 条（涉及 {len(changed_md_files)} 个 Markdown 文件；共识别 {len(caption_by_file)} 幅唯一插图）",
            f"* **图稿登记表同步行数**：{registry_updated_rows}",
            f"* **XML 合法性校验**：{total_svg_slots} / {total_svg_slots} 通过（0 报错）",
            f"* **多空格保留不变量校验**：0 违例",
            f"* **宽度增幅预警（> +1.05 汉字宽）**：{len(width_warnings)} 处",
            "",
            "## 2. 术语与标签替换统计",
            "",
            "| 替换规则 | 命中次数 |",
            "| :--- | :---: |",
        ]
        for rule, cnt in counter.most_common():
            lines.append(f"| `{rule}` | {cnt} |")

        if caption_diffs_all:
            lines.extend([
                "",
                "## 3. 正文图注改动明细",
                "",
                "| 文件 | 原图注 | R5+ 同步后图注 |",
                "| :--- | :--- | :--- |",
            ])
            for fname, old_c, new_c in caption_diffs_all:
                lines.append(f"| `{fname}` | {old_c} | {new_c} |")

        if width_warnings:
            lines.extend([
                "",
                "## 4. 宽度增幅目视抽检清单（16 开 PDF 重点核对）",
                "",
                "| 图稿 | 宽度增幅（约汉字数） | 原文本 | 替换后文本 |",
                "| :--- | :---: | :--- | :--- |",
            ])
            for w in width_warnings:
                lines.append(f"| `{w.file_rel}` | +{w.delta_cjk:.1f} | `{w.before}` | `{w.after}` |")

        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\nAudit report written: {report_path}")

    return 1 if has_errors else 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Config-driven R5+ visual terminology synchronizer")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true", help="Run built-in unit self-tests")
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
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (repo_root / config_path).resolve()
    return run_sync(repo_root, config_path, apply_changes=args.apply)


if __name__ == "__main__":
    sys.exit(main())
