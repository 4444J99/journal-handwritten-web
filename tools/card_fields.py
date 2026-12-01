#!/usr/bin/env python3
"""Computed fields of the catalogue card record (journal-handwritten-web #222).

tools/facsimile_post.py build_card() calls build_record() and writes its result as the
`record` member of each package's card.json, beside the displayed domains
(facsimile_post.DOMAINS). Since #248 the displayed time, scan, prosody and planets rows are
drawn from this record, so the slides and the caption show its values in the card layout; the
record keeps the full values (evidence lists, every chart field) with their provenance.

Every field in the record is an object {"value": ..., "provenance": "..."}. The provenance
names where the value came from: a computation in this file (with its version), a set value
in release/facsimile/set-C.json, the scan provenance recorded from #207, the weather cache,
or the chronology. Values are deterministic: the same inputs give the same record. Nothing
here reads the clock or the network.

Blocks:
  prosody        measured from the transcription (the author's correction where a review holds
                 one, else the machine reading): lines, stanzas, stanza shape, syllables per line,
                 per stanza and in total (vowel-group count), and a metre guess whose confidence
                 is a number, not prose.
  scan           the scan provenance: recorded value, date, clock time, time zone, precision,
                 basis, archive, device, pixel size, what the files embed.
  planets        geocentric ecliptic longitudes of the Sun, Moon and planets for each event dated
                 to the day (the scan; the writing once it is known to the day), by P. Schlyter's
                 published low-precision method. No network.
  weather        only when the writing is dated to the day and its place is known at city level,
                 and then only from release/facsimile/weather-cache.json, whose source is named
                 there; otherwise the value is "unknown" with the reason.
  date_estimate  earliest and latest dates of writing, each with its evidence. The scan time is
                 never a bound (the Two-Clock Rule, tools/build_chronology.py).
  card           the provenance of every displayed card field.

    python3 tools/card_fields.py planets 2015-09-17T21:50     # print a chart (UTC window, see below)
    python3 tools/card_fields.py weather-add --date D --place "City, Region, Country" --lat X --lon Y
                                                               # fetch one day into the weather cache

`weather-add` is the only network use and is run by hand; coordinates are used for the request
and never stored (city level only, the #207 suggestion).
"""
from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECORD_VERSION = "card-record/1"
WEATHER_CACHE = ROOT / "release" / "facsimile" / "weather-cache.json"
CHRONOLOGY = ROOT / "source" / "chronology.json"
UNKNOWN = "unknown"

PROSODY_PROV = "computed: tools/card_fields.py prosody/1 from the transcription (author's correction where reviewed, else the machine reading)"
SYLLABLE_PROV = PROSODY_PROV + "; syllables are vowel groups (a e i o u y), the card's own basis"
METRE_PROV = "computed: tools/card_fields.py metre/1 from syllables per line (no stress dictionary: the foot is not measured)"
PLANET_PROV = "computed: tools/card_fields.py planets/1, P. Schlyter, 'How to compute planetary positions' (stjarnhimlen.se/comp/ppcomp.html), offline"
SET_PROV = "set value: release/facsimile/set-C.json"
SCAN_PROV = "scan provenance: release/facsimile/set-C.json scan_provenance (the 2026-11-29 record, #207 'Scan provenance')"
DATE_PROV = "computed: tools/card_fields.py date-estimate/1"

STANZA_NAMES = {1: "monostich", 2: "couplet", 3: "tercet", 4: "quatrain", 5: "quintain", 6: "sestet",
                7: "septet", 8: "octave"}
LINE_NAMES = {1: "monometer", 2: "dimeter", 3: "trimeter", 4: "tetrameter", 5: "pentameter", 6: "hexameter",
              7: "heptameter", 8: "octameter"}


def field(value, provenance: str) -> dict:
    return {"value": value, "provenance": provenance}


# ------------------------------------------------------------------ prosody

def syllables(word: str) -> int:
    """Vowel groups; the same count as facsimile_post.syllables (kept here so this module stands alone)."""
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    return max(1, len(re.findall(r"[aeiouy]+", w)))


