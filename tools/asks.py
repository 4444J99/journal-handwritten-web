#!/usr/bin/env python3
"""Every ask in the chat-record ledgers, on one page: docs/asks.md (issue #389).

Workers left one ledger comment on each chat-record issue labelled `worked`: what the author asked
for in that record and where it stands. This tool rolls those ledgers up.

    python3 tools/asks.py                  # refresh: fetch the ledgers with `gh api`, then build
    python3 tools/asks.py fetch            # only fetch: write the snapshot docs/asks/ledgers.json
    python3 tools/asks.py build            # only build: docs/asks.md from the committed snapshot
    python3 tools/asks.py check            # exit 1 when docs/asks.md is not what build would write

    --repo OWNER/NAME   the repository to read (default: 4444J99/journal-handwritten-web)
    --snapshot PATH     the ledger snapshot (default: docs/asks/ledgers.json)
    --out PATH          the page to write (default: docs/asks.md)

What it does
- A ledger is a comment whose first line names a ledger. Its asks are the rows of a table whose
  first column is an ask, item, suggestion or decision, and the top-level list items under the
  ledger's ask headings. Items under a "needs the author" heading are waiting by definition.
  Sections about the run itself (gate, built-in-this-run notes) are not asks and are skipped.
- A later comment on the same issue that names the ledger but holds no items (an addendum) is added
  to the state of every item of that issue that names the same pull request.
- Each item's state is read from its own words: done (with the proving file, commit or pull request
  it names), built today (with its pull request), partly built, not built, superseded, and whether
  it waits on the author, with the exact thing he is asked for.
- The same ask in several records is listed once. Asks are compared by their content words; two
  asks are the same when most of their words are shared. Within one ask the newest record wins
  (later record date, then later ledger), as docs/decisions.md and #207 rule: a newer decision
  replaces an older one.
- Asks are grouped by area from their own words; the page opens with "Waiting on the author":
  at most twenty lines, most-repeated first.
- No poem text: any ask or state that carries a line of the corpus (source/canonical.json, four
  words or more, compared like tools/public_guard.py) is shown without the quotation, and fetch
  scrubs the same lines out of the snapshot before it is written.
- An ask a later decision settled is shown as superseded (issue #450): docs/asks/settled.json maps
  it, by its issue and its exact wording, to the docs/decisions.md "Left open" item that settles it
  (tools/settled_asks.py). An entry for an issue in the snapshot that names no ask of that issue,
  or an item not marked settled, makes build and check fail (exit 1) and names the entry.
- The page is a pure function of the snapshot, the map and docs/decisions.md: the same inputs give
  the same bytes.

Exit codes: 0 done; 1 check found a stale page, or the settled map does not hold; 2 gh failed or the snapshot is unreadable; 64 usage.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
REPO = "4444J99/journal-handwritten-web"
SNAPSHOT = ROOT / "docs" / "asks" / "ledgers.json"
SETTLED_MAP = ROOT / "docs" / "asks" / "settled.json"
DECISIONS_MD = ROOT / "docs" / "decisions.md"
OUT = ROOT / "docs" / "asks.md"
LABEL = "worked"
WAITING_MAX = 20
ASK_MAX, STATE_MAX, NEED_MAX = 160, 220, 200


class Stop(Exception):
    pass


# ---------------------------------------------------------------- fetch (gh at run time)

def gh_json(path, runner=subprocess.run):
    p = runner(["gh", "api", path], capture_output=True, text=True)
    if p.returncode != 0:
        raise Stop(f"gh api {path}: {(p.stderr or p.stdout).strip()}")
    return json.loads(p.stdout)


def gh_pages(path, runner=subprocess.run):
    """Every item of a paged list endpoint (per_page=100&page=N; --paginate can stop early)."""
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        batch = gh_json(f"{path}{sep}per_page=100&page={page}", runner)
        out.extend(batch)
        if len(batch) < 100:
            return out
        page += 1


RECORD_RE = re.compile(r"^\[(\d{4}-\d{2}-\d{2})-([^\]]+)\]")


def is_ledger(body):
    first = next((ln for ln in (body or "").splitlines() if ln.strip()), "")
    return "ledger" in first.casefold()


def scrub(body, corpus):
    """The body with every line of the corpus taken out, so the committed snapshot never carries poem text."""
    if corpus is None:
        return body
    out = []
    for ln in body.split("\n"):
        if corpus.carries(ln):
            ln = re.sub(r"[\"“][^\"”\n]*[\"”]", lambda m: "“…”" if corpus.carries(m.group(0)) else m.group(0), ln)
        if corpus.carries(ln) and ln.lstrip().startswith("|"):
            ln = "|" + "|".join(" (withheld: carries a line of the corpus) " if corpus.carries(c) else c
                                for c in ln.strip().strip("|").split("|")) + "|"
        if corpus.carries(ln):
            ln = "(line withheld: it carries a line of the corpus)"
        out.append(ln)
    return "\n".join(out)


def fetch(repo, runner=subprocess.run, corpus=None):
    """-> snapshot dict: every ledger comment on every issue labelled `worked`, poem text scrubbed."""
    issues = [i for i in gh_pages(f"repos/{repo}/issues?labels={LABEL}&state=all", runner)
              if "pull_request" not in i]
    records = []
    for i in sorted(issues, key=lambda i: i["number"]):
        comments = gh_pages(f"repos/{repo}/issues/{i['number']}/comments", runner)
        ledgers = [{"id": c["id"], "created_at": c["created_at"], "body": scrub(c["body"].replace("\r\n", "\n"), corpus)}
                   for c in comments if is_ledger(c.get("body"))]
        if not ledgers:
            continue
        m = RECORD_RE.match(i["title"])
        records.append({
            "issue": i["number"],
            "record": f"{m.group(1)}-{m.group(2)}" if m else "",
            "record_date": m.group(1) if m else i["created_at"][:10],
            "title": i["title"],
            "ledgers": sorted(ledgers, key=lambda c: (c["created_at"], c["id"])),
        })
    return {"repo": repo, "label": LABEL, "records": records}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- parse one ledger

WAIT_RE = re.compile(
    r"needs? (?:the )?author(?:'s| \(|\b)|needs? his\b|author'?s own hand|waiting on (?:the author|him|his)"
    r"|waits? (?:on|for) (?:the author|him|his)|still (?:the author's|his)\b|\bauthor:"
    r"|needs a person|only the author|is the author's|are the author's|go-ahead is the author's"
    r"|his (?:call|decision|choice|go-ahead|answer|job)\b|left open|left to (?:him|the author)"
    r"|what remains is his"
    # "... is his." closing a clause ("Any domain purchase is his."): that part is left to the author
    r"|\b(?:is|are) his(?=\s*(?:[.;,)]|$))"
    # "his hand" as a label of its own ("His hand.", "...on his machine: his hand") says the author must act;
    # inside a sentence ("Done. He wrote the dedication in his hand.") it describes finished work
    r"|(?:^|(?<=[:;.—–(])\s*)his hand\b(?=\s*(?:[.;,)]|$))",
    re.I)
SUPERSEDED_RE = re.compile(r"superseded|overtaken|replaced by|blocked by a newer decision|no longer applies", re.I)
BUILT_RE = re.compile(r"built in this run|built today|this run built|added in this run|built here in this run"
                      r"|filled in this run|built,? with one gap filled in this run", re.I)
PARTLY_RE = re.compile(r"partly built|partly done|\bpartial\b|built as far as|scaffold (?:here )?(?:is )?done|tooling done"
                       r"|delineation done|round 1 is built|scans done|done for scans|done \(code\)"
                       r"|done for (?:the|its) \w+", re.I)  # "Done for the name." (handles and domain still open)
NOT_BUILT_RE = re.compile(r"\bnot built\b|\bnot yet built\b|\bmissing\b|\bnot started\b|nothing (?:was )?built", re.I)
DONE_RE = re.compile(r"\b(?:done|held|recorded|delivered|answered|built|merged|in place|nothing to build"
                     r"|no build needed|covered|exists|enforced|decided since|answered in the chat)\b", re.I)
STATE_LEAD_RE = re.compile(
    r"^[\W_]*(?:done|held|recorded|built|partly|not built|not yet|needs?|waiting|superseded|delivered|answered"
    r"|nothing|no build|scaffold|still|tooling|round 1|delineation|scans done|covered|open|missing|merged"
    r"|overtaken|in place|left open|replaced|decided since|ready|not adopted|blocked|waits?)\b",
    re.I)
HEAD_WAIT_RE = re.compile(r"needs (?:the )?author|author'?s own hand|waiting on|still (?:the author's|his)"
                          r"|left (?:to|for) (?:him|the author)|what remains is his|for the author", re.I)
HEAD_ASK_RE = re.compile(r"\bask|decision|plan item|suggestion|by the author|author's|what the author", re.I)
SUGGESTION_RE = re.compile(r"suggest|claude|plan item|offered|assistant", re.I)
TABLE_HEAD_RE = re.compile(r"\bask|item|suggestion|decision", re.I)
SUGGESTION_LEAD_RE = re.compile(r"^\(?(?:claude(?: suggestion)?|suggestion|plan)\b", re.I)
NOT_AN_ASK_RE = re.compile(r"^(?:no (?:other )?(?:author )?(?:decisions?|asks?)\b|nothing (?:else|was)\b)", re.I)
NOTHING_LEFT_RE = re.compile(r"\bnothing (?:else )?(?:is |was )?(?:left|remains?|outstanding)\b|\bnothing (?:more )?to do\b", re.I)
LIST_RE = re.compile(r"^(?:\d+[.)]|[-*])\s+(.*)$")
BOLD_HEAD_RE = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$")
SEP_RE = re.compile(r"^\|?\s*:?-{2,}")


def cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def strip_md(s):
    s = re.sub(r"\*\*|__", "", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)\*(?!\w)", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_ask(s):
    s = strip_md(s)
    s = re.sub(r"^\((?:author|claude suggestion|claude|suggestion)\)\s*", "", s, flags=re.I)
    s = re.sub(r"\s*\((?:author|author's ask)\)\s*$", "", s, flags=re.I)
    s = re.sub(r"^(?:author|claude suggestion|suggestion|plan)\s*[:,]\s*", "", s, flags=re.I)
    s = re.sub(r"^\((?:claude[^)]*|plan|offered)\)\s*", "", s, flags=re.I)
    s = re.sub(r"\s+:", ":", s)
    return s.strip(" :—–-;,.").strip()


def split_ask_state(text):
    """'ask: **state** more' -> (ask, state). The state starts at the first bold state word."""
    for m in re.finditer(r"\*\*(.+?)\*\*", text):
        if STATE_LEAD_RE.match(m.group(1)) and clean_ask(text[:m.start()]):
            return clean_ask(text[:m.start()]), strip_md(text[m.start():])
    m = re.match(r"^(.*?[\"”*)])\s*(?::|—|–| - )\s+(.+)$", text)
    if m and STATE_LEAD_RE.match(strip_md(m.group(2))):
        return clean_ask(m.group(1)), strip_md(m.group(2))
    m = re.match(r"^(.+?)(?::|\s—|\s–)\s+(.+)$", text)
    if m and STATE_LEAD_RE.match(strip_md(m.group(2))):
        return clean_ask(m.group(1)), strip_md(m.group(2))
    return clean_ask(text), ""


def heading(line):
    """-> (text, inline rest) when the line is a heading, else None."""
    s = line.strip()
    m = re.match(r"^#{1,6}\s+(.*)$", s)
    if m:
        return strip_md(m.group(1)), ""
    m = BOLD_HEAD_RE.match(s)
    if m and (not m.group(2) or m.group(2)[0] in "(:"):
        rest = m.group(2)
        if rest.startswith("("):
            close = rest.find("):")
            head = m.group(1) + " " + (rest[:close + 1] if close >= 0 else rest)
            return strip_md(head), (rest[close + 2:].strip() if close >= 0 else "")
        return strip_md(m.group(1)), rest.lstrip(":").strip()
    if s.endswith(":") and not s.startswith("|") and not LIST_RE.match(s) and len(s) < 120:
        return strip_md(s), ""
    return None


RUN_NOTE_RE = re.compile(r"^(?:gate|tests?|checks?|verified|verification|result|run record|chat record|session record"
                         r"|built in this run|what this run|this run|no (?:new )?pull request|nothing (?:else|was left))\b", re.I)


def section_kind(text):
    if RUN_NOTE_RE.match(text):
        return "other"
    if HEAD_WAIT_RE.search(text):
        return "waiting"
    if HEAD_ASK_RE.search(text):
        return "suggestion" if SUGGESTION_RE.search(text) and not re.search(r"\bby the author|author's ask", text, re.I) else "ask"
    return "other"


def parse_ledger(body):
    """-> [{ask, state, origin}] for one ledger comment, in the order they appear."""
    lines = (body or "").replace("\r\n", "\n").split("\n")
    # drop the generated footer
    for i, ln in enumerate(lines):
        if ln.strip() == "---" and any("Generated by" in x for x in lines[i + 1:i + 3]):
            lines = lines[:i]
            break
    items, kind, i = [], "ask", 0
    current = None

    def flush():
        nonlocal current
        if current is not None:
            items.append(current)
            current = None

    while i < len(lines):
        ln = lines[i]
        s = ln.strip()
        if s.startswith("|") and i + 1 < len(lines) and SEP_RE.match(lines[i + 1].strip()):
            flush()
            head = cells(s)
            j = i + 2
            if TABLE_HEAD_RE.search(head[0]):
                who = next((k for k, c in enumerate(head) if c.casefold().startswith("who")), None)
                table_origin = "suggestion" if SUGGESTION_RE.search(head[0]) and not re.search(r"author", head[0], re.I) else None
                while j < len(lines) and lines[j].strip().startswith("|"):
                    row = cells(lines[j])
                    j += 1
                    if len(row) < 2 or not clean_ask(row[0]):
                        continue
                    origin = table_origin or ("suggestion" if kind == "suggestion" else "author")
                    if who is not None and who < len(row):
                        origin = "suggestion" if SUGGESTION_RE.search(row[who]) else "author"
                    ask = row[0]
                    if HEAD_WAIT_RE.search(strip_md(ask)) and len(strip_md(ask)) < 40:  # a "needs the author" row
                        items.append({"ask": clean_ask(first_sentence(strip_md(row[-1]))),
                                      "state": "Needs the author: " + strip_md(row[-1]), "origin": "author",
                                      "waiting_section": True})
                        continue
                    if re.search(r"\((?:offered|claude[^)]*|suggestion)\)", ask, re.I) or SUGGESTION_LEAD_RE.match(strip_md(ask)):
                        origin = "suggestion"
                    items.append({"ask": clean_ask(re.sub(r"\((?:offered|claude[^)]*|suggestion)\)", "", ask, flags=re.I)),
                                  "state": strip_md(row[-1]), "origin": origin,
                                  "waiting_section": kind == "waiting"})
            while j < len(lines) and lines[j].strip().startswith("|"):
                j += 1
            i = j
            continue
        m = LIST_RE.match(ln)  # top-level only: no indentation
        if m and kind != "other":
            flush()
            text = m.group(1)
            origin = "suggestion" if kind == "suggestion" else "author"
            if SUGGESTION_LEAD_RE.match(strip_md(text)):
                origin = "suggestion"
            if kind == "waiting" and NOTHING_LEFT_RE.search(strip_md(text)):
                # a note in the list that its own item is settled ("... settled later; nothing is left here")
                current = {"ask": clean_ask(text), "state": "Done: " + strip_md(text), "origin": origin,
                           "waiting_section": False}
            elif kind == "waiting":
                current = {"ask": clean_ask(text), "state": "Needs the author: " + strip_md(text),
                           "origin": origin, "waiting_section": True}
            else:
                ask, state = split_ask_state(text)
                current = {"ask": ask, "state": state, "origin": origin, "waiting_section": False}
            i += 1
            continue
        if current is not None and (ln.startswith((" ", "\t")) and s):
            current["state"] = (current["state"] + " " + strip_md(re.sub(r"^[-*]\s+", "", s))).strip()
            i += 1
            continue
        if not s:
            i += 1
            continue
        flush()
        h = heading(ln)
        if not h and RUN_NOTE_RE.match(strip_md(s)):
            h = (strip_md(s), "")
        if h:
            text, rest = h
            kind = section_kind(text)
            if kind == "waiting" and rest:
                for part in re.split(r";\s+", rest):
                    part = re.sub(r"^\d+[.)]?\s+", "", part).strip(" .")
                    if part:
                        items.append({"ask": clean_ask(part), "state": "Needs the author: " + strip_md(part),
                                      "origin": "author", "waiting_section": True})
            if kind != "waiting" and re.match(r"ledger\b", strip_md(text), re.I):
                kind = "ask"  # the items under a ledger heading are its asks; its inline entries are kept above
        i += 1
    flush()
    return [it for it in items if it["ask"] and not NOT_AN_ASK_RE.match(it["ask"])]


# ---------------------------------------------------------------- state of one item

PR_RE = re.compile(r"(?:PR|pull request)\s*#(\d+)|#(\d+)", re.I)
SHA_RE = re.compile(r"`([0-9a-f]{7,40})`|\b(?:merge|merged as|commit|at|as)\s+`?([0-9a-f]{7,40})\b")
FILE_RE = re.compile(r"`([^`\s]+(?:/[^`\s]*|\.(?:py|mjs|js|md|json|html|css|txt|woff2)))`")


def first_sentence(s):
    m = re.match(r"^(.+?[.!?])(?:\s|$)", s)
    return (m.group(1) if m else s).strip()


WAITING_ON_RE = re.compile(r"\bWaiting(?: on (?:him|the author|his [\w-]+))?:\s*", re.I)


def need_text(state):
    """The exact thing the author is asked for, from the words after the waiting phrase."""
    m = WAIT_RE.search(state)
    if not m:
        return ""
    after = state[m.end():]
    if re.match(r"^\W{0,2}[,)]", after):  # the phrase sits in an aside "(left open, item 14)": take its sentence
        start = state.rfind(". ", 0, m.start()) + 2 if state.rfind(". ", 0, m.start()) >= 0 else 0
        end = state.find(". ", m.end())
        return state[start:end if end >= 0 else len(state)].strip(" .:;,")
    if re.match(r"^\W*(?:\b(?:own hand|hand)\b)?[\s)]*(?:[.;]|$)", after):
        # the phrase closes its clause ("the go-ahead is the author's."): the clause is the need
        cuts = [k + 2 for k in (state.rfind(". ", 0, m.start()), state.rfind("; ", 0, m.start())) if k >= 0]
        start = max(cuts, default=0)
        hand = re.match(r"\W*(?:own hand|hand)\b", after)  # "needs the author's hand": the clause keeps "hand"
        clause = state[start:m.end() + (hand.end() if hand else 0)].strip(" *")
        if len(re.findall(r"\w+", clause)) >= 5 and not re.match(r"^\W*needs?\b", clause, re.I):
            return clause.strip(" .:;,")
    after = re.sub(r"^[^\w\"“`(]*(?:\b(?:own hand|hand)\b)?[\s.:,;—–)-]*", "", after)
    m2 = WAITING_ON_RE.search(after)
    if m2:  # "Waiting: ..." / "Waiting on him: ..." names the exact thing
        after = after[m2.end():]
    need = first_sentence(after) if after else ""
    if len(re.findall(r"\w+", need)) < 8:
        nxt = after[len(need):].strip()
        need = (need + " " + first_sentence(nxt)).strip() if nxt else need
    if len(re.findall(r"\w+", need)) < 3:
        before = state[:m.start()]
        need = first_sentence(before) if before.strip() else state
    return need.strip(" .:;,")


def evidence(state):
    """-> sorted-by-appearance list of proving refs: pull requests, commits, files (at most 3)."""
    found = []
    for m in re.finditer(r"(?:PR|pull request)\s*#(\d+)|(?:\(|\b)#(\d+)(?=[,)\s.;]|$)|`([0-9a-f]{7,40})`"
                         r"|\b(?:merge|merged as|commit|at|as)\s+([0-9a-f]{7,40})\b|" + FILE_RE.pattern, state):
        pr = m.group(1) or m.group(2)
        ref = f"#{pr}" if pr else (m.group(3) or m.group(4) or m.group(5))
        if ref and ref not in found:
            found.append(ref)
    return found


def classify(state):
    """-> (status, waiting) from the item's own state words."""
    s = strip_md(state)
    lead = s[:60]
    waiting = bool(WAIT_RE.search(s))
    if SUPERSEDED_RE.search(lead):
        return "superseded", waiting
    if BUILT_RE.search(s):
        return "built today", waiting
    if PARTLY_RE.search(lead):
        return "partly built", waiting
    if NOT_BUILT_RE.search(lead):
        return "not built", waiting
    if re.search(r"\bnot adopted\b", lead, re.I):  # a suggestion the author did not take up stays open
        return "open", waiting
    if re.match(r"^[\W_]*(?:needs?|waiting|still|left open|open)\b", lead, re.I):
        return "waiting", True
    if DONE_RE.search(lead):
        return "done", waiting
    if SUPERSEDED_RE.search(s):
        return "superseded", waiting
    if DONE_RE.search(s):
        return "done", waiting
    if waiting:
        return "waiting", True
    return "open", False


