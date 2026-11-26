#!/usr/bin/env python3
"""Build the R2 fact ledger from the R1.1 manuscript (run once, on the phase-0 baseline text).

Outputs (book/rewrite-r2/ledger/):
  claims.tsv      every sentence carrying a G1 / G2 / X1 / U tag (D1-only sentences are design, not facts)
                  columns: claim_id, chapter, line, section, tags, cites, text, r2_status, r2_location
  references.tsv  every numbered reference entry, per chapter
                  columns: ref_key, chapter, n, title, note
r2_status / r2_location are filled during the rewrite: KEPT, MOVED, MERGED(<claim_id>), DROPPED_DUP, CORRECTED.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

BOOK = Path(__file__).resolve().parents[2]
OUT = BOOK / "rewrite-r2" / "ledger"
TAG_RE = re.compile(r"［([^］]*)］")
FACT_TAGS = ("G1", "G2", "X1", "U")


def tags_of(s: str) -> tuple[list[str], list[str]]:
    tags, cites = [], []
    for grp in TAG_RE.findall(s):
        for part in re.split(r"[,，/、\s]+", grp):
            p = part.strip()
            if p.isdigit():
                cites.append(p)
            elif p:
                tags.append(p)
    return tags, cites


def sentences(line: str):
    buf = ""
    for ch in line:
        buf += ch
        if ch in "。；":
            yield buf
            buf = ""
    if buf.strip():
        yield buf


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    claims, refs = [], []
    for f in sorted((BOOK / "chapters").glob("ch*.md")):
        ch = f.stem
        section, in_code, in_refs, n = "", False, False, 0
        for no, line in enumerate(f.read_text(encoding="utf-8").split("\n"), 1):
            if line.startswith("```"):
                in_code = not in_code
                continue
            if in_code:
                continue
            if line.startswith("#"):
                section = line.lstrip("# ").split(" ")[0]
            if line.strip() == "参考资料":
                in_refs = True
                continue
            if in_refs:
                m = re.match(r"\s*(\d+)\.\s+(.*)", line)
                if m:
                    text = m.group(2).strip()
                    title, _, note = text.partition("（")
                    refs.append({"ref_key": f"{ch}-{m.group(1)}", "chapter": ch, "n": m.group(1),
                                 "title": title.strip(), "note": ("（" + note).strip() if note else ""})
                continue
            for s in sentences(line):
                tags, cites = tags_of(s)
                if any(t.startswith(FACT_TAGS) for t in tags):
                    n += 1
                    txt = re.sub(r"\s+", " ", s.strip().lstrip("-*0123456789. "))
                    claims.append({"claim_id": f"{ch}-{n:03d}", "chapter": ch, "line": no, "section": section,
                                   "tags": "/".join(dict.fromkeys(tags)), "cites": ",".join(dict.fromkeys(cites)),
                                   "text": txt, "r2_status": "", "r2_location": ""})
    with open(OUT / "claims.tsv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(claims[0]), delimiter="\t")
        w.writeheader()
        w.writerows(claims)
    with open(OUT / "references.tsv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(refs[0]), delimiter="\t")
        w.writeheader()
        w.writerows(refs)
    by_ch = {}
    for c in claims:
        by_ch[c["chapter"]] = by_ch.get(c["chapter"], 0) + 1
    print("claims:", len(claims), by_ch)
    print("references:", len(refs))


if __name__ == "__main__":
    main()
