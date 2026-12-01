# Sharpness option samples for vf-0001

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run on issue #226.

## Produced

- `tools/sharpness_options.py`: for one page, renders the three sharpness approaches in open
  decision 10 of #207 (a: never above true size; b: ink traced to vector outlines; c: only the
  blurred backdrop enlarged, the artifact at most true size) at Instagram's square size
  (1080 x 1080) and at reader size (1135 x 1600), for the page, its first stanza and its first
  line, and one `index.html` that shows them side by side with pixel dimensions. Nothing is
  marked chosen; the sheet carries measurements only. The trace is deterministic and uses Pillow
  and NumPy only (method in `docs/sharpness-options.md`).
- `tests/test_sharpness_options.py` (19 tests, size rules included); `docs/sharpness-options.md`.
- The diary1 sheet was rendered outside the repository from the preserved 1390 x 1959 crop;
  rendered media is not committed.

## Author decisions

None stated in this session. Applied from #207: options before anything is fixed; "High quality,
no pixelation".

## Plan / next steps

- Suggestion: the author opens the sheet and names an approach (or a mix per subject); the
  facsimile and reel tools then apply only that rule.
- Suggestion: only diary1, diary3 and diary62a have preserved full-resolution crops in
  `production/assets`; other pages fall back to the reader's 1600 px tier, so their true size is
  smaller until the 2015 originals are cropped.

## Status

- Gate results are in the pull request.
