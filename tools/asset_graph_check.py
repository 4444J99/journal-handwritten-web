#!/usr/bin/env python3
"""Asset graph of the built public site: nothing dangles, nothing ships unasked (JHW #691).

    python3 tools/asset_graph_check.py BUILD_DIR [--stale]   # check one built site
    python3 tools/asset_graph_check.py --fixture             # build the empty release and a fixture release, check both

tools/build_public.py states "Nothing else leaves this repository". A dangling reference is a broken page
on the live site; an orphan is something published that nothing asked for; offline use depends on the
service worker's precache list being exact (docs/performance.md). This walks a build and reports the two
separately.

References are read from:
  HTML        src, href, srcset/imagesrcset (every candidate), poster, data-src, data-href, and meta content
              that is a path; inline <style> and style="" as CSS, inline <script> as JavaScript;
  CSS         url(...) and @import;
  JavaScript  string and template literals that name a file ("img/p/x.jpg", "./layer.mjs"); a template with
              ${...} holes (`img/p/${id}.jpg`) or a literal that ends in "/" counts as a pattern that
              references every file it matches;
  JSON        string values that name a file (manifest.webmanifest, data/*.json);
  feed.xml, sitemap.xml   link hrefs and locs under the site origin;
  sw.js       every entry of its PRECACHE and PRECACHE_OPTIONAL lists.
Same-origin absolute URLs count; other origins are left to the same-origin audit. A directory address
resolves to its index.html, and an extensionless address to a .html file.

Dangling (fails): a reference that opens no file in the build. Two kinds are checked against the source
site instead, because the build leaves a file out on purpose and the code copes with its absence: an
entry of PRECACHE_OPTIONAL ("one the build does not produce is skipped") and a JavaScript literal. Those
fail only when the source site (site/) does not have the file either, so a typo still fails.
Orphan (fails): a file of the build that no reference chain from index.html or an allow-listed file reaches and that is not on tools/asset_graph_allow.json,
the short reasoned list of files that are reached by the host or by an address, not by a reference.
An allow-list entry that nothing needed fails too (--stale for one build; --fixture checks it across both).
Exit 0 clean, 1 findings, 2 could not run. Stdlib only.
"""
from __future__ import annotations

import argparse
import fnmatch
import html.parser
import json
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import feeds  # noqa: E402

ALLOW_FILE = ROOT / "tools" / "asset_graph_allow.json"
FIXTURE_RELEASE = ROOT / "tests" / "fixtures" / "image-audit-release.json"
EXTENSIONS = {"js", "mjs", "cjs", "css", "json", "html", "htm", "png", "jpg", "jpeg", "webp", "gif", "svg", "ico",
              "woff", "woff2", "ttf", "otf", "webmanifest", "xml", "txt", "mp3", "m4a", "ogg", "wav", "mp4", "webm", "pdf"}
SCHEMES = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s"']*))\s*\)""", re.I)
CSS_IMPORT = re.compile(r"""@import\s+(?:"([^"]*)"|'([^']*)')""", re.I)
PATHISH = re.compile(r"^(?:\.{1,2}/|/)?[A-Za-z0-9_@+~%-][\w@+~%.*-]*(?:/[\w@+~%.*-]+)*/?$")
SOURCE_JS = "js"


class Ref:
    """One reference: where it was read, what it names, how strictly a miss counts."""
    __slots__ = ("src", "target", "kind", "soft", "glob")

    def __init__(self, src, target, kind, soft=False, glob=False):
        self.src, self.target, self.kind, self.soft, self.glob = src, target, kind, soft, glob


# ------------------------------------------------------------------ reading references

def clean(value):
    """The path part of a reference, or None when it is not a local file address."""
    value = (value or "").strip()
    if value.startswith("//"):
        value = "https:" + value  # protocol-relative: same-origin filtering decides whether it is ours
    if not value or value.startswith("#"):
        return None
    if SCHEMES.match(value) and not value.lower().startswith(("http://", "https://")):
        return None  # data:, mailto:, javascript:, blob: ...
    return value.split("#", 1)[0].split("?", 1)[0]


