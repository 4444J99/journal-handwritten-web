#!/usr/bin/env python3
"""Check the documentation's links and the chat records (journal-handwritten-web #499).

    python3 tools/docs_links.py              # report; exit 1 on any problem
    python3 tools/docs_links.py --root PATH  # check another checkout or fixture tree

Two checks, both offline (external URLs are never fetched):

1. Links. Every relative Markdown link and anchor in README.md, CLAUDE.md and docs/**/*.md
   (inline `[text](target)`, images, and reference definitions `[label]: target`) must resolve
   to an existing file or directory, and a `#fragment` on a Markdown target must match a
   heading in it (GitHub's slug rules, including `-1`, `-2` for repeated headings). Fenced
   code blocks and inline code are skipped. A fragment on a non-Markdown target (for example
   `#L12`) is not checked.
2. Chat records. Every `docs/chats/*.md` except README.md, PROCESS.md and PROMPTS.md must be
   named `YYYY-MM-DD-<slug>.md` with a real calendar date, have a row in the table of
   docs/chats/README.md that links to it, and carry the sections Produced, Author decisions,
   Plan / next steps and Status (a heading may add a qualifier after the name, as in
   "Author decisions (stated by him)"). A README row that links to a record that does not
   exist is also a problem.

Legitimate exceptions live in tools/docs_links_allow.txt, one per line, each with a reason:

    <kind> | <file> | <detail> | <reason>

kind is `link` (detail = the link target as the checker reads it: written without the `<>` wrapper,
character references such as `&amp;` decoded), `row`, `section` (detail = the
section name) or `name` (detail = `-`). `#` starts a comment line. An allowlist entry that no
longer matches anything is itself reported, so the list cannot rot.
"""
import argparse
import datetime
import html
import re
import sys
from urllib.parse import unquote
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = Path("tools") / "docs_links_allow.txt"
CHATS = Path("docs") / "chats"
NOT_RECORDS = {"README.md", "PROCESS.md", "PROMPTS.md"}
REQUIRED_SECTIONS = ("Produced", "Author decisions", "Plan / next steps", "Status")
RECORD_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")

INLINE_CODE = re.compile(r"(`+)(?:(?!\1)(?!\n[ \t]*\n).)+?\1", re.S)
FENCE_LINE = re.compile(r"^([ \t]*)((?:>[ \t]*)*)(`{3,}|~{3,})(.*)$")
SETEXT = re.compile(r"^\s{0,3}(=+|-+)\s*$")
ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
REF_USE = re.compile(r"\[([^\]]+)\](?:\[([^\]]*)\])?(?!\()")
INLINE_LINK = re.compile(r"(?:(?<!(?<!\\)\\)!)?(?<!(?<!\\)\\)\[((?:(?!\n[ \t]*\n)[^\[\]]|\[[^\]]*\])*)\]\(\s*(<[^>]*>|(?:\\.|[^()\s\\]|\((?:[^()\s]|\((?:[^()\s]|\([^()\s]*\))*\))*\))*)(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)")
REF_DEF = re.compile(r"^ {0,3}\[(?!\^)((?:[^\]\\\n]|\\.)+)\]:[ \t]*(?:\n[ \t]*)?(<[^>\n]*>|[^\s<]\S*)", re.M)
TABLE_DELIM = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
LIST_ITEM = re.compile(r"^\s{0,3}(?:[-+*]|\d{1,9}[.)])(?:\s|$)")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
EXTERNAL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")


def doc_files(root: Path):
    out = [p for p in (root / "README.md", root / "CLAUDE.md") if p.is_file()]
    docs = root / "docs"
    if docs.is_dir():
        out += sorted(p for p in docs.rglob("*.md") if p.is_file())
    return out


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def blank(buf, start: int, end: int):
    for k in range(start, end):
        if buf[k] != "\n":
            buf[k] = " "


