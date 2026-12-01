"""Red Room reverser rules (issue #24, spec section "Reverser rules").

Software Red Room renders a line by reversing its phone sequence, applying these rules,
synthesising that sequence with the forward bank, and reversing the whole buffer. This module
does the phone part. The rules are data (`reverser.json`). A lexicon entry's `rev` field
overrides the rule output for its word.

    python3 -m voice_build.reverse_phones M IH1 R ER0
"""
from __future__ import annotations

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path

if __package__:
    from . import phones as ph
else:  # pragma: no cover - direct script use
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from voice_build import phones as ph

REVERSER_PATH = Path(__file__).resolve().parent / "reverser.json"


@lru_cache(maxsize=1)
def rules() -> dict:
    data = json.loads(REVERSER_PATH.read_text(encoding="utf-8"))
    if data.get("phoneset") != ph.phoneset()["id"]:
        raise ph.PhoneError("reverser.json names a different phone set")
    return data["rules"]


def literal(tokens) -> list:
    """The reversed phone order with no rules: what reversing a rendered buffer back yields."""
    return list(reversed(ph.validate(tokens)))


def reverse_word(tokens, override=None) -> dict:
    """Reverse one word's phones and apply the reverser rules.

    Returns {"phones", "respelling", "flags", "source"}. `flags` lists the phones the rules keep
    without a clean reversal (index into the returned phones, phone, rule) for review.
    """
    forward = ph.validate(tokens)
    if override is not None:
        out = ph.validate(override)
        return {"phones": out, "respelling": ph.respell(out) if out else "", "flags": [], "source": "override"}
    r = rules()
    asp = r["aspiration"]
    split_aff = {k: v for k, v in r["split_affricate"].items() if k != "note"}
    split_diph = {k: v for k, v in r["split_diphthong"].items() if k not in ("note", "stress_on")}
    nucleus = r["split_diphthong"]["stress_on"]
    keep = set(r["keep_flag"]["phones"])
    syllabic = set(r["syllabic_check"]["phones"])
    syllabic_after = r["syllabic_check"]["after"]

    parts = [ph.split(t) for t in forward]
    n = len(parts)
    # Forward index i of a stop whose following vowel is stressed: that vowel is preceded by HH
    # in the reversed output.
    aspirated_vowels = {i + 1 for i, (b, _) in enumerate(parts)
                        if b in asp["stops"] and i + 1 < n and parts[i + 1][1] in asp["before_stress"]}
    out, flags = [], []
    for i in range(n - 1, -1, -1):
        b, stress = parts[i]
        if i in aspirated_vowels:
            out.append(asp["insert"])
        if b in split_aff:
            out.extend(split_aff[b])
        elif b in split_diph:
            for piece in split_diph[b]:
                out.append(piece + (stress if piece == nucleus[b] else "0"))
        else:
            out.append(forward[i])
            if b in keep:
                flags.append({"index": len(out) - 1, "phone": forward[i], "rule": "keep_flag"})
            elif b in syllabic and i > 0 and forward[i - 1] == syllabic_after and (
                    i == n - 1 or not ph.is_vowel(parts[i + 1][0])):
                flags.append({"index": len(out) - 1, "phone": forward[i], "rule": "syllabic_check"})
    return {"phones": out, "respelling": ph.respell(out), "flags": flags, "source": "rules"}


def reverse_line(words, overrides=None) -> list:
    """Reverse a line given as [(key, phones), ...] in reading order.

    Words come out in reverse order, each reversed by `reverse_word`. `overrides` maps a word key
    to the lexicon's `rev` phones.
    """
    overrides = overrides or {}
    result = []
    for key, tokens in reversed(list(words)):
        entry = reverse_word(tokens, overrides.get(key))
        entry["word"] = key
        result.append(entry)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Reverse ARPAbet phones by the Red Room reverser rules.")
    parser.add_argument("phones", nargs="+", help="ARPAbet tokens of one word, vowels with stress digits")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(reverse_word(args.phones), ensure_ascii=False))
    except ph.PhoneError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