def looks_like_file(value):
    """A string that names a file or a directory of the site (a path with a known extension, or ending in /)."""
    if not value or not PATHISH.match(value):
        return False
    if value.endswith("/"):
        return True
    ext = value.rsplit(".", 1)[-1].lower() if "." in posixpath.basename(value) else ""
    return ext in EXTENSIONS


CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)


def css_refs(src, text, kind="css"):
    out = []
    text = CSS_COMMENT.sub(" ", text)
    for m in CSS_URL.finditer(text):
        v = clean(m.group(1) or m.group(2) or m.group(3))
        if v:
            out.append(Ref(src, v, kind))
    for m in CSS_IMPORT.finditer(text):
        v = clean(m.group(1) or m.group(2))
        if v:
            out.append(Ref(src, v, kind))
    return out


def _regex_allowed(text, i):
    """A / starts a regular expression (not a division) when the last code character cannot end an operand."""
    j = i - 1
    while j >= 0 and text[j] in " \t\r\n":
        j -= 1
    if j >= 1 and text[j - 1:j + 1] in ("++", "--"):
        return False  # i++ / 2 divides
    return j < 0 or text[j] in "(,=:[!&|?{};+-*%<>~^"


def _scan_js(text, i, in_template_expr):
    """Walk code from i; yield (parts, is_template) for each literal. Returns the end index through the generator."""
    n = len(text)
    depth = 0
    while i < n:
        c = text[i]
        if c == "/" and text[i + 1:i + 2] == "/":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == "/" and text[i + 1:i + 2] == "*":
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c == "/" and _regex_allowed(text, i):
            j, in_class = i + 1, False
            while j < n and text[j] != "\n" and (in_class or text[j] != "/"):
                if text[j] == "\\":
                    j += 1
                elif text[j] == "[":
                    in_class = True
                elif text[j] == "]":
                    in_class = False
                j += 1
            i = j + 1
        elif c in "'\"":
            j, buf = i + 1, []
            while j < n and text[j] != c and text[j] != "\n":
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                    continue
                buf.append(text[j])
                j += 1
            yield ["".join(buf)], False
            i = j + 1
        elif c == "`":
            parts, buf, j = [], [], i + 1
            while j < n and text[j] != "`":
                if text[j] == "\\" and j + 1 < n:
                    buf.append(text[j + 1])
                    j += 2
                elif text[j] == "$" and text[j + 1:j + 2] == "{":
                    parts.append("".join(buf))
                    buf = []
                    gen = _scan_js(text, j + 2, True)
                    while True:
                        try:
                            item = next(gen)
                        except StopIteration as stop:
                            j = stop.value
                            break
                        yield item
                    parts.append(None)
                else:
                    buf.append(text[j])
                    j += 1
            parts.append("".join(buf))
            yield parts, True
            i = j + 1
        elif in_template_expr and c == "{":
            depth += 1
            i += 1
        elif in_template_expr and c == "}":
            if depth == 0:
                return i + 1
            depth -= 1
            i += 1
        else:
            i += 1
    return i


def js_literals(text):
    return list(_scan_js(text, 0, False))


STATIC_IMPORT = re.compile(r"""(?:\bimport|\bexport)\b[^;'"`()]*?\bfrom\s*(['"])([^'"\n]+)\1|\bimport\s*(['"])([^'"\n]+)\3""")


JS_COMMENT = re.compile(r"/\*.*?\*/|(?m:(?:^|(?<=\s))//[^\n]*)", re.S)


def js_refs(src, text):
    out = []
    code = JS_COMMENT.sub(" ", text)
    static = {clean(m.group(2) or m.group(4)) for m in STATIC_IMPORT.finditer(code)}
    for parts, templ in js_literals(text):
        if None in parts:
            raw = re.sub(r"\*+", "*", "".join("*" if p is None else p for p in parts))
            v = clean(raw)
            if v and "*" in v and looks_like_file(same_origin_path(v)) and not v.startswith("*") and v.strip("*/") != "":
                out.append(Ref(src, v, SOURCE_JS, soft=True, glob=True))
            continue
        v = clean("".join(parts))
        if not v or v.startswith("//"):
            continue
        if v in static and (v.startswith(("./", "../", "/")) or SCHEMES.match(v)):
            # a static import is an explicit resource reference, whatever its extension
            out.append(Ref(src, v, "module", soft=False))
            continue
        if looks_like_file(same_origin_path(v)):
            module = v in static and (v.startswith(("./", "../", "/")) or bool(SCHEMES.match(v)))
            # a static relative import is strict and resolves from the importing module only; a guarded import() is soft
            out.append(Ref(src, v, "module" if module else SOURCE_JS, soft=not module, glob=v.endswith("/")))
    return out


