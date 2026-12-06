# Coordinates in the public build; main red on the changelog (JHW #652, #216)

Scheduled vers.forms lane session (claude, 13h run 3). Today's facsimile packages were already built
by the morning run (`vf-0003`, `vf-0004`, 14 ahead); nothing was posted, so nothing was recorded.

## Produced

- PR #661 (merged f4e0c65): `CHANGELOG.md` regenerated. Main at 4dad7fd failed every `ci_local`
  suite on the trailing `changelog --check` (six merged subjects missing); the changelog workflow had
  pushed the same file to `changelog/regenerate` but may not open the pull request (#640). Closes #652.
- `tools/build_public.py` copies `site/reader-coords.js` into a public build and marks each published
  version with a line whose published text differs from its stored line (an accepted reading or an
  explicit correction) `"noCoords": true`. Only the flag is published; the stored text and
  `acceptedReadings` are not.
- `site/reader-coords.js`: `addressable()` refuses a version marked `noCoords`; the dialog shows no
  Notes button when the reader passes no notes source (the public build ships no notes).
- Tests: `tests/test_build_public.py` `CoordinatesTests` (the module ships and notes do not; the flag
  for an accepted reading and for a correction; no stored text in the output; same input, same bytes;
  public and private readers address the same versions, through Node). `tests/test_reader_coords.mjs`
  covers the flag; `tests/test_release_packet.py` counts the new file in the preview.
- `tools/speed-budget.json`: three public byte limits raised for the module (one request, about 14 KB
  compressed), set the documented way from 3 runs (`docs/performance.md`,
  `docs/performance/2026-12-06-216-public-coords.json`).
- Scratch public build of p001 (not deployed): `p001-diary1-0` addressable, `p001-diary62a-0` marked
  and refused, the same answers as the private reader; `tools/public_audit.py` on it reports only the
  existing release-list finding.
- `docs/integration/reader-coordinates.md` ("Public build"), `docs/plan.md` and `claude/plan.md`
  (the Loupe is no longer an open build item).

## Author decisions

None stated in this session.

## Plan / next steps

- The change reaches the live site only at the next Edition post (`tools/post_poem.py`); nothing was
  deployed.
- Suggestion: `phone-viewports` failed once on the hosted runner for #661 with the 390 portrait menu
  count at 3 inside the 5 s wait (#620's helper) and passed on rerun; if it recurs, lengthen the wait.

## Status

Implemented and gated (`python3 tools/check.py`, `python3 tools/ci_local.py`). No poem text, card,
caption or presentation wording changed.
