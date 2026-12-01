# Facsimile: as-posted captions and drift

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #412.

## Produced

- `tools/facsimile_post.py posted --page P --date D --caption-file FILE`: keeps the as-posted
  caption's sha256, its day and its card field values (the `key  value` metadata lines, keyed
  `domain.key`) under `release/facsimile/posted.json` `packages.<page>.caption`. A sweep of `POSTED`
  markers keeps the same from each marked package's `caption.txt`. A recorded caption is never
  replaced; existing `dir`/`manifest` fingerprints are kept.
- `tools/facsimile_post.py drift [--db EXPORT] [--strict] [--json FILE]`: builds each posted
  page's card again in a temporary folder and lists the fields whose value differs from what was
  posted, or says that no as-posted caption is recorded. Report only: exit 0, or 1 with `--strict`
  when a field differs. It writes no package and not `posted.json`.
- `tools/posting_log.py`: the record check accepts a caption-only entry and reports a malformed
  caption; a caption-only entry is not read as a package folder.
- `tests/test_facsimile_drift.py`; `docs/facsimile.md` ("What went up, and drift since"),
  `docs/release-daily.md` (optional step after recording posts).
- On the real record, `drift` reports page 1 (`diary1`) as "no as-posted caption recorded"; no
  caption was reconstructed for it.

## Author decisions

None stated in this session.

## Plan / next steps

- Open for the author (#253, open item 6): whether the page 1 caption is edited to the revised text.
  Supplying the caption exactly as it went up (`posted --page diary1 --date 2026-11-30
  --caption-file FILE`) lets `drift` list its changed fields.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` run before merge (see the pull request).