def metre_guess(per_line: list[int]) -> dict:
    """A guess at the metre from syllable counts alone.

    mode       the most common syllable count (ties: the smaller)
    share      the share of lines within one syllable of the mode
    guess      "regular" when share >= 0.75 and at least 4 lines, "irregular" when share < 0.5,
               "undetermined" otherwise or with fewer than 4 lines
    confidence for "regular": share; for "irregular": 1 - share; for "undetermined": 0
    length     the line-length name a binary foot would give the mode (mode / 2, rounded half up),
               reported only for "regular"
    """
    counts = [c for c in per_line if c > 0]
    n = len(counts)
    if n == 0:
        return {"guess": "undetermined", "confidence": 0.0, "mode": None, "share": None, "length": None,
                "lines": 0, "mean": None, "spread": None}
    freq = {}
    for c in counts:
        freq[c] = freq.get(c, 0) + 1
    mode = min(freq, key=lambda c: (-freq[c], c))
    share = round(sum(1 for c in counts if abs(c - mode) <= 1) / n, 3)
    mean = sum(counts) / n
    spread = round(math.sqrt(sum((c - mean) ** 2 for c in counts) / n), 3)
    if n >= 4 and share >= 0.75:
        guess, conf = "regular", share
    elif n >= 4 and share < 0.5:
        guess, conf = "irregular", round(1 - share, 3)
    else:
        guess, conf = "undetermined", 0.0
    length = LINE_NAMES.get(int(mode / 2 + 0.5)) if guess == "regular" else None
    return {"guess": guess, "confidence": conf, "mode": mode, "share": share, "length": length,
            "lines": n, "mean": round(mean, 3), "spread": spread}


def prosody(stanzas: list[list[str]]) -> dict:
    """stanzas: the line texts of each block, in order."""
    per_line = [[sum(syllables(w) for w in t.split()) for t in ls] for ls in stanzas]
    shape = [len(ls) for ls in stanzas]
    if not shape:
        kind = None
    elif len(set(shape)) == 1:
        kind = "uniform " + STANZA_NAMES.get(shape[0], f"{shape[0]}-line")
    else:
        kind = "mixed"
    return {
        "lines": field(sum(shape), PROSODY_PROV),
        "stanzas": field(len(shape), PROSODY_PROV),
        "stanza_shape": field({"lines_per_stanza": shape, "kind": kind}, PROSODY_PROV),
        "syllables_per_line": field(per_line, SYLLABLE_PROV),
        "syllables_per_stanza": field([sum(s) for s in per_line], SYLLABLE_PROV),
        "syllables_total": field(sum(sum(s) for s in per_line), SYLLABLE_PROV),
        "metre": field(metre_guess([c for s in per_line for c in s]), METRE_PROV),
    }


# ------------------------------------------------------------------ planets

def _rev(x: float) -> float:
    return x % 360.0


def _sin(d):
    return math.sin(math.radians(d))


def _cos(d):
    return math.cos(math.radians(d))


def _elements(d: float) -> dict:
    """Schlyter's orbital elements (N, i, w, a, e, M), degrees and AU (Moon: Earth radii), at day number d."""
    return {
        "Sun": (0.0, 0.0, 282.9404 + 4.70935e-5 * d, 1.0, 0.016709 - 1.151e-9 * d, 356.0470 + 0.9856002585 * d),
        "Moon": (125.1228 - 0.0529538083 * d, 5.1454, 318.0634 + 0.1643573223 * d, 60.2666, 0.054900,
                 115.3654 + 13.0649929509 * d),
        "Mercury": (48.3313 + 3.24587e-5 * d, 7.0047 + 5.00e-8 * d, 29.1241 + 1.01444e-5 * d, 0.387098,
                    0.205635 + 5.59e-10 * d, 168.6562 + 4.0923344368 * d),
        "Venus": (76.6799 + 2.46590e-5 * d, 3.3946 + 2.75e-8 * d, 54.8910 + 1.38374e-5 * d, 0.723330,
                  0.006773 - 1.302e-9 * d, 48.0052 + 1.6021302244 * d),
        "Mars": (49.5574 + 2.11081e-5 * d, 1.8497 - 1.78e-8 * d, 286.5016 + 2.92961e-5 * d, 1.523688,
                 0.093405 + 2.516e-9 * d, 18.6021 + 0.5240207766 * d),
        "Jupiter": (100.4542 + 2.76854e-5 * d, 1.3030 - 1.557e-7 * d, 273.8777 + 1.64505e-5 * d, 5.20256,
                    0.048498 + 4.469e-9 * d, 19.8950 + 0.0830853001 * d),
        "Saturn": (113.6634 + 2.38980e-5 * d, 2.4886 - 1.081e-7 * d, 339.3939 + 2.97661e-5 * d, 9.55475,
                   0.055546 - 9.499e-9 * d, 316.9670 + 0.0334442282 * d),
        "Uranus": (74.0005 + 1.3978e-5 * d, 0.7733 + 1.9e-8 * d, 96.6612 + 3.0565e-5 * d, 19.18171 - 1.55e-8 * d,
                   0.047318 + 7.45e-9 * d, 142.5905 + 0.011725806 * d),
        "Neptune": (131.7806 + 3.0173e-5 * d, 1.7700 - 2.55e-7 * d, 272.8461 - 6.027e-6 * d, 30.05826 + 3.313e-8 * d,
                    0.008606 + 2.15e-9 * d, 260.2471 + 0.005995147 * d),
    }


