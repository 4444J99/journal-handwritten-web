#!/usr/bin/env python3
"""The public site's _headers file (JHW #674).

The template is site/_headers. Its content-security policy allows only what the reader loads: its own
files, data: and blob: images, fonts and workers, and exactly the inline scripts that are in index.html,
named by hash. A script added to the page later, or injected into it, is refused by the browser and reported.

    python3 tools/public_headers.py INDEX_HTML       # print the headers for that page
"""
import base64, hashlib, re, sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "site" / "_headers"
SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.I | re.S)
EXECUTABLE_TYPES = {"", "text/javascript", "application/javascript", "module"}


def inline_script_hashes(html):
    """CSP source expressions for every executable inline script in `html`, in page order, without repeats."""
    seen = []
    for attrs, body in SCRIPT_RE.findall(html):
        if re.search(r"\bsrc\s*=", attrs, re.I):
            continue
        kind = re.search(r"""\btype\s*=\s*["']?([^"'\s>]*)""", attrs, re.I)
        if (kind.group(1).lower() if kind else "") not in EXECUTABLE_TYPES:
            continue
        digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
        token = f"'sha256-{digest}'"
        if token not in seen:
            seen.append(token)
    return seen


def render(html, scan_tier=False, template=TEMPLATE):
    """The _headers text for a built page: the template, the page's script hashes, and noindex on every path."""
    template = Path(template)
    text = (template if template.is_file() else TEMPLATE).read_text(encoding="utf-8")  # a fixture site without its own file
    text = "\n".join(line for line in text.splitlines() if not line.startswith("#")).strip("\n")
    text = text.replace(" {SCRIPT_HASHES}", "".join(" " + h for h in inline_script_hashes(html)))
    text = text.replace("/*\n", "/*\n  X-Robots-Tag: noindex\n", 1)
    if not scan_tier:
        text = text.replace("/img/w/*\n  Cache-Control: public, max-age=31536000, immutable\n", "")
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n") + "\n"


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    sys.stdout.write(render(Path(argv[1]).read_text(encoding="utf-8")))


if __name__ == "__main__":
    main(sys.argv)
