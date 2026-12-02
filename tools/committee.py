#!/usr/bin/env python3
"""The thesis committee of eleven poets (journal-handwritten-web #203): prompts, seats, dossiers, profiles.

The author named eleven poets as his touchstones and peers, "like my thesis committee", separate from the
critics who make discourse (#203, Turn 2). He asked for one universal research prompt and then one prompt per
author. Those prompts live in `docs/committee/prompts/`, filed verbatim from the issue by `extract`; the seats
in `docs/committee/seats.json`. A dossier is the output of running a prompt; it is saved as
`docs/committee/dossiers/<slug>.md` and its Section 7 YAML stub becomes `docs/committee/profiles/<slug>.json`
(`operator-profile.v1`, `schemas/operator-profile.v1.schema.json`). No dossier is run by this tool and none is
chosen to go first: which seat opens as Dossier #1 is the author's choice (left open in #203).

    python3 tools/committee.py extract --body ISSUE_BODY.md --comment COMMENT_1.md   # (re)file prompts + seats
    python3 tools/committee.py check                                              # what tools/check.py runs
    python3 tools/committee.py status                                             # seats and what exists
    python3 tools/committee.py fill SLUG                                          # universal prompt, filled in
    python3 tools/committee.py profile SLUG                                       # dossier stub -> profile JSON

The YAML reader handles the subset the stubs use (nested mappings, block lists of mappings, flow lists of
quoted strings, `#` comments); anything else is reported as an error rather than guessed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMITTEE = Path("docs/committee")
SEATS = COMMITTEE / "seats.json"
PROMPTS = COMMITTEE / "prompts"
DOSSIERS = COMMITTEE / "dossiers"
PROFILES = COMMITTEE / "profiles"
SCHEMA = Path("schemas/operator-profile.v1.schema.json")

# the eleven seats, in the order the author named them (#203, Turn 1): slug, name as he wrote it, heading match
NAMED = [
    ("frost", "Robert Frost", "Robert Frost"),
    ("dickinson", "Emily Dickinson", "Emily Dickinson"),
    ("stevens", "Wallace Stevens", "Wallace Stevens"),
    ("eliot", "T.S. Eliot", "T.S. Eliot"),
    ("larkin", "Philip Larkin", "Philip Larkin"),
    ("shakespeare", "Shakespeare", "William Shakespeare"),
    ("dante", "Dante", "Dante Alighieri"),
    ("chaucer", "Canterbury", "Geoffrey Chaucer"),
    ("cummings", "E.E. Cummings", "E.E. Cummings"),
    ("whitman", "Walt Whitman", "Walt Whitman"),
    ("joyce", "James Joyce", "James Joyce"),
]
SLUGS = [s for s, _, _ in NAMED]

SECTIONS = [
    "Body of Work",
    "Deep Prosodic",
    "Multi-Scale Linguistic",
    "Executable Craft System",
    "Empirical Holdout",
    "Thesis Committee Seat",
    "Machine-Readable Operator Profile",
]
LEVELS = {"P", "L", "S.SW", "W", ".s", ".m", ".p", ".c", ".g"}
SNAKE = re.compile(r"^[a-z0-9][a-z0-9_]*$")
STRATUM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_]*$")  # keeps the corpus sigla: S_bridge_..., r0_to_r1_...
PLACEHOLDER = re.compile(r"^\s*(\.\.\.|<[^>]*>)\s*$")


# ------------------------------------------------------------------ markdown
def fenced_blocks(text: str, lang: str) -> list[tuple[int, str]]:
    """Top-level fenced blocks opened with ```<lang>; nested fences inside them are kept. -> [(line, body)]"""
    out, lines, i = [], text.split("\n"), 0
    while i < len(lines):
        if lines[i].strip() == "```" + lang:
            start, depth, body = i, 0, []
            i += 1
            while i < len(lines):
                s = lines[i].strip()
                if s.startswith("```") and s != "```":
                    depth += 1
                elif s == "```":
                    if depth == 0:
                        break
                    depth -= 1
                body.append(lines[i])
                i += 1
            else:
                raise ValueError(f"unclosed ```{lang} block opened at line {start + 1}")
            out.append((start + 1, "\n".join(body)))
        i += 1
    return out


