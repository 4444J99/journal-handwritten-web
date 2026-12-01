# Reader: facsimile view beside the reading

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #251.

## Produced

- `site/reader-facsimile.mjs` and its wiring in `site/index.html`: Menu → Pages → **Facsimile** opens
  one dialog with three panels, scan, reading (only where a typeset edition exists) and card. The
  card is rendered as text (one definition list per domain), not as an image. Keyboard: tablist with
  arrows, Home/End, Escape, focus returned to the menu button; the reader's own keys are held off
  while it is open. Phone: full-viewport dialog, stacked card rows, no sideways scroll, 44 px targets.
- `site/data/cards.json`, written by `tools/build_edition.py --write` (and covered by `--check`) from
  data the build already has: `build_card`'s displayed rows, the editions, the reader scans. Pages
  listed are those passing the lighter gate's record checks that need no Studio export; 89 of 123.
  Flagged pages stay held.
- `tools/build_public.py` ships the module and only the released pages' cards (no edition links);
  `tools/prepare_release_packet.py` expects `data/cards.json` when it is written.
- Tests: `tests/test_reader_facsimile.py`, `tests/test_reader_facsimile.mjs`,
  `tests/reader-facsimile.test.mjs` (headless Chrome at 1280 and 390 px). Docs:
  `docs/integration/reader-facsimile.md`; `docs/edition.md` updated.

## Author decisions

None stated in this session. The work follows the standing rules (menus and text hidden until
tapped; no AI-written creative text: every value shown comes from the card data or the edition).

## Plan / next steps

- Suggestion: once a page is posted, its `entered` and `rev.date` fill from `posted.json` on the next
  `tools/build_edition.py --write`.
- Suggestion: the public build carries no edition pages yet, so the public reader shows scan and
  card only; carrying editions publicly is the author's call.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` compared with `main` in the same
  container, result in the pull request for #251.
