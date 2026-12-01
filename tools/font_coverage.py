#!/usr/bin/env python3
"""Which written characters the handwriting font lacks, against the fill-in sheet (#9).

The author's plan item (record 2026-10-26, exchange 05): fill in the font sheet with X, the
digits and ! ? & ( ). The sheet itself is `claude/fillin_sheet.pdf`, read back into a test font
by `tools/fillin_font.py` (docs/font-fillin.md). This tool decides nothing and draws nothing.
It reads the font's character map, the transcription lines and the sheet's layout, and reports:

  requested  each character of the author's list: whether the font maps it, whether the
             fill-in sheet has cells for it, and how often it is written in the corpus
  corpus     every character in the transcription lines that the font does not map: its
             code point, how often it occurs, on which pages (by page id), and whether the
             fill-in sheet has cells for it. Quotation blocks, which the site withholds, are
             left out, and so is the transcription's own markup ([[?]], [[? x]],
             [[struck: x]], [[ins: x]]); the text inside a mark is counted

    python3 tools/font_coverage.py [--font F] [--data J] [--sheet PDF] [--json FILE]

No poem text is read into the report: only single characters, counts and page ids.
Needs fontTools (and brotli for WOFF2): run with the project venv.
Exit codes: 0 written, 3 inputs unreadable, 64 usage.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import fillin_font  # noqa: E402

DEFAULT_FONT = ROOT / "site" / "fonts" / "handwriting.woff2"
DEFAULT_DATA = ROOT / "site" / "data" / "j.json"
DEFAULT_SHEET = fillin_font.DEFAULT_SHEET
REQUESTED = "X0123456789!?&()"  # the author's font-sheet list, in his order
QUOTATION = 4  # block type the site withholds (copied passages)
# Transcription markup, not handwriting (docs/uncertain-readings.md): [[?]], [[? reading]],
# [[struck: text]], [[ins: text]] and the short forms [[struck: ?]] / [[ins: ?]]. The marks are
# removed and the text they enclose is kept.
MARKUP = re.compile(r"\[\[\?\]\]|\[\[[a-z]+: \?\]\]|\[\[[a-z]+: |\[\[\? |\]\]")
TOOL_VERSION = "font-coverage/1"


def codepoint(ch: str) -> str:
    return f"U+{ord(ch):04X}"


def char_name(ch: str) -> str:
    return unicodedata.name(ch, "")


def font_facts(path: Path) -> dict:
    from fontTools.ttLib import TTFont

    data = Path(path).read_bytes()
    try:
        font = TTFont(io.BytesIO(data))
        cmap = font.getBestCmap() or {}
        glyphs = len(font.getGlyphOrder())
    except Exception as e:  # fontTools raises many types for a damaged file
        raise ValueError(f"{path}: not a readable font ({e.__class__.__name__})") from e
    return {"path": str(path), "sha256": hashlib.sha256(data).hexdigest(),
            "glyphs": glyphs, "mapped": len(cmap), "cmap": set(cmap)}


def sheet_chars(path: Path) -> dict:
    try:
        layout = fillin_font.read_layout(Path(path))
    except Exception as e:  # a missing or foreign PDF
        raise ValueError(f"{path}: not a readable fill-in sheet ({e.__class__.__name__})") from e
    return {"path": str(path), "sha256": layout["sheet_sha256"], "chars": list(layout["characters"])}


def strip_markup(line: str) -> str:
    return MARKUP.sub("", line)


def corpus_chars(data: dict) -> dict[str, dict]:
    """{char: {"count": n, "pages": [ids in data order]}} over non-quotation lines."""
    out: dict[str, dict] = {}
    for page in data.get("pages") or []:
        pid = str(page.get("id", ""))
        for block in page.get("B") or []:
            if block.get("t") == QUOTATION:
                continue
            for line in block.get("L") or []:
                if not isinstance(line, str):
                    continue
                for ch in strip_markup(line):
                    if ch.isspace():
                        continue
                    rec = out.setdefault(ch, {"count": 0, "pages": []})
                    rec["count"] += 1
                    if pid not in rec["pages"]:
                        rec["pages"].append(pid)
    return out


def build_report(font: dict, data: dict, sheet: dict) -> dict:
    cmap, on_sheet = font["cmap"], set(sheet["chars"])
    used = corpus_chars(data)
    requested = [{"char": ch, "codepoint": codepoint(ch), "name": char_name(ch),
                  "in_font": ord(ch) in cmap, "on_sheet": ch in on_sheet,
                  "corpus_count": used.get(ch, {}).get("count", 0)}
                 for ch in REQUESTED]
    missing = [{"char": ch, "codepoint": codepoint(ch), "name": char_name(ch),
                "count": rec["count"], "pages": rec["pages"], "on_sheet": ch in on_sheet}
               for ch, rec in sorted(used.items(), key=lambda kv: ord(kv[0]))
               if ord(ch) not in cmap]
    return {"tool": TOOL_VERSION,
            "font": {k: v for k, v in font.items() if k != "cmap"},
            "sheet": {"path": sheet["path"], "sha256": sheet["sha256"], "chars": len(sheet["chars"])},
            "corpus": {"pages": len(data.get("pages") or []), "distinct_chars": len(used),
                       "chars_in_font": sum(1 for ch in used if ord(ch) in cmap)},
            "requested": requested, "missing": missing}


def load(font_path: Path, data_path: Path, sheet_path: Path = DEFAULT_SHEET) -> dict:
    data = json.loads(Path(data_path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        raise ValueError(f"{data_path}: no 'pages' list")
    return build_report(font_facts(font_path), data, sheet_chars(sheet_path))


def print_report(rep: dict) -> None:
    f, s, c = rep["font"], rep["sheet"], rep["corpus"]
    yes = lambda b: "yes" if b else "NO"  # noqa: E731
    print(f"font {Path(f['path']).name}: {f['glyphs']} glyphs, {f['mapped']} mapped characters, sha256 {f['sha256'][:16]}")
    print(f"fill-in sheet {Path(s['path']).name}: {s['chars']} characters, sha256 {s['sha256'][:16]}")
    print(f"corpus: {c['pages']} pages, {c['distinct_chars']} distinct characters, {c['chars_in_font']} in the font")
    print("requested (font sheet):")
    for r in rep["requested"]:
        print(f"  {r['char']}  {r['codepoint']}  in font {yes(r['in_font'])}  on sheet {yes(r['on_sheet'])}  used {r['corpus_count']}×")
    print(f"corpus characters the font lacks: {len(rep['missing'])}")
    for m in rep["missing"]:
        pages = ", ".join(m["pages"][:8]) + (" …" if len(m["pages"]) > 8 else "")
        print(f"  {m['char']}  {m['codepoint']}  on sheet {yes(m['on_sheet'])}  {m['count']}×  {len(m['pages'])} page(s): {pages}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--font", type=Path, default=DEFAULT_FONT)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--sheet", type=Path, default=DEFAULT_SHEET)
    ap.add_argument("--json", type=Path, help="also write the report as JSON here")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        rep = load(a.font, a.data, a.sheet)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"unreadable: {e}", file=sys.stderr)
        return 3
    print_report(rep)
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
