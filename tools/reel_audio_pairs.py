#!/usr/bin/env python3
"""Reel options paired with audio options, for the author to hear and see together (#255).

The reel movement options (A to E and V, `tools/media_options.py`) and the audio and MIDI options
(1 to 4, `tools/poem_audio.py`) are on main separately. This tool pairs them for one page:
every reel movement at one length (30 seconds by default) x every card placement x every audio
option x two tempos (30 and 60 BPM by default), each as a playable MP4 (the silent reel with
the option's audio laid under it), plus one `index.html` that lists every pairing with its
parameters. Nothing is marked chosen: the author chooses.

    python3 tools/reel_audio_pairs.py diary1 --date 2026-12-01 \
        --out OUTSIDE_REPO/pairs/2026-12-01/vf-0001 \
        [--db EXPORT] [--measurements audio_build/measurements/diary1.json] \
        [--seconds 30] [--fps 24] [--bpm 30 60] [--options 1 2 3 4] [--places end between start]

Timing (issue #207: "3/4 poem and 1/4 metadata" is a ratio of duration):
  - frames = seconds x fps; poem frames = round half up of 3/4 x frames; card frames = the rest
    (`media_options.quarter`: 30 s at 24 fps is 540 + 180 frames, 22.5 s + 7.5 s);
  - the audio starts at the reel's first frame and is cut at its last: exactly
    seconds x sample rate samples, the last FADE_SECONDS faded linearly to silence;
  - frame f begins at tick floor(f x bpm x PPQ / (60 x fps)) of the score, so the index can say
    which ticks (and which pulse steps) sound under the poem and which under the card;
  - the score is rendered only as far as the reel needs (ticks_in), never past it.

The folder it writes (outside the repository; rendered media is never committed):
    index.html                 every pairing, playable, with its parameters
    pairs/<reel>_option-<k>_<bpm>bpm.mp4   1080 x 1920 H.264 + AAC
    reel/<reel>.mp4, reel/<reel>.jpg       the silent reel and its storyboard
    audio/option-<k>_<bpm>bpm.wav          the audio cut to the reel's length
    pairs.json                 the same parameters as the index, one row per pairing
    manifest.json              sha256 of every file and input; tool, Pillow, NumPy and ffmpeg versions

Exit codes: 0 written, 64 usage error or refused.
"""
from __future__ import annotations

import argparse
import html
import io
import json
import shutil
import subprocess
import sys
import wave
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import poem_audio as pa  # noqa: E402  (standard library only)

TOOL_VERSION = "reel-audio-pairs/1"
SECONDS = (30,)
BPMS = (30, 60)
FPS = 24
FADE_SECONDS = 1.0
SR = pa.SAMPLE_RATE
PPQ = pa.PPQ


class Refused(Exception):
    pass


# ------------------------------------------------------------------ timing maths (pure, tested)

def quarter(frames: int) -> tuple:
    """(poem frames, card frames): three quarters of the running time to the poem, rounded half
    up; the card has the rest. Same rule as media_options.quarter."""
    poem = (3 * frames + 2) // 4
    return poem, frames - poem


def reel_samples(seconds: int, sr: int = SR) -> int:
    """Audio samples under a reel of whole seconds."""
    return seconds * sr


def frame_sample(frame: int, fps: int, sr: int = SR) -> int:
    """First audio sample of a video frame: round half up of frame x sr / fps."""
    return (2 * frame * sr + fps) // (2 * fps)


def tick_at_frame(frame: int, fps: int, bpm: int, ppq: int = PPQ) -> int:
    """Score tick sounding when a frame begins: floor(frame x bpm x ppq / (60 x fps))."""
    return frame * bpm * ppq // (60 * fps)


