# Font sheet and font coverage

Issue #9. The author's plan item from 2026-10-24: fill in the font sheet with X, the digits
and `! ? & ( )`, then photograph it. Filling it in is his hand; this page covers the tool that
says what the sheet should hold and prints a blank one.

```sh
python3 tools/font_coverage.py report [--font site/fonts/handwriting.woff2] [--data site/data/j.json] [--json FILE]
python3 tools/font_coverage.py sheet  [--font ...] [--data ...] [--out release/review/font-sheet.html]
```

Needs fontTools and brotli (`python3 tools/bootstrap_env.py`, or the `.venv`).

## What it reports

- **requested**: each character of the author's list, whether the font's character map has it,
  and how often it occurs in the transcriptions.
- **corpus**: every character used in the transcription lines that the font does not map,
  with its code point, count and page ids. Quotation blocks (withheld on the site) are left
  out, and so is the transcription markup (`[[?]]`, `[[? x]]`, `[[struck: x]]`, `[[ins: x]]`,
  see [uncertain-readings.md](uncertain-readings.md)); the text inside a mark is counted.

"In font" means the character map points at a glyph. It does not say whether that glyph was
drawn from the author's hand or added as a placeholder; only he can say that by looking.

## The sheet

One self-contained, printable HTML page: the requested characters first, then any corpus
character the font lacks, each with its code point, its font status and three empty boxes
with a baseline. It is written to `release/review/` (git-ignored) by default and refused under
`site/`, `studio/`, `studio-cf/`, `playground/` and `release/posts/`. No poem text is read
into the report or the sheet: only single characters, counts and page ids.

## State on 2026-12-01 (public font, 78 mapped characters)

All sixteen requested characters are mapped. Corpus characters the font lacks: `#` (2 pages),
`=` (1), `_` (2), `·` (1), `•` (1), `→` (1); the site shows those in the fallback face.

Waiting on the author: fill in and photograph the sheet. Turning the photographs into glyphs
goes through `tools/glyph_workflow.py import-capture` ([t10-glyph-workflow.md](t10-glyph-workflow.md)).

Tests: `tests/test_font_coverage.py`.
