#!/usr/bin/env python3
"""Check the author's Instagram profile text against the platform's limits; never write it (#454).

The author writes the profile Name, Bio and Links himself (docs/decisions.md, 2026-12-01, #253).
This tool reads his file, release/profile/profile.json (made from
release/profile/profile.template.json), and reports facts about it: the length of each field
against Instagram's limit, the number of links, whether each link is a well-formed address and
which address form it is, and whether the public-content guard (tools/public_guard.py) passes on
the file. It never rewrites, suggests or scores wording, and it reads nothing from the network.

    python3 tools/profile_check.py                 # release/profile/profile.json
    python3 tools/profile_check.py FILE            # another file of the same schema
    python3 tools/profile_check.py --json OUT      # also write the report as JSON

Without the file it prints "no profile text yet" and exits 0. Each check prints one line,
`<check> PASS|FAIL|EMPTY  <fact>`; a field left null is EMPTY, never a failure.

Limits (LIMITS below; sources and their kind in docs/profile.md): name and username 30
characters, bio 150 characters, 5 links. A length is counted in UTF-16 code units, as a phone's
text field counts it (an emoji outside the Basic Multilingual Plane counts 2), which is never
less than the count of code points; both are reported.

Exit status: 0 no limit breach and the guard passes; 1 a limit breach or a guard finding;
2 the file cannot be read or is not the profile schema.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

SCHEMA = "versforms.profile.v1"
RESULT_SCHEMA = "versforms.profile-check.v1"
DEFAULT_FILE = ROOT / "release" / "profile" / "profile.json"
TEMPLATE = ROOT / "release" / "profile" / "profile.template.json"
NO_PROFILE = "no profile text yet"
FIELDS = ("name", "username", "bio", "links")

# Each limit with where it comes from. "primary": Meta's own documentation; "secondary": only
# third-party sources state it (no Meta page found that states it). docs/profile.md has the links.
LIMITS = {
    "name": {"max": 30, "source": "secondary"},
    "username": {"max": 30, "source": "secondary"},
    "bio": {"max": 150, "source": "secondary"},
    "links": {"max": 5, "source": "primary"},
}
USERNAME_RE = re.compile(r"\A[A-Za-z0-9._]+\Z")
LINKS_INDEX_PATH = "/links/"


class ProfileError(ValueError):
    """The file cannot be read as a profile."""


def utf16_len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def base_url() -> str:
    import feeds
    return feeds.BASE_URL.rstrip("/")


def link_form(url: str, base: str) -> str | None:
    """Which address form a link is, or None when it is not a well-formed http(s) address."""
    if not isinstance(url, str) or url != url.strip() or re.search(r"\s", url):
        return None
    try:
        u = urlparse(url)
        host = u.hostname
        u.port
    except ValueError:
        return None
    if u.scheme not in ("http", "https") or not host or "." not in host:
        return None
    if url.rstrip("/") + "/" == base + LINKS_INDEX_PATH:
        return "link-in-bio index (tools/short_links.py)"
    if url.startswith(base + "/"):
        return "the public site"
    return "an address he entered"


def load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ProfileError(f"cannot read {path.name}: {e}")
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ProfileError(f"{path.name}: schema is not {SCHEMA}")
    unknown = sorted(set(data) - {"schema", "is_template", "_doc", *FIELDS})
    if unknown:
        raise ProfileError(f"{path.name}: unknown field(s) {', '.join(unknown)}")
    for f in FIELDS:
        slot = data.get(f)
        if not isinstance(slot, dict) or "value" not in slot or set(slot) - {"_doc", "value"}:
            raise ProfileError(f"{path.name}: {f} is not {{\"_doc\": ..., \"value\": ...}}")
    for f in ("name", "username", "bio"):
        if data[f]["value"] is not None and not isinstance(data[f]["value"], str):
            raise ProfileError(f"{path.name}: {f}.value is not text or null")
    links = data["links"]["value"]
    if links is not None:
        if not isinstance(links, list):
            raise ProfileError(f"{path.name}: links.value is not a list")
        for i, ln in enumerate(links):
            if not isinstance(ln, dict) or set(ln) - {"url", "label"} or "url" not in ln:
                raise ProfileError(f"{path.name}: links.value[{i}] is not {{\"url\": ..., \"label\": ...}}")
            if ln.get("label") is not None and not isinstance(ln["label"], str):
                raise ProfileError(f"{path.name}: links.value[{i}].label is not text or null")
    return data


def text_check(field: str, value) -> dict:
    lim = LIMITS[field]["max"]
    if value is None or value == "":
        return {"check": field, "result": "EMPTY", "detail": f"no {field} yet (limit {lim})"}
    n16, ncp = utf16_len(value), len(value)
    ok = n16 <= lim
    detail = f"{n16} of {lim} characters" + (f" ({ncp} code points)" if ncp != n16 else "")
    if field == "username" and not USERNAME_RE.fullmatch(value):
        ok = False
        detail += "; holds a character other than letters, numbers, periods and underscores"
    return {"check": field, "result": "PASS" if ok else "FAIL", "detail": detail}


def link_checks(links, base: str) -> list[dict]:
    lim = LIMITS["links"]["max"]
    links = links or []
    out = [{"check": "links", "result": ("EMPTY" if not links else "PASS" if len(links) <= lim else "FAIL"),
            "detail": f"{len(links)} of {lim} links"}]
    for i, ln in enumerate(links, 1):
        form = link_form(ln.get("url"), base)
        label = ln.get("label")
        label_fact = "no label" if not label else f"label {utf16_len(label)} characters"
        out.append({"check": f"link {i}", "result": "PASS" if form else "FAIL",
                    "detail": (form if form else "not a well-formed http(s) address") + f"; {label_fact}"})
    return out


def guard_checks(path: Path, root: Path, data: dict | None = None) -> list[dict]:
    """tools/public_guard.py's text rules on every line of the file and decoded profile values: no local
    path, no private field, no unreleased or flagged poem line, no personal name outside the recorded credit."""
    import public_guard as pg
    try:
        corpus = pg.Corpus(root)
        credit = pg.recorded_credit(root)
    except pg.Stop as e:
        return [{"check": "guard", "result": "FAIL", "detail": f"the guard cannot run: {e}"}]
    findings = []
    raw_text = path.read_text(encoding="utf-8")
    for n, line in enumerate(raw_text.splitlines(), 1):
        if line.strip():
            findings += pg.check_text_line(f"{path.name}:{n}", line, corpus=corpus, credit=credit,
                                           base_paths=set(), json_file=True, text_home=False)
    if data is None:
        try:
            data = json.loads(raw_text)
        except ValueError:
            data = None
    if isinstance(data, dict):
        decoded: list[tuple[str, object]] = [
            (f, (data.get(f) or {}).get("value") if isinstance(data.get(f), dict) else None)
            for f in ("name", "username", "bio")
        ]
        links = (data.get("links") or {}).get("value") if isinstance(data.get("links"), dict) else None
        if isinstance(links, list):
            for i, ln in enumerate(links, 1):
                if isinstance(ln, dict):
                    decoded.append((f"link {i}.url", ln.get("url")))
                    decoded.append((f"link {i}.label", ln.get("label")))
        for label, text in decoded:
            if isinstance(text, str) and text.strip():
                findings += pg.check_text_line(f"{path.name}:{label}", text, corpus=corpus, credit=credit,
                                               base_paths=set(), json_file=False, text_home=False)
    if not findings:
        return [{"check": "guard", "result": "PASS", "detail": "tools/public_guard.py text rules: no finding"}]
    return [{"check": "guard", "result": "FAIL", "detail": f"{where}: {rule}: {msg}"}
            for where, rule, msg in sorted(set(findings))]


def evaluate(path: Path, root: Path = ROOT) -> dict:
    """The report for one profile file. Raises ProfileError when it cannot be read."""
    data = load(path)
    base = base_url()
    rows = [text_check(f, data[f]["value"]) for f in ("name", "username", "bio")]
    rows += link_checks(data["links"]["value"], base)
    rows += guard_checks(path, root, data)
    return {
        "schema": RESULT_SCHEMA,
        "file": path.name,
        "is_template": data.get("is_template") is not False,
        "limits": LIMITS,
        "checks": rows,
        "ok": not any(r["result"] == "FAIL" for r in rows),
    }


def run_check(root: Path = ROOT, path: Path | None = None) -> tuple[list[str], list[str]]:
    """(problems, notes) for tools/check.py: problems are limit breaches, guard findings or an
    unreadable file; notes are the report's other lines."""
    path = path or root / "release" / "profile" / "profile.json"
    if not path.exists():
        return [], [NO_PROFILE]
    try:
        rep = evaluate(path, root)
    except ProfileError as e:
        return [str(e)], []
    problems = [f"{r['check']}: {r['detail']}" for r in rep["checks"] if r["result"] == "FAIL"]
    notes = [f"{r['check']} {r['result']}  {r['detail']}" for r in rep["checks"] if r["result"] != "FAIL"]
    return problems, notes


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("file", nargs="?", type=Path, default=DEFAULT_FILE)
    ap.add_argument("--json", type=Path, help="also write the report here")
    a = ap.parse_args(argv)
    if not a.file.exists():
        print(NO_PROFILE)
        return 0
    try:
        rep = evaluate(a.file)
    except ProfileError as e:
        print(e, file=sys.stderr)
        return 2
    if rep["is_template"]:
        print(f"{a.file.name}: is_template is not false (still the template)")
    for r in rep["checks"]:
        print(f"{r['check']} {r['result']}  {r['detail']}")
    print("profile: " + ("pass" if rep["ok"] else "fail"))
    if a.json:
        a.json.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
