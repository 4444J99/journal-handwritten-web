#!/usr/bin/env python3
"""Build the facsimile post package for a notebook page (journal-handwritten-web #207).

Release means the facsimile: the scanned page posted to Instagram as one image with
its catalogue card as the caption, on the lighter four-check gate (tools/facsimile_gate.py), in
notebook order from diary1. Verification and copyright filing gate the later
typeset Edition (tools/post_poem.py), not this. This tool never posts anything.

    python3 tools/facsimile_post.py page diary1 --date 2026-11-30 [--db EXPORT] [--out DIR]
    python3 tools/facsimile_post.py queue --start 2026-11-30 --per-day 2 --count 16 \
        [--db EXPORT] [--out-root DIR] [--json FILE]
    python3 tools/facsimile_post.py queue --rebuild-queue [--db EXPORT] [--out-root DIR] [--json FILE]
    python3 tools/facsimile_post.py posted [--out-root DIR] [--page P --date D [--caption-file FILE]]
    python3 tools/facsimile_post.py drift [--db EXPORT] [--strict] [--json FILE]
    python3 tools/facsimile_post.py report | dashboard | check [--out-root DIR] [--per-day N]
    python3 tools/facsimile_post.py limits DIR
    python3 tools/facsimile_post.py withdraw --page P --date D [--reason TEXT]
    python3 tools/facsimile_post.py repost   --page P --date D
    python3 tools/facsimile_post.py redate   --page P --was D0 --date D
    python3 tools/facsimile_post.py history  [--page P]
    python3 tools/facsimile_post.py quoted   [--db EXPORT] [--json FILE]
    python3 tools/facsimile_post.py judgement --db EXPORT [--write]

Pages held from the queue (#409): a visibility-flagged page without the author's decision
vis-<page> "public", and a page whose transcription holds a copied passage ([[quoted passage:
SOURCE; ..]]) without his decision quoted-<page> "post". release/facsimile/rulings.json holds his
standing rulings, which give both decisions wherever the --db export records no choice (and with no
export), so a page is held only where the Studio records another choice for it, or the file is
absent. `quoted` lists the pages holding copied passages, in notebook order, with the sources
named and the author's decision, for him to rule on in one sitting; it decides nothing.

`judgement` copies the form and mode the author recorded in the Studio (decisions `form-<page>` and
`mode-<page>`, #410) into release/facsimile/judgement.json as `by: author` entries, so the record
can be committed. Dry run by default (prints what would change); --write writes the file. It only
adds or replaces the author's entries; nothing in the file is removed.

`queue --rebuild-queue` rebuilds every package already in the queue that is not yet posted,
in place, with its own page and date (after a change to this tool or its inputs). A posted
package (POSTED in its folder, or its page in posted.json) is never touched.

A page counts as posted (and the queue moves past it) when release/facsimile/posted.json
names it, or when its package folder holds a file named POSTED. `posted` writes those
markers (or one page and date the author gave) into posted.json. When nothing was posted
the schedule slips: `queue` moves the unposted packages it no longer slates to
<out-root>/_superseded/<start>/, so each page has one dated folder. A later rebuild
of a page already in posted.json is moved the same way: its folder date is after
the page's first posting day, it has no POSTED marker, and it is not the folder
recorded under packages.<page>.dir. A POSTED folder, that recorded folder, and a
package dated on or before the posting day stay where they are.

`withdraw`, `repost` and `redate` append a dated record to the `changes` list of posted.json
(tools/release_list.py, #293): a page taken down, put up again, or a posting whose day was
recorded wrongly. Nothing already recorded is rewritten. A withdrawn page stays out of the
queue until its re-post is recorded; `history` prints every step of the list.

What went up (#412): `posted --page P --date D --caption-file FILE` keeps the as-posted caption's
sha256 and its card field values (the `key  value` lines, as `domain.key`) under posted.json
`packages.<page>.caption`; a sweep of POSTED markers keeps the same from each package's caption.txt.
A caption already recorded is never replaced. `drift` builds each posted page's card again in a
temporary folder and lists the fields whose value differs from what was posted, or says that no
as-posted caption is recorded. It is a report: exit 0, or 1 with --strict when any field differs. It
never rebuilds a posted package and never writes posted.json.

The posting log (tools/posting_log.py): `report` prints what was posted on which day, the
next two weeks slot by slot and the gaps; `dashboard` writes the same as a private HTML page
with thumbnails (default <out-root>/dashboard.html); `check` exits 2 when two packages are
slated for the same slot or a posted package was rebuilt. A folder marked POSTED, or a page
in posted.json, is never rebuilt: `page` and build() refuse it.

A package (default folder release/posts/<date>/vf-NNNN/, git-ignored), in the look the author
approved for launch (#253, 2026-12-01): one image per page, no halves and no card slides.
    vf-NNNN_01.jpg      the one slide, 1080 x 1350: the full page on flat mid grey
                        rgb(128,128,128) with a soft natural shadow, no coloured shadow or sliver
    caption.txt         one plain opening line, then the catalogue card as text (every domain;
                        an optional field only where it is set), then the five tags
    alt.txt             one line, generated from the metadata alone
    tags.txt            the five tags, one per line, derived from the record
    card.json           the card record: the displayed domains, then `record`, the
                        computed fields (tools/card_fields.py), each with its provenance
    gate.txt            the four-line lighter-gate report
    limits.txt          the platform-limits report (#278): slide size, scale, caption
                        length, tag and slide counts, alt text, metadata
    manifest.json       sha256 of every file, the inputs' sha256, the Pillow version

Treatment 9 (blurred inverted backdrop, coloured offset shadows, half-page and card slides; colours
from release/facsimile/palette.json, #249) is kept for the option tools (media_options.py,
palette_options.py, sharpness_options.py); the post itself no longer uses it.

Deterministic: the same inputs, --date and Pillow version give the same bytes. The
date is an input, never the clock. The slide artwork is the repository's own page
scan (site/img/p/<page>.jpg); it is never shown above its true size. Every card value is
metadata, a measurement, a fixed set value from release/facsimile/set-C.json, an author-confirmed
link (release/facsimile/related.json), a judgement field (release/facsimile/judgement.json) or
the name of a copied passage's source as transcribed (never its words): no line of
the poem appears on a card, in the caption, in the alt text or in any log. Counts are of the author's own text (tools/prosody.py, #253).

Exit codes: 0 built (gate result in gate.txt, limits in limits.txt; the queue skips a
page that fails either), 2 the page failed the lighter gate or a platform limit (page and
limits commands; each failing limit is printed as `limits FAIL  name: detail`), 64 usage error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import string
import sys
import tempfile
import textwrap
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

import PIL
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_public  # noqa: E402
import card_fields  # noqa: E402
import date_range  # noqa: E402
import facsimile_gate as gate  # noqa: E402
import permanent_ids  # noqa: E402
import posting_log  # noqa: E402
import release_list  # noqa: E402
from posting_log import DAY_DIR, VF_DIR, _iso_day, _manifest, _package_dirs  # noqa: E402,F401
import prosody  # noqa: E402
import tag_set  # noqa: E402

TOOL_VERSION = "facsimile-post/5"
FONT = ROOT / "tools" / "fonts" / "DejaVuSansMono.ttf"
SET_FILE = ROOT / "release" / "facsimile" / "set-C.json"
POSTED_FILE = ROOT / "release" / "facsimile" / "posted.json"
PALETTE_FILE = ROOT / "release" / "facsimile" / "palette.json"
PALETTE_SCHEMA = "versforms.facsimile-palette.v1"
JUDGEMENT_FILE = ROOT / "release" / "facsimile" / "judgement.json"
JUDGEMENT_SCHEMA = "versforms.judgement.v1"
JUDGEMENT_FIELDS = ("form", "mode")
JUDGES = ("author", "readers")
# The Studio's form and mode fields (#410): decisions form-<page> and mode-<page>, {"choice": text, "by": "author"}.
STUDIO_JUDGEMENT_KEY = re.compile(r"^(form|mode)-(.+)$")
JUDGEMENT_PROVENANCE = "release/facsimile/judgement.json (author, readers, or null)"
RELATED_FILE = ROOT / "release" / "facsimile" / "related.json"
RELATED_SCHEMA = "versforms.related.v1"
# Drawings and layout the counts do not say, per permanent page id; the alt text carries them (#207).
VISUAL_FILE = ROOT / "release" / "facsimile" / "visual.json"
VISUAL_SCHEMA = "versforms.facsimile-visual.v1"
# The author's standing rulings for every page (facsimile_gate.load_rulings).
RULINGS_FILE = ROOT / "release" / "facsimile" / "rulings.json"
# A page holding a copied passage is held unless the author's decision quoted-<page> is "post" (#409): his
# Studio choice, else his standing ruling (RULINGS_FILE).
QUOTED_DECISION = "quoted-{page}"
QUOTED_CLEAR = "post"

# The post (#253, 2026-12-01): one 1080 x 1350 image, the full page on flat mid grey with a soft
# natural shadow (a blurred dark copy of the page's rectangle, a little below it).
POST_W, POST_H = 1080, 1350
POST_MARGIN = 90
POST_GREY = (128, 128, 128)
SHADOW_OFFSET = (0, 10)     # px right, px down
SHADOW_BLUR = 18            # Gaussian radius, px
SHADOW_OPACITY = 0.45       # of black, at the shadow's core
TAG_COUNT = 5

# Treatment 9, as specified in the 2026-11-29 record (#207, "Specifications reached", v6), on the
# square canvas: kept for the option tools; the post uses the 1080 x 1350 grey look above.
W = H = 1080
MARGIN = 90
PANEL_BG, INK, NUM_INK = (14, 14, 14), (240, 240, 240), (110, 110, 110)
PAD, FONT_PX, STEP = 60, 29, 46
KEY_COL, VAL_COL, WRAP = 3, 19, 25   # in character cells: row number, key, value (wrapped at WRAP)
BACKDROP_DIM, BACKDROP_BLUR = 0.55, 6
JPEG = dict(quality=92, subsampling=0, optimize=False, progressive=False)
INK_THRESHOLD = 120
SYLLABLE_BASIS = "CMU, else vowel groups"   # tools/prosody.py: dictionary first, vowel groups for a word it lacks
DOMAINS = ("object", "time", "scan", "text", "prosody", "planets", "state")
OUTPUT_NAMES = ("caption.txt", "alt.txt", "tags.txt", "card.json", "gate.txt", "limits.txt", "manifest.json")
# Every field the card carries, per domain, in card order. build_card() writes exactly these
# (a test holds it to that); tools/public_audit.py refuses a card with any other field.
# The computed record (tools/card_fields.py) is shown in the same layout: about ten fields a card,
# one fact a line, unknowns as null (issue #248, following #207).
CARD_FIELDS = {
    "object": ("domain", "id", "source", "locus", "class", "medium", "frame.page", "frame.spread", "original", "fixity"),
    "time": ("domain", "written", "written.basis", "written.place", "earliest", "earliest.basis", "latest",
             "latest.basis", "precision", "weather", "entered"),
    "scan": ("domain", "date", "time", "zone", "precision", "basis", "device", "resolution", "embedded"),
    "text": ("domain", "genre", "related", "quoted", "stanzas", "lines", "words", "characters", "ink.cover"),
    "prosody": ("domain", "form", "shape", "syllables", "syllables.total", "syllables.basis", "per.stanza", "metre",
                "confidence", "mode", "mean"),
    "planets": ("domain", "event", "sun", "moon", "moon.lit", "mercury", "venus", "mars", "jupiter", "saturn",
                "uranus", "neptune"),
    "state": ("domain", "rev", "rev.date", "confirmed", "open"),
}
# Shown in the caption only where set (#253: "form shown only where set"; the quoted line names
# copied passages, so a page without one has none). card.json carries them always, null when unset.
OPTIONAL_FIELDS = {("text", "quoted"), ("prosody", "form")}
BODIES = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune")


# The author's music project is a different work (#4): no package file may name it. The pattern
# comes from tools/build_public.py, so the public build, post_poem.py and this tool share one spelling.
NAME_FORMS = tuple(build_public.OLD_NAME.encode(enc) for enc in ("ascii", "utf-16-be", "utf-16-le"))


def names_music_project(data: bytes | str) -> bool:
    """True when data carries the music project's name in any letter case (UTF-8/ASCII, UTF-16BE, UTF-16LE).

    Text is also checked after Unicode compatibility folding, so full-width or styled letters count."""
    if isinstance(data, str):
        text = data
        data = data.encode("utf-8")
    else:
        text = bytes(data).decode("utf-8", errors="ignore")
    if build_public.OLD_NAME_RE.search(unicodedata.normalize("NFKC", text).replace("\u200b", "")):
        return True
    low = bytes(data).lower()
    return any(f in low for f in NAME_FORMS)


class Refused(Exception):
    pass


# ------------------------------------------------------------------ colour system (#207 Look, #249)

def _rgb(x, where: str) -> tuple[int, int, int]:
    if (not isinstance(x, (list, tuple)) or len(x) != 3
            or not all(isinstance(c, int) and not isinstance(c, bool) and 0 <= c <= 255 for c in x)):
        raise Refused(f"palette: {where} is not [r, g, b] with 0..255 integers")
    return tuple(x)


def _offset(x, where: str) -> int:
    if not isinstance(x, int) or isinstance(x, bool) or not 0 < x <= 64:
        raise Refused(f"palette: {where} is not a whole number of pixels from 1 to 64")
    return x


def _subset(doc: dict, where: str) -> dict:
    if not isinstance(doc, dict):
        raise Refused(f"palette: {where} is missing")
    if doc.get("sliver_rule") != "by_position":
        raise Refused(f"palette: {where}.sliver_rule must be by_position")
    slivers = doc.get("slivers")
    if not isinstance(slivers, list) or not slivers:
        raise Refused(f"palette: {where}.slivers is empty")
    out = {"offset": _offset(doc.get("offset"), f"{where}.offset"),
           "sliver_offset": _offset(doc.get("sliver_offset"), f"{where}.sliver_offset"),
           "slivers": [_rgb(c, f"{where}.slivers[{i}]") for i, c in enumerate(slivers)]}
    if out["sliver_offset"] >= out["offset"]:
        raise Refused(f"palette: {where}.sliver_offset must be smaller than {where}.offset (the sliver sits "
                      "inside the shared colour)")
    return out


def load_palette(path: Path = PALETTE_FILE) -> dict:
    """The colour system as data (release/facsimile/palette.json), checked and normalised to tuples.

    Returns {"page": {frame, offset, subset}, "card": {background, frame, subset, options}}, where a
    subset is {offset, sliver_offset, slivers}. Refused when a colour, offset or rule is malformed, or when
    card_set.options is not an object whose background and frame lists are non-empty and include the default."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"palette: cannot read {Path(path).name}: {e}")
    if not isinstance(doc, dict) or doc.get("schema") != PALETTE_SCHEMA:
        raise Refused(f"palette: schema is not {PALETTE_SCHEMA}")
    ps, cs = doc.get("page_set"), doc.get("card_set")
    if not isinstance(ps, dict) or not isinstance(cs, dict):
        raise Refused("palette: page_set and card_set are both required")
    if not isinstance(cs.get("options"), dict):
        raise Refused("palette: card_set.options is not an object")
    options = {}
    for kind in ("background", "frame"):
        rows = cs["options"].get(kind)
        if not isinstance(rows, list):
            raise Refused(f"palette: card_set.options.{kind} is not a list")
        if not rows:
            raise Refused(f"palette: card_set.options.{kind} is empty (it lists the default and its alternatives)")
        seen = set()
        options[kind] = []
        for i, r in enumerate(rows):
            if not isinstance(r, dict) or not isinstance(r.get("label"), str) or not r["label"].strip():
                raise Refused(f"palette: card_set.options.{kind}[{i}] has no label")
            if r["label"] in seen:
                raise Refused(f"palette: card_set.options.{kind} repeats the label {r['label']!r}")
            seen.add(r["label"])
            options[kind].append({"label": r["label"], "rgb": _rgb(r.get("rgb"), f"card_set.options.{kind}[{i}]")})
    pal = {
        "page": {"frame": _rgb(ps.get("frame"), "page_set.frame"), "offset": _offset(ps.get("offset"), "page_set.offset"),
                 "subset": _subset(ps.get("subset"), "page_set.subset")},
        "card": {"background": _rgb(cs.get("background"), "card_set.background"),
                 "frame": _rgb(cs.get("frame"), "card_set.frame"),
                 "subset": _subset(cs.get("subset"), "card_set.subset"), "options": options},
    }
    for kind, default in (("background", pal["card"]["background"]), ("frame", pal["card"]["frame"])):
        if default not in [o["rgb"] for o in options[kind]]:
            raise Refused(f"palette: card_set.options.{kind} does not include the default {list(default)}")
    if len(pal["card"]["subset"]["slivers"]) < len(DOMAINS):
        raise Refused(f"palette: card_set.subset.slivers needs one per card ({len(DOMAINS)})")
    return pal


