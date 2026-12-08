#!/usr/bin/env python3
"""Cross-check the intake tables in docs/intake/*.md against the registries (journal-handwritten-web #719).

An intake page is provisional: it proposes page identifiers (`vf-0124` onward), names the notebook C
page and piece each photograph reworks or shows, and classifies camera-roll items as witnesses.
Nothing there is registered. This check keeps those tables in step with the registries, offline,
without registering anything:

    python3 tools/intake_check.py [--json] [--root DIR]

It reads docs/intake/*.md and checks:
  - proposed `vf-NNNN` identifiers (the "proposed" column) are well formed, appear once, do not
    collide with a page identifier in site/data/ids.json, and run in order without a gap from the
    next free number across the files taken in name order. A file with a line `Status: **registered**`
    is exempt from the collision and sequence rules (its identifiers are then in the registry);
  - every notebook C page named in a "reworks" or "shows" cell (`diaryN`, with an optional "(guess)")
    is a page in source/canonical.json; "none found" and an empty cell are accepted;
  - every piece named in a "piece" cell (`pNNN`, with an optional "(possible)") is a piece in
    source/canonical.json; "new" and an empty cell are accepted;
  - terminology: a lane letter written as "lane `X`" is one of the lane letters in docs/sigla.md;
    a witness `kind` or `relation` written as "`kind` `x`" is one docs/witnesses.md defines;
  - no raw image or video file sits in docs/intake/, no Markdown link or image there points at one,
    and no line of the poem (twelve characters or more, from source/canonical.json) is in the text.

Exit 0 clean, 1 problems, 64 usage. `--json` prints {"files", "proposed", "problems"}; the exit code
is the same. Nothing here reads or writes anything outside the repository, or registers anything.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INTAKE = Path("docs/intake")
MEDIA = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".tif", ".tiff", ".bmp",
         ".mov", ".mp4", ".m4v", ".avi", ".webm")
PAGE_ID = re.compile(r"^vf-(\d{4,})$")
DIARY = re.compile(r"`?(diary\d+[a-z]?)`?")
PIECE = re.compile(r"\bp\d{3,}\b")
LANE = re.compile(r"\blanes?\s+`([A-Za-z])`")
KIND = re.compile(r"`kind`\s+`([a-z]+)`")
RELATION = re.compile(r"`relation`\s+`([a-z]+)`")
LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)")
REFDEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?([^\s>]+)")
REGISTERED = re.compile(r"^Status:\s*\*{0,2}registered", re.I | re.M)
MIN_POEM_LINE = 12


def norm(s: str) -> str:
    return " ".join(s.lower().split())


def tables(text: str):
    """Yield (header cells, [(line number, cells)]) for each pipe table in `text`."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            head = [c.strip().lower() for c in lines[i].strip().strip("|").split("|")]
            rows, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith("|"):
                rows.append((j + 1, [c.strip() for c in lines[j].strip().strip("|").split("|")]))
                j += 1
            yield head, rows
            i = j
        else:
            i += 1


def load_registry(root: Path) -> dict:
    canon = json.loads((root / "source" / "canonical.json").read_text())
    ids = json.loads((root / "site" / "data" / "ids.json").read_text())
    pages = {i for i, r in ids["ids"].items() if r.get("kind") == "page"}
    sigla = (root / "docs" / "sigla.md").read_text()
    lanes = set()
    for head, rows in tables(sigla):
        if head and head[0] == "letter":
            lanes = {m.group(1) for _, cells in rows for m in [re.fullmatch(r"`([A-Za-z])`", cells[0])] if m}
            break
    wit = (root / "docs" / "witnesses.md").read_text()

    def words(field):
        m = re.search(r"^\|\s*`%s`\s*\|(.*)\|\s*$" % re.escape(field), wit, re.M)
        return set(re.findall(r"`([a-z]+)`", m.group(1).split("|")[0])) if m else set()
    return {"vf": pages, "diary": {p["id"] for p in canon["pages"]}, "pieces": {p["id"] for p in canon["pieces"]},
            "lanes": lanes, "kinds": words("kind"), "relations": words("link.relation"),
            "poem": sorted({norm(ln["originalText"]) for ln in canon["lines"]
                            if isinstance(ln.get("originalText"), str)
                            and len(norm(ln["originalText"])) >= MIN_POEM_LINE})}