def ticks_in(seconds: int, bpm: int, ppq: int = PPQ) -> int:
    """Ticks needed to cover a reel: ceil(seconds x bpm x ppq / 60)."""
    return -(-seconds * bpm * ppq // 60)


def fade_samples(sr: int = SR, seconds: float = FADE_SECONDS) -> int:
    return int(round(sr * seconds))


def completions(window_ticks: int, loop_ticks: int) -> float:
    """How many times a loop plays through inside a window, to three places."""
    return round(window_ticks / loop_ticks, 3) if loop_ticks > 0 else 0.0


def steps_in(steps: list, loop_ticks: int, a: int, b: int) -> int:
    """Pulse steps (tiled every loop_ticks) whose start falls in [a, b)."""
    if b <= a or loop_ticks <= 0:
        return 0
    n, k = 0, 0
    while k * loop_ticks < b:
        off = k * loop_ticks
        n += sum(1 for st in steps if a <= off + st["start"] < b)
        k += 1
    return n


def fade_out(samples: array, channels: int, n_fade: int) -> array:
    """Linear fade to zero over the last n_fade frames of interleaved 16-bit samples; the last
    frame is silent."""
    frames = len(samples) // channels
    n_fade = min(n_fade, frames)
    out = array("h", samples)
    for j in range(n_fade):
        i = frames - n_fade + j
        g = (n_fade - 1 - j) / n_fade
        for c in range(channels):
            out[i * channels + c] = int(round(out[i * channels + c] * g))
    return out


def pairing_stem(reel_stem: str, option: str, bpm: int) -> str:
    return f"{reel_stem}_option-{option}_{bpm:03d}bpm"


# ------------------------------------------------------------------ audio

def reel_score(m: dict, option: str, seconds: int, bpm: int) -> dict:
    """The option's score with its timeline cut to what a reel of `seconds` needs at `bpm`."""
    score = pa.build_score(m, option)
    score["timeline"]["ticks"] = ticks_in(seconds, bpm)
    return score


def reel_wav(m: dict, option: str, seconds: int, bpm: int) -> bytes:
    """Stereo 16-bit WAV of exactly seconds x SR frames, faded out over FADE_SECONDS."""
    data = pa.render_wav(reel_score(m, option, seconds, bpm), bpm)
    with wave.open(io.BytesIO(data)) as r:
        ch, width, sr = r.getnchannels(), r.getsampwidth(), r.getframerate()
        raw = r.readframes(r.getnframes())
    if width != 2 or sr != SR:
        raise Refused("unexpected WAV format from poem_audio")
    pcm = array("h")
    pcm.frombytes(raw)
    if sys.byteorder != "little":
        pcm.byteswap()
    n = reel_samples(seconds)
    if len(pcm) < n * ch:
        raise Refused("rendered audio shorter than the reel")
    pcm = fade_out(pcm[: n * ch], ch, fade_samples())
    if sys.byteorder != "little":
        pcm.byteswap()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def audio_timing(m: dict, option: str, seconds: int, bpm: int, fps: int, card_first: int, card_frames: int) -> dict:
    """What of the score sounds under the poem and under the card."""
    score = reel_score(m, option, seconds, bpm)
    total = ticks_in(seconds, bpm)
    c0 = tick_at_frame(card_first, fps, bpm)
    c1 = tick_at_frame(card_first + card_frames, fps, bpm)
    p = score["pulse"]
    return {
        "ticks": total,
        "card_ticks": [c0, c1],
        "pulse_steps_total": steps_in(p["steps"], p["length_ticks"], 0, total),
        "pulse_steps_under_card": steps_in(p["steps"], p["length_ticks"], c0, c1),
        "pulse_completions": completions(total, p["length_ticks"]),
        "layer_completions": {k: completions(total, v["length_ticks"]) for k, v in score["layers"].items()},
        "loop_seconds": {k: round(v["length_ticks"] / PPQ * 60.0 / bpm, 3) for k, v in score["layers"].items()},
    }


# ------------------------------------------------------------------ muxing

def mux(video: Path, audio: Path, out: Path) -> None:
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2", "-shortest",
           "-fflags", "+bitexact", "-flags:a", "+bitexact", "-map_metadata", "-1", "-movflags", "+faststart",
           str(out)]
    if subprocess.run(cmd).returncode != 0:
        raise Refused(f"ffmpeg failed on {out.name}")


# ------------------------------------------------------------------ index

CSS = """body{background:#111;color:#ddd;font:14px/1.4 ui-monospace,Menlo,monospace;margin:16px}
h1{font-size:16px;font-weight:normal}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #333;padding:6px 8px;text-align:left;vertical-align:top}
th{color:#999;font-weight:normal}video{width:180px;height:320px;background:#000}
.k{color:#888}a{color:#9cf}details summary{cursor:pointer;color:#999}"""


