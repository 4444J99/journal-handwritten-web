# Reel, audio and MIDI option sheets for vf-0001

Date: 2026-11-30 (America/New_York). Scheduled vers.forms lane run (19h). Follows PR #211.

## Produced

- `tools/media_options.py`: renders, for one page, every reel movement the #207 record names
  (A–E), the card placements (start, between stanzas, end) and the two readings of
  "3/4 poem and 1/4 metadata" (time and frame space), each loop alone at three tempos, one stack
  per tempo ducked and panned by the syllable grid, and type 1 MIDI files with every parameter
  set; one `index.html` opens them all. Nothing is marked chosen.
- `tools/facsimile_post.py`: `backdrop` takes a frame size and `framed` centres on its own
  canvas, so reels reuse treatment 9; post packages are byte-identical to before (checked on
  vf-0003).
- `tests/test_media_options.py`; `docs/media-options.md`.
- The p001 sheet was rendered outside the repository; rendered media is not committed.

## Author decisions

None stated in this session. Applied from #207: options before design; tempo is the author's;
the reel never holds a daily post.

## Plan / next steps

- Suggestion: the author opens the sheet and names which reel options, card placement, length,
  tempo and loops go further; the tool then renders only those for each queued page.
- Suggestion: vowel and consonant tracks need the CMU pronouncing dictionary vendored.

## Status

- Gate results are in the pull request.
