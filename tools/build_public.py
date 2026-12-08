#!/usr/bin/env python3
"""Build the public site from the private one, carrying only released pieces.

    python3 tools/build_public.py OUT_DIR [--release release/public.json] [--against DIR]
        [--no-drop-against DIR] [--allow-remove PIECE_ID]

The release list (release/public.json) names the pieces that have been posted:
    {"pieces": ["p001", ...]}
Nothing else leaves this repository. For the released pieces the build copies:
  - the pages their versions sit on (full, mid and small scans; spreads and
    Hand<->Font plates when those pages have them),
  - a new line atlas holding only those pages (the private atlases hold every page),
  - data/j.json with only those pages, pieces and page groups,
  - data/cards.json (the reader's facsimile view, #251) with only those pages' cards and no
    edition links (edition pages are not copied),
  - feed.xml (Atom) and sitemap.xml of the released pieces, made from the two files above by
    tools/feeds.py (#281),
  - a short link per released piece (<short>/index.html, e.g. /p001/, opening the piece in the
    reader) and the link-in-bio index links/index.html, made by tools/short_links.py (#316),
  - share/<vf>/index.html and share/<vf>.png per released piece: Open Graph and Twitter tags and a
    1200 x 630 image of its catalogue card, from the same two files (tools/share_cards.py, #342),
  - data/cite.json: the citation record the reader's Cite control reads (credit, identifiers,
    versions, computed ranges of writing, addresses) for the released pieces (tools/cite.py, #394),
  - img/w/<sha16>.webp and data/scans.json: a WebP copy of every copied scan that is smaller
    than its JPEG, named by the hash of its bytes (tools/scan_tier.py, #29). Built when Pillow
    has WebP support (--webp requires it, --no-webp skips it); the JPEGs stay as the fallback,
    and _headers marks img/w/* immutable.
  - reader-coords.js, the Coordinates dialog (word, line and stanza addresses and the loupe,
    #216). The public data carries no acceptedReadings, so a published version with any line
    whose published text differs from the stored line (an accepted reading or a correction) is
    marked "noCoords": true and gets no coordinates, the same answer the private reader gives.
    notes.json and notes-layer.mjs are not copied, so the dialog has no Notes button there.
On a released page, text blocks that belong to unreleased pieces (or to versions that are
not published) are emptied, lose their piece link, and the uncertain-reading notes are
dropped. The scan itself is a whole page: anything else written on that page is visible in
the image. The build prints those pieces so the author can decide before posting.

A non-empty build also
  - keeps the noindex robots meta in index.html and writes a _headers file with
    X-Robots-Tag: noindex,
  - drops prov.repo, prov.commit and prov.path from data/j.json (the engine only prints
    them in the info panel and tolerates their absence),
  - renumbers the piece links of published blocks to the published piece list,
  - writes manifest.webmanifest, icons/ (from the author's traced crown mark) and sw.js and
    links them from index.html, so the site installs as an app (tools/web_app.py, #40),
  - sets the page title to "versforms" and renames the handwriting font family to
    "ajp-scribbles" in index.html (CSS, canvas font strings, the font-load call, visible text)
    and, through tools/font_rename.py run with the font venv python, inside the font
    itself (name table and CFF strings) — whether the font is embedded as a data URI
    or referenced as a file (a referenced font is re-embedded, renamed, in the output).
    site/index.html in the source tree is not edited.

An empty release list builds the engine with no pages.

tools/post_poem.py imports build() from here to publish a single poem (final version only,
with the author's corrections applied).

Pool enforcement (issue #65): by default build() still publishes whatever the release list
names, exactly as before. Pass a studio database export with --pool-db (or the pool_db
argument) and every whitelisted piece must be in Series — reserve, archive or unknown
pool is a hard stop, with the output directory left untouched — and the shared-scan rule
from post_poem.py applies: a whitelisted piece that shares a scan page or spread with a
non-Series piece refuses outright (a Reserve/Archive piece can never be accepted, the same
as in post_poem.py), while a not-yet-public Series co-resident refuses unless named with
--accept-shared-scan. The pool is read with post_poem.py's own pool_of() exact-value rule
(imported, not re-implemented); the check reads the on-disk repository under site.parent,
which is the authority for which pieces share a page. There is no --force for this gate:
a Reserve refusal stays un-overridable, matching post_poem.py.
"""
import argparse, base64, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"

NOINDEX_META = '<meta name="robots" content="noindex">'
PUBLIC_TITLE = "versforms"
PUBLIC_FONT_FAMILY = "ajp-scribbles"
PUBLIC_FONT_FULL = PUBLIC_FONT_FAMILY + " Regular"
PUBLIC_FONT_PS = PUBLIC_FONT_FAMILY + "-Regular"
# the name the source font carries; built from parts so this file is not itself a search hit
OLD_NAME = "etceter" + "4"
OLD_NAME_RE = re.compile(OLD_NAME, re.I)
OLD_FONT_RE = re.compile(OLD_NAME + r"[\s_-]*diary", re.I)
FONT_PYTHON_DEFAULT = "/Volumes/Archive4T/Runtime/tools/venvs/versforms-font/bin/python"
FONT_TOOL = Path(__file__).resolve().parent / "font_rename.py"
DATA_URI_RE = re.compile(r"data:([a-z0-9/+.-]+);base64,([A-Za-z0-9+/=]+)", re.I)
FONT_MAGIC = (b"wOF2", b"wOFF", b"OTTO", b"\x00\x01\x00\x00", b"true", b"ttcf")
PROV_KEEP = ("tdate", "verified")  # prov.repo / commit / path name the source repository and stay private


