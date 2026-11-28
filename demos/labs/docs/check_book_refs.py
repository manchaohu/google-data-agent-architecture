#!/usr/bin/env python3
"""Validate lab doc references (tables, figures, book sections) against the current book.

Run from the repo root:  python3 demos/labs/docs/check_book_refs.py
Exits non-zero if any lab doc references a table/figure/section absent from book/chapters/.
STATUS.md is skipped: it holds dated point-in-time signoff logs that reference the
book numbering as it was when each work item ran. See docs/book_crosswalk.md.
"""
from __future__ import annotations

import glob
import re
import sys

BOOK = "book/chapters"
LAB = "demos/labs"


def load_book_inventory() -> tuple[set[str], set[str], set[str]]:
    tables, figures, sections = set(), set(), set()
    for f in sorted(glob.glob(f"{BOOK}/ch*.md")):
        txt = open(f, encoding="utf-8").read()
        tables.update(re.findall(r"表\s*(\d{1,2}-\d{1,2})", txt))
        figures.update(re.findall(r"图\s*(\d{1,2}-\d{1,2})", txt))
        for line in txt.splitlines():
            hm = re.match(r"^#{2,4}\s*(\d{1,2}(?:\.\d){1,2})\s+", line)
            if hm:
                sections.add(hm.group(1))
    return tables, figures, sections


def main() -> int:
    tables, figures, sections = load_book_inventory()
    files = glob.glob(f"{LAB}/labs/**/README.md", recursive=True) + glob.glob(f"{LAB}/cases/*.md")
    broken = {}
    for f in files:
        txt = open(f, encoding="utf-8").read()
        bad_t = {m for m in re.findall(r"表\s*(\d{1,2}-\d{1,2})", txt) if m not in tables}
        bad_f = {m for m in re.findall(r"图\s*(\d{1,2}-\d{1,2})", txt) if m not in figures}
        bad_s = {m for m in re.findall(r"第\s*(\d{1,2}(?:\.\d){1,2})\s*节", txt) if m not in sections}
        if bad_t or bad_f or bad_s:
            broken[f] = (bad_t, bad_f, bad_s)
    if not broken:
        print("OK: all lab doc references resolve against the current book.")
        return 0
    print("BROKEN references (see demos/labs/docs/book_crosswalk.md):")
    for f, (bt, bf, bs) in sorted(broken.items()):
        parts = []
        if bt:
            parts.append("表 " + ",".join(sorted(bt)))
        if bf:
            parts.append("图 " + ",".join(sorted(bf)))
        if bs:
            parts.append("节 " + ",".join(sorted(bs)))
        print(f"  {f}: " + " | ".join(parts))
    return 1


if __name__ == "__main__":
    sys.exit(main())
