# Font coverage against the fill-in sheet

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #9 (record
2026-10-26, exchange 05). Technical work only. No line, font file or published file was changed.

## Produced

- `tools/font_coverage.py`: shows each character of the author's font-sheet list (X, the digits,
  `! ? & ( )`) with whether the public font maps it and whether `claude/fillin_sheet.pdf` has
  cells for it. It also lists every character in the transcription lines that the font does not
  map, with its code point, count, page ids and sheet status. Quotation blocks and the
  transcription markup are left out. No poem text appears in the output.
- The first draft also wrote its own blank HTML sheet. That command was dropped when
  `tools/fillin_font.py` (the PDF sheet and its ingest, #15) reached main during this run, so
  that there is only one sheet.
- Tests: `tests/test_font_coverage.py`.
- Docs: `docs/font-sheet.md`.

## Author decisions

None stated in this session. From the record: personal details were acceptable in the private
prototype as long as no one's last name appears, and its URL stayed private (2026-10-24).
Both were replaced on 2026-11-05 by the live public site (`docs/decisions.md`).

## Plan / next steps

- **author**, open: fill in and photograph `claude/fillin_sheet.pdf` (docs/font-fillin.md).
- **author**, open: decide whether `#`, `=`, `_`, `·`, `•` and `→` belong on the sheet. They
  appear in the transcriptions but are not in the font.
- **author**, open: post, withhold or remove for each of the 32 flagged pages (#207 item 7).
  Sheet: `tools/flagged_review.py sheet`.

## Status

- Public font: 78 mapped characters, including all 16 requested. Six characters from the
  transcriptions are missing from both the font and the sheet.