def filter_reader_metadata(html, pages, published):
    """Restrict template navigation metadata to exact published page/block membership.

    A revision witness is indivisible: a missing page or block removes that
    witness. A comparison needs at least two complete witnesses. This never
    converts an omitted version into a different available version.
    """
    by_id = {p["id"]: p for p in pages}
    allowed = {}
    for page, block in published:
        allowed.setdefault(page, set()).add(block)

    def literal(name):
        match = re.search(r"\bconst\s+" + name + r"\s*=\s*(\[[\s\S]*?\]);", html)
        if not match:
            return None, None
        # These two source constants contain only JSON values and bare object
        # keys. Refuse a changed grammar instead of evaluating JavaScript.
        value = re.sub(r'([,{]\s*)([A-Za-z_]\w*)\s*:', r'\1"\2":', match.group(1))
        try:
            return match, json.loads(value)
        except ValueError as exc:
            raise ValueError("Unsupported reader metadata literal: " + name) from exc

    def complete_member(member):
        if not isinstance(member, list) or len(member) != 2:
            return False
        page, blocks = member
        if page not in by_id or page not in allowed:
            return False
        if blocks == "all":
            blocks = list(range(len(by_id[page]["B"])))
        return (isinstance(blocks, list) and bool(blocks)
                and all(type(b) is int and b in allowed[page] for b in blocks))

    match, values = literal("PAL")
    if match:
        kept = []
        for value in values:
            if not isinstance(value, dict) or set(value) != {"id", "witnesses"}:
                raise ValueError("Unsupported PAL witness schema")
            witnesses = [w for w in value["witnesses"] if isinstance(w, list) and w
                         and all(complete_member(m) for m in w)]
            if len(witnesses) >= 2:
                kept.append({"id": value["id"], "witnesses": witnesses})
        html = html[:match.start(1)] + json.dumps(kept, separators=(",", ":")) + html[match.end(1):]
    match, values = literal("HF")
    if match:
        kept = [page for page in values if isinstance(page, str)
                and page in by_id and complete_member([page, "all"])]
        html = html[:match.start(1)] + json.dumps(kept, separators=(",", ":")) + html[match.end(1):]
    return html