def mask(text: str, inline: bool = False) -> str:
    """The text with what is not rendered Markdown blanked out, newlines kept so line numbers hold.

    Blanked: fenced code blocks (also inside block quotes and list items; a fence closes only on the
    same character, at least as long as the opening one, with nothing after it, and a backtick fence's
    info string has no backtick) and HTML comments. With `inline`, inline code spans are blanked too.
    Everything is decided in one left-to-right scan, so whichever construct starts first wins: a
    `<!--` inside inline code opens no comment, and a fence inside a comment opens no code block.
    """
    buf = list(text)
    n = len(text)
    i = 0
    in_list = False
    prev_blank, in_code = True, False
    while i < n:
        if i == 0 or text[i - 1] == "\n":
            eol = text.find("\n", i)
            eol = n if eol < 0 else eol
            line = text[i:eol]
            if line.strip():
                indented = line.startswith(("    ", "\t"))
                in_code = indented and (in_code or (prev_blank and not in_list))
                prev_blank = False
                if in_code:  # an indented code block: no comment, span or fence starts here
                    i = eol
                    continue
            else:
                prev_blank = True
            m = FENCE_LINE.match(line)
            if m and (len(m.group(1)) < 4 or m.group(2) or in_list) and not (m.group(3)[0] == "`" and "`" in m.group(4)):
                char, length = m.group(3)[0], len(m.group(3))
                j = eol
                while True:
                    nxt = text.find("\n", j + 1)
                    nxt = n if nxt < 0 else nxt
                    if j >= n:
                        break
                    close = FENCE_LINE.match(text[j + 1:nxt])
                    j = nxt
                    if (close and close.group(3)[0] == char and len(close.group(3)) >= length
                            and not close.group(4).strip()):
                        break
                blank(buf, i, min(j, n))
                i = min(j, n)
                continue
            if line.strip():
                if not line.startswith((" ", "\t")):
                    in_list = bool(LIST_ITEM.match(line))
                elif LIST_ITEM.match(line):
                    in_list = True
        c = text[i]
        if c == "\\":
            i += 2
        elif c == "`":
            k = i
            while k < n and text[k] == "`":
                k += 1
            run = k - i
            end = re.compile(r"(?<!`)`{%d}(?!`)" % run)
            stop = re.search(r"\n[ \t]*\n", text[k:])
            limit = n if not stop else k + stop.start()
            close = end.search(text, k, limit)
            if close:
                if inline:
                    blank(buf, i, close.end())
                i = close.end()
            else:
                i = k
        elif text.startswith("<!--", i):
            close = text.find("-->", i + 4)
            end = n if close < 0 else close + 3
            blank(buf, i, end)
            i = end
        else:
            i += 1
    return "".join(buf)


def body_lines(text: str):
    """(line number, line) of the text with fenced code blocks and HTML comments blanked."""
    return enumerate(mask(text).split("\n"), 1)


def slugify(heading: str) -> str:
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # link text only
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    text = text.replace("`", "").replace("*", "")
    text = re.sub(r"(?<!\w)_+|_+(?!\w)", "", text)  # emphasis delimiters, not underscores inside words
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text, flags=re.UNICODE)
    return text.replace(" ", "-")


QUOTE = re.compile(r"^\s{0,3}(?:>[ \t]?)+")


def headings_of(text: str):
    """Heading texts in document order: ATX headings and Setext (underlined) headings, also in block quotes."""
    lines = [(n, QUOTE.sub("", line)) for n, line in body_lines(text)]
    for i, (_, line) in enumerate(lines):
        m = HEADING.match(line)
        if m:
            yield m.group(2)
        elif (i + 1 < len(lines) and SETEXT.match(lines[i + 1][1]) and line.strip()
              and lines[i + 1][0] == lines[i][0] + 1
              and not re.match(r"^\s*(?:[|>*+#-]|\d+[.)])", line)):
            yield line.strip()


def anchors(text: str) -> set:
    seen, found = {}, set()
    for heading in headings_of(text):
        slug = slugify(heading)
        k = seen.get(slug, 0)
        candidate = slug if k == 0 else f"{slug}-{k}"
        while candidate in found:  # GitHub keeps counting until the anchor is unused
            k += 1
            candidate = f"{slug}-{k}"
        seen[slug] = k + 1
        found.add(candidate)
    for m in re.finditer(r"<a\s+(?:[^>]*\s)?(?:name|id)=[\"']([^\"']+)[\"']", mask(text, inline=True)):
        found.add(m.group(1))
    return found


def unwrap(target: str) -> str:
    target = target.strip()
    target = target[1:-1].strip() if target.startswith("<") and target.endswith(">") else target
    return html.unescape(target)