def sliver_for(subset: dict, n: int) -> tuple[int, int, int]:
    """The `by_position` rule: the n-th subset slide (1-based, in slide order) takes slivers[(n - 1) mod len]."""
    if not isinstance(n, int) or n < 1:
        raise ValueError("subset slides are numbered from 1")
    return subset["slivers"][(n - 1) % len(subset["slivers"])]


def frame_spec(pal: dict, which: str, n: int | None = None) -> dict:
    """How one slide is framed: {colour, offset, sliver, sliver_offset}.

    which is "page" or "card". n is None for the whole artifact (the full page: the shared colour
    only) and 1, 2, ... for a subset slide (a half of the page, a card of the card set), which gets
    the larger offset and its sliver by position. Every card is a subset of the card set."""
    s = pal[which]
    if n is None:
        if which == "card":
            raise ValueError("every card slide is a subset of the card set: give its position")
        return {"colour": s["frame"], "offset": s["offset"], "sliver": None, "sliver_offset": None}
    sub = s["subset"]
    return {"colour": s["frame"], "offset": sub["offset"], "sliver": sliver_for(sub, n),
            "sliver_offset": sub["sliver_offset"]}


_DEFAULT_PALETTE: dict | None = None


def default_palette() -> dict:
    """The repository's palette file, read on first use (importing this module never reads it, so a
    partial tree that carries the tools but not release/facsimile/ can still import it)."""
    global _DEFAULT_PALETTE
    if _DEFAULT_PALETTE is None:
        _DEFAULT_PALETTE = load_palette(PALETTE_FILE)
    return _DEFAULT_PALETTE


# The defaults as module constants, for the tools that draw in treatment 9's colours
# (media_options.py, sharpness_options.py): fp.PALETTE, fp.RED, fp.HALF_SLIVERS (top half, bottom
# half), fp.CYAN, fp.CARD_SLIVERS (one per card, domain order), fp.CARD_BG. They follow the palette file.
_PALETTE_CONSTANTS = {
    "PALETTE": lambda p: p,
    "RED": lambda p: p["page"]["frame"],
    "HALF_SLIVERS": lambda p: [sliver_for(p["page"]["subset"], n) for n in (1, 2)],
    "CYAN": lambda p: p["card"]["frame"],
    "CARD_SLIVERS": lambda p: [sliver_for(p["card"]["subset"], n) for n in range(1, len(DOMAINS) + 1)],
    "CARD_BG": lambda p: p["card"]["background"],
}


def __getattr__(name: str):
    if name in _PALETTE_CONSTANTS:
        return _PALETTE_CONSTANTS[name](default_palette())
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# ------------------------------------------------------------------ inputs

def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Inputs:
    def __init__(self, root: Path = ROOT, db_dir: Path | None = None):
        self.root = Path(root)
        self.canon_path = self.root / "source" / "canonical.json"
        self.review_path = self.root / "studio" / "data" / "review.json"
        self.canon = json.loads(self.canon_path.read_text())
        self.review = json.loads(self.review_path.read_text())
        self.set = json.loads((self.root / "release" / "facsimile" / SET_FILE.name).read_text())
        self.palette_path = self.root / "release" / "facsimile" / PALETTE_FILE.name
        self.palette = load_palette(self.palette_path)
        self.tags_path = self.root / "release" / "facsimile" / tag_set.VOCAB_FILE.name
        self.tag_vocab = tag_set.load_vocab(self.tags_path)
        self.judgement_path = self.root / "release" / "facsimile" / JUDGEMENT_FILE.name
        self.judgement = load_judgement(self.judgement_path)
        self.related_path = self.root / "release" / "facsimile" / RELATED_FILE.name
        self.related = load_related(self.related_path)
        self.visual_path = self.root / "release" / "facsimile" / VISUAL_FILE.name
        self.visuals = load_visuals(self.visual_path)
        self.weather_path = self.root / "release" / "facsimile" / card_fields.WEATHER_CACHE.name
        self.weather = card_fields.load_cache(self.weather_path)
        self.chronology_path = self.root / "source" / card_fields.CHRONOLOGY.name
        self.dates_path = self.root / date_range.OUT
        self.dates = date_range.load(self.root)  # the one computed range of every piece (#284)
        self.order = list(self.canon["order"]["pages"])
        self.pages = {p["id"]: p for p in self.canon["pages"]}
        self.blocks = {b["id"]: b for b in self.canon["blocks"]}
        self.lines = {l["id"]: l for l in self.canon["lines"]}
        self.flagged = {f["page"] for f in self.review.get("flagged", [])}
        self.items = self.review["items"]
        spreads = []
        for pid in self.order:
            k = ((self.pages[pid].get("reader") or {}).get("sp") or {}).get("k")
            if k not in spreads:
                spreads.append(k)
        self.spreads = spreads
        self._page_ids = None
        self.db_dir = db_dir
        self.studio_judgement = {}
        if db_dir is not None:
            self.db = load_export(Path(db_dir))
            self.reviews = self.db.get("reviews", {})
            # The author's form and mode from the Studio (#410) take precedence over judgement.json for that field.
            self.studio_judgement = studio_judgement(self.db.get("decisions", {}), self.pages)
            for pid, fields in self.studio_judgement.items():
                self.judgement = {**self.judgement, pid: {**self.judgement.get(pid, {}), **fields}}
        else:
            self.db = {"release": {}, "decisions": {}, "reviews": {}}
            self.reviews = dict(self.canon.get("reviews", {}).get("current", {}))
        # The author's standing rulings stand in for the decision wherever the export records no choice.
        self.rulings_path = self.root / "release" / "facsimile" / RULINGS_FILE.name
        try:
            rulings = gate.load_rulings(self.rulings_path)
        except ValueError as e:
            raise Refused(str(e)) from None
        if rulings:
            quoted = [pid for pid in self.order if quoted_on(self, pid)]
            self.db = {**self.db, "decisions": gate.with_rulings(
                self.db.get("decisions", {}), rulings, {"flagged_all": sorted(self.flagged), "quoted_all": quoted},
                self.review.get("flagged", []))}

    def vf(self, page_id: str) -> str:
        """The page's permanent identifier (site/data/ids.json), printed as the card's id."""
        if self._page_ids is None:
            reg = permanent_ids.load(self.root, permanent_ids.REGISTRY) or {}
            self._page_ids = {e["native"]: i for i, e in (reg.get("ids") or {}).items()
                              if e.get("kind") == "page" and not e.get("forward")}
        if page_id not in self._page_ids:
            raise Refused(f"page {page_id} has no permanent identifier; run python3 tools/permanent_ids.py --write")
        return self._page_ids[page_id]

    def vf_provenance(self) -> str:
        return f"permanent identifier: {permanent_ids.REGISTRY} (page entry, scheme vf-1)"

    def scan_path(self, page_id: str) -> Path:
        return self.root / "site" / "img" / "p" / f"{page_id}.jpg"

    def items_on(self, page_id: str) -> list[dict]:
        return [it for it in self.items if any(v["page"] == page_id for v in it["versions"])]


def load_judgement(path: Path = JUDGEMENT_FILE) -> dict:
    """{page: {field: {"value": text, "by": "author" | "readers"[, "count": n]}}} from release/facsimile/judgement.json.
    A missing file means every judgement field is null. Refused when malformed."""
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Refused(f"judgement: cannot read {path.name}: {e}")
    if not isinstance(doc, dict) or doc.get("schema") != JUDGEMENT_SCHEMA:
        raise Refused(f"judgement: schema is not {JUDGEMENT_SCHEMA}")
    pages = doc.get("pages")
    if not isinstance(pages, dict):
        raise Refused("judgement: pages is not an object")
    out = {}
    for pid, fields in pages.items():
        if not isinstance(fields, dict):
            raise Refused(f"judgement: {pid} is not an object")
        for name, e in fields.items():
            if name not in JUDGEMENT_FIELDS:
                raise Refused(f"judgement: {pid}.{name} is not a judgement field ({', '.join(JUDGEMENT_FIELDS)})")
            if e is None:
                continue
            # readers' entries also carry how many readers assigned the value (tools/reader_judgements.py, #421)
            keys = {"value", "by", "count"} if isinstance(e, dict) and e.get("by") == "readers" and "count" in e \
                else {"value", "by"}
            if (not isinstance(e, dict) or set(e) != keys or not isinstance(e["value"], str)
                    or not e["value"].strip() or e["by"] not in JUDGES
                    or ("count" in keys and (not isinstance(e["count"], int) or isinstance(e["count"], bool)
                                             or e["count"] < 1))):
                raise Refused(f"judgement: {pid}.{name} must be null or {{value: text, by: author|readers}}"
                              f" (readers may add count: a whole number of at least 1)")
            out.setdefault(pid, {})[name] = {"value": e["value"].strip(), "by": e["by"],
                                             **({"count": e["count"]} if "count" in keys else {})}
    return out


