# Archive bundle rebuilt (JHW #8)

Cloud worker session for issue #8 (exchange 04 of the 2026-10-26 journal-build record: next steps,
archive bundle, font v1, cut-off text recovery).

## Produced

- `tools/archive_bundle.py`: `build` writes the private archive bundle to the git-ignored
  `archive-bundle/` folder from `source/canonical.json`, `studio/data/review.json` and the page
  images: per-page plain text and Markdown, the whole notebook in one file of each,
  `journal.json` (123 pages in notebook order with blocks and lines; 126 pieces with their draft
  groups, 17 of them with more than one draft), `flagged.json` (32 visibility-flagged pages),
  copies of the page images (`p`, `i`) and the six 2015 spreads, and `MANIFEST.sha256`.
  Author-corrected lines carry the corrected text and are marked; author-confirmed lines are
  marked; blocks recovered from the spreads on the 8 cut-off pages are marked. Every image is
  checked against its canonical sha256 before copying. `verify` checks a bundle against its
  manifest. Refuses published folders and directories that do not hold a bundle.
- `tests/test_archive_bundle.py`; `.gitignore` entry; README section "Not in this repository yet"
  and the plan's "What exists" row updated.

## Author decisions

None stated in this session. Issue #8 records none (the author asked what comes next).

## Plan / next steps

- Author: fill in and photograph the font fill-in sheet (`claude/fillin_sheet.pdf`) for the weak
  characters. The original `ingest_fillin.py` was not recovered; `tools/glyph_workflow.py
  import-capture` takes labelled crops.
- Author: rule on the 32 flagged pages (`python3 tools/flagged_review.py sheet`, #225).
- Suggestion: if the 2015 originals are supplied, add their sha256 to the bundle manifest.

## Status

Built; the two author items above are open.
