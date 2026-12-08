#!/usr/bin/env python3
"""Offline drill of the public-build and audit pipeline across incremental releases (JHW #738).

    python3 tools/edition_pipeline_drill.py [--json] [--keep DIR]

Every auditor of the public build exists on its own (asset_graph_check, origin_audit, feed_validate,
image_metadata_audit, public_headers, third_party) and so does the no-drop guard of build_public.py
(--no-drop-against, #720/#726). This drill proves they compose, on synthetic data only, in a temporary
directory, with no network:

  1. A synthetic private repository is written (tests/test_feeds.py's fixture: invented pieces named by
     neutral tokens, 8-pixel images, a dated schedule ledger). release/public.json, the real site and
     any public clone are never read or written.
  2. Release 1 builds [p001]; release 2 builds [p001, p003]; release 3 rebuilds [p003] against the
     second build with the no-drop guard: it must be refused unless p001 is named as an intended removal.
  3. For each build the Coordinates dialog (reader-coords.js shipped, the loupe loaded by the page, no
     private note or unreleased piece's text anywhere in the output) is checked, and every auditor runs
     over the output.
  4. Regressions are injected into a copy of release 2 (a dangling asset, a stray file, a stripped
     header, a feed with an unreleased piece, an image carrying metadata, a third-party origin, an
     undeclared shipped file); each auditor must report its own.

Exit 0 when the clean builds pass every stage and every injected regression is caught; 1 otherwise; 2 when
the drill cannot run. --json prints one deterministic report (no paths, times or hashes of temp files).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import asset_graph_check  # noqa: E402
import build_public  # noqa: E402
import feed_validate  # noqa: E402
import image_metadata_audit  # noqa: E402
import origin_audit  # noqa: E402
import public_headers  # noqa: E402
import third_party  # noqa: E402

RELEASE_1 = ["p001"]
RELEASE_2 = ["p001", "p003"]
RELEASE_3 = ["p003"]
FIXTURE_PIECES = ("p001", "p002", "p003", "p004", "p006", "p007")  # tests/test_post_poem.py ORDER
SHELL = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1">'
    '<title>Fixture Title</title></head><body><canvas id="cv" aria-label="Fixture canvas"></canvas>'
    '<template id="page-img"><img alt="Page {label}"></template>'
    '<script type="module" src="reader-coords.js"></script>'
    '<script>const FILES=["data/j.json","data/cards.json","data/cite.json","data/scans.json","data/search.json",'
    '"img/a/t0.jpg","img/a/k0.jpg"];'
    'const page=id=>`img/p/${id}.jpg`,mid=id=>`img/m/${id}.jpg`,small=id=>`img/i/${id}.jpg`;</script>'
    "</body></html>\n"
)


# reader-coords.js is an ES module: only a type="module" script element (or a dynamic import) loads it
LOADER_RE = re.compile(r"""<script\b(?=[^>]*\btype\s*=\s*["']?module\b)[^>]*\bsrc\s*=\s*["']?(?:\./|/)?reader-coords\.js["'\s>]"""
                       r"""|\bimport\(\s*["'](?:\./|/)?reader-coords\.js["']\s*\)""", re.I)


class DrillError(Exception):
    pass


def make_site(root: Path) -> None:
    """The synthetic private repository: feeds fixture, a page shell that references what the build ships,
    and the reader code and header template (code, not writing) from the real site."""
    import test_feeds  # tests/test_feeds.py, which builds on tests/test_post_poem.py
    test_feeds.make_fixture(root)
    site = root / "site"
    (site / "index.html").write_text(SHELL, encoding="utf-8")
    for name in ("reader-coords.js", "_headers"):
        shutil.copy(ROOT / "site" / name, site / name)
    cards = json.loads((site / "data" / "cards.json").read_text(encoding="utf-8"))
    for pg, entry in cards["pages"].items():
        entry["scan"]["src"] = f"img/i/{pg}.jpg"  # the fixture's placeholder name names no file
    (site / "data" / "cards.json").write_text(json.dumps(cards), encoding="utf-8")


def build(root: Path, out: Path, pieces: list[str]) -> dict:
    return build_public.build(out, pieces, site=root / "site", rename_fonts=False, webp=False)


def no_drop(baseline_ids: list[str], out: Path, allow_remove: list[str]) -> dict:
    """The guard of build_public.py --no-drop-against, as the command applies it."""
    verdict = build_public.no_drop_verdict(baseline_ids, out, allow_remove)
    return {"refused": bool(verdict["unapproved"]), "dropped": verdict["drops"], "unapproved": verdict["unapproved"]}


def files_of(out: Path) -> list[str]:
    return sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())


def coordinates(out: Path, released: list[str]) -> list[str]:
    """Findings about the Coordinates dialog and private text in one build."""
    problems = []
    if not (out / "reader-coords.js").is_file():
        problems.append("reader-coords.js: missing from the build")
    if not LOADER_RE.search((out / "index.html").read_text(encoding="utf-8")):
        problems.append("index.html: nothing loads reader-coords.js as a module")
    for name in ("notes.json", "notes-layer.mjs"):
        if (out / name).exists():
            problems.append(f"{name}: shipped, but the public build carries no Notes button")
    data = json.loads((out / "data" / "j.json").read_text(encoding="utf-8"))
    if "acceptedReadings" in data:
        problems.append("data/j.json: carries acceptedReadings")
    unreleased = [pid for pid in FIXTURE_PIECES if pid not in released]
    markers = ("SENTINEL-note-",) + tuple(f"{t}-{pid}" for pid in unreleased for t in ("SENTINEL", "mach"))
    ids = [p["id"] for p in data.get("pieces", [])]
    if ids != released:
        problems.append(f"data/j.json: pieces {ids}, the release names {released}")
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        rel = path.relative_to(out).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for marker in markers:
            if marker in text:
                problems.append(f"{rel}: carries private text ({marker}...)")
        for pid in unreleased:
            if f'"{pid}"' in text or f"/{pid}/" in text or f"vf-{pid}" in text:
                problems.append(f"{rel}: names unreleased piece {pid}")
    return problems


def headers(out: Path) -> list[str]:
    problems = []
    html = (out / "index.html").read_text(encoding="utf-8")
    want = public_headers.render(html, scan_tier=(out / "img" / "w").is_dir())
    have = (out / "_headers").read_text(encoding="utf-8") if (out / "_headers").is_file() else None
    if have is None:
        return ["_headers: missing from the build"]
    if "X-Robots-Tag: noindex" not in have:
        problems.append("_headers: no X-Robots-Tag: noindex")
    if "Content-Security-Policy" not in have:
        problems.append("_headers: no Content-Security-Policy")
    if have != want:
        problems.append("_headers: differs from what tools/public_headers.py makes for this index.html")
    return problems


def run_auditors(out: Path, site_root: Path) -> dict:
    """{auditor: [findings]} for one built site, through each tool's library entry point."""
    result = {}
    res = asset_graph_check.audit(out, allow=asset_graph_check.load_allow(), site_root=site_root / "site")
    result["asset_graph_check"] = ([f"dangling {d}" for d in res.dangling] + [f"orphan {o}" for o in res.orphans])
    allow, _ceiling = origin_audit.load_allow()
    _n, found = origin_audit.audit_build(out, origin_audit.site_origin(), allow)
    result["origin_audit"] = list(found)
    _e, _u, found = feed_validate.validate_build(out)
    result["feed_validate"] = list(found)
    _n, found = image_metadata_audit.audit_build(out)
    result["image_metadata_audit"] = list(found)
    result["public_headers"] = headers(out)
    reg = third_party.load_registry()
    found, _owned = third_party.audit(third_party.shipped_files(out), reg)
    # an entry for an asset this synthetic build does not carry is not a finding of this drill
    result["third_party"] = [f"{k} {s}: {m}" for k, s, m in found if k != "stale"]
    return result


def inject(out: Path, kind: str) -> str:
    """Damage a copy of a build in one named way; returns the auditor that must report it."""
    if kind == "dangling-asset":
        (out / "img" / "i" / "pg1.jpg").unlink()
        return "asset_graph_check"
    if kind == "orphan-file":
        (out / "stray.json").write_text("{}\n", encoding="utf-8")
        return "asset_graph_check"
    if kind == "third-party-origin":
        page = out / "index.html"
        page.write_text(page.read_text(encoding="utf-8").replace(
            "</body>", '<script src="https://cdn.example.invalid/x.js"></script></body>'), encoding="utf-8")
        return "origin_audit"
    if kind == "feed-unreleased-piece":
        feed = out / "feed.xml"
        feed.write_text(feed.read_text(encoding="utf-8").replace("p001", "p002"), encoding="utf-8")
        return "feed_validate"
    if kind == "image-metadata":
        jpg = out / "img" / "p" / "pg3.jpg"
        data = jpg.read_bytes()
        comment = b"\xff\xfe\x00\x0bnote-here\x00"
        jpg.write_bytes(data[:2] + comment + data[2:])
        return "image_metadata_audit"
    if kind == "header-stripped":
        (out / "_headers").write_text("/*\n  X-Frame-Options: DENY\n", encoding="utf-8")
        return "public_headers"
    if kind == "coordinates-loader-removed":
        page = out / "index.html"
        page.write_text(page.read_text(encoding="utf-8").replace('<script type="module" src="reader-coords.js"></script>', ""), encoding="utf-8")
        return "coordinates"
    if kind == "unreleased-text":
        (out / "data" / "extra.txt").write_text("SENTINEL-p003-0-0-0", encoding="utf-8")
        return "coordinates"
    if kind == "undeclared-file":
        (out / "extra.woff2").write_bytes(b"not-from-this-repository")
        return "third_party"
    raise DrillError(f"unknown injection {kind}")


INJECTIONS = ("dangling-asset", "orphan-file", "third-party-origin", "feed-unreleased-piece",
              "image-metadata", "header-stripped", "undeclared-file", "coordinates-loader-removed", "unreleased-text")


def drill(tmp: Path) -> dict:
    root = tmp / "private"
    make_site(root)
    report = {"releases": [], "no_drop": {}, "injections": {}}
    outs = {}
    for name, pieces in (("release-1", RELEASE_1), ("release-2", RELEASE_2)):
        out = tmp / name
        build(root, out, pieces)
        outs[name] = out
        findings = run_auditors(out, root)
        findings["coordinates"] = coordinates(out, pieces)
        report["releases"].append({"name": name, "pieces": pieces, "files": files_of(out), "findings": findings})

    # upgrade 1 -> 2 keeps every live piece
    report["no_drop"]["upgrade"] = no_drop(build_public.piece_ids_from_site(outs["release-1"], required=True),
                                           outs["release-2"], [])
    # a rebuild without p001 against release 2: refused, then allowed by name
    baseline = build_public.piece_ids_from_site(outs["release-2"], required=True)
    out3 = tmp / "release-3"
    build(root, out3, RELEASE_3)
    report["no_drop"]["withdrawal"] = no_drop(baseline, out3, [])
    report["no_drop"]["withdrawal_allowed"] = no_drop(baseline, out3, ["p001"])

    # injected regressions, each into its own copy of release 2
    for kind in INJECTIONS:
        bad = tmp / ("bad-" + kind)
        shutil.copytree(outs["release-1" if kind == "unreleased-text" else "release-2"], bad)
        auditor = inject(bad, kind)
        # unreleased-text is judged against release 1, where p003 is not released
        found = (coordinates(bad, RELEASE_1) if kind == "unreleased-text" else
                 coordinates(bad, RELEASE_2) if auditor == "coordinates" else run_auditors(bad, root)[auditor])
        report["injections"][kind] = {"auditor": auditor, "caught": bool(found), "findings": len(found)}
    return report


def verdict(report: dict) -> list[str]:
    """The drill's own failures, from its report."""
    bad = []
    for rel in report["releases"]:
        for auditor, found in sorted(rel["findings"].items()):
            for f in found:
                bad.append(f"{rel['name']}: {auditor}: {f}")
    nd = report["no_drop"]
    if nd["upgrade"]["refused"] or nd["upgrade"]["dropped"]:
        bad.append("no-drop: the upgrade from one piece to two was refused or dropped a piece")
    if not nd["withdrawal"]["refused"] or nd["withdrawal"]["unapproved"] != ["p001"]:
        bad.append("no-drop: a rebuild without p001 was not refused")
    if nd["withdrawal_allowed"]["refused"] or nd["withdrawal_allowed"]["dropped"] != ["p001"]:
        bad.append("no-drop: naming p001 as a removal did not permit it")
    for kind, row in sorted(report["injections"].items()):
        if not row["caught"]:
            bad.append(f"injection {kind}: {row['auditor']} did not report it")
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--keep", metavar="DIR", help="build in DIR (must not exist) and keep it, instead of a temp folder")
    a = ap.parse_args(argv)
    if a.keep:
        tmp, own = Path(a.keep), False
        if tmp.exists():
            print(f"edition-drill: {tmp} exists; give a new folder")
            return 2
        tmp.mkdir(parents=True)
    else:
        tmp, own = Path(tempfile.mkdtemp(prefix="jhw-edition-drill-")), True
    try:
        report = drill(tmp)
    except (DrillError, OSError, ValueError, RuntimeError, ImportError) as e:
        print(f"edition-drill: could not run: {e}")
        return 2
    finally:
        if own:
            shutil.rmtree(tmp, ignore_errors=True)
    failures = verdict(report)
    report["failures"] = failures
    report["ok"] = not failures
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        for rel in report["releases"]:
            n = sum(len(v) for v in rel["findings"].values())
            print(f"edition-drill: {rel['name']} {rel['pieces']}: {len(rel['files'])} file(s), {n} finding(s)")
        for name, row in report["no_drop"].items():
            print(f"edition-drill: no-drop {name}: " + ("refused" if row["refused"] else "kept") + f", dropped {row['dropped'] or 'none'}")
        for kind, row in report["injections"].items():
            print(f"edition-drill: injected {kind}: " + (f"caught by {row['auditor']}" if row["caught"] else f"MISSED by {row['auditor']}"))
        for f in failures:
            print("EDITION-DRILL " + f)
        print("edition-drill: " + ("ok" if not failures else f"FAIL ({len(failures)})"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
