#!/usr/bin/env python3
"""Copyright deposit copies for one group registration of unpublished works (GRUW batch; #15).

    python3 release/copyright/make_deposit.py p001 p002 ...        # up to 10 piece ids
    python3 release/copyright/make_deposit.py p001 --out DIR       # default: release/copyright/out/<ids>/
    python3 release/copyright/make_deposit.py p007 --allow-unverified   # scan-only copy for a piece not yet verified

This is the command the Studio's Copyright tab prints for a draft batch. It prepares files; it files
nothing, opens no network connection and records nothing in the Studio. Whether to file a GRUW batch at
all is the author's decision (left open, docs/decisions.md); the rules summarised in docs/plan.md
("Copyright prep") are informational, not legal advice.

One PDF per piece, `<piece id>.pdf` (Letter):

  * the piece's text as the author verified it: every line of its top version must carry an author
    review that still matches the line ('confirmed', or 'corrected' with his text) and hold no
    unresolved mark. This is exactly the typeset Edition's rule (tools/build_edition.py), so a piece
    that has an Edition page can be deposited and one that has not is refused, with the reason.
    One manuscript line is one line, one block is one stanza; struck words are printed struck through
    and inserted words underlined, as the Edition shows them. Nothing is added to the text: no title,
    no heading, no page numbers.
  * then the scan of every notebook page the version is on (site/img/p/<page>.jpg, embedded byte for
    byte as JPEG), one per PDF page.

With --allow-unverified a piece that fails the text rule gets a scan-only PDF instead of being
refused; the manifest records `"text": false` and the reason. Machine transcription is never deposited.

Beside the PDFs: manifest.json (per piece: version, pages, line and stanza counts, scan and PDF
SHA-256, whether a page of it has been posted as a facsimile and on what date) and README.txt (what
each file is and the batch rules to check before filing). Output is deterministic (no clock), contains
poem text and is therefore written only outside the repository or under the git-ignored
release/copyright/out/. Nothing is printed but ids, counts and reasons.

The text font is DejaVu Sans Mono (tools/fonts, free licence, embedded whole).

Exit codes: 0 written, 2 a piece was refused (nothing written), 64 usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

FONT = ROOT / "tools" / "fonts" / "DejaVuSansMono.ttf"
OUT_BASE = ROOT / "release" / "copyright" / "out"
MAX_WORKS = 10
EXIT_OK, EXIT_REFUSED, EXIT_USAGE = 0, 2, 64
PAGE_W, PAGE_H = 612.0, 792.0          # US Letter, points
MARGIN = 72.0
FONT_SIZE = 11.0
LEADING = 15.0
SCAN_MARGIN = 36.0
TOOL_VERSION = "make-deposit/1"
PIECE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class Refused(Exception):
    pass


class Usage(Exception):
    pass


# ------------------------------------------------------------------ the text

def styled_line(text: str) -> list[tuple[str, str]]:
    """[(char, style)] with style '' plain, 's' struck, 'i' inserted, from the transcript markup."""
    import build_edition as be
    out: list[tuple[str, str]] = []

    def walk(nodes, style):
        for n in nodes:
            if n["t"] == "x":
                out.extend((c, style) for c in n["s"])
            elif n["t"] == "st":
                walk(n["c"], "s")
            elif n["t"] == "in":
                walk(n["c"], "i" if style != "s" else "s")
            else:  # edition_of has already refused illegible marks, guesses and quotation placeholders
                raise Refused("an unresolved mark reached the deposit text")

    walk(be.parse(text), "")
    return out


def wrap(chars: list[tuple[str, str]], width: int) -> list[list[tuple[str, str]]]:
    """Break a styled line into rows of at most `width` characters, at a space where possible;
    continuation rows are indented by two spaces."""
    rows, rest, first = [], list(chars), True
    while True:
        limit = width if first else width - 2
        if len(rest) <= limit:
            rows.append(rest if first else [(" ", "")] * 2 + rest)
            return rows
        cut = max((i for i in range(1, limit + 1) if rest[i - 1][0] == " "), default=limit)
        row, rest = rest[:cut], rest[cut:]
        while row and row[-1][0] == " " and len(row) > 1:
            row = row[:-1]
        rows.append(row if first else [(" ", "")] * 2 + row)
        first = False


# ------------------------------------------------------------------ PDF writing

class Font:
    def __init__(self, path: Path):
        from fontTools.ttLib import TTFont
        self.data = path.read_bytes()
        tt = TTFont(str(path))
        upm = tt["head"].unitsPerEm
        self.cmap = tt.getBestCmap()
        self.gid = {name: tt.getGlyphID(name) for name in set(self.cmap.values())}
        widths = {tt["hmtx"][n][0] for n in self.cmap.values() if tt["hmtx"][n][0]}
        if len(widths) != 1:
            raise Refused("the deposit font is not monospaced")
        self.advance = widths.pop() * 1000.0 / upm
        h = tt["head"]
        self.bbox = [round(v * 1000 / upm) for v in (h.xMin, h.yMin, h.xMax, h.yMax)]
        self.ascent = round(tt["hhea"].ascent * 1000 / upm)
        self.descent = round(tt["hhea"].descent * 1000 / upm)
        self.cap = round(getattr(tt["OS/2"], "sCapHeight", 0) * 1000 / upm) or self.ascent
        self.name = re.sub(r"[^A-Za-z0-9-]", "", tt["name"].getDebugName(6) or "DejaVuSansMono")
        self.used: dict[int, str] = {}

    def encode(self, s: str, where: str) -> str:
        out = []
        for ch in s:
            name = self.cmap.get(ord(ch))
            if name is None:
                raise Refused(f"{where}: a character (U+{ord(ch):04X}) the deposit font cannot set")
            g = self.gid[name]
            self.used[g] = ch
            out.append(f"{g:04X}")
        return "<" + "".join(out) + ">"


def _stream(dict_body: str, data: bytes, compress=True) -> bytes:
    if compress:
        data = zlib.compress(data, 9)
        dict_body += " /Filter /FlateDecode"
    return f"<< {dict_body} /Length {len(data)} >>\nstream\n".encode("latin-1") + data + b"\nendstream"


def _to_unicode(used: dict[int, str]) -> bytes:
    items = sorted(used.items())
    body = ["/CIDInit /ProcSet findresource begin", "12 dict begin", "begincmap",
            "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
            "/CMapName /Adobe-Identity-UCS def", "/CMapType 2 def",
            "1 begincodespacerange", "<0000> <FFFF>", "endcodespacerange"]
    for i in range(0, len(items), 100):
        chunk = items[i:i + 100]
        body.append(f"{len(chunk)} beginbfchar")
        for g, ch in chunk:
            u = ch.encode("utf-16-be").hex().upper()
            body.append(f"<{g:04X}> <{u}>")
        body.append("endbfchar")
    body += ["endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end"]
    return "\n".join(body).encode("ascii")


def jpeg_info(data: bytes) -> tuple[int, int, int]:
    """(width, height, components) from a JPEG's SOF marker."""
    if data[:2] != b"\xff\xd8":
        raise Refused("a page scan is not a JPEG")
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
            i += 1 if marker == 0xFF else 2
            continue
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return w, h, data[i + 9]
        i += 2 + length
    raise Refused("a page scan has no JPEG frame header")


