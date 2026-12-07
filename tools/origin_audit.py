#!/usr/bin/env python3
"""Prove a built public site is self-contained and its pages carry the document basics (JHW #698).

    python3 tools/origin_audit.py BUILD_DIR [--base-url URL]   # audit a built site
    python3 tools/origin_audit.py --fixture                     # build a fixture release, then audit it

tools/build_public.py promises a noindex, self-contained site: no analytics script, font CDN or tracking
pixel may leak a reader's visit to a third party. This audit fails (exit 1) on any reference to another origin in
  - HTML: src, href, srcset, poster, action, formaction, data, xlink:href and a meta refresh URL, plus inline
    <style> and <script> bodies and style attributes;
  - CSS: url() and @import;
  - JavaScript (.js, .mjs, sw.js, inline scripts): any string or template that holds an absolute or
    protocol-relative URL, which covers fetch, XMLHttpRequest, WebSocket, EventSource, importScripts,
    sendBeacon, import() and static imports (comments are skipped);
  - the web manifest (every string value), feed.xml and sitemap.xml.
The site's own origin (BASE_URL in tools/feeds.py, or --base-url) is never another origin. XML and SVG
namespace identifiers (NAMESPACE_URIS) are names, not addresses, and are not requested. An outbound link
the author put there on purpose is listed, with a reason, in tools/origin-audit-allow.json; an entry that
nothing in the build uses is itself a finding, and the list may not grow past its recorded ceiling, so it
can only shrink.

Each built HTML page must also have: <meta charset> as the first element of <head>, <html lang>, a
non-empty <title>, a viewport meta, the noindex robots meta, and no inline event handler (onclick=...) when
the Content-Security-Policy in the build's _headers does not allow inline scripts (the policy is read from
_headers, not assumed; a build with no policy there is a finding).

A clean run (exit 0) shows that no accidental reference of the kinds above is present. It is not a proof against
deliberately obfuscated ones: the scanners read HTML, CSS, JavaScript and XML with small, tested parsers, so unusual
spellings (a JavaScript lexer ambiguity, a URL form browsers normalise in rare ways, a `_headers` pattern syntax the
matcher does not model) can escape them. Each gap found in review has been closed with a test; docs/check.md lists
the approach and its limits.

Exit 0 clean, 1 findings, 2 could not run. Stdlib only; --fixture needs the build's own dependencies.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import html
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

ALLOW_FILE = ROOT / "tools" / "origin-audit-allow.json"
FIXTURE_RELEASE = ROOT / "tests" / "fixtures" / "image-audit-release.json"

# Namespace identifiers: names that appear in xmlns attributes and createElementNS calls and are never fetched.
NAMESPACE_URIS = frozenset({
    "http://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xhtml",
    "http://www.w3.org/1999/xlink",
    "http://www.w3.org/2005/Atom",
    "http://www.sitemaps.org/schemas/sitemap/0.9",
})

HTML_URL_ATTRS = {"src", "href", "poster", "action", "formaction", "data", "xlink:href", "background", "cite"}
# An absolute URL, or a protocol-relative one whose host has a dot (so "a//b" and "//" alone are not hits).
URL_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:(?:https?|wss?|ftp):)?//(?:\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)(?::\d+)?"
    r"(?:\.[A-Za-z0-9-]+)*[^\s\"'`<>()\\]*", re.I)
ABS_RE = re.compile(r"^\s*(?:(?:https?|wss?|ftp):)?//", re.I)
# A quoted url() runs to its closing quote (parentheses and the other quote are part of it); an unquoted one to `)`.
CSS_URL_RE = re.compile(r"""url\(\s*(?:"((?:[^"\\\n]|\\[\s\S])*)"|'((?:[^'\\\n]|\\[\s\S])*)'|((?:\\[0-9A-Fa-f]{1,6}[ \t\n\f]?|\\[\s\S]|[^)\s'"\\])*))\s*\)""", re.I)
CSS_IMPORT_RE = re.compile(r"@import\s+(?:url\(\s*)?(['\"]?)\s*([^'\")\s;]+)", re.I)
CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
XMLNS_DECL_RE = re.compile(r"\sxmlns(?::[\w.-]+)?\s*=\s*([\"'])(.*?)\1", re.S)
XML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
# Every type the HTML standard runs as a classic script, plus modules; any other type is a data block.
JS_EXECUTABLE = {"", "module", "application/ecmascript", "application/javascript", "application/x-ecmascript",
                 "application/x-javascript", "text/ecmascript", "text/javascript", "text/javascript1.0",
                 "text/javascript1.1", "text/javascript1.2", "text/javascript1.3", "text/javascript1.4",
                 "text/javascript1.5", "text/jscript", "text/livescript", "text/x-ecmascript", "text/x-javascript"}


class AuditError(Exception):
    pass


# ----------------------------------------------------------------------------------------- origins

def site_origin(base_url: str | None = None) -> str:
    if base_url is None:
        import feeds
        base_url = feeds.BASE_URL
    parts = urlsplit(base_url)
    if not parts.scheme or not parts.netloc:
        raise AuditError(f"base URL has no scheme and host: {base_url!r}")
    return _origin_of(base_url)


def _origin_of(url: str) -> str:
    """scheme://host[:port] with the scheme's default port dropped, as a browser compares origins."""
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    try:
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return url.lower()
    if port is not None and port != {"http": 80, "https": 443, "ws": 80, "wss": 443, "ftp": 21}.get(scheme):
        host = f"{host}:{port}"
    return f"{scheme}://{host}"


