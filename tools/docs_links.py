#!/usr/bin/env python3
"""Check the documentation's links and the chat records (journal-handwritten-web #499).

    python3 tools/docs_links.py              # report; exit 1 on any problem
    python3 tools/docs_links.py --root PATH  # check another checkout or fixture tree

Two checks, both offline (external URLs are never fetched):

1. Links. Every relative Markdown link and anchor in README.md, CLAUDE.md and docs/**/*.md
   (inline `[text](target)`, images, and reference definitions `[label]: target`) must resolve
   to an existing file or directory, and a `#fragment` on a Markdown target must match a
   heading in it (GitHub's slug rules, including `-1`, `-2` for repeated headings). Fenced
   code blocks, indented code blocks, raw HTML blocks and inline code are skipped. A fragment
   on a non-Markdown target (for example `#L12`) is not checked.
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
from dataclasses import dataclass
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST = Path("tools") / "docs_links_allow.txt"
CHATS = Path("docs") / "chats"
NOT_RECORDS = {"README.md", "PROCESS.md", "PROMPTS.md"}
REQUIRED_SECTIONS = ("Produced", "Author decisions", "Plan / next steps", "Status")
RECORD_NAME = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$")

INLINE_CODE = re.compile(r"(`+)(?:(?!\1)(?!\n[ \t]*\n).)+?\1", re.S)
QUOTE_STEP = re.compile(r"^ {0,3}>")
FENCE_REST = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
LIST_MARKER = re.compile(r"^( {0,3})([-+*]|\d{1,9}[.)])([ \t]+|$)")
THEMATIC_BREAK = re.compile(r"^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$")
SETEXT = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
ESCAPE = re.compile(r"\\([!-/:-@\[-`{-~])")
REF_USE = re.compile(r"\[([^\]]+)\](?:\[([^\]]*)\])?(?!\()")
REF_FULL = re.compile(r"!?\[((?:[^\[\]\\]|\\.)*)\]\[((?:[^\]\\]|\\.)+)\]")
REF_COLLAPSED = re.compile(r"!?\[((?:[^\[\]\\]|\\.)+)\]\[\]")
REF_SHORTCUT = re.compile(r"(?<!\])!?\[((?:[^\[\]\\]|\\.)+)\](?![\[(])")
TABLE_DELIM = re.compile(r"^ {0,3}\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*$")
HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
EXTERNAL = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")

HTML_TYPE1_START = re.compile(r"^ {0,3}<(?:pre|script|style|textarea)(?:[ \t>]|$)", re.I)
HTML_TYPE1_END = re.compile(r"</(?:pre|script|style|textarea)>", re.I)
HTML_TYPE2_START = re.compile(r"^ {0,3}<!--")
HTML_TYPE3_START = re.compile(r"^ {0,3}<\?")
HTML_TYPE4_START = re.compile(r"^ {0,3}<![A-Z]")
HTML_TYPE5_START = re.compile(r"^ {0,3}<!\[CDATA\[")
HTML_TYPE6_START = re.compile(
    r"^ {0,3}</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup"
    r"|dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset"
    r"|h1|h2|h3|h4|h5|h6|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes"
    r"|ol|optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)"
    r"(?:[ \t]|/?>|$)",
    re.I,
)
HTML_TYPE7_START = re.compile(
    r"^ {0,3}(?:"
    r"<[A-Za-z][A-Za-z0-9-]*(?:[ \t]+[A-Za-z_:][A-Za-z0-9_.:-]*"
    r"(?:[ \t]*=[ \t]*(?:[^\s\"'=<>`]+|'[^']*'|\"[^\"]*\"))?)*[ \t]*/?>"
    r"|</[A-Za-z][A-Za-z0-9-]*[ \t]*>"
    r")[ \t]*$"
)

URI_AUTOLINK = re.compile(r"(?<!\\)<([A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*)>")
EMAIL_AUTOLINK = re.compile(
    r"(?<!\\)<([a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9]"
    r"(?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)*)>"
)


@dataclass
class LineInfo:
    lineno: int
    raw: str
    start: int
    end: int
    kind: str  # blank, fence, indented_code, html_raw, html_block, atx, setext_underline, thematic_break, text
    content: str
    containers: tuple
    atx_level: int = 0
    atx_text: str = ""
    setext_level: int = 0
    setext_text: str = ""
    in_table: bool = False
    table_part: str = ""  # header, delim, body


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


def _indent_cols(prefix: str, start_col: int = 0) -> int:
    col = start_col
    for ch in prefix:
        col += (4 - (col % 4)) if ch == "\t" else 1
    return col


def _lead_cols(line: str, start_col: int = 0) -> int:
    return _indent_cols(line[:len(line) - len(line.lstrip(" \t"))], start_col)


def _consume_indent(line: str, cols: int, start_col: int = 0) -> tuple[bool, str]:
    """Consume `cols` visual columns of leading spaces/tabs per CommonMark tab expansion."""
    if cols <= 0:
        return True, line
    cur_col = start_col
    target = start_col + cols
    for idx, ch in enumerate(line):
        if ch == " ":
            cur_col += 1
            if cur_col >= target:
                return True, line[idx + 1:]
        elif ch == "\t":
            tab_w = 4 - (cur_col % 4)
            if cur_col + tab_w > target:
                rem = (cur_col + tab_w) - target
                return True, (" " * rem) + line[idx + 1:]
            cur_col += tab_w
            if cur_col == target:
                return True, line[idx + 1:]
        else:
            return False, line
    return False, line


def _peel_quote(line: str) -> tuple[bool, str]:
    m = QUOTE_STEP.match(line)
    if not m:
        return False, line
    pos = m.end()
    if pos < len(line) and line[pos] == " ":
        return True, line[pos + 1:]
    if pos < len(line) and line[pos] == "\t":
        col = len(m.group(0))
        spaces = (4 - (col % 4)) - 1
        return True, (" " * spaces) + line[pos + 1:]
    return True, line[pos:]


def _strip_atx_closing_hashes(text: str) -> str:
    """Remove optional trailing `###` sequence preceded by space/tab per CommonMark §4.2."""
    s = text.rstrip(" \t")
    if not s:
        return ""
    i = len(s)
    while i > 0 and s[i - 1] == "#":
        i -= 1
    if i == len(s):
        return s
    if i == 0:
        return ""
    if s[i - 1] in (" ", "\t"):
        return s[:i].rstrip(" \t")
    return s


def _match_html_block(line: str, allow_type7: bool) -> int | None:
    if HTML_TYPE1_START.match(line):
        return 1
    if HTML_TYPE2_START.match(line):
        return 2
    if HTML_TYPE3_START.match(line):
        return 3
    if HTML_TYPE4_START.match(line):
        return 4
    if HTML_TYPE5_START.match(line):
        return 5
    if HTML_TYPE6_START.match(line):
        return 6
    if allow_type7 and HTML_TYPE7_START.match(line):
        return 7
    return None


def _html_block_ends(htype: int, line: str) -> bool:
    if htype == 1:
        return bool(HTML_TYPE1_END.search(line))
    if htype == 2:
        return "-->" in line
    if htype == 3:
        return "?>" in line
    if htype == 4:
        return ">" in line
    if htype == 5:
        return "]]>" in line
    return False


def _unescaped_at(text: str, pos: int) -> bool:
    bs = 0
    k = pos - 1
    while k >= 0 and text[k] == "\\":
        bs += 1
        k -= 1
    return (bs % 2) == 0


def _skip_ws_single_nl(text: str, pos: int) -> int | None:
    n = len(text)
    i = pos
    saw_nl = False
    while i < n and text[i] in " \t\n":
        if text[i] == "\n":
            if saw_nl:
                return None
            saw_nl = True
        i += 1
    return i


def _parse_ref_def_at(text: str, pos: int):
    """Parse one CommonMark link reference definition at `pos`; return `(end_pos, label, raw_dest, dest_offset)` or None."""
    n = len(text)
    i = pos
    spaces = 0
    while i < n and text[i] == " " and spaces < 3:
        i += 1
        spaces += 1
    if i >= n or text[i] != "[":
        return None
    if i + 1 < n and text[i + 1] == "^":
        return None
    i += 1
    label_start = i
    label_chars = 0
    while i < n:
        ch = text[i]
        if ch == "\\":
            if i + 1 >= n:
                return None
            i += 2
            label_chars += 2
            continue
        if ch == "[":
            return None
        if ch == "]":
            break
        if ch == "\n":
            j = i + 1
            while j < n and text[j] in " \t":
                j += 1
            if j < n and text[j] == "\n":
                return None
        i += 1
        label_chars += 1
        if label_chars > 999:
            return None
    else:
        return None
    label_raw = text[label_start:i]
    if not label_raw.strip():
        return None
    if i + 1 >= n or text[i + 1] != ":":
        return None
    i += 2
    after_colon = _skip_ws_single_nl(text, i)
    if after_colon is None or after_colon >= n:
        return None
    i = after_colon
    dest_start = i
    if text[i] == "<":
        i += 1
        while i < n:
            ch = text[i]
            if ch == "\\":
                if i + 1 >= n:
                    return None
                i += 2
                continue
            if ch in "<\n":
                return None
            if ch == ">":
                i += 1
                break
            i += 1
        else:
            return None
        raw_dest = text[dest_start:i]
    else:
        depth = 0
        while i < n:
            ch = text[i]
            if ch == "\\":
                if i + 1 >= n or text[i + 1] in " \t\n":
                    return None
                i += 2
                continue
            if ch in " \t\n":
                break
            if ord(ch) < 32 or ord(ch) == 127:
                return None
            if ch == "(":
                depth += 1
                if depth > 32:
                    return None
            elif ch == ")":
                if depth == 0:
                    return None
                depth -= 1
            i += 1
        if depth != 0 or i == dest_start:
            return None
        raw_dest = text[dest_start:i]

    # End of destination line (with optional title on same or next line)
    line_end = text.find("\n", i)
    line_end = n if line_end < 0 else line_end
    ws_before_title = _skip_ws_single_nl(text, i)
    end_pos = line_end
    if ws_before_title is not None and ws_before_title < n and text[ws_before_title] in "\"'(":
        open_q = text[ws_before_title]
        close_q = ")" if open_q == "(" else open_q
        t_i = ws_before_title + 1
        while t_i < n:
            ch = text[t_i]
            if ch == "\\":
                if t_i + 1 >= n:
                    break
                t_i += 2
                continue
            if open_q == "(" and ch == "(":
                break
            if ch == "\n":
                k = t_i + 1
                while k < n and text[k] in " \t":
                    k += 1
                if k < n and text[k] == "\n":
                    break
            if ch == close_q:
                t_i += 1
                t_eol = text.find("\n", t_i)
                t_eol = n if t_eol < 0 else t_eol
                if not text[t_i:t_eol].strip():
                    end_pos = t_eol
                elif ws_before_title <= line_end:
                    return None
                break
            t_i += 1
        else:
            if ws_before_title <= line_end:
                return None
        if end_pos == line_end and ws_before_title <= line_end and text[i:line_end].strip():
            return None
    else:
        if text[i:line_end].strip():
            return None

    return end_pos, " ".join(label_raw.lower().split()), raw_dest, dest_start


def _strip_leading_ref_defs(para_lines: list[LineInfo]) -> list[LineInfo]:
    """Return paragraph lines remaining after consuming any leading link reference definitions."""
    if not para_lines:
        return []
    joined = "\n".join(line.content for line in para_lines)
    pos = 0
    while pos < len(joined):
        parsed = _parse_ref_def_at(joined, pos)
        if not parsed:
            break
        end_pos = parsed[0]
        pos = end_pos + 1 if end_pos < len(joined) and joined[end_pos] == "\n" else end_pos
    consumed_lines = joined[:pos].count("\n")
    return para_lines[consumed_lines:]


def _mask_inline(seg: str, inline: bool = False) -> str:
    """Blank inline HTML comments and (if `inline`) backtick code spans inside a single inline block."""
    buf = list(seg)
    n = len(seg)
    i = 0
    while i < n:
        c = seg[i]
        if c == "\\":
            i += 2
        elif c == "`":
            k = i
            while k < n and seg[k] == "`":
                k += 1
            run = k - i
            end = re.compile(r"(?<!`)`{%d}(?!`)" % run)
            close = end.search(seg, k)
            if close:
                if inline:
                    blank(buf, i, close.end())
                i = close.end()
            else:
                i = k
        elif seg.startswith("<!--", i):
            close = seg.find("-->", i + 4)
            if close >= 0:
                end = close + 3
                blank(buf, i, end)
                i = end
            else:
                i += 4
        else:
            i += 1
    return "".join(buf)


def _parse_lines(text: str) -> list[LineInfo]:
    """Parse `text` into CommonMark/GFM block-level lines preserving 1-based line numbers and byte offsets."""
    lines_out: list[LineInfo] = []
    n = len(text)
    pos = 0
    lineno = 0
    containers: list[tuple] = []  # ("quote",) | ("list", content_col)
    fence: tuple[int, str, int] | None = None  # (leaf_depth, char, length)
    html_block: tuple[int, int] | None = None  # (leaf_depth, htype)
    in_indented_code = False
    para_lines: list[LineInfo] = []
    para_containers: tuple = ()
    in_table = False
    table_containers: tuple = ()

    while pos <= n:
        eol = text.find("\n", pos)
        if eol < 0:
            eol = n
        raw = text[pos:eol]
        lineno += 1
        cur = raw

        # Phase A: match existing open containers
        limit = None
        if fence is not None:
            limit = fence[0]
        elif html_block is not None:
            limit = html_block[0]
        matched = 0
        for idx, c in enumerate(containers):
            if limit is not None and idx >= limit:
                break
            if c[0] == "quote":
                ok, nxt = _peel_quote(cur)
                if not ok:
                    break
                cur = nxt
                matched += 1
            else:
                if not cur.strip():
                    cur = ""
                    matched += 1
                else:
                    ok, nxt = _consume_indent(cur, c[1])
                    if not ok:
                        break
                    cur = nxt
                    matched += 1

        if fence is not None and matched < fence[0]:
            fence = None
        if html_block is not None and matched < html_block[0]:
            html_block = None

        if fence is not None:
            info = LineInfo(lineno, raw, pos, eol, "fence", cur, tuple(containers[:matched]))
            lines_out.append(info)
            _, fchar, flen = fence
            cm = FENCE_REST.match(cur)
            if cm and _indent_cols(cm.group(1)) < 4 and cm.group(2)[0] == fchar and len(cm.group(2)) >= flen and not cm.group(3).strip():
                fence = None
            if eol == n:
                break
            pos = eol + 1
            continue

        if html_block is not None:
            _, htype = html_block
            if htype in (6, 7) and not cur.strip():
                html_block = None
            else:
                kind = "html_raw" if htype <= 5 else "html_block"
                info = LineInfo(lineno, raw, pos, eol, kind, cur, tuple(containers[:matched]))
                lines_out.append(info)
                if htype <= 5 and _html_block_ends(htype, cur):
                    html_block = None
                if eol == n:
                    break
                pos = eol + 1
                continue

        # Truncate unmatched containers
        if matched < len(containers):
            containers = containers[:matched]
            para_lines = []
            in_table = False

        # Phase B: blank line or indented code inside active container
        if not cur.strip():
            lines_out.append(LineInfo(lineno, raw, pos, eol, "blank", cur, tuple(containers)))
            para_lines = []
            in_table = False
            if eol == n:
                break
            pos = eol + 1
            continue

        if para_lines and para_containers != tuple(containers):
            para_lines = []
        if in_table and table_containers != tuple(containers):
            in_table = False

        if _lead_cols(cur) >= 4 and (in_indented_code or not para_lines):
            lines_out.append(LineInfo(lineno, raw, pos, eol, "indented_code", cur, tuple(containers)))
            in_indented_code = True
            para_lines = []
            in_table = False
            if eol == n:
                break
            pos = eol + 1
            continue
        in_indented_code = False

        # Phase C: peel new container markers (blockquotes & list items)
        forced_indented = False
        forced_blank = False
        while _lead_cols(cur) < 4:
            if QUOTE_STEP.match(cur):
                _, cur = _peel_quote(cur)
                containers.append(("quote",))
                para_lines = []
                in_table = False
                if not cur.strip():
                    forced_blank = True
                    break
                if _lead_cols(cur) >= 4:
                    forced_indented = True
                    break
                continue
            if not THEMATIC_BREAK.match(cur):
                lm = LIST_MARKER.match(cur)
                if lm:
                    marker_text = lm.group(2)
                    rest_after = cur[lm.end():]
                    in_para_here = bool(para_lines and para_containers == tuple(containers))
                    can_interrupt = (not in_para_here) or (
                        bool(rest_after.strip()) and marker_text in ("-", "+", "*", "1.", "1)")
                    )
                    if can_interrupt:
                        marker_end = len(lm.group(1)) + len(marker_text)
                        space_cols = _indent_cols(lm.group(3), marker_end) - marker_end
                        if not rest_after.strip():
                            content_col = marker_end + 1
                            cur = ""
                            containers.append(("list", content_col))
                            para_lines = []
                            in_table = False
                            forced_blank = True
                            break
                        delta = 1 if space_cols >= 5 else space_cols
                        content_col = marker_end + delta
                        _, cur = _consume_indent(cur, content_col)
                        containers.append(("list", content_col))
                        para_lines = []
                        in_table = False
                        if _lead_cols(cur) >= 4:
                            forced_indented = True
                            break
                        continue
            break

        if forced_blank:
            lines_out.append(LineInfo(lineno, raw, pos, eol, "blank", cur, tuple(containers)))
            if eol == n:
                break
            pos = eol + 1
            continue

        if forced_indented:
            lines_out.append(LineInfo(lineno, raw, pos, eol, "indented_code", cur, tuple(containers)))
            in_indented_code = True
            if eol == n:
                break
            pos = eol + 1
            continue

        # Phase D: leaf blocks on container-stripped `cur`
        in_para_here = bool(para_lines and para_containers == tuple(containers))

        fm = FENCE_REST.match(cur)
        if fm and _indent_cols(fm.group(1)) < 4 and not (fm.group(2)[0] == "`" and "`" in fm.group(3)):
            lines_out.append(LineInfo(lineno, raw, pos, eol, "fence", cur, tuple(containers)))
            fence = (len(containers), fm.group(2)[0], len(fm.group(2)))
            para_lines = []
            in_table = False
            if eol == n:
                break
            pos = eol + 1
            continue

        htype = _match_html_block(cur, allow_type7=not in_para_here)
        if htype is not None:
            kind = "html_raw" if htype <= 5 else "html_block"
            lines_out.append(LineInfo(lineno, raw, pos, eol, kind, cur, tuple(containers)))
            if not (htype <= 5 and _html_block_ends(htype, cur)):
                html_block = (len(containers), htype)
            para_lines = []
            in_table = False
            if eol == n:
                break
            pos = eol + 1
            continue

        hm = HEADING.match(cur)
        if hm:
            atx_raw = _strip_atx_closing_hashes(hm.group(2) or "")
            lines_out.append(
                LineInfo(
                    lineno, raw, pos, eol, "atx", cur, tuple(containers),
                    atx_level=len(hm.group(1)), atx_text=_mask_inline(atx_raw, inline=False).strip(),
                )
            )
            para_lines = []
            in_table = False
            if eol == n:
                break
            pos = eol + 1
            continue

        if in_para_here and SETEXT.match(cur):
            rem = _strip_leading_ref_defs(para_lines)
            if rem:
                setext_raw = " ".join(x.content.strip() for x in rem)
                setext_clean = _mask_inline(setext_raw, inline=False).strip()
                lines_out.append(
                    LineInfo(
                        lineno, raw, pos, eol, "setext_underline", cur, tuple(containers),
                        setext_level=1 if "=" in cur else 2, setext_text=setext_clean,
                    )
                )
                para_lines = []
                in_table = False
                if eol == n:
                    break
                pos = eol + 1
                continue

        if THEMATIC_BREAK.match(cur):
            lines_out.append(LineInfo(lineno, raw, pos, eol, "thematic_break", cur, tuple(containers)))
            para_lines = []
            in_table = False
            if eol == n:
                break
            pos = eol + 1
            continue

        # GFM table delimiter detection (replaces the 1-line paragraph with header + delim)
        if in_para_here and len(para_lines) == 1 and "|" in para_lines[0].content and TABLE_DELIM.match(cur) and "-" in cur:
            para_lines[0].in_table = True
            para_lines[0].table_part = "header"
            info = LineInfo(lineno, raw, pos, eol, "text", cur, tuple(containers), in_table=True, table_part="delim")
            lines_out.append(info)
            para_lines = []
            in_table = True
            table_containers = tuple(containers)
            if eol == n:
                break
            pos = eol + 1
            continue

        if in_table and table_containers == tuple(containers):
            info = LineInfo(lineno, raw, pos, eol, "text", cur, tuple(containers), in_table=True, table_part="body")
            lines_out.append(info)
            if eol == n:
                break
            pos = eol + 1
            continue

        in_table = False
        info = LineInfo(lineno, raw, pos, eol, "text", cur, tuple(containers))
        lines_out.append(info)
        if in_para_here:
            para_lines.append(info)
        else:
            para_lines = [info]
            para_containers = tuple(containers)

        if eol == n:
            break
        pos = eol + 1

    return lines_out


def _iter_inline_blocks(lines: list[LineInfo]):
    """Yield `(kind, block_lines)` for inline-bearing runs without crossing block or container boundaries."""
    run: list[LineInfo] = []
    run_containers: tuple | None = None

    def flush():
        nonlocal run, run_containers
        if run:
            yield "text", run
            run = []
            run_containers = None

    for info in lines:
        if info.kind in ("atx", "text") and not info.in_table:
            if info.kind == "atx":
                yield from flush()
                yield "atx", [info]
            else:
                if run and run_containers == info.containers:
                    run.append(info)
                else:
                    yield from flush()
                    run = [info]
                    run_containers = info.containers
        else:
            yield from flush()
            if info.in_table:
                yield "table_row", [info]
    yield from flush()


def mask(text: str, inline: bool = False, html_blocks: bool = True) -> str:
    """The text with what is not rendered Markdown blanked out, newlines kept so line numbers hold.

    Blanked: fenced code blocks, indented code blocks, raw HTML blocks (types 1-5 always, types 6-7
    when `html_blocks` is True), and inline HTML comments. With `inline`, inline code spans are
    blanked too. All inline spans are scoped strictly within their own Markdown block so an
    unclosed backtick in one block cannot cross into the next.
    """
    buf = list(text)
    parsed = _parse_lines(text)
    blank_kinds = {"fence", "indented_code", "html_raw"}
    if html_blocks:
        blank_kinds.add("html_block")
    for info in parsed:
        if info.kind in blank_kinds:
            blank(buf, info.start, info.end)
    for bkind, blines in _iter_inline_blocks(parsed):
        if bkind == "atx":
            info = blines[0]
            masked = _mask_inline(info.raw, inline=inline)
            buf[info.start:info.end] = list(masked)
        else:
            seg = "\n".join(x.content for x in blines)
            masked_seg = _mask_inline(seg, inline=inline)
            for info, mcontent in zip(blines, masked_seg.split("\n")):
                prefix_len = len(info.raw) - len(info.content)
                buf[info.start + prefix_len:info.end] = list(mcontent)
    return "".join(buf)


def body_lines(text: str):
    """(line number, line) of the text with code blocks, HTML blocks and HTML comments blanked."""
    return enumerate(mask(text).split("\n"), 1)


def _split_inline_code(text: str):
    """Yield `(is_code, inner_or_text, raw)` across `text`, matching CommonMark backtick runs."""
    n = len(text)
    i = 0
    plain_start = 0
    while i < n:
        c = text[i]
        if c == "\\":
            i += 2
        elif c == "`":
            k = i
            while k < n and text[k] == "`":
                k += 1
            run = k - i
            end = re.compile(r"(?<!`)`{%d}(?!`)" % run)
            close = end.search(text, k)
            if close:
                if i > plain_start:
                    seg = text[plain_start:i]
                    yield False, seg, seg
                inner = text[k:close.start()]
                if len(inner) >= 2 and inner[0] == " " and inner[-1] == " " and inner.strip():
                    inner = inner[1:-1]
                yield True, inner, text[i:close.end()]
                i = close.end()
                plain_start = i
            else:
                i = k
        else:
            i += 1
    if plain_start < n:
        seg = text[plain_start:]
        yield False, seg, seg


def _parse_inline_link_dest_and_title(text: str, open_paren: int):
    """Parse `(dest [title])` starting at `open_paren`; return `(dest_start, raw_dest, close_paren)` or None."""
    n = len(text)
    i = _skip_ws_single_nl(text, open_paren + 1)
    if i is None or i >= n:
        return None
    if text[i] == ")":
        return i, "", i
    dest_start = i
    if text[i] == "<":
        i += 1
        while i < n:
            ch = text[i]
            if ch == "\\":
                if i + 1 >= n:
                    return None
                i += 2
                continue
            if ch in "<\n":
                return None
            if ch == ">":
                i += 1
                break
            i += 1
        else:
            return None
        raw_dest = text[dest_start:i]
    else:
        depth = 0
        while i < n:
            ch = text[i]
            if ch == "\\":
                if i + 1 >= n or text[i + 1] in " \t\n":
                    return None
                i += 2
                continue
            if ch in " \t\n":
                break
            if ord(ch) < 32 or ord(ch) == 127:
                return None
            if ch == "(":
                depth += 1
            elif ch == ")":
                if depth == 0:
                    break
                depth -= 1
            i += 1
        if depth != 0:
            return None
        raw_dest = text[dest_start:i]

    j = _skip_ws_single_nl(text, i)
    if j is None or j >= n:
        return None
    if text[j] == ")":
        return dest_start, raw_dest, j
    if j == i:
        return None
    if text[j] not in "\"'(":
        return None
    open_q = text[j]
    close_q = ")" if open_q == "(" else open_q
    j += 1
    while j < n:
        ch = text[j]
        if ch == "\\":
            if j + 1 >= n:
                return None
            j += 2
            continue
        if open_q == "(" and ch == "(":
            return None
        if ch == "\n":
            k = j + 1
            while k < n and text[k] in " \t":
                k += 1
            if k < n and text[k] == "\n":
                return None
        if ch == close_q:
            j += 1
            break
        j += 1
    else:
        return None
    j = _skip_ws_single_nl(text, j)
    if j is None or j >= n or text[j] != ")":
        return None
    return dest_start, raw_dest, j


def _find_matching_bracket(text: str, open_bracket: int) -> int | None:
    """Find the closing `]` matching `text[open_bracket]`, returning its index or None."""
    n = len(text)
    i = open_bracket + 1
    depth = 1
    while i < n:
        ch = text[i]
        if ch == "\\":
            if i + 1 >= n:
                return None
            i += 2
            continue
        if ch == "\n":
            k = i + 1
            while k < n and text[k] in " \t":
                k += 1
            if k < n and text[k] == "\n":
                return None
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return None


def _strip_heading_links(seg: str, defs: dict | None, code_spans: list[tuple[str, str]] | None = None) -> str:
    """Replace inline and reference-style links/images in `seg` with their displayed text."""
    out = seg
    while True:
        changed = False
        buf = []
        i = 0
        n = len(out)
        while i < n:
            is_img = out[i] == "!" and i + 1 < n and out[i + 1] == "[" and _unescaped_at(out, i)
            if is_img or (out[i] == "[" and _unescaped_at(out, i)):
                open_b = i + 1 if is_img else i
                close_b = _find_matching_bracket(out, open_b)
                if close_b is not None and close_b + 1 < n and out[close_b + 1] == "(":
                    parsed = _parse_inline_link_dest_and_title(out, close_b + 1)
                    if parsed is not None:
                        buf.append(out[open_b + 1:close_b])
                        i = parsed[2] + 1
                        changed = True
                        continue
            buf.append(out[i])
            i += 1
        out = "".join(buf)

        if defs:
            def sub_ref(m, has_label=True):
                nonlocal changed
                s = m.group(0)
                start = m.start()
                bang_escaped = s.startswith("!") and not _unescaped_at(out, start)
                if not s.startswith("!") and not _unescaped_at(out, start):
                    return s
                raw_label = m.group(2) if has_label else m.group(1)
                if code_spans:
                    raw_label = re.sub(r"\x00(\d+)\x00", lambda cm: code_spans[int(cm.group(1))][1], raw_label)
                label = " ".join(raw_label.lower().split())
                if label in defs:
                    changed = True
                    return ("!" if bang_escaped else "") + m.group(1)
                return s

            for pat, has_label in ((REF_FULL, True), (REF_COLLAPSED, False), (REF_SHORTCUT, False)):
                prev = out
                out = pat.sub(lambda m, hl=has_label: sub_ref(m, hl), out)
                if out != prev:
                    break
        if not changed:
            break
    return out


def _is_punct(ch: str) -> bool:
    return not ch.isspace() and not ch.isalnum() and ch != "\x00"


def _strip_emphasis_underscores(text: str) -> str:
    """Remove `_` characters that form CommonMark emphasis, preserving literal underscores."""
    tokens = []  # [kind ("lit" | "delim"), chars, can_open, can_close, orig_len]
    n = len(text)
    i = 0
    while i < n:
        if text[i] == "\\" and i + 1 < n:
            tokens.append(["lit", text[i:i + 2], False, False, 0])
            i += 2
        elif text[i] == "_":
            j = i
            while j < n and text[j] == "_":
                j += 1
            before = text[i - 1] if i > 0 else " "
            after = text[j] if j < n else " "
            b_ws, a_ws = before.isspace(), after.isspace()
            b_p, a_p = _is_punct(before), _is_punct(after)
            left = (not a_ws) and ((not a_p) or b_ws or b_p)
            right = (not b_ws) and ((not b_p) or a_ws or a_p)
            can_open = left and ((not right) or b_p)
            can_close = right and ((not left) or a_p)
            tokens.append(["delim", list(text[i:j]), can_open, can_close, j - i])
            i = j
        else:
            tokens.append(["lit", text[i], False, False, 0])
            i += 1

    # Match emphasis delimiters using CommonMark §6.4 stack rules
    openers: list[int] = []
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok[0] != "delim":
            idx += 1
            continue
        if tok[3] and tok[1]:  # can_close and non-empty
            matched_op = None
            for op_pos in range(len(openers) - 1, -1, -1):
                op_idx = openers[op_pos]
                op = tokens[op_idx]
                if not op[1]:
                    continue
                if ((op[2] and op[3]) or (tok[2] and tok[3])) and ((op[4] + tok[4]) % 3 == 0):
                    if op[4] % 3 != 0 or tok[4] % 3 != 0:
                        continue
                matched_op = op_pos
                break
            if matched_op is not None:
                op_idx = openers[matched_op]
                op = tokens[op_idx]
                use = 2 if (len(op[1]) >= 2 and len(tok[1]) >= 2) else 1
                del op[1][:use]
                del tok[1][:use]
                del openers[matched_op + 1:]
                if not op[1]:
                    del openers[matched_op]
                if tok[1]:
                    continue  # still has closing underscores left
            elif tok[2]:
                openers.append(idx)
        elif tok[2]:
            openers.append(idx)
        idx += 1

    return "".join("".join(t[1]) if t[0] == "delim" else t[1] for t in tokens)


def slugify(heading: str, defs: dict | None = None) -> str:
    code_spans: list[tuple[str, str]] = []
    masked_parts = []
    for is_code, seg, raw in _split_inline_code(heading):
        if is_code:
            masked_parts.append(f"\x00{len(code_spans)}\x00")
            code_spans.append((seg, raw))
        else:
            masked_parts.append(seg)
    text = _strip_heading_links("".join(masked_parts), defs, code_spans)
    text = URI_AUTOLINK.sub(r"\1", text)
    text = EMAIL_AUTOLINK.sub(r"\1", text)
    text = html.unescape(re.sub(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s+[^<>]*)?/?>|<!--.*?-->", "", text))
    text = re.sub(r"(?<!\\)\*", "", text)
    text = _strip_emphasis_underscores(text)
    text = ESCAPE.sub(r"\1", text)
    if code_spans:
        text = re.sub(r"\x00(\d+)\x00", lambda m: code_spans[int(m.group(1))][0], text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\- ]", "", text, flags=re.UNICODE)
    return text.replace(" ", "-")


def headings_of(text: str):
    """Heading texts in document order: ATX headings and Setext (underlined) headings, including inside containers."""
    for info in _parse_lines(text):
        if info.kind == "atx":
            yield info.atx_text
        elif info.kind == "setext_underline":
            yield info.setext_text


def anchors(text: str) -> set:
    defs = reference_defs(text)
    seen, found = {}, set()
    for heading in headings_of(text):
        slug = slugify(heading, defs)
        k = seen.get(slug, 0)
        candidate = slug if k == 0 else f"{slug}-{k}"
        while candidate in found:  # GitHub keeps counting until the anchor is unused
            k += 1
            candidate = f"{slug}-{k}"
        seen[slug] = k + 1
        found.add(candidate)
    for m in re.finditer(r"<a\s+(?:[^>]*\s)?(?:name|id)=[\"']([^\"']+)[\"']", mask(text, inline=True, html_blocks=False)):
        found.add(m.group(1))
    return found


def unwrap(target: str) -> str:
    target = target.strip()
    target = target[1:-1].strip() if target.startswith("<") and target.endswith(">") else target
    return html.unescape(target)


def indented_code_free(lines: dict, last: int) -> str:
    """Join `lines` (1..last) blanking top-level indented code blocks (legacy compatibility helper)."""
    out, prev_blank, in_code, in_list = [], True, False, False
    for i in range(1, last + 1):
        line = lines.get(i, "")
        blank_line = not line.strip()
        indented = line.startswith("    ") or line.startswith("\t")
        if blank_line:
            out.append("")
            prev_blank = True
            continue
        if indented and (in_code or (prev_blank and not in_list)):
            in_code = True
            out.append("")
        else:
            in_code = False
            if not indented:
                in_list = bool(re.match(r"^\s{0,3}(?:[-+*]|\d{1,9}[.)])(?:\s|$)", line)) or (in_list and not prev_blank)
            out.append(line)
        prev_blank = False
    return "\n".join(out)


def _inline_links_from_seg(text: str, line_nos: list[int]):
    """Yield `(lineno, target)` for inline links and images in `text`, recursing into link labels."""
    n = len(text)
    i = 0
    while i < n:
        is_img = text[i] == "!" and i + 1 < n and text[i + 1] == "[" and _unescaped_at(text, i)
        if is_img or (text[i] == "[" and _unescaped_at(text, i)):
            open_b = i + 1 if is_img else i
            close_b = _find_matching_bracket(text, open_b)
            if close_b is not None and close_b + 1 < n and text[close_b + 1] == "(":
                parsed = _parse_inline_link_dest_and_title(text, close_b + 1)
                if parsed is not None:
                    dest_start, raw_dest, close_p = parsed
                    yield line_nos[text.count("\n", 0, dest_start)], unwrap(raw_dest)
                    inner = text[open_b + 1:close_b]
                    inner_line_idx = text.count("\n", 0, open_b + 1)
                    yield from _inline_links_from_seg(inner, line_nos[inner_line_idx:])
                    i = close_p + 1
                    continue
        i += 1


def inline_links(text: str, base: int = 1):
    """(line, target) of inline links and images, including images nested in a link's text."""
    line_nos = list(range(base, base + text.count("\n") + 1))
    yield from _inline_links_from_seg(text, line_nos)


