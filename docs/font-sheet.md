# Font coverage against the fill-in sheet

Issue #9. The author's plan item from 2026-10-24: fill in the font sheet with X, the digits and
`! ? & ( )`, then photograph it. The sheet is `claude/fillin_sheet.pdf` and its photographs are
read into a test font by `tools/fillin_font.py` ([font-fillin.md](font-fillin.md)). Filling it in
is his hand. This page covers the report that shows which written characters the font lacks
and whether the sheet has cells for them.

```sh
python3 tools/font_coverage.py [--font site/fonts/handwriting.woff2] [--data site/data/j.json] \
    [--sheet claude/fillin_sheet.pdf] [--json FILE]
```

Needs fontTools and brotli (`python3 tools/bootstrap_env.py`, or the `.venv`).

## What it reports

- **requested**: each character of the author's list, whether the font's character map has it,
  whether the fill-in sheet has cells for it, and how often it occurs in the transcriptions.
- **corpus**: every character used in the transcription lines that the font does not map,
  with its code point, count, page ids and whether the sheet has cells for it. Quotation
  blocks (withheld on the site) are left out, and so is the transcription markup (`[[?]]`,
  `[[? x]]`, `[[struck: x]]`, `[[ins: x]]`; see [uncertain-readings.md](uncertain-readings.md)).
  The text inside a mark is counted.

"In font" means the character map points at a glyph. It does not say whether the author drew
that glyph or it was added as a placeholder. Only he can tell by looking. No poem text appears
in the report, only single characters, counts and page ids.

## State on 2026-12-01 (public font, 78 mapped characters; sheet, 48 characters)

All sixteen requested characters are mapped in the font and have cells on the sheet. Six
characters that appear in the transcriptions are not in the font and have no cells on the sheet:
`#` (2 pages), `=` (1), `_` (2), `·` (1), `•` (1) and `→` (1). The site shows them in the
fallback face. Whether they belong on the sheet is for the author to decide.

Tests: `tests/test_font_coverage.py`.
