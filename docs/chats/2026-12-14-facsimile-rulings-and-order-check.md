# Facsimile rulings and posting-order check

Date: 2026-12-14 (America/New_York). Branch `fix/facsimile-rulings`; issues #253 and #409.

## Produced

- `release/facsimile/rulings.json`: the author's standing rulings (flagged pages public, pages with
  copied passages posted). `tools/facsimile_gate.py` loads them and `tools/facsimile_post.py` merges
  them under any Studio decision; a choice recorded in the Studio, including a spread card, still wins.
  The queue, batch, cadence, caption, grid, notebook-map and flagged-review tools read the same rulings.
  With the newest Studio export, the queue now slates 120 pages in notebook order. vf-0001 is
  posted, and vf-0046 and vf-0047 fail the exposure check.
- Tests: `tests/no_rulings.py` keeps the older hold tests on a tree without rulings;
  `tests/test_facsimile_rulings.py` covers loading, merging, spread cards, malformed files and notes.
- Check of the posting folder the author posts from (`versforms_for_muse`, 121 posts) against the
  notebook and the live profile:
  - All 123 page crops sit in the 2015 two-page scans, in notebook order.
  - The only scan sides with no page are the blank inside cover, spread 6 (a second scan of spread 8)
    and spread 25 (a half-covered second scan of spread 26).
  - Every folder image is the right page for its number.
  - Live posts vf-0005 to vf-0040 show the folder image of that number, in order. The profile has
    40 posts.
- Crop coverage check of all 63 spreads by four independent reviewers. The crops of vf-0070, 0071,
  0082, 0092, 0103, 0114, 0115 and 0117 left out real writing, from 2 to about 20 lines each. In
  the first 50 pages only small marks fall outside a crop. At the author's word, those eight
  images in the posting folder were rebuilt from the whole page of the 2015 scan (the old images
  are backed up outside the repository). Their `.json` files still describe the old crops.
- `docs/decisions.md` and the operator pages describe the rulings. A private path was removed
  from the 2026-12-14 release-day record.

## Author decisions

- 2026-12-14, quoted from the hand-off: "None of the pages should have been held back." He wants
  the posts in exact notebook order.
- "Muse posts as I give it the command to." The dates in the posting folder are not a timer.
- Posting a page records the scan only: "They were posted, yes, but that's the extent of it." No
  transcribed line is confirmed by a post.
- "Yes, rebuild them": rebuild the eight cut-short images in the posting folder.
- "Yes, finish it": finish and open the pull request.
- "Yes, record them": record the posted pages in `release/facsimile/posted.json`.

## Plan / next steps

- Recorded on his word: vf-0005 to vf-0040 (36 pages) in `release/facsimile/posted.json`, with the
  dates the live feed shows. vf-0001 was already recorded. vf-0002 to vf-0004 (diary2, diary2a,
  diary3) are live but not recorded: no record holds the day they went up, and the posted command
  needs a real date. The repository queue will slate them until he gives one.
- Suggestion: the repository's own crops (`site/img/p/`) for the same eight pages still cut off
  writing (`docs/plan.md`). Recropping them is a separate change.
- Suggestion: vf-0041 ends mid-sentence and no scanned page continues it. Only the physical
  notebook can show whether a leaf is missing there.

## Status

Merged in #823. posted.json records vf-0001 and vf-0005 to vf-0040; vf-0002 to vf-0004 wait for their dates.