def studio_judgement(decisions: dict, pages) -> dict:
    """{page: {field: {"value": text, "by": "author"}}} from the Studio's decisions form-<page> and
    mode-<page> (#410). A key whose page is not in the notebook is not one of these and is skipped; an
    empty choice means null. Refused when a document is not {"choice": text, "by": "author"}."""
    out: dict[str, dict] = {}
    for key in sorted(decisions or {}):
        m = STUDIO_JUDGEMENT_KEY.match(key)
        if not m or m.group(2) not in pages:
            continue
        doc = decisions[key]
        if not isinstance(doc, dict) or not isinstance(doc.get("choice"), str) or doc.get("by") != "author":
            raise Refused(f"export: decision {key} must be {{choice: text, by: author}}")
        value = doc["choice"].strip()
        if value:
            out.setdefault(m.group(2), {})[m.group(1)] = {"value": value, "by": "author"}
    return out


def judgement_from_export(inp, path: Path = JUDGEMENT_FILE) -> tuple[dict, list[str]]:
    """judgement.json with the author's Studio entries (inp.studio_judgement) written in, and one line per
    change. Every other entry, and the file's other keys, are kept as they are."""
    path = Path(path)
    if path.is_file():
        load_judgement(path)  # refuse a malformed file before touching it
        doc = json.loads(path.read_text(encoding="utf-8"))
    else:
        doc = {"schema": JUDGEMENT_SCHEMA, "fields": list(JUDGEMENT_FIELDS), "pages": {}}
    pages = doc["pages"]
    changes = []
    for pid in [p for p in inp.order if p in inp.studio_judgement]:
        for name in JUDGEMENT_FIELDS:
            new = inp.studio_judgement[pid].get(name)
            if new is None:
                continue
            old = (pages.get(pid) or {}).get(name)
            if old == new:
                continue
            changes.append(f"{pid}  {name}  {'set' if old is None else 'replaced (was by ' + str(old.get('by')) + ')'}  by author")
            pages.setdefault(pid, {})[name] = dict(new)
    order = {p: i for i, p in enumerate(inp.order)}
    doc["pages"] = {p: {f: pages[p][f] for f in JUDGEMENT_FIELDS if f in pages[p]}
                    for p in sorted(pages, key=lambda p: (order.get(p, len(order)), p))}
    return doc, changes


def judgement_command(args) -> int:
    """judgement --db EXPORT [--write]: the author's Studio form and mode into judgement.json (#410)."""
    try:
        inp = Inputs(ROOT, args.db)
        doc, changes = judgement_from_export(inp, inp.judgement_path)
    except (Refused, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    for c in changes:
        print(c)
    if not changes:
        print("nothing to record: judgement.json already holds every form and mode in the export")
        return 0
    if not args.write:
        print(f"dry run: {len(changes)} change(s); --write to record them in release/facsimile/{JUDGEMENT_FILE.name}")
        return 0
    tmp = inp.judgement_path.with_name(inp.judgement_path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, inp.judgement_path)
    print(f"wrote {len(changes)} change(s) to release/facsimile/{JUDGEMENT_FILE.name}")
    return 0


def load_related(path: Path = RELATED_FILE) -> dict:
    """{page: sorted pages the author confirmed as related} from release/facsimile/related.json.
    A missing file means no confirmed links. Refused when malformed."""
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Refused(f"related: cannot read {path.name}: {e}")
    if not isinstance(doc, dict) or doc.get("schema") != RELATED_SCHEMA or not isinstance(doc.get("confirmed"), list):
        raise Refused(f"related: schema is not {RELATED_SCHEMA} with a confirmed list")
    out: dict[str, set] = {}
    for i, e in enumerate(doc["confirmed"]):
        pages = e.get("pages") if isinstance(e, dict) else None
        if (not isinstance(pages, list) or len(pages) < 2 or not all(isinstance(x, str) and x for x in pages)
                or len(set(pages)) != len(pages) or e.get("by") != "author"):
            raise Refused(f"related: confirmed[{i}] needs two or more distinct pages and by: author")
        for a in pages:
            out.setdefault(a, set()).update(x for x in pages if x != a)
    return {k: sorted(v) for k, v in out.items()}


def judged(inp, page_id: str, name: str) -> dict | None:
    return (inp.judgement.get(page_id) or {}).get(name)


def tags_for(set_doc: dict, card: dict) -> list[str]:
    """The five tags, derived from the record (#253): the set's base tags, then form_set where the
    author set the page's form (card.json record.judgement.form.by == author), else form_unset."""
    t = set_doc.get("tags")
    if not isinstance(t, dict) or not isinstance(t.get("base"), list):
        raise Refused("set: tags must be {base, form_set, form_unset}")
    form = (((card.get("record") or {}).get("judgement") or {}).get("form") or {}).get("value") or {}
    tags = list(t["base"]) + [t["form_set"] if form.get("by") == "author" else t["form_unset"]]
    if len(tags) != TAG_COUNT or len(set(tags)) != TAG_COUNT:
        raise Refused(f"set: the derived tags are not {TAG_COUNT} distinct tags: {tags}")
    return tags


def load_export(path: Path) -> dict:
    """The Studio export (COLLECTION/ID.json). post_poem's loader, so the same checks refuse a damaged one."""
    import post_poem
    try:
        return post_poem.load_db(path)
    except post_poem.Stop as e:
        raise Refused(f"export: {e}")


# ------------------------------------------------------------------ measurements

def line_text(inp: Inputs, line: dict) -> tuple[str, str]:
    """(text, status) for a line: the author's correction when there is one, else the machine reading."""
    return prosody.line_text(inp.reviews, line)


def page_blocks(inp: Inputs, page_id: str) -> list[list[dict]]:
    return prosody.page_blocks(inp.canon, page_id)


def quoted_on(inp: Inputs, page_id: str) -> list[str]:
    """The sources of the page's copied passages ([[quoted passage: SOURCE; ..]]), never the words."""
    return prosody.page_quoted_sources(inp.canon, inp.reviews, page_id)


def quoted_passages(inp: Inputs, page_id: str) -> list[dict]:
    """Each copied-passage marker with its source and source-line geometry.

    Coordinates are the canonical line ids (page-block-line), the ones the Studio uses.  A missing
    box is explicit rather than inferred: only source geometry may define a crop.
    """
    out = []
    for lines in page_blocks(inp, page_id):
        for ln in lines:
            text, _ = line_text(inp, ln)
            for match in re.finditer(r"\[\[quoted passage:\s*([^\]]*?)\s*\]\]", text):
                source = match.group(1).split(";", 1)[0].strip()
                if source:
                    out.append({"source": source, "line": ln["id"], "box": line_box(ln)})
    return out


def line_box(ln: dict) -> list[float] | None:
    """The line's source geometry ([x0, y0, x1, y1] on the page, 0..1) from the canonical record, or None."""
    geo = ln.get("geometry") or {}
    box = geo.get("studioBox") if geo.get("status", "available") == "available" else None
    if not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box)):
        return None
    return [float(v) for v in box]


def quoted_choice(inp: Inputs, page_id: str) -> str | None:
    """The author's decision quoted-<page> (its choice): the Studio's, else his standing ruling, else None."""
    doc = inp.db.get("decisions", {}).get(QUOTED_DECISION.format(page=page_id)) or {}
    choice = doc.get("choice") if isinstance(doc, dict) else None
    return choice if isinstance(choice, str) else None


def by_ruling(inp: Inputs, key: str) -> bool:
    """True when the decision under key comes from the standing ruling, not from a Studio record."""
    doc = inp.db.get("decisions", {}).get(key)
    return isinstance(doc, dict) and doc.get("by") == "ruling"


def quoted_hold(inp: Inputs, page_id: str) -> list[str] | None:
    """The page's copied-passage sources when it is held for them; None when nothing holds it.

    A page holding a copied passage is held from the queue and the hand-off batch unless the author's
    decision quoted-<page> is exactly "post" (#409). A choice the Studio records wins; with none, his
    standing ruling (release/facsimile/rulings.json) gives "post"."""
    src = quoted_on(inp, page_id)
    if not src or quoted_choice(inp, page_id) == QUOTED_CLEAR:
        return None
    return src


def quoted_reason(sources: list[str]) -> str:
    return "copied passage, held until the author clears it (" + " · ".join(sources) + ")"


def quoted_pages(inp: Inputs) -> list[dict]:
    """Every page holding a copied passage, in notebook order: n (place in the order), page, id,
    sources, flagged, the author's decision (or None) and whether the page is held."""
    out = []
    for i, pid in enumerate(inp.order):
        passages = quoted_passages(inp, pid)
        if passages:
            src = list(dict.fromkeys(p["source"] for p in passages))
            out.append({"n": i + 1, "page": pid, "id": inp.vf(pid), "sources": src, "flagged": pid in inp.flagged,
                        "passages": passages, "decision": quoted_choice(inp, pid),
                        "ruling": by_ruling(inp, QUOTED_DECISION.format(page=pid)),
                        "held": quoted_hold(inp, pid) is not None})
    return out


def page_prosody(inp: Inputs, page_id: str) -> dict:
    """The page's measurements from source/prosody/<page>.json (tools/prosody.py), refused when stale."""
    try:
        return prosody.for_page(inp.root, inp.canon, inp.reviews, page_id)
    except prosody.Refused as e:
        raise Refused(str(e))


def ink_cover(img: Image.Image) -> float:
    hist = img.convert("L").histogram()
    return sum(hist[:INK_THRESHOLD]) / float(img.width * img.height)


def cut_fraction(blocks: list[list[dict]]) -> float | None:
    """The stanza gap nearest the middle of the page, as a fraction of the height (None: no halves)."""
    spans = []
    for ls in blocks:
        boxes = [l["geometry"]["studioBox"] for l in ls if (l.get("geometry") or {}).get("studioBox")]
        if boxes:
            spans.append((min(b[1] for b in boxes), max(b[3] for b in boxes)))
    spans.sort()
    gaps = [((a[1] + b[0]) / 2.0) for a, b in zip(spans, spans[1:]) if b[0] >= a[1]]
    if not gaps:
        return None
    return min(gaps, key=lambda g: (abs(g - 0.5), g))


# ------------------------------------------------------------------ the card

def _null(x) -> str:
    return "null" if x is None or x == "" else str(x)


def evidence_label(items) -> str | None:
    """A date bound's evidence, short enough for one card field; the full text stays in the record."""
    labels = []
    for e in items or []:
        m = re.match(r"^source/chronology\.json (\S+) (\S+) ", e)
        if m:
            labels.append(f"chronology {m.group(1)} {m.group(2)}")
        elif e.startswith("set estimate"):
            labels.append("set estimate")
        else:
            labels.append(e.split(" (")[0])
    if not labels:
        return None
    return labels[0] + (f" +{len(labels) - 1}" if len(labels) > 1 else "")


def weather_label(w: dict) -> str | None:
    v = w.get("value")
    if not isinstance(v, dict):
        return None
    parts = []
    if v.get("temperature_2m_max") is not None or v.get("temperature_2m_min") is not None:
        parts.append(f"{_null(v.get('temperature_2m_min'))}..{_null(v.get('temperature_2m_max'))} °C")
    if v.get("precipitation_sum") is not None:
        parts.append(f"{v['precipitation_sum']} mm")
    if v.get("wind_speed_10m_max") is not None:
        parts.append(f"wind {v['wind_speed_10m_max']} km/h")
    if v.get("weather_code") is not None:
        parts.append(f"WMO {v['weather_code']}")
    return " · ".join(parts) or None


def body_label(b: dict) -> str:
    return f"{b['sign']} {b['degree_in_sign']:.2f}° ±{b['uncertainty']:.2f}°"


