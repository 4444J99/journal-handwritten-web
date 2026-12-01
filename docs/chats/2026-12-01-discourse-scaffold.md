# Discourse track scaffold

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run, issue #269.

## Produced

- `tools/discourse.py`: `validate` (methods registry and entry files), `build` / `build --write`
  (`site/discourse/index.html` and `site/discourse/methods.html`). Own layout; a permanent label band on
  every page; each entry block carries the label, the piece, the method (linked to the methods page), the
  voice, the model, the date and the prompt (behind a tap). `render_entry` refuses an entry without its
  label or a declared method.
- `source/discourse/methods.json` (no methods) and `source/discourse/README.md`. No entry and no
  commentary committed.
- `site/discourse/` pages (empty: "No entries.", "No methods declared.") and their manifest shards.
- `tools/check.py`: a `discourse` step (sources valid, pages current, no stray file, no reference to
  `discourse/` from the reader or edition pages).
- `tests/test_discourse.py` (25 tests, `py-tests` suite); fixtures only in temporary folders.
- `docs/discourse.md`; README section.

## Author decisions

None stated in this session. The constraints implemented are the ones recorded from #207: no generated
verdict under a real critic's name; machine output labelled with its method published; its own venue,
never on the poem's page.

## Plan / next steps

- Open for the author (`docs/decisions.md`, "Left open" 11): whether the discourse is published, under
  what label, and where. The label word is the `LABEL` constant (now `Machine-generated`).
- Suggestion: declare the first methods (#199, #203) in `methods.json` before any generation run.
- Suggestion: a generation run writes entries as `draft`; the author moves them to `public`.

## Status

- `python3 tools/check.py` OK. `tools/discourse.py build` up to date. `tests/test_discourse.py` 25 pass.
- `python3 tools/ci_local.py` in the cloud container: PASS on every suite (py-tests 1195 tests, 31 skipped;
  unmodified `main` 1170, 31 skipped, same skip reasons). No failure added.