def srcset_urls(value):
    """Candidate URLs of a srcset: a URL is a run of non-space characters, so a comma inside one (data:) stays."""
    urls, i, n = [], 0, len(value)
    while i < n:
        while i < n and (value[i].isspace() or value[i] == ","):
            i += 1
        j = i
        while j < n and not value[j].isspace():
            j += 1
        url = value[i:j]
        if not url:
            break
        stripped = url.rstrip(",")
        urls.append(stripped)
        i = j
        if stripped == url:  # descriptors follow, up to the next comma
            while i < n and value[i] != ",":
                i += 1
    return urls


class _Html(html.parser.HTMLParser):
    def __init__(self, src):
        super().__init__(convert_charrefs=True)
        self.src, self.refs, self._raw, self._in, self.base = src, [], [], None, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "base":
            v = clean(a.get("href"))
            if v is not None and self.base is None:
                self.base = v
            return
        for name in ("src", "href", "poster", "data-src", "data-href"):
            v = clean(a.get(name))
            if v:
                self.refs.append(Ref(self.src, v, "html"))
        for name in ("srcset", "imagesrcset"):
            for url in srcset_urls(a.get(name) or ""):
                v = clean(url)
                if v:
                    self.refs.append(Ref(self.src, v, "html"))
        if tag == "meta":
            v = clean(a.get("content"))
            if v and looks_like_file(same_origin_path(v) or v) and not v.endswith("/"):
                self.refs.append(Ref(self.src, v, "html"))
        if a.get("style"):
            self.refs += css_refs(self.src, a["style"], "html")
        if tag in ("script", "style"):
            self._in = tag
            self._raw = []

    def handle_endtag(self, tag):
        if tag == self._in:
            body = "".join(self._raw)
            self.refs += css_refs(self.src, body, "html") if tag == "style" else js_refs(self.src, body)
            self._in = None

    def handle_data(self, data):
        if self._in:
            self._raw.append(data)


def html_refs(src, text):
    p = _Html(src)
    p.feed(text)
    p.close()
    if p.base:  # <base href>: relative references resolve from it, not from the page directory
        here = "http://page.invalid/" + posixpath.dirname(src) + ("/" if posixpath.dirname(src) else "")
        base_url = urljoin(here, p.base)
        for r in p.refs:
            if SCHEMES.match(r.target):
                continue
            full = urljoin(base_url, r.target)  # root-relative references also take the base's origin
            u = urlsplit(full)
            r.target = u.path if u.netloc == "page.invalid" else full  # other origins stay absolute for the origin filter
    return p.refs


def json_refs(src, text):
    out = []
    kind = "manifest" if src.endswith(".webmanifest") else "json"

    def walk(v):
        if isinstance(v, str):
            c = clean(v)
            if c and "/" in c.strip("/") and looks_like_file(same_origin_path(c)) and not c.startswith("*"):
                out.append(Ref(src, c, kind))
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
    doc = json.loads(text)
    walk(doc)
    if src.endswith(".webmanifest") and isinstance(doc, dict):
        addrs = [doc.get("start_url")]
        for key in ("icons", "shortcuts", "screenshots"):
            for item in doc.get(key) or []:
                if isinstance(item, dict):
                    addrs.append(item.get("src") or item.get("url"))
                    addrs += [i.get("src") for i in item.get("icons") or [] if isinstance(i, dict)]
        seen = {(r.target) for r in out}
        for v in addrs:
            c = clean(v) if isinstance(v, str) else None
            if c and c not in seen:
                out.append(Ref(src, c, kind))
                seen.add(c)
    return out