def index_html(vf: str, rows: list, seconds: list, bpms: list, fps: int) -> str:
    e = html.escape
    out = ["<!doctype html><html lang=en><head><meta charset=utf-8>",
           "<meta name=viewport content='width=device-width,initial-scale=1'>",
           f"<title>{e(vf)} reel and audio pairings</title><style>{CSS}</style></head><body>",
           f"<h1>{e(vf)} &middot; reel and audio pairings &middot; {len(rows)} &middot; none chosen</h1>",
           f"<p class=k>reel length {e(', '.join(f'{s} s' for s in seconds))} &middot; {fps} fps &middot; "
           f"tempo {e(', '.join(f'{b} BPM' for b in bpms))} &middot; poem 3/4 and card 1/4 of the running time "
           "&middot; audio from the first frame, cut at the last, faded over the last "
           f"{FADE_SECONDS:g} s &middot; synthesised tones</p>",
           "<table><tr><th>pairing</th><th>reel</th><th>audio</th><th>timing</th><th>play</th></tr>"]
    for r in rows:
        a = r["audio"]
        layers = ", ".join(f"{k} {v}x" for k, v in a["layer_completions"].items())
        out.append(
            "<tr>"
            f"<td>{e(r['stem'])}</td>"
            f"<td>movement {e(r['move'])}<br><span class=k>{e(r['move_label'])}</span><br>card {e(r['place'])}"
            f"<br>{r['seconds']} s &middot; {r['frames']} frames</td>"
            f"<td>option {e(r['option'])} &middot; {r['bpm']} BPM<br><span class=k>{e(r['option_label'])}</span>"
            f"<br>pulse {e(r['pulse'])}</td>"
            f"<td>poem {r['poem_frames']} frames ({r['poem_s']} s)<br>card {r['card_from_s']}&ndash;{r['card_to_s']} s"
            f" ({r['card_frames']} frames)<br>ticks {a['ticks']}, card ticks {a['card_ticks'][0]}&ndash;{a['card_ticks'][1]}"
            f"<br>pulse steps {a['pulse_steps_total']} ({a['pulse_steps_under_card']} under the card)"
            f"<br>loops played: {e(layers)}</td>"
            f"<td><video controls preload=metadata playsinline src='pairs/{e(r['stem'])}.mp4'></video><br><a href='pairs/{e(r['stem'])}.mp4'>mp4</a> &middot; "
            f"<a href='audio/{e(r['wav'])}'>wav</a> &middot; <a href='reel/{e(r['reel'])}.jpg'>storyboard</a></td>"
            "</tr>")
    out.append("</table></body></html>\n")
    return "\n".join(out)


# ------------------------------------------------------------------ build

def input_name(path, root: Path = ROOT) -> str:
    """The manifest's name for an input file: its path in the repository, or external/<file name>
    for one given from outside it (--measurements), so the manifest never records a local path."""
    p = Path(path).resolve()
    return str(p.relative_to(Path(root).resolve())) if p.is_relative_to(Path(root).resolve()) else "external/" + p.name