def section_problems(text: str) -> list[str]:
    """The seven numbered section headings, in order."""
    heads = re.findall(r"^##\s+(\d+)\.\s+(.+)$", text, flags=re.M)
    probs, pos = [], 0
    for n, want in enumerate(SECTIONS, 1):
        hit = next((k for k in range(pos, len(heads)) if heads[k][0] == str(n) and heads[k][1].startswith(want)), None)
        if hit is None:
            probs.append(f"missing section {n} ({want} ...)")
        else:
            pos = hit + 1
    return probs


def yaml_stub(text: str) -> str:
    blocks = [b for _, b in fenced_blocks(text, "yaml")]
    if len(blocks) != 1:
        raise ValueError(f"expected exactly one ```yaml block, found {len(blocks)}")
    return blocks[0]


# ------------------------------------------------------------------ YAML subset
def _strip_comment(line: str) -> str:
    """Drop a trailing ``# comment``, keeping ``#`` inside quoted scalars.

    A quote opens a quoted scalar only where a scalar begins: at the start of
    the line, after the key's ``: ``, after a ``- `` list marker, and after
    ``[`` or ``,`` inside a flow list. Elsewhere (``writer's``,
    ``early-'90s``, ``well, 'tis``) it is an ordinary character of a plain
    scalar and must not hide a following comment."""
    q, esc = None, False
    at_start, depth, keyed = True, 0, False
    for i, ch in enumerate(line):
        nxt = line[i + 1:i + 2]
        if q:
            if esc:
                esc = False
            elif ch == "\\" and q == '"':
                esc = True
            elif ch == "'" and q == "'" and nxt == "'":
                esc = True      # '' inside a single-quoted scalar is one literal apostrophe
            elif ch == q:
                q = None
            continue
        if ch in " \t":
            continue
        if ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
        if ch in "\"'" and at_start:
            q, at_start = ch, False
        elif ch == ":" and not depth and not keyed and nxt in ("", " ", "\t"):
            at_start, keyed = True, True
        elif ch == "-" and not line[:i].strip() and nxt in ("", " ", "\t"):
            at_start = True
        elif ch == "[" and (at_start or depth):
            depth, at_start = depth + 1, True
        elif ch == "," and depth:
            at_start = True
        elif ch == "]" and depth:
            depth, at_start = depth - 1, False
        else:
            at_start = False
    return line.rstrip()


def _scalar(s: str, where: str):
    s = s.strip()
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        items, cur, q, esc = [], "", None, False
        for ch in inner:
            if q:
                cur += ch
                if esc:
                    esc = False
                elif ch == "\\" and q == '"':
                    esc = True
                elif ch == q:
                    q = None
            elif ch in "\"'":
                q = ch
                cur += ch
            elif ch == ",":
                items.append(cur)
                cur = ""
            else:
                cur += ch
        if q:
            raise ValueError(f"{where}: unterminated quoted string in list")
        items.append(cur)
        return [_scalar(x, where) for x in items]
    if s[:1] in ("\"", "'"):
        q = s[0]
        if len(s) < 2 or s[-1] != q:
            raise ValueError(f"{where}: malformed quoted value {s!r}")
        body = s[1:-1]
        if q == "'":
            if re.search(r"(?<!')'(?!')", body.replace("''", "")):
                raise ValueError(f"{where}: malformed quoted value {s!r}")
            return body.replace("''", "'")
        out, k = [], 0
        while k < len(body):
            ch = body[k]
            if ch == "\\":
                if k + 1 >= len(body) or body[k + 1] not in "\"\\":
                    raise ValueError(f"{where}: unsupported escape in {s!r}")
                out.append(body[k + 1])
                k += 2
            elif ch == '"':
                raise ValueError(f"{where}: malformed quoted value {s!r}")
            else:
                out.append(ch)
                k += 1
        return "".join(out)
    if s in ("", "~", "null"):
        return None
    if s in ("true", "false"):
        return s == "true"
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    if any(c in s for c in "{}[]&*!|>"):
        raise ValueError(f"{where}: unsupported YAML value {s!r}")
    return s


