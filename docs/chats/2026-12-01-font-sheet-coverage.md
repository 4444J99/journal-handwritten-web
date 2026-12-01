# Font sheet: coverage report and blank sheet

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #9 (record
2026-10-26, exchange 05). Technical work only; no line, font file or published file was changed.

## Produced

- `tools/font_coverage.py`: `report` lists the author's font-sheet characters (X, digits,
  `! ? & ( )`) with whether the public font maps each, and every character in the transcription
  lines the font does not map (code point, count, page ids). Quotation blocks and the
  transcription markup are left out. `sheet` writes a private printable sheet (requested
  characters, then missing ones, three boxes each) to the git-ignored `release/review/`, refused
  under published folders. No poem text in either.
- Tests: `tests/test_font_coverage.py` (synthetic font from `tests/make_test_font.py`).
- Docs: `docs/font-sheet.md`; plan line in `docs/plan.md` and `claude/plan.md`.

## Author decisions

None stated in this session. From the record: personal details were acceptable in the private
prototype as long as no one's last name appears, and its URL stayed private (2026-10-24);
replaced on 2026-11-05 by the live public site (`docs/decisions.md`).

## Plan / next steps

- **author**, open: fill in and photograph the font sheet (`python3 tools/font_coverage.py sheet`).
- **author**, open: post, withhold or remove for the 32 flagged pages (#207 item 7; sheet:
  `tools/flagged_review.py sheet`).

## Status

- Public font: 78 mapped characters; all 16 requested are mapped; 6 corpus characters missing
  (`#`, `=`, `_`, `·`, `•`, `→`).