def build_pdf(title: str, rows: list[list[tuple[str, str]] | None], scans: list[bytes], font: Font) -> bytes:
    """A deterministic PDF: the text rows (None = blank line between stanzas), then one page per scan."""
    per_page = int((PAGE_H - 2 * MARGIN) // LEADING) + 1
    char_w = font.advance * FONT_SIZE / 1000.0
    pages_content: list[tuple[bytes, list[int]]] = []  # (content stream, image indices)
    # text pages
    while rows and rows[0] is None:
        rows = rows[1:]
    chunk: list = []
    chunks: list[list] = []
    for r in rows:
        if r is None and not chunk:
            continue  # never start a page with a stanza gap
        chunk.append(r)
        if len(chunk) == per_page:
            chunks.append(chunk)
            chunk = []
    if chunk:
        chunks.append(chunk)
    for ci, chunk in enumerate(chunks):
        ops = []
        y = PAGE_H - MARGIN - FONT_SIZE
        for r in chunk:
            if r:
                s = "".join(c for c, _ in r)
                ops.append(f"BT /F1 {FONT_SIZE:g} Tf {MARGIN:g} {y:.2f} Td {font.encode(s, title)} Tj ET")
                # struck and inserted runs: a rule through or under the characters
                i = 0
                while i < len(r):
                    st = r[i][1]
                    j = i
                    while j < len(r) and r[j][1] == st:
                        j += 1
                    if st:
                        x0, x1 = MARGIN + i * char_w, MARGIN + j * char_w
                        ly = y + FONT_SIZE * 0.3 if st == "s" else y - FONT_SIZE * 0.15
                        ops.append(f"0.6 w {x0:.2f} {ly:.2f} m {x1:.2f} {ly:.2f} l S")
                    i = j
            y -= LEADING
        pages_content.append(("\n".join(ops).encode("latin-1"), []))
    # scan pages
    infos = [jpeg_info(s) for s in scans]
    for k, (w, h, comps) in enumerate(infos):
        if comps not in (1, 3):
            raise Refused(f"{title}: a page scan has {comps} colour components (CMYK is not embedded)")
        bw, bh = PAGE_W - 2 * SCAN_MARGIN, PAGE_H - 2 * SCAN_MARGIN
        s = min(bw / w, bh / h)
        dw, dh = w * s, h * s
        x, y = (PAGE_W - dw) / 2, (PAGE_H - dh) / 2
        pages_content.append((f"q {dw:.3f} 0 0 {dh:.3f} {x:.3f} {y:.3f} cm /Im{k} Do Q".encode("latin-1"), [k]))

    objs: dict[int, bytes] = {}
    n_pages = len(pages_content)
    # fixed numbering: 1 catalog, 2 pages, 3 info, 4 type0, 5 cidfont, 6 descriptor, 7 fontfile, 8 tounicode,
    # then images, then (page, content) pairs
    img_base = 9
    page_base = img_base + len(scans)
    kids = " ".join(f"{page_base + 2 * i} 0 R" for i in range(n_pages))
    objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>".encode("latin-1")
    safe_title = re.sub(r"[^A-Za-z0-9 ._-]", "", title)
    objs[3] = f"<< /Title ({safe_title}) /Producer ({TOOL_VERSION}) >>".encode("latin-1")
    objs[4] = (f"<< /Type /Font /Subtype /Type0 /BaseFont /{font.name} /Encoding /Identity-H "
               f"/DescendantFonts [5 0 R] /ToUnicode 8 0 R >>").encode("latin-1")
    objs[5] = (f"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /{font.name} "
               f"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> "
               f"/FontDescriptor 6 0 R /DW {round(font.advance)} /CIDToGIDMap /Identity >>").encode("latin-1")
    objs[6] = (f"<< /Type /FontDescriptor /FontName /{font.name} /Flags 33 /FontBBox [{' '.join(map(str, font.bbox))}] "
               f"/ItalicAngle 0 /Ascent {font.ascent} /Descent {font.descent} /CapHeight {font.cap} /StemV 80 "
               f"/FontFile2 7 0 R >>").encode("latin-1")
    objs[7] = _stream(f"/Length1 {len(font.data)}", font.data)
    for k, (data, (w, h, comps)) in enumerate(zip(scans, infos)):
        cs = "/DeviceGray" if comps == 1 else "/DeviceRGB"
        objs[img_base + k] = _stream(f"/Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace {cs} "
                                     f"/BitsPerComponent 8 /Filter /DCTDecode", data, compress=False)
    for i, (content, imgs) in enumerate(pages_content):
        res = "/Font << /F1 4 0 R >>"
        if imgs:
            res += " /XObject << " + " ".join(f"/Im{k} {img_base + k} 0 R" for k in imgs) + " >>"
        objs[page_base + 2 * i] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W:g} {PAGE_H:g}] "
                                   f"/Resources << {res} >> /Contents {page_base + 2 * i + 1} 0 R >>").encode("latin-1")
        objs[page_base + 2 * i + 1] = _stream("", content)
    objs[8] = _stream("", _to_unicode(font.used))  # after the text is encoded: only the characters used

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for n in sorted(objs):
        offsets[n] = len(out)
        out += f"{n} 0 obj\n".encode("latin-1") + objs[n] + b"\nendobj\n"
    xref = len(out)
    size = max(objs) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode("latin-1")
    for n in range(1, size):
        out += f"{offsets[n]:010d} 00000 n \n".encode("latin-1")
    out += f"trailer\n<< /Size {size} /Root 1 0 R /Info 3 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1")
    return bytes(out)