def indented_code_free(lines: dict, last: int) -> str:
    """Join the lines, blanking indented code blocks (4+ spaces or a tab after a blank line, outside lists)."""
    out, prev_blank, in_code, in_list = [], True, False, False
    for i in range(1, last + 1):
        line = lines.get(i, "")
        blank = not line.strip()
        indented = line.startswith("    ") or line.startswith("\t")
        if blank:
            out.append("")
            prev_blank = True
            continue
        if indented and (in_code or (prev_blank and not in_list)):
            in_code = True
            out.append("")
        else:
            in_code = False
            if not indented:
                in_list = bool(LIST_ITEM.match(line)) or (in_list and not prev_blank)
            out.append(line)
        prev_blank = False
    return "\n".join(out)


def inline_links(text: str, base: int = 1):
    """(line, target) of inline links and images, including images nested in a link's text."""
    for m in INLINE_LINK.finditer(text):
        yield base + text.count("\n", 0, m.start(2)), unwrap(m.group(2))
        yield from inline_links(m.group(1), base + text.count("\n", 0, m.start(1)))


def extract_links(text: str):
    """(line number, target) for each link candidate; inline links and code spans may span source lines.

    Fenced and indented code blocks, HTML comments and inline code are not links.
    """
    kept = dict(enumerate(mask(text, inline=True).split("\n"), 1))
    joined = indented_code_free(kept, max(kept, default=0))
    for m in REF_DEF.finditer(joined):
        yield joined.count("\n", 0, m.start(2)) + 1, unwrap(m.group(2))
    yield from inline_links(joined)


def reference_defs(text: str) -> dict:
    """label -> destination; the first definition of a label wins."""
    defs = {}
    for m in REF_DEF.finditer(mask(text)):
        defs.setdefault(" ".join(m.group(1).lower().split()), unwrap(m.group(2)))
    return defs


def load_allowlist(root: Path):
    entries, problems = [], []
    path = root / ALLOWLIST
    if not path.is_file():
        return entries, problems
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) != 4 or not all(parts) or parts[0] not in ("link", "row", "section", "name"):
            problems.append(f"{ALLOWLIST.as_posix()}:{n}: malformed entry (want: kind | file | detail | reason)")
            continue
        entries.append({"kind": parts[0], "file": parts[1], "detail": parts[2], "line": n, "used": False})
    return entries, problems


class Allow:
    def __init__(self, entries):
        self.entries = entries

    def covers(self, kind, file, detail):
        hit = False
        for e in self.entries:
            if e["kind"] == kind and e["file"] == file and e["detail"] == detail:
                e["used"] = True
                hit = True
        return hit

    def unused(self):
        return [f"{ALLOWLIST.as_posix()}:{e['line']}: allowlist entry matches nothing "
                f"({e['kind']} | {e['file']} | {e['detail']})" for e in self.entries if not e["used"]]


def check_links(root: Path, allow: Allow):
    problems = []
    cache = {}
    top = root.resolve()

    def anchors_of(path: Path):
        if path not in cache:
            cache[path] = anchors(path.read_text(encoding="utf-8", errors="replace"))
        return cache[path]

    for path in doc_files(top):
        name = rel(top, path)
        text = path.read_text(encoding="utf-8", errors="replace")
        for n, raw in extract_links(text):
            target = raw
            if not target or EXTERNAL.match(target):
                continue
            file_part, _, fragment = target.partition("#")
            file_part = file_part.split("?", 1)[0]
            file_part = unquote(ESCAPE.sub(r"\1", file_part))
            fragment = unquote(ESCAPE.sub(r"\1", fragment))
            if file_part.startswith("/"):
                dest = (top / file_part.lstrip("/")).resolve()
            elif file_part:
                dest = (path.parent / file_part).resolve()
            else:
                dest = path
            try:
                dest.relative_to(top)
            except ValueError:
                if not allow.covers("link", name, target):
                    problems.append(f"{name}:{n}: link leaves the repository: {target}")
                continue
            if not dest.exists():
                if not allow.covers("link", name, target):
                    problems.append(f"{name}:{n}: broken link, no such path: {target}")
                continue
            if fragment and dest.is_file() and dest.suffix.lower() == ".md":
                found = anchors_of(dest)
                if fragment not in found and fragment.lower() not in found:
                    if not allow.covers("link", name, target):
                        problems.append(f"{name}:{n}: broken anchor, no heading '#{fragment}' in "
                                        f"{rel(top, dest)}: {target}")
    return problems


def record_files(root: Path):
    d = root / CHATS
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and p.name not in NOT_RECORDS)


