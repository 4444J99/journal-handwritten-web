#!/usr/bin/env python3
"""Reel, audio and MIDI OPTION sheets for one notebook page (journal-handwritten-web #207).

The author asked to be shown options before anything is designed ("i need to see them all"
for the reel movements; other ways the metadata can produce audio; MIDI with pitch,
duration, velocity "and all other parameters defined as well"; the tempo is the author's to
decide). This tool renders every option the 2026-11-29 record (#207) names, marks none as
chosen, and writes one page that opens them all. It never posts anything, and the reel and
audio track never holds a daily facsimile post.

    python3 tools/media_options.py diary1 --date 2026-11-30 --db EXPORT \
        --out OUTSIDE_REPO/options/2026-11-30/vf-0001 \
        [--seconds 15 30] [--fps 24] [--bpm 40 60 100] [--no-video]

The folder it writes (outside the repository; nothing it renders is committed):
    index.html              the option sheet: every reel, storyboard, loop, stack and MIDI file
    reel/<M>-<place>-<N>s.mp4   1080 x 1920 reels, silent, H.264: every movement A-E and V x card placement
                            (end, between, start) x length (default 15 and 30 s), see reel_options()
    reel/<M>-<place>-<N>s.jpg   six-frame storyboard of the same reel
    reel/reels.json         every reel's parameters: frames, poem and card frames, card start, shots
    audio/loop-<x>-<bpm>.wav   each loop alone (synthesised tones standing in for the author's voice)
    audio/stack-<bpm>.wav   loops B, C, D stacked over a timeline of twice the longest loop,
                            ducked and panned by loop A (the syllable grid), one per tempo
    midi/<vf>_loops_<bpm>bpm.mid   type 1, 480 PPQ, one loop per track, every parameter set
    manifest.json           sha256 of every file and input, tool, Pillow, NumPy and ffmpeg versions

Every sound and movement is driven by the page's metadata and measurements (line boxes,
syllable, word and ink counts, the catalogue card, the scan's checksum); no text of the
poem is written to any text file, and the tool refuses to finish if one would carry a line.
Deterministic: WAV, MIDI, storyboards and the sheet are byte-identical for the same inputs;
the MP4s are encoded with bit-exact flags on two threads.

Exit codes: 0 written, 64 usage error or refused.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import PIL
from PIL import Image, ImageDraw, ImageEnhance

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import facsimile_post as fp  # noqa: E402

TOOL_VERSION = "media-options/3"
FW, FH = 1080, 1920                     # reel frame (Instagram reels and stories)
REEL_MARGIN = 60
SR = 44100
SCALE = (0, 3, 5, 7, 10)                # minor pentatonic, as in the record
BASE_NOTE = 48
PPQ = 480
SIXTEENTH = PPQ // 4
DIM = 0.4
STORY_FRAMES = 6

# Reel movement options, as the record names them (#207, "Reel options shown as stills").
MOVES = {
    "A": "Slides in time: full page held, then top half, then bottom half",
    "B": "Slow read: page at nearly full width, drifting upward (barely moves)",
    "C": "Line by line: page grows downward, four lines at a time",
    "D": "Score view: red playhead crosses the page; passed part lit, rest dimmed",
    "E": "Stanza by stanza: one stanza alone on screen at a time",
    # From the 2026-10-31 Reel record (#38): one version of the piece dissolving into the next. Built
    # from the scans alone, so no transcribed line is drawn; a piece with one version has no V reel.
    "V": "Versions in sequence: each version's page scan held in the piece's order, dissolving into the next",
}
# Where the card's quarter of the running time sits. The author's "3/4 poem and 1/4 metadata" is a
# ratio of duration, not of frame space (#223): the poem has three quarters of the reel's frames
# and the card the remaining quarter, placed at the end, at the stanza break, or at the start.
PLACES = {
    "end": "card after the poem",
    "between": "card at the stanza break nearest the middle of the page (movement V: between the versions)",
    "start": "card before the poem",
}
LENGTHS = (15, 30)                      # seconds; the record's "about 15 or 30 seconds"


def reel_options(lengths=LENGTHS) -> list:
    """(file stem, movement, placement, seconds) for every reel on the sheet, in sheet order."""
    return [(f"{m}-{pl}-{s}s", m, pl, s) for s in lengths for m in MOVES for pl in PLACES]


# Loops, with what drives each (the record's loop and MIDI tables).
LOOPS = {
    "A": ("Syllable grid", "one step per syllable; one step rest per line end, three per stanza end; "
          "accent on the first syllable of a line. In the stacks it is silent and ducks the other "
          "loops (to 15% on a line's first syllable, 50% on the rest, recovering within the step) "
          "and pans them left and right by line"),
    "B": ("Line melody", "pitch = syllable count, length = word count x eighth, loudness = ink in the line"),
    "C": ("Page as score", "page read left to right in 256 sixteenths; each line a voice sounding where "
          "there is ink; pitch = line position, loudness = ink density"),
    "D": ("Card fields", "one event per card field, dotted eighth; pitch and loudness from a hash of the "
          "value; null is a breath of noise (a rest in MIDI)"),
    "W": ("Words", "each word a note; pitch from its first letter, length = letters x 32nd, loudness by "
          "word length; punctuation is a rest"),
    "G": ("Hand geometry", "one half note per line in line order; loudness = line height, pan = left "
          "indent, pitch bend = line width"),
    "F": ("Fixity", "the 32 bytes of the scan's SHA-256: pitch = high nibble, length = low two bits, "
          "loudness = low nibble"),
}
STACK = ("B", "C", "D")
TIMBRE = {"A": "click", "B": "pad", "C": "soft", "D": "bell", "W": "pluck", "G": "pad", "F": "square"}
PROGRAM = {"B": 88, "C": 89, "D": 11, "W": 46, "G": 91, "F": 8}
CHANNEL = {"A": 9, "B": 1, "C": 2, "D": 3, "W": 6, "G": 7, "F": 8}


class Refused(Exception):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ page measurements

@dataclass
class Line:
    box: tuple            # studioBox fractions (x1, y1, x2, y2)
    stanza: int
    syllables: int
    words: list           # the words, used only for counts and letters; never written out
    ink: float            # dark-pixel share inside the box


@dataclass
class Page:
    page_id: str
    vf: str
    img: Image.Image
    scan_bytes: bytes
    lines: list
    texts: list           # every line's text, only for the no-poem-text guard
    card: dict
    cut: float | None
    versions: list = None  # [(page id, permanent id, scan image, scan bytes)] in the piece's order


def version_pages(inp: fp.Inputs, page_id: str) -> list:
    """Every page that carries a version of a piece on this page, in the order the pieces list their
    versions (studio/data/review.json), each page once. The page itself is always included.

    A piece with several versions sets the order: a single-version piece on the same page lists only
    this page, and taken first it would put this page ahead of the versions before it."""
    out = []
    items = inp.items_on(page_id)
    for it in sorted(items, key=lambda it: len(it["versions"]) < 2):  # stable: item order otherwise
        for v in it["versions"]:
            if v["page"] not in out and v["page"] in inp.pages:
                out.append(v["page"])
    return out or [page_id]


def measure(inp: fp.Inputs, page_id: str, date: str) -> Page:
    if page_id not in inp.pages:
        raise Refused(f"unknown page {page_id}")
    scan = inp.scan_path(page_id)
    if not scan.exists():
        raise Refused(f"no page scan for {page_id}")
    scan_bytes = scan.read_bytes()
    with Image.open(scan) as im:
        img = im.convert("RGB")
    gray = np.asarray(img.convert("L"))
    blocks = fp.page_blocks(inp, page_id)
    counted = fp.prosody.by_line(fp.page_prosody(inp, page_id))
    lines, texts = [], []
    for s, ls in enumerate(blocks):
        for ln in ls:
            box = (ln.get("geometry") or {}).get("studioBox")
            if not box:
                continue
            text, _ = fp.line_text(inp, ln)
            texts.append(text)
            words = text.split()
            x1, y1, x2, y2 = px_box(box, img.size)
            crop = gray[y1:y2, x1:x2]
            ink = float((crop < fp.INK_THRESHOLD).mean()) if crop.size else 0.0
            lines.append(Line(tuple(box), s, counted[ln["id"]]["syllables"], words, ink))
    if not lines:
        raise Refused(f"{page_id} has no measured lines")
    card = fp.build_card(inp, page_id, date, scan_bytes, img)
    cut = fp.cut_fraction(blocks) if len(blocks) > 1 else None
    versions = []
    for pid in version_pages(inp, page_id):
        if pid == page_id:
            versions.append((pid, inp.vf(pid), img, scan_bytes))
            continue
        path = inp.scan_path(pid)
        if not path.exists():
            raise Refused(f"no page scan for {pid}, which carries a version of a piece on {page_id}")
        with Image.open(path) as im:
            versions.append((pid, inp.vf(pid), im.convert("RGB"), path.read_bytes()))
    return Page(page_id, inp.vf(page_id), img, scan_bytes, lines, texts, card, cut, versions)


def px_box(box, size):
    w, h = size
    x1, y1, x2, y2 = box
    return (max(0, int(x1 * w)), max(0, int(y1 * h)), min(w, int(math.ceil(x2 * w))), min(h, int(math.ceil(y2 * h))))


def stanza_boxes(page: Page, pad: float = 0.012) -> list:
    out = {}
    for ln in page.lines:
        b = out.get(ln.stanza)
        x1, y1, x2, y2 = ln.box
        out[ln.stanza] = (x1, y1, x2, y2) if b is None else (min(b[0], x1), min(b[1], y1), max(b[2], x2), max(b[3], y2))
    return [(max(0.0, b[0] - pad), max(0.0, b[1] - pad), min(1.0, b[2] + pad), min(1.0, b[3] + pad))
            for _, b in sorted(out.items())]


# ------------------------------------------------------------------ reels

def split(n: int, k: int) -> list:
    """n frames into k parts that differ by at most one, earlier parts larger."""
    return [n // k + (1 if i < n % k else 0) for i in range(k)]


def quarter(frames: int) -> tuple:
    """(poem frames, card frames): three quarters of the running time to the poem, rounded half
    up, and the rest to the card."""
    poem = (3 * frames + 2) // 4
    return poem, frames - poem


def proportional(n: int, num: int, den: int) -> int:
    """round(n * num / den), half up, in integers."""
    return (2 * n * num + den) // (2 * den)


def version_shots(n: int, k: int) -> tuple:
    """(hold frames per version, dissolve frames between neighbours) for k versions over n frames.
    Each dissolve is a quarter of one version's share (n // (4k)); the holds share the rest."""
    if k < 2:
        raise Refused("only one version of the piece has a page scan")
    d = n // (4 * k)
    return split(n - d * (k - 1), k), d