SHELL = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>versforms</title>
<meta name="robots" content="noindex">
<style>
:root{--paper:#e6dfd2;color-scheme:light}
@media (prefers-color-scheme: dark){:root{--paper:#16171a;color-scheme:dark}}
html,body{margin:0;height:100%;background:var(--paper)}
</style></head><body></body></html>
"""

# Cloudflare Pages answers any address with no file behind it with /404.html and status 404 (JHW #675).
# It shows no words: one arrow, labelled for screen readers, back to the reader. noindex like every page;
# no script, so it needs no hash in the content-security policy; sw.js does not precache it.
NOT_FOUND = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>versforms</title>
<meta name="robots" content="noindex">
<style>
:root{--paper:#e6dfd2;--ink:#2b2a28;color-scheme:light}
@media (prefers-color-scheme: dark){:root{--paper:#16171a;--ink:#d8d2c6;color-scheme:dark}}
html,body{margin:0;height:100%;background:var(--paper)}
body{display:grid;place-items:center}
a{display:grid;place-items:center;width:64px;height:64px;color:var(--ink);opacity:.55;border-radius:50%}
a:hover,a:focus-visible{opacity:1}
svg{width:32px;height:32px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}
</style></head><body>
<a href="/" aria-label="versforms"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 12H5M11 6l-6 6 6 6"/></svg></a>
</body></html>
"""


def pack(rects, width=2048):
    """Shelf-pack (key, w, h) rectangles; returns {key: (x, y)}, (W, H)."""
    pos, x, y, row = {}, 0, 0, 0
    for k, w, h in sorted(rects, key=lambda r: -r[2]):
        if x + w > width:
            x, y, row = 0, y + row, 0
        pos[k] = (x, y)
        x += w
        row = max(row, h)
    return pos, (width, max(1, y + row))


def add_noindex(html):
    """Return html carrying <meta name="robots" content="noindex">.

    An existing robots meta that already says noindex is kept as it is (a stricter tag such as
    "noindex,nofollow" is never weakened); an existing robots meta without noindex is replaced;
    otherwise the tag goes right after the viewport meta (quoted or unquoted attributes), or after
    <head> when there is no viewport meta."""
    robots = re.search(r"<meta\s+name=[\"']?robots[\"']?[^>]*>", html, re.I)
    if robots:
        if re.search(r"noindex", robots.group(0), re.I):
            return html
        return html[:robots.start()] + NOINDEX_META + html[robots.end():]
    viewport = re.search(r"<meta\s+name=[\"']?viewport[\"']?[^>]*>", html, re.I)
    if viewport:
        return html[:viewport.end()] + NOINDEX_META + html[viewport.end():]
    head = re.search(r"<head[^>]*>", html, re.I)
    if head:
        return html[:head.end()] + NOINDEX_META + html[head.end():]
    raise ValueError("index.html has no viewport meta and no <head>: cannot place the noindex tag")


def has_noindex(html):
    """True when some robots meta tag in html contains noindex."""
    return any(re.search(r"name=[\"']?robots[\"']?", t, re.I) and re.search(r"noindex", t, re.I)
               for t in re.findall(r"<meta\b[^>]*>", html, re.I))


def rebrand(html):
    """Public-site identity for index.html: the title element is exactly "versforms", and the
    handwriting font family (any spelling of the old name followed by "Diary", any letter case,
    quoted or not, in CSS, custom properties, canvas font strings, document.fonts calls and visible
    text) becomes "ajp-scribbles". Embedded font bytes are handled by rename_embedded_fonts()."""
    if not re.search(r"<title>.*?</title>", html, re.S | re.I):
        raise ValueError("index.html has no <title> element")
    html = re.sub(r"<title>.*?</title>", lambda m: f"<title>{PUBLIC_TITLE}</title>", html, count=1, flags=re.S | re.I)
    return OLD_FONT_RE.sub(lambda m: PUBLIC_FONT_FAMILY, html)


class FontToolError(Exception):
    """The font step cannot run (no venv python, fontTools or brotli missing) or the tool failed."""


class FontDecodeError(FontToolError):
    """The font tool ran but could not read these bytes as a font."""


def font_python():
    return os.environ.get("VERSFORMS_FONT_PYTHON") or FONT_PYTHON_DEFAULT


def run_font_tool(mode, data, *args):
    """Run tools/font_rename.py MODE with the venv python; font bytes in, parsed JSON out."""
    py = font_python()
    if not (os.path.isfile(py) and os.access(py, os.X_OK)):
        raise FontToolError(f"font python not found: {py} (set VERSFORMS_FONT_PYTHON to a python with fontTools and brotli)")
    try:
        r = subprocess.run([py, str(FONT_TOOL), mode, *args], input=data, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        # the tool ran and did not answer: nothing vouches for the font, which is a hard stop, not "cannot run here"
        raise FontDecodeError("font tool timed out after 120 s")
    except (OSError, subprocess.SubprocessError) as e:
        raise FontToolError(f"font tool could not run: {e}")
    try:
        doc = json.loads(r.stdout.decode("utf-8", "replace") or "null")
    except ValueError:
        doc = None
    if r.returncode != 0 or not isinstance(doc, dict) or "error" in doc:
        err = doc.get("error") if isinstance(doc, dict) else None
        if not err:
            err = r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or ["no output"]
            err = err[0]
        if "No module named" in err or "ModuleNotFoundError" in err:
            raise FontToolError(f"{py} lacks fontTools or brotli: {err[:200]}")
        raise FontDecodeError(f"font tool failed: {err[:200]}")
    return doc


def is_font(mime, raw):
    return mime.lower().startswith("font/") or "font" in mime.lower() or raw[:4] in FONT_MAGIC


def rename_embedded_fonts(html, site=None):
    """Rename every font the page carries, embedded or referenced as a file;
    -> (html, [one report dict per font]).

    Embedded (data: URI) fonts are renamed in place. A @font-face src that
    references a font file under site/ (journal-handwritten-web #29: the
    handwriting font is a separate cached file, not an embedded data URI)
    is resolved against site/, renamed the same way, and re-embedded as a
    data URI, so the published page stays a standalone file, the rename
    gate still applies, and the reference cannot dangle. A referenced file
    that is missing fails loudly.

    Raises FontToolError when there is such a font and the venv python cannot be used. Fonts that
    cannot be parsed are reported with error and left alone (the output check then decides)."""
    reports = []

    def scrub(mime, raw, source=None):
        """Check one font's bytes and rename them when they carry the old
        name; -> (bytes to publish, True when the bytes changed)."""
        if not is_font(mime, raw):
            return raw, False
        try:
            info = run_font_tool("check", raw)
        except FontDecodeError as e:
            reports.append(dict(mime=mime, bytes=len(raw), error=str(e), **({"source": source} if source else {})))
            return raw, False
        needs_scrub = info.get("needs_public_scrub", False)
        if info.get("ok") and not needs_scrub:
            reports.append(dict(mime=mime, bytes=len(raw), renamed=False, **({"source": source} if source else {})))
            return raw, False
        doc = run_font_tool("rename", raw, "--family", PUBLIC_FONT_FAMILY, "--full", PUBLIC_FONT_FULL, "--postscript", PUBLIC_FONT_PS, "--strip-journal-metadata")
        new = base64.b64decode(doc["font_b64"])
        reports.append(dict(mime=mime, bytes=len(raw), renamed=True, bytes_out=len(new), changed=doc["changed"], hits_after=doc["hits_after"], glyphs=doc["glyphs"], **({"source": source} if source else {})))
        return new, True

    def one(m):
        mime, b64 = m.group(1), m.group(2)
        try:
            raw = base64.b64decode(b64, validate=True)
        except ValueError:
            return m.group(0)
        new, changed = scrub(mime, raw)
        if not changed:
            return m.group(0)
        return f"data:{mime};base64,{base64.b64encode(new).decode('ascii')}"

    html = DATA_URI_RE.sub(one, html)
    if site is not None:
        html = rename_referenced_fonts(html, Path(site), scrub)
    return html, reports


# A @font-face src pointing at a font file, not a data: URI and not remote.
# Group 1 is the "@font-face{...src:" prefix, group 3 the relative path.
EXTERNAL_FONT_RE = re.compile(
    r"(@font-face\s*\{[^}]*?src\s*:\s*)url\(\s*([\"']?)(?!data:|https?:|/)([^\"')]+?\.(?:woff2|woff|otf|ttf))\2\s*\)",
    re.I | re.S)
FONT_EXT_MIME = {".woff2": "font/woff2", ".woff": "font/woff", ".otf": "font/otf", ".ttf": "font/ttf"}


def rename_referenced_fonts(html, site, scrub):
    """Resolve @font-face file references under site/, rename each font the
    same way embedded fonts are renamed, and re-embed it as a data URI.
    A <link rel="preload"> of a re-embedded file is removed: the file is not
    copied into the build, so the preload would be a failed request on the
    page's critical path (journal-handwritten-web #391)."""
    embedded = set()

    def one(m):
        prefix, path = m.group(1), m.group(3)
        embedded.add(path)
        font_path = Path(site) / path
        if not font_path.is_file():
            raise FileNotFoundError("Referenced font file is missing: " + path)
        raw = font_path.read_bytes()
        mime = FONT_EXT_MIME[font_path.suffix.lower()]
        new, _changed = scrub(mime, raw, source=path)
        return prefix + f"url(data:{mime};base64,{base64.b64encode(new).decode('ascii')})"

    html = EXTERNAL_FONT_RE.sub(one, html)
    return drop_font_preloads(html, embedded)


# An @font-face rule whose src is a data: URI (the handwriting font after rename_embedded_fonts).
EMBEDDED_FONT_FACE_RE = re.compile(r"@font-face\s*\{[^{}]*?url\(\s*[\"']?data:[^{}]*\}\n?", re.I | re.S)


def defer_embedded_font_faces(html):
    """Move every @font-face rule that carries its font as a data: URI into its own <style>
    just before the first <script> (or before </body> when there is none); -> (html, rules moved).

    The embedded font is about 40 KB of base64. Inside the page's first <style> it has to arrive and
    be parsed before anything can be painted; placed after the styles and the markup, the page paints
    first (measured: 0.46 s to 0.30 s first paint on the slow-phone profile, journal-handwritten-web #391).
    It still comes before every script, so the reader's document.fonts.load() at boot finds the face,
    and the page stays one standalone file with the font inside it. The rule text is unchanged;
    running this on its own output changes nothing."""
    rules = [m.group(0) for m in EMBEDDED_FONT_FACE_RE.finditer(html)]
    if not rules:
        return html, 0
    block = "<style>" + "\n".join(r.strip() for r in rules) + "</style>\n"
    first_script = html.find("<script")
    if first_script >= 0 and html.rfind(block, 0, first_script) == first_script - len(block):
        return html, 0  # already in place
    html = EMBEDDED_FONT_FACE_RE.sub("", html)
    html = re.sub(r"<style>\s*</style>\n?", "", html)  # a <style> that only held the font
    at = html.find("<script")
    if at < 0:
        at = html.rfind("</body>")
    if at < 0:
        at = len(html)
    return html[:at] + block + html[at:], len(rules)


PRELOAD_LINK_RE = re.compile(r"[ \t]*<link\b[^>]*>\n?", re.I)


def drop_font_preloads(html, paths):
    """Remove each <link rel="preload" as="font"> whose href is one of paths."""
    if not paths:
        return html

    def one(m):
        tag = m.group(0)
        attrs = {k.lower(): v for k, _q, v in re.findall(r"""\b([\w-]+)\s*=\s*(["']?)([^"'\s>]*)\2""", tag)}
        rel = set(attrs.get("rel", "").lower().split())
        if "preload" in rel and attrs.get("as", "").lower() == "font" and attrs.get("href") in paths:
            return ""
        return tag

    return PRELOAD_LINK_RE.sub(one, html)


def remove_public_transcription_status(html):
    """Omit the global review claim; publication uses the per-line verified gate."""
    html = re.sub(r'^\s*`Machine transcription \(.*?`,\s*\n', '', html, flags=re.M)
    if "Machine transcription (" in html or "not yet checked" in html:
        raise ValueError("Unsupported public transcription status template")
    return html


def build_scan_tier(out, mode="auto"):
    """Write the content-hashed WebP scan tier into a built site (tools/scan_tier.py, #29).

    mode "auto": build it when Pillow has WebP support, otherwise leave the build JPEG-only and
    say so in the result; True: build it or raise; False: never. -> scan_tier summary, or
    {"mapped": 0, "skipped_reason": ...} when not built (data/scans.json is then the empty map)."""
    import scan_tier
    if mode is not False and not scan_tier.webp_available() and mode is True:
        raise scan_tier.TierUnavailable("Pillow with WebP support is not available; the WebP scan tier was required")
    if mode is False or not scan_tier.webp_available():
        scan_tier.write_map(out)  # the empty map: the reader asks for it and loads the JPEGs
        return {"mapped": 0, "files": {}, "skipped_reason": "disabled" if mode is False else "Pillow with WebP support is not available"}
    return scan_tier.build(out)


def load_release(path):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else {"pieces": []}


def piece_ids_from_site(directory, required=False):
    """Read piece ids from a built site or from a repository containing ``site/``.

    When ``required`` is true (``--no-drop-against``), a missing inventory raises
    ValueError instead of returning an empty list, so a misspelled path cannot
    look like an empty live site (#720).
    """
    directory = Path(directory)
    candidates = (directory / "data" / "j.json", directory / "site" / "data" / "j.json")
    path = next((p for p in candidates if p.is_file()), None)
    if path is None:
        if required:
            raise ValueError(f"{directory} has no data/j.json or site/data/j.json")
        return []
    doc = json.loads(path.read_text(encoding="utf-8"))
    pieces = doc.get("pieces") if isinstance(doc, dict) else None
    if not isinstance(pieces, list) or not all(isinstance(p, dict) and isinstance(p.get("id"), str) for p in pieces):
        raise ValueError(f"{path} has no valid pieces list")
    return [p["id"] for p in pieces]


def live_drops(against, built):
    """Piece ids present in ``against`` but absent from the new ``built`` site."""
    return sorted(set(piece_ids_from_site(against)) - set(piece_ids_from_site(built)))


def live_drops_from_ids(baseline_ids, built):
    """Piece ids in a pre-build baseline snapshot that are absent from ``built``."""
    return sorted(set(baseline_ids) - set(piece_ids_from_site(built)))


def no_drop_verdict(baseline_ids, built, allow_remove=()):
    """The --no-drop-against decision: {"drops": every live piece the build lost, "unapproved": those not named in allow_remove}."""
    drops = live_drops_from_ids(baseline_ids, built)
    allowed = list(dict.fromkeys(allow_remove))
    return {"drops": drops, "unapproved": [p for p in drops if p not in allowed]}


# Reader modules copied beside index.html when present (the page or another module loads them).
# Narrower copies of each page scan (JHW #274, tools/image_tiers.py sizes): the reader offers them by
# srcset beside img/p/<page>.jpg, so a released page ships the copies its scan has.
SCAN_SIZES = ("p480", "p800")


def page_image_subdirs(site, pid):
    """The img/ subdirectories that hold this page's files: p, i, m, then each size copy that exists."""
    return ("p", "i", "m") + tuple(s for s in SCAN_SIZES if (Path(site) / "img" / s / f"{pid}.jpg").is_file())


READER_ASSETS = ("reader-features.js", "reader-packages.js", "translations-layer.mjs", "search-layer.mjs",
                 "reader-facsimile.mjs", "piece-nav.mjs", "cite-layer.mjs", "reader-coords.js")


def build(out, want, site=SITE, select=None, corrections=None, strip_prov=True, rename_fonts=True, source_data=None, publication_source=None, publication_db=None, target="production", photo_assets=None, pool_db=None, accept_shared_scan=None, cut_up_pool_of=None, feed_base="https://versforms.pages.dev", webp="auto"):
    """Write the public site for the pieces in `want` into `out`; returns a summary dict.

    select       {piece id: [indices into the piece's V]} versions to publish; default all
    corrections  {(page id, block, line): text} replaces machine readings in published blocks
    strip_prov   drop prov.repo / commit / path from data/j.json
    rename_fonts rename the embedded font file (needs the font venv); when it cannot run, the
                 summary says so under "font_error" and the font bytes stay as they are
    pool_db      studio database export directory (COLLECTION/DOCID.json); when given, the
                 pool gate runs (see the module docstring): every whitelisted piece must be
                 in Series and shared scans are checked. When None (the default) the build
                 behaves exactly as before. A pool_db that cannot be loaded, or a repository
                 that cannot be read for the check, is a hard stop, not a silent pass.
    accept_shared_scan  ids of Series pieces / other-line items whose writing may show in a
                 shared scan (same parsing as post_poem.py: comma- or space-separated,
                 repeatable). Only Series co-residents can be accepted; a Reserve/Archive
                 co-resident is a stop no acceptance overrides.
    cut_up_pool_of  callable piece id -> pool ('series', 'reserve', ...), the caller's
                 exact-value pool rule. The cut-up provenance gate (issue #55) needs a
                 pool for every source piece: it comes from pool_db when that is given,
                 else from this callable (post_poem.py passes its own, so the real
                 publish path is gated). A selected version that names source lines
                 while neither is available is a hard stop, never a silent pass.
    feed_base    the public site's address, for the absolute addresses in feed.xml and
                 sitemap.xml (tools/feeds.py, #281); both are written for every non-empty build,
                 and for the short links and links/index.html (tools/short_links.py, #316)
    """
    pools = None
    out, site = Path(out), Path(site)
    want = list(dict.fromkeys(want))
    select, corrections = select or {}, dict(corrections or {})
    d = json.loads(json.dumps(source_data)) if source_data is not None else json.loads((site / "data" / "j.json").read_text())
    pieces = {p["id"]: p for p in d["pieces"]}
    missing = [k for k in want if k not in pieces]
    if missing:
        sys.exit(f"unknown piece ids in release list: {missing}")

    # versions published, per piece (indices into V)
    chosen = {}
    source_pages = {page["id"]: page for page in d["pages"]}
    for k in want:
        n = len(pieces[k]["V"])
        sel = list(range(n)) if select.get(k) is None else sorted(set(select[k]))
        if not sel or any(not 0 <= i < n for i in sel):
            sys.exit(f"bad version selection for {k}: {sel}")
        for vi in sel:
            version = pieces[k]["V"][vi]
            if version.get('render'):
                if not isinstance(version.get('compositeEvidence'), dict):
                    raise ValueError('derived version requires authoritative evidence')
                from variorum_publication import check_composite
                if publication_source is None or publication_db is None:
                    raise ValueError('composite publication requires captured source and database')
                check_composite(version, publication_source, publication_db, target)
            if version.get("sourceStatus") == "staged-untranscribed":
                sys.exit(f"selected version {version['id']} is staged-untranscribed; output unchanged")
            for page_id, blocks in version["P"]:
                page = source_pages[page_id]
                if (page.get("sourceStatus") == "staged-untranscribed"
                        or not isinstance(page.get("a"), list) or len(page["a"]) != 5
                        or any(page["B"][bi].get("transcriptionStatus") == "untranscribed" for bi in blocks)):
                    sys.exit(f"selected source {page_id} is untranscribed or has no verified atlas; output unchanged")
            if vi not in pieces[k]["st"]:
                sys.exit(f"selected version {version['id']} has no established reading order; output unchanged")
        chosen[k] = sel

    # Pool gate (issue #65). Runs here, before any output is created or replaced,
    # so a refusal leaves a previous output exactly as it was. An empty release
    # list publishes nothing, so there is nothing to gate and the check is skipped.
    if pool_db is not None and want:
        # post_poem imports build_public, so this import is deferred (a top-level
        # import would be circular). pool_of() and shared_scan() are imported,
        # not re-implemented: the exact-value pool rule is the subtle part, and
        # two copies of it would drift.
        import post_poem
        accepted = {x for chunk in (accept_shared_scan or []) for x in re.split(r"[,\s]+", chunk) if x}
        try:
            db = post_poem.load_db(pool_db)
        except post_poem.Stop as e:
            sys.exit(f"pool database cannot be loaded from {pool_db}: {e}; output unchanged")
        try:
            src = post_poem.Source(Path(site).parent)
        except post_poem.Stop as e:
            sys.exit(f"cannot read the private repository under {Path(site).parent} for the pool check: {e}; output unchanged")
        pools = {}
        for pid in want:
            pool = post_poem.pool_of(db, pid)
            pools[pid] = pool
            if pool in ("reserve", "archive", "unknown"):
                # The whitelist IS release/public.json, so every whitelisted piece
                # is an already-public piece being rebuilt: the remediation is
                # post_poem.py's own wording for that case. --force does not exist
                # here and would not override this in any case.
                note = post_poem.pool_note(db, pid) if pool == "unknown" else f"pool is {pool}"
                sys.exit(f"{pid}: {note}; it is in release/public.json and would be rebuilt and published again. "
                         "Take it out of release/public.json (and decide how to retire it publicly) first; output unchanged")
        public_ids = set(want)
        for pid in want:
            try:
                finds = post_poem.shared_scan(src, db, pid, chosen[pid], public_ids, accepted)
            except post_poem.Stop as e:
                sys.exit(f"{pid}: shared-scan check failed: {e}; output unchanged")
            bad = [f for f in finds if f["status"] in ("stop", "needs-accept")]
            if bad:
                # A non-Series co-resident is status "stop" and no acceptance
                # overrides it (post_poem.py: "accept never helps non-series");
                # a Series co-resident is "needs-accept" until named.
                detail = "; ".join(f"{f['id']} on {f['page']}: {f['reason']}" for f in bad)
                sys.exit(f"{pid}: shared scan refused: {detail}; output unchanged")

    # Cut-up / erasure provenance gate (issue #55). A cut-up version's lines ARE
    # its source lines' text, so a version reusing a Reserve (or Archive /
    # unknown-pool) line would publish Reserve text even when the version's own
    # piece is Series. The check is line-level: it names the exact source line,
    # and no acceptance overrides it (the same "accept never helps non-series"
    # rule as the shared scan). It is NOT tied to pool_db: the real publish path
    # (post_poem.py) supplies cut_up_pool_of instead, and with neither source of
    # pools a version that names source lines is refused (fail closed). Runs
    # before any output is created or replaced.
    if want:
        pool_of = cut_up_pool_of
        if pool_of is None and pool_db is not None:
            import post_poem
            pool_of = lambda p: post_poem.pool_of(db, p)
        for pid in want:
            for vi in chosen[pid]:
                version = pieces[pid]["V"][vi]
                import cut_up
                if pool_of is None:
                    if not any(e is not None for e in (version.get("src") or [])):
                        continue
                    sys.exit(f"{pid}: cut-up version {version['id']} names source lines but no pool data is "
                             "available to check them (pass pool_db or cut_up_pool_of); "
                             "a withheld line could not be ruled out; output unchanged")
                bad = cut_up.reserve_sources(version, pool_of, source_pages)
                if bad:
                    detail = "; ".join(
                        f"{b['src']['piece']} line {b['src']['line']} "
                        f"(pool is {b['pool']})" for b in bad)
                    sys.exit(f"{pid}: cut-up version {version['id']} reuses a withheld line: "
                             f"{detail}; a Series piece must not publish Reserve text, "
                             "including through a cut-up version's provenance; output unchanged")

    # Refuse a broken module closure before replacing a previous output. The
    # package verifier is loaded by the feature adapter, not directly by HTML.
    reader_assets = READER_ASSETS
    if want:
        reader_text = (site / "index.html").read_text(encoding="utf-8")
        for asset in reader_assets:
            if (site / asset).is_file():
                reader_text += "\n" + (site / asset).read_text(encoding="utf-8")
        for asset in reader_assets:
            if asset in reader_text and not (site / asset).is_file():
                raise FileNotFoundError("Reader module is referenced but missing: " + asset)

    # published pieces with the chosen versions renumbered; owner[(page, block)] = (piece index, version, rank)
    keep, owner, out_pieces = {}, {}, []
    for npi, k in enumerate(want):
        pc, sel = pieces[k], chosen[k]
        newv = {old: new for new, old in enumerate(sel)}
        st = [newv[i] for i in pc["st"] if i in newv]
        top = newv[pc["top"]] if pc["top"] in newv else st[0]
        from variorum_publication import public_version, project_public_variorum
        projected = dict(pc, V=[public_version(pc["V"][i]) for i in sel], st=st, top=top)
        if pc.get('variorum'):
            projected['variorum'] = project_public_variorum(pc['variorum'], [pc['V'][i] for i in sel])
        out_pieces.append(projected)
        for old in sel:
            for pg, blocks in pc["V"][old]["P"]:
                keep.setdefault(pg, set()).update(blocks)
                for b in blocks:
                    owner[(pg, b)] = (npi, newv[old], st.index(newv[old]))
    pages = [p for p in d["pages"] if p["id"] in keep]

    # Resolve current accepted readings before creating any output. Explicit
    # corrections still win; preserved raw lines are never changed in place.
    effective_lines, version_lines = {}, {}
    for p in pages:
        selected_blocks = keep[p["id"]]
        for bi in selected_blocks:
            block = p["B"][bi]
            for li, original in enumerate(block["L"]):
                line_id = block.get("lineIds", [])[li] if "lineIds" in block else f"{p['id']}-{bi}-{li}"
                key = (p["id"], bi, li)
                if block.get("t") != 4:
                    if key not in corrections and line_id in d.get("acceptedReadings", {}):
                        corrections[key] = d["acceptedReadings"][line_id]
                    if key in corrections:
                        if not isinstance(corrections[key], str):
                            sys.exit(f"nontext correction for {line_id}; output unchanged")
                        effective_lines[line_id] = corrections[key]
                for k, selected in chosen.items():
                    for vi in selected:
                        version = pieces[k]["V"][vi]
                        if any(pg == p["id"] and bi in bs for pg, bs in version["P"]):
                            version_lines.setdefault((k, version["id"]), set()).add(line_id)
    unknown_corrections = set(corrections) - {
        (p["id"], bi, li) for p in pages for bi in keep[p["id"]]
        for li in range(len(p["B"][bi]["L"]))}
    if unknown_corrections:
        sys.exit(f"corrections for lines outside the published blocks: {sorted(unknown_corrections)[:5]}")

    # Coordinates (#216): site/reader-coords.js addresses the stored lines, as the tools do, and
    # refuses a version with an accepted reading that differs from its stored line. The public data
    # folds readings and corrections into the lines and carries no acceptedReadings, so the build
    # marks such a version here and the module refuses it the same way. Only a flag is published.
    accepted_all = d.get("acceptedReadings", {})
    differs = set()
    for p in pages:
        for bi in keep[p["id"]]:
            block = p["B"][bi]
            for li, stored in enumerate(block["L"]):
                line_id = block.get("lineIds", [])[li] if "lineIds" in block else f"{p['id']}-{bi}-{li}"
                accepted = accepted_all.get(line_id)
                if (isinstance(accepted, str) and accepted != stored) or effective_lines.get(line_id, stored) != stored:
                    differs.add(line_id)
    for projected in out_pieces:
        for v in projected["V"]:
            if version_lines.get((projected["id"], v["id"]), set()) & differs:
                v["noCoords"] = True

    # Generate current v2 bindings from preserved studio originals and the exact
    # output readings. Never copy a caller-supplied digest or a withheld version.
    bindings = {}
    if (site.parent / "studio/data/review.json").is_file():
        from script_realizations import source_snapshot
        from source_fingerprint import source_binding
        for (piece_id, version_id), line_ids in version_lines.items():
            snapshot = source_snapshot(site.parent, piece_id, version_id,
                correction_values={lid: value for lid, value in effective_lines.items() if lid in line_ids})
            bindings[f"{piece_id}/{version_id}"] = source_binding(snapshot)

    from variorum_publication import fingerprint
    for piece_id, selected in chosen.items():
        for vi in selected:
            v = pieces[piece_id]['V'][vi]
            if not v.get('render'):
                continue
            bindings[f"{piece_id}/{v['id']}"] = {'pieceId': piece_id, 'versionId': v['id'],
                'sourceFingerprint': fingerprint(piece_id, v['id'], [], [{**l, 'blockType': 'text'} for l in v['lines']])}

    # which other pieces (and unpublished versions of published pieces) share a published page
    shared, siblings = {}, {}
    for p in d["pieces"]:
        for vi, v in enumerate(p["V"]):
            for pg, _ in v["P"]:
                if pg not in keep:
                    continue
                if p["id"] not in want:
                    shared.setdefault(pg, set()).add(p["id"])
                elif vi not in chosen[p["id"]]:
                    siblings.setdefault(pg, set()).add(p["id"])

    prepared_photos = {}
    for piece_id, selected in chosen.items():
        for vi in selected:
            v = pieces[piece_id]['V'][vi]
            if v.get('render') == 'photo':
                photo = v['compositeEvidence']['photo']
                supplied = (photo_assets or {}).get(photo['assetId'])
                if supplied is None:
                    raise ValueError('missing composite photo bytes')
                data = Path(supplied).read_bytes() if isinstance(supplied, (str, Path)) else bytes(supplied)
                import hashlib
                if len(data) != photo['size'] or hashlib.sha256(data).hexdigest() != photo['sha256']:
                    raise ValueError('composite photo byte mismatch')
                prepared_photos[v['id']] = data
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)

    atlas, applied = [], 0
    if pages:
        from PIL import Image
        pos, size = pack([(p["id"], p["a"][3], p["a"][4]) for p in pages])
        for kind in ("t", "k"):
            im = Image.new("RGB", size, "white")
            for p in pages:
                n, x, y, w, h = p["a"]
                with Image.open(site / "img" / "a" / f"{kind}{n}.jpg") as original:
                    im.paste(original.crop((x, y, x + w, y + h)), pos[p["id"]])
            (out / "img" / "a").mkdir(parents=True, exist_ok=True)
            im.save(out / "img" / "a" / f"{kind}0.jpg", quality=90)
        atlas = [list(size)]
        new_pages = []
        for p in pages:
            p = json.loads(json.dumps(p))
            n, x, y, w, h = p["a"]
            p["a"] = [0, pos[p["id"]][0], pos[p["id"]][1], w, h]
            for bi, b in enumerate(p["B"]):
                own = owner.get((p["id"], bi))
                if own is None:
                    # not published: no text, no number of lines, no link to a piece or version, no reading note
                    b["L"] = []
                    for key in ("g", "v", "u", "lineIds", "transcriptionStatus", "sourceAnchor"):
                        b.pop(key, None)
                    continue
                if b.get("g"):
                    b["g"] = [own[0], own[2]] + list(b["g"][2:])
                if "v" in b:
                    b["v"] = own[1]
                for li in range(len(b["L"])):
                    text = corrections.pop((p["id"], bi, li), None)
                    if b.get("t") == 4:
                        continue  # a quotation block stays as it is (withheld); a correction on it is dropped, never published
                    if text is not None:
                        b["L"][li] = text
                        applied += 1
            p["u"] = []
            # per-line boxes of unpublished blocks are geometry of lines that are not published: keep only the published blocks'
            p["x"] = [e for e in p.get("x", []) if (p["id"], e[0]) in owner]
            new_pages.append(p)
            for sub in page_image_subdirs(site, p["id"]):
                (out / "img" / sub).mkdir(parents=True, exist_ok=True)
                shutil.copy2(site / "img" / sub / f"{p['id']}.jpg", out / "img" / sub / f"{p['id']}.jpg")
            sp = p.get("sp") or {}
            if sp.get("f"):
                (out / "img" / "s").mkdir(parents=True, exist_ok=True)
                shutil.copy2(site / "img" / "s" / f"{sp['f']}.jpg", out / "img" / "s" / f"{sp['f']}.jpg")
            plate = site / "img" / "h" / f"{p['id']}.jpg"
            if plate.exists():
                (out / "img" / "h").mkdir(parents=True, exist_ok=True)
                shutil.copy2(plate, out / "img" / "h" / plate.name)
        pages = new_pages
    for version_id, data in prepared_photos.items():
        dest = out / 'img/p' / (version_id + '.jpg')
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
    if corrections:
        sys.exit(f"corrections for lines outside the published blocks: {sorted(corrections)[:5]}")

    ids = {p["id"] for p in pages}
    prov = d["prov"]
    if strip_prov:
        prov = {k: v for k, v in prov.items() if k in PROV_KEEP}
    pub = {
        "v": d["v"],
        "pages": pages,
        "groups": [g for g in ([[x for x in g if x in ids] for g in d["groups"]]) if g],
        "atlas": atlas,
        "pieces": out_pieces,
        "prov": prov,
    }
    if bindings:
        pub["sourceBindings"] = bindings
    selected_line_ids = set().union(*version_lines.values()) if version_lines else set()
    unavailable = {lid: {"status": "unavailable"} for lid, anchor in d.get("sourceAnchors", {}).items()
                   if lid in selected_line_ids and anchor.get("status") == "unavailable"}
    if unavailable:
        pub["sourceAnchors"] = unavailable
    (out / "data" / "j.json").write_text(json.dumps(pub, ensure_ascii=False, separators=(",", ":")))
    # Search (JHW #258): an index built from the public data just written, so it can hold nothing
    # that data does not: verified readings of the published lines, and the posted cards of the
    # published pages (tools/search_index.py). The reviews were made against the machine readings,
    # which are the source data's lines (the published ones may carry the author's corrections).
    search_entries = None
    if want:
        import search_index
        # A tree with no canonical source has no author reviews: then no line is verified and
        # none is indexed, and no card can be built.
        root = site.parent
        canon_path = root / "source" / "canonical.json"
        canon = json.loads(canon_path.read_text(encoding="utf-8")) if canon_path.is_file() else {}
        # pages up now, with their current posting day: a withdrawn page's card is not indexed (#293)
        import release_list
        posted = release_list.current(release_list.load(root)) if canon else {}
        index = search_index.build(pub, dict((canon.get("reviews") or {}).get("current") or {}), posted,
                                   source_pages=source_pages, pools=None, root=root)
        (out / "data" / "search.json").write_text(search_index.text(index), encoding="utf-8")
        search_entries = len(index["entries"])
    # Translations (JHW #227): only public translations of the versions released here,
    # and only while their recorded source fingerprint is this release's binding.
    trans_path, translations_written = site / "data" / "translations.json", 0
    if want and trans_path.is_file():
        from translations import public_sidecar, sidecar_text
        public_trans = public_sidecar(json.loads(trans_path.read_text(encoding="utf-8")), bindings)
        if public_trans["translations"]:
            (out / "data" / "translations.json").write_text(sidecar_text(public_trans), encoding="utf-8")
            translations_written = len(public_trans["translations"])

    # Facsimile view (JHW #251): the cards of the released pages only. Edition pages are not
    # copied by this build, so their links are dropped rather than left pointing at nothing.
    cards_path, cards_written = site / "data" / "cards.json", 0
    if want and cards_path.is_file():
        cards_doc = json.loads(cards_path.read_text(encoding="utf-8"))
        kept = {pid: dict(entry, editions=[]) for pid, entry in (cards_doc.get("pages") or {}).items() if pid in ids}
        if kept:
            (out / "data" / "cards.json").write_text(json.dumps(
                {"_doc": cards_doc.get("_doc"), "generator": cards_doc.get("generator"), "pages": kept},
                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            cards_written = len(kept)

    # Atom feed and sitemap (JHW #281): written from the data/j.json and data/cards.json just
    # written, so they hold exactly the released pieces and are rebuilt with every build.
    feed = links = citation = None
    if want:
        import feeds
        reg_path = site / "data" / "ids.json"
        registry = (json.loads(reg_path.read_text(encoding="utf-8")).get("ids") or {}) if reg_path.is_file() else {}
        feed = feeds.write(out, root=site.parent, base=feed_base, registry=registry)
        # Short links and the link-in-bio index (JHW #316): from the same records as the feed.
        import short_links
        links = short_links.write(out, root=site.parent, base=feed_base, registry=registry)
        # Citation record (JHW #394): what the reader's Cite control cites, for the released pieces only.
        import cite
        citation = cite.write(out, root=site.parent, base=feed_base, registry=registry)

    # Share pages and images (JHW #342): link-preview tags and a 1200 x 630 catalogue-card image per
    # released piece, from the same two files, so nothing unreleased gets a page, an image or a tag.
    share = None
    if want:
        import share_cards
        share = share_cards.write(out, root=site.parent, base=feed_base, registry=registry)

    fonts, font_error = [], None
    if want:
        html = rebrand((site / "index.html").read_text(encoding="utf-8"))
        html = filter_reader_metadata(html, d["pages"], owner)
        html = remove_public_transcription_status(html)
        for asset in reader_assets:
            if (site / asset).is_file():
                shutil.copy2(site / asset, out / asset)
            elif asset in html:
                raise FileNotFoundError("Reader module is referenced but missing: " + asset)
        if rename_fonts:
            try:
                html, fonts = rename_embedded_fonts(html, site=site)
            except FontToolError as e:
                font_error = str(e)
        html, _moved = defer_embedded_font_faces(html)
        # Installable app (JHW #40): manifest, icons from the author's mark, service worker.
        import web_app
        app = web_app.write(out, site=site)
        html = web_app.link_tags(html, icons=any(f.startswith("icons/") for f in app))
        (out / "index.html").write_text(add_noindex(html), encoding="utf-8")
        scans = build_scan_tier(out, webp)
        import public_headers
        (out / "404.html").write_text(NOT_FOUND, encoding="utf-8")
        (out / "_headers").write_text(public_headers.render(html, scan_tier=bool(scans and scans["mapped"]), template=site / "_headers"))
    else:
        scans = None
        # the engine needs at least one page; until poem 1 posts, serve blank paper only
        shutil.rmtree(out / "data")
        (out / "index.html").write_text(SHELL)
        (out / "404.html").write_text(NOT_FOUND, encoding="utf-8")
        import public_headers
        (out / "_headers").write_text(public_headers.render(SHELL, template=site / "_headers"))

    # Third-party notices (#693): written only when release/third-party.json has an entry that requires attribution.
    import third_party
    try:
        notices = third_party.notices_text(third_party.load_registry(ROOT), ROOT)
    except third_party.Stop as e:
        sys.exit(f"third-party notices: {e}")
    if notices is not None:
        (out / third_party.NOTICES).write_text(notices, encoding="utf-8")

    return {"want": want, "pages": [p["id"] for p in pages], "shared": shared, "siblings": siblings,
            "applied": applied, "published": sorted(owner), "chosen": chosen, "fonts": fonts, "font_error": font_error,
            "pools": pools, "translations": translations_written, "search": search_entries,
            "cards": cards_written, "feed": feed, "share": share, "app": app if want else [], "scans": scans, "links": links,
            "cite": citation}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--release", default=str(ROOT / "release" / "public.json"))
    ap.add_argument("--against", metavar="DIR",
                    help="report live pieces in this built site (or clone containing site/) that the new build would drop; reporting never fails the build")
    ap.add_argument("--no-drop-against", metavar="DIR",
                    help="refuse (exit 3) if the new build would drop any live piece from this built site "
                         "(or clone containing site/, or a directory that holds data/j.json); "
                         "name intentional removals with --allow-remove (issue #720)")
    ap.add_argument("--allow-remove", action="append", default=[], metavar="PIECE_ID",
                    help="with --no-drop-against: piece id that may disappear from the new build (repeatable)")
    ap.add_argument("--pool-db", default=None, metavar="DIR",
                    help="studio database export directory (COLLECTION/DOCID.json); when given, every whitelisted piece must be in Series and shared scans are checked (issue #65)")
    ap.add_argument("--accept-shared-scan", action="append", default=[], metavar="IDS",
                    help="ids of Series pieces / other-line items whose writing may show in a shared scan")
    tier = ap.add_mutually_exclusive_group()
    tier.add_argument("--webp", dest="webp", action="store_const", const=True, default="auto",
                      help="require the WebP scan tier (tools/scan_tier.py); default: build it when Pillow supports WebP")
    tier.add_argument("--no-webp", dest="webp", action="store_const", const=False,
                      help="leave the build JPEG-only")
    a = ap.parse_args()

    want = list(dict.fromkeys(load_release(a.release).get("pieces", [])))
    # Snapshot live ids before build(): rebuilding into the public clone (or any path that
    # overlaps the baseline) would otherwise delete the baseline and compare the new build
    # to itself (#720 Codex finding).
    against_ids = None
    against_err = None
    if a.against:
        try:
            against_ids = piece_ids_from_site(a.against)
        except (OSError, ValueError) as e:
            against_err = e
    no_drop_ids = None
    if a.no_drop_against:
        try:
            no_drop_ids = piece_ids_from_site(a.no_drop_against, required=True)
        except (OSError, ValueError) as e:
            print(f"refused: cannot compare against {a.no_drop_against}: {e}")
            sys.exit(3)
    res = build(a.out, want, pool_db=a.pool_db, accept_shared_scan=a.accept_shared_scan, webp=a.webp)
    print(f"released pieces: {len(want)}; pages: {len(res['pages'])}")
    if a.against:
        if against_err is not None:
            print(f"could not compare against {a.against}: {against_err}")
        else:
            drops = live_drops_from_ids(against_ids, a.out)
            print("would drop live pieces: " + (", ".join(drops) if drops else "none"))
    if a.no_drop_against:
        verdict = no_drop_verdict(no_drop_ids, a.out, a.allow_remove)
        drops, unapproved = verdict["drops"], verdict["unapproved"]
        if unapproved:
            print("refused: would drop live pieces: " + ", ".join(unapproved)
                  + ". Name each intentional removal with --allow-remove PIECE_ID.")
            sys.exit(3)
        if drops:
            print("allowed drop of live pieces: " + ", ".join(drops))
        else:
            print("no-drop-against: the new build keeps every live piece")
    scans = res.get("scans")
    if scans and scans.get("mapped"):
        print(f"  scans: {scans['mapped']} WebP files, {scans['jpg_bytes']} -> {scans['webp_bytes']} bytes (data/scans.json)")
    elif scans and scans.get("skipped_reason"):
        print(f"  scans: JPEG only ({scans['skipped_reason']})")
    if res.get("pools") is not None:
        for pid in want:
            print(f"  pool: {pid}: {res['pools'][pid]}")
    for pg in sorted(res["shared"]):
        print(f"  note: {pg} also carries unreleased {sorted(res['shared'][pg])} — visible in the scan, text withheld")
    if res.get("feed"):
        print(f"  feed.xml: {res['feed']['dated']} entries; sitemap.xml: {len(res['feed']['pieces'])} addresses")
        for pid in res["feed"]["undated"]:
            print(f"  note: {pid} has no recorded release date (release/schedule-log.json or a production exposure "
                  "in studio/data/poem-records.json); it is in sitemap.xml and not in feed.xml")
    if res.get("share"):
        for pid in res["share"]["imageless"]:
            print(f"  note: {pid} has no catalogue card in the build; its share page carries no image")
    if res.get("links"):
        print(f"  short links: {len(res['links']['links'])}; index: {res['links']['index']}")
    if res["font_error"]:
        print(f"  WARNING: the embedded font was not renamed: {res['font_error']}")
        print("  The output still carries the old font name inside the embedded font; do not publish it. Install the font venv (VERSFORMS_FONT_PYTHON) and run again.")
        sys.exit(3)


if __name__ == "__main__":
    main()
