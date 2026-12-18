#!/usr/bin/env python3
"""Corrections log: the author's fixes to a transcription, recorded once and carried everywhere (JHW #279).

One append-only file per piece, ``source/corrections/<piece>.json``. Each entry records one
correction the author made to one line: the day, the moment it was recorded, the line, what the
reading was, what it is now, and where the correction came from. Shape: ``docs/corrections.md``
and ``schemas/corrections-log.schema.json``.

    python3 tools/corrections.py validate
    python3 tools/corrections.py add --piece P --line L --now-file F --source notebook [--date D] [--ref R]
    python3 tools/corrections.py apply [--db EXPORT] [--posts DIR] [--backup DIR]
    python3 tools/corrections.py report [--db EXPORT] [--posts DIR] [--json FILE]

``add`` appends one entry. ``was`` is the reading shown now (or the last logged reading not yet
applied); ``--was`` only guards it. ``now`` is the author's text, given with ``--now`` or
``--now-file``; nothing in this tool suggests, guesses or fills it in.

``apply`` turns every entry not yet applied into an author review in ``source/canonical.json``
(``corrected`` with the entry's text, or ``confirmed`` when the text returns to the line as
transcribed), appended to the review history with the log file and the entry's digest as its
provenance. It then rebuilds what shows the text: the reader data (``site/data/j.json``,
``studio/data/review.json``), the measurements behind the catalogue card
(``source/prosody/<page>.json``), the typeset editions and the reader's card index
(``site/edition/``, ``site/data/cards.json``), the search index (``site/data/search.json``) and,
given ``--db``, every unposted facsimile package (caption, alt text, card) on a page that holds a
logged line. A posted package is never rebuilt. Running it twice changes nothing the second time.

``report`` lists, per piece with a log, every place whose shown text is out of date with the log:
the canonical source, the reader data, the card measurements, the card index, an edition, the
search index, a package (with ``--posts``), a Studio export (with ``--db``). It names line ids,
pages and files only; it never prints the text of a line. Exit 1 when anything is out of date.

Rules this tool keeps:

- Only the author's own corrections enter the log. Every entry is ``"by": "author"``; the tool
  never proposes, completes or ranks a reading.
- Append-only. Entries are numbered from 1 and each carries the digest of the one before it, so
  an edited, removed or reordered entry fails validation.
- A line is logged under one piece only. ``add`` fills ``was`` with the reading the line shows
  (after any entries still waiting to apply), so a line's entries normally chain: each ``was`` is the
  ``now`` before it.
- A shown reading that changed outside the log (for example by a later Studio review) is never
  overwritten: ``apply`` leaves that line, and ``report`` and ``tools/check.py`` name it, until the
  author logs a new entry. Either a further correction (its ``was`` is the reading shown now), or
  the shown reading itself adopted into the log: ``add --now`` with exactly that reading records an
  entry from the log's last reading to it, which applies without changing any text. Entries still
  waiting from before such a change are superseded: they stay in the log and never apply.
- Deterministic: the same log and source give the same bytes.

Exit codes: 0 done, 1 report found something out of date or validation failed, 64 usage or refused.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import prosody  # noqa: E402
import release_list  # noqa: E402
import source_foundation as sf  # noqa: E402

LOG_DIR = Path("source") / "corrections"
CANON = Path("source") / "canonical.json"
READER = Path("site") / "data" / "j.json"
CARDS = Path("site") / "data" / "cards.json"
SEARCH = Path("site") / "data" / "search.json"
EDITIONS = Path("site") / "edition"
POSTS = Path("release") / "posts"
POSTED = Path("release") / "facsimile" / "posted.json"
PACKAGE_TEXTS = ("caption.txt", "alt.txt", "card.json")     # compared with a fresh build
PACKAGE_RECORDS = ("gate.txt", "limits.txt", "manifest.json")  # must exist: a package without one is incomplete

FORMAT = "versforms-corrections"
FORMAT_VERSION = 1
TOP_KEYS = ("format", "version", "piece", "entries")
ENTRY_KEYS = ("n", "date", "at", "line", "was", "now", "source", "by", "prev")
SOURCE_KEYS = ("kind", "ref")
# notebook: the author re-read the handwritten page; studio: entered in the review Studio;
# message: the author's written message (chat, e-mail, issue); recording: the author reading aloud.
SOURCES = ("notebook", "studio", "message", "recording")
PIECE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
DATE = re.compile(r"\d{4}-\d\d-\d\d\Z")
INSTANT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")
CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f\x7f\u2028\u2029]")
UNSAFE_REF = re.compile(r"(://|@|\\|^/|^~|/Volumes/|/Users/|/home/)", re.I)
MAX_TEXT = 2000
MAX_REF = 200


class Refused(Exception):
    pass


# ------------------------------------------------------------------ the log file

def log_path(root: Path, piece: str) -> Path:
    return Path(root) / LOG_DIR / f"{piece}.json"


def rel_log(piece: str) -> str:
    return (LOG_DIR / f"{piece}.json").as_posix()


def entry_digest(entry: dict) -> str:
    return sf.digest(entry)


def dump(log: dict) -> bytes:
    """Stable bytes: the header keys in order, then one entry per line, keys in ENTRY_KEYS order."""
    head = ", ".join(f"{json.dumps(k)}: {json.dumps(log[k], ensure_ascii=False)}" for k in TOP_KEYS[:-1])
    rows = [json.dumps({k: e[k] for k in ENTRY_KEYS}, ensure_ascii=False) for e in log["entries"]]
    body = "[]" if not rows else "[\n" + ",\n".join("  " + r for r in rows) + "\n ]"
    return ("{" + head + ",\n \"entries\": " + body + "\n}\n").encode("utf-8")


def new_log(piece: str) -> dict:
    return {"format": FORMAT, "version": FORMAT_VERSION, "piece": piece, "entries": []}


def load_logs(root: Path) -> dict[str, dict]:
    """{piece: log} for every source/corrections/<piece>.json, in piece order. Other files are ignored."""
    folder = Path(root) / LOG_DIR
    if not folder.is_dir():
        return {}
    out = {}
    for p in sorted(folder.glob("*.json")):
        try:
            out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            out[p.stem] = {"_unreadable": str(e)}
    return out


# ------------------------------------------------------------------ the source

class Source:
    """The canonical source, indexed: lines, the pieces each line belongs to, line correctability."""

    def __init__(self, canon: dict):
        self.canon = canon
        self.lines = {l["id"]: l for l in canon["lines"]}
        self.blocks = {b["id"]: b for b in canon["blocks"]}
        self.pieces: dict[str, list[str]] = {}
        versions = {v["id"]: v for v in canon["versions"]}
        for pc in canon["pieces"]:
            ids = []
            for vid in pc["versionIds"]:
                for m in versions[vid]["members"]:
                    for bid in m["blockIds"]:
                        for lid in self.blocks[bid]["lineIds"]:
                            if lid not in ids:
                                ids.append(lid)
            self.pieces[pc["id"]] = ids

    @property
    def reviews(self) -> dict:
        return self.canon["reviews"]["current"]

    def why_not_correctable(self, lid: str) -> str | None:
        line = self.lines.get(lid)
        if line is None:
            return "no such line in source/canonical.json"
        if line.get("originalText") is None:
            return "the line has no transcription yet"
        if line["originalText"] != line.get("readerOriginalText"):
            return "the line holds a protected quotation marker"
        if self.blocks[line["blockId"]]["type"] == "quotation":
            return "the line is in a quotation block"
        return None

    def shown(self, lid: str, reviews: dict | None = None) -> str:
        """The reading every surface shows: the author's correction where a review holds one, else the line."""
        return prosody.line_text(self.reviews if reviews is None else reviews, self.lines[lid])[0]

    def applied(self) -> dict[str, set[str]]:
        """{log path: entry digests} already carried into the review history."""
        out: dict[str, set[str]] = {}
        for ev in self.canon["reviews"]["history"]:
            out.setdefault(ev["provenance"]["path"], set()).add(ev["provenance"]["sha256"])
        return out


