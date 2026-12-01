#!/usr/bin/env python3
"""What waits on the author: the Studio's Waiting list (issue #396).

The ledger comments on issues labelled `worked` (and docs/asks.md when it exists) record, per
chat record, what is done and what "needs the author's own hand". This tool reads those records
and bakes one read-only file for the private Studio, studio/data/waiting.json: each waiting item,
what exactly is needed (the ledger's own words), and where the author does it (a Studio place,
an options sheet, a command, or the issue itself).

    python3 tools/author_waiting.py refresh                  # read the ledgers with gh, write studio/data/waiting.json
    python3 tools/author_waiting.py refresh --save-raw F     # also keep the ledger snapshot it read (do not commit it)
    python3 tools/author_waiting.py build --ledgers F        # offline: build from a saved snapshot
    python3 tools/author_waiting.py build --ledgers F --check   # exit 1 if waiting.json differs from what F gives

Nothing here marks anything done. An item leaves the list only when a newer ledger (or asks.md)
stops listing it as waiting. Output is deterministic: the same ledgers and asks.md give the same
bytes (no clock, items in issue order, then in the order the record lists them).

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


def after_marker(text: str) -> tuple[str, str] | None:
    """(before, needed) around the first waiting marker in text; None if there is none or it says nothing waits."""
    m = MARKER.search(text)
    if not m:
        return None
    before, rest = text[: m.start()], text[m.end():]
    needed = clean(re.sub(r"^[\s*.:;,)\]]*", "", rest))
    if len(needed) < 25 and re.match(r"^(?:and|or|plus)\b", needed, re.I):
        needed = clean(text)  # "needs the author and an audience": the whole sentence says it
    if NOTHING.match(needed):
        return None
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
            hit = None
            for ci, cell in enumerate(cells):
                if (ci == ask_col or ci == issue_col) and len(cells) > 1:
                    continue
                r = after_marker(cell)
                if r:
                    hit = (ci, r)
                    break
            ask = clean(cells[ask_col])
            if hit is None and in_wait_section and len(cells) > 1:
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
            if r is None:
                if in_wait_section:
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
    return bool(re.search(r"\bledger\b", first, re.I))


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
def build(snapshot: dict, asks_text: str | None = None, asks_path: str = "docs/asks.md") -> dict:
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
    b.add_argument("--ledgers", type=Path, required=True)
    b.add_argument("--check", action="store_true", help="compare with the committed file instead of writing")
    for p in (r, b):
        p.add_argument("--asks", type=Path, default=ASKS)
        p.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    if a.cmd == "refresh":
        snap = fetch()
        if a.save_raw:
            a.save_raw.write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n")
    else:
        snap = json.loads(a.ledgers.read_text())
    asks_text = a.asks.read_text() if a.asks.exists() else None
    try:
        asks_rel = str(a.asks.resolve().relative_to(ROOT))
    except ValueError:
        asks_rel = "docs/asks.md"
    text = dumps(build(snap, asks_text, asks_rel))
    if getattr(a, "check", False):
        cur = a.out.read_text() if a.out.exists() else ""
        if cur != text:
            print(f"{a.out.name}: differs from what the ledgers give; run build without --check", file=sys.stderr)
            return 1
        print(f"{a.out.name}: up to date")
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(text)
    data = json.loads(text)
    print(f"{a.out.relative_to(ROOT) if a.out.is_relative_to(ROOT) else a.out.name}: {len(data['items'])} waiting item(s) from {len(data['sources']['ledgers'])} ledger issue(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
