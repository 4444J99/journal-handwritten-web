#!/usr/bin/env python3
"""Which characters the handwriting font lacks, and a blank font sheet for them (#9).

The author's font sheet (record 2026-10-26, exchange 05) asked for X, the digits and
! ? & ( ) to be filled in. This tool decides nothing and draws nothing. It reads the
font's character map and the transcription lines, and reports:

  requested  each character of that list, and whether the font maps it
  corpus     every character in the transcription lines that the font does not map: its
             code point, how often it occurs, and on which pages (by page id). Quotation
             blocks, which the site withholds, are left out, and so is the transcription's
             own markup ([[?]], [[? x]], [[struck: x]], [[ins: x]]); the text inside a mark is
             counted

    python3 tools/font_coverage.py report [--font F] [--data J] [--json FILE]
    python3 tools/font_coverage.py sheet  [--font F] [--data J] [--out FILE]

`sheet` writes one self-contained, printable HTML file (default
release/review/font-sheet.html, git-ignored): one row per character, requested
characters first, then the corpus characters the font lacks, each with its code point,
whether the font maps it, and three empty boxes to write it in. It is never written
under a published folder and nothing links to it.

No poem text is read into the report or the sheet: only single characters, counts and
page ids. Needs fontTools (and brotli for WOFF2): run with the project venv.
Exit codes: 0 written, 3 inputs unreadable, 64 usage.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FONT = ROOT / "site" / "fonts" / "handwriting.woff2"
DEFAULT_DATA = ROOT / "site" / "data" / "j.json"
DEFAULT_OUT = ROOT / "release" / "review" / "font-sheet.html"
PUBLISHED = ("site", "studio", "studio-cf", "playground", "release/posts")
REQUESTED = "X0123456789!?&()"  # the author's font-sheet list, in his order
QUOTATION = 4  # block type the site withholds (copied passages)
# Transcription markup, not handwriting (docs/uncertain-readings.md): [[?]], [[? reading]],
# [[struck: text]], [[ins: text]] and the short forms [[struck: ?]] / [[ins: ?]]. The marks are
# removed and the text they enclose is kept.
MARKUP = re.compile(r"\[\[\?\]\]|\[\[[a-z]+: \?\]\]|\[\[[a-z]+: |\[\[\? |\]\]")
TOOL_VERSION = "font-coverage/1"


class Refused(Exception):
    pass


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


def build_report(font: dict, data: dict) -> dict:
    cmap = font["cmap"]
    used = corpus_chars(data)
    requested = [{"char": ch, "codepoint": codepoint(ch), "name": char_name(ch),
                  "in_font": ord(ch) in cmap, "corpus_count": used.get(ch, {}).get("count", 0)}
                 for ch in REQUESTED]
    missing = [{"char": ch, "codepoint": codepoint(ch), "name": char_name(ch),
                "count": rec["count"], "pages": rec["pages"]}
               for ch, rec in sorted(used.items(), key=lambda kv: ord(kv[0]))
               if ord(ch) not in cmap]
    return {"tool": TOOL_VERSION,
            "font": {k: v for k, v in font.items() if k != "cmap"},
            "corpus": {"pages": len(data.get("pages") or []), "distinct_chars": len(used),
                       "chars_in_font": sum(1 for ch in used if ord(ch) in cmap)},
            "requested": requested, "missing": missing}


def sheet_rows(rep: dict) -> list[dict]:
    rows = [{"char": r["char"], "codepoint": r["codepoint"], "name": r["name"],
             "status": "in font" if r["in_font"] else "missing from font", "source": "requested"}
            for r in rep["requested"]]
    seen = {r["char"] for r in rows}
    for m in rep["missing"]:
        if m["char"] in seen:
            continue
        rows.append({"char": m["char"], "codepoint": m["codepoint"], "name": m["name"],
                     "status": f"missing from font · {m['count']}× on {len(m['pages'])} page(s)",
                     "source": "corpus"})
    return rows


CSS = """
body{font:14px/1.4 system-ui,sans-serif;margin:16px;color:#000;background:#fff}
h1{font-size:18px;margin:0 0 4px}
p{margin:4px 0 12px;color:#333}
table{border-collapse:collapse;width:100%}
th,td{border:1px solid #888;padding:4px;text-align:left;vertical-align:top}
td.ch{font:32px/1 serif;width:56px;text-align:center}
td.box{height:72px;width:22%;background:
 linear-gradient(#bbb,#bbb) 0 30%/100% 1px no-repeat,
 linear-gradient(#444,#444) 0 70%/100% 1px no-repeat}
code{font-size:12px}
tr{break-inside:avoid}
@media print{body{margin:8mm}}
"""


def render_sheet(rep: dict) -> str:
    esc = html.escape
    rows = []
    for r in sheet_rows(rep):
        rows.append(f'<tr><td class="ch">{esc(r["char"])}</td>'
                    f'<td><code>{esc(r["codepoint"])}</code><br>{esc(r["name"].lower())}'
                    f'<br><small>{esc(r["status"])}</small></td>'
                    + '<td class="box"></td>' * 3 + '</tr>')
    f = rep["font"]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Font sheet</title><style>{CSS}</style></head>
<body>
<h1>Font sheet</h1>
<p>Private. Write each character three times; the dark line is the baseline. Font: <code>{esc(Path(f["path"]).name)}</code>,
sha256 <code>{esc(f["sha256"][:16])}</code>, {f["mapped"]} mapped characters.</p>
<table><thead><tr><th>char</th><th>code point</th><th>1</th><th>2</th><th>3</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table>
</body></html>
"""


def check_out(out: Path, root: Path) -> Path:
    out = Path(out).resolve()
    for d in PUBLISHED:
        base = (root / d).resolve()
        if out == base or base in out.parents:
            raise Refused(f"the sheet is private: not written under {d}/")
    return out


def load(font_path: Path, data_path: Path) -> dict:
    data = json.loads(Path(data_path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("pages"), list):
        raise ValueError(f"{data_path}: no 'pages' list")
    return build_report(font_facts(font_path), data)


def print_report(rep: dict) -> None:
    f, c = rep["font"], rep["corpus"]
    print(f"font {Path(f['path']).name}: {f['glyphs']} glyphs, {f['mapped']} mapped characters, sha256 {f['sha256'][:16]}")
    print(f"corpus: {c['pages']} pages, {c['distinct_chars']} distinct characters, {c['chars_in_font']} in the font")
    print("requested (font sheet):")
    for r in rep["requested"]:
        print(f"  {r['char']}  {r['codepoint']}  {'in font' if r['in_font'] else 'MISSING'}  used {r['corpus_count']}×")
    print(f"corpus characters the font lacks: {len(rep['missing'])}")
    for m in rep["missing"]:
        pages = ", ".join(m["pages"][:8]) + (" …" if len(m["pages"]) > 8 else "")
        print(f"  {m['char']}  {m['codepoint']}  {m['count']}×  {len(m['pages'])} page(s): {pages}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("report", "sheet"):
        p = sub.add_parser(name)
        p.add_argument("--font", type=Path, default=DEFAULT_FONT)
        p.add_argument("--data", type=Path, default=DEFAULT_DATA)
        if name == "report":
            p.add_argument("--json", type=Path, help="also write the report as JSON here")
        else:
            p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        if a.cmd == "sheet":
            out = check_out(a.out, ROOT)
        rep = load(a.font, a.data)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"unreadable: {e}", file=sys.stderr)
        return 3
    if a.cmd == "report":
        print_report(rep)
        if a.json:
            a.json.parent.mkdir(parents=True, exist_ok=True)
            a.json.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_sheet(rep), encoding="utf-8")
    print(f"wrote {out} ({len(sheet_rows(rep))} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
