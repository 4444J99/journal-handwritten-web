#!/usr/bin/env python3
"""Links and stable addresses of the built site (issue #286).

Checks the merged piece (site/, deployable as-is):

- every internal link in site/index.html resolves: a same-site file target
  exists, an in-page fragment anchor exists, or a hash address the reader
  opens;
- every stable address in the address list (site/data/redirects.json)
  resolves to exactly one page of the built site;
- no two pieces share an address (site/data/ids.json);
- every address the site has ever shipped still resolves: the committed
  address list is the record, and an address whose target no longer opens
  fails the check.

The reader's address rules are mirrored here (site/index.html readHash):
#piece/<piece>/<version>[/address], #p<nnn>, #read-/#words-/#study-<page>
(plus an optional -<block>-<line> focus), / and the canvas addresses.

    python3 tools/check_site_addresses.py        # exit non-zero on any problem
    python3 tools/check_site_addresses.py --root PATH

Stdlib only, deterministic: the same input always prints the same bytes.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"

PAGE_VIEWS = ("read", "words", "study")
CANVAS_KINDS = ("lines", "pages", "unfold", "type")
NAV_STARTS = ("piece/", "read-", "words-", "study-", "rev-", "hand-")
NAV_EXACT = CANVAS_KINDS + ("rev", "hand")

ID_ATTR = re.compile(r'\bid="([^"]+)"')
LINK_ATTR = re.compile(r'(?:href|src)="([^"]*)"')
# Splits an address into the tokens the reader compares (hyphen and anything
# else non-alphanumeric are separators).
SPLIT_TOKEN = re.compile(r"[^a-z0-9]+")


class SiteData:
    """The built site's reader data: pages, pieces and versions."""

    def __init__(self, root: Path):
        self.root = root
        j_path = root / "site" / "data" / "j.json"
        if not j_path.is_file():
            raise FileNotFoundError(f"missing {j_path}")
        j = json.loads(j_path.read_text())
        self.pages = {p["id"]: p for p in j.get("pages", [])}
        self.pieces = {p["id"]: p for p in j.get("pieces", [])}
        self.versions = {
            v["id"]: (pc, v) for pc in j.get("pieces", []) for v in pc.get("V", [])
        }


def version_first_page(v: dict, pages: dict) -> str | None:
    """The j.json page a version opens at, mirroring readHash/applyHash, or None.

    A derived typeset/photo version with no source pages opens a page of its
    own that is not in j.json, so it resolves to no committed page.
    """
    if not v.get("P") and v.get("render") in ("typeset", "photo"):
        return None
    if v.get("s") == "j":
        if not v.get("P") or not v["P"][0][1]:
            return None
        pid, b = v["P"][0][0], v["P"][0][1][0]
    else:
        pid, b = v.get("pg"), 0
    page = pages.get(pid)
    blocks = page.get("B") or [] if page else []
    if not page or not isinstance(b, int) or not (0 <= b < len(blocks)):
        return None
    return pid


def address_opens(address: str, data: SiteData):
    """What the reader opens at `address`.

    Returns ("page", pid) when it opens exactly one committed page,
    ("root", None) for the site root, ("canvas"/"rev"/"hand", ...) for other
    opens without a committed page, or None when it does not open.
    """
    if address in ("/", "", "#"):
        return ("root", None)
    if not address.startswith("/#"):
        return None
    h = address[2:]
    low = h.lower()
    if low.startswith("piece/"):
        parts = h.split("/")
        if len(parts) not in (3, 4):
            return None
        pc = data.pieces.get(parts[1])
        if pc is None:
            return None
        pv = data.versions.get(parts[2])
        if pv is None or pv[0]["id"] != parts[1]:
            return None
        pid = version_first_page(pv[1], data.pages)
        return ("page", pid) if pid is not None else None
    tokens = [t for t in SPLIT_TOKEN.split(low) if t]
    if not tokens:
        return None
    kind = tokens[0]
    if kind in PAGE_VIEWS:
        if len(tokens) < 2 or tokens[1] not in data.pages:
            return None
        pid = tokens[1]
        if len(tokens) >= 4:
            # #study-<page>-<block>-<line>: the focus must fit the page.
            page = data.pages[pid]
            try:
                b = int(tokens[2])
                l = int(tokens[3])
            except ValueError:
                return None
            blocks = page.get("B") or []
            if not (0 <= b < len(blocks)):
                return None
            if not (0 <= l < len((blocks[b] or {}).get("L") or [])):
                return None
        return ("page", pid)
    m = re.fullmatch(r"p(\d{1,3})", kind)
    if m:
        pc = data.pieces.get("p%03d" % int(m.group(1)))
        if pc is None or not pc.get("V"):
            return None
        top = pc["V"][pc.get("top", 0)] if 0 <= pc.get("top", 0) < len(pc["V"]) else pc["V"][0]
        pid = version_first_page(top, data.pages)
        return ("page", pid) if pid is not None else None
    if kind in CANVAS_KINDS:
        return ("canvas", None)
    if kind in ("rev", "hand"):
        return (kind, tokens[1]) if len(tokens) == 2 else None
    if kind in PAGE_VIEWS + ("rev", "hand"):
        return None  # named with no target: refuses
    return ("canvas", None)