def _browser_spelling(url: str) -> str:
    """The URL as a browser reads it: leading/trailing C0 and space trimmed, tabs and newlines removed,
    and backslashes taken as slashes (for the http(s)/ws(s)/ftp schemes this audit cares about)."""
    url = url.strip("".join(chr(c) for c in range(0x21)))
    url = re.sub(r"[\t\n\r]", "", url)
    return url.replace("\\", "/") if re.match(r"^(?:[A-Za-z]+:)?[\\/]{2}", url) else url


def external(url: str, origin: str) -> bool:
    """True when `url` is an absolute or protocol-relative address that is neither this site nor a namespace."""
    url = _browser_spelling(url)
    if not ABS_RE.match(url):
        return False
    if url.startswith("//"):
        url = urlsplit(origin).scheme + ":" + url
    return _origin_of(url) != origin


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


# ------------------------------------------------------------------------------------------- CSS

_CSS_ESCAPE_RE = re.compile(r"\\(?:([0-9A-Fa-f]{1,6})(?:\r\n|[ \t\r\n\f])?|(\r\n|[\s\S]))")


def css_unescape(text: str) -> str:
    def one(m):
        if m.group(1):
            code = int(m.group(1), 16)
            return chr(code) if 0 < code <= 0x10FFFF else "\ufffd"
        return "" if m.group(2) in ("\n", "\r\n", "\r", "\f") else m.group(2)
    return _CSS_ESCAPE_RE.sub(one, text)


def css_refs(css: str) -> list[tuple[int, str, str]]:
    """(offset, kind, url) for every url() and @import in css, comments blanked first."""
    css = CSS_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), css)
    found = []
    for m in CSS_URL_RE.finditer(css):
        group = next((g for g in (1, 2, 3) if m.group(g) is not None), 3)
        found.append((m.start(group), "css url()", css_unescape(m.group(group) or "")))
    for m in CSS_IMPORT_RE.finditer(css):
        found.append((m.start(2), "css @import", css_unescape(m.group(2))))
    return found


# ------------------------------------------------------------------------------------ JavaScript

_REGEX_PREV = set("(,=:[!&|?{};+-*%<>~^") | {""}
_REGEX_WORDS = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do", "instanceof"}