def record_rows(record: dict, entered) -> dict:
    """The displayed rows drawn from the computed record: time (date of writing), scan, prosody, planets."""
    de, sc, pr = record["date_estimate"], record["scan"], record["prosody"]
    val = lambda f: None if f["value"] == card_fields.UNKNOWN else f["value"]  # noqa: E731
    rows = {
        "time": [("earliest", val(de["earliest"])), ("earliest.basis", evidence_label(val(de["earliest_evidence"]))),
                 ("latest", val(de["latest"])), ("latest.basis", evidence_label(val(de["latest_evidence"]))),
                 ("precision", val(de["precision"])), ("weather", weather_label(record["weather"])),
                 ("entered", entered)],
        "scan": [("domain", "scan"), ("date", val(sc["date"])), ("time", val(sc["clock_time"])),
                 ("zone", val(sc["time_zone"])), ("precision", val(sc["precision"])), ("basis", val(sc["basis"])),
                 ("device", val(sc["device"])), ("resolution", val(sc["resolution"])),
                 ("embedded", val(sc["embedded_metadata"]))],
    }
    per_line = val(pr["syllables_per_line"]) or []
    shape, metre = val(pr["stanza_shape"]) or {}, val(pr["metre"]) or {}
    lps = shape.get("lines_per_stanza") or []
    syl = "".join("[" + ",".join(str(n) for n in st) + "]" for st in per_line)
    rows["prosody"] = [
        ("domain", "prosody"),
        ("shape", " ".join(x for x in (shape.get("kind"), " ".join(str(n) for n in lps)) if x) or None),
        ("syllables", syl or None), ("syllables.total", val(pr["syllables_total"]) if syl else None),
        ("syllables.basis", SYLLABLE_BASIS if syl else None),
        ("per.stanza", " ".join(str(n) for n in val(pr["syllables_per_stanza"]) or []) or None),
        ("metre", " ".join(x for x in (metre.get("guess"), metre.get("length")) if x) or None),
        ("confidence", "%.3f" % metre["confidence"] if metre.get("mode") is not None else None),
        ("mode", None if metre.get("mode") is None else
         f"{metre['mode']} syl · {round(100 * metre['share'])}% within 1"),
        ("mean", None if metre.get("mean") is None else f"{metre['mean']} ± {metre['spread']}"),
    ]
    planets = record["planets"]
    event = "written" if isinstance(planets.get("written", {}).get("value"), dict) else "scanned"
    chart = (planets.get(event) or {}).get("value")
    if isinstance(chart, dict):
        bodies = chart["bodies"]
        rows["planets"] = [("domain", "planets"), ("event", f"{event} {chart['stamp']}")]
        for name in BODIES:
            rows["planets"].append((name.lower(), body_label(bodies[name])))
            if name == "Moon":
                rows["planets"].append(("moon.lit", "%d%%" % round(100 * chart["moon_illuminated"])))
    else:
        rows["planets"] = [("domain", "planets"), ("event", None)] + [
            (k, None) for k in CARD_FIELDS["planets"][2:]]
    return rows


def build_card(inp: Inputs, page_id: str, date: str, scan_bytes: bytes, img: Image.Image) -> dict:
    """The catalogue card: the displayed domains (CARD_FIELDS, every value text) and `record`, the
    computed fields with their provenance. The displayed time, scan, prosody and planets rows are
    drawn from the record, so the slides, the caption and card.json carry the same values."""
    page = inp.pages[page_id]
    sp = (page.get("reader") or {}).get("sp") or {}
    vf = inp.vf(page_id)
    pros = page_prosody(inp, page_id)
    counts = pros["counts"]
    confirmed = sum(1 for ls in page_blocks(inp, page_id) for ln in ls
                    if line_text(inp, ln)[1] in ("confirmed", "corrected"))
    open_notes = len((page.get("reader") or {}).get("u") or [])
    items = inp.items_on(page_id)
    related = sorted(inp.vf(q) for q in inp.related.get(page_id, []) if q in inp.pages)
    quoted = quoted_on(inp, page_id)
    form = judged(inp, page_id, "form")
    judgement = {name: card_fields.field(judged(inp, page_id, name),
                                         f"Studio decision {name}-{page_id} (author)"
                                         if name in (getattr(inp, "studio_judgement", {}).get(page_id) or {})
                                         else JUDGEMENT_PROVENANCE)
                 for name in JUDGEMENT_FIELDS}
    kinds = sorted({it.get("kind") for it in items if it.get("kind")})
    cb = sp.get("cb")
    frame_page = f"{cb[2] - cb[0]} x {cb[3] - cb[1]} px" if cb and len(cb) == 4 else None
    spread_no = inp.spreads.index(sp.get("k")) + 1 if sp.get("k") in inp.spreads else None
    locus = " · ".join(x for x in (f"p.{inp.order.index(page_id) + 1}", sp.get("s"),
                                     f"spread {spread_no}" if spread_no else None) if x)
    s_obj, s_time = inp.set["object"], inp.set["time"]
    spread_over = inp.set.get("spreads", {}).get(sp.get("k"), {})
    tval = dict(s_time)
    tval.update(spread_over)

    record = card_fields.build_record(
        prosody_doc=pros, tval=tval, set_doc=inp.set, page_range=date_range.page_range(inp.dates, page_id),
        cache=inp.weather, card_keys=[f"{d}.{k}" for d in DOMAINS for k in CARD_FIELDS[d]],
        provenance={"object.id": inp.vf_provenance()})
    record["judgement"] = judgement
    computed = record_rows(record, date)
    form_text = None if form is None else (form["value"] if form["by"] == "author" else f"{form['value']} · readers")
    computed["prosody"].insert(1, ("form", form_text))
    card = {
        "object": [("domain", "object"), ("id", vf), ("source", s_obj.get("source")), ("locus", locus),
                   ("class", s_obj.get("class")), ("medium", s_obj.get("medium")), ("frame.page", frame_page),
                   ("frame.spread", s_obj.get("frame.spread")), ("original", s_obj.get("original")),
                   ("fixity", "sha256:" + sha256_bytes(scan_bytes)[:16])],
        "time": [("domain", "time"), ("written", tval.get("written")), ("written.basis", tval.get("written.basis")),
                 ("written.place", tval.get("written.place"))] + computed["time"],
        "scan": computed["scan"],
        "text": [("domain", "text"),
                 ("genre", " · ".join(kinds) or None), ("related", " ".join(related) or None),
                 ("quoted", " · ".join(quoted) or None),
                 ("stanzas", counts["stanzas"]), ("lines", counts["lines"]), ("words", counts["words"]),
                 ("characters", counts["characters"]),
                 ("ink.cover", "%.1f%%" % (100 * ink_cover(img)))],
        "prosody": computed["prosody"],
        "planets": computed["planets"],
        "state": [("domain", "state"), ("rev", "1"), ("rev.date", date), ("confirmed", f"{confirmed}/{counts['lines']}"),
                  ("open", open_notes)],
    }
    shown = {d: [(k, _null(x)) for k, x in card[d]] for d in DOMAINS}
    for d in DOMAINS:
        if tuple(k for k, _ in shown[d]) != CARD_FIELDS[d]:
            raise AssertionError(f"card domain {d} does not carry CARD_FIELDS")
    shown["record"] = record
    return shown


def card_record(card: dict) -> dict:
    """card.json: the displayed domains, then the computed record (tools/card_fields.py) they draw on."""
    rec = {d: dict(card[d]) for d in DOMAINS}
    rec["record"] = card["record"]
    return rec


def caption_from_files(out_dir: Path, set_doc: dict | None = None) -> str:
    """The caption the card record and tag list on disk call for (what the gate compares caption.txt with)."""
    rec = json.loads((out_dir / "card.json").read_text(encoding="utf-8"))
    tags = (out_dir / "tags.txt").read_text(encoding="utf-8").split()
    if set_doc is None:
        set_doc = json.loads(SET_FILE.read_text(encoding="utf-8"))
    return caption_text({d: list(rec[d].items()) for d in DOMAINS}, tags, set_doc)


class MissingField(Refused):
    """An opening-line template names a card field that has no value for this page."""


def opening_fields(card: dict) -> dict:
    """The card values an opening-line template may use, by placeholder name (#253, #427). Every value is
    a card field or a card field cut at its own separator; nothing is worded here. None where unset.

      class, medium  object.class, object.medium
      form           prosody.form (the author's or the readers' judgement)
      id             object.id, the permanent id (vf-NNNN)
      place          the first part of object.locus ("p.N"): the page's place in the notebook order,
                     the same number as the notebook map's # column
      earliest, latest   time.earliest, time.latest (the computed range, site/data/dates.json)
      range          earliest and latest joined by an en dash, or the one date when they are equal"""
    unset = (None, "", "null")
    obj, pros, tim = dict(card["object"]), dict(card["prosody"]), dict(card["time"])
    v = lambda x: None if x in unset else x  # noqa: E731
    lo, hi = v(tim.get("earliest")), v(tim.get("latest"))
    locus = v(obj.get("locus"))
    return {"class": v(obj.get("class")), "medium": v(obj.get("medium")), "form": v(pros.get("form")),
            "id": v(obj.get("id")), "place": locus.split(" · ")[0] if locus else None,
            "earliest": lo, "latest": hi,
            "range": None if not (lo and hi) else lo if lo == hi else f"{lo}\u2013{hi}"}


def opening_line(card: dict, set_doc: dict, template: str | None = None) -> str:
    """The caption's one plain opening line (#253), filled from card values by the set's template, or by
    `template` when one is given (tools/caption_options.py, #427): a template that names a field this
    page does not have raises MissingField; the empty template gives no opening line."""
    if template is not None:
        fields = opening_fields(card)
        names = [n for _, n, _, _ in string.Formatter().parse(template) if n is not None]
        missing = [n for n in names if fields.get(n) is None]
        if missing:
            raise MissingField("no value for " + ", ".join(missing))
        return template.format(**fields)
    tpl = set_doc.get("caption") or {}
    obj, pros = dict(card["object"]), dict(card["prosody"])
    form = pros.get("form")
    form = None if form in (None, "", "null") else form
    key = "opening_with_form" if form else "opening"
    if not isinstance(tpl.get(key), str):
        raise Refused(f"set: caption.{key} is missing")
    # The set's template may use any opening_fields() placeholder (so an option from
    # tools/caption_options.py adopted there renders as previewed); class, medium and form keep
    # their original values, so the existing templates give the same line as before.
    fields = {**opening_fields(card), "form": form, "class": obj.get("class"), "medium": obj.get("medium")}
    names = [n for _, n, _, _ in string.Formatter().parse(tpl[key]) if n is not None]
    unknown = [n for n in names if n not in fields]
    if unknown:
        raise Refused(f"set: caption.{key} names unknown field(s) {', '.join(unknown)}; "
                      f"known: {', '.join(sorted(fields))}")
    missing = [n for n in names if n not in ("form", "class", "medium") and fields[n] is None]
    if missing:
        raise MissingField(f"set: caption.{key} names {', '.join(missing)}, which this page has no value for")
    return tpl[key].format(**fields)


def shown_rows(card: dict, d: str) -> list[tuple[str, str]]:
    """A domain's rows as the caption shows them: an optional field only where it is set."""
    return [(k, v) for k, v in card[d] if not ((d, k) in OPTIONAL_FIELDS and v in (None, "", "null"))]


def caption_text(card: dict, tags: list[str], set_doc: dict | None = None, opening: str | None = None) -> str:
    """caption.txt: the opening line, the card as text, the tags. `opening` replaces the set's template
    (option sheets only, tools/caption_options.py); an empty opening line, from either, is left out."""
    if set_doc is None:
        set_doc = json.loads(SET_FILE.read_text(encoding="utf-8"))
    first = opening_line(card, set_doc, opening)
    parts = ([first] if first else []) + ["\n".join(f"{k}  {val}" for k, val in shown_rows(card, d))
                                             for d in DOMAINS]
    return "\n\n".join(parts) + "\n\n" + " ".join(tags) + "\n"


# ------------------------------------------------------------------ slides

def _font():
    return ImageFont.truetype(str(FONT), FONT_PX)


BRACKETED = re.compile(r"(?:\[[^\[\]]*\])+")


def _group_pieces(group: str) -> list[str]:
    """A bracketed group cut after its commas into pieces of at most WRAP cells (only for a group
    wider than the value column; one number wider than WRAP is cut by textwrap as a last resort)."""
    out = [""]
    for tok in re.findall(r"[^,]*,|[^,]+$", group):
        if out[-1] and len(out[-1]) + len(tok) > WRAP:
            out.append("")
        out[-1] += tok
    return [w for piece in out for w in (textwrap.wrap(piece, WRAP, break_on_hyphens=False) if len(piece) > WRAP else [piece])]


def wrap_value(val: str) -> list[str]:
    """A value as the lines of the value column, none wider than WRAP cells and nothing dropped:
    "".join of the lines gives back a bracketed value, " ".join a plain one (whitespace collapsed).
    A bracketed value (the syllables row) is kept whole per group where a group fits; a group wider
    than the column starts its own line and is cut after a comma (#292)."""
    if len(val) > WRAP and BRACKETED.fullmatch(val):
        out = [""]
        for part in re.findall(r"\[[^\]]*\]", val):
            pieces = _group_pieces(part) if len(part) > WRAP else [part]
            if out[-1] and (len(pieces) > 1 or len(out[-1]) + len(part) > WRAP):
                out.append("")
            out[-1] += pieces[0]
            out.extend(pieces[1:])
        return out
    return textwrap.wrap(val, WRAP) or [""]


def line_height(font=None) -> int:
    """The height of one text line's box (ascent + descent): the last line's box ends PAD above the
    panel's bottom edge, as the first line's box starts PAD below its top (#292)."""
    return sum((font or _font()).getmetrics())


