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
from html.parser import HTMLParser
from urllib.parse import urlsplit
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "site" / "data"

PAGE_VIEWS = ("read", "words", "study")
CANVAS_KINDS = ("lines", "pages", "unfold", "type")
NAV_STARTS = ("piece/", "read-", "words-", "study-", "rev-", "hand-")
NAV_EXACT = CANVAS_KINDS + ("rev", "hand")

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
        pools_path = root / "site" / "data" / "pools.json"
        pools = json.loads(pools_path.read_text()).get("pools", {}) if pools_path.is_file() else {}
        self.pools = pools
        html = (root / "site" / "index.html").read_text(errors="replace")
        pal = re.search(r"const PAL\s*=\s*\[(.*?)\];", html, re.S)
        self.revisions = {x.removeprefix("rev-") for x in re.findall(r"\b(?:id|key)\s*:\s*['\"]([^'\"]+)", pal.group(1))} if pal else set()
        hf = re.search(r"const HF\s*=\s*\[(.*?)\];", html, re.S)
        self.hand = set(re.findall(r"['\"]([^'\"]+)['\"]", hf.group(1))) if hf else set()


def version_first_page(v: dict, pages: dict) -> str | None:
    """The j.json page a version opens at, mirroring readHash/applyHash, or None.

    A derived typeset/photo version with no source pages opens a page of its
    own that is not in j.json, so it resolves to no committed page.
    """
    if not v.get("P") and v.get("render") in ("typeset", "photo"):
        return f"render-{v.get('id')}"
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


def piece_num(pid: str, data: SiteData):
    """The number the reader stamps on a piece (site/index.html pieceNum):
    the pool entry's integer num, else the number in a pNNN id."""
    entry = data.pools.get(pid)
    num = entry.get("num") if isinstance(entry, dict) else None
    if isinstance(num, int) and not isinstance(num, bool):
        return num
    m = re.fullmatch(r"p(\d+)", pid)
    return int(m.group(1)) if m else None


def id_for_number(num: int, data: SiteData):
    """Which piece #pNNN opens (site/index.html idForNumber): the one id, over
    pool entries and pieces, whose stamp is that number. Several such ids are
    ambiguous and open nothing (None); none falls back to pNNN."""
    hits = [pid for pid in set(data.pools) | set(data.pieces) if piece_num(pid, data) == num]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        return None
    return "p%03d" % num


def pool_of_id(pid: str, data: SiteData) -> str:
    """The reader's poolOfId (site/index.html): a missing or falsy entry is
    'unsorted'; any other entry whose `pool` is not a string (an empty object
    included) is 'unknown', which the reader withholds."""
    entry = data.pools.get(pid)
    if entry is None or entry is False or entry == "" or (
            isinstance(entry, (int, float)) and not isinstance(entry, bool) and entry == 0):
        return "unsorted"
    pool = entry.get("pool") if isinstance(entry, dict) else None
    return pool if isinstance(pool, str) else "unknown"


_PAGE_ADDRESS = re.compile(r"/#(?:read|words|study)-[A-Za-z0-9]+(?:-\d+-\d+)?", re.I)
_PAGE_FOCUS = re.compile(r"(/#(?:read|words|study)-[a-z0-9]+)(-\d+-\d+)")
_PIECE_FOCUS = re.compile(r"(/#piece/[^/]+/[^/]+)(/.+)")


