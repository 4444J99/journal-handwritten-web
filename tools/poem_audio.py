#!/usr/bin/env python3
"""Audio and MIDI from a page's own measurements (journal-handwritten-web #219, decisions in #207).

Two steps. `measure` reads the repository's page data once and writes the page's measurements:
counts and ink only (syllables per line by stanza, words, characters, ink, line boxes and a
64-column ink profile per line, the scan's checksum). No word of the page is written. `render`
and `options` read only that measurements file and the Python standard library: they write a
multi-track Standard MIDI File, a JSON score that names every mapping and lists every event,
and a WAV preview.

    python3 tools/poem_audio.py measure diary1 --out audio_build/measurements/diary1.json
    python3 tools/poem_audio.py options audio_build/measurements/diary1.json \
        --out audio_build/options/diary1
    python3 tools/poem_audio.py render audio_build/measurements/diary1.json --option 2 \
        --bpm 24 --wav-bpm 24 --out NEW_DIR

Author decisions this follows (#207, "Audio"):
  - the timeline is long enough that all loops are stacked and every loop completes more than
    once: it is twice the longest loop, so the longest plays twice and the others more;
  - the syllable pulse is a timing agent, not a kick: it makes no sound and instead ducks the
    other layers (CC11 expression in MIDI) and pans them (CC10), or drives an LFO;
  - the tempo is the author's decision: it is a parameter, and several tempos are written;
  - MIDI carries pitch, duration, velocity and every other parameter (channel, release velocity,
    program, bank, volume, pan, expression, reverb and chorus sends, pitch-bend range and bend).

Variorum (#204, "the metadata / logistics of the poetry collection pieces variorum ... to create
generative scores of audio"): `measure` also counts, per line, the passages the transcription marks
as struck, inserted, illegible or uncertain (docs/uncertain-readings.md) and, per piece on the page,
how many versions it has and on how many pages. Counts only; the `revisions` and `witnesses`
layers sound them (OPTION 5).

Every OPTION is a proposal, labelled as one; none is chosen. Deterministic: the same
measurements file gives byte-identical outputs.

Exit codes: 0 written, 64 usage error or refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOL_VERSION = "poem-audio/1"
MEASUREMENTS_SCHEMA = "poem-audio-measurements/1"
SCORE_SCHEMA = "poem-audio-score/1"

PPQ = 480
STEP = PPQ // 4                     # one sixteenth note; one syllable = one step
SCALE = (0, 3, 5, 7, 10)            # minor pentatonic, as in #207
PROFILE_COLUMNS = 64
INK_THRESHOLD = 120                 # a pixel darker than 120/255 is ink (tools/facsimile_post.py)
SAMPLE_RATE = 11025
TAIL_SECONDS = 2.0
PEAK = 0.89
RELEASE_VELOCITY = 64
BEND_RANGE = 2                      # semitones, set by RPN 0,0 in the MIDI
PAN_AMOUNT = 0.63                   # pulse pan: CC10 24 (left) and 104 (right), as in #207
MIDI_TEMPOS = (20, 30, 40, 60, 100)
MIDI_MIN_BPM = 4                    # 60,000,000 / BPM must fit the 3-byte MIDI tempo field


class Refused(Exception):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


# ------------------------------------------------------------------ measure (reads the repo once)

VARIORUM_LINE_FIELDS = ("struck", "inserted", "illegible", "uncertain", "struck_chars", "inserted_chars")
VARIORUM_DEFINITIONS = {
    "struck": "[[struck: ...]] passages on the line, the short form [[struck: ?]] included",
    "inserted": "[[ins: ...]] passages on the line, the short form [[ins: ?]] included",
    "illegible": "[[?]] marks, plus each [[struck: ?]] / [[ins: ?]] short form",
    "uncertain": "[[? reading]] marks",
    "struck_chars": "non-space characters inside struck passages, markup removed",
    "inserted_chars": "non-space characters inside inserted passages, markup removed",
    "pieces": "each piece or item on the page (source/canonical.json): its id, kind, number of versions "
              "and number of distinct pages those versions are on",
    "source": "the line's current reading (tools/facsimile_post.py line_text), the same text tools/prosody.py counts",
}
_MARKUP = re.compile(r"\[\[\?\]\]|\[\[[a-z]+: \?\]\]|\[\[[a-z]+:\s?|\[\[\? |\]\]")


def _close(s: str, i: int) -> int:
    """Index of the ]] closing the [[ at i (nesting counted), or -1 (as tools/uncertain_readings.py)."""
    j, d = i + 2, 1
    while j < len(s):
        if s.startswith("[[", j):
            d, j = d + 1, j + 2
        elif s.startswith("]]", j):
            d -= 1
            if d == 0:
                return j
            j += 2
        else:
            j += 1
    return -1


def plain_chars(s: str) -> int:
    return sum(1 for ch in _MARKUP.sub("", s) if not ch.isspace())


def revision_counts(text: str, out: dict | None = None) -> dict:
    """Counts of the revision and uncertainty marks in one line's text (docs/uncertain-readings.md).
    Nested marks are counted too; an unclosed mark ends the count."""
    out = out if out is not None else dict.fromkeys(VARIORUM_LINE_FIELDS, 0)
    i = 0
    while i < len(text):
        if not text.startswith("[[", i):
            i += 1
            continue
        j = _close(text, i)
        if j < 0:
            break
        inner = text[i + 2:j]
        kind = re.match(r"^(struck|ins):\s?", inner)
        if inner == "?":
            out["illegible"] += 1
        elif inner.startswith("? "):
            out["uncertain"] += 1
            revision_counts(inner[2:], out)
        elif kind:
            name = "struck" if kind.group(1) == "struck" else "inserted"
            body = inner[kind.end():]
            out[name] += 1
            if body == "?":
                out["illegible"] += 1
            else:
                out[name + "_chars"] += plain_chars(body)
                revision_counts(body, out)
        i = j + 2
    return out


def piece_witnesses(item: dict, canonical: dict | None = None) -> dict:
    """Count canonical versions and their distinct member pages.

    Studio's legacy ``item.versions`` has one entry per continuation page and
    therefore is not a version inventory.
    """
    if canonical is not None:
        piece = next((p for p in canonical.get("pieces", []) if p.get("id") == item["id"]), None)
        versions = {v.get("id"): v for v in canonical.get("versions", [])}
        if piece is not None:
            records = [versions[v] for v in piece.get("versionIds", []) if v in versions]
            pages = {m.get("pageId") for v in records for m in v.get("members", []) if m.get("pageId")}
            return {"id": item["id"], "kind": item.get("kind") or "",
                    "versions": len(records), "pages": len(pages)}
    pages = {v.get("page") for v in item.get("versions") or [] if v.get("page")}
    return {"id": item["id"], "kind": item.get("kind") or "", "versions": len(item.get("versions") or []),
            "pages": len(pages)}


def measure(page_id: str, root: Path = ROOT) -> dict:
    return measure_with_ids(page_id, root)[0]


def measure_with_ids(page_id: str, root: Path = ROOT) -> tuple:
    """(measurements, line ids): the ids are in the order of the measurements' lines and are kept
    out of the file itself (tools/translation_audio.py aligns a translation's lines by them)."""
    sys.path.insert(0, str(root / "tools"))
    import facsimile_post as fp
    from PIL import Image

    inp = fp.Inputs(root)
    if page_id not in inp.pages:
        raise Refused(f"unknown page {page_id}")
    scan = inp.scan_path(page_id)
    if not scan.exists():
        raise Refused(f"no page scan for {page_id}")
    scan_bytes = scan.read_bytes()
    with Image.open(scan) as im:
        gray = im.convert("L")
    w, h = gray.size
    try:
        pros = fp.prosody.for_page(root, inp.canon, inp.reviews, page_id)
    except fp.prosody.Refused as e:
        raise Refused(str(e))
    counted = fp.prosody.by_line(pros)
    pros_path = fp.prosody.path_for(root, page_id)

    def dark_share(box):
        crop = gray.crop(box)
        n = crop.width * crop.height
        return sum(crop.histogram()[:INK_THRESHOLD]) / n if n else 0.0

    lines, status, ids, revisions = [], {}, [], []
    for s, ls in enumerate(fp.page_blocks(inp, page_id)):
        for ln in ls:
            box = (ln.get("geometry") or {}).get("studioBox")
            if not box:
                continue
            cnt = counted[ln["id"]]
            text, st = fp.line_text(inp, ln)[:2]
            revisions.append(revision_counts(text or ""))
            status[st] = status.get(st, 0) + 1
            x1, y1 = max(0, int(box[0] * w)), max(0, int(box[1] * h))
            x2, y2 = min(w, int(math.ceil(box[2] * w))), min(h, int(math.ceil(box[3] * h)))
            profile = []
            for c in range(PROFILE_COLUMNS):
                cx1 = x1 + (x2 - x1) * c // PROFILE_COLUMNS
                cx2 = x1 + (x2 - x1) * (c + 1) // PROFILE_COLUMNS
                profile.append(round(dark_share((cx1, y1, max(cx1 + 1, cx2), y2)), 4))
            ids.append(ln["id"])
            lines.append({
                "stanza": s,
                "syllables": cnt["syllables"],
                "words": cnt["words"],
                "characters": cnt["characters"],
                "ink": round(dark_share((x1, y1, x2, y2)), 4),
                "box": [round(v, 4) for v in box],
                "ink_profile": profile,
            })
    if not lines:
        raise Refused(f"{page_id} has no measured lines")
    stanzas = sorted({ln["stanza"] for ln in lines})
    # renumber stanzas 0..n-1 in page order (blocks without geometry are skipped)
    remap = {s: i for i, s in enumerate(stanzas)}
    for ln in lines:
        ln["stanza"] = remap[ln["stanza"]]
    hist = gray.histogram()
    return ({
        "schema": MEASUREMENTS_SCHEMA,
        "tool": TOOL_VERSION,
        "page": page_id,
        "vf": inp.vf(page_id),
        "inputs": {
            "source/canonical.json": sha256_bytes(inp.canon_path.read_bytes()),
            "studio/data/review.json": sha256_bytes(inp.review_path.read_bytes()),
            f"site/img/p/{page_id}.jpg": sha256_bytes(scan_bytes),
            f"source/prosody/{page_id}.json": sha256_bytes(pros_path.read_bytes()),
        },
        "definitions": {
            "syllables": f"source/prosody/{page_id}.json (tools/prosody.py): " + fp.prosody.DEFINITIONS["syllables"],
            "words": f"source/prosody/{page_id}.json: " + fp.prosody.DEFINITIONS["words"],
            "characters": f"source/prosody/{page_id}.json: " + fp.prosody.DEFINITIONS["characters"],
            "ink": f"share of pixels darker than {INK_THRESHOLD}/255 inside the line box, on site/img/p/{page_id}.jpg ({w} x {h})",
            "ink_profile": f"the line box cut into {PROFILE_COLUMNS} equal columns, left to right; ink share of each",
            "box": "line box as fractions of the page: x1, y1, x2, y2",
            "ink_cover": f"share of pixels darker than {INK_THRESHOLD}/255 on the whole page image ({w} x {h})",
        },
        "line_status": dict(sorted(status.items())),
        "totals": {
            "stanzas": len(stanzas),
            "lines": len(lines),
            "words": sum(ln["words"] for ln in lines),
            "characters": sum(ln["characters"] for ln in lines),
            "syllables": sum(ln["syllables"] for ln in lines),
            "ink_cover": round(sum(hist[:INK_THRESHOLD]) / float(w * h), 4),
        },
        "syllables_by_stanza": [[ln["syllables"] for ln in lines if ln["stanza"] == s] for s in range(len(stanzas))],
        "scan_sha256": sha256_bytes(scan_bytes),
        "lines": lines,
        "variorum": {
            "definitions": VARIORUM_DEFINITIONS,
            "lines": revisions,
            "totals": {k: sum(r[k] for r in revisions) for k in VARIORUM_LINE_FIELDS},
            "pieces": [piece_witnesses(it, inp.canon) for it in inp.items_on(page_id)],
        },
    }, ids)


def check_measurements(m: dict) -> None:
    if m.get("schema") != MEASUREMENTS_SCHEMA:
        raise Refused("not a poem-audio measurements file")
    lines = m.get("lines") or []
    if not lines:
        raise Refused("measurements carry no lines")
    for ln in lines:
        for k in ("stanza", "syllables", "words", "characters"):
            if not isinstance(ln.get(k), int) or ln[k] < 0:
                raise Refused(f"line field {k} must be a non-negative integer")
        if len(ln.get("box") or []) != 4 or len(ln.get("ink_profile") or []) != PROFILE_COLUMNS:
            raise Refused("line box or ink profile malformed")
        if set(ln) - {"stanza", "syllables", "words", "characters", "ink", "box", "ink_profile"}:
            raise Refused("unexpected line field (measurements carry numbers only)")
    if not re.fullmatch(r"[0-9a-f]{64}", m.get("scan_sha256") or ""):
        raise Refused("scan_sha256 missing")
    if [[ln["syllables"] for ln in lines if ln["stanza"] == s] for s in range(m["totals"]["stanzas"])] != m["syllables_by_stanza"]:
        raise Refused("syllables_by_stanza does not match the lines")
    if "variorum" in m:
        check_variorum(m)


def check_variorum(m: dict) -> None:
    v = m["variorum"]
    if not isinstance(v, dict) or set(v) != {"definitions", "lines", "totals", "pieces"}:
        raise Refused("variorum block malformed")
    rows = v["lines"]
    if not isinstance(rows, list) or len(rows) != len(m["lines"]):
        raise Refused("variorum lines must match the measured lines one for one")
    for r in rows:
        if not isinstance(r, dict) or set(r) != set(VARIORUM_LINE_FIELDS):
            raise Refused("unexpected variorum line field (counts only)")
        if any(not isinstance(r[k], int) or isinstance(r[k], bool) or r[k] < 0 for k in VARIORUM_LINE_FIELDS):
            raise Refused("variorum counts must be non-negative integers")
    if v["totals"] != {k: sum(r[k] for r in rows) for k in VARIORUM_LINE_FIELDS}:
        raise Refused("variorum totals do not match the lines")
    for p in v["pieces"] if isinstance(v["pieces"], list) else [None]:
        if not isinstance(p, dict) or set(p) != {"id", "kind", "versions", "pages"}:
            raise Refused("variorum piece malformed")
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", str(p["id"])) or not re.fullmatch(r"[a-z-]{0,20}", str(p["kind"])):
            raise Refused("variorum piece id or kind malformed (ids only)")
        if any(not isinstance(p[k], int) or isinstance(p[k], bool) or p[k] < 1 for k in ("versions", "pages")):
            raise Refused("variorum piece counts malformed")


# ------------------------------------------------------------------ loops (one cycle each, in ticks)

def degree(j: int, base: int) -> int:
    j = max(0, int(j))
    return clamp(base + SCALE[j % 5] + 12 * (j // 5), 0, 127)


def vel(x: float) -> int:
    """0..1 to a MIDI velocity 40..127."""
    return int(round(40 + 87 * clamp(x, 0.0, 1.0)))


def note(start, dur, pitch, velocity, **extra):
    n = {"start": int(start), "duration": int(dur), "pitch": int(pitch), "velocity": int(velocity),
         "release_velocity": RELEASE_VELOCITY}
    n.update(extra)
    return n


def stanza_ends(m):
    lines = m["lines"]
    return {i for i, ln in enumerate(lines) if i == len(lines) - 1 or lines[i + 1]["stanza"] != ln["stanza"]}


def loop_pulse(m):
    """The syllable grid: one step per syllable, one step rest per line end, three more per stanza
    end. It never sounds; each step is a pulse event that the stack turns into ducking and pan."""
    ends, steps, t = stanza_ends(m), [], 0
    for i, ln in enumerate(m["lines"]):
        for j in range(ln["syllables"]):
            steps.append({"start": t, "accent": j == 0, "line": i})
            t += STEP
        t += STEP
        if i in ends:
            t += 3 * STEP
    return steps, t


def loop_line(m):
    ends, mx, out, t = stanza_ends(m), max(ln["ink"] for ln in m["lines"]) or 1.0, [], 0
    for i, ln in enumerate(m["lines"]):
        d = max(1, ln["words"]) * 2 * STEP
        out.append(note(t, d, degree(ln["syllables"] + 2, 45), vel(ln["ink"] / mx), line=i))
        t += d
        if i in ends:
            t += 4 * STEP
    return out, t


def loop_chars(m):
    ends, mx, out, t = stanza_ends(m), max(ln["characters"] for ln in m["lines"]) or 1, [], 0
    first = {}
    for i, ln in enumerate(m["lines"]):
        first.setdefault(ln["stanza"], i)
        d = max(1, ln["characters"]) * STEP // 2
        out.append(note(t, d, degree(ln["stanza"] + (i - first[ln["stanza"]]), 57), vel(ln["characters"] / mx), line=i))
        t += d + STEP
        if i in ends:
            t += 2 * STEP
    return out, t


def loop_stanza(m):
    out, t = [], 0
    stz = m["totals"]["stanzas"]
    inks = [[ln["ink"] for ln in m["lines"] if ln["stanza"] == s] for s in range(stz)]
    mx = max(sum(x) / len(x) for x in inks) or 1.0
    for s in range(stz):
        ls = [ln for ln in m["lines"] if ln["stanza"] == s]
        d = (sum(ln["syllables"] for ln in ls) + len(ls) + 3) * STEP   # same span as the pulse
        out.append(note(t, d, degree(len(ls), 33), vel(sum(inks[s]) / len(inks[s]) / mx), stanza=s))
        t += d
    return out, t


def loop_score(m, cols_step: int = 2, threshold: float = 0.02):
    """The page read left to right: each line is a voice, sounding over runs of ink."""
    n = len(m["lines"])
    out = []
    for i, ln in enumerate(m["lines"]):
        prof, on = ln["ink_profile"], None
        p = degree(n - 1 - i, 40)
        for c in range(PROFILE_COLUMNS + 1):
            ink = c < PROFILE_COLUMNS and prof[c] > threshold
            if ink and on is None:
                on = c
            if not ink and on is not None:
                dens = sum(prof[on:c]) / (c - on)
                out.append(note(on * cols_step * STEP, (c - on) * cols_step * STEP, p,
                                int(clamp(round(30 + 900 * dens), 1, 127)), line=i))
                on = None
    out.sort(key=lambda e: (e["start"], e["pitch"]))
    return out, PROFILE_COLUMNS * cols_step * STEP


def loop_geometry(m):
    lines = m["lines"]
    hs = [ln["box"][3] - ln["box"][1] for ln in lines]
    lo, hi = min(hs), max(hs)
    minx = min(ln["box"][0] for ln in lines)
    maxx = max(ln["box"][0] for ln in lines)
    out, t = [], 0
    for i, ln in enumerate(lines):
        x1, y1, x2, y2 = ln["box"]
        pan = int(round(127 * ((x1 - minx) / (maxx - minx) if maxx > minx else 0.5)))
        bend = int(round(clamp((x2 - x1 - 0.5) * 2, -1.0, 1.0) * 8191))
        v = vel((y2 - y1 - lo) / (hi - lo) if hi > lo else 0.5)
        out.append(note(t, 8 * STEP, degree(i % 10, 48), v, pan=pan, bend=bend, line=i))
        t += 8 * STEP
    return out, t


def loop_totals(m):
    tot = m["totals"]
    nums = [("stanzas", tot["stanzas"]), ("lines", tot["lines"]), ("words", tot["words"]),
            ("characters", tot["characters"]), ("syllables", tot["syllables"]),
            ("ink_cover_permille", int(round(tot["ink_cover"] * 1000)))]
    out, t = [], 0
    for name, v in nums:
        for d in str(v):
            if d != "0":
                out.append(note(t, 2 * STEP, degree(int(d), 64), vel(int(d) / 9), field=name))
            t += 2 * STEP
        t += 2 * STEP
    return out, t


def loop_fixity(m):
    out, t = [], 0
    for b in bytes.fromhex(m["scan_sha256"]):
        d = ((b & 3) + 1) * STEP
        out.append(note(t, d, degree((b >> 4) % 10, 62), 40 + (b & 15) * 5))
        t += d
    return out, t


def variorum(m):
    if "variorum" not in m:
        raise Refused("these measurements carry no variorum counts: re-run `measure`")
    return m["variorum"]


def loop_revisions(m):
    """The variorum on the pulse grid: each line's span is the pulse's span for that line, so the
    layer stays in phase with the syllables. A line with no marks is silent."""
    rows, ends = variorum(m)["lines"], stanza_ends(m)
    most = {k: max([r[k] for r in rows] + [1]) for k in ("struck_chars", "inserted_chars")}
    out, t = [], 0
    for i, (ln, r) in enumerate(zip(m["lines"], rows)):
        span = ln["syllables"] + 1 + (3 if i in ends else 0)
        marks = ([("struck", degree(9 - k, 45), vel(r["struck_chars"] / most["struck_chars"]))
                  for k in range(r["struck"])]
                 + [("inserted", degree(k, 52), vel(r["inserted_chars"] / most["inserted_chars"]))
                    for k in range(r["inserted"])]
                 + [("illegible", degree(5 + k, 69), 40) for k in range(r["illegible"])]
                 + [("uncertain", degree(k, 69), 64) for k in range(r["uncertain"])])
        for step, (kind, pitch, v) in enumerate(marks[:span]):
            out.append(note(t + step * STEP, STEP, pitch, v, line=i, mark=kind))
        t += span * STEP
    return out, t


def loop_witnesses(m):
    pieces = variorum(m)["pieces"]
    most = max([p["pages"] for p in pieces] + [1])
    out, t = [], 0
    for p in pieces:
        d = p["versions"] * 4 * STEP
        out.append(note(t, d, degree(p["versions"] - 1, 57), vel(p["pages"] / most), piece=p["id"]))
        t += d + 4 * STEP
    return out, max(t, 4 * STEP)


# name: (builder, channel 0-based, GM program 0-based, timbre, gain, what drives it)
LAYERS = {
    "line": (loop_line, 1, 88, "pad", 0.9,
             "one note per line: pitch = scale degree (syllables + 2) from A2; duration = words x eighth; "
             "velocity = line ink scaled 40-127 to the inkiest line; four sixteenths rest at each stanza end"),
    "score": (loop_score, 2, 89, "soft", 0.5,
              "the page read left to right in 64 columns, two sixteenths each: each line a voice (top line "
              "highest, scale degrees from E2), sounding over runs of columns with ink share above 0.02; "
              "velocity = 30 + 900 x mean ink share of the run"),
    "stanza": (loop_stanza, 3, 94, "drone", 0.6,
               "one held note per stanza: pitch = scale degree (lines in the stanza) from A1; duration = the "
               "stanza's span in the pulse (syllables + one rest per line + three); velocity = mean line ink"),
    "chars": (loop_chars, 4, 46, "pluck", 0.6,
              "one note per line: duration = characters x 32nd; pitch = scale degree (stanza number + line "
              "number in the stanza) from A3; velocity = characters scaled to the longest line; one "
              "sixteenth rest after each line, two more at a stanza end"),
    "geometry": (loop_geometry, 5, 91, "pad", 0.5,
                 "one half note per line in line order: pitch = scale degree (line number mod 10) from C3; "
                 "velocity = line-box height; CC10 pan = left edge of the box (leftmost 0, rightmost 127); "
                 "pitch bend = box width (half the page = centre)"),
    "totals": (loop_totals, 6, 11, "bell", 0.5,
               "the page totals (stanzas, lines, words, characters, syllables, ink cover in permille) as "
               "digits: each digit an eighth note, pitch = scale degree (digit) from E4, velocity = digit / 9; "
               "0 is a rest; an eighth rest between numbers"),
    "fixity": (loop_fixity, 7, 8, "square", 0.4,
               "the 32 bytes of the scan's SHA-256: pitch = scale degree (high nibble mod 10) from D4; "
               "duration = (low two bits + 1) sixteenths; velocity = 40 + 5 x low nibble"),
    "revisions": (loop_revisions, 8, 108, "pluck", 0.6,
                  "the variorum marks of each line, on the pulse grid (a line's span = its syllables + 1 "
                  "steps, + 3 at a stanza end): one sixteenth per mark from the line's start, at most one "
                  "per step; struck passages first, falling from scale degree 9 above A2, velocity = struck "
                  "characters scaled to the line with most; then inserted passages, rising from E3, "
                  "velocity = inserted characters scaled likewise; then illegible marks from scale degree 5 "
                  "above A4 at velocity 40 and uncertain readings from A4 at velocity 64; a line with no "
                  "marks is silent"),
    "witnesses": (loop_witnesses, 10, 52, "bell", 0.5,
                  "one note per piece on the page, in page order: duration = versions x quarter note, "
                  "pitch = scale degree (versions - 1) from A3, velocity = pages the versions are on, "
                  "scaled to the piece on most pages; a quarter rest between pieces"),
}
PULSE_DOC = ("the syllable grid: one step (a sixteenth) per syllable, one step rest per line end, three "
             "more per stanza end; accent on a line's first syllable. It makes no sound.")
PULSE_MODES = {
    "duck-pan": "each step ducks the layers (to 0.15 on an accent, 0.5 otherwise) and they recover within the "
                "step (exponential, time constant 0.35 step); pan alternates left and right by line (CC10 24 / 104)",
    "lfo": "a raised-cosine LFO, one cycle per step, ducks the layers (depth 0.85 on an accent, 0.5 otherwise); "
           "pan sweeps as a sine, one cycle per line",
    "pan": "no ducking; pan alternates left and right by line (CC10 24 / 104)",
}

# The OPTIONS. Labels are plain; none is chosen.
OPTIONS = {
    "1": {"layers": ("line", "score", "totals"), "pulse": "duck-pan", "wav_bpm": (30, 60)},
    "2": {"layers": ("stanza", "line", "chars"), "pulse": "lfo", "wav_bpm": (60,)},
    "3": {"layers": ("geometry", "score", "fixity"), "pulse": "pan", "wav_bpm": (60,)},
    "4": {"layers": ("stanza", "line", "chars", "score", "geometry", "totals", "fixity"), "pulse": "duck-pan",
          "wav_bpm": (60,)},
    "5": {"layers": ("line", "revisions", "witnesses"), "pulse": "duck-pan", "wav_bpm": (60,)},
}


def option_label(key: str) -> str:
    o = OPTIONS[key]
    return f"OPTION {key}: " + ", ".join(o["layers"]) + f"; pulse {o['pulse']}"


# ------------------------------------------------------------------ pulse curves (shared by MIDI and WAV)

def pulse_gain(mode: str, accent: bool, phase: float) -> float:
    """Gain at a phase (0..1) inside one pulse step."""
    if mode == "duck-pan":
        depth = 0.85 if accent else 0.5
        return 1.0 - depth * math.exp(-phase / 0.35) if phase < 0.95 else 1.0
    if mode == "lfo":
        depth = 0.85 if accent else 0.5
        return 1.0 - depth * (1.0 + math.cos(2 * math.pi * phase)) / 2.0
    return 1.0


def pulse_pan(mode: str, line: int, phase_in_line: float) -> float:
    if mode == "lfo":
        return PAN_AMOUNT * math.sin(2 * math.pi * phase_in_line)
    return -PAN_AMOUNT if line % 2 == 0 else PAN_AMOUNT


def pan_cc(p: float) -> int:
    return int(clamp(round(64 + 63.5 * p), 0, 127))


# ------------------------------------------------------------------ the score

def build_score(m: dict, key: str) -> dict:
    check_measurements(m)
    if key not in OPTIONS:
        raise Refused(f"unknown option {key}")
    opt = OPTIONS[key]
    pulse, pulse_len = loop_pulse(m)
    layers = {}
    for name in opt["layers"]:
        fn, ch, prog, timbre, gain, doc = LAYERS[name]
        events, length = fn(m)
        layers[name] = {"channel": ch + 1, "program": prog + 1, "timbre": timbre, "gain": gain, "mapping": doc,
                        "length_ticks": length, "events": events}
    longest = max([pulse_len] + [v["length_ticks"] for v in layers.values()])
    timeline = 2 * longest
    for v in layers.values():
        v["completions"] = round(timeline / v["length_ticks"], 3)
    line_len = {}
    for st in pulse:
        line_len[st["line"]] = line_len.get(st["line"], 0) + STEP
    return {
        "schema": SCORE_SCHEMA,
        "tool": TOOL_VERSION,
        "option": key,
        "label": option_label(key),
        "status": "option; not chosen",
        "page": m["page"],
        "vf": m["vf"],
        "measurements_sha256": sha256_bytes(canonical_json(m)),
        "ppq": PPQ,
        "step_ticks": STEP,
        "time_signature": "4/4",
        "key_signature": "A minor",
        "scale": {"name": "minor pentatonic", "semitones": list(SCALE),
                  "degree": "pitch = base + scale[j mod 5] + 12 x (j div 5), clamped to 0-127"},
        "timeline": {"rule": "twice the longest loop: every loop completes at least twice",
                     "ticks": timeline, "longest_loop_ticks": longest,
                     "seconds_by_bpm": {str(b): round(timeline / PPQ * 60.0 / b, 3) for b in MIDI_TEMPOS}},
        "tempo": {"decided": False, "note": "the tempo is the author's decision; MIDI is written at each listed BPM",
                  "midi_bpm": list(MIDI_TEMPOS), "wav_bpm": list(opt["wav_bpm"])},
        "pulse": {"mapping": PULSE_DOC, "mode": opt["pulse"], "mode_mapping": PULSE_MODES[opt["pulse"]],
                  "midi": "CC11 expression at 0, 1/4, 1/2 and 3/4 of each step and back to 127 at its end; CC10 pan (once per line, or four "
                          "times per step for lfo) on every layer channel except a layer that sets its own pan",
                  "length_ticks": pulse_len, "completions": round(timeline / pulse_len, 3), "steps": pulse},
        "channel_setup": {
            "bank_select": "CC0 = 0, CC32 = 0", "program": "per layer (General MIDI, 1-based here, 0-based in the file)",
            "volume": "CC7 = round(127 x layer gain)", "pan": "CC10 = 64 unless the pulse or layer pans",
            "expression": "CC11 = 127 unless the pulse ducks", "reverb": "CC91 = 40", "chorus": "CC93 = 0",
            "pitch_bend_range": "RPN 0,0 = 2 semitones, then RPN null", "pitch_bend": "centre (8192) unless the layer bends",
            "release_velocity": RELEASE_VELOCITY,
        },
        "layers": layers,
        "wav": {"sample_rate": SAMPLE_RATE, "channels": 2, "bits": 16, "tail_seconds": TAIL_SECONDS,
                "normalised_peak": PEAK,
                "timbres": {
                    "pad": "harmonics 1, 0.5, 0.25, 0.1; attack 0.08 s; release 0.6 s",
                    "soft": "harmonics 1, 0.2; attack 0.03 s; release 0.3 s",
                    "drone": "harmonics 1, 0.6, 0.3, 0.15; attack 0.6 s; release 1.2 s",
                    "pluck": "harmonics 1, 0.5, 0.33, 0.25; attack 0.005 s; decay time constant 0.25 s; release 0.2 s",
                    "bell": "harmonics 1, 0, 0.4, 0, 0.2; attack 0.005 s; decay time constant 0.6 s; release 0.4 s",
                    "square": "harmonics 1, 0, 0.33, 0, 0.2; attack 0.01 s; release 0.1 s",
                },
                "stand_in": "synthesised tones; not the author's voice"},
    }


def dump(obj) -> bytes:
    """Indented JSON with every innermost list of numbers or strings, and every small flat object,
    kept on one line."""
    text = json.dumps(obj, indent=1, ensure_ascii=False)
    text = re.sub(r"\[\s*((?:-?[0-9.eE+-]+|true|false|null|\"[^\"\n]*\")(?:,\s*(?:-?[0-9.eE+-]+|true|false|null|\"[^\"\n]*\"))*)\s*\]",
                  lambda mm: "[" + re.sub(r",\s+", ", ", mm.group(1)) + "]", text)
    text = re.sub(r"\{\s*((?:\"[^\"\n]*\": (?:-?[0-9.eE+-]+|true|false|null))(?:,\s*\"[^\"\n]*\": (?:-?[0-9.eE+-]+|true|false|null))*)\s*\}",
                  lambda mm: "{" + re.sub(r",\s+", ", ", mm.group(1)) + "}", text)
    return text.encode() + b"\n"


def canonical_json(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def tiled(events, length, timeline):
    """A loop's events repeated over the timeline; a note never runs past the timeline."""
    out, k = [], 0
    while k * length < timeline:
        off = k * length
        for e in events:
            s = e["start"] + off
            if s >= timeline:
                break
            out.append(dict(e, start=s, duration=min(e["duration"], timeline - s)))
        k += 1
    return out


def pulse_points(score: dict):
    """(tick, gain, pan or None, reset) over the timeline: four points per step from the shared curves,
    then (when the pulse ducks) a reset to full expression at the end of the step, so rests are undocked."""
    p, mode, timeline = score["pulse"], score["pulse"]["mode"], score["timeline"]["ticks"]
    line_start, line_len = {}, {}
    for st in p["steps"]:
        line_start.setdefault(st["line"], st["start"])
        line_len[st["line"]] = line_len.get(st["line"], 0) + STEP
    pts, k, last_line = [], 0, None
    while k * p["length_ticks"] < timeline:
        off = k * p["length_ticks"]
        for st in p["steps"]:
            s = off + st["start"]
            if s >= timeline:
                break
            for q in range(4):
                ph = q / 4.0
                pan = None
                if mode == "lfo":
                    pan = pulse_pan(mode, st["line"], (st["start"] - line_start[st["line"]] + ph * STEP) / line_len[st["line"]])
                elif mode in ("duck-pan", "pan") and q == 0 and (st["line"], k) != last_line:
                    pan = pulse_pan(mode, st["line"], 0.0)
                    last_line = (st["line"], k)
                pts.append((s + q * STEP // 4, pulse_gain(mode, st["accent"], ph), pan, False))
            if mode != "pan" and s + STEP <= timeline:
                pts.append((s + STEP, 1.0, None, True))   # full expression again at the end of the step
        k += 1
    return pts


# ------------------------------------------------------------------ MIDI (Standard MIDI File)

def vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def meta(kind: int, data: bytes) -> bytes:
    return bytes([0xFF, kind]) + vlq(len(data)) + data


def track_chunk(events, end: int) -> bytes:
    body, now = b"", 0
    for tick, _, data in sorted(events, key=lambda e: (e[0], e[1])):
        body += vlq(tick - now) + data
        now = tick
    body += vlq(max(0, end - now)) + meta(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(body)) + body


def cc(ch, num, val):
    return bytes([0xB0 | ch, num, int(clamp(val, 0, 127))])


def midi_file(score: dict, bpm: int) -> bytes:
    timeline = score["timeline"]["ticks"]
    tempo = int(round(60_000_000 / bpm))
    if not MIDI_MIN_BPM <= bpm or tempo > 0xFFFFFF:
        raise Refused(f"MIDI tempo must be at least {MIDI_MIN_BPM} BPM")
    head = [(0, 0, meta(0x03, f"{score['vf']} OPTION {score['option']} {bpm} BPM".encode())),
            (0, 1, meta(0x51, tempo.to_bytes(3, "big"))),
            (0, 2, meta(0x58, bytes([4, 2, 24, 8]))),
            (0, 3, meta(0x59, bytes([0, 1]))),
            (0, 4, meta(0x01, score["label"].encode()))]
    plen = score["pulse"]["length_ticks"]
    head += [(k * plen, 5, meta(0x06, b"pulse cycle %d" % (k + 1))) for k in range(timeline // plen + (timeline % plen > 0))]
    tracks = [track_chunk(head, timeline)]
    self_pan = set()
    for name, ly in score["layers"].items():
        ch = ly["channel"] - 1
        ev = [(0, 0, meta(0x03, f"{name} (ch{ly['channel']})".encode())),
              (0, 1, cc(ch, 0, 0)), (0, 1, cc(ch, 32, 0)), (0, 2, bytes([0xC0 | ch, ly["program"] - 1])),
              (0, 3, cc(ch, 101, 0)), (0, 3, cc(ch, 100, 0)), (0, 3, cc(ch, 6, BEND_RANGE)), (0, 3, cc(ch, 38, 0)),
              (0, 3, cc(ch, 101, 127)), (0, 3, cc(ch, 100, 127)),
              (0, 4, cc(ch, 7, round(127 * ly["gain"]))), (0, 4, cc(ch, 10, 64)), (0, 4, cc(ch, 11, 127)),
              (0, 4, cc(ch, 91, 40)), (0, 4, cc(ch, 93, 0)), (0, 4, bytes([0xE0 | ch, 0x00, 0x40]))]
        for e in tiled(ly["events"], ly["length_ticks"], timeline):
            on, off = e["start"], e["start"] + e["duration"]
            if "pan" in e:
                self_pan.add(ch)
                ev.append((on, 5, cc(ch, 10, e["pan"])))
            if "bend" in e:
                b = e["bend"] + 8192
                ev.append((on, 6, bytes([0xE0 | ch, b & 0x7F, (b >> 7) & 0x7F])))
            ev.append((off, 0 if off > on else 8, bytes([0x80 | ch, e["pitch"], e["release_velocity"]])))
            ev.append((on, 7, bytes([0x90 | ch, e["pitch"], e["velocity"]])))
        tracks.append(track_chunk(ev, timeline))
    chans = [ly["channel"] - 1 for ly in score["layers"].values()]
    ev = [(0, 0, meta(0x03, f"pulse ({score['pulse']['mode']}): CC11 expression, CC10 pan".encode()))]
    for tick, gain, pan, reset in pulse_points(score):
        for ch in chans:
            if score["pulse"]["mode"] != "pan":
                # a reset sorts before a new step's duck at the same tick
                ev.append((tick, 0 if reset else 2, cc(ch, 11, round(127 * gain))))
            if pan is not None and ch not in self_pan:
                ev.append((tick, 1, cc(ch, 10, pan_cc(pan))))
    tracks.append(track_chunk(ev, timeline))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ) + b"".join(tracks)


def parse_midi(data: bytes) -> dict:
    """Read a type 1 file back: header, and per track its notes and controller values."""
    if data[:4] != b"MThd":
        raise Refused("not a MIDI file")
    _, fmt, ntrk, div = struct.unpack(">IHHH", data[4:14])
    pos, tracks = 14, []
    while pos < len(data):
        tag, size = data[pos:pos + 4], struct.unpack(">I", data[pos + 4:pos + 8])[0]
        if tag != b"MTrk":
            raise Refused("unexpected chunk")
        body, i, t, run, tr = data[pos + 8:pos + 8 + size], 0, 0, None, {"notes": 0, "cc": {}, "end": None, "meta": []}
        while i < len(body):
            d = 0
            while True:
                b = body[i]
                i += 1
                d = (d << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            t += d
            st = body[i]
            if st == 0xFF:
                kind = body[i + 1]
                i += 2
                ln = 0
                while True:
                    b = body[i]
                    i += 1
                    ln = (ln << 7) | (b & 0x7F)
                    if not b & 0x80:
                        break
                tr["meta"].append((kind, body[i:i + ln]))
                i += ln
                if kind == 0x2F:
                    tr["end"] = t
                continue
            if st & 0x80:
                run = st
                i += 1
            n = 1 if (run & 0xF0) in (0xC0, 0xD0) else 2
            args = body[i:i + n]
            i += n
            if run & 0xF0 == 0x90 and args[1] > 0:
                tr["notes"] += 1
            if run & 0xF0 == 0xB0:
                tr["cc"].setdefault(args[0], set()).add(args[1])
        if tr["end"] is None:
            raise Refused("track without end-of-track")
        tracks.append(tr)
        pos += 8 + size
    if len(tracks) != ntrk:
        raise Refused("track count mismatch")
    return {"format": fmt, "tracks": tracks, "division": div}


# ------------------------------------------------------------------ WAV (standard library only)

TIMBRES = {
    # harmonics, attack s, release s, decay time constant s (None: sustain)
    "pad": ((1, 0.5, 0.25, 0.1), 0.08, 0.6, None),
    "soft": ((1, 0.2), 0.03, 0.3, None),
    "drone": ((1, 0.6, 0.3, 0.15), 0.6, 1.2, None),
    "pluck": ((1, 0.5, 0.33, 0.25), 0.005, 0.2, 0.25),
    "bell": ((1, 0, 0.4, 0, 0.2), 0.005, 0.4, 0.6),
    "square": ((1, 0, 0.33, 0, 0.2), 0.01, 0.1, None),
}


def render_note(timbre: str, pitch: int, seconds: float, cache: dict, bend: int = 0) -> array:
    """One note; `bend` is a MIDI pitch-bend offset (-8192..8191) over the 2-semitone bend range."""
    key = (timbre, pitch, round(seconds * SAMPLE_RATE), bend)
    if key in cache:
        return cache[key]
    harm, att, rel, dec = TIMBRES[timbre]
    f = 440.0 * 2 ** ((pitch - 69 + BEND_RANGE * bend / 8192.0) / 12.0)
    n_on = max(1, key[2])
    n = n_on + int(rel * SAMPLE_RATE)
    parts = [(h, k + 1) for k, h in enumerate(harm) if h and f * (k + 1) < SAMPLE_RATE / 2]
    norm = sum(h for h, _ in parts) or 1.0
    w = 2 * math.pi * f / SAMPLE_RATE
    a_n = max(1, int(att * SAMPLE_RATE))
    out = array("d", bytes(8 * n))
    level_at_off = None
    for i in range(n):
        if i < n_on:
            e = min(1.0, i / a_n)
            if dec:
                e *= math.exp(-i / (dec * SAMPLE_RATE))
        else:
            if level_at_off is None:
                level_at_off = min(1.0, n_on / a_n) * (math.exp(-n_on / (dec * SAMPLE_RATE)) if dec else 1.0)
            e = level_at_off * (1.0 - (i - n_on) / (n - n_on))
        s = 0.0
        for h, k in parts:
            s += h * math.sin(w * k * i)
        out[i] = e * s / norm
    cache[key] = out
    return out


def render_wav(score: dict, bpm: int) -> bytes:
    spt = 60.0 / bpm / PPQ                       # seconds per tick
    timeline = score["timeline"]["ticks"]
    n = int(round(timeline * spt * SAMPLE_RATE)) + int(TAIL_SECONDS * SAMPLE_RATE)
    bus_pulsed = array("d", bytes(8 * n))        # panned by the pulse
    bus_l = array("d", bytes(8 * n))             # layers that set their own pan
    bus_r = array("d", bytes(8 * n))
    cache = {}
    for ly in score["layers"].values():
        for e in tiled(ly["events"], ly["length_ticks"], timeline):
            x = render_note(ly["timbre"], e["pitch"], e["duration"] * spt, cache, e.get("bend", 0))
            a = int(round(e["start"] * spt * SAMPLE_RATE))
            g = ly["gain"] * e["velocity"] / 127.0
            m = min(len(x), n - a)
            if "pan" in e:
                p = clamp((e["pan"] - 64) / 63.5, -1.0, 1.0)
                gl, gr = g * math.sqrt((1 - p) / 2), g * math.sqrt((1 + p) / 2)
                for i in range(m):
                    v = x[i]
                    bus_l[a + i] += gl * v
                    bus_r[a + i] += gr * v
            else:
                for i in range(m):
                    bus_pulsed[a + i] += g * x[i]
    # pulse: gain and pan curves, sample by sample from the same functions the MIDI samples
    mode = score["pulse"]["mode"]
    gain = array("d", [1.0]) * n
    pan = array("d", bytes(8 * n))
    p = score["pulse"]
    line_start, line_len = {}, {}
    for st in p["steps"]:
        line_start.setdefault(st["line"], st["start"])
        line_len[st["line"]] = line_len.get(st["line"], 0) + STEP
    step_n = STEP * spt * SAMPLE_RATE
    k, cur_pan = 0, 0.0
    while k * p["length_ticks"] < timeline:
        off = k * p["length_ticks"]
        steps = p["steps"]
        for j, st in enumerate(steps):
            s_tick = off + st["start"]
            if s_tick >= timeline:
                break
            a = int(round(s_tick * spt * SAMPLE_RATE))
            nxt = steps[j + 1]["start"] + off if j + 1 < len(steps) else off + p["length_ticks"]
            b = min(n, int(round(min(nxt, timeline) * spt * SAMPLE_RATE)))
            lp = line_len[st["line"]]
            for i in range(a, b):
                ph = (i - a) / step_n
                if ph < 1.0:
                    gain[i] = pulse_gain(mode, st["accent"], ph)
                if mode == "lfo":
                    cur_pan = pulse_pan(mode, st["line"], min(1.0, (st["start"] - line_start[st["line"]] + ph * STEP) / lp))
                else:
                    cur_pan = pulse_pan(mode, st["line"], 0.0)
                pan[i] = cur_pan
        k += 1
    for i in range(min(n, int(round(timeline * spt * SAMPLE_RATE))), n):
        pan[i] = cur_pan                         # the tail holds the last pan
    # a 4 ms smoothing of the gain edges, so a duck does not click
    sm = max(1, int(0.004 * SAMPLE_RATE))
    acc, g2 = 0.0, array("d", bytes(8 * n))
    for i in range(n):
        acc += gain[i] - (gain[i - sm] if i >= sm else 1.0)
        g2[i] = 1.0 + acc / sm
    left = array("d", bytes(8 * n))
    right = array("d", bytes(8 * n))
    peak = 0.0
    for i in range(n):
        g = g2[i]
        v = bus_pulsed[i] * g
        pp = pan[i]
        lv = v * math.sqrt((1 - pp) / 2) + bus_l[i] * g
        rv = v * math.sqrt((1 + pp) / 2) + bus_r[i] * g
        left[i], right[i] = lv, rv
        peak = max(peak, abs(lv), abs(rv))
    scale = PEAK * 32767 / (peak or 1.0)
    frames = array("h", bytes(4 * n))
    for i in range(n):
        frames[2 * i] = int(round(left[i] * scale))
        frames[2 * i + 1] = int(round(right[i] * scale))
    if sys.byteorder != "little":
        frames.byteswap()
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(frames.tobytes())
    return buf.getvalue()


# ------------------------------------------------------------------ writing

def write_option(m: dict, key: str, out: Path, midi_bpm=MIDI_TEMPOS, wav_bpm=None) -> dict:
    score = build_score(m, key)
    if wav_bpm is None:
        wav_bpm = OPTIONS[key]["wav_bpm"]
    for b in midi_bpm:
        if not MIDI_MIN_BPM <= b <= 400:
            raise Refused(f"MIDI tempo must be {MIDI_MIN_BPM}-400 BPM")
    for b in wav_bpm:
        if not 1 <= b <= 400:
            raise Refused("WAV tempo must be 1-400 BPM")
    score["tempo"]["midi_bpm"] = list(midi_bpm)
    score["tempo"]["wav_bpm"] = list(wav_bpm)
    score["timeline"]["seconds_by_bpm"] = {str(b): round(score["timeline"]["ticks"] / PPQ * 60.0 / b, 3)
                                           for b in sorted(set(midi_bpm) | set(wav_bpm))}
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{m['vf']}_option-{key}"
    files = {}
    body = dump(score)
    (out / "score.json").write_bytes(body)
    files["score.json"] = sha256_bytes(body)
    for b in midi_bpm:
        data = midi_file(score, b)
        parse_midi(data)
        name = f"{stem}_{b:03d}bpm.mid"
        (out / name).write_bytes(data)
        files[name] = sha256_bytes(data)
    for b in wav_bpm:
        data = render_wav(score, b)
        name = f"{stem}_{b:03d}bpm.wav"
        (out / name).write_bytes(data)
        files[name] = sha256_bytes(data)
    return {"option": key, "label": score["label"], "status": score["status"], "files": files,
            "timeline_ticks": score["timeline"]["ticks"], "seconds_by_bpm": score["timeline"]["seconds_by_bpm"]}


def write_options(m: dict, out: Path, keys=None) -> dict:
    keys = keys or list(OPTIONS)
    index = {"tool": TOOL_VERSION, "page": m["page"], "vf": m["vf"],
             "measurements_sha256": sha256_bytes(canonical_json(m)),
             "note": "options for the author; none is chosen; tones are stand-ins, not the author's voice",
             "options": [write_option(m, k, out / f"option-{k}") for k in keys]}
    body = dump(index)
    (out / "index.json").write_bytes(body)
    return index


def load_measurements(path: Path) -> dict:
    try:
        m = json.loads(Path(path).read_text())
    except (OSError, ValueError) as e:
        raise Refused(f"measurements unreadable: {e}")
    check_measurements(m)
    return m


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("measure", help="write a page's measurements (numbers only) from the repository data")
    a.add_argument("page")
    a.add_argument("--out", required=True, type=Path)
    b = sub.add_parser("render", help="one option: score.json, MIDI at each --bpm, WAV at each --wav-bpm")
    b.add_argument("measurements", type=Path)
    b.add_argument("--option", required=True, choices=sorted(OPTIONS))
    b.add_argument("--bpm", type=int, nargs="+", default=list(MIDI_TEMPOS))
    b.add_argument("--wav-bpm", type=int, nargs="*", default=None)
    b.add_argument("--out", required=True, type=Path)
    c = sub.add_parser("options", help="every option with its default tempos, plus index.json")
    c.add_argument("measurements", type=Path)
    c.add_argument("--out", required=True, type=Path)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        if args.cmd == "measure":
            m = measure(args.page)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(dump(m))
            print(f"wrote {args.out}: {m['totals']}")
        elif args.cmd == "render":
            r = write_option(load_measurements(args.measurements), args.option, args.out, args.bpm, args.wav_bpm)
            print(json.dumps(r, indent=1))
        else:
            idx = write_options(load_measurements(args.measurements), args.out)
            for o in idx["options"]:
                print(o["label"], o["seconds_by_bpm"])
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    return 0


if __name__ == "__main__":
    sys.exit(main())