def panel_width(font=None) -> int:
    """One width for every card: the text grid (row number, key, value of WRAP cells) with PAD on
    both sides, so a card's margins are equal and the cards are uniform."""
    ch = (font or _font()).getlength("0")
    return int(round(2 * PAD + (VAL_COL + WRAP) * ch))


def card_panel(rows: list[tuple[str, str]]) -> Image.Image:
    font = _font()
    ch = font.getlength("0")
    out = []
    for n, (k, val) in enumerate(rows):
        for i, w in enumerate(wrap_value(val)):
            out.append(("%2d" % (n + 1) if i == 0 else "", k if i == 0 else "", w))
    ph = 2 * PAD + STEP * (len(out) - 1) + line_height(font)
    if ph > H - 2 * MARGIN:
        raise Refused(f"card of {len(out)} lines does not fit the square slide")
    panel = Image.new("RGB", (panel_width(font), ph), PANEL_BG)
    d = ImageDraw.Draw(panel)
    for i, (no, k, val) in enumerate(out):
        y = PAD + i * STEP
        d.text((PAD, y), no, font=font, fill=NUM_INK)
        d.text((PAD + KEY_COL * ch, y), k, font=font, fill=INK)
        d.text((PAD + VAL_COL * ch, y), val, font=font, fill=INK)
    return panel


