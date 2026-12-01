"""Reference diphone engine (issue #24, spec sections "Segmentation" and "Browser engine").

Offline Python reference for the bank build and the line renderer:

    pitch_marks      glottal-pulse marks in voiced regions, fixed 10 ms marks elsewhere
    cut_diphones     units from reviewed phone labels: middle of phone 1, boundary, middle of phone 2
    build_bank       a bank (units with pitch marks and F0) from labelled takes
    td_psola         one unit to a planned F0 and duration (two-period Hann grains)
    join             equal-power crossfade, overlap chosen by cross-correlation within one period
    plan             prosody: class durations, final lengthening, declination, accents, final fall/rise, markup
    Voice.render     .vmk text -> buffer, timing map (word and phone starts) and warnings;
                     modes forward, mirror (reverse(forward[Y-X])) and Red Room (software)

The same text, mode and seed always give the same buffer. Unknown words are refused, never guessed.
Nothing here reads or writes audio files; callers pass NumPy arrays. No recording is implied: the
tests run on synthetic signals.
"""
from __future__ import annotations

import math
import random

import numpy as np

from . import phones as ph
from . import reverse_phones as rp
from . import vmk

F0_MIN, F0_MAX = 60.0, 400.0
UNVOICED_MARK_SECONDS = 0.010
JOIN_MIN_SECONDS, JOIN_MAX_SECONDS, JOIN_BASE_SECONDS = 0.005, 0.020, 0.010
# Base durations (seconds) per phone class; the spec leaves the values to the engine.
CLASS_SECONDS = {"vowel": 0.110, "stop": 0.070, "fricative": 0.090, "affricate": 0.100,
                 "nasal": 0.070, "liquid": 0.065, "glide": 0.060}
FLAP_SECONDS = 0.030
PAUSE_SECONDS = {"short": 0.150, "long": 0.400, "edge": 0.060}
FINAL_LENGTHENING = 1.4
DECLINATION = 0.15        # fraction of the base F0 lost across a phrase
STRESS_ACCENT = 0.08      # every primary-stressed vowel
MARKED_ACCENT = 0.20      # a ^ word's primary-stressed vowel
FINAL_FALL, FINAL_RISE = 0.15, 0.20
JITTER = 0.03             # seeded micro-timing, +/- fraction of each duration
STOP_CLOSURE_POINT = 0.35  # a stop's cut point sits in its closure, before the release


class EngineError(ValueError):
    """Bad input to the engine: unknown words, missing units, malformed audio or labels."""

    def __init__(self, message, **context):
        super().__init__(message)
        self.context = context


def _audio(x):
    a = np.asarray(x, dtype=np.float64)
    if a.ndim != 1 or not len(a) or not np.isfinite(a).all():
        raise EngineError("audio must be a nonempty finite mono array")
    return a


# ---------------------------------------------------------------- analysis

