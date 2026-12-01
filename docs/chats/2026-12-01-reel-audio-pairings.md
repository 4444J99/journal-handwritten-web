# Reel and audio pairings for diary1

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #255.

## Produced

- `tools/reel_audio_pairs.py` (reel-audio-pairs/1): for one page, every reel movement A–E at
  30 s x card placement (end, between stanzas, start) x audio option 1–4 (`tools/poem_audio.py`)
  x two tempos (30 and 60 BPM by default), each a playable 1080 x 1920 MP4; one `index.html`
  listing every pairing with its parameters, `pairs.json` and `manifest.json`. For diary1: 120
  pairings. Deterministic build; none chosen.
- Timing maths as small functions (`quarter`, `frame_sample`, `tick_at_frame`, `ticks_in`,
  `fade_out`, `steps_in`, `completions`); the audio is cut to exactly the reel's length and faded
  over its last second; the index states which ticks and pulse steps sound under the card.
- `tests/test_reel_audio_pairs.py`; `docs/media-options.md` ("Pairings"); `docs/plan.md` and
  `claude/plan.md`.
- The diary1 pairings were rendered outside the repository; rendered media is not committed.

## Author decisions

None stated in this session. Applied from #207 and #223: options before design; "3/4 poem and
1/4 metadata" is a ratio of duration; tempo is the author's.

## Plan / next steps

- Suggestion: the author opens the pairing index and names which reel, card placement, audio
  option and tempo go further.

## Status

- Gate results are in the pull request.
