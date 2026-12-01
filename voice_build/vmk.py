"""Parser for `.vmk`, the voice markup of issue #24 (spec section "Inline markup").

Plain text with these marks:

    {M IH1 R ER0}       phoneme override for the preceding word
    <rev>...</rev>      render the span in Red Room (software)
    <mirror>...</mirror> render the span in Mirror mode
    <perf>...</perf>    use performed backward units where they exist
    /  and  //          short and long pause (a slash is always a pause mark)
    ^word               pitch accent on the word
    <f0 180>            pitch target in Hz until the next f0 tag; <f0 auto> returns to the plan
    <rate 0.8>          duration scale until the next rate tag

`parse(text)` returns a list of items. Words carry the mode and settings in force where they
stand. Errors raise VmkError with the character offset. Standard library only.
"""
from __future__ import annotations

import re

if __package__:
    from . import phones as ph
else:  # pragma: no cover
    from voice_build import phones as ph

SPANS = ("rev", "mirror", "perf")
F0_RANGE = (40.0, 500.0)
RATE_RANGE = (0.25, 4.0)
TRAILING_PUNCT = ".,;:!?—–…\"')]’”"
# The edge characters tools/pronunciation.py strips from a word; word_key() strips the same set and
# writes curly apostrophes as ASCII, so its keys match that pipeline's lexicon.
EDGE = "\"'()[]{}.,!?;:…—–-_*‘’“”"
_TOKEN = re.compile(r"\s+|<[^>]*>?|\{[^}]*\}?|//|/|\^|[^\s<{/^]+")
_TAG = re.compile(r"<\s*(/?)\s*([a-z0-9]+)\s*([^>]*)>\Z")


class VmkError(ValueError):
    def __init__(self, message, offset):
        super().__init__(f"{message} (at character {offset})")
        self.offset = offset


def _number(text, low, high, what, offset):
    try:
        value = float(text)
    except ValueError:
        raise VmkError(f"{what} needs a number, got {text!r}", offset) from None
    if not (low <= value <= high):
        raise VmkError(f"{what} {value:g} is outside {low:g} to {high:g}", offset)
    return value


def word_key(text: str) -> str:
    """Lexicon key of a word token: lower case, surrounding punctuation removed."""
    return text.replace("’", "'").replace("‘", "'").strip(EDGE).casefold()


def parse(text: str) -> list:
    if not isinstance(text, str):
        raise VmkError("markup must be a string", 0)
    items = []
    open_spans = []  # (name, offset)
    f0, rate = None, 1.0
    accent_at = None
    last_word = None  # index into items of the word an override may attach to
    expected = 0
    for match in _TOKEN.finditer(text):
        tok, at = match.group(0), match.start()
        if at != expected:  # pragma: no cover - the token pattern matches every character
            raise VmkError("unreadable text", expected)
        expected = match.end()
        if tok.isspace():
            continue
        if accent_at is not None and (tok.startswith("<") or tok.startswith("{") or tok in ("/", "//", "^")):
            raise VmkError("^ must stand directly before a word", accent_at)
        if tok.startswith("<"):
            m = _TAG.match(tok)
            if not m:
                raise VmkError(f"malformed tag {tok!r}", at)
            closing, name, arg = m.group(1) == "/", m.group(2), m.group(3).strip()
            if name in SPANS:
                if arg:
                    raise VmkError(f"<{name}> takes no argument", at)
                names = [s for s, _ in open_spans]
                if closing:
                    if not open_spans or open_spans[-1][0] != name:
                        raise VmkError(f"</{name}> does not close the innermost open span", at)
                    open_spans.pop()
                else:
                    if name in names:
                        raise VmkError(f"<{name}> is already open", at)
                    if {name, *names} >= {"rev", "mirror"}:
                        raise VmkError("<rev> and <mirror> cannot overlap", at)
                    open_spans.append((name, at))
            elif name in ("f0", "rate") and not closing:
                if name == "f0":
                    f0 = None if arg == "auto" else _number(arg, *F0_RANGE, "f0", at)
                else:
                    rate = _number(arg, *RATE_RANGE, "rate", at)
            else:
                raise VmkError(f"unknown tag {tok!r}", at)
            last_word = None
            continue
        if tok.startswith("{"):
            if not tok.endswith("}"):
                raise VmkError("unclosed phoneme override", at)
            if last_word is None:
                raise VmkError("a phoneme override must follow a word", at)
            body = tok[1:-1].split()
            if not body:
                raise VmkError("empty phoneme override", at)
            try:
                ph.validate(body)
            except ph.PhoneError as exc:
                raise VmkError(str(exc), at) from None
            if items[last_word]["override"] is not None:
                raise VmkError("a word takes one phoneme override", at)
            items[last_word]["override"] = body
            continue
        if tok in ("/", "//"):
            items.append({"type": "pause", "length": "long" if tok == "//" else "short", "offset": at})
            last_word = None
            continue
        if tok == "^":
            accent_at = at
            continue
        key = word_key(tok)
        if not key:
            if accent_at is not None:
                raise VmkError("^ must stand directly before a word", accent_at)
            if last_word is not None:
                items[last_word]["punct"] += tok
            else:
                items.append({"type": "punct", "text": tok, "offset": at})
            continue
        names = [s for s, _ in open_spans]
        mode = "redroom" if "rev" in names else "mirror" if "mirror" in names else "forward"
        stripped = tok.rstrip(TRAILING_PUNCT)
        items.append({"type": "word", "text": tok, "key": key, "override": None,
                      "accent": accent_at is not None, "punct": tok[len(stripped):],
                      "mode": mode, "perf": "perf" in names, "f0": f0, "rate": rate,
                      "offset": accent_at if accent_at is not None else at})
        accent_at = None
        last_word = len(items) - 1
    if accent_at is not None:
        raise VmkError("^ at the end of the text", accent_at)
    if open_spans:
        name, at = open_spans[-1]
        raise VmkError(f"<{name}> is never closed", at)
    return items


def words(items) -> list:
    return [item for item in items if item["type"] == "word"]


def unknown_words(items, lexicon) -> list:
    """Word keys that have neither an inline override nor a lexicon entry, in first-seen order.

    The engine refuses to guess these (spec: "the engine refuses to guess and flags the word for
    the studio").
    """
    seen, missing = set(), []
    for item in words(items):
        if item["override"] is None and item["key"] not in lexicon and item["key"] not in seen:
            seen.add(item["key"])
            missing.append(item["key"])
    return missing
