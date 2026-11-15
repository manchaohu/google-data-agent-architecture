"""Shared helpers for the R1.2 revision tooling (packet building and revision checks)."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

BOOK_DIR = Path(__file__).resolve().parents[2]
CHAPTERS_DIR = BOOK_DIR / "chapters"
REVISION_DIR = BOOK_DIR / "revision" / "r1.2"

PLACEHOLDER_FMT = "<<<KEEP_BLOCK_{:03d}>>>"
PLACEHOLDER_RE = re.compile(r"<<<KEEP_BLOCK_(\d{3})>>>")

# Process artifacts that must be gone after T1.
ARTIFACT_PATTERNS: Dict[str, str] = {
    "revision_line": r"定点修订\s*v\d",
    "ddia_rewrite_label": r"DDIA 工程文风",
    "batch_label": r"对应批次|R1-P0\d-B0\d",
    "review_ruling_id": r"R1-0\d",
    "asset_status": r"本次新增|原稿精绘|任务说明中概称|零丢失",
}

EVIDENCE_TAGS = ["G1", "G2", "X1", "D1", "U"]
_TAG_RE = {t: re.compile(rf"(?<![A-Za-z0-9]){t}(?![A-Za-z0-9])") for t in EVIDENCE_TAGS}


def chapter_path(ch: str) -> Path:
    return CHAPTERS_DIR / f"{ch}.md"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def protect_blocks(text: str) -> Tuple[str, List[str]]:
    """Replace fenced code blocks, image lines and figure-asset link lines with placeholders."""
    lines = text.split("\n")
    out: List[str] = []
    blocks: List[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].lstrip().startswith("```"):
                j += 1
            blocks.append("\n".join(lines[i : j + 1]))
            out.append(PLACEHOLDER_FMT.format(len(blocks) - 1))
            i = j + 1
            continue
        stripped = line.strip()
        if stripped.startswith("![") or stripped.startswith("> **视觉资产"):
            blocks.append(line)
            out.append(PLACEHOLDER_FMT.format(len(blocks) - 1))
            i += 1
            continue
        out.append(line)
        i += 1
    return "\n".join(out), blocks


def restore_blocks(text: str, blocks: List[str]) -> str:
    return PLACEHOLDER_RE.sub(lambda m: blocks[int(m.group(1))], text)


_RULING = r"(?:R1-0\d[、，,]?\s*)+"


def clean_heading(line: str) -> str:
    """Deterministically drop review-ruling references from a heading line."""
    h = re.sub(rf"落实(?:第一篇)?\s*{_RULING}[：:]\s*", "", line)
    h = re.sub(rf"（落实(?:第一篇)?\s*{_RULING}）", "", h)
    h = re.sub(rf"落实(?:第一篇)?\s*{_RULING}", "", h)
    h = re.sub(r"（\s*）", "", h)
    return h.rstrip()


def clean_headings(text: str) -> str:
    return "\n".join(clean_heading(l) if l.startswith("#") else l for l in text.split("\n"))


def strip_artifact_spans(text: str) -> str:
    """Remove artifact tokens so their digits are not required to survive revision."""
    out = []
    for line in text.split("\n"):
        if re.search(ARTIFACT_PATTERNS["revision_line"], line) or re.search(
            ARTIFACT_PATTERNS["ddia_rewrite_label"], line
        ):
            continue
        line = re.sub(r"R1-P0\d-B0\d|R1-0\d", "", line)
        out.append(line)
    return "\n".join(out)


def body_without_tables(text: str) -> str:
    keep = []
    for line in text.split("\n"):
        s = line.strip()
        if not s or s.startswith(("|", "#", "<<<KEEP", "*图", "**表", "**图")):
            continue
        keep.append(s)
    return "\n".join(keep)


def sentences(text: str) -> List[str]:
    body = body_without_tables(text)
    parts = re.split(r"[。！？；]\s*|\n", body)
    return [p.strip() for p in parts if len(p.strip()) > 5]


def readability(text: str) -> Dict[str, float]:
    s = sentences(text)
    if not s:
        return {"sentences": 0, "avg_len": 0, "over_120": 0, "over_150": 0}
    return {
        "sentences": len(s),
        "avg_len": round(sum(len(x) for x in s) / len(s), 1),
        "over_120": sum(1 for x in s if len(x) > 120),
        "over_150": sum(1 for x in s if len(x) > 150),
    }


def longest_sentences(text: str, n: int = 8) -> List[Tuple[int, str]]:
    s = sentences(text)
    return sorted(((len(x), x) for x in s), reverse=True)[:n]


def headings(text: str) -> List[str]:
    return [l.rstrip() for l in text.split("\n") if l.startswith("#")]


def numbers(text: str) -> Counter:
    t = PLACEHOLDER_RE.sub("", text)
    return Counter(re.findall(r"\d+(?:[.,]\d+)*", t))


def evidence_counts(text: str) -> Dict[str, int]:
    t = PLACEHOLDER_RE.sub("", text)
    return {k: len(r.findall(t)) for k, r in _TAG_RE.items()}


def citation_ids(text: str) -> set:
    return set(re.findall(r"［(\d{1,2})］", text))


def table_figure_ids(text: str) -> set:
    return set(re.findall(r"[表图] \d+-\d+[A-Z]?", text))


def backtick_terms(text: str) -> set:
    return set(re.findall(r"`([^`\n]+)`", PLACEHOLDER_RE.sub("", text)))


def table_shape(text: str) -> Counter:
    return Counter(l.count("|") for l in text.split("\n") if l.strip().startswith("|"))


def references_section(text: str) -> str:
    m = re.search(r"\n(参考资料|#+\s*参考资料|\*\*参考资料\*\*)\s*\n", text)
    return text[m.start() :].strip() if m else ""


def artifact_hits(text: str) -> Dict[str, List[str]]:
    hits: Dict[str, List[str]] = {}
    for name, pat in ARTIFACT_PATTERNS.items():
        found = []
        for no, line in enumerate(text.split("\n"), 1):
            m = re.search(pat, line)
            if m:
                n = len(re.findall(pat, line))
                a = max(0, m.start() - 20)
                more = f"（本段共 {n} 处）" if n > 1 else ""
                found.append(f"段落 {no}{more}: …{line[a:m.end() + 25]}…")
        if found:
            hits[name] = found
    return hits


def adjacent_duplicates(text: str) -> List[Tuple[int, str]]:
    raw = text.split("\n")
    norm = [(i + 1, re.sub(r"^\s*(\d+\.|[-*])\s*", "", l).strip()) for i, l in enumerate(raw)]
    norm = [(i, l) for i, l in norm if l]
    return [(i, a[:40]) for (i, a), (_, b) in zip(norm, norm[1:]) if len(a) > 40 and a == b]
