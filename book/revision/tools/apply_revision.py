#!/usr/bin/env python3
"""Check a Gemini-revised chapter against the original, then write it back.

Usage:
  python3 book/revision/tools/apply_revision.py ch09 path/to/gemini_output.md [--write] [--force]

Steps:
  1. Strip anything before the first '# 第' line, continuation markers and segment markers.
  2. Split off the '<!-- REVISION NOTES -->' section.
  3. Verify placeholders, restore protected blocks.
  4. Compare against the original chapter (hard checks fail; soft checks warn).
  5. Write a report to revision/r1.2/reports/T1_<ch>.md.
  6. With --write, overwrite book/chapters/<ch>.md when all hard checks pass (or with --force).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from booklib import (
    PLACEHOLDER_RE,
    REVISION_DIR,
    artifact_hits,
    backtick_terms,
    chapter_path,
    citation_ids,
    clean_headings,
    evidence_counts,
    headings,
    numbers,
    protect_blocks,
    readability,
    references_section,
    restore_blocks,
    sha256_text,
    strip_artifact_spans,
    table_figure_ids,
    table_shape,
)

NOTES_MARK = "<!-- REVISION NOTES -->"


def clean_output(raw: str) -> str:
    start = raw.find("# 第")
    if start > 0:
        raw = raw[start:]
    raw = re.sub(r"^\s*<!--\s*(CONTINUE FROM|SEGMENT)[^>]*-->\s*$", "", raw, flags=re.M)
    raw = re.sub(r"^```(?:markdown|md)?\s*\n(# 第)", r"\1", raw)
    return raw.strip() + "\n"


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    ch, out_path = argv[1], Path(argv[2])
    write, force = "--write" in argv, "--force" in argv

    meta = json.loads((REVISION_DIR / "packets" / "blocks" / f"{ch}.json").read_text(encoding="utf-8"))
    original = chapter_path(ch).read_text(encoding="utf-8")
    if sha256_text(original) != meta["source_sha256"]:
        sys.exit(f"ERROR: book/chapters/{ch}.md changed after the packet was built; rebuild the packet first.")

    raw = clean_output(out_path.read_text(encoding="utf-8"))
    body, _, notes = raw.partition(NOTES_MARK)
    body = body.rstrip() + "\n"

    hard, soft = [], []

    found = [int(x) for x in PLACEHOLDER_RE.findall(body)]
    expected = list(range(len(meta["blocks"])))
    if found != expected:
        missing = sorted(set(expected) - set(found))
        extra = sorted(set(found) - set(expected))
        hard.append(f"占位符不一致：缺失 {missing}，多出 {extra}，顺序正确={sorted(found) == found}")
    revised = restore_blocks(body, meta["blocks"])

    base = strip_artifact_spans(clean_headings(original))

    h0, h1 = headings(base), headings(revised)
    if h0 != h1:
        lost = [h for h in h0 if h not in h1]
        added = [h for h in h1 if h not in h0]
        hard.append(f"标题被改动：缺失 {lost[:5]}，新增 {added[:5]}")

    lost_nums = sorted(set(numbers(base)) - set(numbers(revised)))
    if lost_nums:
        hard.append(f"有数字在修订稿中消失：{lost_nums[:30]}")

    lost_cites = sorted(citation_ids(base) - citation_ids(revised), key=int)
    if lost_cites:
        hard.append(f"引用编号消失：{lost_cites}")

    lost_ids = sorted(table_figure_ids(base) - table_figure_ids(revised))
    if lost_ids:
        hard.append(f"表号或图号消失：{lost_ids}")

    if table_shape(base) != table_shape(revised):
        hard.append("表格行列结构发生变化")

    if references_section(clean_headings(original)) != references_section(revised):
        hard.append("章末参考资料被改动")

    lost_terms = sorted(backtick_terms(base) - backtick_terms(revised))
    if lost_terms:
        soft.append(f"反引号标识符消失（请人工确认）：{lost_terms[:20]}")

    e0, e1 = evidence_counts(base), evidence_counts(revised)
    for tag in e0:
        if e0[tag] and e1[tag] < e0[tag] * 0.9:
            soft.append(f"证据标签 {tag} 由 {e0[tag]} 降到 {e1[tag]}（超过 10%，请抽查）")

    left = artifact_hits(revised)
    if left:
        soft.append("仍有制作痕迹：" + "；".join(f"{k} {len(v)} 处" for k, v in left.items()))

    r0, r1 = readability(protect_blocks(clean_headings(original))[0]), readability(body)
    if r1["avg_len"] > 65:
        soft.append(f"平均句长 {r1['avg_len']} 仍高于 65 字目标")
    if r1["over_120"] > 5:
        soft.append(f"仍有 {r1['over_120']} 句超过 120 字（目标 ≤ 5）")
    if not notes.strip():
        soft.append("缺少 REVISION NOTES")

    status = "PASS" if not hard else "FAIL"
    report = [
        f"# T1 校验报告：{ch} — {status}",
        "",
        f"| 指标 | 修订前 | 修订后 |",
        f"| :--- | ---: | ---: |",
        f"| 字符数 | {len(original)} | {len(revised)} |",
        f"| 句子数 | {r0['sentences']} | {r1['sentences']} |",
        f"| 平均句长 | {r0['avg_len']} | {r1['avg_len']} |",
        f"| 超过 120 字 | {r0['over_120']} | {r1['over_120']} |",
        f"| 超过 150 字 | {r0['over_150']} | {r1['over_150']} |",
        "| 证据标签 | " + " ".join(f"{k}:{v}" for k, v in e0.items()) + " | " + " ".join(f"{k}:{v}" for k, v in e1.items()) + " |",
        "",
        "## 硬性检查（必须全部通过）",
        "",
        *([f"- ❌ {x}" for x in hard] or ["- ✅ 全部通过"]),
        "",
        "## 提示（需人工判断）",
        "",
        *([f"- ⚠️ {x}" for x in soft] or ["- 无"]),
        "",
        "## Gemini 修订说明",
        "",
        notes.strip() or "（无）",
        "",
    ]
    reports = REVISION_DIR / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    rp = reports / f"T1_{ch}.md"
    rp.write_text("\n".join(report), encoding="utf-8")
    print("\n".join(report[:22]))
    print(f"\nreport: {rp}")

    if write and (not hard or force):
        chapter_path(ch).write_text(revised, encoding="utf-8")
        print(f"written: book/chapters/{ch}.md")
    elif write:
        print("NOT written: hard checks failed (use --force to override)")
    return 0 if not hard else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
