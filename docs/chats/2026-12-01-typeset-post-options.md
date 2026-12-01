# Typeset post option samples

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #414 (from #253,
decision 6 and ledger row 6).

## Produced

- `tools/typeset_post_options.py --piece p001 [--out DIR]`: sets the edition text of a piece whose
  top version is fully verified (`build_edition.edition_of`; other pieces exit 3) as 1080 x 1350
  JPEG posts in seven options, one folder per option, with a contact sheet (`index.html`) labelling
  each by its parameters (typeface, size, leading, measure, margins, block, vertical position, paper
  and ink tone, furniture) and listing each font's licence, and a text-free `manifest.json`
  (`"chosen": null`). No caption, title or other words are written; the only furniture is a numeral
  folio and a plain rule. Output defaults to the git-ignored `release/typeset-options/<piece>/`.
- Fonts added to `tools/fonts/` with their SIL OFL 1.1 licences: Libre Caslon Text, EB Garamond,
  IM FELL English (from `google/fonts`); DejaVu Sans Mono was already there.
- Every slide: no JPEG metadata segments, within `facsimile_gate.check_limits` (size, slides,
  metadata, caption, tags; scale and alt recorded as not applicable). For `p001`: 22 lines in every
  option, no turnovers, no missing glyphs; options 02 and 06 run to two slides.
- `tests/test_typeset_post_options.py` (14 tests), `docs/typeset-post.md`, a section in
  `docs/edition.md`, a line in `docs/plan.md` and `claude/plan.md`, `.gitignore` entry.

## Author decisions

None stated in this session. Recorded earlier (#253, decision 6): typeset is a separate post type
with its own look; reference: typeset as the Woolfs would have.

## Plan / next steps

- Open for the author: the typeset post's look (which option, or which parameters to change), and
  whether a typeset post may run to more than one slide.
- Suggestion (Claude, not decided): once a look is chosen, record it as data (like
  `release/facsimile/palette.json`) and build the post from it.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` RESULT: PASS on the uncommitted tree
  (2180 Python tests, 381 node tests; listed skips only), where public-guard saw no committed change.
- On the commit, `python3 tools/public_guard.py` reports 3 personal-name findings: line 1 of each new
  OFL licence file (the font's copyright notice, naming its designers; one has an e-mail address).
  The OFL requires that notice to travel with the font. An exemption in the guard was not made here
  (a change to a privacy guard is the author's call), so the pull request is left open, not merged.
- Open for the author: how third-party font licence notices pass the guard (an exemption for
  `tools/fonts/*-OFL.txt`, or keeping the fonts outside the repository).
