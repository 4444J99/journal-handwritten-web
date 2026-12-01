# Audio from a translation

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #201 (2026-11-28 self-translation,
multi-script music and collaborator network).

## Produced

- `tools/translation_audio.py` (translation-audio/1): `measure` turns one translation contributor
  file into a `poem-audio-measurements/1` file, so every option of `tools/poem_audio.py` renders
  from the translation. Syllables, words, characters and stanzas are counted on the translation's
  own text by writing system (alphabet, abjad, abugida, kana and other syllabaries, Han), over
  grapheme clusters. Line boxes and ink stay the source page's, aligned through each line's
  `source` coordinates, and are mirrored for `rtl`. Numbers only; refuses a file that would carry
  a translated line.
- `tools/poem_audio.py`: `measure_with_ids` gives the line ids beside the measurements (the
  measurements file is unchanged byte for byte).
- `tests/test_translation_audio.py`; `docs/translations.md` ("Audio from a translation"),
  `docs/audio/poem-audio.md`, `docs/plan.md`, `claude/plan.md`.

## Author decisions

None stated in this session. Applied from #201: he translates his own poems into other scripts
himself, literal and creative; he expects the music to sound completely different for each script.

## Plan / next steps

- Waiting on the author: the first translation itself (poem, language and script, literal or
  creative), written by him in `source/translations/` (`tools/translations.py template`), and who
  he invites first. No translated text exists in the repository, and no tool writes one.
- Suggestion: once a translation exists, render its options beside the source page's and compare.

## Status

- Gate results are in the pull request.