def check_registry(ids: dict, data: SiteData):
    """Every identifier's current address opens exactly one page, and no two
    pieces share an address."""
    problems = []
    piece_addresses = {}
    for ident in sorted(ids):
        e = ids[ident] or {}
        kind = e.get("kind")
        href = e.get("href")
        if not href:
            problems.append(f"IDS {ident}: no address in the reader data")
            continue
        res = address_opens(href, data)
        if res is None:
            problems.append(f"IDS {ident}: address {href} does not open")
        elif res[0] != "page":
            problems.append(f"IDS {ident}: address {href} does not open exactly one page")
        if kind == "piece":
            owner = piece_addresses.setdefault(href, ident)
            if owner != ident:
                problems.append(
                    f"PIECE {ident} and {owner} share address {href}"
                )
    return problems


def check_redirects(addresses: dict, data: SiteData):
    """Every committed address still resolves to exactly one page.

    redirects.json is the committed list of every address the site has ever
    given out; entries are only ever added. An address whose target no longer
    opens fails the check.
    """
    problems = []
    for address in sorted(addresses):
        entry = addresses[address] or {}
        to = entry.get("to")
        if not isinstance(to, str) or not to.startswith("/"):
            problems.append(f"REDIRECT {address}: bad target {to!r}")
            continue
        if to == "/":
            continue  # the root address: opens, no page
        res = address_opens(to, data)
        if res is None:
            problems.append(f"SHIPPED {address}: target {to} no longer opens")
        elif res[0] != "page":
            problems.append(f"SHIPPED {address}: target {to} does not open exactly one page")
    return problems


def check_links(root: Path, data: SiteData):
    """Every static internal link in the merged piece resolves."""
    html_path = root / "site" / "index.html"
    if not html_path.is_file():
        return [f"LINK site/index.html missing"]
    html = html_path.read_text(errors="replace")
    anchors = set(ID_ATTR.findall(html))
    problems = []
    seen = set()
    for m in LINK_ATTR.finditer(html):
        attr = m.group(0)[:5]
        url = m.group(1)
        if url in seen:
            continue
        seen.add(url)
        # Template expressions and links the page builds at runtime are not
        # static targets; external targets leave the site.
        if "${" in url or url.startswith(("http://", "https://", "mailto:", "javascript:", "data:", "=", ":")):
            continue
        if url.startswith("#"):
            name = url[1:]
            low = name.lower()
            is_nav = low.startswith(NAV_STARTS) or low in NAV_EXACT or re.fullmatch(r"p\d{1,3}", low)
            if is_nav:
                if address_opens("/" + url, data) is None:
                    problems.append(f"LINK site/index.html {attr}={url!r} does not open")
            elif name not in anchors:
                problems.append(f"LINK site/index.html {attr}={url!r} has no anchor {name!r}")
            continue
        target = (root / "site" / url.lstrip("/").split("?")[0].split("#")[0])
        if not target.is_file():
            problems.append(f"LINK site/index.html {attr}={url!r} target missing: {url}")
    return problems


def load_committed(root: Path):
    ids_path = root / "site" / "data" / "ids.json"
    red_path = root / "site" / "data" / "redirects.json"
    ids = json.loads(ids_path.read_text()).get("ids", {}) if ids_path.is_file() else {}
    addresses = json.loads(red_path.read_text()).get("addresses", {}) if red_path.is_file() else {}
    return ids, addresses


def check(root: Path = ROOT):
    """Return problem lines for the built site at root (empty when clean)."""
    try:
        data = SiteData(root)
    except (FileNotFoundError, json.JSONDecodeError, OSError) as e:
        return [f"DATA {e}"]
    ids, addresses = load_committed(root)
    problems = []
    problems += check_registry(ids, data)
    problems += check_redirects(addresses, data)
    problems += check_links(root, data)
    problems.sort()
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT, help="checkout root (default: script's parent parent)")
    a = ap.parse_args(argv)
    problems = check(a.root)
    for problem in problems:
        print(problem)
    print("OK" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
