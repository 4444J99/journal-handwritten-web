"""Read a lexicon file from the pronunciation pipeline for the voice engine (issue #24).

`tools/pronunciation.py lexicon --stressed --out FILE` writes `{word: phones}` with stress digits on
the vowels, which voice_build/engine.py needs for its prosody plan. A file written without
--stressed is refused here rather than given invented stress.
"""
from __future__ import annotations

import json
from pathlib import Path

if __package__:
    from . import phones as ph
else:  # pragma: no cover
    from voice_build import phones as ph

SCHEMA = "pronunciation-lexicon/1"


class LexiconError(ValueError):
    pass


def from_doc(doc) -> dict:
    """{word: [phones]} from a pronunciation-lexicon/1 document written with --stressed."""
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA:
        raise LexiconError(f"not a {SCHEMA} file")
    if doc.get("stressed") is not True:
        raise LexiconError("this lexicon has no stress digits; write it with `tools/pronunciation.py lexicon --stressed`")
    lex = doc.get("lexicon")
    if not isinstance(lex, dict):
        raise LexiconError("the file has no lexicon map")
    out = {}
    for word, phones in lex.items():
        try:
            out[word] = ph.validate(phones)
        except ph.PhoneError as exc:
            raise LexiconError(f"entry {len(out) + 1}: {exc}") from None
    return out


def load(path) -> dict:
    return from_doc(json.loads(Path(path).read_text(encoding="utf-8")))
