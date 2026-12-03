#!/usr/bin/env python3
"""What waits on the author: the Studio's Waiting list (issue #396).

The ledger comments on issues labelled `worked` (and docs/asks.md when it exists) record, per
chat record, what is done and what "needs the author's own hand". This tool reads those records
and bakes one read-only file for the private Studio, studio/data/waiting.json: each waiting item,
what exactly is needed (the ledger's own words), and where the author does it (a Studio place,
an options sheet, a command, or the issue itself).

A third source is docs/decisions.md, the numbered list under "## Left open" (issue #422): what the
author stated as undecided. Each open item becomes a waiting entry: `ask` is "Left open N",
`needed` is the item's text as written there, `left_open` is {n, text, issues} with the issues it
cites. Its places are the option sheet that answers it (OPTION_SHEETS, matched on the item's topic,
or on its text when it has no topic, or a sheet the item names), any Studio place its words point to, then every issue it cites
(docs/decisions.md itself when it cites none).

Settled items. An item whose text, after its topic ("Cover slide:"), begins with "settled" is
settled and is not listed. If it goes on with "Still open:", only that remainder is listed, as
"<topic>: <remainder>" (today item 5: the tags are settled, the form of each page is not).

Matching rule (an open item already present from a ledger or asks.md). A ledger or asks.md entry
cites open item N when its ask or needed text says `Left open N` (also `"Left open" N`,
`Left open #N`, `"Left open", item N`) or `open item N` / `decisions.md item N`; a bare
"open decision N" is not a citation, because ledgers use it for their own record's numbering.
The open item is then merged into the FIRST entry that cites it (items in issue order, then in
the order their record lists them): that entry gains `left_open` (a list, since one entry can cite
several items) and the open item's places it did not already have, each marked
`"from": "left_open"`. No separate entry is written for it. Later entries citing the same item
are left as they are. An open item that no entry cites gets its own entry (source "decisions").

Asks a later decision settled (issue #450). docs/asks/settled.json (tools/settled_asks.py) names a
ledger ask exactly, with its issue and the Left open item that settles it. In an item of that
issue whose `needed` holds the ask's wording, the wording is taken out: with its list number
before it ("4 cover slide ...") and the "; " after it, or the "; " before it when it is last. The
item keeps its id, gains `settled` (a list of {ask, left_open}) and `needed_ledger` (the ledger's
own text). An item that is nothing but the ask leaves the list; it is kept, with its position, in
the top-level `settled_items`. An entry for an issue the list holds that matches no item's text,
or whose item docs/decisions.md does not mark settled, fails build and --check (exit 1).

Decided asks with a tool (#454). DECIDED_ASKS names a decision docs/decisions.md records outside
"Left open" that leaves something for the author's hand, with the command that checks his text
(today: the profile Name, Bio and Links, python3 tools/profile_check.py). While docs/decisions.md
holds the decision's words, one entry is added with source "decided", `needed` the decision's
sentence as written, and places: the command, its sheet, the issue the sentence cites.

Both are reversible: dropping the "decisions" and "decided" entries, every `left_open` field and every place
marked `"from": "left_open"`, then putting back each `needed_ledger` and each of `settled_items`,
gives back the file the ledgers and asks.md alone make. That is how `build` without --ledgers
re-bakes docs/decisions.md and the settled map into the committed file, and how `build --check`
without --ledgers fails when the committed file is stale with respect to them.

    python3 tools/author_waiting.py refresh                  # read the ledgers with gh, write studio/data/waiting.json
    python3 tools/author_waiting.py refresh --save-raw F     # also keep the ledger snapshot it read (do not commit it)
    python3 tools/author_waiting.py build --ledgers F        # offline: build from a saved snapshot
    python3 tools/author_waiting.py build --ledgers F --check   # exit 1 if waiting.json differs from what F gives
    python3 tools/author_waiting.py build                    # re-bake docs/decisions.md into the committed file
    python3 tools/author_waiting.py build --check            # exit 1 if waiting.json is stale against docs/decisions.md

Nothing here marks anything done. An item leaves the list only when a newer ledger (or asks.md)
stops listing it as waiting, or docs/decisions.md marks it settled. Output is deterministic: the
same ledgers, asks.md and decisions.md give the same bytes (no clock, ledger items in issue order,
then in the order the record lists them, then unmerged open items in their decisions.md order).

Snapshot format (what `refresh` reads from GitHub and `build --ledgers` takes):
    {"issues": [{"number": 41, "title": "[record-slug] 02 · Title",
                 "comments": [{"id": 1, "url": "https://...", "created_at": "2026-12-01T00:00:00Z", "body": "..."}]}]}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "studio/data/waiting.json"
ASKS = ROOT / "docs/asks.md"
DECISIONS_MD = ROOT / "docs/decisions.md"
SETTLED_MAP = ROOT / "docs/asks/settled.json"
REPO = "4444J99/journal-handwritten-web"
REPO_URL = "https://github.com/" + REPO
SCHEMA = "waiting/1"

# A state that waits on the author. Negated forms ("nothing waits on the author") are dropped later.
MARKER = re.compile(
    r"needs?\s+(?:the\s+)?author(?:'s|’s)?(?:\s+own)?(?:\s+hand)?"
    r"|waiting\s+(?:for|on)\s+the\s+author"
    r"|waits\s+on\s+the\s+author"
    r"|export\s+needs\s+the\s+author"
    r"|(?:is\s+)?(?:the\s+)?author(?:'s|’s)\s+(?:own\s+)?(?:call|hand)\b"
    r"|still\s+his\s+call",
    re.I,
)
NOTHING = re.compile(r"^\W*(?:nothing|none|no\s+(?:new|further|other)\b)(?!\s+for\s+(?:a|any)\s+tool)", re.I)
LIST_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(.*)$")
HEADING_ONLY = re.compile(
    r"^\s*(?:#+\s*)?\*\*\s*(?:needs?\s+the\s+author(?:'s|’s)?(?:\s+own)?(?:\s+hand)?|waiting\s+(?:for|on)\s+the\s+author)\s*:?\s*\*\*\s*:?\s*(.*)$",
    re.I,
)
MD_HEADING = re.compile(r"^\s*#{1,6}\s+(.*)$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}")

# Studio places a waiting item can open (studio/index.html). Decision cards by key and title.
DECISION_CARDS = [
    ("nothing-shines-final", re.compile(r"nothing-shines-final")),
    ("release-numbering", re.compile(r"release[- ]numbering|numbering option", re.I)),
    ("release-cadence", re.compile(r"release[- ]cadence", re.I)),
    ("participation", re.compile(r"participation\W+(?:counts?|sits?)\b|toward the 100.*participation|participation.*toward the 100", re.I)),
    ("same-song-diary61a-diary62", re.compile(r"same-song-diary61a-diary62|diary61a.*diary62", re.I)),
    ("one-piece-diary56a-diary57", re.compile(r"one-piece-diary56a-diary57|diary56a.*diary57", re.I)),
]
RELEASE_SUBS = [
    ("copyright", re.compile(r"\bcopyright\b|\bGRUW\b|\bbatch\b|make_deposit", re.I)),
    ("calendar", re.compile(r"\bcalendar\b|first-post date", re.I)),
    ("sort", re.compile(r"\bsort(?:ing)?\b|Release\s*(?:→|->)\s*Sort", re.I)),
    ("tracker", re.compile(r"\btracker\b|Mark posted", re.I)),
    ("exposure", re.compile(r"\bexposure\b", re.I)),
    ("subs", re.compile(r"\bsubmissions?\b", re.I)),
]
RELEASE = re.compile(
    r"Release\s+(?:tab|section|calendar)|(?:Studio\s*)?(?:→|->)\s*Release\b|Release\s*(?:→|->)|\bGRUW\b|Mark posted"
    r"|first-post date|make_deposit|\bsort(?:ing)?\s+(?:the\s+)?pieces|\bpieces\s+(?:into|as)\s+Series",
    re.I,
)
VERIFY = re.compile(r"\bVerify tab\b|confirming each line|confirm each line|transcription check|review transcripts|verif(?:y|ies) transcripts", re.I)
DECISIONS = re.compile(r"Decisions\s+(?:tab|card)|(?:Studio|→|->)\s*(?:→|->)?\s*Decisions\b|\bDecisions tab\b", re.I)
# Decision sections of the Studio's Decisions tab, by what a ledger calls them.
DECISION_SECTIONS = [
    ("sec-echo", re.compile(r"echo(?:es)?\s+other\s+sources|echo\s+lines|lines\s+that\s+may\s+echo", re.I)),
    ("sec-visibility", re.compile(r"`vis-|flagged\s+pages?\b|personal\s+pages", re.I)),
    # #410: the form (and mode) the author records for each page.
    ("sec-form", re.compile(r"\b(?:form|mode)\s+of\s+(?:each|every)\s+page|\bform\s+and\s+mode\b|`form-<page>`", re.I)),
]
D_CODE = re.compile(r"\bD\d{2}\b")
SHEET = re.compile(r"`((?:docs|production|recording|claude|release|audio_build)/[^`\s]+\.(?:md|pdf|html|json|txt))`")
COMMAND = re.compile(r"`((?:python3|node|npx)\s[^`]+)`")


# ----------------------------------------------------------------------------- text helpers
def clean(text: str) -> str:
    """Ledger markdown to plain text for the Studio: bold, links and <br> go; backticks stay (rendered as code)."""
    t = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    t = re.sub(r"\[([^\]]+)\]\((?:[^)]+)\)", r"\1", t)
    t = t.replace("**", "").replace("__", "")
    t = re.sub(r"(?<![\w`])\*([^*\n]+)\*(?![\w`])", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t.strip(" -–—:;|").strip()


def norm(text: str) -> str:
    return re.sub(r"[^0-9a-z]+", " ", clean(text).lower()).strip()


def split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    cells, cur, tick = [], [], False
    for ch in s:
        if ch == "`":
            tick = not tick
        if ch == "|" and not tick:
            cells.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    cells.append("".join(cur))
    return [c.strip() for c in cells]


NEGATED = ()  # after_marker: a marker is present but negated ("nothing ... needs the author"); falsy, but not None


def after_marker(text: str) -> tuple[str, str] | None:
    """(before, needed) around the first waiting marker in text; None if there is none; NEGATED if it says nothing waits."""
    m = MARKER.search(text)
    if not m:
        return None
    before, rest = text[: m.start()], text[m.end():]
    needed = clean(re.sub(r"^[\s*.:;,)\]]*", "", rest))
    if len(needed) < 25 and re.match(r"^(?:and|or|plus)\b", needed, re.I):
        needed = clean(text)  # "needs the author and an audience": the whole sentence says it
    # The negation counts only when it governs the marker: "Nothing in this record needs the author"
    # (same clause), not "No further code changes are needed; waiting for the author: choose the date"
    # nor "No further code changes are needed, but the release is waiting for the author: ...".
    clause = re.split(r"[.;!?]\s+|[:—–]\s*|,?\s+\b(?:but|yet|however|though|although|while|whereas)\b", before, flags=re.I)[-1]
    if NOTHING.match(clean(clause)) or NOTHING.match(needed):
        return NEGATED
    # "Waiting for the author." alone: the need is in what follows, or the marker sentence itself.
    return before, needed


# ----------------------------------------------------------------------------- parsing
def blocks(body: str):
    """Yield ("row", cells) for table body rows, ("item", text, under_heading) for list items, ("para", text)."""
    lines = body.replace("\r\n", "\n").split("\n")
    i, under = 0, None  # under: trailing text of a "**Needs the author's own hand**" heading, or None
    header_next = False
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            # A blank line ends a waiting heading's list unless the list continues after it.
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            nxt = LIST_ITEM.match(lines[j]) if j < len(lines) else None
            if not (nxt and not nxt.group(1)):
                under = None
            i = j
            continue
        hm = HEADING_ONLY.match(ln)
        if hm:
            under = ""
            tail = hm.group(1).strip()
            if tail:
                yield ("item", tail, True)
            i += 1
            continue
        if MD_HEADING.match(ln) or re.match(r"^\s*\*\*[^*]+\*\*\s*:?\s*$", ln):
            under = None
            yield ("heading", clean(MD_HEADING.match(ln).group(1) if MD_HEADING.match(ln) else ln))
            i += 1
            continue
        if ln.lstrip().startswith("|"):
            if i + 1 < len(lines) and TABLE_SEP.match(lines[i + 1]):
                yield ("header", split_row(ln))
                i += 2
                continue
            yield ("row", split_row(ln))
            i += 1
            continue
        lm = LIST_ITEM.match(ln)
        if lm and not lm.group(1):
            text = [lm.group(2)]
            i += 1
            while i < len(lines) and lines[i].strip() and (lines[i].startswith((" ", "\t"))) :
                sub = LIST_ITEM.match(lines[i])
                text.append(sub.group(2) if sub else lines[i].strip())
                i += 1
            yield ("item", " ".join(text) if under is None else "\n".join(text), under is not None)
            continue
        if lm:  # an indented item outside any parent: treat as a paragraph line
            yield ("para", lm.group(2))
            i += 1
            continue
        yield ("para", ln)
        under = None
        i += 1


def items_from_text(body: str, heading_waits=None) -> list[dict]:
    """Waiting items in one ledger comment (or asks.md): [{"ask": ..., "needed": ...}] in document order.

    heading_waits, when given, is a regex: list items and table rows under a markdown heading it matches
    count as waiting even without a marker in the row (used for docs/asks.md sections).
    """
    out: list[dict] = []
    header: list[str] = []
    in_wait_section = False
    for b in blocks(body):
        kind = b[0]
        if kind == "heading":
            in_wait_section = bool(heading_waits and heading_waits.search(b[1]))
            continue
        if kind == "header":
            header = [clean(c).lower() for c in b[1]]
            continue
        if kind == "row":
            cells = b[1]
            ask_col = next((k for k, hd in enumerate(header) if re.search(r"\bask|asked|\bitem\b", hd)), 0) if header else 0
            issue_col = next((k for k, hd in enumerate(header) if re.search(r"\bissue\b|^#$|\brecord\b", hd)), None) if header else None
            if ask_col == issue_col or ask_col >= len(cells):
                ask_col = 0
            ref = {}
            if issue_col is not None and issue_col < len(cells):
                m = re.search(r"#(\d+)", cells[issue_col])
                if m:
                    ref = {"issue": int(m.group(1))}
            hit, negated = None, False
            for ci, cell in enumerate(cells):
                if (ci == ask_col or ci == issue_col) and len(cells) > 1:
                    continue
                r = after_marker(cell)
                if r:
                    hit = (ci, r)
                    break
                negated = negated or r is NEGATED
            ask = clean(cells[ask_col])
            if hit is None and in_wait_section and not negated and len(cells) > 1:
                need_col = next((k for k, hd in enumerate(header) if k not in (ask_col, issue_col) and re.search(r"need|wait|state|what", hd)), len(cells) - 1)
                out.append({"ask": ask, "needed": clean(cells[min(need_col, len(cells) - 1)]), **ref})
                continue
            if hit is None:
                continue
            ci, (before, needed) = hit
            if not needed:
                needed = clean(before) or ask
            out.append({"ask": ask, "needed": needed, **ref})
            continue
        if kind == "item":
            text, under = b[1], b[2]
            if under:
                first, *rest = text.split("\n")
                need = clean(" ".join([first] + rest))
                if not need or NOTHING.match(need) or re.search(r"\bnothing is left\b", need, re.I):
                    continue
                out.append({"ask": "", "needed": need})
                continue
            r = after_marker(text)
            if not r:
                if r is None and in_wait_section:  # a negated marker ("nothing needs the author") never waits
                    out.append({"ask": "", "needed": clean(text)})
                continue
            before, needed = r
            ask = clean(re.sub(r"^\s*(?:\(\s*(?:author|claude suggestion)\s*\)\s*)", "", before, flags=re.I))
            ask = re.sub(r"\s*(?:is|are)?\s*$", "", ask).strip()
            if not needed:
                needed = ask
            out.append({"ask": ask, "needed": needed})
            continue
        if kind == "para":
            r = after_marker(b[1])
            if r and len(b[1]) < 600 and not re.search(r"^\s*(?:this record|the exchange|the author's request)", b[1], re.I):
                before, needed = r
                if needed:
                    out.append({"ask": clean(before), "needed": needed})
    # one item per (ask, needed)
    seen, uniq = set(), []
    for it in out:
        k = (norm(it["ask"]), norm(it["needed"]))
        if k in seen or not k[1]:
            continue
        seen.add(k)
        uniq.append(it)
    return uniq


def is_ledger(body: str) -> bool:
    first = next((l for l in body.split("\n") if l.strip()), "")
    return bool(re.match(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?ledger\b", first, re.I))


def is_addendum(body: str) -> bool:
    first = next((l for l in body.split("\n") if l.strip()), "")
    return bool(re.search(r"\baddendum\b", first, re.I))


def current_ledgers(comments: list[dict]) -> list[dict]:
    """The newest full ledger on an issue, plus any addenda posted after it, oldest first."""
    led = sorted((c for c in comments if is_ledger(c.get("body", ""))), key=lambda c: (c.get("created_at", ""), c.get("id", 0)))
    full = [c for c in led if not is_addendum(c["body"])]
    if not full:
        return led
    last = full[-1]
    return [last] + [c for c in led if is_addendum(c["body"]) and (c["created_at"], c.get("id", 0)) > (last["created_at"], last.get("id", 0))]


# ----------------------------------------------------------------------------- where the author does it
def where(text: str, issue: int | None, option_sheets: tuple = ()) -> list[dict]:
    """Places to act, most direct first. Always ends with the issue (or asks.md) as the fallback.

    option_sheets: decision sheets the same ledger names; an item that cites a D-code (D01...) without
    naming its sheet gets those.
    """
    out: list[dict] = []
    card = next((k for k, rx in DECISION_CARDS if rx.search(text)), None)
    if not card:
        card = next((k for k, rx in DECISION_SECTIONS if rx.search(text)), None)
    if VERIFY.search(text):
        out.append({"kind": "studio", "view": "verify"})
    if card or DECISIONS.search(text):
        d = {"kind": "studio", "view": "decisions"}
        if card:
            d["card"] = card
        out.append(d)
    if RELEASE.search(text):
        sub = next((k for k, rx in RELEASE_SUBS if rx.search(text)), None)
        d = {"kind": "studio", "view": "release"}
        if sub:
            d["sub"] = sub
        out.append(d)
    for m in SHEET.finditer(text):
        path = m.group(1).rstrip(".,;")
        if (ROOT / path).exists() and not any(o.get("path") == path for o in out):
            out.append({"kind": "sheet", "path": path, "url": f"{REPO_URL}/blob/main/{path}"})
    if D_CODE.search(text) and not any(o["kind"] == "sheet" and o["path"] in option_sheets for o in out):
        for path in option_sheets:
            out.append({"kind": "sheet", "path": path, "url": f"{REPO_URL}/blob/main/{path}"})
    for m in COMMAND.finditer(text):
        cmd = m.group(1).strip()
        if not any(o.get("command") == cmd for o in out):
            out.append({"kind": "command", "command": cmd})
    if issue is not None:
        out.append({"kind": "issue", "issue": issue, "url": f"{REPO_URL}/issues/{issue}"})
    # one of each studio view
    seen, uniq = set(), []
    for o in out:
        k = json.dumps(o, sort_keys=True) if o["kind"] != "studio" else "studio:" + o["view"]
        if k in seen:
            continue
        seen.add(k)
        uniq.append(o)
    return uniq


def option_sheets(body: str) -> tuple:
    """Decision sheets (docs/**/*decisions.md other than the project-wide docs/decisions.md) a ledger names."""
    out = []
    for m in SHEET.finditer(body):
        path = m.group(1).rstrip(".,;")
        if re.search(r"decisions\.md$", path) and path != "docs/decisions.md" and (ROOT / path).exists() and path not in out:
            out.append(path)
    return tuple(out)


def item_id(issue, ask, needed) -> str:
    h = hashlib.sha1(f"{issue}\n{norm(ask)}\n{norm(needed)}".encode()).hexdigest()[:10]
    return f"w{issue if issue is not None else 'x'}-{h}"


def split_title(title: str) -> tuple[str, str]:
    m = re.match(r"^\[([^\]]+)\]\s*(.*)$", title or "")
    return (m.group(1), m.group(2)) if m else ("", title or "")


# ----------------------------------------------------------------------------- build
def build(snapshot: dict, asks_text: str | None = None, asks_path: str = "docs/asks.md",
          decisions_text: str | None = None, decisions_path: str = "docs/decisions.md",
          settled: list[dict] | None = None) -> dict:
    data = build_base(snapshot, asks_text, asks_path)
    if settled:
        data = with_settled(data, settled)
    return with_left_open(data, decisions_text, decisions_path) if decisions_text else data


def build_base(snapshot: dict, asks_text: str | None = None, asks_path: str = "docs/asks.md") -> dict:
    """The list from the ledgers and asks.md alone."""
    items: list[dict] = []
    keys: set = set()
    issues = sorted(snapshot.get("issues", []), key=lambda x: x["number"])
    used = []
    for iss in issues:
        record, title = split_title(iss.get("title", ""))
        ledgers = current_ledgers(iss.get("comments", []))
        if not ledgers:
            continue
        used.append(iss["number"])
        for c in ledgers:
            for it in items_from_text(c["body"]):
                k = (iss["number"], norm(it["ask"]), norm(it["needed"]))
                if k in keys:
                    continue
                keys.add(k)
                items.append({
                    "id": item_id(iss["number"], it["ask"], it["needed"]),
                    "issue": iss["number"],
                    "record": record,
                    "title": title,
                    "ask": it["ask"],
                    "needed": it["needed"],
                    "where": where(it["ask"] + " " + it["needed"], iss["number"], option_sheets(c["body"])),
                    "source": {"kind": "ledger", "url": c.get("url", ""), "date": (c.get("created_at") or "")[:10]},
                })
    if asks_text:
        heading = re.compile(r"wait|author'?s own hand|needs the author|open for the author", re.I)
        for it in items_from_text(asks_text, heading_waits=heading):
            m = re.search(r"#(\d+)", it["ask"] + " " + it["needed"])
            n = it.get("issue", int(m.group(1)) if m else None)
            if n is not None and any(x["issue"] == n and (norm(x["needed"]) == norm(it["needed"]) or (it["ask"] and norm(x["ask"]) == norm(it["ask"]))) for x in items):
                continue
            k = (n, norm(it["ask"]), norm(it["needed"]))
            if k in keys:
                continue
            keys.add(k)
            src_issue = next((i for i in issues if i["number"] == n), None)
            record, title = split_title(src_issue["title"]) if src_issue else ("", "")
            w = where(it["ask"] + " " + it["needed"], n)
            if n is None:
                w.append({"kind": "sheet", "path": asks_path, "url": f"{REPO_URL}/blob/main/{asks_path}"})
            items.append({
                "id": item_id(n, it["ask"], it["needed"]),
                "issue": n,
                "record": record,
                "title": title,
                "ask": it["ask"],
                "needed": it["needed"],
                "where": w,
                "source": {"kind": "asks", "url": f"{REPO_URL}/blob/main/{asks_path}", "date": ""},
            })
    return {
        "schema": SCHEMA,
        "sources": {"ledgers": used, "asks": asks_path if asks_text else None},
        "items": items,
    }


# ----------------------------------------------------------------------------- docs/decisions.md, "Left open"
# Option sheets that answer an open item, by the item's topic (the words before its first colon).
OPTION_SHEETS = [
    (re.compile(r"^(?:Reel|Audio)\b", re.I), "tools/media_options.py"),
    (re.compile(r"^Card\b", re.I), "tools/palette_options.py"),
    (re.compile(r"^Sharpness\b", re.I), "tools/sharpness_options.py"),
    # An item without a topic is matched on its text (Left open 23, #451).
    (re.compile(r"\bphoto witness becomes a second slide\b", re.I), "tools/witness_slide_options.py"),
]
TOPIC = re.compile(r"^([^:]{1,40}):\s+(.*)$", re.S)
SETTLED = re.compile(r"^settled\b", re.I)
STILL_OPEN = re.compile(r"\bStill open:\s*", re.I)
CITES = re.compile(
    r"Left\s+open[\"”’']?\s*,?\s*(?:item\s*)?#?(\d+)\b"
    r"|(?:\bopen\s+item|decisions\.md`?\s*,?\s*(?:open\s+)?item)\s*#?(\d+)\b",
    re.I,
)
ISSUE_REF = re.compile(r"(?<![\w/])#(\d+)\b")


def left_open_items(text: str) -> list[dict]:
    """The open items of docs/decisions.md as [{n, text, issues, settled}], in their order.

    text is the item's open part (its topic plus the remainder after "Still open:" for a partly
    settled item); settled is True when nothing of it is open. issues are those the whole item cites.
    """
    out, cur, inside = [], None, False
    for ln in text.replace("\r\n", "\n").split("\n"):
        if re.match(r"^##\s", ln):
            inside = bool(re.match(r"^##\s+Left open\s*$", ln, re.I))
            cur = None
            continue
        if not inside:
            continue
        m = re.match(r"^(\d+)\.\s+(.*)$", ln)
        if m:
            cur = {"n": int(m.group(1)), "raw": m.group(2).strip()}
            out.append(cur)
        elif cur is not None and ln.strip() and ln.startswith((" ", "\t")):
            cur["raw"] += " " + ln.strip()
        elif not ln.strip():
            cur = None
    items = []
    for it in out:
        raw = re.sub(r"\s+", " ", it["raw"]).strip()
        issues = []
        for m in ISSUE_REF.finditer(raw):
            if int(m.group(1)) not in issues:
                issues.append(int(m.group(1)))
        tm = TOPIC.match(raw)
        topic, body = (tm.group(1).strip(), tm.group(2).strip()) if tm else ("", raw)
        settled = bool(tm and SETTLED.match(body))
        open_text = raw
        if settled:
            sm = STILL_OPEN.search(body)
            if sm:
                open_text = f"{topic}: {body[sm.end():].strip()}"
                settled = False
        items.append({"n": it["n"], "topic": topic, "text": open_text, "issues": issues, "settled": settled})
    return items


def cited_open_items(text: str) -> list[int]:
    out = []
    for m in CITES.finditer(text):
        n = int(m.group(1) or m.group(2))
        if n not in out:
            out.append(n)
    return out


def open_item_where(it: dict, decisions_path: str) -> list[dict]:
    out = []
    for rx, path in OPTION_SHEETS:
        if rx.search(it["topic"] or it["text"]) and (ROOT / path).exists():
            out.append({"kind": "sheet", "path": path, "url": f"{REPO_URL}/blob/main/{path}"})
    for w in where(it["text"], None):
        if not (w["kind"] == "sheet" and any(o.get("path") == w["path"] for o in out)):
            out.append(w)
    for n in it["issues"]:
        out.append({"kind": "issue", "issue": n, "url": f"{REPO_URL}/issues/{n}"})
    if not it["issues"]:
        out.append({"kind": "sheet", "path": decisions_path, "url": f"{REPO_URL}/blob/main/{decisions_path}"})
    return out


# Decided asks with a tool (#454): a decision recorded in docs/decisions.md (not "Left open") that
# leaves something for the author's own hand, and the command that checks what he writes. The entry
# is listed while docs/decisions.md holds the decision's words; `needed` is the decision's sentence
# as written there. Its places: the command, the sheet, the issue the decision cites.
DECIDED_ASKS = [
    {"ask": "Profile Name, Bio and Links",
     "decision": "Profile name, bio and links he writes himself",
     "command": "python3 tools/profile_check.py",
     "sheet": "docs/profile.md"},
]


def decided_asks(decisions_text: str, decisions_path: str = "docs/decisions.md") -> list[dict]:
    """The DECIDED_ASKS whose decision docs/decisions.md records, as waiting entries (source "decided")."""
    out = []
    lines = decisions_text.replace("\r\n", "\n").split("\n")
    for d in DECIDED_ASKS:
        line = next((ln for ln in lines if d["decision"] in ln), None)
        if line is None:
            continue
        date = re.match(r"^\s*[-*]\s+(\d{4}-\d{2}-\d{2})\b", line)
        at = line.index(d["decision"])
        sentence = re.match(r"[^.]*\.?", line[at:]).group(0).strip()
        issues = []
        for m in ISSUE_REF.finditer(sentence):
            if int(m.group(1)) not in issues:
                issues.append(int(m.group(1)))
        w = [{"kind": "command", "command": d["command"]}]
        if (ROOT / d["sheet"]).exists():
            w.append({"kind": "sheet", "path": d["sheet"], "url": f"{REPO_URL}/blob/main/{d['sheet']}"})
        w += [{"kind": "issue", "issue": n, "url": f"{REPO_URL}/issues/{n}"} for n in issues]
        if not issues:
            w.append({"kind": "sheet", "path": decisions_path, "url": f"{REPO_URL}/blob/main/{decisions_path}"})
        out.append({
            "id": "k-" + hashlib.sha1(norm(d["ask"] + " " + sentence).encode()).hexdigest()[:10],
            "issue": issues[0] if issues else None,
            "record": "",
            "title": "",
            "ask": d["ask"],
            "needed": sentence,
            "where": w,
            "source": {"kind": "decided", "url": f"{REPO_URL}/blob/main/{decisions_path}",
                       "date": date.group(1) if date else ""},
        })
    return out


def strip_left_open(data: dict) -> dict:
    """The list without what docs/decisions.md added (see the matching rule in the module docstring)."""
    items = []
    for it in data.get("items", []):
        if (it.get("source") or {}).get("kind") in ("decisions", "decided"):
            continue
        it = {k: v for k, v in it.items() if k != "left_open"}
        it["where"] = [w for w in it["where"] if w.get("from") != "left_open"]
        items.append(it)
    sources = {k: v for k, v in data.get("sources", {}).items() if k != "decisions"}
    return {**data, "sources": sources, "items": items}


def with_left_open(data: dict, decisions_text: str, decisions_path: str = "docs/decisions.md") -> dict:
    """data (ledgers and asks.md only) with every open item of docs/decisions.md present once."""
    items = [dict(it, where=list(it["where"])) for it in data["items"]]
    titles = {}
    for it in items:
        if it.get("issue") is not None and it["issue"] not in titles:
            titles[it["issue"]] = (it.get("record", ""), it.get("title", ""))
    extra = []
    for lo in left_open_items(decisions_text):
        if lo["settled"]:
            continue
        rec = {"n": lo["n"], "text": lo["text"], "issues": lo["issues"]}
        places = open_item_where(lo, decisions_path)
        host = next((it for it in items if lo["n"] in cited_open_items(it["ask"] + " " + it["needed"])), None)
        if host is not None:
            host.setdefault("left_open", []).append(rec)
            have = {json.dumps({k: v for k, v in w.items() if k != "from"}, sort_keys=True) for w in host["where"]}
            have_views = {w["view"] for w in host["where"] if w["kind"] == "studio"}
            for w in places:
                if json.dumps(w, sort_keys=True) in have or (w["kind"] == "studio" and w["view"] in have_views):
                    continue
                w = {**w, "from": "left_open"}
                if w["kind"] == "issue":
                    host["where"].append(w)
                else:  # before the record links, so the last control stays the record itself
                    at = next((i for i, o in enumerate(host["where"]) if o["kind"] == "issue"), len(host["where"]))
                    host["where"].insert(at, w)
            continue
        issue = lo["issues"][0] if lo["issues"] else None
        record, title = titles.get(issue, ("", ""))
        extra.append({
            "id": "d%d-%s" % (lo["n"], hashlib.sha1(norm(lo["text"]).encode()).hexdigest()[:10]),
            "issue": issue,
            "record": record,
            "title": title,
            "ask": f"Left open {lo['n']}",
            "needed": lo["text"],
            "where": places,
            "left_open": [rec],
            "source": {"kind": "decisions", "url": f"{REPO_URL}/blob/main/{decisions_path}", "date": ""},
        })
    for k in decided_asks(decisions_text, decisions_path):
        if k["issue"] is not None:
            k["record"], k["title"] = titles.get(k["issue"], ("", ""))
        extra.append(k)
    return {**data, "sources": {**data.get("sources", {}), "decisions": decisions_path}, "items": items + extra}


def strip_settled(data: dict) -> dict:
    """The list as the ledgers and asks.md gave it, before the settled map (#450) took wording out."""
    items = []
    for it in data.get("items", []):
        it = dict(it)
        if "needed_ledger" in it:
            it["needed"] = it.pop("needed_ledger")
        it.pop("settled", None)
        items.append(it)
    for kept in sorted(data.get("settled_items") or [], key=lambda k: k["at"]):
        items.insert(kept["at"], dict(kept["item"]))
    out = {k: v for k, v in data.items() if k != "settled_items"}
    out["sources"] = {k: v for k, v in data.get("sources", {}).items() if k != "settled"}
    return {**out, "items": items}


def cut_ask(needed: str, ask: str) -> str | None:
    """needed without ask and its list syntax; None when needed does not hold it."""
    if not ask:
        return None
    at = needed.find(ask)
    if at < 0:
        return None
    start, end = at, at + len(ask)
    m = re.search(r"(?:(?<=\s)|^)\d+\s+$", needed[:start])
    if m:
        start = m.start()
    after = re.match(r"\s*;\s*", needed[end:])
    if after:
        end += after.end()
    else:
        before = re.search(r";\s*$", needed[:start])
        if before:
            start = before.start()
    return (needed[:start] + needed[end:]).strip()


def with_settled(data: dict, entries: list[dict], map_path: str = "docs/asks/settled.json") -> dict:
    """data with every applying map entry's wording taken out of the item that carries it."""
    items = [dict(it) for it in data["items"]]
    kept, keep_ids = [], set()
    for e in entries:
        ask = clean(e["ask"])
        if not ask:
            continue
        for k, it in enumerate(items):
            if it.get("issue") != e["issue"] or id(it) in keep_ids:
                continue
            rest = cut_ask(it["needed"], ask)
            if rest is None:
                continue
            it.setdefault("needed_ledger", it["needed"])
            it.setdefault("settled", []).append({"ask": e["ask"], "left_open": e["left_open"]})
            if norm(rest):
                it["needed"] = rest
            else:
                keep_ids.add(id(it))
    out_items = []
    for k, it in enumerate(items):
        if id(it) in keep_ids:
            orig = {key: v for key, v in it.items() if key not in ("needed_ledger", "settled")}
            orig["needed"] = it["needed_ledger"]
            kept.append({"at": k, "item": orig, "settled": it["settled"]})
        else:
            out_items.append(it)
    out = {**data, "items": out_items}
    if entries:
        out["sources"] = {**data.get("sources", {}), "settled": map_path}
    if kept:
        out["settled_items"] = kept
    return out


def settled_problems(data: dict, entries: list[dict], decisions_text: str | None) -> list[str]:
    import settled_asks
    probs = settled_asks.item_problems(entries, decisions_text)
    for e in entries:
        ask = clean(e["ask"])
        if not ask or not any(it.get("issue") == e["issue"] and ask in it["needed"] for it in data["items"]):
            probs.append(f"issue #{e['issue']} ask {e['ask']!r}: no waiting item of #{e['issue']} holds this wording")
    return probs


def dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


# ----------------------------------------------------------------------------- GitHub
def gh_json(path: str):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"gh api {path.split('?')[0]} failed: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else r.returncode}")
    return json.loads(r.stdout)