def forward_address(address: str, addresses) -> str:
    """Where the reader's forwardHash() sends `address` (a "/#..." string)
    before readHash() runs; the address itself when nothing forwards it.

    Mirrors site/index.html: #pNNN is never forwarded (its pool gate must run);
    page addresses are looked up in lowercase; a page address with a
    -<block>-<line> focus, or a piece/version address with a /<address> part,
    follows its bare address's entry and keeps the focus."""
    if not addresses or re.fullmatch(r"/#p\d{1,3}", address, re.I):
        return address

    def own(a):
        entry = addresses.get(a)
        return entry if isinstance(entry, dict) else None

    key = address.lower() if _PAGE_ADDRESS.fullmatch(address) else address
    focus = _PAGE_FOCUS.fullmatch(key) or _PIECE_FOCUS.fullmatch(key)
    exact = own(key)
    r = exact or (own(focus.group(1)) if focus else None)
    if not r or not isinstance(r.get("to"), str) or not r["to"].startswith("/#"):
        return address
    to = r["to"] if exact else r["to"] + focus.group(2)
    return address if to == key else to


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
        pid = id_for_number(int(m.group(1)), data)
        if pid and pool_of_id(pid, data) not in ("series", "unsorted"):
            return None
        pc = data.pieces.get(pid) if pid else None
        if pc is None or not pc.get("V"):
            return None
        top = pc["V"][pc.get("top", 0)] if 0 <= pc.get("top", 0) < len(pc["V"]) else pc["V"][0]
        pid = version_first_page(top, data.pages)
        return ("page", pid) if pid is not None else None
    if kind in CANVAS_KINDS:
        return ("canvas", None)
    if kind in ("rev", "hand"):
        if len(tokens) != 2:
            return None
        allowed = data.revisions if kind == "rev" else data.hand
        return (kind, tokens[1]) if tokens[1] in allowed and (kind != "hand" or tokens[1] in data.pages) else None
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


class _Attrs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.anchors, self.links = set(), []
    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id" and value is not None:
                self.anchors.add(value)
            if key in ("href", "src") and value is not None:
                self.links.append((key, value))
    handle_startendtag = handle_starttag


def check_links(root: Path, data: SiteData, addresses=None):
    """Every static internal link in the merged piece resolves."""
    html_path = root / "site" / "index.html"
    if not html_path.is_file():
        return [f"LINK site/index.html missing"]
    html = html_path.read_text(errors="replace")
    parsed = _Attrs()
    parsed.feed(html)
    anchors = parsed.anchors
    problems = []
    seen = set()
    anchors_of = {}  # other site files' id anchors, parsed once each
    for attr, url in parsed.links:
        if url in seen:
            continue
        seen.add(url)
        # Template expressions and links the page builds at runtime are not
        # static targets; external targets leave the site.
        if "${" in url or url.startswith(("http://", "https://", "mailto:", "javascript:", "data:", "=", ":")):
            continue
        parts = urlsplit(url)
        site = (root / "site").resolve()
        path = parts.path
        if path.startswith("/"):
            target = (site / path.lstrip("/")).resolve()
        else:
            target = (site / path).resolve() if path else (site / "index.html")
        same_page = not path or path == "/" or target == (site / "index.html")
        if same_page and parts.fragment:
            name = parts.fragment
            forwarded = forward_address("/#" + name, addresses)
            name = forwarded[2:]
            low = name.lower()
            is_nav = low.startswith(NAV_STARTS) or low in NAV_EXACT or re.fullmatch(r"p\d{1,3}", low)
            if is_nav:
                if address_opens("/#" + name, data) is None:
                    problems.append(f"LINK site/index.html {attr}={url!r} does not open")
            elif name not in anchors:
                problems.append(f"LINK site/index.html {attr}={url!r} has no anchor {name!r}")
            continue
        if same_page:
            continue
        if not target.is_file():
            problems.append(f"LINK site/index.html {attr}={url!r} target missing: {url}")
            continue
        if parts.fragment and target.suffix.lower() in (".html", ".htm"):
            other = anchors_of.get(target)
            if other is None:
                p = _Attrs()
                p.feed(target.read_text(errors="replace"))
                other = anchors_of[target] = p.anchors
            if parts.fragment not in other:
                problems.append(f"LINK site/index.html {attr}={url!r} has no anchor {parts.fragment!r} in {path}")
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
    problems += check_links(root, data, addresses)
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
