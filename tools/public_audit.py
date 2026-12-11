#!/usr/bin/env python3
"""Audit what a reader sees: the public site and the facsimile post packages.

    python3 tools/public_audit.py --db EXPORT --site BUILT_DIR [--posts POSTS_ROOT] [--out REPORT] [--json FILE]
    python3 tools/public_audit.py --db EXPORT --url https://versforms.pages.dev --workdir DIR \\
        [--posts POSTS_ROOT] [--out REPORT]

The author's rule: nothing a reader sees may be AI-written creative or interpretive text;
the transcription is the author's reading and the card, caption and alt text come only
from the record. This tool checks that, read-only, and reports. It never corrects a line,
never changes a review, a release list or a public file, and never prints poem text: lines
are named by id (page-block-line) and counted.

Public site (a build directory, or the live site fetched with --url: index.html and
data/j.json only):
  * every published line is compared with the reading this repository would publish now:
      author      the author's reading (a 'corrected' review's text, a 'confirmed' line,
                  or an accepted reading in site/data/j.json)
      superseded  the author has a reading for the line, but the site shows another one
                  (the machine line or an older reading): the site is behind the record
      unreviewed  the site shows the machine line and the author has not reviewed it
                  (or the review was made against a different machine line)
      differs     the site shows text that is none of these
      withheld    a quotation block (kept withheld, not compared)
  * blocks whose line count differs from the repository are reported as layout findings;
  * a quotation block must publish its withheld placeholder unchanged;
  * a version that carries its own text (typeset or composite) is reported, not compared;
  * page reading notes (the 'u' lists) must be absent;
  * prov.verified against the line results (the info panel's "checked by the author" line);
  * every image alt in index.html is one of the uniform templates (Page, Spread, Photograph),
    and the info panel does not print an empty source link once prov.repo/commit/path are removed;
  * the pieces the site carries against release/public.json;
  * reader-visible strings (title, aria labels, alt text, font names, info panel) are listed
    for the author with post_poem.audit_strings, the same list a post dry run prints.
Facsimile packages (--posts, every vf-NNNN folder below it except _superseded):
  * each file's sha256 against manifest.json (nothing edited after the build), no stray files;
  * no file names the music project, a different work (#4; facsimile_post.names_music_project);
  * card.json carries exactly facsimile_post.CARD_FIELDS, in order, then the computed `record`,
    which must match schemas/card-record.schema.json (every field with its provenance);
  * caption.txt is the card rendered from card.json plus tags.txt;
  * tags.txt is the five tags derived from the record (facsimile_post.tags_for, #253); alt.txt is the machine template filled from card.json;
  * gate.txt has four PASS lines;
  * limits.txt has a PASS line for every platform limit (facsimile_gate.LIMIT_NAMES), and the
    limits re-checked from the files now (facsimile_post.package_limits) still pass.

--json FILE also writes the result as JSON (url, exit, counts, findings; ids and counts only, never
poem text), which tools/public_audit_issue.py reads for the scheduled audit.

Exit codes: 0 no findings; 2 findings (listed in the report); 3 the inputs cannot be read;
64 usage error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import card_fields  # noqa: E402
import post_poem  # noqa: E402

EXIT_OK, EXIT_FINDINGS, EXIT_STOP, EXIT_USAGE = 0, 2, 3, 64
STATUSES = ("author", "superseded", "unreviewed", "differs", "withheld")
PACKAGE_RE = re.compile(r"^vf-\d{4}$")
GATE_RE = re.compile(r"^([1-4]) (\w+)\s+(PASS|FAIL)\b")
LIMITS_RE = re.compile(r"^(\d+) (\w+)\s+(PASS|FAIL)\b")
# the reader's image alt templates: "Page <label>", "Spread, page <label>", "Photograph, version <n>"
# each template is one fixed word part and exactly one interpolation of a known form (no literal text after it)
ALT_RE = re.compile(r"^(?:(?:Page|Spread, page) \$\{esc\(label\([\w.]+\)\)\}"
                    r"|Photograph, version \$\{\([\w.\[\]]+ \?\? 0\) \+ 1\})$")
# alt set from script (image.alt = ...): the same fixed wording, then one parenthesised number
ALT_JS_RE = re.compile(r"""^'(?:Page|Spread, page|Photograph, version) '\s*\+\s*\([\w.()\[\]]+\s*\+\s*1\)$""")


class Stop(Exception):
    """Inputs that cannot be read."""


# ------------------------------------------------------------------ lines

def author_reading(page_id, bi, li, current, block, reviews, accepted):
    """-> (the reading the repository would publish as the author's, basis) or (None, basis).

    The order is build_public's and post_poem's: a 'corrected' review made against the current
    machine line wins, then an accepted reading, then a 'confirmed' review makes the machine line
    the author's. A review whose 'original' is not the current line is stale and does not count."""
    rid = f"{page_id}-{bi}-{li}"
    ids = block.get("lineIds")
    line_id = ids[li] if isinstance(ids, list) and li < len(ids) and isinstance(ids[li], str) else rid
    doc = reviews.get(rid)
    stale = isinstance(doc, dict) and doc.get("original") != current
    live = isinstance(doc, dict) and not stale
    if live and doc.get("status") == "corrected" and isinstance(doc.get("text"), str):
        return doc["text"], "corrected"
    if line_id in accepted and isinstance(accepted[line_id], str):
        return accepted[line_id], "accepted"
    if live and doc.get("status") == "confirmed":
        return current, "confirmed"
    return None, "stale" if stale else "unreviewed"


def classify(public, current, reading):
    if reading is not None and public == reading:
        return "author"
    if reading is not None and public == current:
        return "superseded"
    if reading is None and public == current:
        return "unreviewed"
    return "differs"


def audit_lines(pub_pages, repo_pages, reviews, accepted):
    """-> (rows [(line id, status)], findings [str]). No line text leaves this function."""
    rows, findings = [], []
    for pg in pub_pages:
        pid = pg.get("id")
        repo = repo_pages.get(pid)
        if repo is None:
            findings.append(f"page {pid}: on the site but not in this repository's site/data/j.json")
            continue
        pb, rb = pg.get("B") or [], repo.get("B") or []
        if len(pb) != len(rb):
            findings.append(f"page {pid}: the site has {len(pb)} blocks, the repository {len(rb)}")
            continue
        for bi, (b, r) in enumerate(zip(pb, rb)):
            lines = b.get("L") or []
            if not lines:
                continue  # not published on this page
            if (b.get("t") == 4) != (r.get("t") == 4):
                findings.append(f"block {pid}-{bi}: quotation (withheld) type differs between the site and the repository")
                continue
            if r.get("t") == 4:
                # a withheld quotation block publishes its placeholder unchanged, never other text
                same = lines == (r.get("L") or [])
                rows.extend((f"{pid}-{bi}-{li}", "withheld" if same else "differs") for li in range(len(lines)))
                continue
            if len(lines) != len(r.get("L") or []):
                findings.append(f"block {pid}-{bi}: the site has {len(lines)} lines, the repository {len(r.get('L') or [])}")
                continue
            for li, (text, current) in enumerate(zip(lines, r["L"])):
                reading, _ = author_reading(pid, bi, li, current, r, reviews, accepted)
                rows.append((f"{pid}-{bi}-{li}", classify(text, current, reading)))
    return rows, findings


# ------------------------------------------------------------------ site

def fetch_site(url, workdir):
    """Download the live index.html and data/j.json into workdir/site (nothing else is needed)."""
    out = Path(workdir) / "site"
    (out / "data").mkdir(parents=True, exist_ok=True)
    base = url.rstrip("/")
    for rel in ("index.html", "data/j.json"):
        req = urllib.request.Request(f"{base}/{rel}", headers={"User-Agent": "public-audit"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                (out / rel).write_bytes(r.read())
        except OSError as e:
            raise Stop(f"cannot fetch {base}/{rel}: {e}")
    return out


def audit_site(site_dir, src, db, strings=True):
    """-> dict(rows, counts, findings, listed). src is a post_poem.Source of this repository."""
    site_dir = Path(site_dir)
    try:
        pub = json.loads((site_dir / "data" / "j.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Stop(f"cannot read {site_dir}/data/j.json: {e}")
    if not isinstance(pub, dict) or not isinstance(pub.get("pages"), list) or not isinstance(pub.get("pieces"), list):
        raise Stop("data/j.json has no pages and pieces lists")
    accepted = src.j.get("acceptedReadings") or {}
    rows, findings = audit_lines(pub["pages"], src.jpages, db.get("reviews", {}), accepted)
    counts = {s: sum(1 for _, st in rows if st == s) for s in STATUSES}

    for s in ("superseded", "unreviewed", "differs"):
        ids = [lid for lid, st in rows if st == s]
        if ids:
            findings.append(f"{len(ids)} public line(s) {s}: {', '.join(ids[:12])}" + (" ..." if len(ids) > 12 else ""))

    notes = sum(len(p.get("u") or []) for p in pub["pages"])
    flagged = sum(1 for p in pub["pages"] for b in (p.get("B") or []) if "u" in b)
    if notes or flagged:
        findings.append(f"page reading notes on the site: {notes} note(s), {flagged} block flag(s)")

    for pc in pub["pieces"]:
        for v in (pc.get("V") or []) if isinstance(pc, dict) else []:
            if isinstance(v, dict) and any(k in v for k in ("text", "lines")):
                findings.append(f"version {v.get('id')}: carries its own text (a typeset or composite version), which this "
                                "audit does not compare; check it with tools/post_poem.py --dry-run")
    try:
        html = (site_dir / "index.html").read_text(encoding="utf-8")
    except OSError as e:
        raise Stop(f"cannot read {site_dir}/index.html: {e}")
    prov = pub.get("prov") or {}
    plain = post_poem.strip_data_uris(html)
    # alt text is one machine template per kind of image, filled from the record (#207: uniform, from metadata)
    for alt in sorted(set(re.findall(r'\balt="([^"]*)"', plain))):
        if not ALT_RE.match(alt):
            findings.append(f"alt text outside the uniform template: {alt[:80]!r}")
    for alt in sorted(set(m.strip() for m in re.findall(r"\.alt\s*=\s*([^;]+);", plain))):
        if not ALT_JS_RE.match(alt):
            findings.append(f"alt text outside the uniform template: {alt[:80]!r}")
    if not ({"repo", "commit", "path"} & set(prov)) and post_poem.scans_line_unguarded(plain):
        findings.append("info panel prints the scans' source line with an empty link, commit and path "
                        "(the public build removes them; the reader template must omit the empty parts)")
    compared = [st for _, st in rows if st != "withheld"]
    all_author = bool(compared) and all(st == "author" for st in compared)
    if "Machine transcription (" in plain:
        if prov.get("verified") is not True and all_author:
            findings.append("info panel says the transcription is not yet checked by the author, "
                            "but every public line is the author's reading (prov.verified is false)")
        if prov.get("verified") is True and not all_author:
            findings.append("info panel says the transcription is checked by the author, "
                            "but not every public line is the author's reading")

    live = [p.get("id") for p in pub["pieces"]]
    listed = list(src.public)
    if sorted(live) != sorted(listed):
        extra = sorted(set(live) - set(listed))
        missing = sorted(set(listed) - set(live))
        parts = []
        if extra:
            parts.append(f"on the site but not in release/public.json: {', '.join(extra)}")
        if missing:
            parts.append(f"in release/public.json but not on the site: {', '.join(missing)}")
        recorded = post_poem.withdrawn_release_pieces(getattr(src, "release_doc", {}))
        unapproved = [p for p in extra if p not in recorded]
        if unapproved:
            findings.append("release list (the live-piece drop guard in tools/post_poem.py will stop the next post; "
                            "use --withdraw PIECE only for an author-approved removal, or update the author's release list): "
                            + "; ".join(parts))
        else:
            findings.append("release list: " + "; ".join(parts))

    strings_rows = post_poem.audit_strings(site_dir) if strings else []
    return {"rows": rows, "counts": counts, "findings": findings, "strings": strings_rows,
            "pieces": live, "pages": [p.get("id") for p in pub["pages"]]}


# ------------------------------------------------------------------ packages

def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()





def audit_package(d):
    """-> findings for one package folder (an empty list when it is clean)."""
    import facsimile_post as fp  # Pillow; only needed when packages are audited
    d = Path(d)
    out = []
    try:
        man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        files = man["files"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"manifest.json unreadable: {e}"]
    if not isinstance(files, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in files.items()):
        return ["manifest.json: 'files' is not a map of file names to sha256"]
    present = {p.name for p in d.iterdir() if p.is_file()} - {"manifest.json", "POSTED", ".DS_Store"}
    for name in sorted(present - set(files)):
        out.append(f"{name}: not in the manifest")
    for name, digest in sorted(files.items()):
        p = d / name
        if not p.is_file():
            out.append(f"{name}: in the manifest but missing")
        elif _sha(p) != digest:
            out.append(f"{name}: changed since the build (sha256 differs from the manifest)")
    for p in sorted(d.iterdir()):
        if p.is_file() and p.name != ".DS_Store" and fp.names_music_project(p.read_bytes()):
            out.append(f"{p.name}: names the music project, a different work (#4)")
    try:
        rec = json.loads((d / "card.json").read_text(encoding="utf-8"))
        tags = (d / "tags.txt").read_text(encoding="utf-8").split()
        caption = (d / "caption.txt").read_text(encoding="utf-8")
        alt = (d / "alt.txt").read_text(encoding="utf-8").splitlines()
        gate_lines = (d / "gate.txt").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as e:
        return out + [f"package files unreadable: {e}"]

    schema_ok = isinstance(rec, dict) and list(rec) == list(fp.DOMAINS) + ["record"] and all(
        isinstance(rec[dom], dict) and tuple(rec[dom]) == fp.CARD_FIELDS[dom] for dom in fp.DOMAINS)
    if not schema_ok:
        out.append("card.json: fields are not exactly the card's fields (facsimile_post.CARD_FIELDS)")
        return out
    if not all(isinstance(v, str) for dom in fp.DOMAINS for v in rec[dom].values()):
        out.append("card.json: a value is not text")
        return out
    for problem in card_fields.validate(rec["record"]):
        out.append(f"card.json: {problem} (schemas/card-record.schema.json)")
    shown = [f"{dom}.{k}" for dom in fp.DOMAINS for k in fp.CARD_FIELDS[dom]]
    prov = rec["record"].get("card") if isinstance(rec["record"], dict) else None
    if not isinstance(prov, dict) or list(prov) != shown:
        out.append("card.json: record.card does not give the provenance of every displayed field")
    rows = {dom: list(rec[dom].items()) for dom in fp.DOMAINS}
    set_doc = json.loads(fp.SET_FILE.read_text(encoding="utf-8"))
    try:
        want_caption = fp.caption_text(rows, tags, set_doc)
    except (fp.Refused, KeyError, ValueError) as e:
        want_caption = None
        out.append(f"caption.txt: cannot render the card text: {e}")
    if want_caption is not None and caption != want_caption:
        out.append("caption.txt: not the opening line, the card text and the tags")
    try:
        set_tags = fp.tags_for(set_doc, rec)
    except fp.Refused as e:
        set_tags = None
        out.append(f"tags.txt: {e}")
    if set_tags is not None and tags != set_tags:
        out.append("tags.txt: not the tags derived from the record")
    # the card names this repository's scan of the page the manifest says it was built from
    page = man.get("page")
    scan = fp.ROOT / "site" / "img" / "p" / f"{page}.jpg" if isinstance(page, str) and re.fullmatch(r"[\w-]+", page) else None
    if scan is None or not scan.is_file():
        out.append("manifest.json: its page has no scan in this repository")
    elif rec["object"]["fixity"] != "sha256:" + _sha(scan)[:16]:
        out.append("card.json: fixity is not this repository's scan of the page")

    slides = sorted(p.name for p in d.glob(f"{rec['object']['id']}_*.jpg"))
    if len(slides) != 1:
        out.append(f"{len(slides)} slides: expected 1 (one image per page, #253)")
    try:
        expected_alt = fp.post_alt_lines(rows)
    except fp.Refused as e:
        expected_alt = None
        out.append(f"alt.txt: {e}")
    except (KeyError, ValueError, TypeError):
        expected_alt = None
    if expected_alt is None or alt != expected_alt:
        out.append("alt.txt: not the machine template filled from card.json")
    elif len(alt) != len(slides):
        out.append(f"alt.txt: {len(alt)} lines for {len(slides)} slides")

    results = [GATE_RE.match(ln) for ln in gate_lines]
    if len(gate_lines) != 4 or not all(results):
        out.append("gate.txt: not a four-line gate report")
    else:
        for m in results:
            if m.group(3) != "PASS":
                out.append(f"gate.txt: check {m.group(1)} {m.group(2)} FAIL")

    import facsimile_gate as fg
    try:
        limit_lines = (d / "limits.txt").read_text(encoding="utf-8").splitlines()
    except OSError:
        limit_lines = None
    if limit_lines is None:
        out.append("limits.txt: missing (rebuild the package)")
    else:
        ms = [LIMITS_RE.match(ln) for ln in limit_lines]
        if not all(ms) or [m.group(2) for m in ms] != list(fg.LIMIT_NAMES):
            out.append("limits.txt: not the platform-limits report")
        else:
            for m in ms:
                if m.group(3) != "PASS":
                    out.append(f"limits.txt: check {m.group(1)} {m.group(2)} FAIL")
    for f in fg.limits_failures(fp.package_limits(d)):
        out.append(f"limits: {f}")
    return out


def package_dirs(posts_root):
    root = Path(posts_root)
    if not root.is_dir():
        raise Stop(f"posts root is not a directory: {root}")
    found = []
    for p in sorted(root.rglob("vf-*")):
        if p.is_dir() and PACKAGE_RE.match(p.name) and "_superseded" not in p.relative_to(root).parts:
            found.append(p)
    return found


# ------------------------------------------------------------------ report

def render(site, packages, source_label, db_label):
    lines = ["public audit (journal-handwritten-web tools/public_audit.py); no poem text below", ""]
    findings = 0
    if site is not None:
        lines += [f"site: {source_label}", f"export: {db_label}",
                  f"pieces on the site: {', '.join(site['pieces']) or '(none)'}; pages: {', '.join(site['pages']) or '(none)'}",
                  "lines: " + ", ".join(f"{s} {site['counts'][s]}" for s in STATUSES)]
        if site["findings"]:
            lines += [f"FINDING  {f}" for f in site["findings"]]
        else:
            lines.append("no findings on the site")
        findings += len(site["findings"])
        if site["strings"]:
            lines += ["", "reader-visible strings (listed for the author; not judged here):"]
            lines += [f"  {k}: {v[:140]}" for k, v in site["strings"]]
    if packages is not None:
        lines += ["", f"facsimile packages: {len(packages)}"]
        for d, fs in packages:
            posted = " (POSTED)" if (Path(d) / "POSTED").exists() else ""
            if fs:
                lines += [f"FINDING  {Path(d).parent.name}/{Path(d).name}: {f}" for f in fs]
            else:
                lines.append(f"ok       {Path(d).parent.name}/{Path(d).name}{posted}")
            findings += len(fs)
    lines += ["", f"findings: {findings}"]
    return "\n".join(lines) + "\n", findings


def result_json(site, packages, label, code):
    """The machine-readable result: counts, finding messages and package names; no poem text."""
    return {
        "tool": "public_audit",
        "exit": code,
        "url": label,
        "findings": (list(site["findings"]) if site is not None else [])
        + [f"{Path(d).parent.name}/{Path(d).name}: {f}" for d, fs in (packages or []) for f in fs],
        "counts": dict(site["counts"]) if site is not None else {},
        "packages": len(packages) if packages is not None else 0,
    }


def write_json(path, doc):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: error: {message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def parse_args(argv):
    ap = _Parser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site", help="a public build directory (index.html, data/j.json)")
    ap.add_argument("--url", help="the live site's base URL; index.html and data/j.json are fetched into --workdir")
    ap.add_argument("--workdir", help="scratch directory for --url (outside the repository)")
    ap.add_argument("--db", help="Studio export (the author's reviews); required for --site or --url")
    ap.add_argument("--posts", help="facsimile posts root (vf-NNNN folders below it)")
    ap.add_argument("--out", help="write the report here as well as printing it")
    ap.add_argument("--json", help="write the result as JSON (no poem text) to this file")
    ap.add_argument("--source", default=str(ROOT), help=argparse.SUPPRESS)
    ap.add_argument("--no-strings", action="store_true", help="skip the reader-visible string list")
    a = ap.parse_args(argv)
    if a.site and a.url:
        ap.error("give --site or --url, not both")
    if (a.site or a.url) and not a.db:
        ap.error("--db is required to compare the site with the author's reviews")
    if a.url and not a.workdir:
        ap.error("--url needs --workdir")
    if not (a.site or a.url or a.posts):
        ap.error("nothing to audit: give --site, --url or --posts")
    return a


def main(argv=None):
    try:
        a = parse_args(argv if argv is not None else sys.argv[1:])
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else EXIT_USAGE
    site = packages = None
    label = db_label = ""
    try:
        if a.site or a.url:
            src = post_poem.Source(Path(a.source))
            db_root, db = post_poem.load_db_with_root(a.db, piece_ids=set(src.pieces))
            db_label = Path(db_root).name
            site_dir = fetch_site(a.url, a.workdir) if a.url else Path(a.site)
            label = a.url or Path(a.site).name
            site = audit_site(site_dir, src, db, strings=not a.no_strings)
        if a.posts:
            packages = [(d, audit_package(d)) for d in package_dirs(a.posts)]
    except (Stop, post_poem.Stop, OSError, ValueError) as e:
        print(f"STOP  {e}", file=sys.stderr)
        if a.json:
            write_json(a.json, {"tool": "public_audit", "exit": EXIT_STOP, "url": a.url or a.site or "",
                                "error": str(e), "findings": [], "counts": {}, "packages": 0})
        return EXIT_STOP
    text, n = render(site, packages, label, db_label)
    sys.stdout.write(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    code = EXIT_FINDINGS if n else EXIT_OK
    if a.json:
        write_json(a.json, result_json(site, packages, label, code))
    return code


if __name__ == "__main__":
    sys.exit(main())