def backdrop(art: Image.Image, size: tuple[int, int] = (W, H)) -> Image.Image:
    """Treatment 9's backdrop: the slide's own page, inverted, dimmed and blurred. It is scaled to cover
    the frame (the square by default) but never above its true size; a scan smaller than the frame sits
    centred on black."""
    W, H = size
    bw, bh = backdrop_size(art, size)
    im = art if (bw, bh) == (art.width, art.height) else art.resize((bw, bh), Image.LANCZOS)
    x, y = max(0, (im.width - W) // 2), max(0, (im.height - H) // 2)
    im = im.crop((x, y, x + min(W, im.width), y + min(H, im.height)))
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    canvas.paste(im, ((W - im.width) // 2, (H - im.height) // 2))
    dark = ImageEnhance.Brightness(ImageOps.invert(canvas)).enhance(BACKDROP_DIM)
    return dark.filter(ImageFilter.GaussianBlur(BACKDROP_BLUR))


def backdrop_size(art: Image.Image, size: tuple[int, int] = (W, H)) -> tuple[int, int]:
    """The scan's size inside the backdrop: scaled to cover the frame, never above its true size."""
    scale = min(1.0, max(size[0] / art.width, size[1] / art.height))
    if scale >= 1.0:
        return art.width, art.height
    return max(1, round(art.width * scale)), max(1, round(art.height * scale))


def contain_no_enlarge(img: Image.Image, box: tuple[int, int]) -> Image.Image:
    scale = min(1.0, box[0] / img.width, box[1] / img.height)
    if scale >= 1.0:
        return img.copy()
    return img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)


def framed(bg: Image.Image, fg: Image.Image, colour, sliver=None, offset: int | None = None,
           sliver_offset: int | None = None) -> Image.Image:
    """fg centred on bg over a hard offset shadow in `colour`; with a sliver, a smaller offset in the
    sliver colour sits between them. Offsets default to the page set's (14, or 22 with an 8 px sliver)."""
    pal = default_palette()
    sub = pal["page"]["subset"]
    o = offset if offset is not None else (sub["offset"] if sliver else pal["page"]["offset"])
    so = sliver_offset if sliver_offset is not None else sub["sliver_offset"]
    x, y = (bg.width - fg.width) // 2, (bg.height - fg.height) // 2
    d = ImageDraw.Draw(bg)
    d.rectangle((x + o, y + o, x + fg.width + o, y + fg.height + o), fill=tuple(colour))
    if sliver:
        d.rectangle((x + so, y + so, x + fg.width + so, y + fg.height + so), fill=tuple(sliver))
    bg.paste(fg, (x, y))
    return bg


def framed_by(bg: Image.Image, fg: Image.Image, spec: dict) -> Image.Image:
    """framed() with a frame_spec()."""
    return framed(bg, fg, spec["colour"], spec["sliver"], spec["offset"], spec["sliver_offset"])


def page_slides(img: Image.Image, cut: float | None, pal: dict | None = None,
                geometry: list | None = None) -> list[Image.Image]:
    """The full page (the page set's colour), then the two halves (subset slides 1 and 2, each with its sliver).
    When `geometry` is a list, one entry per slide is appended: the scan's true size, the part of it drawn,
    that part's size on the slide and the scan's size in the backdrop (facsimile_gate.check_scale reads it)."""
    pal = pal or default_palette()
    arts = [(img, None)]
    if cut is not None:
        y = int(round(cut * img.height))
        if 0 < y < img.height:
            arts += [(img.crop((0, 0, img.width, y)), 1), (img.crop((0, y, img.width, img.height)), 2)]
    bg = backdrop(img)
    out = []
    for a, n in arts:
        fg = contain_no_enlarge(a, (W - 2 * MARGIN, H - 2 * MARGIN))
        if geometry is not None:
            geometry.append({"scan": [img.width, img.height], "source": [a.width, a.height],
                             "drawn": [fg.width, fg.height], "backdrop": list(backdrop_size(img))})
        out.append(framed_by(bg.copy(), fg, frame_spec(pal, "page", n)))
    return out


def post_slide(img: Image.Image, geometry: list | None = None) -> Image.Image:
    """The one slide of a post (#253): the full page, never enlarged, centred on flat mid grey
    (POST_GREY) over a soft natural shadow. Deterministic. With `geometry`, one entry is appended
    (the scan's true size, the part drawn, its size on the slide; facsimile_gate.check_scale)."""
    fg = contain_no_enlarge(img, (POST_W - 2 * POST_MARGIN, POST_H - 2 * POST_MARGIN))
    if geometry is not None:
        geometry.append({"scan": [img.width, img.height], "source": [img.width, img.height],
                         "drawn": [fg.width, fg.height]})
    x, y = (POST_W - fg.width) // 2, (POST_H - fg.height) // 2
    alpha = Image.new("L", (POST_W, POST_H), 0)
    ImageDraw.Draw(alpha).rectangle((x + SHADOW_OFFSET[0], y + SHADOW_OFFSET[1],
                                     x + SHADOW_OFFSET[0] + fg.width - 1, y + SHADOW_OFFSET[1] + fg.height - 1),
                                    fill=round(255 * SHADOW_OPACITY))
    alpha = alpha.filter(ImageFilter.GaussianBlur(SHADOW_BLUR))
    canvas = Image.new("RGB", (POST_W, POST_H), POST_GREY)
    canvas.paste(Image.new("RGB", (POST_W, POST_H), (0, 0, 0)), (0, 0), alpha)
    canvas.paste(fg, (x, y))
    return canvas


def card_slide(rows: list[tuple[str, str]], n: int, pal: dict | None = None, background=None, colour=None) -> Image.Image:
    """Card n (1-based, domain order) of the card set. background and colour override the palette's
    card-set background and shared colour (palette_options.py renders the open choices this way)."""
    pal = pal or default_palette()
    spec = frame_spec(pal, "card", n)
    if colour is not None:
        spec = dict(spec, colour=tuple(colour))
    bg = Image.new("RGB", (W, H), tuple(background) if background is not None else pal["card"]["background"])
    return framed_by(bg, card_panel(rows), spec)


def slide_rows(d: str, rows: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """A domain's rows as a card slide (option tools only) draws them: the caption-only optional fields
    (OPTIONAL_FIELDS, #253) are left out, so the slide keeps the field list settled for it in #207."""
    return [(k, v) for k, v in rows if (d, k) not in OPTIONAL_FIELDS]


def card_slides(card: dict, pal: dict | None = None) -> list[Image.Image]:
    return [card_slide(slide_rows(d, card[d]), i + 1, pal) for i, d in enumerate(DOMAINS)]


ALT_MAX = 100   # characters of alt text the composer takes (#253 findings)


def counted(n, noun: str) -> str:
    """`1 block`, `2 blocks`: the count and its noun, as the alt text templates say them."""
    return f"{n} {noun}" if str(n) == "1" else f"{n} {noun}s"


def load_visuals(path: Path = VISUAL_FILE) -> dict[str, str]:
    """{vf id: short description of the page's drawings or layout} from release/facsimile/visual.json.
    A missing file means no page has one. Refused when malformed."""
    path = Path(path)
    if not path.is_file():
        return {}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise Refused(f"visual: cannot read {path.name}: {e}")
    if not isinstance(doc, dict) or doc.get("schema") != VISUAL_SCHEMA or not isinstance(doc.get("pages"), dict):
        raise Refused(f"visual: want schema {VISUAL_SCHEMA} and a pages object")
    for vf, text in doc["pages"].items():
        if not VF_DIR.fullmatch(vf):
            raise Refused(f"visual: {vf} is not a permanent page id")
        if not isinstance(text, str) or text != " ".join(text.split()) or not text or text.endswith("."):
            raise Refused(f"visual: {vf} must be one line of text with no closing full stop")
    return dict(doc["pages"])


def post_alt_lines(card: dict, visuals: dict[str, str] | None = None) -> list[str]:
    """The post's one alt line (#253: "one line"), from the metadata alone, at most ALT_MAX characters
    after the `Slide 1: ` label. A page with a visual note (visuals, default release/facsimile/visual.json)
    says it after the counts; the medium, then "Scan of a", give way to it, and it is never cut."""
    t, o = dict(card["text"]), dict(card["object"])
    counts = f"{counted(t['lines'], 'line')} in {counted(t['stanzas'], 'block')}"
    visual = (load_visuals() if visuals is None else visuals).get(o["id"])
    if visual is None:
        text = f"Scan of a handwritten page, {o['medium']}, {counts}. {o['id']}."
        if len(text) > ALT_MAX:
            text = f"Scan of a handwritten page, {counts}. {o['id']}."
        return [f"Slide 1: {text}"]
    tail = f"{counts}; {visual}. {o['id']}."
    for head in (f"Scan of a handwritten page, {o['medium']}", "Scan of a handwritten page", "Handwritten page"):
        text = f"{head}, {tail}"
        if len(text) <= ALT_MAX:
            return [f"Slide 1: {text}"]
    raise Refused(f"visual: the alt text of {o['id']} is {len(text)} characters (at most {ALT_MAX}); shorten its note")


def alt_lines(card: dict, halves: bool, cut_after: int | None) -> list[str]:
    """Treatment 9's alt text (one line per page and card slide), kept for the option tools."""
    t, o = dict(card["text"]), dict(card["object"])
    counts = f"{counted(t['lines'], 'line')} in {counted(t['stanzas'], 'block')}"
    lines = [f"scan of a handwritten notebook page, {o['medium']}, {counts}. Catalogue {o['id']}."]
    if halves:
        n = int(t["stanzas"])
        lines.append(f"top half of the same page, blocks 1 to {cut_after}.")
        lines.append(f"bottom half of the same page, blocks {cut_after + 1} to {n}.")
    for d in DOMAINS:
        lines.append(f"catalogue card, {d} fields, white text on black.")
    return [f"Slide {i + 1}: {s}" for i, s in enumerate(lines)]


def save_jpeg(img: Image.Image, path: Path) -> None:
    img.convert("RGB").save(path, "JPEG", **JPEG)


# ------------------------------------------------------------------ build

def identical_scans(inp: Inputs, page_id: str, digest: str) -> list[str]:
    out = []
    for pid in inp.order:
        if pid == page_id:
            continue
        p = inp.scan_path(pid)
        if p.exists() and sha256_bytes(p.read_bytes()) == digest:
            out.append(pid)
    return out


def piece_pools(inp: Inputs, page_id: str) -> dict[str, str]:
    import post_poem
    out = {}
    for it in inp.items_on(page_id):
        if inp.db_dir is not None:
            out[it["id"]] = post_poem.pool_of(inp.db, it["id"])
    return out


def page_halves(inp: Inputs, page_id: str, height: int) -> tuple[float | None, bool, int | None]:
    """(cut, halves, cut_after): where the page is cut into halves, whether page_slides makes the two
    half slides, and how many blocks sit above the cut (None without halves)."""
    blocks = page_blocks(inp, page_id)
    cut = cut_fraction(blocks) if len(blocks) > 1 else None
    halves = cut is not None and 0 < int(round(cut * height)) < height
    if not halves:
        return cut, False, None
    mids = []
    for ls in blocks:
        boxes = [l["geometry"]["studioBox"] for l in ls if (l.get("geometry") or {}).get("studioBox")]
        mids.append(min(b[1] for b in boxes) if boxes else 1.0)
    return cut, True, sum(1 for m in mids if m < cut)


def package_texts(card: dict, tags: list[str], set_doc: dict, visuals: dict[str, str] | None = None) -> dict[str, str]:
    """The text files of a package: caption, alt text (one line), tags and the card record (#253)."""
    return {
        "caption.txt": caption_text(card, tags, set_doc),
        "alt.txt": "\n".join(post_alt_lines(card, visuals)) + "\n",
        "tags.txt": "\n".join(tags) + "\n",
        "card.json": json.dumps(card_record(card), indent=1, ensure_ascii=False) + "\n",
    }


def page_texts(inp: Inputs, page_id: str, date: str) -> dict[str, str]:
    """The text files build() writes for this page and date, computed without making any slide."""
    scan = inp.scan_path(page_id)
    if not scan.exists():
        raise Refused(f"no page scan for {page_id}")
    scan_bytes = scan.read_bytes()
    with Image.open(scan) as im:
        img = im.convert("RGB")
    card = build_card(inp, page_id, date, scan_bytes, img)
    return package_texts(card, tags_for(inp.set, card), inp.set, inp.visuals)


def build(inp: Inputs, page_id: str, date: str, out_dir: Path) -> dict:
    if page_id not in inp.pages:
        raise Refused(f"unknown page {page_id}")
    if _iso_day(date) is None:   # names the folder and the card: a real YYYY-MM-DD only
        raise ValueError(f"{date!r} is not a date written YYYY-MM-DD")
    if (Path(out_dir) / "POSTED").exists():
        raise Refused(f"{out_dir} is marked POSTED: a posted package is never rebuilt")
    scan = inp.scan_path(page_id)
    if not scan.exists():
        raise Refused(f"no page scan for {page_id}")
    scan_bytes = scan.read_bytes()
    with Image.open(scan) as im:
        img = im.convert("RGB")
    card = build_card(inp, page_id, date, scan_bytes, img)
    tags = tags_for(inp.set, card)
    geometry: list[dict] = []
    slides = [post_slide(img, geometry)]

    vf = card_record(card)["object"]["id"]
    texts = package_texts(card, tags, inp.set, inp.visuals)
    leaks = [name for name, body in texts.items() if names_music_project(body)]
    if leaks:   # before anything is written: an earlier package in out_dir is left as it was
        raise Refused(f"{', '.join(leaks)} would name the music project, a different work (#4); "
                      "remove it from the inputs (release/facsimile/set-C.json, the chronology, the weather cache)")
    out_dir.mkdir(parents=True, exist_ok=True)
    # Slides are encoded in a staging folder beside out_dir and checked there, so a refusal leaves an
    # earlier package in out_dir exactly as it was; only then is the old package replaced.
    with tempfile.TemporaryDirectory(dir=out_dir.parent, prefix=f".{out_dir.name}-staging-") as staging:
        staged = []
        for i, s in enumerate(slides):
            p = Path(staging) / f"{vf}_{i + 1:02d}.jpg"
            save_jpeg(s, p)
            staged.append(p)
        leaks = [p.name for p in staged if names_music_project(p.read_bytes())]
        if leaks:
            raise Refused(f"{', '.join(leaks)} would name the music project, a different work (#4)")
        for old in [p for p in out_dir.glob("vf-*_*.jpg") if SLIDE_NAME.match(p.name)] + [out_dir / n for n in OUTPUT_NAMES]:
            if old.is_file():
                old.unlink()
        files = []
        for p in staged:
            files.append(out_dir / p.name)
            os.replace(p, files[-1])
    geometry = [{"slide": files[i].name, **g} for i, g in enumerate(geometry)]
    for name, body in texts.items():
        (out_dir / name).write_text(body, encoding="utf-8")

    results = {
        "exposure": gate.check_exposure(inp.pages[page_id], identical_scans(inp, page_id, sha256_bytes(scan_bytes)),
                                        piece_pools(inp, page_id)),
        "people": gate.check_people(page_id, inp.flagged, inp.db.get("decisions", {})),
        "metadata": gate.check_metadata(files),
        "caption": gate.check_caption((out_dir / "caption.txt").read_text(encoding="utf-8"),
                                      caption_from_files(out_dir, inp.set), card_record(card),
                                      (out_dir / "tags.txt").read_text(encoding="utf-8").split()),
    }
    if inp.db_dir is None:
        results["exposure"] = (False, "no Studio export given (--db): the Studio sort could not be read")
    report = "\n".join(gate.report_lines(results)) + "\n"
    (out_dir / "gate.txt").write_text(report, encoding="utf-8")
    limits = package_limits(out_dir, geometry)
    (out_dir / "limits.txt").write_text("\n".join(gate.limits_lines(limits)) + "\n", encoding="utf-8")

    rel = lambda p: str(Path(p).relative_to(inp.root))  # noqa: E731
    manifest = {
        "tool": TOOL_VERSION, "pillow": PIL.__version__, "page": page_id, "id": vf, "date": date,
        "gate": "pass" if gate.passed(results) else "fail",
        "limits": "pass" if gate.limits_passed(limits) else "fail",
        "slides": geometry,
        "inputs": {rel(scan): sha256_bytes(scan_bytes),
                   rel(inp.canon_path): sha256_bytes(inp.canon_path.read_bytes()),
                   rel(inp.review_path): sha256_bytes(inp.review_path.read_bytes()),
                   "release/facsimile/" + SET_FILE.name:
                       sha256_bytes((inp.root / "release" / "facsimile" / SET_FILE.name).read_bytes()),
                   **{rel(p): sha256_bytes(p.read_bytes()) for p in (inp.judgement_path, inp.related_path, inp.visual_path,
                                                                     inp.rulings_path) if p.is_file()},
                   "tools/fonts/" + FONT.name: sha256_bytes(FONT.read_bytes()),
                   **{rel(p): sha256_bytes(p.read_bytes()) for p in (inp.weather_path, inp.chronology_path, inp.dates_path,
                                                                     prosody.path_for(inp.root, page_id))
                      if p.is_file()}},
        "studio_export_reviews": len(inp.reviews) if inp.db_dir is not None else None,
        "files": {p.name: sha256_bytes(p.read_bytes()) for p in sorted(out_dir.iterdir())
                  if p.is_file() and p.name != "manifest.json"},
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {"page": page_id, "id": vf, "dir": str(out_dir), "gate": results, "limits": limits, "slides": len(slides),
            "confirmed": dict(card["state"])["confirmed"]}


def slide_files(out_dir: Path) -> list[Path]:
    """The package's slides in carousel order (vf-NNNN_01.jpg, _02, ...)."""
    return sorted((p for p in Path(out_dir).glob("vf-*_*.jpg") if SLIDE_NAME.match(p.name)),
                  key=lambda p: p.name)


def package_limits(out_dir: Path, geometry=None) -> dict:
    """Hold a built package to the platform limits (facsimile_gate.check_limits, #278), from its files.
    geometry: the slide geometry; when None it is read from the package's manifest.json and each
    entry's scan size is checked against this repository's scan of the manifest's page."""
    out_dir = Path(out_dir)
    read = lambda n: (out_dir / n).read_text(encoding="utf-8") if (out_dir / n).is_file() else ""  # noqa: E731
    if geometry is None:
        man = _manifest(out_dir)
        geometry = man.get("slides")
        page = man.get("page")
        scan = ROOT / "site" / "img" / "p" / f"{page}.jpg" if isinstance(page, str) and re.fullmatch(r"[\w-]+", page) else None
        if not (scan is not None and scan.is_file()):
            geometry = None   # no scan of the manifest's page here: the true size is unknown
        elif isinstance(geometry, list):
            with Image.open(scan) as im:
                true = [im.width, im.height]
            # the true size is this repository's scan, never what the manifest claims
            geometry = [dict(g, scan=true) if isinstance(g, dict) else g for g in geometry]
    return gate.check_limits(slide_files(out_dir), read("caption.txt"), read("tags.txt").split(),
                             read("alt.txt").splitlines(), geometry)


def _posted_doc(root: Path) -> dict:
    p = Path(root) / "release" / "facsimile" / POSTED_FILE.name
    if not p.exists():
        return {}
    doc = release_list.read(p)
    return doc if isinstance(doc, dict) else {}


def first_posted_days(root: Path = ROOT) -> dict:
    """Latest possible day of first posting, for the later-rebuild check."""
    doc = _posted_doc(root)
    if not isinstance(doc.get("posted"), dict):
        return {}
    return {
        **release_list.first_posted(doc),
        **{page: dates["end"] for page, dates in release_list.unresolved_ranges(doc).items()},
    }


def recorded_package_dirs(root: Path = ROOT) -> dict:
    """{page: folder relative to the package root} for packages posted.json records."""
    pkgs = _posted_doc(root).get("packages")
    if not isinstance(pkgs, dict):
        return {}
    out = {}
    for page, fp in pkgs.items():
        if isinstance(fp, dict) and isinstance(fp.get("dir"), str) and ".." not in Path(fp["dir"]).parts:
            out[page] = fp["dir"]
    return out


def posted_pages(root: Path = ROOT) -> dict:
    """Every page the release list names, up or withdrawn: {page: its current posting day | "withdrawn D"}.

    The queue, the rebuild and `page` pass over all of them: a withdrawn page is not slated again
    until the author's re-post is recorded (tools/release_list.py)."""
    p = root / "release" / "facsimile" / POSTED_FILE.name
    if not p.exists():
        return {}
    return release_list.recorded(release_list.read(p))


def before_gate(inp: Inputs, pid: str, posted: dict, out_root: Path | None = None) -> tuple[str, str | None] | None:
    """Why the queue passes over a page before building it, or None when it would build it:
    ("posted", its posted.json entry), ("marked", None) for a POSTED marker under out_root, or
    ("held", reason) for a flagged page without a "public" decision or a held copied-passage page.
    The queue, tools/caption_options.py and tools/cadence_options.py walk the notebook order with this."""
    if pid in posted:
        return "posted", posted[pid]
    if out_root is not None and (any(Path(out_root).glob(f"*/{inp.vf(pid)}/POSTED")) or any(
            Path(out_root).glob(f"_superseded/*/*/{inp.vf(pid)}*/POSTED"))):
        return "marked", None
    # as facsimile_gate.check_people reads it: a ruling that is not a document is no ruling
    decisions = inp.db.get("decisions") if isinstance(inp.db, dict) else None
    decision = decisions.get(f"vis-{pid}") if isinstance(decisions, dict) else None
    choice = decision.get("choice") if isinstance(decision, dict) else None
    if pid in inp.flagged and choice != "public":
        return "held", "flagged page, held until the author rules on it"
    held = quoted_hold(inp, pid)
    if held is not None:
        return "held", quoted_reason(held)
    return None


def queue(inp: Inputs, start: str, per_day: int, count: int, out_root: Path) -> dict:
    if count < 1:
        raise ValueError("--count must be at least 1")
    if _iso_day(start) is None:
        raise ValueError(f"{start!r} is not a date written YYYY-MM-DD")
    posted = posted_pages(inp.root)
    out_root = Path(out_root)
    day = dt.date.fromisoformat(start)
    slots, skipped, withdrawn, n_today = [], [], [], 0
    for pid in inp.order:
        if len(slots) >= count:
            break
        passed_over = before_gate(inp, pid, posted, out_root)
        if passed_over is not None:
            kind, why = passed_over
            if kind == "posted":
                if str(why).startswith("withdrawn "):
                    withdrawn.append({"page": pid, "id": inp.vf(pid), "since": why.split(" ", 1)[1]})
            elif kind == "marked":
                posted[pid] = "marked posted in its package folder"
            else:
                skipped.append({"page": pid, "id": inp.vf(pid), "reason": why})
            continue
        res = build(inp, pid, day.isoformat(), out_root / day.isoformat() / inp.vf(pid))
        if not gate.passed(res["gate"]):
            failed = [f"{k}: {v[1]}" for k, v in res["gate"].items() if not v[0]]
            skipped.append({"page": pid, "id": res["id"], "reason": "lighter gate failed: " + "; ".join(failed),
                            "dir": res["dir"]})
            continue
        if not gate.limits_passed(res["limits"]):
            skipped.append({"page": pid, "id": res["id"],
                            "reason": "platform limits failed: " + "; ".join(gate.limits_failures(res["limits"])),
                            "dir": res["dir"]})
            continue
        slots.append({"day": day.isoformat(), "slot": n_today + 1, "page": pid, "id": res["id"], "dir": res["dir"],
                      "slides": res["slides"], "confirmed": res["confirmed"]})
        n_today += 1
        if n_today >= per_day:
            day += dt.timedelta(days=1)
            n_today = 0
    keep = {s["dir"] for s in slots} | {s["dir"] for s in skipped if "dir" in s}
    retired = retire_stale(out_root, keep, start, posted,
                           first_posted_days(inp.root), recorded_package_dirs(inp.root))
    return {"start": start, "per_day": per_day, "slots": slots, "skipped": skipped, "posted": sorted(posted),
            "withdrawn": withdrawn, "retired": retired}


def rebuild_queue(inp: Inputs, out_root: Path) -> dict:
    """Rebuild, in place, every queued package that is not yet posted, with its own page and date.

    The queued packages are the folders this tool built at out_root/<YYYY-MM-DD>/vf-NNNN (the
    archive under _superseded/ is not the queue). A folder holding POSTED, or one whose page is in
    posted.json, is never touched: not rebuilt, not cleaned, not moved. A folder whose manifest
    does not name a known page and a real date is left as it is and reported. Deterministic: a
    rebuild with unchanged inputs gives the same bytes.
    """
    out_root = Path(out_root)
    posted = posted_pages(inp.root)
    rebuilt, kept, left = [], [], []
    for d in list(_package_dirs(out_root)):
        man = _manifest(d)
        pid, date = man.get("page"), man.get("date")
        if (d / "POSTED").exists() or pid in posted:
            kept.append({"dir": str(d), "page": pid, "reason": "posted"})
            continue
        if not isinstance(pid, str) or pid not in inp.pages or _iso_day(date) is None:
            left.append({"dir": str(d), "reason": "manifest names no known page and date"})
            continue
        res = build(inp, pid, date, d)
        held = quoted_hold(inp, pid)
        rebuilt.append({"day": date, "page": pid, "id": res["id"], "dir": res["dir"], "slides": res["slides"],
                        "gate": "pass" if gate.passed(res["gate"]) else "fail",
                        "limits": "pass" if gate.limits_passed(res["limits"]) else "fail",
                        "held": quoted_reason(held) if held is not None else None})
    return {"rebuilt": rebuilt, "posted": kept, "left": left}


SLIDE_NAME = re.compile(r"^vf-[0-9a-z.]+_\d{2}\.jpg$")


def _later_rebuild(page, manifest_date: object, rel: str, posted, first_days, recorded) -> bool:
    """True when a live folder is a rebuild dated after that page was first posted.

    A POSTED marker is handled by the caller. A set of page ids, with no days, is not
    enough: the folder stays. The recorded package folder stays even when it is later.
    """
    if page not in posted and page not in recorded:
        return False
    if recorded.get(page) == rel:
        return False
    day = None
    if isinstance(first_days, dict):
        candidate = first_days.get(page)
        if isinstance(candidate, str) and _iso_day(candidate):
            day = candidate
    if day is None and isinstance(posted, dict):
        candidate = posted.get(page)
        if isinstance(candidate, str) and _iso_day(candidate):
            day = candidate
    return bool(day and _iso_day(manifest_date) and manifest_date > day)


def retire_stale(out_root: Path, keep: set, start: str, posted=(), first_days=None, recorded=None) -> list:
    """Move unposted packages the new queue no longer slates out of the dated folders.

    When the author has not posted yet the schedule slips, and the same page gets a new
    dated folder; the old one would otherwise sit beside it under an earlier date. Stale
    folders go to out_root/_superseded/<start>/<date>/vf-NNNN with their contents intact.
    A folder holding POSTED is never moved, nor is anything this tool did not build, nor
    a folder whose page is in posted.json unless it is a later rebuild: its manifest date
    is after the page's first posting day and it is not the folder recorded under
    packages.<page>.dir. Page ids with no posting days keep every such folder. An existing
    archive is never overwritten: a repeat gets -2, -3.
    """
    out_root = Path(out_root)
    if not out_root.is_dir():
        return []
    keep = {str(Path(k)) for k in keep}
    first_days = first_days or {}
    recorded = recorded or {}
    moved = []
    for d in list(_package_dirs(out_root)):
        if str(d) in keep or (d / "POSTED").exists():
            continue
        man = _manifest(d)
        page = man.get("page")
        rel = d.relative_to(out_root).as_posix()
        if page in posted or page in recorded:
            if not _later_rebuild(page, man.get("date"), rel, posted, first_days, recorded):
                continue
        target = out_root / "_superseded" / start / d.parent.name / d.name
        n = 1
        while target.exists():
            n += 1
            target = out_root / "_superseded" / start / d.parent.name / f"{d.name}-{n}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(d), str(target))
        moved.append({"from": str(d), "to": str(target)})
        if not any(d.parent.iterdir()):
            d.parent.rmdir()
    return moved


CARD_LINE = re.compile(r"([a-z][a-z0-9_.]*)  (.*)")


def caption_fields(text: str) -> dict[str, str]:
    """The card field values a caption carries: its `key  value` metadata lines, keyed `domain.key`.
    The opening line, the tags and anything before the first `domain` line are not fields."""
    fields, domain = {}, None
    for line in text.splitlines():
        m = CARD_LINE.fullmatch(line.rstrip())
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if key == "domain":
            domain = value
        elif domain is not None:
            fields[f"{domain}.{key}"] = value
    return fields


def caption_record(data: bytes, date: str) -> dict:
    """What posted.json keeps of an as-posted caption: its sha256, the day it went up with, its fields."""
    fields = caption_fields(data.decode("utf-8"))
    if not fields:
        raise ValueError("the caption holds no card field lines (`domain  ...` then `key  value`)")
    cap_day = _iso_day(fields.get("state.rev.date")) or _iso_day(fields.get("time.entered")) or date
    return {"sha256": sha256_bytes(data), "date": cap_day, "fields": fields}


def record_posted(root: Path, out_root: Path, page: str = None, date: str = None, order=None,
                  caption_file: Path | None = None, captioned: list | None = None) -> dict:
    """Write posts into release/facsimile/posted.json, the release list the queue reads.

    With page and date: the author said that page went up that day. Without: every package
    folder under out_root holding a POSTED file is recorded; the date is the file's own text
    when that is YYYY-MM-DD, else the day the author made the file (America/New_York).
    Existing entries are never overwritten. Returns {page: date} for what was added.

    Each newly recorded page whose package folder is known (the marked folder, or for the
    author's word the one live package for that page) also gets a fingerprint under
    `packages`: the folder relative to out_root and the sha256 of its manifest.json, so
    `check` catches a rebuild of a posted package.

    The as-posted caption (#412): with caption_file (the author's word only) or, in a sweep, the
    marked package's caption.txt, `packages.<page>.caption` keeps its sha256, the day and its card
    field values; `drift` compares them with the card as it would be built now. A recorded caption
    is never replaced; a page already in posted.json may get its caption recorded later. Pages whose
    caption was recorded by this call are appended to `captioned`.
    """
    path = Path(root) / "release" / "facsimile" / POSTED_FILE.name
    doc = release_list.read(path) if path.exists() else {"posted": {}}
    posted = dict(doc.get("posted") or {})
    bounded = release_list.unresolved_ranges(doc)
    existing_fps = doc.get("packages") if isinstance(doc.get("packages"), dict) else {}
    found, dirs, captions = {}, {}, {}
    if caption_file is not None and page is None:
        raise ValueError("--caption-file goes with --page and --date")
    if page is not None:
        if order is not None and page not in order:
            raise ValueError(f"{page} is not a page in the notebook order")
        if _iso_day(date) is None:
            raise ValueError(f"{date!r} is not a date written YYYY-MM-DD")
        if page in bounded and not bounded[page]["start"] <= date <= bounded[page]["end"]:
            raise ValueError(f"{page}: {date} is outside its recorded posting range")
        if page in bounded:
            # the exact day must keep the page's lifecycle in order (a withdrawal cannot precede it)
            trial = dict(doc, posted=dict(posted, **{page: date}))
            fresh = [m for m in release_list.problems(trial, order) if m not in release_list.problems(doc, order)]
            if fresh:
                raise ValueError(f"{page}: {date} contradicts the recorded history: " + "; ".join(fresh))
        found[page] = date
        if caption_file is not None:
            captions[page] = caption_record(Path(caption_file).read_bytes(), date)
        if page not in bounded:
            live = [d for d in _package_dirs(out_root) if _manifest(d).get("page") == page]
            if len(live) == 1:
                dirs[page] = live[0]
    else:
        for d in _package_dirs(out_root, retired=True):
            marker = d / "POSTED"
            if not marker.exists():
                continue
            pid = _manifest(d).get("page")
            if not isinstance(pid, str) or (order is not None and pid not in order):
                print(f"warning: {d} holds POSTED but its manifest names no page; not recorded",
                      file=sys.stderr)
                continue
            if pid in bounded:
                continue  # a package marker does not establish an exact historical day
            text = marker.read_text(errors="replace").strip()
            if _iso_day(text):
                when = text
            else:
                when = dt.datetime.fromtimestamp(marker.stat().st_mtime, ZoneInfo("America/New_York")).date().isoformat()
            if pid not in posted and when > release_list.today_ny():
                raise ValueError(f"{d}/POSTED is dated {when}, after today: {pid} is not yet released; "
                                 "nothing was recorded")
            found.setdefault(pid, when)
            dirs.setdefault(pid, d)
            if (d / "caption.txt").is_file() and pid not in captions:
                man = _manifest(d)
                listed = man.get("files") if isinstance(man.get("files"), dict) else {}
                want_sha = listed.get("caption.txt")
                cap_bytes = (d / "caption.txt").read_bytes()
                prev_fp = existing_fps.get(pid)
                fp_bad = False
                if isinstance(prev_fp, dict) and ("dir" in prev_fp or "manifest" in prev_fp):
                    cur_fp = posting_log.fingerprint(Path(out_root), d)
                    if prev_fp.get("dir") != cur_fp["dir"] or prev_fp.get("manifest") != cur_fp["manifest"]:
                        fp_bad = True
                if not isinstance(want_sha, str) or sha256_bytes(cap_bytes) != want_sha:
                    print(f"warning: {d}/caption.txt not kept as the as-posted caption: differs from manifest.json",
                          file=sys.stderr)
                elif fp_bad:
                    print(f"warning: {d}/caption.txt not kept as the as-posted caption: package disagrees with recorded fingerprint",
                          file=sys.stderr)
                else:
                    try:
                        captions[pid] = caption_record(cap_bytes, _iso_day(man.get("date")) or when)
                    except (ValueError, UnicodeDecodeError) as e:
                        print(f"warning: {d}/caption.txt not kept as the as-posted caption: {e}", file=sys.stderr)
    added = {k: v for k, v in sorted(found.items()) if k not in posted}
    fps = dict(doc.get("packages") or {})
    new_caps = [pid for pid in sorted(captions)
                if not (isinstance(fps.get(pid), dict) and "caption" in fps[pid])]
    if added or new_caps:
        posted.update(added)
        doc["posted"] = dict(sorted(posted.items()))
        for pid in added:
            if pid in dirs and pid not in fps:
                fps[pid] = posting_log.fingerprint(Path(out_root), dirs[pid])
        for pid in new_caps:
            fps[pid] = {**(fps.get(pid) if isinstance(fps.get(pid), dict) else {}), "caption": captions[pid]}
            if captioned is not None:
                captioned.append(pid)
        doc["packages"] = dict(sorted(fps.items()))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    return added


def drift(inp: Inputs, root: Path = ROOT) -> list[dict]:
    """For each page posted.json names, how its card would be built now differs from the as-posted caption.

    Rows in notebook order: {page, id, posted, status, changes}. status is "no-caption" (nothing kept of
    what went up), "withdrawn" (not live; not compared), "not-built" (the card could not be built now;
    `reason`), "unchanged" or "changed", with changes [(field, as posted, now)] where None is a field
    on one side only. Each card is built in a temporary folder with the day the caption went up with;
    no package and no record is written."""
    doc = posting_log.load_posted(root)
    rec = release_list.recorded(doc) if isinstance(doc.get("posted"), dict) and doc.get("posted") else {}
    fps = doc.get("packages") if isinstance(doc.get("packages"), dict) else {}
    rank = {p: i for i, p in enumerate(inp.order)}
    out = []
    for page in sorted(rec, key=lambda p: (rank.get(p, len(rank)), p)):
        state = rec[page]
        try:
            vf = inp.vf(page) if page in inp.pages else None
        except Refused:
            vf = None
        row = {"page": page, "id": vf, "posted": state, "changes": []}
        out.append(row)
        cap = fps.get(page).get("caption") if isinstance(fps.get(page), dict) else None
        if not (isinstance(cap, dict) and isinstance(cap.get("fields"), dict)):
            row["status"] = "no-caption"
            continue
        if state.startswith("withdrawn"):
            row["status"] = "withdrawn"
            continue
        fields = cap["fields"]
        day = (_iso_day(fields.get("state.rev.date"))
               or _iso_day(fields.get("time.entered"))
               or _iso_day(cap.get("date"))
               or state)
        try:
            with tempfile.TemporaryDirectory(prefix="facsimile-drift-") as t:
                d = Path(t) / (vf or page)
                build(inp, page, day, d)
                now = caption_fields((d / "caption.txt").read_text(encoding="utf-8"))
        except (Refused, ValueError) as e:
            row.update(status="not-built", reason=str(e))
            continue
        was = {str(k): str(v) for k, v in cap["fields"].items()}
        keys = list(now) + [k for k in was if k not in now]
        row["changes"] = [(k, was.get(k), now.get(k)) for k in keys if was.get(k) != now.get(k)]
        row["status"] = "changed" if row["changes"] else "unchanged"
    return out


def drift_lines(rows: list[dict]) -> list[str]:
    show = lambda v: "(not on the caption)" if v is None else v  # noqa: E731
    L = []
    for r in rows:
        head = f"{r['id'] or '-'}  {r['page']}  posted {r['posted']}"
        if r["status"] == "no-caption":
            L.append(f"{head}  no as-posted caption recorded")
        elif r["status"] == "withdrawn":
            L.append(f"{head}  not live; not compared")
        elif r["status"] == "not-built":
            L.append(f"{head}  the card could not be built now: {r['reason']}")
        elif r["status"] == "unchanged":
            L.append(f"{head}  unchanged")
        else:
            L.append(f"{head}  {len(r['changes'])} field(s) changed")
            L += [f"  {k}: {show(a)} -> {show(b)}" for k, a, b in r["changes"]]
    if not rows:
        L.append("nothing posted")
    return L


def drift_command(args, root: Path = ROOT) -> int:
    """drift: report only. Exit 0, or 1 with --strict when any posted caption's fields differ."""
    try:
        rows = drift(Inputs(root, args.db), root)
    except (Refused, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    print("\n".join(drift_lines(rows)))
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if args.strict and any(r["status"] == "changed" for r in rows) else 0


def log_command(args) -> int:
    """report, dashboard and check: the posting log (tools/posting_log.py)."""
    try:
        inp = Inputs(ROOT, None)
        order = inp.order
        vf = lambda page: inp.vf(page) if page in order else None  # noqa: E731
        if args.cmd == "check":
            findings = posting_log.check(ROOT, args.out_root, args.per_day, order)
            for f in findings:
                print(f)
            print("OK" if not findings else f"{len(findings)} finding(s)")
            return 2 if findings else 0
        s = posting_log.summary(ROOT, args.out_root, args.today, args.per_day, args.days, vf, order)
        if args.cmd == "report":
            print(posting_log.report_text(s), end="")
            if args.json:
                args.json.write_text(json.dumps(posting_log.summary_json(s), indent=1) + "\n")
            return 0
        out = args.out or Path(args.out_root) / "dashboard.html"
        posting_log.refuse_public_path(out, ROOT)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(posting_log.dashboard_html(s), encoding="utf-8")
        print(out)
        return 0
    except (Refused, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64


def list_command(args) -> int:
    """withdraw, repost, redate and history: the release list's dated operations (tools/release_list.py)."""
    try:
        inp = Inputs(ROOT, None)
        vf = lambda page: inp.vf(page) if page in inp.order else None  # noqa: E731
        if args.cmd == "history":
            doc = release_list.load(ROOT)
            rows = release_list.history(doc, args.page)
            for line in release_list.history_lines(rows, vf):
                print(line)
            found = release_list.problems(doc, inp.order)
            for f in found:
                print(f"problem  {f}", file=sys.stderr)
            if not rows:
                print("nothing recorded" + (f" for {args.page}" if args.page else ""))
            return 2 if found else 0
        op = {"withdraw": "withdrawn", "repost": "reposted", "redate": "date-corrected"}[args.cmd]
        entry = release_list.append(ROOT, op, args.page, args.date, was=getattr(args, "was", None),
                                    reason=getattr(args, "reason", None), recorded_on=args.recorded,
                                    order=inp.order)
    except (Refused, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    tail = f"  was {entry['was']}" if op == "date-corrected" else ""
    print(f"{op}  {vf(entry['page']) or '-'}  {entry['page']}  {entry['date']}{tail}  recorded {entry['recorded']}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("page", help="build one page's package")
    a.add_argument("page")
    a.add_argument("--date", required=True, help="the slated day, YYYY-MM-DD (also the card's entered/rev.date)")
    a.add_argument("--db", type=Path, help="Studio export (COLLECTION/ID.json) for reviews, pools and decisions")
    a.add_argument("--out", type=Path, help="package folder (default release/posts/<date>/vf-NNNN)")
    q = sub.add_parser("queue", help="build the next packages in notebook order")
    q.add_argument("--start", help="first slated day, YYYY-MM-DD (required unless --rebuild-queue)")
    q.add_argument("--rebuild-queue", action="store_true",
                   help="rebuild every queued package not yet posted, in place; never touch a posted one")
    q.add_argument("--per-day", type=int, default=2)
    q.add_argument("--count", type=int, default=16)
    q.add_argument("--db", type=Path)
    q.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts")
    q.add_argument("--json", type=Path, help="write the queue summary here")
    lim = sub.add_parser("limits", help="re-check a built package against the platform limits (exit 2 on a failure)")
    lim.add_argument("dir", type=Path, help="the package folder")
    r = sub.add_parser("posted", help="record posted pages in release/facsimile/posted.json")
    r.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts")
    r.add_argument("--page", help="a page the author said was posted (needs --date)")
    r.add_argument("--date", help="the day it was posted, YYYY-MM-DD")
    r.add_argument("--caption-file", type=Path,
                   help="the caption exactly as it went up (with --page and --date); its sha256 and card fields are kept")
    dr = sub.add_parser("drift", help="list card fields that changed since each posted caption went up (report only)")
    dr.add_argument("--db", type=Path, help="Studio export (COLLECTION/ID.json)")
    dr.add_argument("--strict", action="store_true", help="exit 1 when any posted caption's fields differ")
    dr.add_argument("--json", type=Path, help="also write the rows here")
    w = sub.add_parser("withdraw", help="record that the author withdrew a posted page")
    w.add_argument("--page", required=True)
    w.add_argument("--date", required=True, help="the day it was taken down, YYYY-MM-DD")
    w.add_argument("--reason", help="the author's stated reason, in the author's words (default: none recorded)")
    rp = sub.add_parser("repost", help="record that the author re-posted a withdrawn page")
    rp.add_argument("--page", required=True)
    rp.add_argument("--date", required=True, help="the day it went up again, YYYY-MM-DD")
    rd = sub.add_parser("redate", help="correct the day a posting was recorded with")
    rd.add_argument("--page", required=True)
    rd.add_argument("--was", required=True, help="the day as recorded, YYYY-MM-DD")
    rd.add_argument("--date", required=True, help="the day it in fact went up, YYYY-MM-DD")
    for c in (w, rp, rd):
        c.add_argument("--recorded", help="the day this is written down (default: today, America/New_York)")
    hi = sub.add_parser("history", help="every step of the release list")
    hi.add_argument("--page")
    qu = sub.add_parser("quoted", help="the pages holding copied passages, their sources and the author's decision")
    qu.add_argument("--db", type=Path, help="Studio export, for the author's quoted-<page> decisions")
    qu.add_argument("--json", type=Path, help="also write the list here")
    jd = sub.add_parser("judgement", help="write the author's Studio form and mode into judgement.json (dry run by default)")
    jd.add_argument("--db", type=Path, required=True, help="Studio export (COLLECTION/ID.json)")
    jd.add_argument("--write", action="store_true", help="write the file (default: print what would change)")
    for name, hlp in (("report", "text summary of the posting log"),
                      ("dashboard", "private HTML page of the posting log"),
                      ("check", "exit 2 when two packages share a slot or a posted package was rebuilt")):
        c = sub.add_parser(name, help=hlp)
        c.add_argument("--out-root", type=Path, default=ROOT / "release" / "posts")
        c.add_argument("--per-day", type=int, default=2, help="the author's pace, 1, 2 or 3 (a set of three)")
        if name != "check":
            c.add_argument("--today", help="first day of the window, YYYY-MM-DD (default: today, America/New_York)")
            c.add_argument("--days", type=int, default=14, help="days ahead to show (default 14)")
        if name == "report":
            c.add_argument("--json", type=Path, help="also write the summary here")
        if name == "dashboard":
            c.add_argument("--out", type=Path, help="the page (default <out-root>/dashboard.html)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    if args.cmd in ("report", "dashboard", "check"):
        return log_command(args)
    if args.cmd in ("withdraw", "repost", "redate", "history"):
        return list_command(args)
    if args.cmd == "judgement":
        return judgement_command(args)
    if args.cmd == "limits":
        if not (args.dir / "manifest.json").is_file():
            print(f"refused: {args.dir} holds no manifest.json (not a package)", file=sys.stderr)
            return 64
        res = package_limits(args.dir)
        print("\n".join(gate.limits_lines(res)))
        for f in gate.limits_failures(res):
            print(f"limits FAIL  {f}", file=sys.stderr)
        return 0 if gate.limits_passed(res) else 2
    if args.cmd == "drift":
        return drift_command(args)
    if args.cmd == "posted":
        if (args.page is None) != (args.date is None):
            print("--page and --date go together", file=sys.stderr)
            return 64
        if args.caption_file is not None and args.page is None:
            print("--caption-file goes with --page and --date", file=sys.stderr)
            return 64
        captioned: list = []
        try:
            order = Inputs(ROOT, None).order
            added = record_posted(ROOT, args.out_root, args.page, args.date, order, args.caption_file, captioned)
        except (Refused, ValueError, OSError, UnicodeDecodeError) as e:
            print(f"refused: {e}", file=sys.stderr)
            return 64
        for pid, when in added.items():
            print(f"posted  {pid}  {when}")
        for pid in captioned:
            print(f"caption kept  {pid}")
        if args.caption_file is not None and args.page not in captioned:
            print(f"caption for {args.page} already recorded; kept as it was")
        if not added and not captioned:
            print("nothing new to record")
        return 0
    try:
        inp = Inputs(ROOT, args.db)
        if args.cmd == "quoted":
            rows = quoted_pages(inp)
            for r in rows:
                state = ("cleared (standing ruling)" if r["ruling"] else "cleared (post)") if not r["held"] else "held" + (f" (decision: {r['decision']})" if r["decision"] else "")
                print(f"{r['n']:>3}  {r['id']}  {r['page']}  {state}" + ("  flagged" if r["flagged"] else "")
                      + "  " + " · ".join(r["sources"]))
            print(f"{len(rows)} page(s) hold a copied passage; {sum(1 for r in rows if r['held'])} held")
            if args.json:
                args.json.write_text(json.dumps({"pages": rows}, indent=1, ensure_ascii=False) + "\n")
            return 0
        if args.cmd == "page":
            out = args.out or ROOT / "release" / "posts" / args.date / inp.vf(args.page)
            if args.page in posted_pages(ROOT) or any(
                    _manifest(d).get("page") == args.page and (d / "POSTED").exists()
                    for d in _package_dirs(ROOT / "release" / "posts", retired=True)):
                raise Refused(f"{args.page} is posted: a posted package is never rebuilt")
            res = build(inp, args.page, args.date, out)
            held = quoted_hold(inp, args.page)
            if held is not None:
                print(f"note: {quoted_reason(held)}; the queue and the hand-off batch leave it out", file=sys.stderr)
            print((Path(res["dir"]) / "gate.txt").read_text(), end="")
            print("limits")
            print((Path(res["dir"]) / "limits.txt").read_text(), end="")
            print(res["dir"])
            for f in gate.limits_failures(res["limits"]):
                print(f"limits FAIL  {f}", file=sys.stderr)
            return 0 if gate.passed(res["gate"]) and gate.limits_passed(res["limits"]) else 2
        if args.rebuild_queue:
            res = rebuild_queue(inp, args.out_root)
            for s in res["rebuilt"]:
                print(f"rebuilt  {s['day']}  {s['id']}  {s['page']}  gate {s['gate']}  limits {s['limits']}  {s['dir']}"
                      + (f"  held: {s['held']}" if s["held"] else ""))
            for s in res["posted"]:
                print(f"posted, untouched  {s['page']}  {s['dir']}")
            for s in res["left"]:
                print(f"left  {s['dir']}  {s['reason']}")
            if args.json:
                args.json.write_text(json.dumps(res, indent=1) + "\n")
            return 0
        if args.start is None:
            print("queue needs --start (or --rebuild-queue)", file=sys.stderr)
            return 64
        if args.per_day not in posting_log.PACES:
            print("--per-day is 1, 2 or 3 (the author's pace; 3 is one set of three)", file=sys.stderr)
            return 64
        res = queue(inp, args.start, args.per_day, args.count, args.out_root)
        for s in res["slots"]:
            print(f"{s['day']}  {s['id']}  {s['page']}  {s['dir']}")
        for s in res["skipped"]:
            print(f"skip  {s['id']}  {s['page']}  {s['reason']}")
        for s in res["withdrawn"]:
            print(f"withdrawn  {s['id']}  {s['page']}  since {s['since']}, out of the queue until a re-post is recorded")
        for s in res["retired"]:
            print(f"retired  {s['from']} -> {s['to']}")
        if args.json:
            args.json.write_text(json.dumps(res, indent=1) + "\n")
        return 0
    except (Refused, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64


if __name__ == "__main__":
    sys.exit(main())
