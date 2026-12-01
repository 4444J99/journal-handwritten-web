"""Performed Red Room scripts A and B (issue #24, spec section "Red Room, performed").

    Script A  the most frequent words of the transcribed pages (spec: 300), each with its reversed
              form by the reverser rules, for the author to perform backwards.
    Script B  reversed carrier words for the most frequent high-audibility diphones of the reversed
              corpus (spec: about 200): vowel-vowel, vowel-sonorant and sonorant-vowel.

Script B is built from the committed, text-free audio_build/pronunciation/summary.json and holds
nonsense words only. Script A holds words from the transcription: it is written only to a new local
directory the operator names, like the pronunciation queue, and must not be committed. Script C
(whole poem lines) is the author's choice (D05) and is not generated.

    python3 -m voice_build.perf_script b --out NEW_DIR [--count 200]
    python3 -m voice_build.perf_script a --out NEW_DIR [--count 300]    # needs pronouncing

Each directory gets script.csv and a version 1 prompts.json for the prompter (audio_pilot/).
Files are named perf_<script>_<id>_t<take>.wav, as the spec names them.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path

if __package__:
    from . import phones as ph
    from . import reverse_phones as rp
else:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from voice_build import phones as ph
    from voice_build import reverse_phones as rp

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "audio_build" / "pronunciation" / "summary.json"
SONORANT = ("nasal", "liquid", "glide")
DECISIONS = {"D01": "reading style", "D03": "pronunciation authority", "D05": "performed material",
             "D10": "microphone"}
SECONDS_PER_PROMPT = 10


def _kind(base):
    cls = ph.table()[base]["class"] if base in ph.table() else None
    return "V" if cls == "vowel" else "S" if cls in SONORANT else None


def audible(key):
    """True for a vowel-vowel, vowel-sonorant or sonorant-vowel diphone key such as 'AA-N'."""
    a, _, b = key.partition("-")
    pair = (_kind(a), _kind(b))
    return pair in (("V", "V"), ("V", "S"), ("S", "V"))


def carrier_word(key):
    """A nonsense word holding the diphone in a stressed syllable, t aa framing, vowels stressed."""
    a, b = key.split("-")
    if _kind(a) == "V" and _kind(b) == "V":
        bases, primary = ["T", "AA", "T", a, b, "T", "AA"], 3
    elif _kind(a) == "V":
        bases, primary = ["T", "AA", "T", a, b, "AA"], 3
    else:
        bases, primary = ["T", "AA", a, b, "T", "AA"], 3
    return [p + ("1" if i == primary else "0") if ph.is_vowel(p) else p for i, p in enumerate(bases)]


def _refuse_existing(out):
    out = Path(out)
    if out.exists():
        raise FileExistsError(f"{out} exists; choose a new directory")
    return out


def _packet(script, rows, prompts, note):
    return {"schema_version": 1, "packet_id": f"red-room-performed-{script.lower()}-v1", "fixture": False,
            "status": "proposed_pending_author_choices",
            "session_minutes": round(len(prompts) * SECONDS_PER_PROMPT / 60),
            "recording_request": {"rule": f"Script {script}: {len(prompts)} prompts. Record the take as performed; "
                                          "alignment runs on the take as recorded, then audio and labels flip together.",
                                  "total_prompts": len(prompts)},
            "author_decisions": {k: {"topic": t, "choice": None, "author": None, "source": None} for k, t in DECISIONS.items()},
            "phoneset": ph.phoneset()["id"], "prompts": prompts, "notes": [note]}


def _write(out, rows, packet):
    out.mkdir(parents=True)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    (out / "script.csv").write_text(buf.getvalue(), encoding="utf-8")
    (out / "prompts.json").write_text(json.dumps(packet, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def script_b(summary, count=200):
    """Rows and packet for Script B from a pronunciation summary (its reviewed reversed inventory)."""
    if not isinstance(count, int) or count < 1:
        raise ValueError("--count must be a positive integer")
    reversed_counts = summary["diphones"]["reversed"]
    ranked = sorted((k for k in reversed_counts if audible(k)), key=lambda k: (-reversed_counts[k], k))[:count]
    rows, prompts = [], []
    for n, key in enumerate(ranked, 1):
        pid = f"B{n:03d}"
        word = carrier_word(key)
        back = rp.reverse_word(word)
        rows.append({"id": pid, "target": key, "corpus_count": reversed_counts[key],
                     "word_phones": " ".join(p.lower() for p in word),
                     "reversed_phones": " ".join(p.lower() for p in back["phones"]),
                     "reversed_respelling": back["respelling"], "filename": f"perf_B_{pid}_t1.wav"})
        prompts.append({"id": pid, "section": "red-room-performed B", "label": f"Reversed carrier {pid} ({key})",
                        "instruction": "Perform the reversed form backwards, at an even pitch and pace. "
                                       "Practice by imitating the forward word played reversed.",
                        "target": {"phones": back["phones"], "respelling": back["respelling"], "diphones": [key],
                                   "forward_phones": word},
                        "take_number": 1, "estimated_seconds": SECONDS_PER_PROMPT,
                        "requires_decisions": sorted(DECISIONS), "filename": rows[-1]["filename"]})
    packet = _packet("B", rows, prompts, "Nonsense words only. Targets ranked by their count in the corpus's reversed "
                                         "diphone inventory (audio_build/pronunciation/summary.json).")
    packet["available_targets"] = sum(1 for k in reversed_counts if audible(k))
    return rows, packet


def corpus_words(root, pron):
    """[(word, stressed phones, occurrences)] for every resolved word of the transcribed pages."""
    sys.path.insert(0, str(Path(root) / "tools"))
    import pronunciation as pn
    lines, _ = pn.corpus(Path(root))
    entries = pn.build(lines, pn.load_author(Path(root)), pron)
    out = []
    for e in entries.values():
        if e["kind"] == "word" and e["state"] in pn.RESOLVED:
            out.append((e["key"], pn.with_stress(e["phones"], e["stress"]), len(e["occurrences"])))
    return out


def script_a(words, count=300, overrides=None):
    """Rows and packet for Script A from [(word, stressed phones, occurrences)]."""
    if not isinstance(count, int) or count < 1:
        raise ValueError("--count must be a positive integer")
    overrides = overrides or {}
    ranked = sorted(words, key=lambda w: (-w[2], w[0]))[:count]
    rows, prompts = [], []
    for n, (word, phones, occ) in enumerate(ranked, 1):
        pid = f"A{n:03d}"
        back = rp.reverse_word(phones, overrides.get(word))
        rows.append({"id": pid, "word": word, "occurrences": occ, "forward_phones": " ".join(phones),
                     "reversed_phones": " ".join(back["phones"]), "reversed_respelling": back["respelling"],
                     "review_flags": " ".join(f"{f['phone']}:{f['rule']}" for f in back["flags"]),
                     "filename": f"perf_A_{pid}_t1.wav"})
        prompts.append({"id": pid, "section": "red-room-performed A", "label": f"Reversed word {pid}",
                        "instruction": "Perform the word backwards, at an even pitch and pace. "
                                       "Practice by imitating your forward take played reversed.",
                        "target": {"phones": back["phones"], "respelling": back["respelling"], "word": word,
                                   "forward_phones": phones, "flags": back["flags"]},
                        "take_number": 1, "estimated_seconds": SECONDS_PER_PROMPT,
                        "requires_decisions": sorted(DECISIONS), "filename": rows[-1]["filename"]})
    packet = _packet("A", rows, prompts, "Local file with words from the transcription; do not commit.")
    packet["available_words"] = len(words)
    return rows, packet


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Performed Red Room scripts A and B.")
    sub = parser.add_subparsers(dest="script", required=True)
    b = sub.add_parser("b", help="reversed carrier words for high-audibility diphones (text-free)")
    b.add_argument("--out", required=True)
    b.add_argument("--count", type=int, default=200)
    b.add_argument("--summary", default=str(SUMMARY))
    a = sub.add_parser("a", help="the most frequent words, reversed (local file: holds words)")
    a.add_argument("--out", required=True)
    a.add_argument("--count", type=int, default=300)
    a.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    try:
        out = _refuse_existing(args.out)
        if args.script == "b":
            rows, packet = script_b(json.loads(Path(args.summary).read_text(encoding="utf-8")), args.count)
            avail = packet["available_targets"]
        else:
            sys.path.insert(0, str(Path(args.root) / "tools"))
            import prosody
            pron = prosody.dictionary()
            if pron is None:
                raise ValueError("the CMU pronouncing dictionary is needed: pip install pronouncing")
            rows, packet = script_a(corpus_words(args.root, pron), args.count)
            avail = packet["available_words"]
        if not rows:
            raise ValueError("nothing to write")
        _write(out, rows, packet)
    except (ValueError, FileExistsError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"script": args.script.upper(), "prompts": len(rows), "available": avail, "directory": str(out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
