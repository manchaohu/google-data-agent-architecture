#!/usr/bin/env python3
"""Phase-0: move inline Mermaid sources to book/figures/src/<fig>.mmd and drop private Drive link lines.

For each Mermaid fence, the figure id is taken from the nearest preceding `figures/fig_XX_YY.svg` image
reference. The fence is removed from the prose; the image reference and caption stay. Lines starting with
`> **视觉资产` (Google Drive PNG/SVG/Mermaid links) are removed. The front-matter figure index is left for
the phase-6 regeneration script.
"""

from __future__ import annotations

import re
from pathlib import Path

BOOK = Path(__file__).resolve().parents[2]
SRC = BOOK / "figures" / "src"
FILES = [BOOK / "front-matter.md", *sorted((BOOK / "chapters").glob("*.md"))]
MERMAID_START = re.compile(r"\s*(%%\{init|flowchart|sequenceDiagram|graph |stateDiagram)")
IMG = re.compile(r"figures/(fig_\d\d_\d\d)\.svg")


def main() -> None:
    SRC.mkdir(parents=True, exist_ok=True)
    written = {}
    for f in FILES:
        lines = f.read_text(encoding="utf-8").split("\n")
        out, last_fig, i, drive_removed = [], None, 0, 0
        while i < len(lines):
            line = lines[i]
            m = IMG.search(line)
            if m and line.lstrip().startswith("!["):
                last_fig = m.group(1)
            if line.lstrip().startswith("> **视觉资产"):
                drive_removed += 1
                if out and out[-1] == "" and i + 1 < len(lines) and lines[i + 1] == "":
                    i += 1  # collapse the blank line left behind
                i += 1
                continue
            if line.startswith("```"):
                j = i + 1
                while not lines[j].startswith("```"):
                    j += 1
                body = lines[i + 1 : j]
                first = next((b for b in body if b.strip()), "")
                if MERMAID_START.match(first):
                    if last_fig is None or last_fig in written:
                        raise SystemExit(f"{f.name} L{i+1}: cannot map Mermaid block (last_fig={last_fig})")
                    (SRC / f"{last_fig}.mmd").write_text("\n".join(body).rstrip() + "\n", encoding="utf-8")
                    written[last_fig] = f"{f.relative_to(BOOK)}:L{i+1}"
                    i = j + 1
                    if out and out[-1] == "" and i < len(lines) and lines[i] == "":
                        i += 1
                    continue
                out += lines[i : j + 1]
                i = j + 1
                continue
            out.append(line)
            i += 1
        f.write_text("\n".join(out), encoding="utf-8")
        print(f"{f.relative_to(BOOK)}: drive_lines_removed={drive_removed}")
    svgs = sorted(p.stem for p in (BOOK / "figures").glob("fig_*.svg"))
    print(f"mermaid sources written: {len(written)} / svg files: {len(svgs)}")
    print("svg without source:", sorted(set(svgs) - set(written)))


if __name__ == "__main__":
    main()