def frame_f0(x, sr, start, length):
    """F0 of one frame by normalised autocorrelation, or None when the frame is not voiced."""
    seg = x[start:start + length]
    if len(seg) < length or not np.any(seg):
        return None
    seg = seg - seg.mean()
    energy = float(np.dot(seg, seg))
    if energy <= 1e-12:
        return None
    lo, hi = int(sr / F0_MAX), min(int(sr / F0_MIN), length - 1)
    ac = np.correlate(seg, seg, mode="full")[length - 1:]
    ac = ac / energy
    lag = lo + int(np.argmax(ac[lo:hi + 1]))
    # Prefer the shortest lag whose peak is nearly as strong (avoids octave errors).
    for sub in (3, 2):
        cand = lag // sub
        if cand >= lo:
            w = max(1, cand // 20)
            local = cand - w + int(np.argmax(ac[cand - w:cand + w + 1]))
            if ac[local] > 0.85 * ac[lag]:
                lag = local
                break
    return sr / lag if ac[lag] >= 0.45 else None


def pitch_marks(samples, sr):
    """Return (marks, voiced): sample positions of pitch marks and a per-mark voiced flag.

    Voiced regions get one mark per glottal period at the waveform's largest magnitude in that
    period; unvoiced regions get marks every 10 ms.
    """
    x = _audio(samples)
    hop, win = int(sr * 0.005), int(sr * 0.030)
    n = len(x)
    f0s = []
    for start in range(0, max(1, n - win + 1), hop):
        f0s.append(frame_f0(x, sr, start, win))
    def f0_at(pos):
        i = min(max(0, (pos - win // 2) // hop), len(f0s) - 1) if f0s else 0
        return f0s[i] if f0s else None
    marks, voiced = [], []
    pos = 0
    step_u = max(1, int(sr * UNVOICED_MARK_SECONDS))
    while pos < n:
        f0 = f0_at(pos)
        if f0 is None:
            marks.append(pos)
            voiced.append(False)
            pos += step_u
            continue
        period = int(round(sr / f0))
        if marks and voiced[-1]:
            lo = marks[-1] + int(period * 0.7)
            hi = marks[-1] + int(period * 1.3)
        else:
            lo, hi = pos, pos + period
        lo, hi = min(lo, n - 1), min(hi, n)
        if hi <= lo:
            break
        peak = lo + int(np.argmax(np.abs(x[lo:hi])))
        if marks and peak <= marks[-1]:
            peak = marks[-1] + period
            if peak >= n:
                break
        marks.append(peak)
        voiced.append(True)
        pos = peak + int(period * 0.7)
    return np.asarray(marks, dtype=np.int64), np.asarray(voiced, dtype=bool)


def mean_f0(samples, sr):
    """Median F0 of the voiced frames of a signal, or None if none is voiced."""
    x = _audio(samples)
    win, hop = int(sr * 0.030), int(sr * 0.010)
    vals = [f for s in range(0, max(1, len(x) - win + 1), hop) if (f := frame_f0(x, sr, s, win))]
    return float(np.median(vals)) if vals else None


def _cut_point(interval):
    start, end = interval["start_frame"], interval["end_frame"]
    base = ph.split(interval["phone"])[0] if interval["phone"][-1] in "012" else interval["phone"]
    if base in ph.table() and ph.table()[base]["class"] == "stop":
        return start + int((end - start) * STOP_CLOSURE_POINT)
    return (start + end) // 2


def _label_base(label):
    if label == "pau" or label == "dx":
        return label
    try:
        return ph.split(label)[0]
    except ph.PhoneError:
        b = label.rstrip("012")
        if b in ph.table():
            return b
        raise EngineError("label is not a phone in the phone set", label=label) from None


def cut_diphones(intervals):
    """Cut every adjacent phone pair of a reviewed label list into a diphone.

    `intervals` is a contiguous list of {"phone", "start_frame", "end_frame"}. Returns a list of
    {"key", "start", "mid", "end"} in frames: start = middle of phone 1 (inside the closure for
    stops), mid = their boundary, end = middle of phone 2.
    """
    if not intervals:
        raise EngineError("no labels")
    for a, b in zip(intervals, intervals[1:]):
        if a["end_frame"] != b["start_frame"]:
            raise EngineError("labels must be contiguous", at=a["end_frame"])
    for it in intervals:
        if not (isinstance(it["start_frame"], int) and isinstance(it["end_frame"], int)) or it["end_frame"] <= it["start_frame"]:
            raise EngineError("each label needs integer frames with end after start", phone=it.get("phone"))
    out = []
    for a, b in zip(intervals, intervals[1:]):
        out.append({"key": f"{_label_base(a['phone'])}-{_label_base(b['phone'])}",
                    "start": _cut_point(a), "mid": a["end_frame"], "end": _cut_point(b)})
    return out


def build_bank(takes, sr):
    """Build a bank from labelled takes: [{"id", "samples", "labels"}].

    The first occurrence of each diphone wins (takes in the order given). Each unit keeps its
    samples, mid point, pitch marks, voiced flags, F0 and the take it came from.
    """
    units = {}
    for take in takes:
        x = _audio(take["samples"])
        for cut in cut_diphones(take["labels"]):
            if cut["key"] in units:
                continue
            if cut["end"] > len(x):
                raise EngineError("label runs past the end of its take", take=take["id"], unit=cut["key"])
            seg = x[cut["start"]:cut["end"]].copy()
            marks, voiced = pitch_marks(seg, sr)
            units[cut["key"]] = {"samples": seg, "mid": cut["mid"] - cut["start"], "marks": marks,
                                 "voiced": voiced, "f0": mean_f0(seg, sr), "take": take["id"],
                                 "source_frames": [cut["start"], cut["end"]]}
    return {"sample_rate": sr, "units": units}


def mirror_unit(forward_unit):
    """mirror[X-Y] = reverse(forward[Y-X]); pitch marks reflect as t' = T - t."""
    seg = forward_unit["samples"][::-1].copy()
    t = len(seg) - 1
    order = np.argsort(t - forward_unit["marks"], kind="stable")
    return {**forward_unit, "samples": seg, "mid": len(seg) - forward_unit["mid"],
            "marks": (t - forward_unit["marks"])[order], "voiced": forward_unit["voiced"][order],
            "derived": "mirror"}


# ---------------------------------------------------------------- synthesis

def td_psola(samples, marks, voiced, sr, *, duration, f0=None, mid=None, first=None):
    """Re-time one unit to `duration` seconds and, in voiced parts, to `f0` Hz.

    Grains are two analysis periods long under a Hann window, centred on the analysis marks.
    Synthesis marks are spaced at the target period (voiced) or the analysis spacing (unvoiced);
    each takes the grain whose analysis mark is nearest in mapped time, so grains repeat or
    drop for duration. With `mid` (the unit's phone boundary, in samples) and `first` (seconds
    planned for the part before it), each half is stretched to its own phone's planned share, so
    the boundary lands at `first` seconds; otherwise the stretch is uniform.
    """
    x = _audio(samples)
    marks = np.asarray(marks, dtype=np.int64)
    if not len(marks):
        raise EngineError("a unit needs pitch marks")
    n_out = max(1, int(round(duration * sr)))
    if mid is not None and first is not None:
        if not (0 < mid < len(x)) or not (0 < first < duration):
            raise EngineError("the boundary must fall inside the unit and inside the duration", mid=mid, first=first)
        out_mid = min(n_out - 1, max(1, int(round(first * sr))))
        def source_time(t):
            if t < out_mid:
                return t * mid / out_mid
            return mid + (t - out_mid) * (len(x) - mid) / (n_out - out_mid)
    else:
        def source_time(t):
            return t * len(x) / n_out
    spacing = np.diff(np.concatenate(([0], marks, [len(x)])))
    out = np.zeros(n_out + 2 * len(x))
    norm = np.zeros_like(out)
    t = 0.0
    while t < n_out:
        src = source_time(t)
        k = int(np.argmin(np.abs(marks - src)))
        m = int(marks[k])
        left = int(spacing[k]) if k > 0 else int(spacing[min(k + 1, len(spacing) - 1)])
        right = int(spacing[k + 1])
        half_l, half_r = max(1, left), max(1, right)
        lo, hi = max(0, m - half_l), min(len(x), m + half_r)
        grain = x[lo:hi]
        win = np.concatenate((np.hanning(2 * half_l + 1)[:half_l], np.hanning(2 * half_r + 1)[half_r:]))
        win = win[(lo - (m - half_l)):(lo - (m - half_l)) + len(grain)]
        at = int(round(t)) + len(x) - (m - lo)
        out[at:at + len(grain)] += grain * win
        norm[at:at + len(grain)] += win
        if voiced[k] and f0:
            t += sr / f0
        else:
            t += max(1.0, float(right) * 1.0)
    body = out[len(x):len(x) + n_out]
    w = norm[len(x):len(x) + n_out]
    body = np.where(w > 1e-3, body / np.maximum(w, 1e-3), body)
    return body


def join(a, b, sr, period=None):
    """Equal-power crossfade of b onto a. The overlap starts at 10 ms and moves within one pitch
    period (bounded to 5-20 ms) to where the two signals correlate best."""
    a, b = _audio(a), _audio(b)
    base = int(sr * JOIN_BASE_SECONDS)
    lo_n, hi_n = int(sr * JOIN_MIN_SECONDS), int(sr * JOIN_MAX_SECONDS)
    reach = int(period) if period else int(sr / 120)
    best, best_score = None, -np.inf
    for n in range(max(lo_n, base - reach), min(hi_n, base + reach) + 1):
        if n > len(a) or n > len(b) or n < 1:
            continue
        ta, tb = a[-n:], b[:n]
        denom = math.sqrt(float(np.dot(ta, ta)) * float(np.dot(tb, tb))) or 1.0
        score = float(np.dot(ta, tb)) / denom
        if score > best_score:
            best, best_score = n, score
    if best is None:
        return np.concatenate((a, b)), 0
    angle = np.linspace(0.0, math.pi / 2, best)
    mix = a[-best:] * np.cos(angle) + b[:best] * np.sin(angle)
    return np.concatenate((a[:-best], mix, b[best:])), best


def _phone_seconds(base):
    if base == "dx":
        return FLAP_SECONDS
    return CLASS_SECONDS[ph.table()[base]["class"]]


def plan(phrase, *, base_f0, seed):
    """Prosody plan for one phrase: [{"phone", "base", "seconds", "f0", "word"}].

    `phrase` is a list of {"phones", "word_index", "accent", "punct", "f0", "rate"} words.
    Durations: class base x markup rate x seeded jitter, the phrase's last syllable lengthened.
    F0: declining line from the phrase's base F0, raised on primary-stressed vowels (more on ^ words),
    the last vowel falling (. ! ; :) or rising (?) by the word's punctuation.
    """
    rng = random.Random(seed)
    flat = []
    for w in phrase:
        for token in w["phones"]:
            b, stress = ph.split(token)
            flat.append({"phone": token, "base": b, "stress": stress, "word": w["word_index"],
                         "accent": w["accent"], "rate": w["rate"], "f0_override": w["f0"]})
    if not flat:
        return []
    vowel_idx = [i for i, p in enumerate(flat) if ph.is_vowel(p["base"])]
    last_vowel = vowel_idx[-1] if vowel_idx else None
    final_from = vowel_idx[-1] if vowel_idx else len(flat) - 1
    # last syllable: from the consonants before the last vowel to the end
    while final_from > 0 and not ph.is_vowel(flat[final_from - 1]["base"]):
        final_from -= 1
    punct = phrase[-1]["punct"]
    n = len(flat)
    out = []
    for i, p in enumerate(flat):
        seconds = _phone_seconds(p["base"]) / p["rate"]
        if i >= final_from:
            seconds *= FINAL_LENGTHENING
        seconds *= 1.0 + rng.uniform(-JITTER, JITTER)
        base = p["f0_override"] or base_f0
        f0 = base * (1.0 - DECLINATION * (i / max(1, n - 1)))
        if p["stress"] == "1":
            f0 *= 1.0 + (MARKED_ACCENT if p["accent"] else STRESS_ACCENT)
        if i == last_vowel:
            if "?" in punct:
                f0 *= 1.0 + FINAL_RISE
            elif any(c in punct for c in ".!;:"):
                f0 *= 1.0 - FINAL_FALL
        out.append({"phone": p["phone"], "base": p["base"], "seconds": seconds,
                    "f0": max(F0_MIN, min(F0_MAX, f0)), "word": p["word"]})
    return out


class Voice:
    """A loaded bank plus lexicon. `render` follows the spec's per-line pipeline."""

    def __init__(self, bank, lexicon, *, base_f0=None):
        self.sr = int(bank["sample_rate"])
        self.units = bank["units"]
        self.lexicon = {k.lower(): ph.validate(v["pron"] if isinstance(v, dict) else v) for k, v in lexicon.items()}
        self.rev = {k.lower(): ph.validate(v["rev"]) for k, v in lexicon.items() if isinstance(v, dict) and v.get("rev")}
        f0s = [u["f0"] for u in self.units.values() if u.get("f0")]
        self.base_f0 = float(base_f0 or (np.median(f0s) if f0s else 110.0))

    def unknown_words(self, text):
        return vmk.unknown_words(vmk.parse(text), self.lexicon)

    def _unit(self, key, mode):
        if mode == "mirror":
            a, b = key.split("-")
            src = self.units.get(f"{b}-{a}")
            return mirror_unit(src) if src is not None else None
        return self.units.get(key)

    def _runs(self, items, mode):
        """Split a line into segments in order: ("words", run of one rendering mode) and
        ("pause", length). Every pause is kept, including one before the first word and pauses in a row."""
        runs, current = [], []
        word_index = 0
        for item in items:
            if item["type"] == "pause":
                if current:
                    runs.append(("words", current))
                    current = []
                runs.append(("pause", item["length"]))
                continue
            if item["type"] != "word":
                continue
            m = item["mode"] if item["mode"] != "forward" else mode
            pron = item["override"] or self.lexicon[item["key"]]
            w = {"key": item["key"], "phones": list(pron), "word_index": word_index, "accent": item["accent"],
                 "punct": item["punct"], "f0": item["f0"], "rate": item["rate"], "mode": m}
            word_index += 1
            if current and current[-1]["mode"] != m:
                runs.append(("words", current))
                current = []
            current.append(w)
        if current:
            runs.append(("words", current))
        return runs

    def _render_run(self, words, mode, seed, warnings):
        if mode == "redroom":
            rev = rp.reverse_line([(w["key"], w["phones"]) for w in words], self.rev)
            for r in rev:
                for f in r["flags"]:
                    warnings.append({"code": "reverser_flag", "word": r["word"], **f})
            originals = list(reversed(words))
            words = [{**o, "phones": r["phones"]} for o, r in zip(originals, rev)]
        steps = plan(words, base_f0=self.base_f0, seed=seed)
        seq = ["pau"] + [s["base"] for s in steps] + ["pau"]
        edge = {"phone": "pau", "base": "pau", "seconds": PAUSE_SECONDS["edge"], "f0": None, "word": None}
        full = [edge] + steps + [edge]
        unit_mode = "mirror" if mode == "mirror" else "forward"
        buf = None
        missing = []
        for i, (a, b) in enumerate(zip(seq, seq[1:])):
            key = f"{a}-{b}"
            unit = self._unit(key, unit_mode)
            if unit is None:
                missing.append(key)
                continue
            first = full[i]["seconds"] / 2
            dur = first + full[i + 1]["seconds"] / 2
            f0s = [f for f in (full[i]["f0"], full[i + 1]["f0"]) if f]
            f0 = sum(f0s) / len(f0s) if f0s else None
            part = td_psola(unit["samples"], unit["marks"], unit["voiced"], self.sr, duration=dur, f0=f0,
                             mid=unit["mid"] if 0 < unit["mid"] < len(unit["samples"]) else None, first=first)
            if buf is None:
                buf = part
            else:
                period = self.sr / f0 if f0 else None
                buf, _ = join(buf, part, self.sr, period)
        if missing:
            raise EngineError("the bank has no unit for these diphones; nothing is substituted",
                              units=sorted(set(missing)))
        # Phone starts: the planned durations, scaled to the rendered length (joins shorten it).
        total = len(buf) / self.sr
        planned = [s["seconds"] for s in full]
        scale = total / (sum(planned) - planned[0] / 2 - planned[-1] / 2)
        t = -planned[0] / 2 * scale
        timing = []
        for s in full:
            if s["base"] != "pau":
                timing.append({"phone": s["phone"], "word": s["word"], "start": max(0.0, t)})
            t += s["seconds"] * scale
        if mode == "redroom":
            buf = buf[::-1].copy()
            ends = [p["start"] for p in timing[1:]] + [total]
            timing = [{**p, "start": max(0.0, total - e)} for p, e in zip(timing, ends)][::-1]
        return buf, timing

    def render(self, text, *, mode="forward", seed=0, rate=1.0):
        """Render one line of `.vmk` text. Returns (buffer, timing, warnings).

        `mode` is the default for words outside <rev>/<mirror> spans: "forward", "mirror" or
        "redroom". timing = {"words": [{"index", "key", "start"}], "phones": [{"phone", "word", "start"}]},
        seconds from the start of the buffer.
        """
        if mode not in ("forward", "mirror", "redroom"):
            raise EngineError("mode must be forward, mirror or redroom", mode=mode)
        if not (0.25 <= rate <= 4.0):
            raise EngineError("rate must be between 0.25 and 4", rate=rate)
        items = vmk.parse(text)
        unknown = vmk.unknown_words(items, self.lexicon)
        if unknown:
            raise EngineError("unknown words; the engine does not guess", words=unknown)
        warnings = []
        for item in items:
            if item["type"] == "word":
                item["rate"] *= rate
                if item["perf"]:
                    warnings.append({"code": "no_performed_units", "word": item["key"]})
        runs = self._runs(items, mode)
        if not any(kind == "words" for kind, _ in runs):
            raise EngineError("nothing to render")
        out, phones_t = np.zeros(0), []
        n = 0  # index of the word run, which seeds its plan
        for kind, value in runs:
            if kind == "pause":
                out = np.concatenate((out, np.zeros(int(PAUSE_SECONDS[value] * self.sr))))
                continue
            buf, timing = self._render_run(value, value[0]["mode"], seed * 1009 + n, warnings)
            n += 1
            offset = len(out) / self.sr
            phones_t += [{**p, "start": round(p["start"] + offset, 6)} for p in timing]
            out = np.concatenate((out, buf))
        word_t = {}
        for p in phones_t:
            if p["word"] not in word_t or p["start"] < word_t[p["word"]]:
                word_t[p["word"]] = p["start"]
        keys = [i["key"] for i in items if i["type"] == "word"]
        words_t = sorted(({"index": i, "key": keys[i], "start": s} for i, s in word_t.items()), key=lambda w: w["start"])
        return out, {"words": words_t, "phones": phones_t}, warnings