def load_source(root: Path) -> Source:
    return Source(json.loads((Path(root) / CANON).read_text(encoding="utf-8")))


# ------------------------------------------------------------------ validation

def _text_problem(value) -> str | None:
    if not isinstance(value, str):
        return "must be text"
    if not value.strip():
        return "must not be empty"
    if len(value) > MAX_TEXT:
        return f"longer than {MAX_TEXT} characters"
    if CONTROL.search(value):
        return "must be one line without control characters"
    return None


def _date_ok(value) -> bool:
    if not isinstance(value, str) or not DATE.match(value):
        return False
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _instant_ok(value) -> bool:
    if not isinstance(value, str) or not INSTANT.match(value):
        return False
    try:
        dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def validate_log(log, piece: str, src: Source) -> list[str]:
    """Problems of one piece's log (empty when it is valid)."""
    where = rel_log(piece)
    if not isinstance(log, dict) or "_unreadable" in (log or {}):
        return [f"{where}: not readable JSON"]
    if list(log) != list(TOP_KEYS):
        return [f"{where}: keys must be exactly {', '.join(TOP_KEYS)}"]
    out = []
    if log["format"] != FORMAT or log["version"] != FORMAT_VERSION:
        out.append(f"{where}: format must be {FORMAT} version {FORMAT_VERSION}")
    if log["piece"] != piece or not PIECE.match(piece):
        out.append(f"{where}: piece must be the file's name")
    if piece not in src.pieces:
        out.append(f"{where}: no piece {piece} in source/canonical.json")
    if not isinstance(log["entries"], list):
        return out + [f"{where}: entries must be a list"]
    if out:
        return out
    own = set(src.pieces[piece])
    prev, last_at = None, None
    for i, e in enumerate(log["entries"]):
        at = f"{where} entry {i + 1}"
        if not isinstance(e, dict) or list(e) != list(ENTRY_KEYS):
            out.append(f"{at}: keys must be exactly {', '.join(ENTRY_KEYS)} in that order")
            prev = None
            continue
        if e["n"] != i + 1 or isinstance(e["n"], bool):
            out.append(f"{at}: n must be {i + 1} (entries are numbered from 1, none removed)")
        want_prev = None if i == 0 else (entry_digest(prev) if prev is not None else "?")
        if e["prev"] != want_prev:
            out.append(f"{at}: prev must be the digest of the entry before it (the log is append-only)")
        if not _date_ok(e["date"]):
            out.append(f"{at}: date must be YYYY-MM-DD")
        if not _instant_ok(e["at"]):
            out.append(f"{at}: at must be a UTC instant YYYY-MM-DDTHH:MM:SSZ")
        elif last_at is not None and e["at"] < last_at:
            out.append(f"{at}: at is earlier than the entry before it")
        else:
            last_at = e["at"]
        lid = e["line"]
        why = src.why_not_correctable(lid) if isinstance(lid, str) else "must be a line id"
        if why:
            known = isinstance(lid, str) and lid in src.lines
            out.append(f"{at}: line" + (f" {lid}" if known else "") + f": {why}")
        elif lid not in own:
            out.append(f"{at}: line {lid} is not in any version of {piece}")
        for k in ("was", "now"):
            bad = _text_problem(e[k])
            if bad:
                out.append(f"{at}: {k} {bad}")
        if e["was"] == e["now"]:
            out.append(f"{at}: now must differ from was")
        s = e["source"]
        if not isinstance(s, dict) or list(s) != list(SOURCE_KEYS):
            out.append(f"{at}: source must be {{\"kind\", \"ref\"}}")
        else:
            if s["kind"] not in SOURCES:
                out.append(f"{at}: source.kind must be one of {', '.join(SOURCES)}")
            ref = s["ref"]
            if ref is not None and (not isinstance(ref, str) or not ref.strip() or len(ref) > MAX_REF
                                    or CONTROL.search(ref) or UNSAFE_REF.search(ref)):
                out.append(f"{at}: source.ref must be null or a short reference "
                           "(no URL, e-mail address or local path)")
        if e["by"] != "author":
            out.append(f"{at}: by must be \"author\": only the author's own corrections enter the log")
        prev = e
    return out


