# Facsimile post: grey single image, caption-only card, derived tags (JHW #253)

Cloud worker session for issue #253: bring `tools/facsimile_post.py` and `docs/facsimile.md` into
line with the format the author approved for launch.

## Produced

- `tools/facsimile_post.py` (`facsimile-post/5`): one slide per page, 1080 x 1350, the full page on
  flat mid grey `rgb(128,128,128)` over a soft shadow (`post_slide`); no halves, no card slides.
  Caption: one plain opening line from the set's template, the card, then five tags. Card: `piece`,
  `readers` and `text` (link in bio) removed; `form` and `quoted` added (shown only where set);
  `total` renamed `syllables.total` and placed under `syllables`; `related` only from author-confirmed
  links. One alt line of at most 100 characters. `--per-day 3` allowed (one set of three).
- Tags: #253 (the author's newer decision) replaces the per-piece vocabulary of `tools/tag_set.py`
  (#287) for the post and the deposit; `tag_set` stays as the per-piece report, and its doc in
  `docs/facsimile.md` says so. `tests/test_tag_set.py` now holds the package to the launch tags.
- Card slides (option tools only) leave out the caption-only `form` and `quoted` rows
  (`slide_rows`), so the square slides keep the field list the uniformity test (#292) measures.
- Data: `release/facsimile/judgement.json` (form and mode per page: author, readers or null; empty),
  `release/facsimile/related.json` (`diary1` and `diary62a`, confirmed by the author),
  `release/facsimile/set-C.json` (derived tag lists, caption opening templates; `state` set values
  removed).
- `tools/facsimile_gate.py`: limits for one 1080 x 1350 slide, at most 5 hashtags, alt text at most
  100 characters, scale check without a backdrop. The four-check gate is unchanged.
- `tools/card_fields.py` and `schemas/card-record.schema.json`: provenance for the new fields;
  `record.judgement`.
- `tools/public_audit.py`, `tools/deposit.py`, `tools/posting_log.py`: one slide, derived tags,
  pace 3.
- Tests: `tests/test_facsimile_post.py` (look, caption, tags, alt, `LaunchDecisions`), and the
  limits, branches, audit, deposit, posting log and palette tests updated.
- Docs: `docs/facsimile.md` (launch format, Look, Caption, Tags, Judgement fields, limits),
  `docs/release-daily.md`.

## Author decisions

From #253 (2026-11-30 / 12-01): style 6 on mid grey with a soft natural shadow; metadata in the
caption only; one image per page; tags from the record, five required; `related` only
author-confirmed links; own-text counts; form and mode on the record, assigned by him, readers or
null; release in sets of three.

## Plan / next steps

- Waiting on the author: the form of each page (sets `#poetry` and the opening line); the wording of
  the opening line if he wants other than the metadata template in `set-C.json`; cadence.
- Suggestion: a batch export (manifest CSV/JSON over a set of packages) for the hand-off test.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` in the pull request. Nothing posted; no form or
mode assigned; no poem text written.
