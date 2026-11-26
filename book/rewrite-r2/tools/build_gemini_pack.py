#!/usr/bin/env python3
"""Build the R2 Gemini task pack: book/rewrite-r2/dist/google-data-agent-r2-pack.zip.

The pack is assembled from files tracked in this repository, so it can be
rebuilt at any time:  python book/rewrite-r2/tools/build_gemini_pack.py
"""

from __future__ import annotations

import hashlib
import subprocess
import zipfile
from datetime import date
from pathlib import Path

R2 = Path(__file__).resolve().parents[1]          # book/rewrite-r2
BOOK = R2.parent                                   # book
REPO = BOOK.parent
ROOT = "google-data-agent-r2-pack"
OUT = R2 / "dist" / f"{ROOT}.zip"

# (source path, path inside the pack)
FILES = [
    (R2 / "gemini" / "README.md", "README.md"),
    (R2 / "gemini" / "TASK.md", "TASK.md"),
    (R2 / "gemini" / "STYLE.md", "STYLE.md"),
    (R2 / "gemini" / "CHECKLIST.md", "CHECKLIST.md"),
    (R2 / "baseline.md", "BASELINE.md"),
    (R2 / "README.md", "ANALYSIS.md"),
    (R2 / "ledger" / "key_facts.md", "facts/key_facts.md"),
    (R2 / "ledger" / "dak_fact_sheet.md", "facts/dak_fact_sheet.md"),
    (R2 / "ledger" / "claims.tsv", "facts/claims.tsv"),
    (R2 / "ledger" / "references.tsv", "facts/references.tsv"),
    (R2 / "ledger" / "sources.tsv", "facts/sources.tsv"),
    (R2 / "gemini" / "reference" / "ch09_kiro_draft.md", "reference/ch09_kiro_draft.md"),
    (R2 / "log.md", "reference/log_phase0.md"),
    (R2 / "style-guide.md", "reference/style-guide-v1-superseded.md"),
    (R2 / "tools" / "check_r2.py", "tools/check_r2.py"),
    (BOOK / "README.md", "book/README.md"),
    (BOOK / "front-matter.md", "book/front-matter.md"),
]
GLOBS = [
    (BOOK / "parts", "*.md", "book/parts"),
    (BOOK / "chapters", "ch*.md", "book/chapters"),
    (BOOK / "figures", "*.svg", "book/figures"),
    (BOOK / "figures" / "src", "*.mmd", "book/figures/src"),
]


ROUND2 = [
    (R2 / "gemini" / "ROUND2_PROMPT.md", "PROMPT.md"),
    (R2 / "review" / "gemini-round1.md", "REVIEW.md"),
    (R2 / "tools" / "check_r2.py", "tools/check_r2.py"),
    (R2 / "gemini" / "STYLE.md", "STYLE.md"),
    (R2 / "gemini" / "CHECKLIST.md", "CHECKLIST.md"),
    (R2 / "baseline.md", "BASELINE.md"),
    (R2 / "README.md", "ANALYSIS.md"),
    (R2 / "ledger" / "key_facts.md", "facts/key_facts.md"),
    (R2 / "ledger" / "dak_fact_sheet.md", "facts/dak_fact_sheet.md"),
    (R2 / "ledger" / "sources.tsv", "facts/sources.tsv"),
]


def build_round2() -> None:
    root, out = "google-data-agent-r2-round2", R2 / "dist" / "google-data-agent-r2-round2.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in ROUND2:
            z.writestr(f"{root}/{arc}", src.read_bytes())
    print(f"{out.relative_to(REPO)}: {len(ROUND2)} files, {out.stat().st_size:,} bytes")


def main() -> None:
    entries = list(FILES)
    for d, pat, dest in GLOBS:
        entries += [(p, f"{dest}/{p.name}") for p in sorted(d.glob(pat))]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO,
                            capture_output=True, text=True).stdout.strip()
    manifest = [f"R2 Gemini task pack, built {date.today()} from commit {commit} (branch rewrite/book-r2)", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            data = src.read_bytes()
            z.writestr(f"{ROOT}/{arc}", data)
            manifest.append(f"{hashlib.sha256(data).hexdigest()[:12]}  {len(data):>8}  {arc}")
        z.writestr(f"{ROOT}/MANIFEST.txt", "\n".join(manifest) + "\n")
    print(f"{OUT.relative_to(REPO)}: {len(entries)} files, {OUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    import sys
    build_round2() if "--round2" in sys.argv else main()
