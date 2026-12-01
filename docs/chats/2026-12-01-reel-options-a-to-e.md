# Reel options A to E rendered so the author can see them all

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #223. Follows PR #212.

## Produced

- `tools/media_options.py` (media-options/2): the reel sheet now renders every movement A–E x
  card placement (end, between stanzas, start) x length (15 and 30 s by default) as silent
  1080 x 1920 H.264 reels, 30 in all for diary1, each with a storyboard. The index lists every
  variant with its frames, poem frames and the card's frames and start/end seconds;
  `reel/reels.json` holds the same parameters and every reel's shot list.
- Timing maths as small functions (`quarter`, `proportional`, `lines_before_break`,
  `cut_segment`, `schedule`, `card_span`); movements B and D (single moves) are paused at the
  stanza break for the between placement; C gains a shot ending on the stanza gap.
- The frame-space split (card in the top or bottom quarter of the frame) is removed: #223 states
  the 3/4 : 1/4 ratio is of duration, not layout.
- `tests/test_media_options.py`: timing tests (quarter split, rounding, placement frames,
  between at the stanza break, shot continuity across the cut, every option filling its frames at
  24 and 30 fps); `docs/media-options.md` (Reel timing); `docs/plan.md` and `claude/plan.md`.
- The diary1 sheet was rendered outside the repository; rendered media is not committed.

## Author decisions

None stated in this session. Applied from #207 and #223: "i need to see them all"; reels are
vertical and use tops and bottoms; "3/4 poem and 1/4 metadata" is a ratio of duration, not
layout; options before design.

## Plan / next steps

- Suggestion: the author opens the sheet and names which reel (movement, card placement,
  length) goes further; the tool then renders only that for each queued page.

## Status

- Gate results are in the pull request.