def table_row_lines(lines):
    """Lines (number, text) that belong to a Markdown table: a header, its delimiter row and the rows
    below it up to the next blank line. The leading pipe is optional."""
    rows, i = [], 0
    while i < len(lines):
        n, line = lines[i]
        if (i and "|" in lines[i - 1][1] and "|" in line + lines[i - 1][1] and TABLE_DELIM.match(line)
                and "-" in line and lines[i - 1][0] == n - 1):
            rows.append(lines[i - 1])
            rows.append(lines[i])
            j = i + 1
            while j < len(lines) and lines[j][1].strip() and lines[j][0] == lines[j - 1][0] + 1:
                rows.append(lines[j])
                j += 1
            i = j
            continue
        i += 1
    return rows


def readme_rows(root: Path):
    """File names of docs/chats/ records linked from table rows of docs/chats/README.md.

    Destinations are resolved against the README the way check_links resolves them (query and
    fragment dropped, escapes and percent-encoding decoded, `..` collapsed).
    """
    readme = root / CHATS / "README.md"
    targets = set()
    if not readme.is_file():
        return targets
    text = mask(readme.read_text(encoding="utf-8"))
    defs = reference_defs(text)
    chats = (root / CHATS).resolve()
    for _, line in table_row_lines(list(enumerate(text.split("\n"), 1))):
        found = [t for _, t in extract_links(line)]
        for m in REF_USE.finditer(INLINE_CODE.sub("", line)):
            label = " ".join((m.group(2) or m.group(1)).lower().split()) if m.group(2) != "" else " ".join(m.group(1).lower().split())
            if label in defs:
                found.append(defs[label])
        for target in found:
            file_part = target.split("#", 1)[0].split("?", 1)[0]
            file_part = unquote(ESCAPE.sub(r"\1", file_part))
            if not file_part or EXTERNAL.match(file_part):
                continue
            dest = (root / file_part.lstrip("/")) if file_part.startswith("/") else (readme.parent / file_part)
            dest = dest.resolve()
            if dest.parent == chats:
                targets.add(dest.name)
            else:
                targets.add(Path(file_part).as_posix())
    return targets


def sections_of(text: str):
    return [m.group(2).strip() for _, line in body_lines(text)
            for m in [HEADING.match(QUOTE.sub("", line))] if m and m.group(1) == "##"]


def has_section(headings, required: str) -> bool:
    want = required.lower()
    return any(re.match(re.escape(want) + r"(?![\w])", h.lower()) for h in headings)


def valid_date(y, m, d) -> bool:
    try:
        datetime.date(int(y), int(m), int(d))
        return True
    except ValueError:
        return False


def check_records(root: Path, allow: Allow):
    problems = []
    top = root.resolve()
    rows = readme_rows(top)
    names = set()
    for path in record_files(top):
        file = rel(top, path)
        names.add(path.name)
        if path.suffix != ".md":
            if not allow.covers("name", file, "-"):
                problems.append(f"{file}: not a Markdown record (name is not YYYY-MM-DD-<slug>.md)")
            continue
        m = RECORD_NAME.match(path.name)
        if not m or not valid_date(*m.groups()[:3]):
            if not allow.covers("name", file, "-"):
                problems.append(f"{file}: name is not YYYY-MM-DD-<slug>.md with a real date")
        if path.name not in rows and not allow.covers("row", file, "-"):
            problems.append(f"{file}: no row in {(CHATS / 'README.md').as_posix()} links to this record")
        headings = sections_of(path.read_text(encoding="utf-8", errors="replace"))
        for section in REQUIRED_SECTIONS:
            if not has_section(headings, section) and not allow.covers("section", file, section):
                problems.append(f"{file}: missing section '## {section}'")
    readme = (CHATS / "README.md").as_posix()
    for target in sorted(rows):
        if "/" in target or not target.endswith(".md") or target in NOT_RECORDS:
            continue
        if target not in names and not allow.covers("row", readme, target):
            problems.append(f"{readme}: row links to a record that does not exist: {target}")
    return problems


def run_check(root: Path = ROOT):
    root = Path(root).resolve()
    entries, problems = load_allowlist(root)
    allow = Allow(entries)
    problems += check_links(root, allow)
    problems += check_records(root, allow)
    problems += allow.unused()
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=str(ROOT), help="checkout or fixture tree to check")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    problems = run_check(root)
    for p in problems:
        print(p)
    print(f"docs links: {len(doc_files(root))} file(s), {len(record_files(root))} chat record(s), "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
