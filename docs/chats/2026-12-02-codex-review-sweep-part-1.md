# Codex merged-review sweep, part 1 (2026-12-02)

Unattended workforce session, issue #467.

## Produced
- Audited every Codex review comment on merged pull requests #229, #233, #260, #261, #262, #265, #266, #267, #271 and #272 against the current tree.
- Added regressions and completed the remaining accessibility, release procedure, external-input provenance, posting-log, sample provenance, Studio publication, deposit validation and discourse-validation fixes.

### Merge with main (issue #479, cloud worker, Claude)

- Merged origin/main into the branch. The conflict in `docs/chats/README.md` kept both rows.
- The gate failed on the branch before the merge: 17 studio-cf node tests. Since the branch, the publish compiler adds `data/cards.json` and `reader-facsimile.mjs` to a candidate, but the static pre-render (`studio-cf/prerender_release.mjs`) refused both paths as `unsafe_path`. The browser publish path also refused the extra generated file (`unapproved_file_list`). Fixed: the pre-render allows the same paths as the R2 reader (`lib/public-reader.js`), and `.mjs` is typed as JavaScript. The server path's asset check (`lib/publish-api.js`) accepts `reader-facsimile.mjs`. The compiler writes `data/cards.json` only when the source carries cards: `prepare_publish.py` does, and the browser catalogue does not, so a browser publication has no cards.
- After the merge, main's `tests/test_flagged_review.py` (#461) expected a flagged page ruled public (`vis-diary19`) to stay held. The branch's `facsimile_post.before_gate` lifts that hold once the page is ruled public, as `facsimile_gate.check_people` does, so the test now expects only diary37 (held for its copied passage).

### Review round on 2163765 (cloud worker, Claude)

Fixes for the 11 findings of the adversarial review of `d0e2787`/`2163765`, each with a test that fails without it:
- Browser (free-plan) publishing: the server derives `data/cards.json` from its trusted catalogue (`prepare_publish.py` now puts `cards` in `catalog.json`) and stores those bytes itself. The browser's file entry must match that text. `reader-facsimile.mjs` is an approved asset. Tests: `studio-cf/tests/publish-storage.unit.test.mjs` (publishes cards and module; refuses substituted cards), `tests/test_studio_publish.py`.
- Published cards carry no edition links (`publicCardsText` in `studio/publish-compiler.mjs`, as `tools/build_public.py` writes them).
- Search results: the screen-reader suffix uses the existing `.vh` class, so it no longer shows on screen (`tests/reader-search.test.mjs`).
- `facsimile_post.before_gate` guards the type of a `vis-<page>` ruling, as `facsimile_gate.check_people` does (`tests/test_caption_options.py`).
- `flagged_review`: the copied-passage reason is recorded once.
- `discourse.render_entry` takes its versions from the repository being built (`--repo`); a piece with no version refuses instead of linking `p001/None`.
- `deposit.check` reports a `metadata` that is not an object.
- `release_day.py` step 3 now runs `search_index.py` (check, write and dry run, with new `--root`/`--out` options), matching `docs/release-daily.md`.
- `card_fields._anchor_photo` compares parsed instants (Codex 4754227089).
- Regression tests for #262 (`reel_audio_pairs.input_name`), #265 (retired POSTED markers, held packages outside the window, fingerprint without a folder), #267 (Facsimile button on page-strip turns), #271 (site address unset).
- #229's ten findings and five of #233's were already fixed on main, each with a test. The pull-request body lists every finding and its disposition, and replies were posted on the source PRs.

## Author decisions
- None new in this session.

## Plan / next steps
- None. The pull-request body lists each review finding and its disposition.

## Status
- Fixes pushed; awaiting cross-vendor review of the new head.
