# Reader coordinates: loupe, notes drawer and stable addresses

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run on issue #216. It continues the
partial work on branch `wip/reader-loupe`. The design is in #200, and the author's decisions are
in #207.

## Produced

- `site/reader-coords.js` (from the WIP branch, completed). A zero-dependency module with:
  - a JavaScript port of the canonical tokenizer and the coordinate grammar;
  - the Coordinates dialog: tappable words, a loupe (address, characters, punctuation, and
    sentence/line/stanza selection), a notes drawer with kind filters, keyboard use, and phone
    layout.
- `site/index.html`:
  - a **Coordinates** button in the Versions menu, shown only for an addressable version;
  - `#piece/<piece>/<version>/<address>` read on load and on hash change, and written back as
    the selection changes;
  - the author's notes from `data/notes.json` passed to the drawer;
  - the test hooks `__jc.openCoords` and `__jc.coords`.
- Tests:
  - `tests/test_reader_coords.mjs` (from the WIP branch). Fixed two stale assertions: one version
    now has a differing accepted reading and is correctly left unaddressable, and one word
    selector's end is exclusive.
  - New `tests/reader-coords-dialog.test.mjs`: headless Chrome over the real `site/` at desktop
    and phone width.
  - Both run in `tools/ci_local.py`'s `node-tests` suite (`tests/*.mjs`).
- `docs/integration/reader-coordinates.md`: a technical note.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: before `tools/build_public.py` ships `reader-coords.js`, the public data needs to
  keep the stored line and the accepted reading distinct. Until then, the public build has no
  Coordinates button. See the note's "Not done here".
- Suggestion: once the reader data carries enrichment, add morpheme and syllable chips to the
  loupe.

## Status

- `python3 tools/check.py` OK after `--write` (new files recorded in `MANIFEST.sha256`).
- `python3 tools/ci_local.py`: see the pull request for the receipt.