def lines_before_break(page) -> int | None:
    """How many lines (top to bottom) come before the stanza gap the halves are cut at; None when
    the page has no stanza gap."""
    if page.cut is None:
        return None
    k = sum(1 for ln in page.lines if (ln.box[1] + ln.box[3]) / 2 < page.cut)
    return k if 0 < k < len(page.lines) else None


def frame_at(sub: Image.Image, fg: Image.Image, colour, sliver=None, pos=None, dy=0, shadow=None):
    """fp.framed inside a region, with an explicit position or vertical offset, and a shadow
    that may be larger than the artwork (the line-by-line reveal)."""
    sw, sh = shadow or fg.size
    if pos is None:
        pos = ((sub.width - sw) // 2, (sub.height - sh) // 2 + dy)
    x, y = pos
    d = ImageDraw.Draw(sub)
    o = 22 if sliver else 14
    d.rectangle((x + o, y + o, x + fg.width + o, y + fg.height + o), fill=colour)
    if sliver:
        d.rectangle((x + 8, y + 8, x + fg.width + 8, y + fg.height + 8), fill=sliver)
    sub.paste(fg, (x, y))
    return sub


class Segment:
    """frames of one shot; render(i, n) gives the full 1080 x 1920 frame; static shots render once.
    `brk` marks a shot that ends exactly at the stanza break."""

    def __init__(self, frames, render, static, label, brk=False):
        self.frames, self.render, self.static, self.label, self.brk = frames, render, static, label, brk


def cut_segment(seg: Segment, at: int) -> list:
    """One moving shot as two pieces at frame `at`, the movement continuing across the cut."""
    if not 0 < at < seg.frames:
        return [seg]
    head = Segment(at, lambda i, m: seg.render(i, seg.frames), seg.static, seg.label, True)
    tail = Segment(seg.frames - at, lambda i, m: seg.render(at + i, seg.frames), seg.static, seg.label)
    return [head, tail]


def break_index(poem: list) -> int:
    """Index of the first shot after the stanza break (the card goes in front of it)."""
    for i, seg in enumerate(poem[:-1]):
        if seg.brk:
            return i + 1
    raise Refused("no stanza break on this page to put the card between")


class Reel:
    def __init__(self, page: Page, move: str, place: str, frames: int):
        if move not in MOVES or place not in PLACES:
            raise Refused(f"unknown reel option {move} {place}")
        self.page, self.move, self.place, self.frames = page, move, place, frames
        self.bg = fp.backdrop(page.img, (FW, FH))
        self.box = (FW - 2 * REEL_MARGIN, FH - 2 * REEL_MARGIN)
        self.full = fp.contain_no_enlarge(page.img, self.box)

    def poem_frame(self, draw):
        frame = self.bg.copy()
        draw(frame)
        return frame

    def meta_frame(self, d):
        frame = Image.new("RGB", (FW, FH), fp.CARD_BG)
        return fp.framed(frame, fp.card_panel(fp.slide_rows(fp.DOMAINS[d], self.page.card[fp.DOMAINS[d]])), fp.CYAN, fp.CARD_SLIVERS[d])

    def poem_segments(self, n: int) -> list:
        """The poem's shots over n frames. A shot that ends at the stanza break carries brk=True;
        a single moving shot is cut there into two pieces (B and D)."""
        p, img = self.page, self.page.img
        before = lines_before_break(p)
        if self.move == "A":
            arts = [(img, None)]
            if p.cut is not None:
                y = int(round(p.cut * img.height))
                arts += [(img.crop((0, 0, img.width, y)), fp.HALF_SLIVERS[0]),
                         (img.crop((0, y, img.width, img.height)), fp.HALF_SLIVERS[1])]
            out = []
            for j, ((art, sl), k) in enumerate(zip(arts, split(n, len(arts)))):
                fg = fp.contain_no_enlarge(art, self.box)
                out.append(Segment(k, lambda i, m, fg=fg, sl=sl: self.poem_frame(
                    lambda s: frame_at(s, fg, fp.RED, sl)), True, "full page" if sl is None else "half",
                    brk=(j == 1)))
            return out
        if self.move in ("B", "D"):
            if self.move == "B":
                scale = min(1.0, (FW - 48) / img.width)
                fg = img if scale >= 1.0 else img.resize((round(img.width * scale), round(img.height * scale)),
                                                         Image.LANCZOS)
                drift = 40

                def draw(i, m):
                    dy = int(round(drift - 2 * drift * (i / max(1, m - 1))))
                    return self.poem_frame(lambda s: frame_at(s, fg, fp.RED, dy=dy))
                label = "slow read"
            else:
                lit = self.full
                dim = ImageEnhance.Brightness(lit).enhance(DIM)

                def draw(i, m):
                    x = int(round(lit.width * i / max(1, m - 1)))
                    fg = dim.copy()
                    if x > 0:
                        fg.paste(lit.crop((0, 0, x, lit.height)), (0, 0))
                    ImageDraw.Draw(fg).rectangle((max(0, x - 1), 0, min(lit.width - 1, x + 1), lit.height),
                                                 fill=fp.RED)
                    return self.poem_frame(lambda s: frame_at(s, fg, fp.RED))
                label = "score view"
            seg = Segment(n, draw, False, label)
            if before is None:
                return [seg]
            # the movement is paused at the share of its frames equal to the share of lines before the break
            return cut_segment(seg, proportional(n, before, len(p.lines)))
        if self.move == "C":
            fg = self.full
            order = sorted(p.lines, key=lambda ln: (ln.box[1], ln.box[0]))
            counts = sorted(set(range(2, len(order), 4)) | {len(order)} | ({before} if before else set()))
            out = []
            for c, k in zip(counts, split(n, len(counts))):
                y = min(fg.height, int(math.ceil(max(ln.box[3] for ln in order[:c]) * fg.height)) + 6)
                part = fg.crop((0, 0, fg.width, y))

                def draw_c(s, part=part):
                    pos = ((s.width - fg.width) // 2, (s.height - fg.height) // 2)
                    return frame_at(s, part, fp.RED, pos=pos)
                out.append(Segment(k, lambda i, m, f=draw_c: self.poem_frame(f), True, f"{c} lines",
                                   brk=(c == before)))
            return out
        if self.move == "E":
            boxes = stanza_boxes(p)
            out = []
            for b, k in zip(boxes, split(n, len(boxes))):
                fg = fp.contain_no_enlarge(img.crop(px_box(b, img.size)), self.box)
                out.append(Segment(k, lambda i, m, fg=fg: self.poem_frame(
                    lambda s: frame_at(s, fg, fp.RED, fp.HALF_SLIVERS[0])), True, "stanza"))
            if p.cut is not None:
                # the card goes in front of the first stanza below the cut
                for j, b in enumerate(boxes[1:], 1):
                    if (b[1] + b[3]) / 2 > p.cut:
                        out[j - 1].brk = True
                        break
            return out
        if self.move == "V":
            vs = p.versions or []
            holds, d = version_shots(n, len(vs))
            frames = [self.version_frame(v[2]) for v in vs]
            mid = (len(vs) - 1) // 2          # the card goes after this version's hold
            out = []
            for j, (v, k) in enumerate(zip(vs, holds)):
                out.append(Segment(k, lambda i, m, f=frames[j]: f.copy(), True, f"version {v[1]}", brk=(j == mid)))
                if j + 1 < len(vs) and d > 0:
                    out.append(Segment(d, lambda i, m, a=frames[j], b=frames[j + 1]: Image.blend(a, b, (i + 1) / (m + 1)),
                                       False, f"dissolve {v[1]} to {vs[j + 1][1]}"))
            return out
        raise Refused(f"unknown movement {self.move}")

    def version_frame(self, img: Image.Image) -> Image.Image:
        """One version's scan on its own blurred backdrop, framed like every other reel shot."""
        frame = fp.backdrop(img, (FW, FH))
        return frame_at(frame, fp.contain_no_enlarge(img, self.box), fp.RED)

    def segments(self) -> list:
        poem_n, card_n = quarter(self.frames)
        meta = [Segment(k, lambda i, m, d=d: self.meta_frame(d), True, f"card {fp.DOMAINS[d]}")
                for d, k in enumerate(split(card_n, len(fp.DOMAINS)))]
        poem = self.poem_segments(poem_n)
        if self.place == "start":
            return meta + poem
        if self.place == "between":
            at = break_index(poem)
            return poem[:at] + meta + poem[at:]
        return poem + meta


def schedule(segments: list, fps: int) -> list:
    """Where every shot starts and ends: (label, first frame, frames, start s, end s)."""
    out, t = [], 0
    for s in segments:
        out.append((s.label, t, s.frames, round(t / fps, 3), round((t + s.frames) / fps, 3)))
        t += s.frames
    return out


def card_span(segments: list, fps: int) -> dict:
    """The card's quarter: first frame, frame count and seconds (from, to)."""
    rows = [r for r in schedule(segments, fps) if r[0].startswith("card ")]
    first, frames = rows[0][1], sum(r[2] for r in rows)
    return {"card_first_frame": first, "card_frames": frames,
            "card_from_s": round(first / fps, 3), "card_to_s": round((first + frames) / fps, 3)}


def reel_frames(reel: Reel):
    """Yield (frame index, PIL image or None for 'same as the previous frame')."""
    idx = 0
    for seg in reel.segments():
        if seg.frames <= 0:
            continue
        if seg.static:
            img = seg.render(0, seg.frames)
            yield idx, img
            for _ in range(seg.frames - 1):
                idx += 1
                yield idx, None
            idx += 1
        else:
            for i in range(seg.frames):
                yield idx, seg.render(i, seg.frames)
                idx += 1


def ffmpeg_version() -> str | None:
    exe = shutil.which("ffmpeg")
    if not exe:
        return None
    out = subprocess.run([exe, "-version"], capture_output=True, text=True).stdout.splitlines()
    return out[0] if out else None


def render_reel(reel: Reel, fps: int, mp4: Path | None, story: Path) -> dict:
    picks = {int(round(i * (reel.frames - 1) / (STORY_FRAMES - 1))) for i in range(STORY_FRAMES)}
    stills, last = {}, None
    proc = None
    if mp4 is not None:
        proc = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{FW}x{FH}",
             "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt",
             "yuv420p", "-threads", "2", "-x264-params", "threads=2", "-fflags", "+bitexact", "-flags:v",
             "+bitexact", "-map_metadata", "-1", "-movflags", "+faststart", str(mp4)],
            stdin=subprocess.PIPE)
    count = 0
    try:
        for idx, img in reel_frames(reel):
            if img is not None:
                last = img
                raw = img.tobytes()
            if proc is not None:
                proc.stdin.write(raw)
            if idx in picks:
                stills[idx] = last
            count += 1
    finally:
        if proc is not None:
            proc.stdin.close()
            if proc.wait() != 0:
                raise Refused(f"ffmpeg failed on {mp4.name}")
    if count != reel.frames:
        raise Refused(f"reel produced {count} frames, expected {reel.frames}")
    tw, th = FW // 4, FH // 4
    sheet = Image.new("RGB", (tw * STORY_FRAMES + 8 * (STORY_FRAMES + 1), th + 16), (24, 24, 24))
    for n, k in enumerate(sorted(stills)):
        sheet.paste(stills[k].resize((tw, th), Image.LANCZOS), (8 + n * (tw + 8), 8))
    fp.save_jpeg(sheet, story)
    return {"frames": count, "seconds": round(count / fps, 3), "storyboard_frames": sorted(stills)}


