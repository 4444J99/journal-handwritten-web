# Scan custody: inventory and backup verifier

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #424.

## Produced

- `tools/scan_backup.py` (standard library only): `inventory` writes `source/scan-inventory.json`
  (129 originals: 123 page scans and 6 spreads, 24,502,056 bytes; 748 derived files, each with the
  page scan it comes from, line atlases none), with sizes, SHA-256 and `canonical.json` asset ids;
  `--check` exits 1 when stale. `verify DIR [--label NAME] [--json]` matches a copy by hash and
  reports present, renamed, changed, missing, derived and extra files, exiting 1 on a missing or
  changed original. `record --label NAME --date D` appends a label and date to
  `source/scan-backups.json` (paths refused); `status` lists labelled copies verified clean.
- `source/scan-inventory.json`, `source/scan-backups.json` (no records).
- `tests/test_scan_backup.py` (15 tests): clean copy, missing original, changed byte, renamed
  identical file, flat copy, same name in another tier, extras, record/status, path labels refused,
  bad dates, and the committed inventory is current (the gate's `--check`).
- `docs/scan-backup.md` (operator page), linked from `docs/release-daily.md`; README tool line.

## Author decisions

None stated in this session. The three-way backup (#71) remains a suggestion, Open in `docs/asks.md`.

## Plan / next steps

- Suggestion: once the author makes copies, run `verify` against each and `record` the clean ones.
- Where copies live and how many is the author's call; the tool does not decide it.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` run before merge.
