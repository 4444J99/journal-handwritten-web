# Studio backup: download and restore (JHW #317)

Cloud worker session for issue #317: the private Studio's save and restore, verified end to end.

## Produced

- `studio-cf/backup.py`:
  - `export` writes one dated file, `versforms-studio-backup-YYYY-MM-DD.json`, holding every
    Studio collection (line verifications and corrections, sort decisions, versions, notes,
    contributions, artifacts, publish records, parts, composites) from a D1 download
    (`--from-json`), a local D1 simulation (`--local`) or a per-document export (`--dir`).
    The file records the studio's identity (the `DB` database in `studio-cf/wrangler.toml`),
    per-collection counts and a SHA-256 checksum; same documents and date, same bytes.
  - `restore` refuses a file from a different identity or a damaged file (cut short, not JSON,
    edited after export, counts that disagree, a document the Studio would refuse) with a message
    naming which, and writes nothing; otherwise it restores exactly to a per-document export
    (`--out`), to import SQL (`--sql-out`, `--remote` prints the command only) or to a local D1
    simulation (`--local`). `--check` verifies only.
- `studio-cf/tests/test_backup.py`: round trip of a realistic dataset (every export in `exports/`
  plus synthetic notes, contributions, artifacts, batches, rconfig, publish, parts and composites),
  byte-identical restore and re-export, determinism across row order, refusal of another identity,
  of an identity edited to pass, of truncated, edited, shortened and bit-flipped files and of an
  invalid document; local D1 round trip when `wrangler` is installed.
- `docs/release-daily.md`: "Backing up and restoring the Studio" with the two commands;
  `studio-cf/README.md`: table and test list entries.

## Author decisions

None stated in this session. The issue text (#317) set the requirement.

## Plan / next steps

- Suggestion: run one real export against the live database and keep the file outside the
  repository; `restore --check` on it confirms the download is intact.
- Suggestion: photos in R2 are not in the backup; a separate asset backup would be needed to
  cover them.

## Status

`python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request. No
review, decision or note was written or changed; no line was confirmed or corrected.