def validate_all(root: Path, src: Source | None = None, logs: dict | None = None) -> list[str]:
    src = src or load_source(root)
    logs = load_logs(root) if logs is None else logs
    out = []
    owner: dict[str, str] = {}
    for piece, log in logs.items():
        problems = validate_log(log, piece, src)
        out += problems
        if problems:
            continue
        for e in log["entries"]:
            first = owner.setdefault(e["line"], piece)
            if first != piece:
                out.append(f"{rel_log(piece)} entry {e['n']}: line {e['line']} is already logged under {first}; "
                           "a line is logged under one piece only")
        raw = log_path(root, piece).read_bytes()
        if raw != dump(log):
            out.append(f"{rel_log(piece)}: not in the log's own layout (write entries with tools/corrections.py add)")
    # An entry once applied is in the review history with its log and digest; it must still be in that log.
    held = {rel_log(p): {entry_digest(e) for e in log["entries"]} for p, log in logs.items()
            if isinstance(log, dict) and isinstance(log.get("entries"), list)
            and all(isinstance(e, dict) for e in log["entries"])}
    prefix = LOG_DIR.as_posix() + "/"
    for ev in src.canon["reviews"]["history"]:
        path, sha = ev["provenance"]["path"], ev["provenance"]["sha256"]
        if not path.startswith(prefix):
            continue
        if path not in held:
            out.append(f"{path}: missing, but the review history holds an entry applied from it "
                       f"(line {ev['lineId']}); the log is append-only")
        elif sha not in held[path]:
            out.append(f"{path}: an applied entry (line {ev['lineId']}) is no longer in the log; "
                       "the log is append-only")
    return out


# ------------------------------------------------------------------ chains

def chains(logs: dict) -> dict[str, dict]:
    """{line id: {"piece", "entries"}} in log order."""
    out: dict[str, dict] = {}
    for piece, log in logs.items():
        for e in log["entries"]:
            out.setdefault(e["line"], {"piece": piece, "entries": []})["entries"].append(e)
    return out


def plan(src: Source, logs: dict) -> dict[str, dict]:
    """Per logged line: {"piece", "apply": entries to carry into the source now, "superseded": entry numbers
    that will never apply, "left": why the line cannot be brought to the log now (or None), "head": the
    reading the log ends on}.

    Entries apply in order from the first one after the last applied entry. They start from the entry
    whose `was` is the reading shown now and run to the end of the log, each `was` being the `now` before
    it. Unapplied entries before that start never apply (superseded): the reading moved on outside the log
    before they were applied, and the author logged the reading shown since."""
    done = src.applied()
    out = {}
    for lid, ch in chains(logs).items():
        es = ch["entries"]
        applied = done.get(rel_log(ch["piece"]), set())
        flags = [entry_digest(e) in applied for e in es]
        last = max((i for i, f in enumerate(flags) if f), default=-1)
        superseded = [e["n"] for e, f in zip(es[:max(last, 0)], flags[:max(last, 0)]) if not f]
        todo = es[last + 1:]
        shown = src.shown(lid)
        go, left = [], None
        if not todo:
            if shown != es[-1]["now"]:
                left = (f"the shown reading changed outside the log after entry {es[-1]['n']}; "
                        "log the reading shown now as a new entry")
        else:
            start = next((i for i in range(len(todo)) if todo[i]["was"] == shown and all(
                todo[k]["was"] == todo[k - 1]["now"] for k in range(i + 1, len(todo)))), None)
            if start is None and todo[-1]["now"] == shown:
                # The waiting entries end on the reading shown now: the longest run of them that chains up
                # to the last one adopts it, nothing shown changes; earlier waiting entries are superseded.
                start = len(todo) - 1
                while start > 0 and todo[start]["was"] == todo[start - 1]["now"]:
                    start -= 1
            if start is None:
                left = (f"entries {', '.join(str(e['n']) for e in todo)} do not start from the reading shown now; "
                        "log the reading shown now as a new entry")
            else:
                go = todo[start:]
                superseded += [e["n"] for e in todo[:start]]
        out[lid] = {"piece": ch["piece"], "apply": go, "superseded": superseded, "left": left, "head": es[-1]["now"]}
    return out