# ------------------------------------------------------------------ events (shared by audio and MIDI)

@dataclass
class Note:
    start: float          # in sixteenths (a 32nd is 0.5)
    dur: float
    pitch: int
    vel: int
    pan: int | None = None        # MIDI CC10 value, 0..127
    bend: int | None = None       # MIDI pitch bend, -8192..8191 (two semitones)
    noise: bool = False           # a null card value: noise in audio, a rest in MIDI
    accent: bool = False
    line: int | None = None


def degree(d: int) -> int:
    """Scale degree to a MIDI note, folded down by octaves so it never passes 127."""
    n = BASE_NOTE + 12 * (d // len(SCALE)) + SCALE[d % len(SCALE)]
    while n > 127:
        n -= 12
    return n


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def loop_a(page: Page):
    notes, t, ends = [], 0.0, []
    for j, ln in enumerate(page.lines):
        for s in range(max(1, ln.syllables)):
            notes.append(Note(t, 0.5, 36 if s == 0 else 42, 118 if s == 0 else 64, accent=(s == 0), line=j))
            t += 1
        last_in_stanza = j + 1 == len(page.lines) or page.lines[j + 1].stanza != ln.stanza
        t += 3 if last_in_stanza else 1
        ends.append(t)
    return notes, t


def loop_b(page: Page):
    inks = [ln.ink for ln in page.lines]
    lo, hi = min(inks), max(inks)
    notes, t = [], 0.0
    for j, ln in enumerate(page.lines):
        dur = 2.0 * max(1, len(ln.words))
        v = 40 + int(round(87 * ((ln.ink - lo) / (hi - lo) if hi > lo else 0.5)))
        notes.append(Note(t, dur, degree(ln.syllables), v, line=j))
        t += dur
    return notes, t


def ink_columns(page: Page, steps: int = 256):
    gray = np.asarray(page.img.convert("L"))
    h, w = gray.shape
    dark = gray < fp.INK_THRESHOLD
    edges = [int(round(c * w / steps)) for c in range(steps + 1)]
    out = []
    for ln in page.lines:
        x1, y1, x2, y2 = px_box(ln.box, (w, h))
        band = dark[y1:y2]
        row = []
        for c in range(steps):
            a, b = max(edges[c], x1), min(edges[c + 1], x2)
            row.append(float(band[:, a:b].mean()) if b > a and band.size else 0.0)
        out.append(row)
    return out


def loop_c(page: Page, steps: int = 256, threshold: float = 0.03):
    cols = ink_columns(page, steps)
    n = len(page.lines)
    notes = []
    for j, row in enumerate(cols):
        pitch = degree(n - 1 - j + 5)      # the top line sounds highest
        c = 0
        while c < steps:
            if row[c] > threshold:
                e = c
                while e < steps and row[e] > threshold:
                    e += 1
                dens = sum(row[c:e]) / (e - c)
                notes.append(Note(float(c), float(e - c), pitch, clamp(int(round(30 + 400 * dens)), 30, 127), line=j))
                c = e
            else:
                c += 1
    notes.sort(key=lambda x: (x.start, x.pitch))
    return notes, float(steps)


def card_fields(card: dict):
    return [(k, v) for d in fp.DOMAINS for k, v in card[d] if k != "domain"]


def loop_d(page: Page):
    notes, t = [], 0.0
    for k, v in card_fields(page.card):
        h = hashlib.sha256(f"{k}={v}".encode()).digest()
        if v == "null":
            notes.append(Note(t, 3.0, 0, 0, noise=True))
        else:
            notes.append(Note(t, 3.0, degree(5 + h[0] % 10), 50 + h[1] % 70))
        t += 3.0
    return notes, t


def loop_w(page: Page):
    notes, t = [], 0.0
    for j, ln in enumerate(page.lines):
        for w in ln.words:
            letters = re.sub(r"[^a-z]", "", w.lower())
            if letters:
                d = (ord(letters[0]) - 97) % 10
                dur = 0.5 * len(letters)
                notes.append(Note(t, dur, degree(5 + d), clamp(50 + 6 * len(letters), 50, 120), line=j))
                t += dur
            if re.search(r"[^\w\s]$", w):
                t += 0.5
    return notes, max(t, 0.5)


def loop_g(page: Page):
    heights = [ln.box[3] - ln.box[1] for ln in page.lines]
    widths = [ln.box[2] - ln.box[0] for ln in page.lines]
    hlo, hhi = min(heights), max(heights)
    mean_w = sum(widths) / len(widths)
    notes = []
    for j, ln in enumerate(page.lines):
        v = 50 + int(round(70 * ((heights[j] - hlo) / (hhi - hlo) if hhi > hlo else 0.5)))
        pan = clamp(int(round(ln.box[0] * 4 * 127)), 0, 127)
        bend = clamp(int(round((widths[j] - mean_w) * 8192 * 2)), -8192, 8191)
        notes.append(Note(8.0 * j, 8.0, degree(j % 10), v, pan=pan, bend=bend, line=j))
    return notes, 8.0 * len(page.lines)


def loop_f(page: Page):
    notes, t = [], 0.0
    for b in hashlib.sha256(page.scan_bytes).digest():
        dur = 1.0 + (b & 3)
        notes.append(Note(t, dur, degree(5 + (b >> 4)), 40 + 5 * (b & 15)))
        t += dur
    return notes, t


def loops(page: Page) -> dict:
    return {"A": loop_a(page), "B": loop_b(page), "C": loop_c(page), "D": loop_d(page),
            "W": loop_w(page), "G": loop_g(page), "F": loop_f(page)}


# ------------------------------------------------------------------ audio

def step_seconds(bpm: float) -> float:
    return 60.0 / bpm / 4.0


def voice(timbre: str, freq: float, n: int, rng) -> np.ndarray:
    t = np.arange(n) / SR
    if timbre == "click":
        x = rng.standard_normal(n) * np.exp(-t / 0.008)
        return np.diff(x, prepend=0.0)
    if timbre == "bell":
        return sum(a * np.sin(2 * np.pi * freq * r * t) * np.exp(-t * k)
                   for r, a, k in ((1.0, 1.0, 3.0), (2.76, 0.4, 6.0), (5.4, 0.2, 9.0)))
    if timbre == "pluck":
        return sum(a * np.sin(2 * np.pi * freq * r * t) for r, a in ((1, 1.0), (2, 0.5), (3, 0.25))) * np.exp(-t * 6.0)
    if timbre == "square":
        return sum(np.sin(2 * np.pi * freq * k * t) / k for k in (1, 3, 5, 7)) * 0.8
    if timbre == "soft":
        return np.sin(2 * np.pi * freq * t) + 0.1 * np.sin(4 * np.pi * freq * t)
    return sum(a * np.sin(2 * np.pi * freq * r * t) for r, a in ((1, 1.0), (2, 0.4), (3, 0.15)))


def envelope(n: int, attack: float = 0.01, release: float = 0.2) -> np.ndarray:
    env = np.ones(n)
    a = min(n, int(attack * SR))
    r = min(n - a, int(release * SR))
    if a:
        env[:a] = np.linspace(0.0, 1.0, a, endpoint=False)
    if r > 0:
        env[n - r:] = np.linspace(1.0, 0.0, r)
    return env


def render_loop(key: str, notes, length: float, bpm: float) -> np.ndarray:
    """A loop as stereo float samples, exactly one loop long."""
    st = step_seconds(bpm)
    total = int(round(length * st * SR))
    buf = np.zeros((total, 2))
    rng = np.random.default_rng(int(sha256_bytes(f"{key}:{bpm}".encode())[:8], 16))
    for nt in notes:
        start = int(round(nt.start * st * SR))
        n = min(total - start, max(1, int(round(nt.dur * st * SR))))
        if n <= 0:
            continue
        if nt.noise:
            x = rng.standard_normal(n) * 0.25
            x = np.convolve(x, np.ones(32) / 32, mode="same")
            amp = 0.5
        else:
            freq = 440.0 * 2 ** ((nt.pitch - 69) / 12)
            if nt.bend is not None:
                freq *= 2 ** (2.0 * nt.bend / 8192 / 12)
            x = voice(TIMBRE[key], freq, n, rng)
            amp = nt.vel / 127.0
        x = x * envelope(n, release=min(0.25, 0.3 * n / SR)) * amp * 0.3
        pan = (nt.pan / 127.0) if nt.pan is not None else 0.5
        buf[start:start + n, 0] += x * math.cos(pan * math.pi / 2)
        buf[start:start + n, 1] += x * math.sin(pan * math.pi / 2)
    return buf


def duck_pan(grid, grid_len: float, bpm: float, total: int):
    """Gain and pan curves from the syllable grid, tiled over the timeline: each syllable dips the
    gain (to 0.15 on a line's first syllable, 0.5 on the rest) and it recovers within the step;
    the pan alternates left and right by line."""
    st = step_seconds(bpm)
    loop_n = int(round(grid_len * st * SR))
    step_n = max(1, int(round(st * SR)))
    gain = np.ones(loop_n)
    pan = np.full(loop_n, 0.5)
    for nt in grid:
        s = int(round(nt.start * st * SR))
        e = min(loop_n, s + step_n)
        depth = 0.15 if nt.accent else 0.5
        gain[s:e] = np.minimum(gain[s:e], depth + (1 - depth) * np.arange(e - s) / step_n)
    line_start = {}
    for nt in grid:
        line_start.setdefault(nt.line, int(round(nt.start * st * SR)))
    marks = sorted(line_start.items(), key=lambda kv: kv[1])
    for i, (ln, s) in enumerate(marks):
        e = marks[i + 1][1] if i + 1 < len(marks) else loop_n
        pan[s:e] = 0.25 if ln % 2 == 0 else 0.75
    ramp = max(1, int(0.02 * SR))
    pan = np.convolve(np.concatenate([np.full(ramp, pan[0]), pan]), np.ones(ramp) / ramp, mode="valid")[:loop_n]
    return np.resize(gain, total), np.resize(pan, total)


def stack(lp: dict, bpm: float) -> np.ndarray:
    st = step_seconds(bpm)
    longest = max(lp[k][1] for k in ("A",) + STACK)
    total = int(round(2 * longest * st * SR))
    mix = np.zeros(total)
    for k in STACK:
        notes, length = lp[k]
        one = render_loop(k, notes, length, bpm).sum(axis=1)
        peak = float(np.abs(one).max()) or 1.0
        mix += np.resize(one / peak, total)
    gain, pan = duck_pan(lp["A"][0], lp["A"][1], bpm, total)
    mix *= gain
    out = np.stack([mix * np.cos(pan * np.pi / 2), mix * np.sin(pan * np.pi / 2)], axis=1)
    fade = min(total, int(0.5 * SR))
    out[total - fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    return out


def write_wav(path: Path, x: np.ndarray) -> None:
    peak = float(np.abs(x).max()) or 1.0
    y = np.round(x / peak * 0.89 * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(y.tobytes())


# ------------------------------------------------------------------ MIDI (Standard MIDI File, written by hand)

def vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def meta(kind: int, data: bytes) -> bytes:
    return bytes([0xFF, kind]) + vlq(len(data)) + data


def track_chunk(events, end: int | None = None) -> bytes:
    """events: (tick, order, bytes); sorted by tick then order, then delta-encoded. The end-of-track
    sits at `end` (the loop boundary, so trailing rests survive) or after the last event."""
    body, now = b"", 0
    for tick, _, data in sorted(events, key=lambda e: (e[0], e[1])):
        body += vlq(tick - now) + data
        now = tick
    body += vlq(max(0, (end if end is not None else now) - now)) + meta(0x2F, b"")
    return b"MTrk" + struct.pack(">I", len(body)) + body


def ticks(sixteenths: float) -> int:
    return int(round(sixteenths * SIXTEENTH))


def note_events(notes, ch: int, program: int | None, name: str, markers=None) -> list:
    ev = [(0, 0, meta(0x03, name.encode()))]
    if program is not None:
        ev.append((0, 1, bytes([0xC0 | ch, program])))
    for nt in notes:
        on, off = ticks(nt.start), ticks(nt.start + nt.dur)
        if nt.pan is not None:
            ev.append((on, 2, bytes([0xB0 | ch, 10, nt.pan])))
        if nt.bend is not None:
            b = nt.bend + 8192
            ev.append((on, 3, bytes([0xE0 | ch, b & 0x7F, (b >> 7) & 0x7F])))
        if nt.noise:
            continue
        ev.append((off, 0 if off > on else 6, bytes([0x80 | ch, nt.pitch, 0])))
        ev.append((on, 5, bytes([0x90 | ch, nt.pitch, nt.vel])))
    for tick, text in markers or []:
        ev.append((tick, 4, meta(0x06, text.encode())))
    return ev


def duck_events(grid, channels) -> list:
    """The syllable grid's duck (CC11) and pan (CC10), sent to every channel of the stack."""
    ev = [(0, 0, meta(0x03, b"1b Syllable grid: duck (CC11) and pan (CC10)"))]
    last_line = None
    for nt in grid:
        on = ticks(nt.start)
        depth = 19 if nt.accent else 64
        curve = [(on, depth), (on + SIXTEENTH // 3, depth + (127 - depth) // 3),
                 (on + 2 * SIXTEENTH // 3, depth + 2 * (127 - depth) // 3), (on + SIXTEENTH - 1, 127)]
        pan = None
        if nt.line != last_line:
            pan = 24 if nt.line % 2 == 0 else 104
            last_line = nt.line
        for ch in channels:
            ev += [(t, 2, bytes([0xB0 | ch, 11, v])) for t, v in curve]
            if pan is not None:
                ev.append((on, 1, bytes([0xB0 | ch, 10, pan])))
    return ev


def midi_file(lp: dict, page: Page, bpm: int) -> bytes:
    tempo = int(round(60_000_000 / bpm))
    head = [(0, 0, meta(0x03, f"{page.vf} loops {bpm} BPM".encode())),
            (0, 1, meta(0x51, tempo.to_bytes(3, "big"))),
            (0, 2, meta(0x58, bytes([4, 2, 24, 8])))]
    tracks = [track_chunk(head)]
    a_end = ticks(lp["A"][1])
    tracks.append(track_chunk(note_events(lp["A"][0], CHANNEL["A"], None, "1 Syllable grid"), a_end))
    tracks.append(track_chunk(duck_events(lp["A"][0], [CHANNEL[k] for k in STACK]), a_end))
    names = {"B": "2 Line melody", "C": "3 Page as score", "D": "4 Card fields", "W": "7 Words",
             "G": "8 Hand geometry", "F": "9 Fixity"}
    for k in ("B", "C", "D", "W", "G", "F"):
        markers = None
        if k == "D":
            markers = [(ticks(3.0 * i), key) for i, (key, _) in enumerate(card_fields(page.card))]
        tracks.append(track_chunk(note_events(lp[k][0], CHANNEL[k], PROGRAM[k], names[k], markers), ticks(lp[k][1])))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ) + b"".join(tracks)


def parse_midi(data: bytes) -> dict:
    """Read back the chunk structure (used by the tests and the self-check after writing)."""
    if data[:4] != b"MThd":
        raise Refused("not a MIDI file")
    _, fmt, ntrk, div = struct.unpack(">IHHH", data[4:14])
    pos, chunks = 14, []
    while pos < len(data):
        tag, size = data[pos:pos + 4], struct.unpack(">I", data[pos + 4:pos + 8])[0]
        if tag != b"MTrk":
            raise Refused("unexpected chunk")
        body = data[pos + 8:pos + 8 + size]
        if body[-3:] != b"\xff\x2f\x00":
            raise Refused("track without end-of-track")
        chunks.append(body)
        pos += 8 + size
    if len(chunks) != ntrk:
        raise Refused("track count mismatch")
    return {"format": fmt, "tracks": ntrk, "division": div}


# ------------------------------------------------------------------ the sheet

def no_poem_text(page: Page, texts: dict) -> None:
    """Refuse when any emitted text file carries a line of the poem (eight characters or more)."""
    for name, body in texts.items():
        low = body.lower()
        for line in page.texts:
            t = " ".join(line.lower().split())
            if len(t) >= 8 and t in low:
                raise Refused(f"{name} would carry a line of the poem; nothing written")


def sheet_html(page: Page, reels: list, loop_rows: list, stacks: list, midis: list, fps: int, bpms: list,
               lengths=LENGTHS) -> str:
    e = html.escape
    out = [
        "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(page.vf)} options</title>",
        "<style>body{font:15px/1.45 ui-monospace,Menlo,monospace;margin:24px;background:#fff;color:#111}"
        "table{border-collapse:collapse;margin:8px 0 24px}td,th{border:1px solid #ccc;padding:6px 8px;"
        "vertical-align:top;text-align:left}video{width:270px;height:480px;background:#000}"
        "img{max-width:100%}audio{width:320px}h2{margin-top:32px}"
        ".wrap{overflow-x:auto}nav a{margin-right:12px}"
        "@media (prefers-color-scheme:dark){body{background:#111;color:#eee}td,th{border-color:#444}"
        "a{color:#8cf}}</style>",
        "</head><body>",
        f"<h1>{e(page.vf)} · reel, audio and MIDI options</h1>",
        f"<p>Page {e(page.page_id)}. Rendered by tools/media_options.py ({TOOL_VERSION}) from the page's "
        "metadata and measurements. Nothing here is chosen. Audio is synthesised tones standing in for the "
        "author's recorded voice. Reels are silent; audio is a separate track.</p>",
        "<h2>Reels</h2>",
        f"<p>1080 x 1920, {fps} frames a second, silent. Every reel shows only the page scan and the "
        "catalogue card. The poem takes three quarters of the running time and the card the remaining "
        "quarter, placed at the end, at the stanza break, or at the start. Movements B and D pause at the "
        "share of their frames equal to the share of lines above the stanza break. Movement V holds the scan "
        "of each version of the piece in turn and dissolves into the next; its between card sits after the "
        "middle version. Nothing is shown above its true size.</p>",
        "<table><tr><th>movement</th><th>what moves</th></tr>",
    ]
    out += [f"<tr><td>{k}</td><td>{e(v)}</td></tr>" for k, v in MOVES.items()]
    out += ["</table><table><tr><th>card placement</th><th>where</th></tr>"]
    out += [f"<tr><td>{k}</td><td>{e(v)}</td></tr>" for k, v in PLACES.items()]
    out.append("</table><nav>" + "".join(f'<a href="#reels-{s}s">{s} s</a>' for s in lengths) + "</nav>")
    for secs in lengths:
        out += [f'<h3 id="reels-{secs}s">{secs} seconds</h3>', '<div class="wrap"><table><tr><th>file</th>'
                "<th>movement</th><th>card placement</th><th>frames</th><th>poem</th><th>card</th>"
                "<th>reel</th><th>storyboard (six frames)</th></tr>"]
        for r in (r for r in reels if r["length"] == secs):
            head = f"<tr><td>{e(r['stem'])}</td><td>{e(r['move'])}</td><td>{e(r['place'])}</td>"
            if r.get("skipped"):
                out.append(head + f"<td colspan=\"5\">not rendered for this page: {e(r['skipped'])}</td></tr>")
                continue
            vid = (f'<video controls muted preload="none" src="reel/{e(r["stem"])}.mp4"></video>'
                   if r.get("mp4") else "not rendered (--no-video)")
            out.append(head + f"<td>{r['frames']}</td><td>{r['poem_frames']} frames<br>{r['poem_s']} s</td>"
                       f"<td>{r['card_frames']} frames<br>{r['card_from_s']}–{r['card_to_s']} s</td><td>{vid}</td>"
                       f'<td><img loading="lazy" src="reel/{e(r["stem"])}.jpg" alt="storyboard {e(r["stem"])}"></td></tr>')
        out.append("</table></div>")
    out.append("<p>Other lengths: rerender with --seconds N [N ...].</p>")
    out += ["<h2>Loops, each alone</h2>",
            "<table><tr><th>loop</th><th>driven by</th>" + "".join(f"<th>{b} BPM</th>" for b in bpms) + "</tr>"]
    for row in loop_rows:
        cells = "".join(f'<td>{row["seconds"][b]} s<br><audio controls preload="none" src="audio/{e(row["files"][b])}">'
                        f"</audio></td>" for b in bpms)
        out.append(f"<tr><td>{e(row['key'])} · {e(row['name'])}</td><td>{e(row['driven'])}</td>{cells}</tr>")
    out += ["</table>", "<h2>Stacks (B, C, D ducked and panned by A)</h2>",
            "<p>Timeline = twice the longest loop, so every loop completes at least twice. The tempo is the "
            "author's to choose; one stack per tempo.</p>",
            "<table><tr><th>tempo</th><th>seconds</th><th>times each loop plays</th><th>stack</th></tr>"]
    for s in stacks:
        plays = ", ".join(f"{k} {v}" for k, v in s["plays"].items())
        out.append(f'<tr><td>{s["bpm"]} BPM</td><td>{s["seconds"]}</td><td>{e(plays)}</td>'
                   f'<td><audio controls preload="none" src="audio/{e(s["file"])}"></audio></td></tr>')
    out += ["</table>", "<h2>MIDI</h2>",
            f"<p>Type 1, {PPQ} PPQ, 4/4, one loop per track. Track 1 on channel 10 (36 accent, 42 other, 32nd, "
            "velocity 118 / 64); track 1b sends the CC11 duck curve and CC10 pan 24 / 104 by line to the "
            "channels of B, C and D (2, 3, 4); every track ends at its loop boundary; card fields carry one marker each. Tracks 5 and 6 of the record (vowels and consonants from "
            "the CMU pronouncing dictionary) are not rendered: that dictionary is not installed here.</p><ul>"]
    for m in midis:
        out.append(f'<li><a href="midi/{e(m["file"])}">{e(m["file"])}</a> · {m["tracks"]} tracks</li>')
    out += ["</ul>", "<p>File checksums are in manifest.json.</p>", "</body></html>", ""]
    return "\n".join(out)


# ------------------------------------------------------------------ build

def build(inp: fp.Inputs, page_id: str, date: str, out_dir: Path, lengths=LENGTHS, fps: int = 24,
          bpms=(40, 60, 100), video: bool = True) -> dict:
    page = measure(inp, page_id, date)
    if video and not shutil.which("ffmpeg"):
        raise Refused("ffmpeg not found (use --no-video for storyboards only)")
    out_dir = Path(out_dir)
    for sub in ("reel", "audio", "midi"):
        d = out_dir / sub
        if d.is_dir():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    reels = []
    for stem, move, place, secs in reel_options(lengths):
        row = {"stem": stem, "move": move, "place": place, "length": secs, "fps": fps, "frames": secs * fps}
        reel = Reel(page, move, place, secs * fps)
        try:
            segs = reel.segments()
        except Refused as e:          # e.g. no stanza gap to put the card between: listed, not rendered
            reels.append({**row, "mp4": False, "skipped": str(e)})
            continue
        poem_n, _ = quarter(reel.frames)
        row.update(card_span(segs, fps), poem_frames=poem_n, poem_s=round(poem_n / fps, 3),
                   shots=[list(x) for x in schedule(segs, fps)])
        mp4 = out_dir / "reel" / f"{stem}.mp4" if video else None
        info = render_reel(reel, fps, mp4, out_dir / "reel" / f"{stem}.jpg")
        reels.append({**row, "mp4": video, **info})
    (out_dir / "reel" / "reels.json").write_text(json.dumps(reels, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    lp = loops(page)
    loop_rows = []
    for k, (name, driven) in LOOPS.items():
        notes, length = lp[k]
        row = {"key": k, "name": name, "driven": driven, "sixteenths": length, "seconds": {}, "files": {}}
        for b in bpms:
            f = f"loop-{k}-{b}.wav"
            write_wav(out_dir / "audio" / f, render_loop(k, notes, length, b))
            row["files"][b] = f
            row["seconds"][b] = round(length * step_seconds(b), 1)
        loop_rows.append(row)
    stacks = []
    longest = max(lp[k][1] for k in ("A",) + STACK)
    for b in bpms:
        f = f"stack-{b}.wav"
        write_wav(out_dir / "audio" / f, stack(lp, b))
        stacks.append({"bpm": b, "file": f, "seconds": round(2 * longest * step_seconds(b), 1),
                       "plays": {k: round(2 * longest / lp[k][1], 2) for k in ("A",) + STACK}})
    midis = []
    for b in bpms:
        f = f"{page.vf}_loops_{b}bpm.mid"
        data = midi_file(lp, page, b)
        info = parse_midi(data)
        (out_dir / "midi" / f).write_bytes(data)
        midis.append({"file": f, "tracks": info["tracks"]})

    index = sheet_html(page, reels, loop_rows, stacks, midis, fps, list(bpms), list(lengths))
    no_poem_text(page, {"index.html": index,
                        "reel/reels.json": (out_dir / "reel" / "reels.json").read_text(encoding="utf-8")})
    (out_dir / "index.html").write_text(index, encoding="utf-8")

    rel = lambda p: str(Path(p).relative_to(inp.root))  # noqa: E731
    scan = inp.scan_path(page_id)
    manifest = {
        "tool": TOOL_VERSION, "pillow": PIL.__version__, "numpy": np.__version__,
        "ffmpeg": ffmpeg_version() if video else None, "page": page_id, "id": page.vf, "date": date,
        "seconds": list(lengths), "fps": fps, "bpm": list(bpms), "chosen": None,
        "inputs": {**{rel(inp.scan_path(v[0])): sha256_bytes(v[3]) for v in page.versions},
                   rel(scan): sha256_bytes(page.scan_bytes),
                   rel(inp.canon_path): sha256_bytes(inp.canon_path.read_bytes()),
                   rel(inp.review_path): sha256_bytes(inp.review_path.read_bytes()),
                   "release/facsimile/" + fp.SET_FILE.name:
                       sha256_bytes((inp.root / "release" / "facsimile" / fp.SET_FILE.name).read_bytes()),
                   "tools/fonts/" + fp.FONT.name: sha256_bytes(fp.FONT.read_bytes()),
                   rel(fp.prosody.path_for(inp.root, page_id)):
                       sha256_bytes(fp.prosody.path_for(inp.root, page_id).read_bytes())},
        "reviews": {"source": "studio export" if inp.db_dir is not None else "source/canonical.json",
                    "count": len(inp.reviews),
                    "sha256": sha256_bytes(json.dumps(inp.reviews, sort_keys=True).encode())},
        "files": {str(p.relative_to(out_dir)): sha256_bytes(p.read_bytes())
                  for p in sorted(out_dir.rglob("*")) if p.is_file() and p.name != "manifest.json"},
    }
    body = json.dumps(manifest, indent=1, sort_keys=True) + "\n"
    no_poem_text(page, {"manifest.json": body})
    (out_dir / "manifest.json").write_text(body, encoding="utf-8")
    return {"dir": str(out_dir), "reels": len(reels), "loops": len(loop_rows), "stacks": len(stacks),
            "midi": len(midis)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page")
    ap.add_argument("--date", required=True, help="the card's entered/rev.date, YYYY-MM-DD")
    ap.add_argument("--db", type=Path, help="Studio export (COLLECTION/ID.json) for the reviewed line readings")
    ap.add_argument("--out", type=Path, required=True, help="output folder (keep it outside the repository)")
    ap.add_argument("--seconds", type=int, nargs="+", default=list(LENGTHS), help="reel lengths (default 15 30)")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--bpm", type=int, nargs="+", default=[40, 60, 100])
    ap.add_argument("--no-video", action="store_true", help="storyboards only, no MP4 (no ffmpeg needed)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        if any(not 4 <= x <= 180 for x in args.seconds) or not 1 <= args.fps <= 60 or any(not 20 <= b <= 240 for b in args.bpm):
            raise Refused("--seconds 4..180, --fps 1..60, --bpm 20..240")
        out = args.out.resolve()
        if ROOT in out.parents or out == ROOT:
            raise Refused("--out must be outside the repository (rendered media is never committed)")
        res = build(fp.Inputs(ROOT, args.db), args.page, args.date, out, tuple(dict.fromkeys(args.seconds)), args.fps,
                    tuple(args.bpm), not args.no_video)
        print(f"{res['reels']} reels, {res['loops']} loops, {res['stacks']} stacks, {res['midi']} MIDI files")
        print(Path(res["dir"]) / "index.html")
        return 0
    except (Refused, fp.Refused, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64


if __name__ == "__main__":
    sys.exit(main())
