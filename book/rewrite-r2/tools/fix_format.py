#!/usr/bin/env python3
"""Phase-0 mechanical cleanup of export artifacts in the R1.1 manuscript.

Usage: python3 book/rewrite-r2/tools/fix_format.py [--dry-run]

Outside fenced code blocks:
  * unescape Markdown escapes that the exporter added (\\_ \\+ \\= \\- \\[ \\] \\> \\. \\: \\! \\& \\) and
    \\< before a space/digit/=), keeping \\| inside table rows;
  * keep \\* \\~ and currency \\$ escaped (unescaping them could create emphasis, strikethrough or math);
  * wrap tokens that would otherwise render wrongly in backticks: ${...} Dataform macros,
    map<...> types and identifiers that start with an underscore;
  * turn the two pseudo-LaTeX spans (\\$3^3 \\= 27\\$ style) into plain text.
Inside fenced blocks:
  * JSON blocks that the exporter split into one token per line are re-joined and pretty-printed.
Prints a per-file summary; writes files unless --dry-run.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BOOK = Path(__file__).resolve().parents[2]
FILES = [BOOK / "front-matter.md", *sorted((BOOK / "parts").glob("*.md")), *sorted((BOOK / "chapters").glob("*.md"))]

GENERIC = re.compile(r"\\([_+=\-\[\]>.:!&)])")
LT = re.compile(r"\\<(?=[\s\d=])")
MACRO = re.compile(r"\\\$\{([^}]*)\}")
UNDERSCORE_ID = re.compile(r"(?<![\w`])\\_([A-Za-z0-9\\_]+)")
MAP_TYPE = re.compile(r"map\\<([^>\\]*)\\>")
MATH = {
    r"\$3^3 \= 27\$": "3^3 = 27",
    r"\$4^3 \= 64\$": "4^3 = 64",
    r"\$X\$": "X",
    r"\$f\$": "f",
    r"\$Y\$": "Y",
}


def fix_prose(line: str) -> str:
    for k, v in MATH.items():
        line = line.replace(k, v)
    line = MACRO.sub(lambda m: "`${" + m.group(1).replace("\\", "") + "}`", line)
    line = MAP_TYPE.sub(lambda m: "`map<" + m.group(1) + ">`", line)
    line = UNDERSCORE_ID.sub(lambda m: "`_" + m.group(1).replace("\\_", "_") + "`", line)
    line = GENERIC.sub(r"\1", line)
    line = LT.sub("<", line)
    if not line.lstrip().startswith("|"):
        line = line.replace("\\|", "|")
    return line


def fix_json_block(body: list[str]) -> list[str] | None:
    joined = "".join(s.strip() for s in body)
    try:
        obj = json.loads(joined)
    except json.JSONDecodeError:
        return None
    return json.dumps(obj, ensure_ascii=False, indent=2).split("\n")


def process(text: str, stats: dict) -> str:
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            body = lines[i + 1 : j]
            lang = line[3:].strip()
            first = next((b for b in body if b.strip()), "")
            if lang == "json" or (lang == "" and first.strip() == "{"):
                fixed = fix_json_block(body)
                if fixed is not None and fixed != body:
                    stats["json_blocks_rebuilt"] += 1
                    out += ["```json", *fixed]
                    out.append(lines[j] if j < len(lines) else "```")
                    i = j + 1
                    continue
            out += lines[i : j + 1]
            i = j + 1
            continue
        new = fix_prose(line)
        if new != line:
            stats["lines_changed"] += 1
        out.append(new)
        i += 1
    return "\n".join(out)


def main() -> None:
    dry = "--dry-run" in sys.argv
    for f in FILES:
        src = f.read_text(encoding="utf-8")
        stats = {"lines_changed": 0, "json_blocks_rebuilt": 0}
        dst = process(src, stats)
        remaining = len(re.findall(r"\\[^A-Za-z0-9\s]", "\n".join(l for l in dst.split("\n"))))
        print(f"{f.relative_to(BOOK)}: lines={stats['lines_changed']} json_rebuilt={stats['json_blocks_rebuilt']} escapes_left={remaining}")
        if not dry and dst != src:
            f.write_text(dst, encoding="utf-8")


if __name__ == "__main__":
    main()