def review_document(line: dict, entry: dict) -> dict:
    if entry["now"] == line["originalText"]:
        return {"at": entry["at"], "original": line["originalText"], "status": "confirmed"}
    return {"at": entry["at"], "original": line["originalText"], "status": "corrected", "text": entry["now"]}


def apply_to_source(canon: dict, logs: dict) -> tuple[dict, list[dict]]:
    """Pure: (updated canonical source, [{piece, n, line, status}]) with every pending entry applied."""
    src = Source(canon)
    todo = {lid: p["apply"] for lid, p in plan(src, logs).items() if p["apply"]}
    if not todo:
        return canon, []
    updated = copy.deepcopy(canon)
    owner = {lid: ch["piece"] for lid, ch in chains(logs).items()}
    events = []
    for lid in sorted(todo):
        line = src.lines[lid]
        for e in todo[lid]:
            doc = review_document(line, e)
            updated["reviews"]["current"][lid] = doc
            updated["reviews"]["history"].append({
                "lineId": lid, "document": doc, "documentDigest": sf.digest(doc),
                "provenance": {"path": rel_log(owner[lid]), "sha256": entry_digest(e)}})
            events.append({"piece": owner[lid], "n": e["n"], "line": lid, "status": doc["status"]})
    sf.validate(updated)
    return updated, events


# ------------------------------------------------------------------ what each surface shows

def reader_texts(j: dict) -> dict[str, str]:
    """{line id: the reader's shown text} from site/data/j.json (accepted reading, else the line)."""
    acc = j.get("acceptedReadings") or {}
    out = {}
    for page in j.get("pages", []):
        for bi, block in enumerate(page.get("B", [])):
            ids = block.get("lineIds")
            for li, raw in enumerate(block.get("L", [])):
                lid = ids[li] if isinstance(ids, list) and li < len(ids) and ids[li] else f"{page['id']}-{bi}-{li}"
                out[lid] = acc[lid] if isinstance(acc.get(lid), str) else raw
    return out


def _edition_lines(text: str) -> set[str]:
    return set(re.findall(r'<div class="line" id="([^"]+)">', text))