def _iter_ref_defs(text: str, inline_mask: bool = False):
    """Yield `(dest_lineno, normalized_label, unwrapped_target)` across all blocks and containers."""
    for bkind, blines in _iter_inline_blocks(_parse_lines(text)):
        if bkind != "text":
            continue
        seg = _mask_inline("\n".join(x.content for x in blines), inline=inline_mask)
        line_nos = [x.lineno for x in blines]
        pos = 0
        n = len(seg)
        while pos < n:
            parsed = _parse_ref_def_at(seg, pos)
            if parsed is not None:
                end_pos, label, raw_dest, dest_start = parsed
                yield line_nos[seg.count("\n", 0, dest_start)], label, unwrap(raw_dest)
                pos = end_pos + 1 if end_pos < n and seg[end_pos] == "\n" else end_pos
                continue
            nl = seg.find("\n", pos)
            if nl < 0:
                break
            pos = nl + 1


def extract_links(text: str):
    """(line number, target) for each link candidate; inline links and code spans may span source lines.

    Fenced and indented code blocks, raw HTML blocks, HTML comments and inline code are not links.
    """
    for lineno, _, target in _iter_ref_defs(text, inline_mask=True):
        yield lineno, target
    for _, blines in _iter_inline_blocks(_parse_lines(text)):
        seg = _mask_inline("\n".join(x.content for x in blines), inline=True)
        yield from _inline_links_from_seg(seg, [x.lineno for x in blines])