# ------------------------------------------------------------------ the batch

def plan_piece(data, piece: dict, allow_unverified: bool) -> dict:
    """What goes into one piece's deposit: the verified text rows (or none) and its page scans."""
    import build_edition as be
    width = int((PAGE_W - 2 * MARGIN) // (FONT_SIZE * 0.6021))
    try:
        ed, why = be.edition_of(data, piece)
    except be.Disagree as e:
        ed, why = None, str(e)
    top = piece.get("top")
    versions = piece.get("V") or []
    if not isinstance(top, int) or not 0 <= top < len(versions):
        raise Refused(f"{piece['id']}: no top version")
    v = versions[top]
    pages = [pg for pg, _ in v.get("P") or []]
    if not pages:
        raise Refused(f"{piece['id']}: its top version is on no notebook page, so there is no scan")
    if ed is None and not allow_unverified:
        raise Refused(f"{piece['id']}: not verified for deposit ({why}); verify it in the Studio, "
                      "or pass --allow-unverified for a scan-only copy")
    rows: list = []
    lines = stanzas = 0
    if ed is not None:
        for si, stanza in enumerate(ed["stanzas"]):
            if si:
                rows.append(None)
            stanzas += 1
            for ln in stanza:
                lines += 1
                rows.extend(wrap(styled_line(ln["text"]), width) or [[]])
    scans = []
    for pg in pages:
        f = data.root / "site" / "img" / "p" / f"{pg}.jpg"
        if not f.is_file():
            raise Refused(f"{piece['id']}: the scan of page {pg} is missing")
        scans.append((pg, f.read_bytes()))
    return {"piece": piece["id"], "version": v.get("id"), "pages": pages, "text": ed is not None,
            "why_no_text": None if ed is not None else why, "lines": lines, "stanzas": stanzas,
            "rows": rows, "scans": scans}


README = """Copyright deposit copies: one group registration of unpublished works (GRUW)
Made by release/copyright/make_deposit.py ({tool}). Nothing has been filed.

Files
  <piece>.pdf      one work per file: its text as verified by the author (when "text" is true in
                   manifest.json), then the scan of each notebook page it is on
  manifest.json    per piece: version, pages, line and stanza counts, SHA-256 of each scan and PDF,
                   and any facsimile posting date of its pages

Pieces in this batch: {count} of at most {max}
{rows}

Before filing (see docs/plan.md, "Copyright prep"; informational, not legal advice; verify at copyright.gov/gruw):
  - every work unpublished, same author and claimant, all literary works; up to {max} works
  - no title for the group as a whole; each file named for the work's title as entered in the
    application (rename the files, or enter the piece id as the title)
  - pieces whose pages were posted as a facsimile are marked "posted" below; whether a display-only
    post counts as publication is the author's call to check
{posted}"""


def make_batch(piece_ids: list[str], out: Path, *, root: Path = ROOT, allow_unverified=False) -> dict:
    import build_edition as be
    if not piece_ids:
        raise Usage("give 1 to 10 piece ids")
    if len(piece_ids) > MAX_WORKS:
        raise Usage(f"a GRUW batch holds at most {MAX_WORKS} works; {len(piece_ids)} given")
    if len(set(piece_ids)) != len(piece_ids):
        raise Usage("a piece id is given twice")
    bad = [p for p in piece_ids if not PIECE_ID_RE.match(p)]
    if bad:
        raise Usage("not a piece id: " + ", ".join(bad))
    out = Path(out).resolve()
    if not out_allowed(out, Path(root)):
        raise Usage("output holds poem text: write it outside the repository or under release/copyright/out/")
    if out.exists() and any(out.iterdir()):
        raise Usage(f"output directory is not empty: {out.name}")
    data = be.Data(Path(root))
    pieces = {p["id"]: p for p in data.j["pieces"]}
    unknown = [p for p in piece_ids if p not in pieces]
    if unknown:
        raise Usage("not in site/data/j.json: " + ", ".join(unknown))
    plans = [plan_piece(data, pieces[p], allow_unverified) for p in piece_ids]  # all checked before any write
    font = Font(FONT)
    files = {}
    for pl in plans:
        font.used = {}
        pdf = build_pdf(pl["piece"], list(pl["rows"]), [b for _, b in pl["scans"]], font)
        files[f"{pl['piece']}.pdf"] = pdf
    posted = data.posted
    manifest = {"tool": TOOL_VERSION, "issue": 15, "status": "prepared, not filed", "works": []}
    for pl in plans:
        name = f"{pl['piece']}.pdf"
        manifest["works"].append({
            "piece": pl["piece"], "version": pl["version"], "file": name,
            "sha256": hashlib.sha256(files[name]).hexdigest(), "text": pl["text"],
            "why_no_text": pl["why_no_text"], "lines": pl["lines"], "stanzas": pl["stanzas"],
            "pages": [{"page": pg, "scan_sha256": hashlib.sha256(b).hexdigest(),
                       "posted": (posted.get(pg) or {}).get("date") if isinstance(posted.get(pg), dict) else posted.get(pg)}
                      for pg, b in pl["scans"]],
        })
    rows = "\n".join(f"  {w['piece']:<10} {w['file']:<14} {'text + scan' if w['text'] else 'scan only'}"
                     f"  {w['lines']} lines, {len(w['pages'])} page(s)" for w in manifest["works"])
    posted_rows = [f"  posted: {w['piece']} page {p['page']} on {p['posted']}"
                   for w in manifest["works"] for p in w["pages"] if p["posted"]]
    readme = README.format(tool=TOOL_VERSION, count=len(plans), max=MAX_WORKS, rows=rows,
                           posted="\n".join(posted_rows) + "\n" if posted_rows else "  posted: none\n")
    out.mkdir(parents=True, exist_ok=True)
    for name, data_ in files.items():
        (out / name).write_bytes(data_)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (out / "README.txt").write_text(readme, encoding="utf-8")
    return manifest


def out_allowed(out: Path, root: Path) -> bool:
    out, root = Path(out).resolve(), Path(root).resolve()
    try:
        rel = out.relative_to(root)
    except ValueError:
        return True  # outside the repository
    return rel.parts[:3] == ("release", "copyright", "out") and len(rel.parts) > 3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("pieces", nargs="*", help="1 to 10 piece ids, e.g. p001")
    ap.add_argument("--out", help="output directory (default: release/copyright/out/<ids>/)")
    ap.add_argument("--allow-unverified", action="store_true",
                    help="give a piece that is not verified a scan-only PDF instead of refusing it")
    a = ap.parse_args(argv)
    try:
        out = Path(a.out) if a.out else OUT_BASE / "-".join(a.pieces[:3] + (["etc"] if len(a.pieces) > 3 else []))
        m = make_batch(a.pieces, out, allow_unverified=a.allow_unverified)
    except Usage as e:
        print(f"make_deposit: {e}", file=sys.stderr)
        return EXIT_USAGE
    except Refused as e:
        print(f"make_deposit: refused, nothing written: {e}", file=sys.stderr)
        return EXIT_REFUSED
    for w in m["works"]:
        print(f"{w['file']}: {'text + scan' if w['text'] else 'scan only'}, {w['lines']} lines, "
              f"{len(w['pages'])} page(s), sha256 {w['sha256'][:12]}")
    print(f"written to {out}: {len(m['works'])} work(s), manifest.json, README.txt. Nothing filed.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
