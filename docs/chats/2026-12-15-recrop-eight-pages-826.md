# Chat record: recrop-eight-pages-826

Date: 2026-12-15 (America/New_York).

## Produced

- Issue #826: the eight page scans that cut off writing (diary37, diary37a, diary43,
  diary48, diary53a, diary59, diary59a, diary60a) recropped to the whole page of the
  2015 flatbed spreads, matching the rebuilt posting images of 2026-12-14.
- Regenerated `site/img/p/` masters plus the `i/`, `m/`, `p480/`, `p800/`, `crop/`
  and `studio/img/thumbs/` tiers for the eight pages; updated `site/data/j.json`,
  `site/data/cards.json`, `studio/data/review.json`, `source/canonical.json`,
  `source/scan-inventory.json`, `images-crops.json`, `images-sizes.json`, the
  `manifest/` shards and `tools/size-budget.json` (reviewed baseline raise for the
  larger full-page images).
- Each of the eight pages carries an uncertainty note that its transcription was
  taken from the earlier clipped crop and stays open for re-verification.

- Review fix (Claude worker, 2026-12-15): remapped the line geometry of diary48 and diary53a from the old clipped frames to the enlarged frames in `j.json`, `review.json` and `canonical.json`, rebuilt their crop covers, and added `tests/test_recrop_line_geometry.py`.

## Author decisions

None stated in this session.

## Plan / next steps

- Devin queue worker (2026-12-15): claimed workforce issue #826, rebuilt the crops
  from the 2015 spread originals, refreshed all derived tiers and metadata, and
  opened a pull request for the other vendor's review.

## Status

Pull request open, awaiting the other vendor's review.
