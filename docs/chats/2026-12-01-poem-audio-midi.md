# Audio and MIDI from a page's own measurements

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #219.

## Produced

- `tools/poem_audio.py`: `measure` writes a page's measurements, numbers only (syllables per
  line by stanza, words, characters, ink, line boxes, a 64-column ink profile per line, scan
  checksum); `render` and `options` read only that file and the standard library and write a
  JSON score naming every mapping and listing every event, a type 1 MIDI file per tempo
  (20, 30, 40, 60, 100 BPM) and a WAV preview.
- `audio_build/measurements/diary1.json`; `audio_build/options/diary1/`: OPTIONS 1 to 4, each
  labelled and marked "option; not chosen", with `index.json` listing every file's SHA-256.
- `tests/test_poem_audio.py`; `docs/audio/poem-audio.md` (every mapping); pointers in
  `docs/audio/README.md` and `audio_build/INTERFACE.md`; plan line in `docs/plan.md` and
  `claude/plan.md`.

## Author decisions

None stated in this session. Applied from #207 ("Audio"): timeline long enough that every loop
completes more than once; syllable pulse as a timing agent ducking and panning the other
sounds, not a kick; tempo is the author's and a parameter; MIDI with every parameter defined;
other derivation methods as further options; options before anything is fixed.

## Plan / next steps

- Open for the author: tempo, which option or layers go further, pulse mode (duck-pan, lfo, pan).
- Suggestion: once the ink-cover definition is fixed (#207 open point), re-run `measure`.
- Suggestion: vowel and consonant layers from CMU phones could be added as further options.

## Status

- `tools/check.py` and `tools/ci_local.py` results are in the pull request.
