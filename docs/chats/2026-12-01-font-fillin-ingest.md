# Font fill-in sheet ingest (issue #15)

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #15
(2026-10-26 journal build chat, exchange 11: "proceed with all suggestions").

## Produced

- `tools/fillin_font.py`: reads the sheet's own layout from `claude/fillin_sheet.pdf` (cells, guides,
  labels, registration marks); `ingest` finds the four marks in each photograph, straightens the page,
  recognises which page it is, cuts every cell, keeps the ink, traces it into outlines and builds a
  separate TrueType test font, optionally over a base font (`--base`, glyphs and GSUB carried over,
  sheet characters replacing the same characters). `--pick CHAR=N` chooses a sample; otherwise the
  first filled sample is used and marked as not an author choice. Writes the font, `manifest.json`
  (hashes only, no paths) and `proof.png`. Refuses output under `site/`, `studio/`, `release/` and
  similar. `layout` and `blank` print the layout and render a blank page.
- Tests: `tests/test_fillin_font.py` (synthetic photographs: tilted, shaded, blurred, JPEG).
- Docs: `docs/font-fillin.md`; README, `docs/plan.md`, `claude/plan.md` and
  `docs/t10-glyph-workflow.md` now point to the tool in place of the lost `ingest_fillin.py`.

## Ledger of issue #15 (what the author accepted on 2026-10-25)

| Accepted suggestion | State |
|---|---|
| Review studio (line-by-line confirm, Decisions tab, photo inbox) | In the repository: `studio/`, `studio-cf/` |
| Apply studio reviews to transcripts | `tools/source_foundation.py apply-reviews` |
| Versions layer in the merged piece (peel a stack) | `site/index.html` (version stacks, peel gesture); new-version photos: `source_foundation.py ingest-photo` |
| Font fill-in sheet + ingest | Sheet `claude/fillin_sheet.pdf`; ingest rebuilt in this run (`tools/fillin_font.py`) |
| Copyright deposit prep (`make_deposit.py`: one PDF per poem, refuses unverified) | Not in the repository; whether to file GRUW is left open by the author |
| Plan doc | `docs/plan.md`, `claude/plan.md` |

## Author decisions

None stated in this session. The work follows his acceptance of all six suggestions (#15, 2026-10-25).

## Plan / next steps

- Author: fill in and photograph the sheet, then run `python3 tools/fillin_font.py ingest` (see
  `docs/font-fillin.md`) and choose samples with `--pick`. Whether any of it replaces the public font is his.
- Author (from #15, still open): review transcripts in the studio and answer its Decisions tab; real-iPhone
  test of the merged piece including peeling a stack.
- Suggestion (Claude): a GRUW deposit generator can be rebuilt as its own change if he decides to file.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py`: results in the pull request.
