#!/usr/bin/env python3
"""
Config-driven, reproducible 16K (185x260 mm, 147 mm text width) full-book PDF builder.

Generalized from 《企业 AI 本体架构》 R5 PDF pipeline to support all five books via
book-r5-config.json:
  - Single-set SVGs (--mode single) OR dual-master SVGs (--mode mono / --mode color-selected)
  - Optional front matter with embedded SVGs (e.g., book/front-matter.md or Preface.md)
  - Part dividers with optional part-intro prose (e.g., book/parts/part-01.md)
  - Flexible chapter filename templates (ch{num:02d}.md / Ch{num:02d}.md)
  - Built-in --dry-run structural & asset checker (runs without GTK/WeasyPrint)

Usage:
  python3 book/scripts/build_16k_pdf.py --config book/planning/r5/book-r5-config.json --dry-run
  python3 book/scripts/build_16k_pdf.py --config book/planning/r5/book-r5-config.json --output dist/book.pdf
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path
from typing import Any


def render_inline_math(text: str) -> str:
    """Convert lightweight LaTeX math tokens in manuscript prose into clean HTML/Unicode."""
    code_blocks: list[str] = []

    def save_code(m: re.Match[str]) -> str:
        code_blocks.append(m.group(0))
        return f"@@CODEBLOCK{len(code_blocks) - 1}@@"

    text = re.sub(r"```[\s\S]*?```", save_code, text)
    text = re.sub(r"`[^`\n]+`", save_code, text)

    def clean_tex(expr: str) -> str:
        s = expr.strip()
        s = s.replace(r"\Delta", "Δ")
        s = s.replace(r"\times", "×")
        s = s.replace(r"\cdot", "·")
        s = s.replace(r"\rightarrow", "→")
        s = s.replace(r"\to", "→")
        s = s.replace(r"\le", "≤").replace(r"\leq", "≤")
        s = s.replace(r"\ge", "≥").replace(r"\geq", "≥")
        s = s.replace(r"\neq", "≠").replace(r"\approx", "≈")
        s = s.replace(r"\langle", "⟨").replace(r"\rangle", "⟩")
        s = s.replace(r"\{", "{").replace(r"\}", "}")
        s = s.replace(r"\_", "_")
        s = s.replace(r"\ ", " ")
        s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
        s = re.sub(r"\\frac\{([^}]*)\}\{([^}]*)\}", r"(\1) / (\2)", s)
        s = re.sub(r"\^\{([^}]*)\}", r"<sup>\1</sup>", s)
        s = re.sub(r"_\{([^}]*)\}", r"<sub>\1</sub>", s)
        s = re.sub(r"\^([A-Za-z0-9]+)", r"<sup>\1</sup>", s)
        s = re.sub(r"_([A-Za-z0-9]+)", r"<sub>\1</sub>", s)
        return s

    text = re.sub(
        r"\$\$([\s\S]*?)\$\$",
        lambda m: f'<div class="math-display">{clean_tex(m.group(1))}</div>',
        text,
    )
    text = re.sub(
        r"(?<!\\)\$([^\$\n]+?)\$",
        lambda m: f'<span class="math-inline">{clean_tex(m.group(1))}</span>',
        text,
    )

    for idx, blk in enumerate(code_blocks):
        text = text.replace(f"@@CODEBLOCK{idx}@@", blk)
    return text


def preprocess_markdown(
    md_text: str,
    doc_dir: Path,
    fig_dir: Path,
    color_dir: Path | None,
    color_selected_files: set[str],
    mode: str,
    strip_trailing_patterns: list[re.Pattern[str]],
    normalize_chapter_h1: bool = False,
) -> tuple[str, str, list[str]]:
    """Extract H1 title, resolve SVG paths, wrap figures with captions, and convert inline math."""
    lines = list(md_text.splitlines())

    # Optional normalization for chapters that used `### 第 XX 章 ... {#chXX}`
    if normalize_chapter_h1:
        for i, ln in enumerate(lines):
            m = re.match(r"^#{1,3}\s+(第\s*\d+\s*章.+?)(?:\s*\{#[^}]+\})?\s*$", ln)
            if m:
                lines[i] = f"# {m.group(1).strip()}"
                break

    title = ""
    for ln in lines:
        if ln.startswith("# "):
            title = ln[2:].strip()
            break

    while lines and lines[-1].strip() == "":
        lines.pop()
    if lines and any(rx.match(lines[-1]) for rx in strip_trailing_patterns):
        lines.pop()
        while lines and lines[-1].strip() == "":
            lines.pop()
        if lines and lines[-1].strip() == "---":
            lines.pop()

    body = render_inline_math("\n".join(lines))
    used_figs: list[str] = []

    def repl_img(m: re.Match[str]) -> str:
        alt = m.group(1).strip()
        rel = m.group(2).strip()
        fname = os.path.basename(rel)
        if (
            mode == "color-selected"
            and color_dir is not None
            and fname in color_selected_files
            and (color_dir / fname).exists()
        ):
            img_path = (color_dir / fname).resolve()
        elif (doc_dir / rel).exists():
            img_path = (doc_dir / rel).resolve()
        else:
            img_path = (fig_dir / fname).resolve()

        if not img_path.exists():
            raise FileNotFoundError(f"Missing figure referenced in manuscript: {rel} (tried {img_path})")
        used_figs.append(fname)
        alt_esc = html.escape(alt, quote=True)
        return (
            f'\n<figure class="book-figure" data-fig="{html.escape(fname, quote=True)}">\n'
            f'  <img src="{img_path.as_uri()}" alt="{alt_esc}" />\n'
            f"  <figcaption>{alt_esc}</figcaption>\n"
            f"</figure>\n"
        )

    body = re.sub(r"!\[([^\]]+)\]\(([^)]+\.svg)\)", repl_img, body)
    return title, body, used_figs


def build_css(running_header: str) -> str:
    hdr_esc = running_header.replace('"', '\\"')
    return f"""