def js_strings(src: str) -> list[tuple[int, str]]:
    """(offset, text) of each string and template literal in JavaScript source.

    Comments are skipped and regular-expression literals are stepped over, so a URL in a comment is not a
    finding and a quote inside a regex does not open a string.  Template literals are returned whole,
    `${...}` included: an address written inside one is still an address.
    """
    out, i, n = [], 0, len(src)
    prev = ""      # last significant character
    parens: list[bool] = []   # one entry per open "(": does it follow if/while/for/with?
    closed_control = False    # the last ")" closed such a condition, so a "/" after it starts a regex
    prev2 = ""     # the one before it (`n++ / 2` divides; `= /x/` starts a regex)
    word = ""      # last identifier-ish token (to tell `return /x/` from `a / b`)
    while i < n:
        c = src[i]
        if c in " \t\r\n":
            i += 1
            continue
        if src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        if c in "'\"`":
            j, depth = i + 1, 0
            while j < n:
                d = src[j]
                if d == "\\":
                    j += 2
                    continue
                if c == "`" and src.startswith("${", j):
                    depth += 1
                    j += 2
                    continue
                if c == "`" and d == "}" and depth:
                    depth -= 1
                if d == c and not depth:
                    break
                if d == "\n" and c != "`":
                    break
                j += 1
            out.append((i + 1, src[i + 1:j]))
            i, prev, prev2, word = j + 1, c, prev, ""
            continue
        if c == "/" and ((prev in _REGEX_PREV and not (prev and prev in "+-" and prev2 == prev))
                         or (word in _REGEX_WORDS and prev2 != ".")
                         or (prev == ")" and closed_control)):
            j, in_class = i + 1, False
            while j < n and src[j] != "\n":
                d = src[j]
                if d == "\\":
                    j += 2
                    continue
                if d == "[":
                    in_class = True
                elif d == "]":
                    in_class = False
                elif d == "/" and not in_class:
                    break
                j += 1
            i, prev, prev2, word = j + 1, "x", prev, ""
            continue
        if c.isalnum() or c in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            word, prev, prev2, i = src[i:j], "x", prev, j
            continue
        if c == "(":
            parens.append(word in ("if", "while", "for", "with"))
        elif c == ")":
            closed_control = parens.pop() if parens else False
        prev, prev2, word = c, prev, ""
        i += 1
    return out


_ESCAPE_RE = re.compile(r"\\(?:u\{([0-9A-Fa-f]+)\}|u([0-9A-Fa-f]{4})|x([0-9A-Fa-f]{2})|(\r\n|[\s\S]))")
_SIMPLE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def js_unescape(text: str) -> str:
    """The value a JavaScript string literal's body evaluates to: `https:\\/\\/x` and `\\x68ttp` read as written."""
    def one(m):
        code = m.group(1) or m.group(2) or m.group(3)
        if code:
            try:
                return chr(int(code, 16))
            except ValueError:
                return m.group(0)
        ch = m.group(4)
        return "" if ch in ("\n", "\r\n", "\r") else _SIMPLE_ESCAPES.get(ch, ch)
    return _ESCAPE_RE.sub(one, text)


_NS_CALL_RE = re.compile(
    r"(?:createElementNS|createAttributeNS|setAttributeNS|getAttributeNS|hasAttributeNS|removeAttributeNS|"
    r"getElementsByTagNameNS|createDocument|isDefaultNamespace)\s*\(\s*$")
_NS_DECL_RE = re.compile(r"\b(?:const|let|var)\s+[\w$]+\s*=\s*$")   # `const ns = "http://www.w3.org/2000/svg"`
_XMLNS_BEFORE_RE = re.compile(r"xmlns(?::[\w.-]+)?\s*=\s*[\"']?$", re.I)