def _read(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.is_file() else None


def _posted(root: Path) -> dict:
    p = Path(root) / POSTED
    if not p.is_file():
        return {}
    doc = release_list.read(p)
    out = dict(doc.get("posted") or {})
    for page in release_list.unresolved_ranges(doc):  # posted within a range: no exact day, still posted
        out.setdefault(page, release_list.posting_range_label(doc["posted_ranges"][page]))
    return out


def package_folders(posts: Path):
    """Every folder at <posts>/<YYYY-MM-DD>/vf-NNNN, in order, whether or not its manifest can be read
    (facsimile_post writes the manifest last, so a folder without one is an interrupted build)."""
    from posting_log import DAY_DIR, VF_DIR
    posts = Path(posts)
    if not posts.is_dir():
        return
    for day in sorted(p for p in posts.iterdir() if p.is_dir() and not p.is_symlink() and DAY_DIR.match(p.name)):
        for d in sorted(p for p in day.iterdir() if p.is_dir() and not p.is_symlink() and VF_DIR.match(p.name)):
            yield d


def package_inputs(root: Path, db: Path | None, canon: dict, logged: list[str]):
    """facsimile_post Inputs whose reviews carry the canonical review of every logged line, so a package
    built from a Studio export shows the logged reading too."""
    import facsimile_post as fp
    inp = fp.Inputs(Path(root), db)
    inp.canon = canon
    inp.reviews = dict(inp.reviews)  # the export's own reviews (inp.db) stay as they are
    for lid in logged:
        if lid in canon["reviews"]["current"]:
            inp.reviews[lid] = canon["reviews"]["current"][lid]
    return inp


def report(root: Path, db: Path | None = None, posts: Path | None = None, *, packages: bool = True) -> dict:
    """{"pieces": {piece: {"entries", "lines", "stale": [...]}}, "problems": [...]} for every piece with a log."""
    root = Path(root)
    logs = load_logs(root)
    src = load_source(root)
    problems = validate_all(root, src, logs)
    result = {"pieces": {}, "problems": problems, "unreadable_packages": []}
    if problems or not any(log["entries"] for log in logs.values()):
        for piece, log in logs.items():
            if not problems:
                result["pieces"][piece] = {"entries": 0, "lines": [], "stale": [], "superseded": []}
        return result
    ch = chains(logs)
    head = {lid: c["entries"][-1]["now"] for lid, c in ch.items()}
    stale: dict[str, list[dict]] = {p: [] for p in logs}

    def flag(lid, surface, detail, **where):
        stale[ch[lid]["piece"]].append({"surface": surface, "line": lid, **where, "detail": detail})

    # 1. canonical source: the reading every surface is built from
    lines_plan = plan(src, logs)
    for lid, p in lines_plan.items():
        if p["apply"]:
            flag(lid, "source", f"entries {', '.join(str(e['n']) for e in p['apply'])} not applied (run apply)",
                 file=str(CANON))
        elif p["left"]:
            flag(lid, "source", p["left"], file=str(CANON))

    # 2. reader data
    j = json.loads(_read(root / READER) or "{}")
    shown = reader_texts(j)
    for lid in ch:
        if not (root / READER).is_file():
            flag(lid, "reader", "missing", file=str(READER))
        elif shown.get(lid) != head[lid]:
            flag(lid, "reader", "the reader shows another reading", file=str(READER))
    fresh = sf.build_outputs(src.canon)
    for name, body in fresh.items():
        if not (root / name).is_file() or (root / name).read_bytes() != body:
            for lid in ch:
                flag(lid, "reader", "missing or differs from a fresh rebuild of the canonical source", file=name)

    # 3. the card's measurements
    pages = sorted({src.lines[lid]["pageId"] for lid in ch})
    page_of = {lid: src.lines[lid]["pageId"] for lid in ch}
    for page in pages:
        p = prosody.path_for(root, page)
        doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
        bad = ["missing"] if doc is None else prosody.problems(doc, prosody.page_lines(src.canon, src.reviews, page))
        if bad:
            for lid in [l for l in ch if page_of[l] == page]:
                flag(lid, "card", "card measurements stale: " + bad[0], file=p.relative_to(root).as_posix(), page=page)

    # 4. editions and the reader's card index (built from the canonical source by build_edition)
    import build_edition as be
    import search_index as si
    try:
        files, _, cards_body = be.build_all(root)
    except Exception as e:  # noqa: BLE001 - a stale card refuses to build; say so rather than stop
        for lid in ch:
            flag(lid, "edition", f"cannot be rebuilt: {e}")
        files, cards_body = None, None
    if files is not None:
        have = {p.name: p.read_text(encoding="utf-8") for p in sorted((root / EDITIONS).glob("*.html"))}
        for name in sorted(set(have) | set(files)):
            ids = _edition_lines(have.get(name, "")) | _edition_lines(files.get(name, ""))
            if have.get(name) != files.get(name):
                for lid in sorted(ids & set(ch)):
                    flag(lid, "edition", "differs from a fresh build" if name in have and name in files
                         else ("missing" if name in files else "no longer has an edition"),
                         file=(EDITIONS / name).as_posix())
        disk = json.loads(_read(root / CARDS) or '{"pages":{}}').get("pages", {})
        new = json.loads(cards_body).get("pages", {})
        for page in pages:
            if disk.get(page) != new.get(page):
                for lid in [l for l in ch if page_of[l] == page]:
                    flag(lid, "card", "the reader's card index differs from a fresh build", file=str(CARDS), page=page)

    # 5. search
    try:
        fresh_index = json.loads(si.text(si.site_index(root)))
    except Exception as e:  # noqa: BLE001 - a card that cannot be built is reported, not raised
        fresh_index = None
        for lid in ch:
            flag(lid, "search", f"cannot be rebuilt: {e}")
    if fresh_index is not None:
        disk_index = json.loads(_read(root / SEARCH) or '{"entries":[]}')
        pos = {}
        for page in j.get("pages", []):
            for bi, block in enumerate(page.get("B", [])):
                ids = block.get("lineIds")
                for li in range(len(block.get("L", []))):
                    lid = ids[li] if isinstance(ids, list) and li < len(ids) and ids[li] else f"{page['id']}-{bi}-{li}"
                    pos[lid] = (page["id"], bi, li)

        def at(index, lid):
            return [e for e in index.get("entries", []) if e.get("k") == "line"
                    and (e.get("page"), e.get("b"), e.get("l")) == pos.get(lid)]

        def cards_at(index, page):
            return [e for e in index.get("entries", []) if e.get("k") == "card" and e.get("page") == page]

        for lid in ch:
            if at(disk_index, lid) != at(fresh_index, lid) or cards_at(disk_index, page_of[lid]) != cards_at(fresh_index, page_of[lid]):
                flag(lid, "search", "the search index differs from a fresh build", file=str(SEARCH))

    # 6. facsimile packages (git-ignored; only where they exist) and a Studio export
    posts = Path(posts) if posts is not None else root / POSTS
    if packages and (posts.is_dir() or db is not None):
        inp = package_inputs(root, db, src.canon, list(ch))
        if db is not None:
            for lid in ch:
                if src.shown(lid, inp.db.get("reviews", {})) != head[lid]:
                    flag(lid, "studio-export", "the Studio export holds another reading (the logged one is "
                         "used for packages built from it)")
        if posts.is_dir():
            import facsimile_post as fp
            posted = _posted(root)
            for d in package_folders(posts):
                man = fp._manifest(d)
                page, date = man.get("page"), man.get("date")
                if not isinstance(page, str) or fp._iso_day(date) is None:
                    result["unreadable_packages"].append(str(d))
                    continue
                if page not in pages:
                    continue
                try:
                    want = fp.page_texts(inp, page, date)
                except Exception as e:  # noqa: BLE001
                    for lid in [l for l in ch if page_of[l] == page]:
                        flag(lid, "package", f"cannot be rebuilt: {e}", file=str(d), page=page)
                    continue
                differ = [n for n in PACKAGE_TEXTS if _read(d / n) != want[n]]
                differ += [n for n in PACKAGE_RECORDS if not (d / n).is_file()]
                if differ:
                    state = "posted: never rebuilt; " if (d / "POSTED").exists() or page in posted else ""
                    for lid in [l for l in ch if page_of[l] == page]:
                        flag(lid, "package", state + "differs from a fresh build: " + ", ".join(differ),
                             file=str(d), page=page)

    for piece, log in logs.items():
        lines = sorted({e["line"] for e in log["entries"]})
        rows = sorted(stale[piece], key=lambda r: (r["surface"], r["line"], r.get("file", ""), r["detail"]))
        uniq = []
        for r in rows:
            if r not in uniq:
                uniq.append(r)
        superseded = sorted(n for lid, p in lines_plan.items() if p["piece"] == piece for n in p["superseded"])
        result["pieces"][piece] = {"entries": len(log["entries"]), "lines": lines, "stale": uniq,
                                   "superseded": superseded}
    return result


def out_of_date(rep: dict) -> list[str]:
    return sorted(p for p, v in rep["pieces"].items() if v["stale"])


def check(root: Path) -> list[str]:
    """For tools/check.py: the logs are valid and every committed surface shows the logged readings."""
    root = Path(root)
    if not (root / CANON).is_file():
        return []
    rep = report(root, packages=False)
    out = list(rep["problems"])
    for piece, v in rep["pieces"].items():
        for r in v["stale"]:
            out.append(f"{piece} {r['line']} {r['surface']}: {r['detail']}" + (f" ({r['file']})" if r.get("file") else ""))
    return out


# ------------------------------------------------------------------ apply

def _write_if_changed(path: Path, data: bytes, changed: list[str], root: Path) -> None:
    if not path.is_file() or path.read_bytes() != data:
        sf.atomic_write(path, data)
        changed.append(path.relative_to(root).as_posix())


def rebuild_surfaces(root: Path, canon: dict, pages: list[str], changed: list[str]) -> None:
    """Rebuild, from `canon` (already written), every committed surface that shows the text: the reader
    data, the card measurements of `pages`, the editions and card index, and the search index. Writes a file
    only when its bytes change, appending its path to `changed`."""
    root = Path(root)
    updated = canon
    # reader data
    for name, body in sf.build_outputs(updated).items():
        _write_if_changed(root / name, body, changed, root)
    # the card's measurements
    src = Source(updated)
    pron = prosody.dictionary()
    for page in pages:
        p = prosody.path_for(root, page)
        doc = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
        current = doc is not None and not prosody.problems(doc, prosody.page_lines(updated, src.reviews, page))
        if not current:
            if pron is None:
                raise Refused("the card measurements need `pronouncing` (python3 tools/bootstrap_env.py)")
            _write_if_changed(p, prosody.dump(prosody.measure_page(updated, src.reviews, page, pron)), changed, root)
    # editions and the reader's card index
    import build_edition as be
    import search_index as si
    files, _, cards_body = be.build_all(root)
    out = root / EDITIONS
    for p in sorted(out.glob("*.html")):
        if p.name not in files:
            p.unlink()
            changed.append((EDITIONS / p.name).as_posix())
    for name, text in files.items():
        _write_if_changed(out / name, text.encode("utf-8"), changed, root)
    _write_if_changed(root / CARDS, cards_body.encode("utf-8"), changed, root)
    # search
    _write_if_changed(root / SEARCH, si.text(si.site_index(root)).encode("utf-8"), changed, root)


def apply(root: Path, db: Path | None = None, posts: Path | None = None, backup: Path | None = None) -> dict:
    """Carry every pending entry into the canonical source and rebuild what shows the text."""
    root = Path(root)
    problems = validate_all(root)
    if problems:
        raise Refused("the log is not valid: " + problems[0])
    logs = load_logs(root)
    canon_path = root / CANON
    before = canon_path.read_bytes()
    canon = json.loads(before)
    updated, events = apply_to_source(canon, logs)
    left = [{"line": lid, "piece": p["piece"], "reason": p["left"]}
            for lid, p in sorted(plan(Source(updated), logs).items()) if p["left"]]
    changed: list[str] = []
    if events:
        if prosody.dictionary() is None:
            raise Refused("the card measurements need `pronouncing` (python3 tools/bootstrap_env.py)")
        if backup is not None:
            target = Path(backup) / "canonical.json"
            if target.exists():
                raise Refused(f"{target} exists; give an empty backup folder")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before)
        if canon_path.read_bytes() != before:
            raise Refused("source/canonical.json changed while the log was being applied")
        sf.atomic_write(canon_path, sf.encoded(updated))
        changed.append(CANON.as_posix())
    logged = sorted(chains(logs))
    if not logged:
        return {"applied": events, "left": left, "changed": changed,
                "packages": {"rebuilt": [], "posted": [], "unreadable": [], "skipped": None}}

    src = Source(updated)
    pages = sorted({src.lines[lid]["pageId"] for lid in logged})
    rebuild_surfaces(root, updated, pages, changed)
    # facsimile packages
    packages = {"rebuilt": [], "posted": [], "unreadable": [], "skipped": None}
    posts = Path(posts) if posts is not None else root / POSTS
    if posts.is_dir():
        if db is None:
            packages["skipped"] = ("no Studio export given (--db): packages are not rebuilt, so their gate keeps "
                                   "the Studio checks; run apply again with --db")
        else:
            import facsimile_post as fp
            inp = package_inputs(root, db, updated, logged)
            posted = _posted(root)
            for d in package_folders(posts):
                man = fp._manifest(d)
                page, date = man.get("page"), man.get("date")
                if not isinstance(page, str) or fp._iso_day(date) is None:
                    # an interrupted build leaves no manifest: its page and date are unknown here
                    packages["unreadable"].append({"dir": str(d)})
                    continue
                if page not in pages:
                    continue
                want = fp.page_texts(inp, page, date)
                if all(_read(d / n) == want[n] for n in PACKAGE_TEXTS) and all(
                        (d / n).is_file() for n in PACKAGE_RECORDS):
                    continue
                if (d / "POSTED").exists() or page in posted:
                    packages["posted"].append({"dir": str(d), "page": page})
                    continue
                res = fp.build(inp, page, date, d)
                packages["rebuilt"].append({"dir": str(d), "page": page,
                                            "gate": "pass" if fp.gate.passed(res["gate"]) else "fail"})
    return {"applied": events, "left": left, "changed": changed, "packages": packages}


