#!/usr/bin/env python3
"""Build self-contained task packets for Gemini (one file per chapter per task).

Usage:
  python3 book/revision/tools/build_packets.py t1 [ch01 ch09 ...]   # default: all chapters
  python3 book/revision/tools/build_packets.py t4

Each T1 packet = T0 rules + T1 prompt + per-chapter diagnostics + protected chapter text.
Code fences, images and figure-asset link lines are replaced by <<<KEEP_BLOCK_nnn>>> placeholders;
the originals are stored in packets/blocks/<ch>.json and restored by apply_revision.py.
"""

from __future__ import annotations

import json
import sys

from booklib import (
    BOOK_DIR,
    REVISION_DIR,
    adjacent_duplicates,
    artifact_hits,
    chapter_path,
    clean_headings,
    longest_sentences,
    protect_blocks,
    readability,
    sha256_text,
)

PACKETS = REVISION_DIR / "packets"
BLOCKS = PACKETS / "blocks"
ALL_CHAPTERS = [f"ch{n:02d}" for n in range(1, 16)]


def _read(p):
    return p.read_text(encoding="utf-8")


def diagnostics(ch: str, text: str) -> str:
    r = readability(text)
    lines = [
        f"## 本章诊断（{ch}，由脚本自动生成）",
        "",
        f"- 正文句子数：{r['sentences']}；平均句长：{r['avg_len']} 字；超过 120 字：{r['over_120']} 句；超过 150 字：{r['over_150']} 句",
        "- 目标：平均句长 ≤ 65 字；表格以外超过 120 字的句子 ≤ 5 句",
        "",
        "最长的 8 句（只列开头，供定位）：",
        "",
    ]
    for n, s in longest_sentences(text):
        lines.append(f"- {n} 字：{s[:45]}…")
    dups = adjacent_duplicates(text)
    lines += ["", "重复段落（删除重复的一份）：", ""]
    lines += [f"- 第 {i} 行附近：{s}…" for i, s in dups] or ["- 无"]
    hits = artifact_hits(text)
    lines += ["", "制作痕迹（全部按 T1 规则处理）：", ""]
    if hits:
        for name, found in hits.items():
            lines.append(f"- {name}：{len(found)} 处")
            lines += [f"  - {f}" for f in found[:12]]
            if len(found) > 12:
                lines.append(f"  - ……另有 {len(found) - 12} 处")
    else:
        lines.append("- 无")
    return "\n".join(lines)


def build_t1(chapters):
    common = _read(REVISION_DIR / "T0_common_rules.md")
    task = _read(REVISION_DIR / "T1_readability_cleanup.md")
    BLOCKS.mkdir(parents=True, exist_ok=True)
    for ch in chapters:
        src = _read(chapter_path(ch))
        protected, blocks = protect_blocks(clean_headings(src))
        src_for_diag = protected
        (BLOCKS / f"{ch}.json").write_text(
            json.dumps({"chapter": ch, "source_sha256": sha256_text(src), "blocks": blocks}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        packet = "\n\n".join(
            [
                f"# 任务包 T1-{ch}：可读性修订与制作痕迹清理",
                f"> 源文件：book/chapters/{ch}.md｜源文件 SHA-256：{sha256_text(src)[:16]}｜占位符数量：{len(blocks)}",
                "请完整阅读以下三部分：通用约束、任务说明、本章诊断。然后修订文末的章节正文。",
                common,
                task,
                diagnostics(ch, src_for_diag),
                "---\n\n# ======== 以下为待修订章节正文 ========",
                protected,
            ]
        )
        out = PACKETS / f"T1_{ch}.md"
        out.write_text(packet, encoding="utf-8")
        print(f"{out.relative_to(BOOK_DIR.parent)}  {len(packet):>6} chars  blocks={len(blocks)}")


def build_t4():
    task = _read(REVISION_DIR / "T4_positioning_round1.md")
    facts = _read(REVISION_DIR / "dak_fact_sheet.md")
    front = _read(BOOK_DIR / "front-matter.md")
    cut = front.find("## 0.5")
    front = front[:cut] if cut > 0 else front
    parts = [
        "# 任务包 T4-R1：定位修订方案（第 1 轮）",
        task,
        "---\n\n# ======== 附件 1：DAK 事实底稿 ========",
        facts,
        "---\n\n# ======== 附件 2：书前页 0.1–0.4 ========",
        protect_blocks(front)[0],
    ]
    for ch in ("ch02", "ch11"):
        parts += [f"---\n\n# ======== 附件：{ch}.md ========", protect_blocks(_read(chapter_path(ch)))[0]]
    packet = "\n\n".join(parts)
    out = PACKETS / "T4_positioning_round1.md"
    out.write_text(packet, encoding="utf-8")
    print(f"{out.relative_to(BOOK_DIR.parent)}  {len(packet):>6} chars")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("t1", "t4"):
        sys.exit(__doc__)
    PACKETS.mkdir(parents=True, exist_ok=True)
    if sys.argv[1] == "t1":
        build_t1(sys.argv[2:] or ALL_CHAPTERS)
    else:
        build_t4()
