#!/usr/bin/env python3
"""Third-party notices: every third-party file the public site ships, with source and licence (issue #693).

    python3 tools/third_party.py                 # build the public site to a temp directory and audit it; exit 1 on a finding
    python3 tools/third_party.py --registry-only # check the registry and the generated files only (no build)
    python3 tools/third_party.py --write         # rewrite docs/third-party.md (after an intended registry change)
    python3 tools/third_party.py --release FILE  # audit a build of this release list (default: release/third-party-release.json plus release/public.json)
    python3 tools/third_party.py --site DIR      # audit an already built directory instead of building one

The registry `release/third-party.json` holds
  * `first_party`: glob patterns (relative to the site root; `*` stays inside one folder, `**` crosses folders, so a newly added file in a new folder is not approved by an extension pattern) for files that are
    the author's own work. Which licence covers the author's own work is the author's decision and is not
    recorded here;
  * `entries`: one per third-party asset: `id`, `name`, `version`, `source` (URL or repository path),
    `license` (an SPDX identifier, or the word `unknown`), `paths` (glob patterns for where it lands in
    the public site), `kind` (font, script, icon, image, wasm, other), `requires_attribution` (true or
    false) and optionally `notice_file` (a repository path to the licence text), `notes`.
An entry whose licence is `unknown` is recorded as it is, never guessed, and is listed under "Waiting on
the author" in docs/third-party.md.

Audit (a build of the public site into a temp directory, every shipped file hashed):
  * a shipped file that is neither first-party nor in an entry's paths fails (`undeclared`);
  * a file matched by an entry is listed as that entry's file; a file matched by both lists fails (`ambiguous`);
  * an entry that matches no shipped file fails (`stale`);
  * an entry with no name, version, source or licence, a licence that is neither an SPDX-shaped identifier
    nor `unknown`, or no paths fails (`incomplete`).
`--registry-only` runs the registry rules that need no build, and checks that docs/third-party.md is current.

Outputs: docs/third-party.md (generated, like docs/tools.md) and, when an entry that requires attribution
exists, THIRD_PARTY_NOTICES.txt, which tools/build_public.py copies into the site root (notices_text()).
With no such entry no notices file is written and the site root has none.

Exit codes: 0 fine; 1 a finding or a stale generated page; 2 the registry or the build cannot be read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = "release/third-party.json"
FIXTURE_RELEASE = "release/third-party-release.json"
DOC = "docs/third-party.md"
NOTICES = "THIRD_PARTY_NOTICES.txt"
KINDS = ("font", "script", "icon", "image", "wasm", "other")
SPDX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+-]*(?: (?:AND|OR|WITH) [A-Za-z0-9][A-Za-z0-9.+-]*)*$")
UNKNOWN = "unknown"


class Stop(Exception):
    pass


def load_registry(root=ROOT):
    path = Path(root) / REGISTRY
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read {REGISTRY}: {e}")
    if not isinstance(doc, dict) or not isinstance(doc.get("first_party"), list) or not isinstance(doc.get("entries"), list):
        raise Stop(f"{REGISTRY}: not a registry (first_party list, entries list)")
    if not all(isinstance(g, str) and g for g in doc["first_party"]):
        raise Stop(f"{REGISTRY}: first_party holds only non-empty pattern strings")
    if not all(isinstance(e, dict) for e in doc["entries"]):
        raise Stop(f"{REGISTRY}: every entry is an object")
    return doc


def _regex(pattern):
    """A glob where `*` stays within one path segment, `**` crosses segments, `?` is one character."""
    out, i = [], 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        out.append("[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.compile("".join(out) + r"\Z")


def matches(rel, patterns):
    return any(_regex(p).match(rel) for p in patterns)


def entry_problems(reg):
    """Rules on the registry alone -> [(kind, subject, message)]."""
    out, seen = [], set()
    for i, e in enumerate(reg["entries"]):
        eid = e.get("id") if isinstance(e.get("id"), str) and e.get("id") else f"#{i}"
        if eid in seen:
            out.append(("incomplete", eid, "duplicate id"))
        seen.add(eid)
        for key in ("name", "version", "source", "license"):
            if not isinstance(e.get(key), str) or not e[key].strip():
                out.append(("incomplete", eid, f"no {key}"))
        lic = e.get("license")
        if isinstance(lic, str) and lic.strip() and lic != UNKNOWN and not SPDX.match(lic):
            out.append(("incomplete", eid, f"licence {lic!r} is neither an SPDX identifier nor 'unknown'"))
        paths = e.get("paths")
        if not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p for p in paths):
            out.append(("incomplete", eid, "no paths"))
        if e.get("kind") not in KINDS:
            out.append(("incomplete", eid, f"kind is one of {', '.join(KINDS)}"))
        if not isinstance(e.get("requires_attribution"), bool):
            out.append(("incomplete", eid, "requires_attribution is true or false"))
    return out


def shipped_files(out):
    """-> {relative posix path: sha256 hex} for every regular file below `out`."""
    out = Path(out)
    files = {}
    for p in sorted(out.rglob("*")):
        if p.is_file() and not p.is_symlink():
            files[p.relative_to(out).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return files


def audit(files, reg):
    """-> (problems [(kind, subject, message)], per-entry shipped files {id: [paths]})."""
    problems = entry_problems(reg)
    first = list(reg["first_party"]) + [NOTICES]
    owned = {}
    for e in reg["entries"]:
        paths = e.get("paths") if isinstance(e.get("paths"), list) else []
        owned[e.get("id") or "?"] = sorted(f for f in files if matches(f, paths))
    for rel in sorted(files):
        mine = matches(rel, first)
        theirs = [eid for eid, fs in owned.items() if rel in fs]
        if mine and theirs:
            problems.append(("ambiguous", rel, f"first-party pattern and entry {', '.join(theirs)}"))
        elif len(theirs) > 1:
            problems.append(("ambiguous", rel, f"entries {', '.join(theirs)}"))
        elif not mine and not theirs:
            problems.append(("undeclared", rel, "shipped, neither first-party nor in the registry"))
    for e in reg["entries"]:
        eid = e.get("id") or "?"
        if not owned.get(eid) and isinstance(e.get("paths"), list) and e["paths"]:
            problems.append(("stale", eid, "ships nothing in this build"))
    return problems, owned


def waiting(reg):
    return [e for e in reg["entries"] if e.get("license") == UNKNOWN]


def notices_text(reg, root=ROOT):
    """The text of THIRD_PARTY_NOTICES.txt, or None when no entry requires attribution."""
    need = [e for e in reg["entries"] if e.get("requires_attribution") is True]
    if not need:
        return None
    parts = ["Third-party notices for files shipped with this site.\n"]
    for e in need:
        parts.append(f"\n{e['name']} {e['version']}\nSource: {e['source']}\nLicence: {e['license']}\n")
        nf = e.get("notice_file")
        if nf:
            try:
                text = (Path(root) / nf).read_text(encoding="utf-8").strip()
            except OSError as ex:
                raise Stop(f"{e.get('id')}: notice_file {nf} cannot be read: {ex}")
            parts.append("\n" + text + "\n")
    return "".join(parts)


def render_doc(reg, owned=None):
    lines = ["# Third-party notices", "",
             "Generated by `python3 tools/third_party.py --write` from `release/third-party.json` (issue #693). Do not edit by hand.",
             "",
             "Every file the public site ships is either the author's own work (a first-party pattern) or listed here with its",
             "source and licence. The licence of the author's own work is the author's decision and is not recorded.", "",
             "## First-party patterns", ""]
    lines += [f"- `{g}`" for g in reg["first_party"]] or ["- none"]
    lines += ["", "## Third-party entries", ""]
    if not reg["entries"]:
        lines.append("None: the public build ships no third-party file.")
    else:
        lines += ["| Id | Name | Version | Source | Licence | Kind | Attribution | Lands at |", "|---|---|---|---|---|---|---|---|"]
        for e in reg["entries"]:
            lines.append("| {id} | {name} | {version} | {source} | {license} | {kind} | {att} | {paths} |".format(
                id=e.get("id", ""), name=e.get("name", ""), version=e.get("version", ""), source=e.get("source", ""),
                license=e.get("license", ""), kind=e.get("kind", ""),
                att="required" if e.get("requires_attribution") else "not required",
                paths=", ".join(f"`{p}`" for p in e.get("paths", []))))
    lines += ["", "## Waiting on the author", ""]
    w = waiting(reg)
    if w:
        lines.append("The licence of these entries is not known. It is recorded as `unknown` and has not been guessed.")
        lines.append("")
        lines += [f"- `{e.get('id')}` ({e.get('name')} {e.get('version')}): {e.get('source')}" for e in w]
    else:
        lines.append("Nothing: every entry has a licence.")
    lines += ["", "## Notices file", ""]
    lines.append(f"`{NOTICES}` is copied into the site root by `tools/build_public.py` when at least one entry requires attribution: "
                 + ("yes, " + ", ".join(f"`{e['id']}`" for e in reg["entries"] if e.get("requires_attribution") is True) + "."
                    if any(e.get("requires_attribution") is True for e in reg["entries"]) else "no entry does, so the site root has none."))
    return "\n".join(lines) + "\n"


def release_pieces(root, release=None):
    paths = [Path(release)] if release else [Path(root) / FIXTURE_RELEASE, Path(root) / "release" / "public.json"]
    pieces = []
    for p in paths:
        try:
            pieces += json.loads(p.read_text(encoding="utf-8")).get("pieces", [])
        except (OSError, ValueError) as e:
            raise Stop(f"cannot read release list {p}: {e}")
    return list(dict.fromkeys(pieces))


def build_to(out, root, release=None):
    sys.path.insert(0, str(Path(root) / "tools"))
    import build_public
    try:
        build_public.build(out, release_pieces(root, release), webp=False, rename_fonts=False)
    except SystemExit as e:
        raise Stop(f"the build stopped: {e}")


def run_registry_check(root=ROOT):
    """The checks that need no build -> problem lines (used by tools/check.py)."""
    try:
        reg = load_registry(root)
    except Stop as e:
        return [f"THIRD-PARTY  {e}"]
    out = [f"THIRD-PARTY  {k} {s}: {m}" for k, s, m in entry_problems(reg)]
    doc = Path(root) / DOC
    if not doc.is_file() or doc.read_text(encoding="utf-8") != render_doc(reg):
        out.append(f"THIRD-PARTY  {DOC} is stale; run python3 tools/third_party.py --write")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--registry-only", action="store_true")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--release", metavar="FILE")
    ap.add_argument("--site", type=Path, metavar="DIR")
    a = ap.parse_args(argv)
    root = a.root
    try:
        reg = load_registry(root)
        if a.write:
            (root / DOC).write_text(render_doc(reg), encoding="utf-8")
            print(f"wrote {DOC}")
        if a.registry_only or a.write:
            probs = run_registry_check(root) if a.registry_only else [f"THIRD-PARTY  {k} {s}: {m}" for k, s, m in entry_problems(reg)]
            for p in probs:
                print(p)
            print(f"third party: {len(probs)} problem(s)")
            return 1 if probs else 0
        if a.site:
            files = shipped_files(a.site)
        else:
            with tempfile.TemporaryDirectory() as tmp:
                build_to(tmp, root, a.release)
                files = shipped_files(tmp)
    except Stop as e:
        print(f"third party: {e}", file=sys.stderr)
        return 2
    problems, owned = audit(files, reg)
    for kind, subject, msg in problems:
        print(f"{kind.upper():10} {subject}: {msg}")
    print(f"third party: {len(files)} shipped file(s), {sum(len(v) for v in owned.values())} from the registry, {len(problems)} finding(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
