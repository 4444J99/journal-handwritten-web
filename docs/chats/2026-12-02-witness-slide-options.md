# Photo witness as a second slide: options (JHW #451)

Cloud worker session for issue #451: option samples for `docs/decisions.md` Left open 23, part 2
(whether a photo witness becomes a second slide where one exists), none chosen.

## Produced

- `tools/witness_slide_options.py`: for one page and the photos the author supplies (outside the
  repository), writes to `--out` (outside the repository) option `00` (today's one-slide post,
  `facsimile_post.post_slide()`, byte for byte) and, per photo, the photo as slide 2 after the page or
  slide 1 before it, fitted whole, plus the same two cropped to the page's region where
  `source/witnesses.json` gives one (`--witness WIT_ID` per photo; a `region: {x, y, w, h}` key the
  register's schema does not have yet, so no region option is made from the committed register).
  Photo slides are `post_slide()` itself (grey, soft shadow, 1080 x 1350, never above true size), each
  a fresh JPEG with no Exif, XMP, GPS, ICC or IPTC. Per option: alt lines from today's template
  ("Photo of" for "Scan of", at most 100 characters) and `facsimile_gate.check_limits`. `index.html`
  labels options by parameters only, with each photo's size as captured and as shown; `manifest.json`
  `"chosen": null`. Exit 64 on no `--photo` (usage line), a refused `--out` (inside the repository,
  named for `site/`, `studio/`, `studio-cf/`, `playground/`, `release/posts/`) or a photo inside it.
- `tests/test_witness_slide_options.py` (synthetic photo made in the test).
- `tools/author_waiting.py`: `OPTION_SHEETS` matched on an item's text when it has no topic, and Left
  open 23 → `tools/witness_slide_options.py`; `studio/data/waiting.json` rebuilt; a test in
  `tests/test_author_waiting.py`.
- `docs/witness-slide-options.md`, a section in `docs/facsimile.md`, a row in `docs/waiting.md`.

## Author decisions

None stated in this session. The issue cites `docs/decisions.md` Left open 23 (#253), Left open 8
(device and place in public) and #207 (options before any design).

## Plan / next steps

- [author] Run the tool on a page with a photo witness and rule on Left open 23.
- Suggestion (Claude): if the author wants the region options, add an optional `region` field to
  `schemas/witness-record.schema.json` and `tools/witnesses.py` as a separate change.

## Status

Tool, tests and docs in the pull request for #451. Nothing chosen; `tools/facsimile_post.py` output
unchanged; no photo committed.