@page {{
  size: 185mm 260mm;
  margin: 22mm 19mm 22mm 19mm;
  @top-left {{
    content: "{hdr_esc}";
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 7.8pt;
    color: #555555;
    border-bottom: 0.4pt solid #cccccc;
    padding-bottom: 3pt;
    margin-bottom: 6pt;
  }}
  @top-right {{
    content: string(chaptitle);
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 7.8pt;
    color: #555555;
    border-bottom: 0.4pt solid #cccccc;
    padding-bottom: 3pt;
    margin-bottom: 6pt;
  }}
  @bottom-center {{
    content: counter(page);
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 8.5pt;
    color: #333333;
  }}
}}

@page :first {{
  @top-left {{ content: none; border: none; }}
  @top-right {{ content: none; border: none; }}
  @bottom-center {{ content: none; }}
}}

@page front {{
  @top-left {{ content: none; border: none; }}
  @top-right {{ content: none; border: none; }}
  @bottom-center {{
    content: counter(page, lower-roman);
    font-family: "Noto Sans CJK SC", sans-serif;
    font-size: 8.5pt;
    color: #555555;
  }}
}}

@page partpage {{
  @top-left {{ content: none; border: none; }}
  @top-right {{ content: none; border: none; }}
  @bottom-center {{ content: none; }}
}}

* {{
  box-sizing: border-box;
}}

body {{
  font-family: "Noto Serif CJK SC", "Noto Sans CJK SC", serif;
  font-size: 9.8pt;
  line-height: 1.66;
  color: #1a1a1a;
  margin: 0;
  padding: 0;
}}

.cover-page {{
  page-break-after: always;
  padding-top: 42mm;
  text-align: left;
}}
.cover-kicker {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 10pt;
  letter-spacing: 2pt;
  color: #444444;
  border-left: 3pt solid #1a1a1a;
  padding-left: 8pt;
  margin-bottom: 14mm;
}}
.cover-title {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 26pt;
  font-weight: 700;
  line-height: 1.25;
  color: #111111;
  margin: 0 0 8mm 0;
}}
.cover-subtitle {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 12.5pt;
  font-weight: 400;
  line-height: 1.5;
  color: #333333;
  margin: 0 0 36mm 0;
}}
.cover-meta {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 9pt;
  line-height: 1.8;
  color: #444444;
  border-top: 0.8pt solid #222222;
  padding-top: 6mm;
}}

