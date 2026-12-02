#!/usr/bin/env python3
"""Ledger asks that a later decision settled (issue #450).

A chat-record ledger lists what waited on the author when it was written. When a later record
settles one of those asks, the old ledger still says "Needs the author", and two roll-ups would
keep showing it as waiting: docs/asks.md (tools/asks.py) and the Studio's Waiting tab
(studio/data/waiting.json, tools/author_waiting.py).

docs/asks/settled.json maps such an ask to the docs/decisions.md "Left open" item that settles it.
There is no fuzzy matching: an entry names the ledger's issue and the ask exactly as the ledger
gives it (Markdown kept), and the item number.

    {"settled": [{"issue": 207, "ask": "cover slide (shard or full page)", "left_open": 3}]}

Rules both tools apply:
- An entry applies when its issue is among the input's issues (a fixture without that issue
  leaves it out).
- An entry that applies must name an ask that exists in that issue, and an item whose text after
  its topic begins with "settled" (fully settled, or settled with a "Still open:" remainder).
  Otherwise the tools' --check / check fails and names the entry.
- tools/asks.py shows the ask as superseded, citing the item and the issues it cites.
- tools/author_waiting.py takes the ask's wording out of the waiting item that carries it (the
  whole item when the ask is all of it), reversibly (see that tool's docstring).

    python3 tools/settled_asks.py          # list the entries and whether each holds against the committed inputs

Exit codes: 0 every entry holds; 1 a problem; 2 the map is unreadable.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP = ROOT / "docs" / "asks" / "settled.json"
DECISIONS_MD = ROOT / "docs" / "decisions.md"

TOPIC = re.compile(r"^([^:]{1,40}):\s+(.*)$", re.S)
SETTLED = re.compile(r"^settled\b", re.I)
ISSUE_REF = re.compile(r"(?<![\w/])#(\d+)\b")


class MapError(ValueError):
    pass


def load(path: Path = MAP) -> list[dict]:
    """The entries of the map, validated for shape. A missing file is an empty map."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise MapError(f"{path.name}: unreadable: {e}")
    entries = data.get("settled") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        raise MapError(f"{path.name}: 'settled' must be a list")
    seen = set()
    for k, e in enumerate(entries):
        if not (isinstance(e, dict) and isinstance(e.get("issue"), int) and not isinstance(e.get("issue"), bool)
                and isinstance(e.get("ask"), str) and e["ask"].strip()
                and isinstance(e.get("left_open"), int) and not isinstance(e.get("left_open"), bool)):
            raise MapError(f"{path.name}: entry {k + 1} needs an integer issue, a non-empty ask and an integer left_open")
        key = (e["issue"], e["ask"])
        if key in seen:
            raise MapError(f"{path.name}: entry {k + 1} repeats issue #{e['issue']} ask {e['ask']!r}")
        seen.add(key)
    return [{"issue": e["issue"], "ask": e["ask"], "left_open": e["left_open"]} for e in entries]


def left_open(decisions_text: str | None) -> dict[int, dict]:
    """{n: {"settled": bool, "issues": [..]}} for every item under "## Left open". settled is True
    when the item's text after its topic begins with "settled", whether or not a remainder is open."""
    out, cur, inside = {}, None, False
    for ln in (decisions_text or "").replace("\r\n", "\n").split("\n"):
        if re.match(r"^##\s", ln):
            inside = bool(re.match(r"^##\s+Left open\s*$", ln, re.I))
            cur = None
            continue
        if not inside:
            continue
        m = re.match(r"^(\d+)\.\s+(.*)$", ln)
        if m:
            cur = {"n": int(m.group(1)), "raw": m.group(2).strip()}
            out[cur["n"]] = cur
        elif cur is not None and ln.strip() and ln.startswith((" ", "\t")):
            cur["raw"] += " " + ln.strip()
        elif not ln.strip():
            cur = None
    items = {}
    for n, it in out.items():
        raw = re.sub(r"\s+", " ", it["raw"]).strip()
        tm = TOPIC.match(raw)
        issues = []
        for m in ISSUE_REF.finditer(raw):
            if int(m.group(1)) not in issues:
                issues.append(int(m.group(1)))
        items[n] = {"settled": bool(tm and SETTLED.match(tm.group(2).strip())), "issues": issues}
    return items


def applying(entries: list[dict], issues) -> list[dict]:
    issues = set(issues)
    return [e for e in entries if e["issue"] in issues]


def item_problems(entries: list[dict], decisions_text: str | None) -> list[str]:
    """Entries whose Left open item is missing or not settled."""
    items = left_open(decisions_text)
    out = []
    for e in entries:
        it = items.get(e["left_open"])
        if it is None:
            out.append(f"issue #{e['issue']} ask {e['ask']!r}: docs/decisions.md has no Left open item {e['left_open']}")
        elif not it["settled"]:
            out.append(f"issue #{e['issue']} ask {e['ask']!r}: Left open {e['left_open']} is not marked settled")
    return out


def cite(entry: dict, decisions_text: str | None) -> str:
    """'`docs/decisions.md`, Left open 3 (#253)'."""
    issues = left_open(decisions_text).get(entry["left_open"], {}).get("issues") or []
    tail = f" ({', '.join(f'#{n}' for n in issues)})" if issues else ""
    return f"`docs/decisions.md`, Left open {entry['left_open']}{tail}"


def main(argv=None) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import asks  # noqa: E402

    try:
        entries = load(MAP)
    except MapError as e:
        print(e, file=sys.stderr)
        return 2
    decisions = DECISIONS_MD.read_text(encoding="utf-8") if DECISIONS_MD.exists() else None
    snap = asks.load(asks.SNAPSHOT)
    problems = item_problems(entries, decisions) + asks.settled_problems(asks.collect(snap), entries)
    for e in entries:
        print(f"#{e['issue']}  Left open {e['left_open']}  {e['ask']}")
    for p in problems:
        print("problem: " + p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
