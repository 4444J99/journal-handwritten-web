# Studio: the author records each page's form and mode

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #410.

## Produced

- `studio/index.html`: Decisions → "Form and mode of each page" (section `sec-form`). One row per
  notebook page (thumbnail, page id, a form field and a mode field). Free text; the datalists offer
  only the examples the author gave in #253 (form: free verse, blank verse, iambic, stress; mode:
  aphorism, romantic, expressionist, modernist). Nothing is prefilled or proposed. Leaving a changed
  field saves decision `form-<page>` / `mode-<page>` as `{choice, by: "author", at}`; emptying it
  deletes the decision. Nothing is written on load.
- `tools/facsimile_post.py`: with `--db`, the export's `form-<page>` / `mode-<page>` decisions are read
  as `by: author` entries that take precedence over `release/facsimile/judgement.json` for that page
  and field (reader assignments in the file stay otherwise). The card records the Studio decision as
  the field's provenance. A malformed decision is refused. Without `--db` the output is unchanged.
- `tools/facsimile_post.py judgement --db EXPORT [--write]`: dry run by default; writes the author's
  export entries into `judgement.json` so the record can be committed. Only adds or replaces.
- `tools/author_waiting.py`: "the form of each page" / "form and mode" in a ledger now points the
  Waiting tab's control at the new section (card `sec-form`). `studio/data/waiting.json` was not
  rebuilt in this run (it needs the live ledgers); the next `refresh` picks it up.
- Tests: `tests/test_form_mode_browser.mjs` (headless Chromium: one empty row per page, save, clear
  deletes, stored values shown, no write on load, Waiting control opens the section, phone width);
  `tests/test_facsimile_post.py` `StudioJudgement` (export `form-diary2` by author gives `#poetry` and
  the form opening line; precedence over a reader entry; malformed and empty decisions; no export
  gives the same bytes; the `judgement` command); `tests/test_author_waiting.py` (the `sec-form` place).
- Docs: `docs/facsimile.md` "Judgement fields and confirmed links".

No value was entered for any real page; `release/facsimile/judgement.json` is unchanged.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:

1. The author enters the form (and, if he wishes, the mode) of each page in Decisions → "Form and
   mode of each page"; then, from an export, `python3 tools/facsimile_post.py judgement --db EXPORT
   --write` and commit `release/facsimile/judgement.json`.
2. Run `python3 tools/author_waiting.py refresh` so the Waiting item for #253 row 11 gets its direct
   control.

## Status

Pull request for #410. Gate: `python3 tools/check.py` and `python3 tools/ci_local.py`.
