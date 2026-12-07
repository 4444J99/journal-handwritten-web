#!/usr/bin/env python3
"""Validate the Atom feed and sitemap of a public build against the format rules (JHW #694).

    python3 tools/feed_validate.py BUILD_DIR [--base-url URL]   # validate BUILD_DIR/feed.xml and sitemap.xml
    python3 tools/feed_validate.py --fixture                    # build a fixture release twice, validate and compare

tools/feeds.py (#281) writes feed.xml and sitemap.xml into every non-empty public build. A broken
feed fails silently in readers and search engines, so every build is checked offline, stdlib only:

  Both files   well-formed XML, strict UTF-8.
  Atom feed    root is {Atom}feed; feed id, title, updated; an author on the feed or on every entry; a
               link rel="self"; every entry has id, title, updated and a link. Ids (feed and entries)
               are absolute http(s) URLs without query or fragment and unique across the file. Every date
               is RFC 3339 with a zone (Z or +hh:mm), a real calendar date and time. The feed's updated
               equals its newest entry's updated (a feed with no entry is exempt). Every link href is
               absolute and under the site origin (--base-url, default feeds.BASE_URL).
  Sitemap      root is {sitemaps.org/schemas/sitemap/0.9}urlset; at most 50,000 URLs and 50 MiB; every
               loc is absolute, under the origin, at most 2,048 characters and unique; lastmod is a W3C
               datetime (YYYY, YYYY-MM, YYYY-MM-DD, or a date with time and zone).
  Resolution   every sitemap loc resolves to a built page: its path to a file (or directory index,
               or .html file) in the build, and a #piece/<piece>/<version> fragment to a piece and
               version in the build's own data/j.json.
  Unreleased   every feed entry (id and link) and sitemap loc names only a piece in data/j.json,
               which is the release list as tools/build_public.py applied it.
  Stability    --fixture builds the fixture release twice; the two feeds must carry identical ids.

Exit 0 clean, 1 findings, 2 could not run.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import feeds  # noqa: E402

ATOM = "{http://www.w3.org/2005/Atom}"
SM_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
SM = "{" + SM_NS + "}"
MAX_URLS = 50_000
MAX_BYTES = 50 * 1024 * 1024
MAX_LOC = 2048
FIXTURE_RELEASE = ROOT / "tests" / "fixtures" / "image-audit-release.json"
RFC3339 = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:\d{2})$")
W3C = re.compile(r"^\d{4}(-\d{2}(-\d{2}(T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2}))?)?)?$")


def rfc3339(value):
    """The instant a RFC 3339 date-time names, or None when it is not one (zone required)."""
    m = RFC3339.match((value or "").strip())
    if not m:
        return None
    try:
        zone = m.group(4).replace("Z", "+00:00")
        if zone[0] in "+-" and (int(zone[1:3]) > 23 or int(zone[4:6]) > 59):
            return None
        return dt.datetime.fromisoformat(m.group(1) + "T" + m.group(2) + (m.group(3) or "") + zone)
    except ValueError:
        return None


def w3c_datetime(value):
    value = (value or "").strip()
    if not W3C.match(value):
        return False
    try:
        if len(value) == 4:
            return True
        if len(value) == 7:
            dt.date.fromisoformat(value + "-01")
            return True
        if "T" not in value:
            dt.date.fromisoformat(value)
            return True
        date, rest = value.split("T", 1)
        dt.date.fromisoformat(date)
        zone = re.search(r"(Z|[+-]\d{2}:\d{2})$", rest).group(1)
        clock = rest[: -len(zone)]
        hh, mm = int(clock[0:2]), int(clock[3:5])
        ss = int(clock[6:8]) if len(clock) >= 8 else 0
        if hh > 23 or mm > 59 or ss > 59:
            return False
        return zone == "Z" or (int(zone[1:3]) <= 23 and int(zone[4:6]) <= 59)
    except ValueError:
        return False


def _origin(base):
    u = urlsplit(base)
    return (u.scheme, u.netloc)


def _absolute(url):
    u = urlsplit(url or "")
    return u.scheme in ("http", "https") and bool(u.netloc)


def _under(url, origin):
    u = urlsplit(url)
    return (u.scheme, u.netloc) == origin


def _parse(path, label):
    """(root element or None, problems): UTF-8 and well-formedness."""
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        return None, [f"{label}: cannot read ({e.strerror})"]
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as e:
        return None, [f"{label}: not UTF-8 ({e.reason} at byte {e.start})"]
    try:
        return ET.fromstring(raw), []
    except ET.ParseError as e:
        return None, [f"{label}: not well-formed XML ({e})"]


def piece_of_vf(ident):
    tail = urlsplit(ident).path.rstrip("/").rsplit("/", 1)[-1]
    return tail[3:] if tail.startswith("vf-") else tail


def piece_of_href(href):
    frag = urlsplit(href).fragment
    parts = frag.split("/")
    if parts[0] != "piece":
        return None, None
    # the reader's readHash (site/index.html) takes #piece/<piece>/<version>[/<address>] only
    if len(parts) not in (3, 4) or not all(parts[1:]):
        return parts[1] if len(parts) > 1 else "", ""
    return parts[1], parts[2]


def released_pieces(build):
    """{piece id: set of version ids} of the build's own data/j.json, or None when it has none."""
    path = Path(build) / "data" / "j.json"
    if not path.is_file():
        return None
    doc = json.loads(path.read_text(encoding="utf-8"))
    return {p["id"]: {v.get("id") for v in p.get("V") or []} for p in doc.get("pieces") or []}


