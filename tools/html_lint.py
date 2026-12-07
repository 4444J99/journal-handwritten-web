#!/usr/bin/env python3
"""Validate the HTML pages shipped by the reader and Studio (#679).

    python3 tools/html_lint.py
    python3 tools/html_lint.py --root PATH

The checker uses only :mod:`html.parser`.  It checks every ``*.html`` file
under ``site/`` (including generated edition and public pages) and the Studio
entry page.  Findings cover mismatched or unclosed tags, duplicate ids,
missing fragment/label/ARIA targets, and the document-level accessibility
requirements for language, viewport metadata and image alternatives.
"""
from __future__ import annotations

import argparse
import ast
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input",
                  "link", "meta", "param", "source", "track", "wbr"})
# End tags HTML lets authors omit; an open one is closed silently, never reported.
OPTIONAL_END = frozenset({"li", "p", "dd", "dt", "td", "th", "tr", "option", "optgroup",
                          "thead", "tbody", "tfoot"})
# start tag -> open elements (at the top of the stack) it closes implicitly
IMPLIED_CLOSE = {
    "li": {"li"}, "dd": {"dd", "dt"}, "dt": {"dd", "dt"},
    "td": {"td", "th"}, "th": {"td", "th"}, "tr": {"td", "th", "tr"},
    "tbody": {"td", "th", "tr", "thead", "tbody"}, "tfoot": {"td", "th", "tr", "thead", "tbody"},
    "option": {"option"}, "optgroup": {"option", "optgroup"},
}
P_CLOSERS = frozenset({"address", "article", "aside", "blockquote", "details", "div", "dl",
                       "fieldset", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
                       "header", "hr", "main", "nav", "ol", "p", "pre", "section", "table", "ul"})
FOREIGN = frozenset({"svg", "math"})


class MarkupParser(HTMLParser):
    """Collect structural and reference facts while parsing one document."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, int]] = []
        self.ids: dict[str, int] = {}
        self.targets: list[tuple[str, str, int]] = []
        self.problems: list[tuple[int, str]] = []
        self.html_seen = False
        self.lang = False
        self.viewport = False

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        line = self.getpos()[0]
        values = {name.lower(): value for name, value in attrs}
        if tag == "html":
            self.html_seen = True
            self.lang = bool((values.get("lang") or "").strip())
        if tag == "meta" and (values.get("name") or "").lower() == "viewport":
            self.viewport = "content" in values and bool((values.get("content") or "").strip())
        if tag == "img" and "alt" not in values:
            self.problems.append((line, "image is missing alt"))
        ident = values.get("id")
        if ident is not None:
            if ident in self.ids:
                self.problems.append((line, f'duplicate id "{ident}" (first at line {self.ids[ident]})'))
            else:
                self.ids[ident] = line
        for attr in ("for", "aria-labelledby"):
            if values.get(attr):
                for target in values[attr].split():
                    self.targets.append((attr, target, line))
        href = values.get("href") or ""
        if href.startswith("#") and len(href) > 1:
            self.targets.append(("href", unquote(href[1:]), line))
        if tag not in VOID:
            closes = IMPLIED_CLOSE.get(tag, set()) | ({"p"} if tag in P_CLOSERS else set())
            while self.stack and self.stack[-1][0] in closes:
                self.stack.pop()
            self.stack.append((tag, line))

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        tag = tag.lower()
        # A trailing slash closes only void and foreign (svg/math) elements; on an
        # ordinary element the browser ignores it and the element stays open.
        foreign = any(name in FOREIGN for name, _ in self.stack)
        if tag not in VOID and foreign:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        line = self.getpos()[0]
        if tag in VOID:
            self.problems.append((line, f'unexpected closing tag </{tag}>'))
        elif not self.stack:
            self.problems.append((line, f'unexpected closing tag </{tag}>'))
        elif tag in {name for name, _ in self.stack} and self._pop_optional(tag):
            pass
        elif self.stack[-1][0] != tag:
            open_tag, open_line = self.stack[-1]
            self.problems.append((line, f'closing </{tag}> does not match <{open_tag}> at line {open_line}'))
            # Recover at a matching ancestor so one mistake does not obscure the rest.
            matching = next((i for i in range(len(self.stack) - 1, -1, -1)
                             if self.stack[i][0] == tag), None)
            if matching is not None:
                del self.stack[matching:]
        else:
            self.stack.pop()

    def _pop_optional(self, tag: str) -> bool:
        """Close omitted-end-tag elements above ``tag``; True if ``tag`` was reached."""
        i = len(self.stack) - 1
        while i >= 0 and self.stack[i][0] != tag and self.stack[i][0] in OPTIONAL_END:
            i -= 1
        if i >= 0 and self.stack[i][0] == tag:
            del self.stack[i:]
            return True
        return False

    def finish(self) -> list[tuple[int, str]]:
        for tag, line in reversed(self.stack):
            if tag in OPTIONAL_END:
                continue
            self.problems.append((line, f'unclosed <{tag}>'))
        if not self.html_seen:
            self.problems.append((1, "missing html element"))
        elif not self.lang:
            self.problems.append((1, "html element is missing a non-empty lang"))
        if not self.viewport:
            self.problems.append((1, "missing viewport meta with non-empty content"))
        for attr, target, line in self.targets:
            if target not in self.ids:
                self.problems.append((line, f'{attr} target "{target}" does not exist'))
        return sorted(self.problems)


def lint_file(path: Path) -> list[tuple[int, str]]:
    parser = MarkupParser()
    try:
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
    except (OSError, UnicodeError) as exc:
        return [(0, f"cannot read: {exc}")]
    return parser.finish()


def html_paths(root: Path) -> list[Path]:
    paths = list((root / "site").rglob("*.html")) if (root / "site").is_dir() else []
    studio = root / "studio" / "index.html"
    if studio.is_file():
        paths.append(studio)
    return sorted(set(paths))


GENERATED = ("SHELL", "NOT_FOUND")


def generated_pages(root: Path) -> dict[str, str]:
    """Documents ``tools/build_public.py`` writes from string constants (index shell, 404)."""
    source = Path(root) / "tools" / "build_public.py"
    if not source.is_file():
        return {}
    try:
        tree = ast.parse(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError):
        return {}
    pages = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name) and node.targets[0].id in GENERATED:
            try:
                pages[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return pages


def lint_text(text: str) -> list[tuple[int, str]]:
    parser = MarkupParser()
    parser.feed(text)
    parser.close()
    return parser.finish()


def run_check(root: Path = ROOT) -> list[str]:
    root = Path(root)
    findings = []
    for name, text in generated_pages(root).items():
        findings.extend(f"tools/build_public.py:{name}:{line}: {message}" for line, message in lint_text(text))
    for path in html_paths(root):
        rel = path.relative_to(root).as_posix()
        findings.extend(f"{rel}:{line}: {message}" for line, message in lint_file(path))
    return findings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    findings = run_check(args.root)
    for finding in findings:
        print(finding)
    pages = len(html_paths(args.root)) + len(generated_pages(args.root))
    print(f"html lint: {pages} page(s), {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