def xml_refs(src, text, base):
    origin = urlsplit(base)
    out = []
    root = ET.fromstring(text)
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        v = el.get("href") if tag == "link" else (el.text if tag == "loc" else None)
        if not v:
            continue
        u = urlsplit(v.strip())
        if u.scheme and (u.scheme, u.netloc) == (origin.scheme, origin.netloc):
            out.append(Ref(src, u.path or "/", "xml"))
        elif not u.scheme and not u.netloc:
            c = clean(v)
            if c:
                out.append(Ref(src, c, "xml"))
    return out


PRECACHE_LIST = re.compile(r"(?<=\bPRECACHE\s=\s)\[.*?\]|(?<=\bPRECACHE_OPTIONAL\s=\s)\[.*?\]", re.S)


def precache_refs(src, text):
    """Entries of the PRECACHE (must exist) and PRECACHE_OPTIONAL (skipped when the build omits them) lists."""
    out = []
    for name, soft in (("PRECACHE", False), ("PRECACHE_OPTIONAL", True)):
        m = re.search(r"\bconst\s+" + name + r"\s*=\s*\[(.*?)\]", text, re.S)
        if not m:
            continue
        for parts, _t in js_literals(m.group(1)):
            v = clean("".join(p or "" for p in parts))
            if v:
                out.append(Ref(src, v, "precache", soft=soft))
        for ident in re.findall(r"(?:^|[\[,])\s*([A-Za-z_$][\w$]*)\s*(?=,|$)", m.group(1)):
            c = re.search(r"\b(?:const|let|var)\s+" + re.escape(ident) + r"\s*=\s*(['\"])([^'\"\n]+)\1", text)
            v = clean(c.group(2)) if c else None
            if v:
                out.append(Ref(src, v, "precache", soft=soft))
    return out


def same_origin_path(url):
    u = urlsplit(url)
    return u.path if u.scheme else url


def same_origin(ref, base):
    """A same-origin absolute address of a reference, as a path; other origins are None (not this audit's)."""
    u = urlsplit(ref)
    if not u.scheme:
        return ref
    b = urlsplit(base)
    return (u.path or "/") if (u.scheme, u.netloc) == (b.scheme, b.netloc) else None


def read_refs(build, rel, base):
    path = Path(build) / rel
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return []
    suffix = path.suffix.lower()
    try:
        if suffix in (".html", ".htm"):
            refs = html_refs(rel, text)
        elif suffix == ".css":
            refs = css_refs(rel, text)
        elif suffix in (".js", ".mjs", ".cjs"):
            if posixpath.basename(rel) == "sw.js":
                refs = precache_refs(rel, text) + js_refs(rel, PRECACHE_LIST.sub("[]", text))
            else:
                refs = js_refs(rel, text)
        elif suffix in (".json", ".webmanifest"):
            refs = json_refs(rel, text)
        elif suffix == ".xml":
            refs = xml_refs(rel, text, base)
        else:
            return []
    except (ET.ParseError, json.JSONDecodeError) as e:
        return [Ref(rel, f"<unreadable: {e}>", "unreadable")]
    kept = []
    for r in refs:
        t = same_origin(r.target, base)
        if t is not None:
            r.target = t
            kept.append(r)
    return kept


# ------------------------------------------------------------------ resolving

def build_files(build):
    build = Path(build)
    return sorted(p.relative_to(build).as_posix() for p in build.rglob("*") if p.is_file())


def candidates(rel):
    return [rel, rel + "/index.html", rel + ".html"] if rel else ["index.html"]


def resolve(ref, files, fileset):
    """Build-relative files the reference opens ([] when none)."""
    target = unquote(ref.target)
    is_dir = target.endswith("/") or target in ("", ".")
    if target.startswith("/"):
        bases = [""]
        target = target.lstrip("/")
    else:
        here = posixpath.dirname(ref.src)
        bases = [here] if ref.kind in ("html", "css", "xml", "module", "manifest") else [here, ""]
        if ref.kind == "precache":
            bases = [""]
    found = []
    for base in dict.fromkeys(bases):
        joined = posixpath.normpath(posixpath.join(base, target)) if target not in ("", ".", "./") else (base or ".")
        if joined == ".":
            joined = ""
        while joined == ".." or joined.startswith("../"):
            joined = joined[3:]  # a browser clamps parent traversal at the URL root
        if ref.glob:
            pat = joined if "*" in joined else joined.rstrip("/") + "/*"
            found += [f for f in files if fnmatch.fnmatchcase(f, pat)]
            continue
        for c in ([joined] if ref.kind == "module" else [(joined + "/index.html").lstrip("/")] if is_dir else candidates(joined)):
            if c in fileset:
                found.append(c)
                break
        if found:
            break
    return list(dict.fromkeys(found))