def reference_defs(text: str) -> dict:
    """label -> destination; the first definition of a label wins."""
    defs = {}
    for _, label, target in _iter_ref_defs(text, inline_mask=False):
        defs.setdefault(label, target)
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


def _resolve_doc_target(top: Path, source_path: Path, raw_target: str):
    """Resolve a Markdown link target relative to `source_path`; return `(dest_path, fragment)` or `(None, None)`."""
    if not raw_target or EXTERNAL.match(raw_target):
        return None, None
    file_part, _, fragment = raw_target.partition("#")
    file_part = file_part.split("?", 1)[0]
    file_part = unquote(ESCAPE.sub(r"\1", file_part))
    fragment = unquote(ESCAPE.sub(r"\1", fragment))
    if file_part.startswith("/"):
        dest = (top / file_part.lstrip("/")).resolve()
    elif file_part:
        dest = (source_path.parent / file_part).resolve()
    else:
        dest = source_path.resolve()
    return dest, fragment


def touches_linked_path(root: Path, changed: list[str]) -> bool:
    """True when any changed path is a relative link target (or inside a linked directory) from the docs."""
    top = Path(root).resolve()
    linked: set[str] = set()
    for path in doc_files(top):
        text = path.read_text(encoding="utf-8", errors="replace")
        for _, raw in extract_links(text):
            dest, _ = _resolve_doc_target(top, path, raw)
            if dest is None:
                continue
            try:
                linked.add(dest.relative_to(top).as_posix())
            except ValueError:
                continue
    for c in changed:
        for p in linked:
            if c == p or c.startswith(p + "/"):
                return True
    return False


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
            dest, fragment = _resolve_doc_target(top, path, raw)
            if dest is None:
                continue
            try:
                dest.relative_to(top)
            except ValueError:
                if not allow.covers("link", name, raw):
                    problems.append(f"{name}:{n}: link leaves the repository: {raw}")
                continue
            if not dest.exists():
                if not allow.covers("link", name, raw):
                    problems.append(f"{name}:{n}: broken link, no such path: {raw}")
                continue
            if fragment and dest.is_file() and dest.suffix.lower() == ".md":
                found = anchors_of(dest)
                if fragment not in found and fragment.lower() not in found:
                    if not allow.covers("link", name, raw):
                        problems.append(f"{name}:{n}: broken anchor, no heading '#{fragment}' in "
                                        f"{rel(top, dest)}: {raw}")
    return problems


