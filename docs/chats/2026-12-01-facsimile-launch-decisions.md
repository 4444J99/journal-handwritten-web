# Facsimile launch decisions: page 1 posted, grey single image, caption-only card (JHW #253)

Cloud worker session for issue #253, which records the author's decisions of 2026-11-30 and
2026-12-01 made in the claude.ai Project chat after #207.

## Produced

- `release/facsimile/posted.json`: `diary1` posted 2026-11-30 (written with
  `tools/facsimile_post.py posted --page diary1 --date 2026-11-30`, the author's post as recorded
  in #253). The queue now starts after page 1.
- `docs/decisions.md`: the #253 decisions added to Release, Card and metadata and Look; Left open
  items 3, 5 and 7 updated, items 23 and 24 added.
- `docs/plan.md`: a "Facsimile launch" note pointing here.
- The tool changes the decisions call for (grey 1080 x 1350 single image, caption-only card,
  derived tags, own-text counts, confirmed-only `related`) are separate pull requests; see the
  ledger on #253.

## Author decisions

As stated in #253 (2026-11-30 and 2026-12-01):

1. Launch with style 6, not treatment 9: flat mid grey `rgb(128,128,128)`, soft natural shadow, no
   coloured shadow or sliver.
2. Metadata lives in the caption only; no card slides.
3. Posts only for now; reels, audio and MIDI wait.
4. One image per page; the half-page slides are not posted ("it doesn't increase the legibility.").
5. Archive by page for now; `piece` is provisional.
6. Typeset is a separate post type with its own look (reference: typeset as the Woolfs would have).
7. Tags come from the record's metadata; five are required.
8. Release in sets of three; cadence undecided.
9. Order across lanes: "we'll decide that as we go."
10. The corpus is not one notebook; profile-level text must not describe a single notebook.
11. Form, prosody and mode go on the record; judgement fields are assigned by him, by readers, or
    stay `null`.
12. Later evidence changes metadata (a phone photo of page 1 suggests an earlier writing date).
13. Hand-off test: the whole first set in one format, checkable as a batch, for Meta's Muse agent.

## Plan / next steps

Waiting on the author (from #253, "Open"): cadence and start; the 32 flagged pages and the 22
pages with copied passages; the date of the photo of page 1; the form of each page; whether a
photo witness becomes a second slide; whether the posted page 1 caption is edited.

## Status

`python3 tools/check.py` OK. Nothing posted, no line confirmed, no piece sorted; no poem text in
this record.
