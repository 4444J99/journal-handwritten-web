# Avatar options: review sheet for D13 (JHW #70)

Cloud worker session for issue #70 (exchange 02 of the 2026-11-04 profile-picture chat).

## Produced

- `tools/avatar_options.py`: any number of local candidate images (kept outside git) → per candidate
  a 1080 square (never enlarged or cropped), 540 and 110 px circle previews with transparent corners,
  and measurements (paper colour, ink bounding box, ink clipped by the circle, edge clearance, ink
  share at 110 vs 1080 px, metadata found), on one sheet that marks none as chosen; `manifest.json`
  with every hash. Output only outside the repository or under the git-ignored `release/avatar/`.
- `docs/audience/avatar-handoff.md`: how to use it for D13.
- `tests/test_avatar_options.py`.

## Author decisions

None stated in this session. The record's own (#70, 2026-11-04): remove the words from the avatar;
extend the arms to match the legs' angle in a different direction; the name `vers.forms`.

## Plan / next steps

- Open for the author (D13): own-angle arm continuation (the supplied `v3`) or the legs' spread
  mirrored upward; whether the name's slang reading is acceptable (D14). Recovering `v2`, the original
  scans and the editing script from the archive volume needs his drive.
- Suggestion (Claude), not done: a mirrored-legs alternate can only be made from the original scan,
  which is not in this environment.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` run before merge. No image, account or post was changed.
