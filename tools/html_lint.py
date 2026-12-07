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
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
VOID = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input",
                  "link", "meta", "param", "source", "track", "wbr"})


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
            self.stack.append((tag, line))

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        line = self.getpos()[0]
        if tag in VOID:
            self.problems.append((line, f'unexpected closing tag </{tag}>'))
        elif not self.stack:
            self.problems.append((line, f'unexpected closing tag </{tag}>'))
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

    def finish(self) -> list[tuple[int, str]]:
        for tag, line in reversed(self.stack):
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


def run_check(root: Path = ROOT) -> list[str]:
    root = Path(root)
    findings = []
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
    print(f"html lint: {len(html_paths(args.root))} page(s), {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
