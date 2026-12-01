"""ARPAbet phone set v1 for the voice banks (issue #24).

The phone set is data (`phoneset.json`); this module loads it and validates phone tokens.
A token is an ARPAbet base symbol, plus a stress digit 0/1/2 on vowels only
(`IY1`, `T`, `pau`, `dx`). Standard library only.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
PHONESET_PATH = HERE / "phoneset.json"
STRESS_DIGITS = ("0", "1", "2")


class PhoneError(ValueError):
    """A phone token that is not in the phone set or carries stress where it may not."""


@lru_cache(maxsize=1)
def phoneset() -> dict:
    data = json.loads(PHONESET_PATH.read_text(encoding="utf-8"))
    table = {entry["arpabet"]: entry for entry in data["phones"]}
    if len(table) != len(data["phones"]):
        raise PhoneError("phoneset.json lists a phone twice")
    return {"id": data["id"], "table": table, "order": [entry["arpabet"] for entry in data["phones"]]}


def table() -> dict:
    return phoneset()["table"]


def order() -> list:
    """Phones in phone-set order (vowels, consonants, pau)."""
    return list(phoneset()["order"])


def vowels() -> list:
    return [p for p in order() if table()[p]["class"] == "vowel"]


def consonants() -> list:
    """Every non-vowel, non-silence phone, including the flap dx."""
    return [p for p in order() if table()[p]["class"] not in ("vowel", "silence")]


def is_vowel(base: str) -> bool:
    return table()[base]["class"] == "vowel"


def split(token: str) -> tuple:
    """Return (base, stress) for a phone token; stress is None for consonants and pau.

    Vowels must carry a stress digit (as CMUdict writes them); other phones must not.
    """
    if not isinstance(token, str) or not token:
        raise PhoneError(f"empty or non-string phone token: {token!r}")
    base, stress = token, None
    if token[-1] in STRESS_DIGITS:
        base, stress = token[:-1], token[-1]
    if base not in table():
        raise PhoneError(f"unknown phone: {token!r}")
    if is_vowel(base) and stress is None:
        raise PhoneError(f"vowel without a stress digit: {token!r}")
    if not is_vowel(base) and stress is not None:
        raise PhoneError(f"stress digit on a non-vowel: {token!r}")
    return base, stress


def validate(tokens) -> list:
    """Validate a list of phone tokens and return it as a new list."""
    if not isinstance(tokens, (list, tuple)):
        raise PhoneError("phones must be a list")
    for token in tokens:
        split(token)
    return list(tokens)


def base(token: str) -> str:
    return split(token)[0]


def respell(tokens) -> str:
    """Readable respelling of a word's phones: parts joined by '-', primary-stressed vowel in capitals.

    A provisional reading aid only; the pronunciation authority is the author's decision (D03).
    """
    parts = []
    for token in tokens:
        b, stress = split(token)
        text = table()[b]["respelling"]
        parts.append(text.upper() if stress == "1" else text)
    return "-".join(parts)