def record_files(root: Path):
    d = root / CHATS
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and p.name not in NOT_RECORDS)


def table_row_lines(text_or_lines):
    """Lines `(lineno, text)` belonging to GFM tables (stopping at any interrupting block or blank line)."""
    if isinstance(text_or_lines, str):
        return [(info.lineno, info.content) for info in _parse_lines(text_or_lines) if info.in_table]
    # Compatibility path if a caller passes `[(lineno, line), ...]`
    return table_row_lines("\n".join(line for _, line in text_or_lines))


def readme_rows(root: Path):
    """File names of docs/chats/ records linked from table rows of docs/chats/README.md.

    Destinations are resolved against the README the way check_links resolves them (query and
    fragment dropped, escapes and percent-encoding decoded, `..` collapsed).
    """
    readme = root / CHATS / "README.md"
    targets = set()
    if not readme.is_file():
        return targets
    raw_text = readme.read_text(encoding="utf-8")
    defs = reference_defs(raw_text)
    chats = (root / CHATS).resolve()
    for info in _parse_lines(raw_text):
        if not info.in_table or info.table_part == "delim":
            continue
        masked_row = _mask_inline(info.content, inline=True)
        found = [t for _, t in _inline_links_from_seg(masked_row, [info.lineno])]
        for m in REF_USE.finditer(masked_row):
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
    out = []
    for info in _parse_lines(text):
        if info.kind == "atx" and info.atx_level == 2:
            out.append(info.atx_text)
        elif info.kind == "setext_underline" and info.setext_level == 2:
            out.append(info.setext_text)
    return out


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