def _orbit(N, i, w, a, e, M):
    """Heliocentric (geocentric for the Moon) ecliptic x, y, z and the mean anomaly, from the elements."""
    M = _rev(M)
    E = M + math.degrees(e * _sin(M) * (1.0 + e * _cos(M)))
    for _ in range(50):
        dE = (E - math.degrees(e * _sin(E)) - M) / (1.0 - e * _cos(E))
        E -= dE
        if abs(dE) < 1e-9:
            break
    xv, yv = a * (_cos(E) - e), a * math.sqrt(1.0 - e * e) * _sin(E)
    v, r = math.degrees(math.atan2(yv, xv)), math.hypot(xv, yv)
    x = r * (_cos(N) * _cos(v + w) - _sin(N) * _sin(v + w) * _cos(i))
    y = r * (_sin(N) * _cos(v + w) + _cos(N) * _sin(v + w) * _cos(i))
    z = r * _sin(v + w) * _sin(i)
    return x, y, z, r, v


def day_number(when: dt.datetime) -> float:
    """Schlyter's d: days from 1999-12-31 00:00 UT (Julian Date - 2451543.5). `when` is naive UTC."""
    epoch = dt.datetime(1999, 12, 31)
    return (when - epoch).total_seconds() / 86400.0


def longitudes(when: dt.datetime) -> dict:
    """Geocentric ecliptic longitude (degrees, ecliptic and equinox of date) of each body at naive-UTC `when`."""
    d = day_number(when)
    el = _elements(d)
    Ns, _is, ws, as_, es, Ms = el["Sun"]
    xs, ys, _zs, rs, vs = _orbit(Ns, _is, ws, as_, es, Ms)
    lon_sun = _rev(vs + ws)
    xs, ys = rs * _cos(lon_sun), rs * _sin(lon_sun)
    out = {"Sun": lon_sun}

    Nm, im, wm, am, em, Mm = el["Moon"]
    x, y, z, _r, _v = _orbit(Nm, im, wm, am, em, Mm)
    Ms_, Mm_ = _rev(Ms), _rev(Mm)
    Ls, Lm = _rev(Ms + ws), _rev(Mm + wm + Nm)
    D, F = _rev(Lm - Ls), _rev(Lm - Nm)
    lon = math.degrees(math.atan2(y, x))
    lon += (-1.274 * _sin(Mm_ - 2 * D) + 0.658 * _sin(2 * D) - 0.186 * _sin(Ms_) - 0.059 * _sin(2 * Mm_ - 2 * D)
            - 0.057 * _sin(Mm_ - 2 * D + Ms_) + 0.053 * _sin(Mm_ + 2 * D) + 0.046 * _sin(2 * D - Ms_)
            + 0.041 * _sin(Mm_ - Ms_) - 0.035 * _sin(D) - 0.031 * _sin(Mm_ + Ms_) - 0.015 * _sin(2 * F - 2 * D)
            + 0.011 * _sin(Mm_ - 4 * D))
    out["Moon"] = _rev(lon)

    Mj, Msat, Mu = _rev(el["Jupiter"][5]), _rev(el["Saturn"][5]), _rev(el["Uranus"][5])
    for body in ("Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"):
        x, y, z, _r, _v = _orbit(*el[body])
        hlon = math.degrees(math.atan2(y, x))
        hlat = math.degrees(math.atan2(z, math.hypot(x, y)))
        r = math.sqrt(x * x + y * y + z * z)
        if body == "Jupiter":
            hlon += (-0.332 * _sin(2 * Mj - 5 * Msat - 67.6) - 0.056 * _sin(2 * Mj - 2 * Msat + 21)
                     + 0.042 * _sin(3 * Mj - 5 * Msat + 21) - 0.036 * _sin(Mj - 2 * Msat) + 0.022 * _cos(Mj - Msat)
                     + 0.023 * _sin(2 * Mj - 3 * Msat + 52) - 0.016 * _sin(Mj - 5 * Msat - 69))
        elif body == "Saturn":
            hlon += (0.812 * _sin(2 * Mj - 5 * Msat - 67.6) - 0.229 * _cos(2 * Mj - 4 * Msat - 2)
                     + 0.119 * _sin(Mj - 2 * Msat - 3) + 0.046 * _sin(2 * Mj - 6 * Msat - 69)
                     + 0.014 * _sin(Mj - 3 * Msat + 32))
            hlat += -0.020 * _cos(2 * Mj - 4 * Msat - 2) + 0.018 * _sin(2 * Mj - 6 * Msat - 49)
        elif body == "Uranus":
            hlon += 0.040 * _sin(Msat - 2 * Mu + 6) + 0.035 * _sin(Msat - 3 * Mu + 33) - 0.015 * _sin(Mj - Mu + 20)
        x = r * _cos(hlon) * _cos(hlat)
        y = r * _sin(hlon) * _cos(hlat)
        out[body] = _rev(math.degrees(math.atan2(y + ys, x + xs)))
    return out