def feed_ids(build):
    root, _ = _parse(Path(build) / feeds.FEED, feeds.FEED)
    if root is None:
        return []
    return [e.findtext(ATOM + "id") for e in [root] + root.findall(ATOM + "entry")]


def validate_feed(path, base=feeds.BASE_URL, released=None):
    root, problems = _parse(path, feeds.FEED)
    if root is None:
        return problems
    origin = _origin(base)
    add = lambda msg: problems.append(f"{feeds.FEED}: {msg}")  # noqa: E731
    if root.tag != ATOM + "feed":
        add(f"root element is {root.tag}, not the Atom feed element")
        return problems
    seen = {}

    def check_id(where, value):
        if not value or not value.strip():
            add(f"{where}: missing id")
            return
        if not _absolute(value):
            add(f"{where}: id is not an absolute URL: {value!r}")
        elif urlsplit(value).query or urlsplit(value).fragment:
            add(f"{where}: id carries a query or fragment, so it cannot be stable: {value!r}")
        if value in seen:
            add(f"{where}: id {value!r} repeats the id of {seen[value]}")
        seen.setdefault(value, where)

    def check_date(where, name, value):
        if not (value or "").strip():
            add(f"{where}: missing {name}")
            return None
        stamp = rfc3339(value)
        if stamp is None:
            add(f"{where}: {name} is not an RFC 3339 date-time with a zone: {value!r}")
        return stamp

    def check_links(where, node):
        for ln in node.findall(ATOM + "link"):
            href = ln.get("href")
            if not _absolute(href):
                add(f"{where}: link is not absolute: {href!r}")
            elif not _under(href, origin):
                add(f"{where}: link is not under {origin[0]}://{origin[1]}: {href!r}")

    check_id("feed", root.findtext(ATOM + "id"))
    if not (root.findtext(ATOM + "title") or "").strip():
        add("feed: missing title")
    feed_updated = check_date("feed", "updated", root.findtext(ATOM + "updated"))
    selfs = [ln for ln in root.findall(ATOM + "link") if ln.get("rel") == "self"]
    if not selfs:
        add('feed: no link rel="self"')
    check_links("feed", root)
    feed_author = root.find(ATOM + "author/" + ATOM + "name")
    entries = root.findall(ATOM + "entry")
    newest = None
    for i, e in enumerate(entries, 1):
        where = f"entry {i}"
        check_id(where, e.findtext(ATOM + "id"))
        if not (e.findtext(ATOM + "title") or "").strip():
            add(f"{where}: missing title")
        stamp = check_date(where, "updated", e.findtext(ATOM + "updated"))
        if stamp is not None and (newest is None or stamp > newest):
            newest = stamp
        if e.find(ATOM + "published") is not None:
            check_date(where, "published", e.findtext(ATOM + "published"))
        if not e.findall(ATOM + "link"):
            add(f"{where}: no link")
        check_links(where, e)
        if feed_author is None and e.find(ATOM + "author/" + ATOM + "name") is None:
            add(f"{where}: no author on the entry or the feed")
        if released is not None:
            pid = piece_of_vf(e.findtext(ATOM + "id") or "")
            if pid not in released:
                add(f"{where}: names {pid!r}, which is not in the build's release list")
            for ln in e.findall(ATOM + "link"):
                lp, _ = piece_of_href(ln.get("href") or "")
                if lp is not None and lp not in released:
                    add(f"{where}: link names {lp!r}, which is not in the build's release list")
    if feed_author is None and not entries:
        add("feed: no author")
    if entries and feed_updated is not None and newest is not None and feed_updated != newest:
        add(f"feed: updated {root.findtext(ATOM + 'updated')} is not the newest entry's updated")
    return problems


def resolves(build, url, released):
    """None when the address opens a page of the build, else the reason it does not."""
    build = Path(build).resolve()
    u = urlsplit(url)
    rel = u.path.lstrip("/")
    cands = [rel] if rel and not rel.endswith("/") else []
    cands += [(rel + "index.html") if rel.endswith("/") or not rel else rel + "/index.html"]
    if rel and not rel.endswith("/"):
        cands.append(rel + ".html")
    page = None
    for c in cands:
        p = (build / c).resolve()
        if build in p.parents and p.is_file():
            page = p
            break
    if page is None:
        return f"no built page at {u.path or '/'}"
    pid, ver = piece_of_href(url)
    if pid is not None:
        if released is None:
            return "the build has no data/j.json to open a piece from"
        if pid and pid not in released:
            return f"piece {pid!r} is not in the build"
        if not pid or not ver:
            return "a piece address needs #piece/<piece>/<version> (and at most one more part)"
        if ver not in released[pid]:
            return f"version {ver!r} is not a version of {pid!r}"
    return None


