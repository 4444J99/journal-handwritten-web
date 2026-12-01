# Caption opening line: option samples, none chosen

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #427.

## Produced

- `tools/caption_options.py`: renders the full `caption.txt` of page 1 (posted, for comparison) and
  the next set's pages (queue order, `--count`, default 3) under six opening-line templates
  (`current`, `none`, `id`, `place`, `written`, `class-written`), with each caption's character count
  against the 2,200-character limit; writes `index.html` and `options.json` with `"chosen": null`.
  Templates hold field placeholders and punctuation only. Nothing writes `set-C.json`.
- `tools/facsimile_post.py` refactor, output unchanged: `opening_fields()` (the card values a
  template may use), `opening_line(..., template=None)` and `caption_text(..., opening=None)`, and
  `before_gate()` (the queue's pre-build rule, now shared by the queue and the option tool). Package
  text files for the first six pages were hashed before and after: identical.
- `tests/test_caption_options.py`; `docs/facsimile.md` "Opening-line options";
  `release/caption-options/` git-ignored.
- First run (2026-12-02 date): pages vf-0001 (posted), vf-0003, vf-0004, vf-0005 (vf-0002 held:
  copied passage). Captions 1,487 to 1,549 characters; all within the limit.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestion (Claude), not a decision: the author looks at the sheet and, if he wants a different
opening, restates `caption.opening` / `caption.opening_with_form` in `release/facsimile/set-C.json`
(any template, including his own wording).

## Status

Issue #427 closed by this record's pull request. Nothing posted, chosen or changed in the set file.