# ------------------------------------------------------------------ add

def now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_new_york() -> str:
    from zoneinfo import ZoneInfo
    return dt.datetime.now(ZoneInfo("America/New_York")).date().isoformat()


def add(root: Path, piece: str, line: str, now: str, kind: str, *, ref: str | None = None,
        date: str | None = None, at: str | None = None, was: str | None = None) -> dict:
    """Append one author correction to the piece's log; returns the entry. The text is the author's.
    The read, validation and write hold an exclusive lock on the log folder, released by the operating
    system if the process stops, so two adds never write over each other."""
    import fcntl
    root = Path(root)
    if not PIECE.match(piece):
        raise Refused(f"no piece {piece}")
    (root / LOG_DIR).mkdir(parents=True, exist_ok=True)
    with open(root / LOG_DIR / ".add.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _add(root, piece, line, now, kind, ref=ref, date=date, at=at, was=was)


def _add(root: Path, piece: str, line: str, now: str, kind: str, *, ref, date, at, was) -> dict:
    problems = validate_all(root)
    if problems:
        raise Refused("the log is not valid: " + problems[0])
    src = load_source(root)
    logs = load_logs(root)
    if piece not in src.pieces:
        raise Refused(f"no piece {piece}")
    why = src.why_not_correctable(line)
    if why:
        raise Refused(f"line {line}: {why}")
    if line not in src.pieces[piece]:
        raise Refused(f"line {line} is not in any version of {piece}")
    ch = chains(logs).get(line)
    if ch is not None and ch["piece"] != piece:
        raise Refused(f"line {line} is already logged under {ch['piece']}; add the entry there")
    state = plan(src, logs).get(line) or {}
    todo = state.get("apply")
    current = todo[-1]["now"] if todo else src.shown(line)
    if not todo and state.get("left") and now == current:
        # Adopting a reading set outside the log (e.g. a Studio review): the entry runs from the reading
        # the log last held to the reading shown now, so the log and every surface agree without the text
        # changing.
        current = state["head"]
    if was is not None and was != current:
        raise Refused(f"--was is not the reading line {line} shows now")
    log = logs.get(piece) or new_log(piece)
    entries = log["entries"]
    entry = {"n": len(entries) + 1, "date": date or today_new_york(), "at": at or now_utc(), "line": line,
             "was": current, "now": now, "source": {"kind": kind, "ref": ref}, "by": "author",
             "prev": entry_digest(entries[-1]) if entries else None}
    log = {"format": FORMAT, "version": FORMAT_VERSION, "piece": piece, "entries": entries + [entry]}
    bad = validate_log(log, piece, src)
    if bad:
        raise Refused(bad[0])
    sf.atomic_write(log_path(root, piece), dump(log))
    return entry


# ------------------------------------------------------------------ command line

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=ROOT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="every log is well formed, append-only and fits the source")
    a = sub.add_parser("add", help="append one correction the author made")
    a.add_argument("--piece", required=True)
    a.add_argument("--line", required=True, help="line id, e.g. diary1-0-2")
    g = a.add_mutually_exclusive_group(required=True)
    g.add_argument("--now", help="the author's reading (prefer --now-file: shell history keeps arguments)")
    g.add_argument("--now-file", type=Path, help="file holding the author's reading on one line")
    a.add_argument("--source", required=True, choices=SOURCES, help="where the correction came from")
    a.add_argument("--ref", help="short reference for the source (e.g. a chat record name or an issue number)")
    a.add_argument("--date", help="the day the author made it, YYYY-MM-DD (default: today, America/New_York)")
    a.add_argument("--at", help="the moment recorded, YYYY-MM-DDTHH:MM:SSZ (default: now)")
    a.add_argument("--was", help="guard: refuse unless the line shows exactly this now")
    p = sub.add_parser("apply", help="carry the log into the source and rebuild what shows the text")
    p.add_argument("--db", type=Path, help="Studio export (COLLECTION/ID.json) for rebuilding facsimile packages")
    p.add_argument("--posts", type=Path, help=f"package folder (default {POSTS})")
    p.add_argument("--backup", type=Path, help="empty folder to copy source/canonical.json into first")
    r = sub.add_parser("report", help="pieces whose shown text is out of date with the log")
    r.add_argument("--db", type=Path, help="also compare a Studio export, and build packages from it")
    r.add_argument("--posts", type=Path, help=f"package folder (default {POSTS})")
    r.add_argument("--json", type=Path, help="also write the report here")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 64
    root = args.root
    try:
        if args.cmd == "validate":
            problems = validate_all(root)
            for x in problems:
                print(x)
            logs = load_logs(root)
            n = sum(len(log["entries"]) for log in logs.values()
                    if isinstance(log, dict) and isinstance(log.get("entries"), list))
            print(f"corrections: {len(logs)} log(s), {n} entr{'y' if n == 1 else 'ies'}, "
                  f"{len(problems)} problem(s)")
            return 1 if problems else 0
        if args.cmd == "add":
            now = args.now
            if args.now_file is not None:
                now = args.now_file.read_text(encoding="utf-8")
                now = now[:-1] if now.endswith("\n") else now
            if args.at is not None and not _instant_ok(args.at):
                raise Refused("--at must be YYYY-MM-DDTHH:MM:SSZ")
            if args.date is not None and not _date_ok(args.date):
                raise Refused("--date must be YYYY-MM-DD")
            e = add(root, args.piece, args.line, now, args.source, ref=args.ref, date=args.date, at=args.at,
                    was=args.was)
            print(f"recorded {rel_log(args.piece)} entry {e['n']}: line {e['line']} ({e['date']})")
            print("next: python3 tools/corrections.py apply")
            return 0
        if args.cmd == "apply":
            res = apply(root, args.db, args.posts, args.backup)
            for ev in res["applied"]:
                print(f"applied  {ev['piece']} entry {ev['n']}  {ev['line']}  {ev['status']}")
            for x in res["left"]:
                print(f"left     {x['piece']}  {x['line']}  {x['reason']}")
            for name in res["changed"]:
                print(f"wrote    {name}")
            for pk in res["packages"]["rebuilt"]:
                print(f"rebuilt  {pk['page']}  gate {pk['gate']}  {pk['dir']}")
            for pk in res["packages"]["posted"]:
                print(f"posted, untouched  {pk['page']}  {pk['dir']}")
            for pk in res["packages"]["unreadable"]:
                print(f"left     {pk['dir']}  no readable manifest (an interrupted build?): rebuild it with "
                      "tools/facsimile_post.py page")
            if res["packages"]["skipped"]:
                print(f"packages: {res['packages']['skipped']}")
            if not res["applied"] and not res["changed"] and not res["left"]:
                print("corrections: nothing to apply; every surface already shows the log")
            elif res["changed"]:
                print("next: python3 tools/check.py --write, then python3 tools/check.py")
            return 0
        rep = report(root, args.db, args.posts)
        if args.json:
            args.json.write_text(json.dumps(rep, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        for x in rep["problems"]:
            print(f"INVALID  {x}")
        for d in rep["unreadable_packages"]:
            print(f"PACKAGE  {d}  no readable manifest (an interrupted build?): rebuild it with tools/facsimile_post.py page")
        for piece, v in rep["pieces"].items():
            state = "out of date" if v["stale"] else "current"
            print(f"{piece}  {v['entries']} entr{'y' if v['entries'] == 1 else 'ies'}, {len(v['lines'])} line(s): {state}")
            if v.get("superseded"):
                print(f"  superseded, never applied: entries {', '.join(map(str, v['superseded']))}")
            for row in v["stale"]:
                where = " ".join(x for x in (row.get("file"), row.get("page")) if x)
                print(f"  {row['line']}  {row['surface']}  {row['detail']}" + (f"  [{where}]" if where else ""))
        stale = out_of_date(rep)
        print(f"corrections: {len(rep['pieces'])} piece(s) with a log, {len(stale)} out of date"
              + (f": {' '.join(stale)}" if stale else ""))
        return 1 if stale or rep["problems"] or rep["unreadable_packages"] else 0
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 64


if __name__ == "__main__":
    sys.exit(main())
