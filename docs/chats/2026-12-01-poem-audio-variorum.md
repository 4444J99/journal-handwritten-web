# Variorum counts in the audio scores

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #204 (chat record
2026-11-28, variorum generative audio research). Technical work only. No line was confirmed or
corrected, no option was chosen and nothing was posted.

## Produced

- `tools/poem_audio.py`:
  - `measure` now also writes a `variorum` block (counts only): for each line, the struck,
    inserted, illegible and uncertain passages and the characters inside struck and inserted
    passages; for each piece on the page, its versions and the pages they are on.
  - Two new layers: `revisions`, phase-locked to the syllable pulse and silent on a line with no
    marks, and `witnesses`.
  - OPTION 5 (line, revisions, witnesses; pulse duck-pan), labelled "option; not chosen".
  - Measurements written before this change still build OPTIONS 1 to 4.
- `audio_build/measurements/diary1.json` was re-measured (only the variorum block was added) and
  `audio_build/measurements/diary62a.json` is new (the other witness of `p001`).
- `audio_build/options/diary1/` was regenerated:
  - only `score.json` and `index.json` changed for OPTIONS 1 to 4 (the measurements hash);
    their MIDI and WAV are byte-identical;
  - `option-5/` is new.
- `audio_build/options/diary62a/option-5/`: the page where the revisions layer sounds.
- Tests: `tests/test_poem_audio_variorum.py`. In `tests/test_poem_audio.py`, the
  every-layer-has-events check now allows a silent revisions layer on a page without marks.
- Docs: `docs/audio/poem-audio.md`, sections "Variorum counts", "Layers" and "OPTIONS".

## Author decisions

None stated in this session. From #204, his words: use the information derived from the
metadata and logistics of the collection's variorum pieces "to create generative scores of
audio for the work"; a deep-research dive on past and current systems and aligned tools (done in
the chat); post the chat as an issue (done). Applied from #207 ("Audio"): every option stays an
unchosen option, and tempo is his.

## Plan / next steps

- **author**, open: listen to OPTION 5 (diary1 and diary62a) next to OPTIONS 1 to 4. Which
  option or layers go further, and the tempo, are his.
- Suggestion (assistant plan comment on #204, not started): IIIF and TEI timeline manifests,
  separate listening modes in the reader, and an interactive browser tier. Licence calls on
  Strudel and RNBO, and any work in the private voice repositories, are his.

## Status

- diary1 OPTION 5: 48,960 ticks (306 s at 20 BPM, 61 s at 100 BPM); revisions silent there.
- diary62a OPTION 5: three revision events (2 struck, 1 inserted).