def parse_yaml(text: str):
    """Parse the operator-profile stub subset of YAML into Python values."""
    rows = []
    for n, raw in enumerate(text.split("\n"), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ValueError(f"line {n}: tab indentation")
        line = _strip_comment(raw)
        if line.strip():
            rows.append((n, len(line) - len(line.lstrip()), line.strip()))

    def block(i: int, indent: int):
        if i >= len(rows):
            return None, i
        if rows[i][2].startswith("- ") or rows[i][2] == "-":
            out = []
            while i < len(rows) and rows[i][1] == indent and (rows[i][2].startswith("- ") or rows[i][2] == "-"):
                n, ind, s = rows[i]
                rest = s[1:].strip()
                if not rest:
                    val, i = block(i + 1, rows[i + 1][1] if i + 1 < len(rows) else indent + 2)
                    out.append(val)
                    continue
                if re.match(r"^[A-Za-z_][\w.-]*:(\s|$)", rest):
                    # a mapping that starts on the dash line: re-read it as rows at the item indent
                    item_indent = ind + 2
                    rows[i] = (n, item_indent, rest)
                    val, i = mapping(i, item_indent)
                    out.append(val)
                else:
                    out.append(_scalar(rest, f"line {n}"))
                    i += 1
            return out, i
        return mapping(i, indent)

    def mapping(i: int, indent: int):
        out = {}
        while i < len(rows) and rows[i][1] == indent and not rows[i][2].startswith("- "):
            n, _, s = rows[i]
            m = re.match(r"^([A-Za-z_][\w.-]*):(?:\s+(.*))?$", s)
            if not m:
                raise ValueError(f"line {n}: expected 'key: value', got {s!r}")
            key, rest = m.group(1), (m.group(2) or "").strip()
            if key in out:
                raise ValueError(f"line {n}: duplicate key {key!r}")
            if rest:
                out[key] = _scalar(rest, f"line {n}")
                i += 1
            elif i + 1 < len(rows) and rows[i + 1][1] > indent:
                out[key], i = block(i + 1, rows[i + 1][1])
            elif i + 1 < len(rows) and rows[i + 1][1] == indent and rows[i + 1][2].startswith("- "):
                out[key], i = block(i + 1, indent)
            else:
                out[key] = None
                i += 1
        if i < len(rows) and rows[i][1] > indent:
            raise ValueError(f"line {rows[i][0]}: unexpected indentation")
        return out, i

    if not rows:
        raise ValueError("empty YAML")
    val, i = block(0, rows[0][1])
    if i != len(rows):
        raise ValueError(f"line {rows[i][0]}: unexpected content")
    return val


# ------------------------------------------------------------------ profile validation
def validate_profile(p, *, template: bool = False, slug: str | None = None) -> list[str]:
    """operator-profile.v1. template=True accepts the '...' and '<...>' placeholders of an unrun prompt."""
    probs: list[str] = []
    if not isinstance(p, dict):
        return ["profile is not a mapping"]

    def text(path, v, snake=False):
        pat = snake if isinstance(snake, re.Pattern) else SNAKE if snake else None
        if not isinstance(v, str) or not v.strip():
            probs.append(f"{path}: must be a non-empty string")
        elif PLACEHOLDER.match(v):
            if not template:
                probs.append(f"{path}: placeholder {v.strip()!r} not filled")
        elif pat and not pat.match(v):
            probs.append(f"{path}: must be {'snake_case' if pat is SNAKE else 'an identifier (letters, digits, _)'}, got {v!r}")

    def strings(path, v, snake=False, nonempty=True):
        if not isinstance(v, list) or (nonempty and not v):
            probs.append(f"{path}: must be a {'non-empty ' if nonempty else ''}list")
            return
        for k, x in enumerate(v):
            text(f"{path}[{k}]", x, snake)

    def obj(path, v, keys):
        if not isinstance(v, dict):
            probs.append(f"{path}: must be a mapping")
            return {}
        for k in sorted(set(v) - set(keys)):
            probs.append(f"{path}.{k}: unknown key")
        for k in keys:
            if k not in v:
                probs.append(f"{path}.{k}: missing")
        return v

    top = obj("profile", p, ["operator_id", "display_name", "role", "language_era", "prosodic_system",
                             "variorum_hooks", "axioms", "diagnostics", "corpus_calibration", "recommended_pairings"])
    oid = top.get("operator_id")
    if not isinstance(oid, str) or not re.fullmatch(r"peer_[a-z0-9_]+", oid):
        probs.append(f"operator_id: must match peer_<slug>, got {oid!r}")
    elif slug and oid != "peer_" + slug:
        probs.append(f"operator_id: {oid!r} does not match seat {slug!r}")
    if top.get("role") != "craft_peer":
        probs.append(f"role: must be 'craft_peer' (committee, not critic), got {top.get('role')!r}")
    for k in ("display_name", "language_era"):
        if k in top:
            text(k, top[k])
    if "prosodic_system" in top:
        ps = obj("prosodic_system", top["prosodic_system"], ["primary_substrate", "permitted_deviations", "avoided_patterns",
                                                            "syntax_line_tension", "punctuation_role"])
        for k in ("primary_substrate", "syntax_line_tension", "punctuation_role"):
            if k in ps:
                text(f"prosodic_system.{k}", ps[k], snake=True)
        for k in ("permitted_deviations", "avoided_patterns"):
            if k in ps:
                strings(f"prosodic_system.{k}", ps[k], snake=True)
    if "variorum_hooks" in top:
        vh = obj("variorum_hooks", top["variorum_hooks"], ["primary_levels", "best_for_strata"])
        lv = vh.get("primary_levels")
        if not isinstance(lv, list) or not lv:
            probs.append("variorum_hooks.primary_levels: must be a non-empty list")
        else:
            for x in lv:
                if not isinstance(x, str) or x not in LEVELS:
                    probs.append(f"variorum_hooks.primary_levels: unknown level {x!r} (known: {', '.join(sorted(LEVELS))})")
            names = [x for x in lv if isinstance(x, str)]
            if len(set(names)) != len(names):
                probs.append("variorum_hooks.primary_levels: repeated level")
        if "best_for_strata" in vh:
            strings("variorum_hooks.best_for_strata", vh["best_for_strata"], snake=STRATUM)
    for key, prefix, fields in (("axioms", "AX", ["id", "statement"]),
                                ("diagnostics", "DG", ["id", "name", "target_level", "signal", "repair"])):
        if key not in top:
            continue
        items = top[key]
        if not isinstance(items, list) or not items:
            probs.append(f"{key}: must be a non-empty list")
            continue
        seen = set()
        for k, it in enumerate(items):
            it = obj(f"{key}[{k}]", it, fields)
            iid = it.get("id")
            if not isinstance(iid, str) or not re.fullmatch(prefix + r"\d{2}", iid):
                probs.append(f"{key}[{k}].id: must be {prefix}NN, got {iid!r}")
            elif iid in seen:
                probs.append(f"{key}[{k}].id: repeated {iid}")
            else:
                seen.add(iid)
            for f in fields[1:]:
                if f == "target_level":
                    tl = it.get(f)
                    if not isinstance(tl, str) or (not (template and PLACEHOLDER.match(tl)) and tl not in LEVELS):
                        probs.append(f"{key}[{k}].target_level: unknown level {tl!r}")
                elif f in it:
                    text(f"{key}[{k}].{f}", it[f])
    if "corpus_calibration" in top:
        cc = obj("corpus_calibration", top["corpus_calibration"], ["public_domain_works", "copyrighted_works"])
        for k in ("public_domain_works", "copyrighted_works"):
            if k in cc:
                strings(f"corpus_calibration.{k}", cc[k], nonempty=False)
    if "recommended_pairings" in top:
        rp = obj("recommended_pairings", top["recommended_pairings"], ["contrasting_peer", "workshop_tension"])
        if "contrasting_peer" in rp:
            text("recommended_pairings.contrasting_peer", rp["contrasting_peer"])
        if "workshop_tension" in rp:
            text("recommended_pairings.workshop_tension", rp["workshop_tension"], snake=True)
    return probs


# ------------------------------------------------------------------ extract (file the issue's prompts)
def _between(text: str, start_pat: str, end_pat: str | None) -> str:
    m = re.search(start_pat, text, flags=re.M)
    if not m:
        raise ValueError(f"not found: {start_pat}")
    rest = text[m.end():]
    if end_pat:
        e = re.search(end_pat, rest, flags=re.M)
        rest = rest[: e.start()] if e else rest
    return rest


def extract(body: str, comment: str) -> dict[str, str]:
    """-> {relative path: content}: the universal prompt, eleven author prompts and seats.json."""
    files: dict[str, str] = {}
    uni = fenced_blocks(_between(body, r"^## The Universal Prompt", r"^## Quick-Fill Matrix"), "markdown")
    if len(uni) != 1:
        raise ValueError("universal prompt: expected one ```markdown block")
    files[str(PROMPTS / "universal.md")] = uni[0][1].strip("\n") + "\n"

    matrix = {}
    for row in _between(body, r"^## Quick-Fill Matrix", r"^## Practical Tips").split("\n"):
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) == 5 and re.fullmatch(r"\*\*\d+\*\*", cells[0]):
            name = cells[1].strip("*")
            matrix[name] = {
                "language_era": cells[2],
                "focal_works": re.sub(r"\[cite: [^\]]*\]", "", cells[3]).strip(),
                "contrasting_peer": re.match(r"\*\*(.+?)\*\*", cells[4]).group(1),
                "contrast": re.sub(r"^\*\*.+?\*\*\s*", "", cells[4]).strip().strip("()"),
                "matrix_row": int(cells[0].strip("*")),
            }
    waves = {}
    for row in _between(body, r"^## Sequenced Research Roadmap", r"^## Keeping Your Committee").split("\n"):
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) == 4:
            w = re.match(r"\*\*Wave (\d)", cells[0])
            if w:
                cur = int(w.group(1))
            m = re.match(r"\*\*(.+?)\*\*", cells[1])
            if m and not cells[1].startswith(":"):
                waves[m.group(1).split(" (")[0]] = cur

    seats = []
    for slug, named, heading in NAMED:
        sec = _between(comment, r"^## \d+\. " + re.escape(heading) + r"\b.*$", r"^## \d+\. (?!Body of|Deep Pros|Multi-Scale|Executable|Empirical|Thesis Comm|Machine-Read)|^## Turn 5")
        blocks = fenced_blocks(sec, "markdown")
        if len(blocks) != 1:
            raise ValueError(f"{heading}: expected one ```markdown block, found {len(blocks)}")
        files[str(PROMPTS / f"{slug}.md")] = blocks[0][1].strip("\n") + "\n"
        mx = next((v for k, v in matrix.items() if k == heading or heading in k or k in heading), None)
        if mx is None:
            raise ValueError(f"{heading}: no Quick-Fill row")
        wave = next((v for k, v in waves.items() if k in heading or heading.endswith(k) or k.startswith(heading.split()[-1])), None)
        seats.append({
            "slug": slug,
            "operator_id": "peer_" + slug,
            "named_as": named,
            "display_name": heading,
            "language_era": mx["language_era"],
            "focal_works": mx["focal_works"],
            "contrasting_peer": mx["contrasting_peer"],
            "contrast": mx["contrast"],
            "suggested_wave": wave,
            "prompt": str(PROMPTS / f"{slug}.md"),
            "dossier": str(DOSSIERS / f"{slug}.md"),
            "profile": str(PROFILES / f"{slug}.json"),
        })
    doc = {
        "about": "The eleven poets the author named as his thesis committee (craft peers), #203. Seat order is the "
                 "order he named them. language_era, focal_works and contrasting_peer are the Quick-Fill presets "
                 "from the universal prompt; suggested_wave is the assistant's suggested research order (Turn 2), "
                 "not his decision. Which seat opens as Dossier #1 is his choice and is not recorded here.",
        "source": "https://github.com/4444J99/journal-handwritten-web/issues/203",
        "seats": seats,
    }
    files[str(SEATS)] = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    return files