def _namespace_use(src: str, offset: int, text: str, decoded: str, m) -> bool:
    """True when this match is a namespace identifier in a namespace position, which is a name and not a request:
    the whole first argument of a *NS call, a constant declared as the whole identifier, or the value of an
    xmlns attribute written inside a string."""
    if decoded[m.start():m.end()].rstrip(".,;") not in NAMESPACE_URIS:
        return False
    if _XMLNS_BEFORE_RE.search(decoded[:m.start()][-40:]):
        return True
    if not (m.start() == 0 and m.end() == len(decoded)):
        return False
    before = src[:offset - 1][-80:]
    return bool(_NS_CALL_RE.search(before) or _NS_DECL_RE.search(before))


def js_refs(src: str) -> list[tuple[int, str, str]]:
    found = []
    for offset, text in js_strings(src):
        # An address is matched in the decoded value, so an escaped spelling cannot hide it; the finding
        # points at the start of the literal.
        decoded = js_unescape(text)
        for m in URL_RE.finditer(decoded):
            if not _namespace_use(src, offset, text, decoded, m):
                found.append((offset, "script address", m.group(0)))
    return found


# ----------------------------------------------------------------------------------------- HTML

class Page(HTMLParser):
    """Collect what the audit needs from one HTML page, with line numbers."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs: list[tuple[int, str, str]] = []      # (line, kind, url)
        self.handlers: list[tuple[int, str, str]] = []   # (line, description, attribute value)
        self.inline_css: list[tuple[int, str]] = []
        self.inline_js: list[tuple[int, str]] = []
        self.js_urls: list[tuple[int, str, str]] = []    # javascript: URLs: script, not an address
        self.srcdocs: list[tuple[int, str]] = []         # iframe srcdoc: a whole HTML document inside an attribute
        self.inline_json: list[tuple[int, str]] = []     # import maps and speculation rules
        self.head_children: list[str] = []
        self.in_head = False
        self.head_first: tuple[str, dict] | None = None
        self.html_lang: str | None = None
        self.title = ""
        self._in_title = False
        self._svg = 0
        self._raw: tuple[str, int, dict] | None = None
        self._buf: list[str] = []
        self.metas: list[dict] = []

    def _record(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        line = self.getpos()[0]
        for k, v in a.items():
            if k.startswith("on") and len(k) > 2:
                self.handlers.append((line, f"<{tag} {k}=...>", v))
            elif k == "srcdoc" and v:
                self.srcdocs.append((line, v))
            elif k == "ping":
                for url in v.split():
                    self.refs.append((line, f"<{tag} {k}>", url))
            elif k in HTML_URL_ATTRS and v:
                if re.sub(r"[\x00-\x20]", "", v)[:11].lower() == "javascript:":
                    self.js_urls.append((line, f"<{tag} {k}=javascript:>", unquote(re.sub(r"^[\x00-\x20]*javascript:", "", v, flags=re.I))))
                else:
                    self.refs.append((line, f"<{tag} {k}>", v))
            elif k == "srcset" or (k == "imagesrcset"):
                for part in v.split(","):
                    token = part.strip().split()
                    if token:
                        self.refs.append((line, f"<{tag} {k}>", token[0]))
            elif k == "style" and v:
                self.inline_css.append((line, v))
        if tag == "meta":
            self.metas.append(a)
            if a.get("http-equiv", "").lower() == "refresh":
                m = re.match(r"\s*[\d.]*\s*(?:[;,]\s*|\s+)?(?:url\s*=\s*)?['\"]?([^'\";]*)", a.get("content", ""), re.I)
                if m and m.group(1).strip() and not re.fullmatch(r"[\d.\s]*", m.group(1)):
                    self.refs.append((line, "<meta refresh>", m.group(1)))
        return a, line

    def handle_starttag(self, tag, attrs):
        a, line = self._record(tag, attrs)
        if tag == "html":
            self.html_lang = a.get("lang")
        elif tag == "head":
            self.in_head = True
        elif self.in_head and self.head_first is None:
            self.head_first = (tag, a)
        if tag == "svg":
            self._svg += 1
        if tag == "title" and not self._svg:   # an SVG <title> labels the drawing, not the document
            self._in_title = True
        if tag in ("style", "script"):
            self._raw = (tag, line, a)
            self._buf = []

    def handle_startendtag(self, tag, attrs):
        a, line = self._record(tag, attrs)
        if self.in_head and self.head_first is None:
            self.head_first = (tag, a)

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "title":
            self._in_title = False
        elif tag == "svg" and self._svg:
            self._svg -= 1
        elif self._raw and tag == self._raw[0]:
            kind, line, a = self._raw
            body = "".join(self._buf)
            if kind == "style":
                self.inline_css.append((line, body))
            elif a.get("type", "").split(";")[0].strip().lower() in JS_EXECUTABLE:
                self.inline_js.append((line, body))
            elif a.get("type", "").split(";")[0].strip().lower() in ("importmap", "speculationrules"):
                self.inline_json.append((line, body))
            self._raw = None

    def handle_data(self, data):
        if self._raw:
            self._buf.append(data)
        elif self._in_title:
            self.title += data


def _parse_csp(value: str) -> dict[str, list[str]]:
    directives: dict[str, list[str]] = {}
    for part in value.split(";"):
        bits = part.strip().split()
        if bits:
            directives.setdefault(bits[0].lower(), bits[1:])
    return directives


def csp_blocks(headers_text: str) -> list[tuple[str, dict[str, list[str]]]]:
    """(path pattern, directives) for every Content-Security-Policy header in a _headers file.

    A line that starts in column 0 names a path pattern; the indented lines under it are its headers.
    Rules that match a path add to one another, and the browser enforces every policy it receives.
    """
    blocks, pattern = [], "/*"
    for line in headers_text.splitlines():
        if not line.strip() or line.lstrip().startswith("#") and not line[:1].isspace():
            continue
        m = re.match(r"\s*Content-Security-Policy:\s*(.+)$", line, re.I)
        if not line[:1].isspace() and not m:
            pattern = line.strip()
            continue
        if m:
            for policy in m.group(1).split(","):   # a comma separates policies delivered in one header value
                if policy.strip():
                    blocks.append((pattern, _parse_csp(policy)))
    return blocks


def _pattern_matches(pattern: str, path: str) -> bool:
    # `*` is a splat; `:name` is a placeholder matching one path segment (Cloudflare Pages _headers syntax)
    pieces = []
    for part in pattern.split("*"):
        pieces.append("[^/]+".join(re.escape(x) for x in re.split(r"(?<=/):[A-Za-z_][A-Za-z0-9_]*", part)))
    regex = "^" + ".*".join(pieces) + "$"
    candidates = {path}
    if path.endswith("index.html"):
        candidates.add(path[:-len("index.html")])
        candidates.add(path[:-len("/index.html")] or "/")
    elif path.endswith(".html"):   # Cloudflare Pages serves /contact.html as /contact
        candidates.add(path[:-len(".html")])
    return any(re.match(regex, c) for c in candidates)


def csp_handler_policy(headers_text: str, path: str = "/") -> list[dict] | None:
    """How each policy that applies to `path` treats inline event-handler attributes; None when there is no policy.

    `'unsafe-inline'` allows them only when the same source list has no hash, nonce or 'strict-dynamic':
    browsers ignore it then.  `'unsafe-hashes'` allows exactly the handlers whose sha256/384/512 is listed.
    A policy with no script rule restricts nothing; an empty source list blocks everything.
    """
    blocks = csp_blocks(headers_text)
    if not blocks:
        return None
    policies = []
    for pattern, directives in blocks:
        if not _pattern_matches(pattern, path):
            continue
        for name in ("script-src-attr", "script-src", "default-src"):   # an empty list is a policy too
            if name in directives:
                sources = directives[name]
                break
        else:   # the policy says nothing about scripts, so it restricts none
            policies.append({"unsafe_inline": True, "unsafe_hashes": False, "hashes": set()})
            continue
        lowered = [x.lower() for x in sources]
        hashes = {x.strip("'") for x in sources if re.match(r"'sha(256|384|512)-", x, re.I)}
        nonce_or_hash = bool(hashes) or any(x.startswith("'nonce-") or x == "'strict-dynamic'" for x in lowered)
        policies.append({"unsafe_inline": "'unsafe-inline'" in lowered and not nonce_or_hash,
                         "unsafe_hashes": "'unsafe-hashes'" in lowered, "hashes": hashes})
    return policies


def handler_allowed(policies: list[dict], value: str) -> bool:
    """A handler runs only when every policy that applies to the page allows it."""
    def one(policy):
        if policy["unsafe_inline"]:
            return True
        if policy["unsafe_hashes"]:
            for algo in ("sha256", "sha384", "sha512"):
                digest = base64.b64encode(hashlib.new(algo, value.encode("utf-8")).digest()).decode("ascii")
                if f"{algo}-{digest}" in policy["hashes"]:
                    return True
        return False
    return all(one(p) for p in policies)


_NON_SOURCE_DIRECTIVES = {"sandbox", "require-trusted-types-for", "trusted-types", "report-to", "plugin-types",
                          "upgrade-insecure-requests", "block-all-mixed-content"}
_LOCAL_SCHEMES = {"data:", "blob:", "mediastream:", "filesystem:"}


def csp_hosts(headers_text: str, origin: str) -> list[str]:
    """Every source expression of the policy that names another origin or allows any host."""
    own_host = urlsplit(origin).netloc.lower()
    found = []
    for name, sources in ((n, src) for _, d in csp_blocks(headers_text) for n, src in d.items()):
        if name in _NON_SOURCE_DIRECTIVES:
            continue
        if name == "report-uri":   # URL references, not source expressions: a relative one is on this origin
            found.extend(u for u in sources if external(urljoin(origin + "/", u), origin))
            continue
        for src in sources:
            low = src.lower()
            if low.startswith("'") or low in _LOCAL_SCHEMES:
                continue
            if low == "*" or low.endswith(":") and "//" not in low:   # any host, or a whole scheme such as https:
                found.append(src)
            elif "//" in low or low.startswith("//"):
                if external(src if re.match(r"^(?:\w+:)?//", low) else "//" + src, origin):
                    found.append(src)
            elif low.split("/", 1)[0] != own_host and not low.startswith("/"):   # a bare host such as cdn.example
                found.append(src)
    return found


def basics(page: Page) -> list[str]:
    out = []
    first = page.head_first
    if not first or first[0] != "meta" or "charset" not in first[1]:
        out.append("<meta charset> is not the first element of <head>")
    elif not first[1]["charset"].strip():
        out.append("<meta charset> names no encoding")
    if not (page.html_lang or "").strip():
        out.append("<html> has no lang")
    if not page.title.strip():
        out.append("<title> is missing or empty")
    if not any(m.get("name", "").lower() == "viewport" and m.get("content", "").strip() for m in page.metas):
        out.append("no viewport meta")
    if not any(m.get("name", "").lower() == "robots" and "noindex" in re.split(r"[\s,]+", m.get("content", "").lower()) for m in page.metas):
        out.append("no robots meta with noindex")
    return out


# ------------------------------------------------------------------------------------------ audit

def load_allow(path: Path = ALLOW_FILE) -> tuple[list[dict], int]:
    """(entries, ceiling). Raises AuditError for a malformed file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        entries, ceiling = data["allow"], data["ceiling"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise AuditError(f"{path} cannot be read: {exc}") from exc
    if not isinstance(entries, list) or not isinstance(ceiling, int) or isinstance(ceiling, bool):
        raise AuditError(f"{path}: 'allow' must be a list and 'ceiling' an integer")
    for e in entries:
        if not isinstance(e, dict) or not all(isinstance(e.get(k), str) and e[k].strip() for k in ("file", "url", "reason")):
            raise AuditError(f"{path}: every entry needs a non-empty file, url and reason: {e!r}")
    return entries, ceiling


def allow_problems(entries: list[dict], ceiling: int) -> list[str]:
    problems = []
    if len(entries) > ceiling:
        problems.append(f"allow list has {len(entries)} entries, more than its ceiling of {ceiling}: it can only shrink")
    seen = set()
    for e in entries:
        key = (e["file"], e["url"])
        if key in seen:
            problems.append(f"allow list entry repeated: {e['file']} {e['url']}")
        seen.add(key)
    return problems


def audit_build(build: Path, origin: str, allow: list[dict]) -> tuple[int, list[str]]:
    """(number of files read, findings) for the built site under build."""
    build = Path(build)
    allowed = {(e["file"], e["url"]): False for e in allow}
    problems: list[str] = []
    files = 0

    def report(rel, line, kind, url):
        key = (rel, url.strip())
        if key in allowed:
            allowed[key] = True
            return
        problems.append(f"{rel}:{line}: {kind} reaches another origin: {url.strip()[:120]}")

    def check(rel, text, refs):
        for offset, kind, url in refs:
            if external(url, origin):
                report(rel, line_of(text, offset) if isinstance(offset, int) else offset, kind, url)

    def scan_html(rel, text, base, full):
        page = Page()
        page.feed(text)
        page.close()
        for line, what, url in page.refs:
            if external(url, origin):
                report(rel, base + line, what, url)
        for line, css in page.inline_css:
            for offset, what, url in css_refs(css):
                if external(url, origin):
                    report(rel, base + line + css.count("\n", 0, offset), what, url)
        for line, js in page.inline_js:
            for offset, what, url in js_refs(js):
                if external(url, origin):
                    report(rel, base + line + js.count("\n", 0, offset), what, url)
        for line, body in page.inline_json:
            try:
                strings = _json_strings(json.loads(body))
            except ValueError as exc:
                problems.append(f"{rel}:{base + line}: import map or speculation rules are not valid JSON: {exc}")
                continue
            for string in strings:
                if external(string, origin):
                    report(rel, base + line, "import map or speculation rules", string)
        for line, what, value in page.handlers:   # whatever the policy permits, a handler is still script
            for offset, kind2, url in js_refs(value):
                if external(url, origin):
                    report(rel, base + line, f"{what} script address", url)
            policies = csp_handler_policy(headers, "/" + rel)
            if policies is not None and not handler_allowed(policies, value):
                problems.append(f"{rel}:{base + line}: inline event handler {what}; the Content-Security-Policy forbids it")
        for line, what, code in page.js_urls:
            for offset, kind2, url in js_refs(code):
                if external(url, origin):
                    report(rel, base + line, f"{what} script address", url)
        for line, doc in page.srcdocs:   # an iframe's srcdoc is a page of its own, read the same way
            scan_html(rel, doc, base + line - 1, False)
        if full:
            if csp_blocks(headers) and not csp_handler_policy(headers, "/" + rel):
                problems.append(f"{rel}: no Content-Security-Policy in _headers applies to this page")
            for problem in basics(page):
                problems.append(f"{rel}: {problem}")

    headers_path = build / "_headers"
    headers = headers_path.read_text(encoding="utf-8") if headers_path.is_file() else ""
    if not csp_blocks(headers):
        problems.append("_headers: no Content-Security-Policy (the build promises one, #674)")
    for url in csp_hosts(headers, origin):
        problems.append(f"_headers: Content-Security-Policy names another origin: {url}")

    for path in sorted(p for p in build.rglob("*") if p.is_file()):
        rel = path.relative_to(build).as_posix()
        suffix = path.suffix.lower()
        name = path.name.lower()
        if suffix in (".html", ".htm"):
            kind = "html"
        elif suffix == ".css":
            kind = "css"
        elif suffix in (".js", ".mjs", ".cjs"):
            kind = "js"
        elif suffix == ".webmanifest" or name == "manifest.json":
            kind = "manifest"
        elif suffix == ".xml":
            kind = "xml"
        else:
            continue
        files += 1
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            problems.append(f"{rel}: cannot be read as text: {exc}")
            continue
        if kind == "css":
            check(rel, text, css_refs(text))
        elif kind == "js":
            check(rel, text, js_refs(text))
        elif kind == "manifest":
            try:
                strings = _json_strings(json.loads(text))
            except ValueError as exc:
                problems.append(f"{rel}: not valid JSON: {exc}")
                continue
            for s in strings:
                if external(s, origin):
                    report(rel, 1, "manifest value", s)
        elif kind == "xml":
            clean = XML_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
            clean = html.unescape(clean)   # `https:&#47;&#47;x` is an address once decoded
            # xmlns declarations name a vocabulary; they are the one place a namespace identifier is not an address
            clean = XMLNS_DECL_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)) if m.group(2) in NAMESPACE_URIS else m.group(0), clean)
            for m in URL_RE.finditer(clean):
                if external(m.group(0), origin):   # the feed and sitemap may name only the site's own origin: no allow list
                    problems.append(f"{rel}:{line_of(clean, m.start())}: address reaches another origin: {m.group(0)[:120]}")
        else:
            scan_html(rel, text, 0, True)
    for (rel, url), used in allowed.items():
        if not used:
            problems.append(f"allow list entry unused (remove it): {rel} {url}")
    return files, problems