def check(root: Path = ROOT) -> dict:
    root = Path(root)
    reg = load_registry(root)
    folder = root / INTAKE
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    problems: list[str] = []
    proposed: list[str] = []

    def bad(path: Path, line: int | None, msg: str):
        problems.append(f"{path.relative_to(root)}{':%d' % line if line else ''}: {msg}")

    if folder.is_dir():
        for p in sorted(folder.rglob("*")):
            if p.is_file() and p.suffix.lower() in MEDIA:
                bad(p, None, "raw image or video file in docs/intake/")
    nxt = max((int(PAGE_ID.match(i).group(1)) for i in reg["vf"] if PAGE_ID.match(i)), default=0) + 1
    seen: set[str] = set()
    for f in files:
        text = f.read_text()
        registered = bool(REGISTERED.search(text))
        for head, rows in tables(text):
            col = {name: n for n, name in enumerate(head)}
            if "proposed" in col:
                for ln, cells in rows:
                    cell = cells[col["proposed"]] if col["proposed"] < len(cells) else ""
                    m = PAGE_ID.match(cell)
                    if not m:
                        bad(f, ln, f"proposed identifier {cell!r} is not vf-NNNN")
                        continue
                    proposed.append(cell)
                    if cell in seen:
                        bad(f, ln, f"{cell} is proposed twice")
                    seen.add(cell)
                    if registered:
                        continue
                    if cell in reg["vf"]:
                        bad(f, ln, f"{cell} is already registered in site/data/ids.json")
                    elif int(m.group(1)) != nxt:
                        bad(f, ln, f"{cell} breaks the sequence: expected vf-{nxt:04d}")
                        nxt = int(m.group(1))
                    nxt += 1
            for name in ("reworks", "shows"):
                if name in col:
                    for ln, cells in rows:
                        cell = cells[col[name]] if col[name] < len(cells) else ""
                        for d in DIARY.findall(cell):
                            if d not in reg["diary"]:
                                bad(f, ln, f"page {d} is not in source/canonical.json")
            if "piece" in col:
                for ln, cells in rows:
                    cell = cells[col["piece"]] if col["piece"] < len(cells) else ""
                    for pid in PIECE.findall(cell):
                        if pid not in reg["pieces"]:
                            bad(f, ln, f"piece {pid} is not in source/canonical.json")
        low = norm(text)
        for n, line in enumerate(text.splitlines(), 1):
            for m in LANE.finditer(line):
                if m.group(1) not in reg["lanes"]:
                    bad(f, n, f"lane `{m.group(1)}` is not a lane letter in docs/sigla.md")
            for m in KIND.finditer(line):
                if m.group(1) not in reg["kinds"]:
                    bad(f, n, f"witness kind `{m.group(1)}` is not defined in docs/witnesses.md")
            for m in RELATION.finditer(line):
                if m.group(1) not in reg["relations"]:
                    bad(f, n, f"witness relation `{m.group(1)}` is not defined in docs/witnesses.md")
            for m in [*LINK.finditer(line), *REFDEF.finditer(line)]:
                if m.group(1).split("#")[0].split("?")[0].lower().endswith(MEDIA):
                    bad(f, n, f"link to a raw image or video: {m.group(1)}")
        if any(p in low for p in reg["poem"]):
            bad(f, None, "the text holds a line of the poem")
    return {"files": [str(f.relative_to(root)) for f in files], "proposed": proposed, "problems": problems}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--json", action="store_true", help="print the summary as JSON")
    ap.add_argument("--root", type=Path, default=ROOT)
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    r = check(a.root)
    if a.json:
        print(json.dumps(r, indent=1, sort_keys=True))
    else:
        for p in r["problems"]:
            print(f"INTAKE {p}")
        print(f"intake: {len(r['files'])} file(s), {len(r['proposed'])} proposed identifier(s), {len(r['problems'])} problem(s)")
    return 1 if r["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