SIGNS = ("Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn",
         "Aquarius", "Pisces")
BODIES = ("Sun", "Moon", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune")


def _sep(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def utc_window(stamp: str) -> tuple[dt.datetime, dt.datetime, str]:
    """Every UTC instant a local date or date-and-time with no time zone can mean (zones UTC-12 to UTC+14)."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", stamp):
        t = dt.datetime.fromisoformat(stamp)
        return t - dt.timedelta(hours=14), t + dt.timedelta(hours=12), "minute"
    day = dt.date.fromisoformat(stamp)
    t0 = dt.datetime(day.year, day.month, day.day)
    return t0 - dt.timedelta(hours=14), t0 + dt.timedelta(hours=36), "day"


def chart(stamp: str) -> dict:
    """Positions at the middle of the UTC window `stamp` can mean, each with the most it moves across the window."""
    lo, hi, precision = utc_window(stamp)
    mid = lo + (hi - lo) / 2
    steps = int((hi - lo).total_seconds() // 3600)
    samples = [longitudes(lo + dt.timedelta(hours=h)) for h in range(steps + 1)]
    at = longitudes(mid)
    bodies = {}
    for b in BODIES:
        lon = at[b]
        bodies[b] = {"longitude": round(lon, 2), "sign": SIGNS[int(lon // 30) % 12],
                     "degree_in_sign": round(lon % 30, 2),
                     "uncertainty": round(max(_sep(lon, s[b]) for s in samples), 2)}
    elong = _rev(at["Moon"] - at["Sun"])
    return {"stamp": stamp, "precision": precision, "time_zone": UNKNOWN,
            "utc_window": [lo.isoformat(timespec="minutes"), hi.isoformat(timespec="minutes")],
            "computed_at_utc": mid.isoformat(timespec="minutes"),
            "frame": "geocentric ecliptic longitude, tropical, equinox of date, degrees",
            "bodies": bodies, "moon_elongation": round(elong, 2),
            "moon_illuminated": round((1 - _cos(elong)) / 2, 3),
            "accuracy": "method within 5 arcminutes (Moon) and 3 (other bodies) of a full ephemeris, 1990-2026 (tests/test_card_fields.py); 'uncertainty' is the most a body moves across the UTC window"}


# ------------------------------------------------------------------ scan

def scan_block(tval: dict, set_doc: dict) -> dict:
    """tval: the set's time values with the spread's overrides applied."""
    prov = set_doc.get("scan_provenance") or {}
    stamp = tval.get("scanned")
    date = clock = None
    precision = UNKNOWN
    if isinstance(stamp, str):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", stamp):
            date, clock, precision = stamp[:10], stamp[11:], "minute"
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
            date, precision = stamp, "day"
    return {
        "recorded": field(stamp, SET_PROV + " time.scanned (spread override where one is given)"),
        "date": field(date, SET_PROV + " time.scanned, date part"),
        "clock_time": field(clock if clock else UNKNOWN, SET_PROV + " time.scanned, time part" if clock
                            else SET_PROV + ": no file time recorded for this spread"),
        "time_zone": field(prov.get("time_zone", UNKNOWN), SCAN_PROV),
        "precision": field(precision, "computed: tools/card_fields.py scan/1 from the recorded value"),
        "basis": field(tval.get("scanned.basis"), SET_PROV + " time.scanned.basis"),
        "device": field(tval.get("scanned.device"), SET_PROV + " time.scanned.device"),
        "archive": field(prov.get("archive", UNKNOWN), SCAN_PROV),
        "spread_pixels": field(prov.get("spread_pixels", UNKNOWN), SCAN_PROV),
        "resolution": field(prov.get("resolution", UNKNOWN), SCAN_PROV),
        "embedded_metadata": field(prov.get("embedded_metadata", UNKNOWN), SCAN_PROV),
    }


# ------------------------------------------------------------------ date estimate

_PART = r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?"


def _bound(y, m, d, end: bool) -> str:
    """The first (or, with end, the last) day a year, year-month or full date can mean."""
    y = int(y)
    if m is None:
        return f"{y:04d}-12-31" if end else f"{y:04d}-01-01"
    m = int(m)
    if d is None:
        last = calendar.monthrange(y, m)[1]
        return f"{y:04d}-{m:02d}-{last if end else 1:02d}"
    return dt.date(y, m, int(d)).isoformat()


def parse_estimate(text) -> tuple[str, str] | None:
    """The 'written' forms the lighter gate accepts (facsimile_gate.WRITTEN_RE), as (earliest, latest) days:
    '2014 est.', '2014/2015 est.', and ranges of years, months or days such as '2014-05/2014-06' or
    '2014-05-24/2014-05-24'. None for anything else, or a date that does not exist."""
    if not isinstance(text, str):
        return None
    try:
        m = re.fullmatch(r"(\d{4})(?:/(\d{4}))? est\.", text)
        if m:
            return _bound(m.group(1), None, None, False), _bound(m.group(2) or m.group(1), None, None, True)
        m = re.fullmatch(_PART + "/" + _PART, text)
        if m:
            g = m.groups()
            lo, hi = _bound(*g[:3], end=False), _bound(*g[3:], end=True)
            return (lo, hi) if lo <= hi else None
    except ValueError:
        return None
    return None


def _anchor_photo(entry: dict, entries: list) -> list[str]:
    """The photo that dates a photo_anchored window: the earliest dated photo witness of any piece on the
    same page (build_chronology anchors a page by its earliest confirmed photo), not the neighbours."""
    surface = ((entry.get("witnesses") or {}).get("codex_scan") or {}).get("surface_id")
    dated = []
    for e in entries:
        w = e.get("witnesses") or {}
        if e is not entry and (surface is None or (w.get("codex_scan") or {}).get("surface_id") != surface):
            continue
        for ph in w.get("photo_witnesses") or []:
            if ph.get("witnessed_at") and ph.get("photo_id"):
                dated.append((ph["witnessed_at"], ph["photo_id"]))
    return [min(dated)[1]] if dated else []


def chronology_windows(piece_ids: list[str], chron: dict | None, page_id: str | None = None) -> list[dict]:
    """Dated windows source/chronology.json gives for these pieces (confirmed photo witnesses only).

    With page_id, only windows whose entry sits on that page (witnesses.codex_scan.surface_id): a piece
    with versions on several pages is dated on its primary page, and that window is not evidence for
    the writing of another page."""
    out = []
    entries = (chron or {}).get("physical_codex_order", []) or []
    for e in entries:
        if e.get("piece_id") not in piece_ids:
            continue
        surface = ((e.get("witnesses") or {}).get("codex_scan") or {}).get("surface_id")
        if page_id is not None and surface != page_id:
            continue
        c = e.get("chronology") or {}
        if c.get("date_basis") in ("photo_anchored", "interpolated") and c.get("est_start") and c.get("est_end"):
            if c["date_basis"] == "photo_anchored":
                anchors = _anchor_photo(e, entries)
            else:
                anchors = [a for a in (c.get("anchor_prev"), c.get("anchor_next")) if a]
            out.append({"piece": e["piece_id"], "basis": c["date_basis"], "start": c["est_start"],
                        "end": c["est_end"], "anchors": anchors})
    return sorted(out, key=lambda w: (w["piece"], w["start"], w["end"]))


def date_estimate(tval: dict, piece_ids: list[str], chron: dict | None, page_id: str | None = None) -> dict:
    """Earliest and latest dates of writing, each with the evidence that sets it.

    Bounds start from the set's 'written' estimate and are narrowed by any dated window the
    chronology gives a piece on the page. The scan time is never used (Two-Clock Rule).
    """
    earliest = latest = None
    ev_lo, ev_hi = [], []
    est = parse_estimate(tval.get("written"))
    if est:
        earliest, latest = est
        src = f"set estimate written '{tval.get('written')}' ({SET_PROV}), basis {tval.get('written.basis') or 'null'}"
        ev_lo.append(src)
        ev_hi.append(src)
    for w in chronology_windows(piece_ids, chron, page_id):
        src = f"source/chronology.json {w['piece']} {w['basis']} {w['start']}..{w['end']}" + (
            " anchors " + " ".join(w["anchors"]) if w["anchors"] else "")
        if earliest is None or w["start"] > earliest:
            earliest = w["start"]
            ev_lo = [src]
        elif w["start"] == earliest:
            ev_lo.append(src)
        if latest is None or w["end"] < latest:
            latest = w["end"]
            ev_hi = [src]
        elif w["end"] == latest:
            ev_hi.append(src)
    conflict = earliest is not None and latest is not None and earliest > latest
    if earliest and latest and not conflict:
        precision = "day" if earliest == latest else "range"
        span = (dt.date.fromisoformat(latest) - dt.date.fromisoformat(earliest)).days + 1
    else:
        precision, span = UNKNOWN, None
    return {
        "earliest": field(earliest or UNKNOWN, DATE_PROV + " (see earliest_evidence)"),
        "earliest_evidence": field(ev_lo, DATE_PROV),
        "latest": field(latest or UNKNOWN, DATE_PROV + " (see latest_evidence)"),
        "latest_evidence": field(ev_hi, DATE_PROV),
        "span_days": field(span, DATE_PROV),
        "precision": field("conflict" if conflict else precision, DATE_PROV),
        "excluded": field(["scan time: scan provenance is never a composition bound (Two-Clock Rule)"], DATE_PROV),
    }


# ------------------------------------------------------------------ weather

def load_cache(path: Path = WEATHER_CACHE) -> dict:
    if not path.is_file():
        return {"source": None, "entries": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def weather_block(written_day: str | None, place, cache: dict) -> dict:
    prov = "weather cache: release/facsimile/weather-cache.json"
    missing = []
    if not written_day:
        missing.append("no date of writing known to the day")
    if not isinstance(place, str) or not place.strip() or place == "null":
        missing.append("no city-level place of writing")
    if missing:
        return {"value": UNKNOWN, "reason": "; ".join(missing), "source": None, "provenance": prov}
    key = f"{written_day}|{place}"
    entry = (cache.get("entries") or {}).get(key)
    if not entry:
        return {"value": UNKNOWN, "reason": f"no cached entry for {key}", "source": cache.get("source"),
                "provenance": prov}
    return {"value": entry, "reason": None, "source": cache.get("source"), "provenance": prov + f" entry {key}"}


# ------------------------------------------------------------------ the record

CARD_PROVENANCE = {
    "object.domain": "fixed label", "object.id": "permanent identifier: site/data/ids.json (page entry, scheme vf-1)",
    "object.source": SET_PROV, "object.locus": "computed: notebook order, page side and spread (source/canonical.json)",
    "object.class": SET_PROV, "object.medium": SET_PROV,
    "object.frame.page": "computed: the page's crop box on its spread (source/canonical.json reader.sp.cb)",
    "object.frame.spread": SET_PROV, "object.original": SET_PROV,
    "object.fixity": "computed: sha256 of site/img/p/<page>.jpg, first 16 hex digits",
    "time.domain": "fixed label", "time.written": SET_PROV, "time.written.basis": SET_PROV,
    "time.written.place": SET_PROV,
    "time.earliest": "record.date_estimate.earliest", "time.earliest.basis": "record.date_estimate.earliest_evidence, shortened (the first, and how many more)",
    "time.latest": "record.date_estimate.latest", "time.latest.basis": "record.date_estimate.latest_evidence, shortened (the first, and how many more)",
    "time.precision": "record.date_estimate.precision", "time.weather": "record.weather",
    "time.entered": "input: --date (the slated day)",
    "scan.domain": "fixed label", "scan.date": "record.scan.date", "scan.time": "record.scan.clock_time",
    "scan.zone": "record.scan.time_zone", "scan.precision": "record.scan.precision", "scan.basis": "record.scan.basis",
    "scan.device": "record.scan.device", "scan.resolution": "record.scan.resolution",
    "scan.embedded": "record.scan.embedded_metadata",
    "text.domain": "fixed label", "text.piece": "studio/data/review.json items on the page",
    "text.genre": "studio/data/review.json item kinds", "text.related": "studio/data/review.json versions on other pages",
    "text.stanzas": PROSODY_PROV, "text.lines": PROSODY_PROV, "text.words": PROSODY_PROV,
    "text.characters": PROSODY_PROV + "; spaces not counted",
    "text.ink.cover": "computed: share of scan pixels darker than 120/255",
    "prosody.domain": "fixed label", "prosody.shape": "record.prosody.stanza_shape (kind, then lines per stanza)",
    "prosody.syllables": "record.prosody.syllables_per_line, one bracket per stanza",
    "prosody.syllables.basis": "fixed label", "prosody.per.stanza": "record.prosody.syllables_per_stanza",
    "prosody.total": "record.prosody.syllables_total", "prosody.metre": "record.prosody.metre guess and length",
    "prosody.confidence": "record.prosody.metre confidence", "prosody.mode": "record.prosody.metre mode and share",
    "prosody.mean": "record.prosody.metre mean and spread",
    "planets.domain": "fixed label",
    "planets.event": "record.planets: the chart of the writing when it is known to the day, else of the scan",
    **{f"planets.{b}": f"record.planets <event>.bodies.{b.capitalize()} (sign, degree in sign, uncertainty)"
       for b in ("sun", "moon", "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune")},
    "planets.moon.lit": "record.planets <event>.moon_illuminated",
    "state.domain": "fixed label", "state.rev": "fixed: first revision",
    "state.rev.date": "input: --date (the slated day)",
    "state.confirmed": "Studio export reviews (or source/canonical.json reviews without --db)",
    "state.open": "source/canonical.json reader notes on the page", "state.readers": SET_PROV,
    "state.text": SET_PROV,
}


def build_record(*, stanzas: list[list[str]], tval: dict, set_doc: dict, piece_ids: list[str],
                 chron: dict | None, cache: dict, card_keys: list[str], page_id: str | None = None,
                 provenance: dict | None = None) -> dict:
    """The computed record for one page. card_keys: 'domain.field' for every displayed card field;
    provenance overrides CARD_PROVENANCE for a key whose source depends on the repository."""
    prov = dict(CARD_PROVENANCE, **(provenance or {}))
    dates = date_estimate(tval, piece_ids, chron, page_id)
    written_day = dates["earliest"]["value"] if dates["precision"]["value"] == "day" else None
    scan = scan_block(tval, set_doc)
    events = []
    if scan["recorded"]["value"] and scan["precision"]["value"] in ("day", "minute"):
        events.append(("scanned", scan["recorded"]["value"]))
    if written_day:
        events.append(("written", written_day))
    planets = {name: field(chart(stamp), PLANET_PROV + f"; event {name}, from {stamp}") for name, stamp in events}
    if "written" not in planets:
        planets["written"] = field(UNKNOWN, DATE_PROV + ": the date of writing is not known to the day")
    return {
        "version": field(RECORD_VERSION, "fixed: tools/card_fields.py RECORD_VERSION"),
        "prosody": prosody(stanzas),
        "scan": scan,
        "planets": planets,
        "weather": weather_block(written_day, tval.get("written.place"), cache),
        "date_estimate": dates,
        "card": {k: field(k, prov.get(k, UNKNOWN)) for k in card_keys},
    }


def load_chronology(path: Path = CHRONOLOGY) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


# ------------------------------------------------------------------ schema check

def check(rec, schema: dict, path: str = "record") -> list[str]:
    """Check `rec` against the subset of JSON Schema schemas/card-record.schema.json uses
    (type, required, properties, additionalProperties, items, enum, const, $ref to $defs, anyOf)."""
    root = schema
    return _check(rec, schema, root, path)


TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def _is(v, t):
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


def _check(v, s, root, path) -> list[str]:
    if "$ref" in s:
        s = root["$defs"][s["$ref"].split("/")[-1]]
    if "anyOf" in s:
        if not any(not _check(v, alt, root, path) for alt in s["anyOf"]):
            return [f"{path}: matches none of the allowed forms"]
        return []
    out = []
    t = s.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_is(v, x) for x in ts):
            return [f"{path}: not {'/'.join(ts)}"]
    if "const" in s and v != s["const"]:
        out.append(f"{path}: not {s['const']!r}")
    if "enum" in s and v not in s["enum"]:
        out.append(f"{path}: not one of {s['enum']}")
    if isinstance(v, dict):
        for k in s.get("required", []):
            if k not in v:
                out.append(f"{path}: missing {k}")
        props = s.get("properties", {})
        extra = s.get("additionalProperties", True)
        for k, x in v.items():
            if k in props:
                out += _check(x, props[k], root, f"{path}.{k}")
            elif extra is False:
                out.append(f"{path}: unexpected {k}")
            elif isinstance(extra, dict):
                out += _check(x, extra, root, f"{path}.{k}")
    if isinstance(v, list) and "items" in s:
        for i, x in enumerate(v):
            out += _check(x, s["items"], root, f"{path}[{i}]")
    return out


SCHEMA_PATH = ROOT / "schemas" / "card-record.schema.json"


def validate(rec) -> list[str]:
    return check(rec, json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


# ------------------------------------------------------------------ weather cache filling (network, by hand)

OPEN_METEO = "https://archive-api.open-meteo.com/v1/archive"
ERA5_MODEL = "era5"  # asked for explicitly: the default "best match" mixes IFS HRES, ERA5 and ERA5-Land
DAILY = ("temperature_2m_max", "temperature_2m_min", "precipitation_sum", "weather_code", "wind_speed_10m_max")
CACHE_SOURCE = {"name": "Open-Meteo Historical Weather API (ERA5 reanalysis)", "url": OPEN_METEO, "model": ERA5_MODEL,
                "licence": "CC BY 4.0", "units": {"temperature": "°C", "precipitation": "mm", "wind": "km/h"},
                "weather_code": "WMO code"}


def fetch_day(day: str, lat: float, lon: float, opener=urllib.request.urlopen) -> dict:
    q = urllib.parse.urlencode({"latitude": f"{lat:.2f}", "longitude": f"{lon:.2f}", "start_date": day,
                                "end_date": day, "daily": ",".join(DAILY), "timezone": "auto",
                                "models": ERA5_MODEL})
    with opener(f"{OPEN_METEO}?{q}", timeout=30) as r:
        doc = json.loads(r.read().decode("utf-8"))
    daily = doc.get("daily") or {}
    if (daily.get("time") or [None])[0] != day:
        raise ValueError(f"the source returned no day {day}")
    return {k: daily[k][0] for k in DAILY if k in daily}


def add_to_cache(day: str, place: str, values: dict, path: Path = WEATHER_CACHE) -> dict:
    dt.date.fromisoformat(day)
    if not place or "|" in place or re.search(r"\d", place):
        raise ValueError("place is a city name (City, Region, Country), with no digits or '|'")
    doc = load_cache(path)
    doc["source"] = doc.get("source") or CACHE_SOURCE
    entries = dict(doc.get("entries") or {})
    entries[f"{day}|{place}"] = values
    doc["entries"] = dict(sorted(entries.items()))
    path.write_text(json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=False) + "\n", encoding="utf-8")
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("planets", help="print the chart for a local date or date-and-time with no time zone")
    p.add_argument("stamp")
    w = sub.add_parser("weather-add", help="fetch one day's weather for a city into the cache (network)")
    w.add_argument("--date", required=True)
    w.add_argument("--place", required=True, help="City, Region, Country (stored)")
    w.add_argument("--lat", type=float, required=True, help="city centre latitude (used for the request, not stored)")
    w.add_argument("--lon", type=float, required=True, help="city centre longitude (used for the request, not stored)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        if args.cmd == "planets":
            print(json.dumps(chart(args.stamp), indent=1))
            return 0
        values = fetch_day(args.date, args.lat, args.lon)
        add_to_cache(args.date, args.place, values)
        print(f"cached {args.date}|{args.place}")
        return 0
    except (ValueError, OSError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64


if __name__ == "__main__":
    sys.exit(main())
