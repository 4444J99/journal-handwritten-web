# Erasure masked on the scan (reader and Studio)

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #416 (follow-up to #55,
the 2026-11-03 cut-up record).

## Produced

- `site/reader-features.js`: `erasureMasks(version, {pieces, pages})` (each dropped line of an
  erasure with its page box, from `foldInModel`'s `dropped`) and `boxInCrop` (a page box inside a
  drawn crop).
- `site/index.html`: while an erasure version is the one in view, its dropped lines are masked on
  every scan leaf of the page (book scan view, study scan), on the facsimile dialog's scan, and on
  the canvas page and line crops; kept lines are untouched. The mask is the struck-line style (ground
  colour over the line box, one 1.5px ink rule) and adds no text. Choosing an erasure (its version
  control or a `#piece/...` link) names it as the version in view without focusing a line of its
  source version; choosing another version clears every mask. `window.__jc.erasure()` reports the
  masked line ids for tests.
- `studio/index.html`: the Cut tab, with method `erasure`, previews each page of the cut with its
  struck lines masked the same way (`cutUpErasureMasks` in the cut-up helper block).
- `tests/fixtures/erasure/`: a fixture erasure of `p001` (keeps blocks 0, 2, 4 of `diary1`) and
  `build.mjs`, which writes a fixture build of the site; `site/data/j.json` is unchanged.
- `tools/verify_site.mjs --site DIR` to check such a build.
- Tests: `tests/reader-erasure.test.mjs` (Chromium, desktop and iPhone 13 with reduced motion),
  mask-model tests in `tests/test_reader_cut_up.mjs` and `tests/test_cut_up.mjs`.
- Docs: "Erasure on the scan" in `docs/contracts/cut-workflow.md`.

## Author decisions

None stated in this session. The work answers his #55 request ("fold-in view, erasure version type on
scans, tap line to see source page"), record 2026-11-03.

## Plan / next steps

- Author: make an erasure in the Cut tab when he wants one; nothing is published by this work.
- Suggestion (Claude), not done: the Studio's saved erasure records are line-level, while a reader
  version's `P` keeps whole blocks; when the first erasure goes into `site/data/j.json`, the
  integrator decides how a line-level erasure is expressed there.

## Status

`python3 tools/check.py` and `python3 tools/ci_local.py` run before merge; `tools/verify_site.mjs`
run on a fixture build.
