# Posting record integrity (JHW #557)

Cloud worker session. Issue #557 asked that `release/facsimile/posted.json` be validated before and after every daily run.

## Produced

- Audit: the file already had field-level checks (`release_list.problems`, `posting_log.record_problems`). Gaps found: a corrupt file raised a bare JSON error in some readers and was read leniently in others; a duplicate key was silently collapsed by JSON; unknown top-level keys, days after today and a change written twice were accepted.
- `release_list.parse`: strict reader (plain message for bad JSON, duplicate keys, non-object). Used by `release_list.load`, `posting_log.load_posted`, `facsimile_post.posted_pages` and `record_posted`.
- `posting_log.file_problems`: whole-file validation, run by the `posting-log` check in `tools/check.py` and by `tools/release_day.py` before step 1 and on the sweep's result (refuses with exit 64; with `--write` restores the file).
- `facsimile_post.py posted` (marker sweep) refuses a `POSTED` marker dated after today; every other reader of the file (`corrections`, `notebook_map`, `public_guard`) reads it strictly.
- `docs/schemas/posted-v1.schema.json`; `tests/test_posted_record.py` (25 tests) and two cases in `tests/test_release_day.py`; `docs/release-daily.md` section.

- Review round 1: strict reader also refuses NaN/Infinity, bad UTF-8 and unknown top-level keys; future-day check judges effective days (after `redate`) and caption days; restore after a failed sweep is an atomic replace; the schema requires `posted` and pairs `dir` with `manifest`.
- Not changed, with reason: concurrent `posted` commands during a `--write` run (the operator runs one daily run at a time; recorded here, not locked); future days in `release_list.append` and `posted --page` (existing tests and workflows use dates ahead of the clock; the daily run and `check.py` still refuse them).

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if the author wants stricter "unreleased" (a page must also have a built package), that is a separate decision.

## Status

Implemented; `python3 tools/check.py` passes. No presentation text was touched.