# ------------------------------------------------------------------ check / status / fill / profile
def load_seats(root: Path) -> list[dict]:
    return json.loads((root / SEATS).read_text(encoding="utf-8"))["seats"]


def profile_from_dossier(text: str, slug: str) -> tuple[dict | None, list[str]]:
    probs = section_problems(text)
    try:
        prof = parse_yaml(yaml_stub(text))
    except ValueError as e:
        return None, probs + [f"Section 7 stub: {e}"]
    return prof, probs + validate_profile(prof, slug=slug)


def run_check(root: Path = ROOT) -> list[str]:
    probs: list[str] = []
    if not (root / SEATS).is_file():
        return [f"{SEATS}: missing"]
    try:
        seats = load_seats(root)
    except (ValueError, KeyError) as e:
        return [f"{SEATS}: {e}"]
    if [s.get("slug") for s in seats] != SLUGS:
        probs.append(f"{SEATS}: seats must be the eleven in the order named: {', '.join(SLUGS)}")
    names = {s.get("display_name") for s in seats}
    uni = root / PROMPTS / "universal.md"
    if not uni.is_file():
        probs.append(f"{PROMPTS}/universal.md: missing")
    else:
        t = uni.read_text(encoding="utf-8")
        probs += [f"{PROMPTS}/universal.md: {p}" for p in section_problems(t)]
        for p in ("TARGET_AUTHOR", "PRIMARY_LANGUAGE_AND_ERA", "FOCAL_WORKS_AND_PHASES", "CONTRASTING_COMMITTEE_PEER"):
            if f"**{p}:**" not in t:
                probs.append(f"{PROMPTS}/universal.md: input parameter {p} missing")
    for s in seats:
        slug = s.get("slug")
        for k in ("operator_id", "display_name", "language_era", "focal_works", "contrasting_peer", "prompt", "dossier", "profile"):
            if not s.get(k):
                probs.append(f"{SEATS}: {slug}: {k} missing")
        if s.get("operator_id") != f"peer_{slug}":
            probs.append(f"{SEATS}: {slug}: operator_id must be peer_{slug}")
        if s.get("contrasting_peer") not in names:
            probs.append(f"{SEATS}: {slug}: contrasting_peer {s.get('contrasting_peer')!r} is not a seat")
        if s.get("contrasting_peer") == s.get("display_name"):
            probs.append(f"{SEATS}: {slug}: paired with itself")
        pr = root / PROMPTS / f"{slug}.md"
        if not pr.is_file():
            probs.append(f"{PROMPTS}/{slug}.md: missing")
            continue
        t = pr.read_text(encoding="utf-8")
        probs += [f"{PROMPTS}/{slug}.md: {p}" for p in section_problems(t)]
        try:
            stub = parse_yaml(yaml_stub(t))
            probs += [f"{PROMPTS}/{slug}.md: stub: {p}" for p in validate_profile(stub, template=True, slug=slug)]
        except ValueError as e:
            probs.append(f"{PROMPTS}/{slug}.md: stub: {e}")
        d, pf = root / DOSSIERS / f"{slug}.md", root / PROFILES / f"{slug}.json"
        if d.is_file():
            prof, dp = profile_from_dossier(d.read_text(encoding="utf-8"), slug)
            probs += [f"{DOSSIERS}/{slug}.md: {p}" for p in dp]
            if not pf.is_file():
                probs.append(f"{PROFILES}/{slug}.json: missing for an existing dossier (python3 tools/committee.py profile {slug})")
            elif prof is not None:
                try:
                    saved = json.loads(pf.read_text(encoding="utf-8"))
                except ValueError as e:
                    probs.append(f"{PROFILES}/{slug}.json: not valid JSON ({e}); regenerate with python3 tools/committee.py profile {slug}")
                else:
                    if saved != prof:
                        probs.append(f"{PROFILES}/{slug}.json: out of date with the dossier's stub (python3 tools/committee.py profile {slug})")
        elif pf.is_file():
            probs.append(f"{PROFILES}/{slug}.json: has no dossier")
    known = set(SLUGS)
    for folder, ext in ((DOSSIERS, ".md"), (PROFILES, ".json"), (PROMPTS, ".md")):
        if (root / folder).is_dir():
            for f in sorted((root / folder).iterdir()):
                if f.name in ("README.md", "universal.md"):
                    continue
                if f.suffix != ext or f.stem not in known:
                    probs.append(f"{folder}/{f.name}: not a seat")
    return probs