.toc-section {{
  page: front;
  page-break-after: always;
}}
.toc-title {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 16pt;
  font-weight: 700;
  color: #111111;
  margin: 0 0 6mm 0;
  padding-bottom: 2.5mm;
  border-bottom: 1.2pt solid #111111;
}}
.toc-part {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 10pt;
  font-weight: 700;
  color: #111111;
  margin: 4.5mm 0 1.5mm 0;
}}
.toc-list {{
  list-style: none;
  margin: 0;
  padding: 0;
}}
.toc-item {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 9pt;
  line-height: 1.65;
  margin: 0;
  padding-left: 4mm;
}}
.toc-item.toc-preface {{
  padding-left: 0;
  font-size: 10pt;
  font-weight: 700;
  margin: 0 0 3mm 0;
}}
.toc-item a {{
  text-decoration: none;
  color: #222222;
  display: block;
}}
.toc-item a::after {{
  content: target-counter(attr(href), page);
  float: right;
  color: #444444;
  font-variant-numeric: tabular-nums;
}}

.table-caption {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 8.8pt;
  font-weight: 700;
  color: #1a1a1a;
  margin: 4mm 0 1.5mm 0;
  break-after: avoid;
  page-break-after: avoid;
}}

.part-divider {{
  page: partpage;
  break-before: page;
  page-break-after: always;
  padding-top: 32mm;
}}
.part-num {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 12pt;
  font-weight: 700;
  color: #444444;
  letter-spacing: 2pt;
  margin-bottom: 4mm;
}}
.part-heading {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 20pt;
  font-weight: 700;
  color: #111111;
  border-top: 1.5pt solid #111111;
  padding-top: 5mm;
  margin: 0 0 8mm 0;
}}
.part-intro {{
  font-size: 9.4pt;
  line-height: 1.68;
  color: #2b2b2b;
}}

.chapter {{
  break-before: page;
}}
.chapter h1 {{
  string-set: chaptitle content();
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 17pt;
  font-weight: 700;
  line-height: 1.3;
  color: #111111;
  margin: 0 0 6mm 0;
  padding-bottom: 3mm;
  border-bottom: 1.2pt solid #111111;
  break-after: avoid;
}}
.chapter h2 {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 12.2pt;
  font-weight: 700;
  line-height: 1.35;
  color: #111111;
  margin: 6.5mm 0 2.5mm 0;
  break-after: avoid;
}}
.chapter h3 {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 10.6pt;
  font-weight: 700;
  line-height: 1.4;
  color: #222222;
  margin: 4.5mm 0 2mm 0;
  break-after: avoid;
}}
.chapter h4 {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 9.8pt;
  font-weight: 700;
  color: #222222;
  margin: 3.5mm 0 1.5mm 0;
  break-after: avoid;
}}

p {{
  margin: 0 0 2.6mm 0;
  text-align: justify;
  orphans: 3;
  widows: 3;
}}

ul, ol {{
  margin: 1.5mm 0 3mm 0;
  padding-left: 6mm;
}}
li {{
  margin-bottom: 1.4mm;
  text-align: justify;
}}

blockquote {{
  margin: 3mm 0 3.5mm 0;
  padding: 2.5mm 4mm;
  border-left: 2.2pt solid #555555;
  background: #f7f7f7;
  font-size: 9.3pt;
  color: #222222;
}}
blockquote p:last-child {{
  margin-bottom: 0;
}}

code {{
  font-family: "Noto Sans Mono CJK SC", "DejaVu Sans Mono", monospace;
  font-size: 8.4pt;
  background: #f3f4f6;
  padding: 0.4pt 2.5pt;
  border-radius: 2pt;
  word-break: break-word;
}}

