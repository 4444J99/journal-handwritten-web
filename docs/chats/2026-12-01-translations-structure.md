# Translations structure

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #227.

## Produced

- `source/translations/`: the contributor file format (`versforms-translation` v1): one JSON file
  per version, language (BCP 47), type (`literal` / `creative`), translator (name, `author` or
  `collaborator`), date and three-state status (`draft` / `preview` / `public`). Each translated
  line names the version's variorum line coordinates (`L01`…), and the file binds to the version's
  source fingerprint. `source/translations/README.md` is the procedure a collaborator follows,
  ending in a pull request. The folder holds no translation.
- `tools/translations.py`: `show` (a version's coordinates and fingerprint), `template` (a draft
  file with one empty line per source line), `validate`, `build` (`site/data/translations.json`,
  preview and public only). `tools/check.py` runs the validation and fails on a sidecar out of
  step with the contributor files.
- Reader: `site/translations-layer.mjs` plus a Translation control in the Versions menu, present
  only when a current translation of the focused version exists; it opens source and translation
  side by side, line by line.
- `tools/build_public.py` ships only `public` translations of released versions whose fingerprint
  matches the build.
- Tests: `tests/test_translations.py`, `tests/test_translations_layer.mjs`; placeholder fixtures
  (language `zxx`, text `[placeholder L01]`) in `tests/fixtures/translations/` only.
- Docs: `docs/translations.md`.

## Author decisions

None stated in this session. The work follows #201 (literal and creative self-translations,
published, with room for collaborators; "this is something I want to do myself").

## Plan / next steps

- Open for the author: which poem, language and type come first; who else translates.
- Suggestion: word-level anchors (micro-addresses) and Studio editing of translations, if wanted.

## Status

- See the pull request for #227 for the gate results.