def fill(root: Path, slug: str) -> str:
    seat = next((s for s in load_seats(root) if s["slug"] == slug), None)
    if seat is None:
        raise SystemExit(f"unknown seat {slug!r}; seats: {', '.join(SLUGS)}")
    t = (root / PROMPTS / "universal.md").read_text(encoding="utf-8")
    for key, val in (("TARGET_AUTHOR", seat["display_name"]), ("PRIMARY_LANGUAGE_AND_ERA", seat["language_era"]),
                     ("FOCAL_WORKS_AND_PHASES", seat["focal_works"]), ("CONTRASTING_COMMITTEE_PEER", seat["contrasting_peer"])):
        t, n = re.subn(r"(\*\*" + key + r":\*\*) \[[^\n]*\]", lambda m: m.group(1) + " " + val, t, count=1)
        if n != 1:
            raise SystemExit(f"universal.md: could not fill {key}")
    # the stub's own placeholders: the seat id the profile check requires (Dante is peer_dante, not his surname)
    for old, new in (('"peer_<lastname_slug>"', f'"{seat["operator_id"]}"'), ('"<Author Name>"', f'"{seat["display_name"]}"'),
                     ('"<CONTRASTING_COMMITTEE_PEER>"', f'"{seat["contrasting_peer"]}"')):
        if t.count(old) != 1:
            raise SystemExit(f"universal.md: could not fill {old}")
        t = t.replace(old, new)
    return t


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="file the prompts and seats from the #203 issue text")
    e.add_argument("--body", required=True, type=Path)
    e.add_argument("--comment", required=True, type=Path)
    sub.add_parser("check")
    sub.add_parser("status")
    f = sub.add_parser("fill")
    f.add_argument("slug")
    p = sub.add_parser("profile")
    p.add_argument("slug")
    a = ap.parse_args(argv)

    if a.cmd == "extract":
        files = extract(a.body.read_text(encoding="utf-8"), a.comment.read_text(encoding="utf-8"))
        for rel, content in files.items():
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / rel).write_text(content, encoding="utf-8")
            print(f"wrote {rel}")
        return 0
    if a.cmd == "check":
        probs = run_check(ROOT)
        for x in probs:
            print("COMMITTEE", x)
        print(f"committee: {len(probs)} problem(s)")
        return 1 if probs else 0
    if a.cmd == "status":
        for s in load_seats(ROOT):
            d = (ROOT / DOSSIERS / f"{s['slug']}.md").is_file()
            pf = (ROOT / PROFILES / f"{s['slug']}.json").is_file()
            print(f"{s['slug']:<12} {s['display_name']:<20} vs {s['contrasting_peer']:<20} "
                  f"wave {s.get('suggested_wave') or '-'}  dossier {'yes' if d else 'not run'}  profile {'yes' if pf else '-'}")
        return 0
    if a.cmd == "fill":
        sys.stdout.write(fill(ROOT, a.slug))
        return 0
    if a.cmd == "profile":
        if a.slug not in SLUGS:
            raise SystemExit(f"unknown seat {a.slug!r}")
        d = ROOT / DOSSIERS / f"{a.slug}.md"
        if not d.is_file():
            raise SystemExit(f"{DOSSIERS}/{a.slug}.md: no dossier yet (run the prompt and save its output there)")
        prof, probs = profile_from_dossier(d.read_text(encoding="utf-8"), a.slug)
        if probs:
            for x in probs:
                print("COMMITTEE", x)
            return 1
        out = ROOT / PROFILES / f"{a.slug}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(prof, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {PROFILES}/{a.slug}.json")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