# ------------------------------------------------------------------ audit

class Result:
    def __init__(self):
        self.files = 0
        self.refs = 0
        self.dangling = []
        self.orphans = []
        self.notes = []
        self.allow_used = set()


def load_allow(path=ALLOW_FILE):
    path = Path(path)
    if not path.is_file():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    return dict(doc.get("orphans") or {})


def audit(build, base=feeds.BASE_URL, allow=None, site_root=None, ignore_dangling=()):
    """Result for one built site. allow is {glob: reason}; site_root is the source site for the soft kinds."""
    build = Path(build)
    allow = load_allow() if allow is None else allow
    res = Result()
    files = build_files(build)
    fileset = set(files)
    res.files = len(files)
    edges = {}
    topdirs = {f.split("/", 1)[0] for f in files if "/" in f}
    if site_root is not None and Path(site_root).is_dir():
        topdirs |= {p.name for p in Path(site_root).iterdir() if p.is_dir()}
    for rel in files:
        for ref in read_refs(build, rel, base):
            res.refs += 1
            if ref.kind == "unreadable":
                res.dangling.append(f"{ref.src}: {ref.target}")
                continue
            hits = [h for h in resolve(ref, files, fileset) if h != rel]
            if hits:
                edges.setdefault(rel, set()).update(hits)
                continue
            if resolve(ref, files, fileset):
                continue  # it names only the file it is in: not a reference, and not dangling
            if ref.glob and ref.kind == SOURCE_JS:
                continue  # a pattern that matches nothing in this build names nothing that should be there
            if any(fnmatch.fnmatchcase(ref.target.lstrip("/"), p) for p in ignore_dangling):
                res.notes.append(f"{ref.src}: {ref.target} not checked (ignored by the caller)")
                continue
            if ref.kind == SOURCE_JS and not _is_site_address(ref, topdirs):
                continue  # 'image/webp', 'assets/x.jpg' of a package, a bare name: a string, not an address of this site
            if ref.soft and site_root is not None and not _in_source(site_root, ref):
                pass  # the source has no such file either: fall through to a finding
            elif ref.soft and site_root is not None:
                res.notes.append(f"{ref.src}: {ref.target} is left out of this build and exists in the source site")
                continue
            elif ref.soft and ref.kind == SOURCE_JS:
                continue  # no source site to compare with: a JavaScript literal alone is not proof
            res.dangling.append(f"{ref.src}: {ref.target} ({ref.kind} reference) opens no file in the build")
    # reachability: from the site's entry page and the allow-listed files (reached by the host or an address),
    # so assets that only reference each other, or only a file nothing loads, are orphans
    def reach(patterns):
        roots = {rel for rel in files if any(fnmatch.fnmatchcase(rel, p) for p in patterns)}
        if "index.html" in fileset:
            roots.add("index.html")
        seen, todo = set(roots), list(roots)
        while todo:
            for nxt in edges.get(todo.pop(), ()):
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
        return seen

    everything = reach(list(allow))
    # an entry is needed when the files reached without it are fewer than with it
    for p in allow:
        if any(fnmatch.fnmatchcase(rel, p) for rel in files) and reach([q for q in allow if q != p]) != everything:
            res.allow_used.add(p)
    res.orphans = [rel for rel in files if rel not in everything]
    return res


def _is_site_address(ref, topdirs):
    """A JavaScript literal that is plausibly an address of this site: ./x, ../x, /x, or x/... under a directory of the site."""
    t = ref.target
    if t.startswith(("./", "../", "/")):
        return True
    return "/" in t and t.split("/", 1)[0] in topdirs