def validate_sitemap(path, build, base=feeds.BASE_URL, released=None):
    label = feeds.SITEMAP
    root, problems = _parse(path, label)
    if root is None:
        return problems
    origin = _origin(base)
    add = lambda msg: problems.append(f"{label}: {msg}")  # noqa: E731
    size = Path(path).stat().st_size
    if size > MAX_BYTES:
        add(f"{size} bytes exceeds the 50 MiB limit")
    if root.tag != SM + "urlset":
        add(f"root element is {root.tag}, not {{{SM_NS}}}urlset")
        return problems
    urls = root.findall(SM + "url")
    stray = [c.tag for c in root if c.tag != SM + "url"]
    if stray:
        add(f"{len(stray)} element(s) that are not {{{SM_NS}}}url, such as {stray[0]}")
    if len(urls) > MAX_URLS:
        add(f"{len(urls)} URLs exceeds the 50,000 limit")
    seen = set()
    for i, node in enumerate(urls, 1):
        where = f"url {i}"
        loc = (node.findtext(SM + "loc") or "").strip()
        if not loc:
            add(f"{where}: missing loc")
            continue
        if not _absolute(loc):
            add(f"{where}: loc is not absolute: {loc!r}")
            continue
        if not _under(loc, origin):
            add(f"{where}: loc is not under {origin[0]}://{origin[1]}: {loc!r}")
        if len(loc) > MAX_LOC:
            add(f"{where}: loc is {len(loc)} characters, over {MAX_LOC}")
        if loc in seen:
            add(f"{where}: loc {loc!r} repeats an earlier loc")
        seen.add(loc)
        lm = node.find(SM + "lastmod")
        if lm is not None and not w3c_datetime(lm.text):
            add(f"{where}: lastmod is not a W3C datetime: {lm.text!r}")
        why = resolves(build, loc, released)
        if why:
            add(f"{where}: {loc} does not resolve to a built page ({why})")
    return problems


def validate_build(build, base=feeds.BASE_URL):
    """(feed entries, sitemap urls, problems) for a public build directory."""
    build = Path(build)
    released = released_pieces(build)
    problems = []
    for name in (feeds.FEED, feeds.SITEMAP):
        if not (build / name).is_file():
            problems.append(f"{name}: missing from the build")
    if released is None:
        problems.append("data/j.json: missing, so the release list cannot be checked")
    if problems:
        return 0, 0, problems
    problems += validate_feed(build / feeds.FEED, base, released)
    problems += validate_sitemap(build / feeds.SITEMAP, build, base, released)
    entries = len(ET.parse(build / feeds.FEED).getroot().findall(ATOM + "entry")) if not problems else 0
    urls = len(ET.parse(build / feeds.SITEMAP).getroot().findall(SM + "url")) if not problems else 0
    return entries, urls, problems


def build_fixture(out, release=FIXTURE_RELEASE):
    proc = subprocess.run([sys.executable, str(ROOT / "tools" / "build_public.py"), str(out),
                           "--release", str(release)], cwd=str(ROOT), capture_output=True, text=True)
    # Exit 3 is the font-rename warning (no font venv on this machine); the font is not in the feed.
    font_only = proc.returncode == 3 and "the embedded font was not renamed" in proc.stdout
    if proc.returncode and not font_only:
        raise RuntimeError(f"build_public.py exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-400:]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", nargs="?", help="a built public site directory")
    ap.add_argument("--fixture", action="store_true", help="build the fixture release twice, then validate and compare ids")
    ap.add_argument("--release", default=str(FIXTURE_RELEASE), help="release list for --fixture")
    ap.add_argument("--base-url", default=feeds.BASE_URL)
    a = ap.parse_args(argv)
    if bool(a.build) == a.fixture:
        ap.error("give a build directory or --fixture, not both and not neither")
    tmp = None
    try:
        if a.fixture:
            tmp = Path(tempfile.mkdtemp(prefix="jhw-feed-validate-"))
            build_fixture(tmp / "a", Path(a.release))
            build_fixture(tmp / "b", Path(a.release))
            build = tmp / "a"
        else:
            build = Path(a.build)
            if not build.is_dir():
                print(f"feed-validate: {build} is not a directory")
                return 2
        entries, urls, problems = validate_build(build, a.base_url)
        if a.fixture and feed_ids(tmp / "a") != feed_ids(tmp / "b"):
            problems.append("feed.xml: two builds of the same input gave different ids")
        if a.fixture and not feed_ids(build):
            problems.append("feed.xml: the fixture build has no feed, so the run proves nothing")
    except RuntimeError as e:
        print(f"feed-validate: could not build: {e}")
        return 2
    except (OSError, ValueError) as e:
        print(f"feed-validate: could not run: {e}")
        return 2
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    for p in problems:
        print(f"FEED-VALIDATE {p}")
    print(f"feed-validate: {entries} entr{'y' if entries == 1 else 'ies'}, {urls} sitemap URL(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