def build(page_id: str, date: str, out_dir: Path, db: Path | None, meas_path: Path, seconds=SECONDS, fps: int = FPS,
          bpms=BPMS, options=None, places=None) -> dict:
    import numpy as np
    import PIL
    import facsimile_post as fp
    import media_options as mo

    if not shutil.which("ffmpeg"):
        raise Refused("ffmpeg not found")
    m = pa.load_measurements(meas_path)
    if m["page"] != page_id:
        raise Refused(f"measurements are for {m['page']}, not {page_id}")
    options = list(options or pa.OPTIONS)
    places = list(places or mo.PLACES)
    for k in options:
        if k not in pa.OPTIONS:
            raise Refused(f"unknown audio option {k}")
    for pl in places:
        if pl not in mo.PLACES:
            raise Refused(f"unknown card placement {pl}")
    inp = fp.Inputs(ROOT, db)
    page = mo.measure(inp, page_id, date)
    if page.vf != m["vf"]:
        raise Refused("measurements and page disagree on the identifier")

    out_dir = Path(out_dir)
    for sub in ("reel", "audio", "pairs"):
        d = out_dir / sub
        if d.is_dir():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    reels = []
    for stem, move, place, secs in mo.reel_options(seconds):
        if place not in places:
            continue
        reel = mo.Reel(page, move, place, secs * fps)
        try:
            segs = reel.segments()
        except mo.Refused as e:
            reels.append({"stem": stem, "move": move, "place": place, "seconds": secs, "skipped": str(e)})
            continue
        info = mo.render_reel(reel, fps, out_dir / "reel" / f"{stem}.mp4", out_dir / "reel" / f"{stem}.jpg")
        poem_n, card_n = quarter(reel.frames)
        span = mo.card_span(segs, fps)
        if span["card_frames"] != card_n:
            raise Refused(f"{stem}: card frames {span['card_frames']} != {card_n}")
        reels.append({"stem": stem, "move": move, "place": place, "seconds": secs, "frames": info["frames"],
                      "poem_frames": poem_n, "poem_s": round(poem_n / fps, 3), **span})

    wavs = {}
    for secs in seconds:
        for k in options:
            for b in bpms:
                name = f"option-{k}_{b:03d}bpm" + ("" if len(seconds) == 1 else f"_{secs}s") + ".wav"
                (out_dir / "audio" / name).write_bytes(reel_wav(m, k, secs, b))
                wavs[(secs, k, b)] = name

    rows, skipped = [], [r for r in reels if "skipped" in r]
    for r in reels:
        if "skipped" in r:
            continue
        for k in options:
            score = pa.build_score(m, k)
            for b in bpms:
                stem = pairing_stem(r["stem"], k, b)
                wav = wavs[(r["seconds"], k, b)]
                mux(out_dir / "reel" / f"{r['stem']}.mp4", out_dir / "audio" / wav, out_dir / "pairs" / f"{stem}.mp4")
                rows.append({
                    "stem": stem, "reel": r["stem"], "move": r["move"], "move_label": mo.MOVES[r["move"]],
                    "place": r["place"], "seconds": r["seconds"], "fps": fps, "frames": r["frames"],
                    "poem_frames": r["poem_frames"], "poem_s": r["poem_s"], "card_frames": r["card_frames"],
                    "card_first_frame": r["card_first_frame"], "card_from_s": r["card_from_s"],
                    "card_to_s": r["card_to_s"], "option": k, "option_label": pa.option_label(k),
                    "pulse": score["pulse"]["mode"], "bpm": b, "wav": wav, "chosen": False,
                    "audio": audio_timing(m, k, r["seconds"], b, fps, r["card_first_frame"], r["card_frames"]),
                })

    body = json.dumps({"tool": TOOL_VERSION, "page": page_id, "vf": page.vf, "chosen": None,
                       "skipped": skipped, "pairings": rows}, indent=1, sort_keys=True) + "\n"
    index = index_html(page.vf, rows, list(seconds), list(bpms), fps)
    mo.no_poem_text(page, {"index.html": index, "pairs.json": body})
    (out_dir / "pairs.json").write_text(body, encoding="utf-8")
    (out_dir / "index.html").write_text(index, encoding="utf-8")

    rel = lambda p: str(Path(p).resolve().relative_to(ROOT))  # noqa: E731
    manifest = {
        "tool": TOOL_VERSION, "media_options": mo.TOOL_VERSION, "poem_audio": pa.TOOL_VERSION,
        "pillow": PIL.__version__, "numpy": np.__version__, "ffmpeg": mo.ffmpeg_version(),
        "page": page_id, "id": page.vf, "date": date, "seconds": list(seconds), "fps": fps, "bpm": list(bpms),
        "options": options, "places": places, "chosen": None,
        "inputs": {rel(inp.scan_path(page_id)): pa.sha256_bytes(page.scan_bytes),
                   input_name(meas_path): pa.sha256_bytes(Path(meas_path).read_bytes()),
                   rel(inp.canon_path): pa.sha256_bytes(inp.canon_path.read_bytes())},
        "files": {str(p.relative_to(out_dir)): pa.sha256_bytes(p.read_bytes())
                  for p in sorted(out_dir.rglob("*")) if p.is_file() and p.name != "manifest.json"},
    }
    mbody = json.dumps(manifest, indent=1, sort_keys=True) + "\n"
    mo.no_poem_text(page, {"manifest.json": mbody})
    (out_dir / "manifest.json").write_text(mbody, encoding="utf-8")
    return {"dir": str(out_dir), "pairings": len(rows), "reels": len(reels) - len(skipped), "skipped": len(skipped),
            "audio": len(wavs)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page")
    ap.add_argument("--date", required=True, help="the card's entered/rev.date, YYYY-MM-DD")
    ap.add_argument("--db", type=Path, help="Studio export (COLLECTION/ID.json) for the reviewed line readings")
    ap.add_argument("--measurements", type=Path, help="poem_audio measurements (default audio_build/measurements/PAGE.json)")
    ap.add_argument("--out", type=Path, required=True, help="output folder (keep it outside the repository)")
    ap.add_argument("--seconds", type=int, nargs="+", default=list(SECONDS))
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--bpm", type=int, nargs="+", default=list(BPMS))
    ap.add_argument("--options", nargs="+", default=None, help="audio options (default all)")
    ap.add_argument("--places", nargs="+", default=None, help="card placements (default all)")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        if any(not 4 <= s <= 180 for s in args.seconds) or not 1 <= args.fps <= 60 or \
                any(not pa.MIDI_MIN_BPM <= b <= 400 for b in args.bpm):
            raise Refused(f"--seconds 4..180, --fps 1..60, --bpm {pa.MIDI_MIN_BPM}..400")
        out = args.out.resolve()
        if ROOT in out.parents or out == ROOT:
            raise Refused("--out must be outside the repository (rendered media is never committed)")
        meas = args.measurements or ROOT / "audio_build" / "measurements" / f"{args.page}.json"
        res = build(args.page, args.date, out, args.db, meas, tuple(dict.fromkeys(args.seconds)), args.fps,
                    tuple(dict.fromkeys(args.bpm)), args.options, args.places)
        print(f"{res['pairings']} pairings from {res['reels']} reels ({res['skipped']} not rendered) "
              f"and {res['audio']} audio files")
        print(Path(res["dir"]) / "index.html")
        return 0
    except (Refused, pa.Refused) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64
    except Exception as e:  # media_options / facsimile_post refusals
        if type(e).__name__ == "Refused":
            print(f"refused: {e}", file=sys.stderr)
            return 64
        raise


if __name__ == "__main__":
    sys.exit(main())