def _in_source(site_root, ref):
    """The source site has the file the way resolve() would look for it: a root-relative address from the root only."""
    target = unquote(ref.target)
    root = Path(site_root)
    if target.startswith("/"):
        return (root / target.lstrip("/")).is_file()
    rel = target
    bases = [posixpath.dirname(ref.src)] if ref.kind in ("html", "css", "xml", "module", "manifest") else [posixpath.dirname(ref.src), ""]
    if ref.kind == "precache":
        bases = [""]
    for base in dict.fromkeys(bases):
        here = posixpath.normpath(posixpath.join(base, rel))
        while here == ".." or here.startswith("../"):
            here = here[3:]
        if (root / here).is_file():
            return True
    return False


def stale_allow(allow, used):
    return sorted(set(allow) - set(used))


# ------------------------------------------------------------------ command line

def build_site(out, release=None):
    cmd = [sys.executable, str(ROOT / "tools" / "build_public.py"), str(out)]
    if release:
        cmd += ["--release", str(release)]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    unrenamed = proc.returncode == 3 and "the embedded font was not renamed" in proc.stdout
    if proc.returncode and not unrenamed:
        raise RuntimeError(f"build_public.py exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-400:]}")
    return unrenamed


def report(res, label=""):
    for d in res.dangling:
        print(f"ASSET-GRAPH DANGLING {label}{d}")
    for o in res.orphans:
        print(f"ASSET-GRAPH ORPHAN {label}{o}: no reference reaches it and it is not on tools/asset_graph_allow.json")


def run_fixture(allow=None):
    """(findings printed, exit code): the empty release and the fixture release, with the allow list judged across both."""
    allow = load_allow() if allow is None else allow
    used, total = set(), 0
    tmp = Path(tempfile.mkdtemp(prefix="jhw-asset-graph-"))
    try:
        for name, release in (("empty", None), ("fixture", FIXTURE_RELEASE)):
            out = tmp / name
            unrenamed = build_site(out, release)
            res = audit(out, allow=allow, site_root=ROOT / "site",
                        ignore_dangling=("fonts/*",) if unrenamed else ())
            report(res, f"[{name}] ")
            if unrenamed:
                print(f"asset-graph: [{name}] the font venv is not installed here; fonts/ references not checked")
            print(f"asset-graph: [{name}] {res.files} file(s), {res.refs} reference(s), "
                  f"{len(res.dangling)} dangling, {len(res.orphans)} orphan(s)")
            used |= res.allow_used
            total += len(res.dangling) + len(res.orphans)
        stale = stale_allow(allow, used)
        for s in stale:
            print(f"ASSET-GRAPH ALLOW-STALE {s}: nothing in either build needs this entry any more")
        total += len(stale)
        return total
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", nargs="?", help="a built public site directory")
    ap.add_argument("--fixture", action="store_true", help="build the empty release and the fixture release, check both")
    ap.add_argument("--stale", action="store_true", help="with BUILD_DIR: also fail on allow-list entries this build does not need")
    ap.add_argument("--allow", default=str(ALLOW_FILE), help="allow list (JSON with an \"orphans\" object of glob: reason)")
    ap.add_argument("--base-url", default=feeds.BASE_URL)
    a = ap.parse_args(argv)
    if bool(a.build) == a.fixture:
        ap.error("give a build directory or --fixture, not both and not neither")
    try:
        allow = load_allow(Path(a.allow))
        if a.fixture:
            return 1 if run_fixture(allow) else 0
        build = Path(a.build)
        if not build.is_dir():
            print(f"asset-graph: {build} is not a directory")
            return 2
        res = audit(build, a.base_url, allow, site_root=ROOT / "site")
    except (RuntimeError, OSError, ValueError) as e:
        print(f"asset-graph: could not run: {e}")
        return 2
    report(res)
    stale = stale_allow(allow, res.allow_used) if a.stale else []
    for s in stale:
        print(f"ASSET-GRAPH ALLOW-STALE {s}: this build does not need the entry")
    print(f"asset-graph: {res.files} file(s), {res.refs} reference(s), {len(res.dangling)} dangling, "
          f"{len(res.orphans)} orphan(s)" + (f", {len(stale)} stale allow entr{'y' if len(stale) == 1 else 'ies'}" if a.stale else ""))
    return 1 if (res.dangling or res.orphans or stale) else 0


if __name__ == "__main__":
    sys.exit(main())
