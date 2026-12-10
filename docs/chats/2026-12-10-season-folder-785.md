# Chat record: season-folder-785

Date: 2026-12-10 (America/New_York).

## Produced

- `tools/facsimile_batch.py season` writes a dated season folder outside the repository; `shift` moves every date together (#785, PR #790).
- Review fixes on #790: `--fixtures` refuses any built package wherever it sits; `shift` refuses a plan with an unreadable or missing post row; plan and sheet are replaced together or not at all; image names are URL-encoded in the sheet.
- Tests in `tests/test_facsimile_batch.py`; usage in `docs/facsimile.md`.

## Author decisions

None stated in this session.

## Plan / next steps

- Build the next season from ready packages with `season`.

## Status

In review on PR #790.
