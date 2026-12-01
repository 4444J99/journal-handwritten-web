"""Forward-bank recording script generator (issue #24, spec section "Script generator").

Enumerates every diphone target over the 41-phone set (C-V, V-C, V-V, C-C, pau-X and X-pau),
packs the targets into nonsense words on the Festvox US pattern (t aa C V C aa) and writes:

    script.csv          id, word_phones, spelling_hint, targets, session, take, filename, isolated
    prompts.json        version 1 prompt packet, readable by the existing prompter (audio_pilot/)
    recording-script.md printable script
    coverage.json       every target and the prompt that carries it

The script is generated, never hand-written, so it can be rebuilt for another voice. The carrier
phrase is the author's decision (D02); without --carrier the words are read alone and the packet
says D02 is pending. Nothing here records, uploads or chooses for the author.

    python3 -m voice_build.make_script --out NEW_DIRECTORY [--carrier "say {} again"] [--per-session 350]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from itertools import zip_longest
from pathlib import Path

if __package__:
    from . import phones as ph
else:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from voice_build import phones as ph

SCRIPT_NAME = "fwd-diphone"
SCRIPT_VERSION = "1.0.0"
# The recording decisions the full forward bank waits on (docs/audio/author-decisions.md).
DECISIONS = {"D01": "reading style", "D02": "carrier phrase", "D03": "pronunciation authority",
             "D04": "vowel split", "D10": "microphone"}
SECONDS_PER_PROMPT = 6
FRAME, FRAME_V = "T", "AA"


def targets() -> list:
    """Every diphone target, in a fixed order: C-V, V-C, V-V, C-C, pau-X, X-pau."""
    v, c = ph.vowels(), ph.consonants()
    out = [(a, b) for a in c for b in v] + [(a, b) for a in v for b in c]
    out += [(a, b) for a in v for b in v] + [(a, b) for a in c for b in c]
    out += [("pau", x) for x in v + c] + [(x, "pau") for x in v + c]
    return out


def _stress(word, primary_index):
    """Give vowels stress digits: the vowel at primary_index gets 1, every other vowel 0."""
    return [p + ("1" if i == primary_index else "0") if ph.is_vowel(p) else p for i, p in enumerate(word)]


def _diphones(bases, isolated):
    seq = (["pau"] + bases + ["pau"]) if isolated else bases
    return list(zip(seq, seq[1:]))


def build() -> list:
    """Return the prompt words as dicts with phones, targets and the isolated flag."""
    v, c = ph.vowels(), ph.consonants()
    wanted = targets()
    covered = set()
    words = []

    def add(bases, primary, isolated=False):
        carried = list(dict.fromkeys(d for d in _diphones(bases, isolated) if d not in covered))
        covered.update(_diphones(bases, isolated))
        words.append({"bases": bases, "phones": _stress(bases, primary),
                      "targets": [d for d in carried if d in wanted_set], "isolated": isolated})

    wanted_set = set(wanted)
    # C-V and V-C: t aa C1 V C2 aa covers C1-V and V-C2 (target vowel stressed).
    for vowel in v:
        onsets = [x for x in c if (x, vowel) not in covered]
        codas = [x for x in c if (vowel, x) not in covered]
        for c1, c2 in zip_longest(onsets, codas):
            add([FRAME, FRAME_V, c1 or FRAME, vowel, c2 or FRAME, FRAME_V], 3)
    # V-V: t aa t V1 V2 t aa.
    for a in v:
        for b in v:
            if (a, b) not in covered:
                add([FRAME, FRAME_V, FRAME, a, b, FRAME, FRAME_V], 3)
    # C-C, two per word: t aa C1 C2 aa C3 C4 aa (stress on the middle aa).
    pending = [(a, b) for a in c for b in c if (a, b) not in covered]
    while pending:
        first = pending.pop(0)
        second = next((p for p in pending), None)
        if second is not None:
            pending.remove(second)
            add([FRAME, FRAME_V, first[0], first[1], FRAME_V, second[0], second[1], FRAME_V], 4)
        else:
            add([FRAME, FRAME_V, first[0], first[1], FRAME_V], 4)
        pending = [p for p in pending if p not in covered]
    # pau-X and X-pau: words read alone, X1 ... X2 with a t aa bridge.
    starts = [x for x in v + c if ("pau", x) not in covered]
    ends = [x for x in v + c if (x, "pau") not in covered]
    for x1, x2 in zip_longest(starts, ends):
        x1 = x1 or FRAME
        x2 = x2 or FRAME
        bases = [x1] + ([] if ph.is_vowel(x1) else [FRAME_V]) + [FRAME] + ([] if ph.is_vowel(x2) else [FRAME_V]) + [x2]
        add(bases, next(i for i, p in enumerate(bases) if ph.is_vowel(p)), isolated=True)
    missing = [d for d in wanted if d not in covered]
    if missing:  # pragma: no cover - the construction above covers every target by design
        raise RuntimeError(f"targets not covered: {missing[:5]}")
    return [w for w in words if w["targets"]]


def _carrier(carrier):
    if carrier is None:
        return None
    if not isinstance(carrier, str) or carrier.count("{}") != 1 or not carrier.replace("{}", "").strip():
        raise ValueError("--carrier must contain exactly one {} and some words around it")
    return carrier


def script(carrier=None, per_session=350) -> dict:
    """Build the whole script as data: rows for script.csv and the prompt packet."""
    carrier = _carrier(carrier)
    if not isinstance(per_session, int) or per_session < 1:
        raise ValueError("--per-session must be a positive integer")
    rows, prompts = [], []
    for n, word in enumerate(build(), 1):
        pid = f"{n:04d}"
        session = f"s{(n - 1) // per_session + 1:02d}"
        lower = " ".join(p.lower() for p in word["phones"])
        spelling = ph.respell(word["phones"])
        hint = f"{spelling}[{' '.join(b.lower() for b in word['bases'])}]"
        tgt = " ".join(f"{a}-{b}" for a, b in word["targets"])
        filename = f"fwd_{session}_{pid}_t1.wav"
        rows.append({"id": pid, "word_phones": lower, "spelling_hint": hint, "targets": tgt,
                     "session": session, "take": 1, "filename": filename,
                     "isolated": "yes" if word["isolated"] else "no"})
        read = spelling if word["isolated"] or carrier is None else carrier.replace("{}", spelling)
        how = ("Read the nonsense word alone, with silence before and after." if word["isolated"] else
               "Read the line with the target word stressed in its middle syllable." if carrier else
               "Read the nonsense word alone; the carrier phrase is pending decision D02.")
        prompts.append({"id": pid, "section": f"forward-bank {session}", "label": f"Diphone word {pid}",
                        "instruction": how + " Keep pitch, pace and effort even.",
                        "target": {"phones": word["phones"], "respelling": read, "diphones": tgt.split()},
                        "take_number": 1, "estimated_seconds": SECONDS_PER_PROMPT,
                        "requires_decisions": sorted(DECISIONS), "filename": filename,
                        "isolated": word["isolated"]})
    sessions = sorted({r["session"] for r in rows})
    packet = {"schema_version": 1, "packet_id": f"{SCRIPT_NAME}-v{SCRIPT_VERSION}", "fixture": False,
              "status": "proposed_pending_author_choices",
              "session_minutes": round(per_session * SECONDS_PER_PROMPT / 60),
              "recording_request": {"rule": f"{len(prompts)} prompts over {len(sessions)} sessions of up to "
                                            f"{per_session}; 48 kHz / 24-bit mono WAV, one file per prompt; "
                                            "start each session with its calibration take; masters are never edited in place.",
                                    "total_prompts": len(prompts), "sessions": len(sessions)},
              "carrier": carrier,
              "author_decisions": {k: {"topic": t, "choice": carrier if k == "D02" and carrier else None,
                                       "author": None, "source": None} for k, t in DECISIONS.items()},
              "phoneset": ph.phoneset()["id"], "script": {"name": SCRIPT_NAME, "version": SCRIPT_VERSION},
              "prompts": prompts,
              "notes": ["Generated by voice_build/make_script.py; nonsense words only, no journal text.",
                        "Respellings are provisional reading aids until the author chooses a pronunciation authority (D03).",
                        "The vowel inventory is the spec's v1 (no stressed/unstressed split); a split (D04) needs a v2 phone set."]}
    return {"rows": rows, "packet": packet}


def _csv(rows) -> bytes:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _markdown(data) -> bytes:
    packet = data["packet"]
    lines = [f"# Forward diphone script {SCRIPT_VERSION}", "",
             f"{len(packet['prompts'])} prompts. Carrier: "
             + (f"`{packet['carrier']}`" if packet["carrier"] else "pending (D02); read each word alone") + ".",
             "Decisions to settle before recording: " + ", ".join(f"{k} {v}" for k, v in DECISIONS.items()) + ".", ""]
    session = None
    for prompt, row in zip(packet["prompts"], data["rows"]):
        if row["session"] != session:
            session = row["session"]
            lines += [f"## Session {session}", ""]
        lines.append(f"- {row['id']} · {prompt['target']['respelling']} · `{row['word_phones']}` · {row['filename']}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def write(out, carrier=None, per_session=350) -> dict:
    out = Path(out)
    if out.exists():
        raise FileExistsError(f"{out} exists; choose a new directory")
    data = script(carrier, per_session)
    coverage = {"schema_version": 1, "phoneset": ph.phoneset()["id"], "targets": len(targets()),
                "by_target": {f"{a}-{b}": None for a, b in targets()}}
    for row in data["rows"]:
        for t in row["targets"].split():
            coverage["by_target"][t] = row["id"]
    coverage["uncovered"] = [t for t, pid in coverage["by_target"].items() if pid is None]
    out.mkdir(parents=True)
    files = {"script.csv": _csv(data["rows"]),
             "prompts.json": (json.dumps(data["packet"], indent=1, ensure_ascii=False) + "\n").encode("utf-8"),
             "recording-script.md": _markdown(data),
             "coverage.json": (json.dumps(coverage, indent=1) + "\n").encode("utf-8")}
    for name, payload in files.items():
        (out / name).write_bytes(payload)
    return {"directory": str(out), "prompts": len(data["rows"]), "targets": coverage["targets"],
            "uncovered": len(coverage["uncovered"]),
            "sessions": data["packet"]["recording_request"]["sessions"],
            "sha256": {name: hashlib.sha256(payload).hexdigest() for name, payload in files.items()}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Generate the forward diphone recording script.")
    parser.add_argument("--out", required=True, help="new directory to write into")
    parser.add_argument("--carrier", help="carrier phrase with {} where the word goes (decision D02)")
    parser.add_argument("--per-session", type=int, default=350)
    args = parser.parse_args(argv)
    try:
        result = write(args.out, args.carrier, args.per_session)
    except (ValueError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
