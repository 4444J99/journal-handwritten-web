# Posting record integrity (JHW #557)

Cloud worker session. Issue #557 asked that `release/facsimile/posted.json` be validated before and after every daily run.

## Produced

- Audit: the file already had field-level checks (`release_list.problems`, `posting_log.record_problems`). Gaps found: a corrupt file raised a bare JSON error in some readers and was read leniently in others; a duplicate key was silently collapsed by JSON; unknown top-level keys, days after today and a change written twice were accepted.
- `release_list.parse`: strict reader (plain message for bad JSON, duplicate keys, non-object). Used by `release_list.load`, `posting_log.load_posted`, `facsimile_post.posted_pages` and `record_posted`.
- `posting_log.file_problems`: whole-file validation, run by the `posting-log` check in `tools/check.py` and by `tools/release_day.py` before step 1 and on the sweep's result (refuses with exit 64; with `--write` restores the file).
- `facsimile_post.py posted --page --date` refuses a day after today.
- `docs/schemas/posted-v1.schema.json`; `tests/test_posted_record.py` (21 tests) and two cases in `tests/test_release_day.py`; `docs/release-daily.md` section.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if the author wants stricter "unreleased" (a page must also have a built package), that is a separate decision.

## Status

Implemented; `python3 tools/check.py` passes. No presentation text was touched.