pre {{
  background: #f6f7f8;
  border: 0.6pt solid #d0d4d9;
  border-radius: 2.5pt;
  padding: 3mm 3.5mm;
  margin: 3mm 0 3.5mm 0;
  font-family: "Noto Sans Mono CJK SC", "DejaVu Sans Mono", monospace;
  font-size: 7.9pt;
  line-height: 1.45;
  white-space: pre-wrap;
  word-break: break-word;
  break-inside: avoid;
}}
pre code {{
  background: transparent;
  padding: 0;
  font-size: inherit;
}}

table {{
  width: 100%;
  border-collapse: collapse;
  margin: 3.5mm 0 4.5mm 0;
  font-size: 8.3pt;
  line-height: 1.45;
  table-layout: auto;
}}
thead {{
  display: table-header-group;
}}
tr {{
  break-inside: avoid;
}}
th, td {{
  border-top: 0.5pt solid #bbbbbb;
  border-bottom: 0.5pt solid #bbbbbb;
  padding: 1.8mm 2mm;
  text-align: left;
  vertical-align: top;
  word-break: break-word;
}}
th {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-weight: 700;
  background: #ededed;
  border-top: 1pt solid #222222;
  border-bottom: 0.9pt solid #222222;
}}

figure.book-figure {{
  margin: 4.5mm 0 5mm 0;
  padding: 0;
  text-align: center;
  break-inside: avoid;
  page-break-inside: avoid;
}}
figure.book-figure img {{
  display: block;
  margin: 0 auto;
  width: 100%;
  max-width: 147mm;
  max-height: 196mm;
  height: auto;
  object-fit: contain;
}}
figure.book-figure figcaption {{
  font-family: "Noto Sans CJK SC", sans-serif;
  font-size: 8.4pt;
  line-height: 1.45;
  color: #333333;
  margin-top: 2mm;
  text-align: center;
  padding: 0 3mm;
}}

.math-inline {{
  font-family: "Noto Serif CJK SC", serif;
}}
.math-display {{
  text-align: center;
  margin: 3mm 0;
  font-family: "Noto Serif CJK SC", serif;
  font-size: 9.5pt;
}}