def gh_pages(path: str) -> list:
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        chunk = gh_json(f"{path}{sep}per_page=100&page={page}")
        out.extend(chunk)
        if len(chunk) < 100:
            return out
        page += 1


def fetch() -> dict:
    issues = [i for i in gh_pages(f"repos/{REPO}/issues?labels=worked&state=all") if "pull_request" not in i]
    snap = []
    for iss in sorted(issues, key=lambda i: i["number"]):
        cs = gh_pages(f"repos/{REPO}/issues/{iss['number']}/comments")
        led = [{"id": c["id"], "url": c["html_url"], "created_at": c["created_at"], "body": c["body"] or ""} for c in cs if is_ledger(c.get("body") or "")]
        snap.append({"number": iss["number"], "title": iss["title"], "comments": led})
    return {"issues": snap}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("refresh", help="read the ledgers from GitHub with gh and write the Studio file")
    r.add_argument("--save-raw", type=Path, help="also write the ledger snapshot here (keep it out of the repository)")
    b = sub.add_parser("build", help="build from a saved ledger snapshot")
    b.add_argument("--ledgers", type=Path, help="ledger snapshot; without it, the committed file's ledger and asks.md "
                   "entries are kept and only docs/decisions.md is baked in again")
    b.add_argument("--check", action="store_true", help="compare with the committed file instead of writing")
    for p in (r, b):
        p.add_argument("--settled", type=Path, default=SETTLED_MAP, help="asks a later decision settled (#450)")
        p.add_argument("--asks", type=Path, default=ASKS)
        p.add_argument("--decisions", type=Path, default=DECISIONS_MD)
        p.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)

    def rel(path: Path, default: str) -> str:
        try:
            return str(path.resolve().relative_to(ROOT))
        except ValueError:
            return default

    import settled_asks
    decisions_text = a.decisions.read_text() if a.decisions.exists() else None
    decisions_rel = rel(a.decisions, "docs/decisions.md")
    try:
        entries = settled_asks.load(a.settled)
    except settled_asks.MapError as e:
        print(e, file=sys.stderr)
        return 1
    if a.cmd == "build" and a.ledgers is None:
        if not a.out.exists():
            print(f"{a.out.name}: missing; build it with --ledgers or refresh", file=sys.stderr)
            return 1
        base = strip_settled(strip_left_open(json.loads(a.out.read_text())))
        what = "the committed ledger entries, docs/asks/settled.json and docs/decisions.md give"
    else:
        if a.cmd == "refresh":
            snap = fetch()
            if a.save_raw:
                a.save_raw.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n")
        else:
            snap = json.loads(a.ledgers.read_text())
        asks_text = a.asks.read_text() if a.asks.exists() else None
        base = build_base(snap, asks_text, rel(a.asks, "docs/asks.md"))
        what = "the ledgers, docs/asks/settled.json and docs/decisions.md give"
    entries = settled_asks.applying(entries, {it["issue"] for it in base["items"] if it.get("issue") is not None})
    problems = settled_problems(base, entries, decisions_text)
    if problems:
        for p in problems:
            print(f"{a.out.name}: settled map: {p}", file=sys.stderr)
        return 1
    data = with_settled(base, entries, rel(a.settled, "docs/asks/settled.json"))
    data = with_left_open(data, decisions_text, decisions_rel) if decisions_text else data
    text = dumps(data)
    if getattr(a, "check", False):
        cur = a.out.read_text() if a.out.exists() else ""
        if cur != text:
            print(f"{a.out.name}: differs from what {what}; run build without --check", file=sys.stderr)
            return 1
        print(f"{a.out.name}: up to date")
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text)
    data = json.loads(text)
    print(f"{a.out.relative_to(ROOT) if a.out.is_relative_to(ROOT) else a.out.name}: {len(data['items'])} waiting item(s) from {len(data['sources']['ledgers'])} ledger issue(s)"
          + (", with docs/decisions.md Left open" if data["sources"].get("decisions") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