def _json_strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _json_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _json_strings(v)]
    return []


def build_fixture(out: Path, release: Path = FIXTURE_RELEASE) -> None:
    proc = subprocess.run([sys.executable, str(ROOT / "tools" / "build_public.py"), str(out),
                           "--release", str(release)], cwd=str(ROOT), capture_output=True, text=True)
    # Exit 3 is the font-rename warning (no font venv on this machine); the font is not an address.
    font_only = proc.returncode == 3 and "the embedded font was not renamed" in proc.stdout
    if proc.returncode and not font_only:
        raise RuntimeError(f"build_public.py exit {proc.returncode}: {(proc.stderr or proc.stdout).strip()[-400:]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", nargs="?", help="a built public site directory")
    ap.add_argument("--fixture", action="store_true", help="build the fixture release list, then audit that build")
    ap.add_argument("--release", default=str(FIXTURE_RELEASE), help="release list for --fixture")
    ap.add_argument("--base-url", help="the site's own origin (default: BASE_URL in tools/feeds.py)")
    ap.add_argument("--allow", default=str(ALLOW_FILE), help="allow list (default tools/origin-audit-allow.json)")
    a = ap.parse_args(argv)
    if bool(a.build) == a.fixture:
        ap.error("give a build directory or --fixture, not both and not neither")
    if a.fixture and a.base_url:
        ap.error("--base-url applies to a prebuilt directory; the fixture build writes its feed at the default origin")
    tmp = None
    try:
        origin = site_origin(a.base_url)
        entries, ceiling = load_allow(Path(a.allow))
        if a.fixture:
            tmp = Path(tempfile.mkdtemp(prefix="jhw-origin-audit-"))
            build = tmp / "out"
            build_fixture(build, Path(a.release))
        else:
            build = Path(a.build)
            if not build.is_dir():
                print(f"origin-audit: {build} is not a directory")
                return 2
        files, problems = audit_build(build, origin, entries)
        problems = allow_problems(entries, ceiling) + problems
    except (AuditError, RuntimeError) as e:
        print(f"origin-audit: could not run: {e}")
        return 2
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    if not files:
        print("origin-audit: FAIL (no HTML, CSS, script, manifest or XML files in the build; the audit would prove nothing)")
        return 1
    for p in problems:
        print(f"ORIGIN-AUDIT {p}")
    print(f"origin-audit: {files} file(s), {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