hr {{
  border: none;
  border-top: 0.6pt solid #cccccc;
  margin: 4mm 0;
}}
"""


def build_book(
    repo_root: Path,
    config_path: Path,
    mode_arg: str,
    output_pdf: Path | None,
    dry_run: bool,
) -> int:
    cfg: dict[str, Any] = json.loads(config_path.read_text(encoding="utf-8"))
    paths = cfg["paths"]
    structure = cfg["structure"]
    pdf_cfg = cfg.get("pdf", {})

    mode = pdf_cfg.get("default_mode", "single") if mode_arg == "auto" else mode_arg
    fig_dir = repo_root / paths["figures_dir"]
    color_dir = (repo_root / paths["color_figures_dir"]) if paths.get("color_figures_dir") else None
    color_selected = set(pdf_cfg.get("color_selected_files", []))
    strip_patterns = [re.compile(p) for p in pdf_cfg.get("strip_trailing_header_patterns", [])]
    include_part_intro = bool(pdf_cfg.get("include_part_intro_prose", False))

    all_used_figs: list[str] = []
    prepped_frontmatter: tuple[str, str] | None = None

    # 1. Front matter
    fm_rel = paths.get("frontmatter")
    if fm_rel and (repo_root / fm_rel).exists():
        fm_path = repo_root / fm_rel
        fm_title, fm_prepped, fm_figs = preprocess_markdown(
            fm_path.read_text(encoding="utf-8"),
            fm_path.parent,
            fig_dir,
            color_dir,
            color_selected,
            mode,
            strip_patterns,
        )
        all_used_figs.extend(fm_figs)
        prepped_frontmatter = (fm_title or "前言", fm_prepped)

    # 2. Parts & Chapters
    ch_dir = repo_root / paths["chapters_dir"]
    ch_tpl = paths["chapter_filename_template"]
    chapter_titles: dict[int, str] = {}
    chapter_prepped: dict[int, str] = {}
    part_intros_prepped: dict[str, str] = {}

    for part in structure["parts"]:
        intro_rel = part.get("intro_file")
        if include_part_intro and intro_rel and (repo_root / intro_rel).exists():
            intro_path = repo_root / intro_rel
            raw_intro = intro_path.read_text(encoding="utf-8")
            # Drop top `# 第X篇 ...` heading so part divider doesn't repeat it
            intro_lines = raw_intro.splitlines()
            if intro_lines and intro_lines[0].startswith("# "):
                intro_lines = intro_lines[1:]
            _, intro_body, intro_figs = preprocess_markdown(
                "\n".join(intro_lines).strip(),
                intro_path.parent,
                fig_dir,
                color_dir,
                color_selected,
                mode,
                strip_patterns,
            )
            all_used_figs.extend(intro_figs)
            part_intros_prepped[part["no"]] = intro_body

        for ch_num in part["chapters"]:
            ch_path = ch_dir / ch_tpl.format(num=ch_num)
            if not ch_path.exists():
                raise FileNotFoundError(f"Missing chapter: {ch_path}")
            title, body, figs = preprocess_markdown(
                ch_path.read_text(encoding="utf-8"),
                ch_path.parent,
                fig_dir,
                color_dir,
                color_selected,
                mode,
                strip_patterns,
                normalize_chapter_h1=True,
            )
            chapter_titles[ch_num] = title or f"第 {ch_num} 章"
            chapter_prepped[ch_num] = body
            all_used_figs.extend(figs)

    expected_figs = int(structure.get("expected_figure_count", 0))
    unique_figs = len(set(all_used_figs))

    if dry_run:
        print(f"=== 16K PDF Dry-Run Verification: {cfg['title']} ===")
        print(f"Mode:             {mode}")
        print(f"Front matter:     {'yes' if prepped_frontmatter else 'no'}")
        print(f"Parts:            {len(structure['parts'])}")
        print(f"Chapters found:   {len(chapter_titles)} / {structure['chapter_count']}")
        print(f"Figures resolved: {len(all_used_figs)} (unique: {unique_figs}, expected: {expected_figs})")
        if expected_figs and unique_figs != expected_figs:
            print(f"[WARN] Unique figure count ({unique_figs}) differs from expected ({expected_figs})")
        print("[PASS] Dry-run verification succeeded (all chapters and SVG assets resolved).")
        return 0

    if output_pdf is None:
        raise ValueError("--output is required unless --dry-run is specified")

    import markdown  # noqa: PLC0415
    import weasyprint  # noqa: PLC0415

    md_converter = markdown.Markdown(
        extensions=["tables", "fenced_code", "sane_lists", "smarty"],
        output_format="html5",
    )

    def convert_md(text: str) -> str:
        md_converter.reset()
        out = md_converter.convert(text)
        out = re.sub(
            r"<p><strong>(表\s*\d+-[\dA-Z]+[^<]*)</strong></p>",
            r'<div class="table-caption">\1</div>',
            out,
        )
        return out

    preface_html = ""
    if prepped_frontmatter is not None:
        pref_body = convert_md(prepped_frontmatter[1])
        pref_body = re.sub(r"<h1>", '<h1 id="preface">', pref_body, count=1)
        if 'id="preface"' not in pref_body:
            pref_body = f'<h1 id="preface">{html.escape(prepped_frontmatter[0])}</h1>\n' + pref_body
        preface_html = f'<section class="chapter preface-section">\n{pref_body}\n</section>'

    toc_parts_html: list[str] = []
    if preface_html:
        fm_toc = paths.get("frontmatter_toc_label", "前　言")
        toc_parts_html.append(
            '<ul class="toc-list">\n'
            f'<li class="toc-item toc-preface"><a href="#preface"><span>{html.escape(fm_toc)}</span></a></li>\n'
            "</ul>"
        )

    body_sections: list[str] = []
    if preface_html:
        body_sections.append(preface_html)

    for part in structure["parts"]:
        part_no = part["no"]
        part_title = part["title"]
        items = [
            f'<li class="toc-item"><a href="#ch{c:02d}"><span>{html.escape(chapter_titles[c])}</span></a></li>'
            for c in part["chapters"]
        ]
        toc_parts_html.append(
            f'<div class="toc-part">{html.escape(part_no)}　{html.escape(part_title)}</div>\n'
            f'<ul class="toc-list">\n' + "\n".join(items) + "\n</ul>"
        )

        intro_block = ""
        if part_no in part_intros_prepped and part_intros_prepped[part_no].strip():
            intro_html = convert_md(part_intros_prepped[part_no])
            intro_block = f'<div class="part-intro">\n{intro_html}\n</div>'

        body_sections.append(
            '<section class="part-divider">'
            f'<div class="part-num">{html.escape(part_no)}</div>'
            f'<h1 class="part-heading">{html.escape(part_title)}</h1>'
            f"{intro_block}"
            "</section>"
        )

        for c in part["chapters"]:
            ch_html = convert_md(chapter_prepped[c])
            ch_html = re.sub(r"<h1>", f'<h1 id="ch{c:02d}">', ch_html, count=1)
            body_sections.append(f'<section class="chapter">\n{ch_html}\n</section>')

    mode_labels = {
        "single": f"全书统一母版（{unique_figs} 幅矢量 SVG）",
        "mono": f"黑白印刷出版候选（全书 {unique_figs} 幅黑白 SVG）",
        "color-selected": f"精选彩图阅读候选（彩图优先，共 {unique_figs} 幅 SVG）",
    }
    mode_label = mode_labels.get(mode, mode)
    css = build_css(cfg.get("running_header", cfg["title"]))

    full_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>{html.escape(cfg["title"])}</title>
<style>{css}</style>
</head>
<body>
  <section class="cover-page">
    <div class="cover-kicker">{html.escape(cfg.get("kicker", "R5+ 出版阅读候选 · 正度 16 开（185 × 260 mm）"))}</div>
    <h1 class="cover-title">{html.escape(cfg["title"])}</h1>
    <div class="cover-subtitle">{html.escape(cfg.get("subtitle", ""))}</div>
    <div class="cover-meta">
      <div><strong>版本基线</strong>：{html.escape(cfg.get("edition_label", "R5+ 读者友好化修订"))}</div>
      <div><strong>视觉模式</strong>：{html.escape(mode_label)}</div>
      <div><strong>版心规格</strong>：185 × 260 mm（正度 16 开），内文版宽 147 mm</div>
    </div>
  </section>

  <section class="toc-section">
    <h1 class="toc-title">目　录</h1>
    {"".join(toc_parts_html)}
  </section>

  {"".join(body_sections)}
</body>
</html>
"""

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    doc = weasyprint.HTML(string=full_html, base_url=str(repo_root)).render()
    doc.write_pdf(str(output_pdf))

    print(f"Built PDF: {output_pdf}")
    print(f"Title:     {cfg['title']}")
    print(f"Mode:      {mode}")
    print(f"Pages:     {len(doc.pages)}")
    print(f"Chapters:  {len(chapter_titles)} (+ FrontMatter: {'yes' if preface_html else 'no'})")
    print(f"Figures:   {len(all_used_figs)} (unique: {unique_figs})")
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Config-driven 16K (185x260 mm) book PDF builder")
    parser.add_argument("--config", required=True, help="Path to book-r5-config.json")
    parser.add_argument("--mode", choices=["auto", "single", "mono", "color-selected"], default="auto")
    parser.add_argument("--output", help="Output PDF file path")
    parser.add_argument("--dry-run", action="store_true", help="Verify chapters and SVG assets without rendering PDF")
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parents[2]),
        help="Repository root directory",
    )
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    config_path = (repo_root / args.config).resolve() if not Path(args.config).is_absolute() else Path(args.config)
    output_pdf = None
    if args.output:
        output_pdf = (repo_root / args.output).resolve() if not Path(args.output).is_absolute() else Path(args.output)
    return build_book(repo_root, config_path, args.mode, output_pdf, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