def built_pr(state):
    m = BUILT_RE.search(state)
    tail = state[m.start():] if m else state
    p = PR_RE.search(tail) or PR_RE.search(state)
    return f"#{p.group(1) or p.group(2)}" if p else ""


# ---------------------------------------------------------------- collect, de-duplicate

STOP = set("""a an and are as at be been but by for from has have he him his i in into is it its me my no not of on
or so that the their them then there these this those to was we were what when where which who will with you your
all any each every one ones should would could can do does did also just only same than very more most our out own
up via per new it's i'm let get make made like need needs""".split())


def tokens(text):
    words = re.findall(r"[a-z0-9]+", strip_md(text).casefold().replace("’", "'"))
    out = set()
    for w in words:
        if w in STOP or len(w) < 3:
            continue
        for suf in ("ings", "ing", "ies", "es", "s", "ed"):
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)] + ("y" if suf == "ies" else "")
                break
        out.add(w)
    return frozenset(out)


def same_ask(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    inter = len(a & b)
    small, large = min(len(a), len(b)), max(len(a), len(b))
    if small >= 3 and inter / small >= 0.8 and inter / large >= 0.6:
        return True
    return inter / len(a | b) >= 0.6 and inter >= 2


def collect(snapshot):
    """-> [item] with record, date, ledger date, status, waiting, need, evidence; ordered by source."""
    out = []
    for rec in sorted(snapshot.get("records") or [], key=lambda r: r["issue"]):
        parsed = []
        for led in rec.get("ledgers") or []:
            its = parse_ledger(led["body"])
            if its:
                for n, it in enumerate(its):
                    it.update(issue=rec["issue"], record=rec.get("record", ""), date=rec["record_date"],
                              ledger_at=led["created_at"], ledger_id=led["id"], n=n)
                    parsed.append(it)
            else:  # addendum: attach to the items that name the same pull request
                note = strip_md(led["body"].split("\n---")[0])
                prs = {f"#{a or b}" for a, b in PR_RE.findall(note)}
                said = first_sentence(re.sub(r"^.*?ledger[^:]*:\s*", "", note, flags=re.I))
                for it in parsed:
                    if prs & set(evidence(it["state"])):
                        it["state"] += f" Update {led['created_at'][:10]}: {said}"
        out.extend(parsed)
    for it in out:
        it["tokens"] = tokens(it["ask"])
        if not it["state"]:  # the ledger wrote ask and state as one sentence: read the state from it
            it["state"] = it["ask"]
        it["status"], it["waiting"] = classify(it["state"])
        if it["status"] == "superseded":
            it["waiting"] = False
        if it.get("waiting_section"):
            it["waiting"] = True
            if it["status"] in ("done", "open"):
                it["status"] = "waiting"
        it["need"] = ((strip_md(it["state"])[len("Needs the author: "):] if it.get("waiting_section")
                       else need_text(strip_md(it["state"]))) if it["waiting"] else "").strip(" .")
        it["evidence"] = evidence(it["state"])
        it["pr"] = built_pr(it["state"]) if it["status"] == "built today" else ""
    return out


def settled_problems(items, entries, issues=None):
    """Map entries (tools/settled_asks.py) that name no ask of their issue.
    When `issues` is given, only entries for those issues are checked; when None, every entry is checked."""
    have = {(it["issue"], strip_md(it["ask"]).strip()) for it in items}
    scope = set(issues) if issues is not None else None
    return [f"issue #{e['issue']} ask {e['ask']!r}: no ledger ask of #{e['issue']} reads exactly so"
            for e in entries if (scope is None or e["issue"] in scope) and (e["issue"], strip_md(e["ask"]).strip()) not in have]


def apply_settled(items, entries, decisions_text):
    """Mark every ask the map names as superseded by the Left open item that settled it (#450)."""
    import settled_asks
    for e in entries:
        for it in items:
            if it["issue"] == e["issue"] and strip_md(it["ask"]).strip() == strip_md(e["ask"]).strip():
                it["state"] = f"Superseded: settled in {settled_asks.cite(e, decisions_text)}."
                it["status"], it["waiting"], it["need"] = "superseded", False, ""
                it["evidence"], it["pr"] = evidence(it["state"]), ""
    return items


def newest_key(it):
    return (it["date"], it["ledger_at"], it["issue"], -it["n"])


def group(items):
    """Union of same asks; -> [group] each {items, rep}. rep is the newest record's item."""
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    members = {k: [k] for k in range(len(items))}  # root -> its items
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            if same_ask(items[a]["tokens"], items[b]["tokens"]):
                ra, rb = find(a), find(b)
                # join two groups only when every ask of one is the same ask as every ask of the other:
                # "A handwriting font" and "Extend the handwriting font to new scripts" both match
                # "Handwriting font scripts" but never each other, so they stay apart.
                if ra != rb and all(same_ask(items[x]["tokens"], items[y]["tokens"])
                                    for x in members[ra] for y in members[rb]):
                    lo, hi = min(ra, rb), max(ra, rb)
                    parent[hi] = lo
                    members[lo] += members.pop(hi)
    buckets = {}
    for k, it in enumerate(items):
        buckets.setdefault(find(k), []).append(it)
    groups = []
    for members in buckets.values():
        rep = max(members, key=newest_key)
        issues = sorted({m["issue"] for m in members})
        groups.append({
            "items": members, "rep": rep, "issues": issues,
            "records": sorted({m["record"] for m in members if m["record"]}),
            "first": min(m["date"] for m in members), "last": max(m["date"] for m in members),
            "origin": "author" if any(m["origin"] == "author" for m in members) else "suggestion",
        })
    groups.sort(key=lambda g: (g["first"], g["issues"][0], g["rep"]["ask"].casefold()))
    return groups


# ---------------------------------------------------------------- areas

AREAS = [
    ("Release and posting", r"instagram|post(?:s|ed|ing)?\b|release|cadence|schedul|caption|tag|muse|facsimile|queue|launch|set of three|batch|reel|reserve|flagged|cover slide|slide|numbering|audience|analytics|metrics|success|signup|email"),
    ("Card and metadata", r"\bcard\b|metadata|alt text|prosody|meter|weather|planet|location|device|field|siglum|scan date"),
    ("Dates, witnesses and sources", r"witness|chronolog|photos? (?:album|library)|notes? (?:folder|app)|harvest|date|transcri|canonical|source|variorum|coordinat|version"),
    ("Audio and voice", r"audio|voice|sound|midi|bpm|phoneme|pronunc|listening|record(?:ing)? (?:the|a) |pilot|loop|lfo|pulse|twitch|live writing"),
    ("Reader and site", r"reader|site|canvas|menu|iphone|phone|mobile|zoom|tap|animation|layout|navigation|web app|playground|url|toolbar"),
    ("Studio", r"studio|review|verify|dashboard|database|export|backup|access"),
    ("Images, scans and font", r"image|scan|upscal|sharp|font|glyph|handwriting|avatar|picture|crop|dpi|pixel"),
    ("Puzzles, cut-up and participation", r"puzzle|cipher|cut-?up|crossword|game|participat|collab|widget|kit|reader(?:s)? assign"),
    ("Translation, scripts and research", r"translat|script|language|lineage|precedent|research|committee|dossier|critic|discourse|press|journal publication"),
    ("Identity, accounts and repositories", r"identity|handle|account|name|domain|repo|etceter4|music project|private|public|copyright|gruw|money|cloudflare"),
]
AREA_RES = [(name, re.compile(r"\b(?:" + rx + ")", re.I)) for name, rx in AREAS]
OTHER = "Other"
SUPERSEDED_AREA = "Superseded by a newer decision"


def area_of(g):
    text = g["rep"]["ask"]
    for name, rx in AREA_RES:
        if rx.search(text):
            return name
    text = " ".join(m["ask"] for m in g["items"]) + " " + g["rep"]["state"]
    for name, rx in AREA_RES:
        if rx.search(text):
            return name
    return OTHER


# ---------------------------------------------------------------- poem-text guard

class Corpus:
    """Every transcribed line of four words or more, compared as tools/public_guard.py compares."""

    def __init__(self, lines=()):
        import public_guard as pg  # noqa: E402  (tools/ is on sys.path when run as a script)
        self.norm, self.index = pg.norm_words, {}
        for t in lines:
            w = self.norm(t)
            if len(w) >= pg.MIN_WORDS and len(" ".join(w)) >= pg.MIN_CHARS:
                self.index.setdefault(w[:2], set()).add(w)

    @classmethod
    def from_root(cls, root):
        path = Path(root) / "source" / "canonical.json"
        if not path.exists():
            return cls()
        canon = json.loads(path.read_text(encoding="utf-8"))
        texts = []
        for ln in canon.get("lines") or []:
            texts += [ln.get("originalText"), ln.get("readerOriginalText")]
        for rv in ((canon.get("reviews") or {}).get("current") or {}).values():
            if isinstance(rv, dict):
                texts.append(rv.get("text"))
        return cls(t for t in texts if isinstance(t, str))

    def carries(self, text):
        w = self.norm(text)
        for i in range(len(w) - 1):
            for words in self.index.get(w[i:i + 2], ()):
                if w[i:i + len(words)] == words:
                    return True
        return False


def safe(text, corpus):
    """The text, with every quotation dropped when it carries a corpus line."""
    if corpus is None or not corpus.carries(text):
        return text
    text = re.sub(r"[\"“][^\"”]*[\"”]", "“…”", text)
    return text if not corpus.carries(text) else "(text withheld: it carries a line of the corpus)"


# ---------------------------------------------------------------- render

def shorten(s, n):
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(" ,;:—–-")
    if cut.count("`") % 2:
        cut = cut[:cut.rfind("`")].rstrip()
    return cut + " …"


def cell(s):
    return s.replace("|", "\\|").replace("\n", " ")


def state_line(g, corpus):
    r = g["rep"]
    st = r["status"]
    if st == "built today":
        head = f"Built today ({r['pr']})" if r["pr"] else "Built today"
    else:
        head = {"done": "Done", "partly built": "Partly built", "not built": "Not built", "superseded": "Superseded",
                "waiting": "Waiting on the author", "open": "Open"}[st]
    ev = [e for e in r["evidence"] if e != r["pr"]][:3]
    if st in ("done", "partly built", "built today") and ev:
        head += ": " + ", ".join(f"`{e}`" if not e.startswith("#") else e for e in ev)
    elif st != "waiting":
        said = first_sentence(re.sub(r"^[\W_]*(?:superseded|done|recorded|held|not built|partly built|open)\b[\W_]*", "",
                                     strip_md(r["state"]), flags=re.I))
        if len(re.findall(r"\w+", said)) >= 3:
            head += ": " + shorten(safe(said, corpus), 120).rstrip(".")
    head = head.rstrip(".")
    if r["waiting"] and st != "waiting":
        head += ". Waiting on the author"
    if r["waiting"] and r["need"]:
        head += ": " + shorten(safe(r["need"], corpus), NEED_MAX)
    return head


def refs(g):
    return ", ".join(f"#{n}" for n in g["issues"])


def build(snapshot, corpus=None, settled=None, decisions_text=None):
    items = collect(snapshot)
    if settled:
        apply_settled(items, settled, decisions_text)
    groups = group(items)
    for g in groups:
        g["area"] = SUPERSEDED_AREA if g["rep"]["status"] == "superseded" else area_of(g)
    waiting = [g for g in groups if g["rep"]["waiting"]]
    waiting.sort(key=lambda g: (-len(g["issues"]), -len(g["items"]), g["first"], g["issues"][0], g["rep"]["ask"].casefold()))
    n_records = len(snapshot.get("records") or [])
    n_ledgers = sum(len(r.get("ledgers") or []) for r in snapshot.get("records") or [])
    counts = {}
    for g in groups:
        counts[g["rep"]["status"]] = counts.get(g["rep"]["status"], 0) + 1

    out = ["# Asks across the chat records", "",
           "Generated by `python3 tools/asks.py` from the ledger comments on the issues labelled "
           f"`{snapshot.get('label', LABEL)}` (snapshot `docs/asks/ledgers.json`). Do not edit by hand: rerun the tool.",
           "",
           f"{n_ledgers} ledger comments on {n_records} records hold {len(items)} asks; "
           f"{len(groups)} remain once the same ask in several records is listed once.",
           "",
           "How to read it",
           "- One row is one ask. Where the same ask appears in several records, the newest record's state is shown "
           "(a newer decision replaces an older one: `docs/decisions.md`, #207).",
           "- State: done (with the proving pull request, commit or file), built today (with its pull request), "
           "partly built, not built, or superseded; then, when he is needed, what waits on the author.",
           "- Records: the chat-record issues the ask came from. First and last: the dates of those records.",
           "- \"(suggestion)\" marks an item the ledger counts as Claude's suggestion rather than the author's ask.",
           "- The asks and states are the ledgers' own words, shortened; open the issue for the whole entry.",
           "",
           "Totals by state: " + ", ".join(f"{k} {counts[k]}" for k in sorted(counts)) + ".",
           "",
           "## Waiting on the author", ""]
    if waiting:
        out.append(f"Most-repeated first; {min(len(waiting), WAITING_MAX)} of {len(waiting)} shown here, "
                   "every one is also in its area below.")
        out.append("")
        for g in waiting[:WAITING_MAX]:
            r = g["rep"]
            need = shorten(safe(r["need"] or r["ask"], corpus), NEED_MAX)
            ask = shorten(safe(r["ask"], corpus), 90)
            times = f"{len(g['issues'])} records" if len(g["issues"]) > 1 else "1 record"
            out.append(f"- {need} (ask: {ask}; {times}: {refs(g)})")
    else:
        out.append("Nothing.")
    order = [name for name, _ in AREAS] + [OTHER, SUPERSEDED_AREA]
    for name in order:
        rows = [g for g in groups if g["area"] == name]
        if not rows:
            continue
        out += ["", f"## {name}", "", "| Ask | State | Records | First | Last |", "|---|---|---|---|---|"]
        for g in rows:
            ask = shorten(safe(g["rep"]["ask"], corpus), ASK_MAX)
            if g["origin"] == "suggestion":
                ask += " (suggestion)"
            st = shorten(safe(state_line(g, corpus), corpus), STATE_MAX)
            out.append(f"| {cell(ask)} | {cell(st)} | {refs(g)} | {g['first']} | {g['last']} |")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- CLI

def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read the snapshot {path}: {e}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", nargs="?", default="refresh", choices=["refresh", "fetch", "build", "check"])
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--root", type=Path, default=ROOT, help="checkout whose corpus guards against poem text")
    ap.add_argument("--settled", type=Path, default=SETTLED_MAP, help="asks a later decision settled (#450)")
    ap.add_argument("--decisions", type=Path, default=DECISIONS_MD, help="docs/decisions.md, for the Left open items")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    try:
        if a.command in ("refresh", "fetch"):
            snap = fetch(a.repo, corpus=Corpus.from_root(a.root))
            write_json(a.snapshot, snap)
            print(f"{a.snapshot}: {len(snap['records'])} records")
            if a.command == "fetch":
                return 0
        import settled_asks
        try:
            entries = settled_asks.load(a.settled)
        except settled_asks.MapError as e:
            raise Stop(str(e))
        decisions = a.decisions.read_text(encoding="utf-8") if a.decisions.exists() else None
        snap = load(a.snapshot)
        snap_issues = {r["issue"] for r in snap.get("records") or []}
        entries = settled_asks.applying(entries, snap_issues)
        problems = settled_asks.item_problems(entries, decisions) + settled_problems(collect(snap), entries, snap_issues)
        if problems:
            for p in problems:
                print(f"asks: settled map: {p}", file=sys.stderr)
            return 1
        page = build(snap, Corpus.from_root(a.root), entries, decisions)
        if a.command == "check":
            cur = a.out.read_text(encoding="utf-8") if a.out.exists() else ""
            if cur != page:
                print(f"{a.out}: stale; run python3 tools/asks.py build", file=sys.stderr)
                return 1
            print(f"{a.out}: up to date")
            return 0
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(page, encoding="utf-8")
        print(f"{a.out}: written")
        return 0
    except Stop as e:
        print(f"asks: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
