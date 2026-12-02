# Daily facsimile run, 2026-12-02

Date: 2026-12-02 (America/New_York). Scheduled vers.forms lane run (operator page
`docs/release-daily.md`).

## Produced

The packages are local state outside the repository. In the repository: this record, and one
gate fix found while running `tools/ci_local.py`:

- `.gitignore` re-includes `/manifest/`. A global git ignore holding `MANIFEST` matches the
  `manifest/` directory on a case-insensitive disk, so `git add -A` would silently leave a new checksum
  shard out of a commit (an existing shard was unaffected, being tracked).
- `tests/test_manifest_shards.py` runs its scratch repositories with `core.excludesFile` set to
  the null device, so the two merge tests no longer depend on the machine's global ignores (they
  failed here for the same reason).

- A current Studio export from the production database (`studio-cf/export_db.py --from-json`,
  read-only query): reviews 49, decisions 4, release 10, publish 12, versions 1; the same documents
  as the 2026-11-30 restored export.
- `tools/release_day.py --today 2026-12-02 --per-day 2 --write`: posted sweep found no new
  `POSTED` marker (`posted.json` still names only `diary1`, 2026-11-30); the queue rebuilt 16
  packages in the current look (one 1080 x 1350 slide on mid grey, caption-only card), every
  `gate.txt` four `PASS`, every `limits.txt` seven `PASS`. Today: `vf-0003` (`diary2a`) and
  `vf-0004` (`diary3`). Held: `vf-0002` (`diary2`, copied passage until the author clears it) and
  `vf-0007` (`diary4a`, flagged page). Edition and notebook map up to date; posting log OK.
- Before the run, the posting log check failed on a package for `diary1` dated 2026-12-01, built
  before `posted.json` recorded the 2026-11-30 post. `queue` never moves a folder for a page in
  `posted.json`, so that folder was moved by hand to `_superseded/2026-12-02/2026-12-01/`
  (nothing deleted); the check then passed.
- `tools/public_audit.py` over all 16 packages: 0 findings.
- `tools/edition_queue_report.py` for the 14 pieces behind the queue: every one fails gate (b)
  (lines not yet confirmed by the author); p011 to p017 are also unsorted (gate (a)); p011 and
  p016 also need `--accept-shared-scan` for non-poem lines on the page. No tooling fault found.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions:
- `queue` could retire an unposted, un-marked package of a page that `posted.json` records as
  posted on an earlier date, the case moved by hand above, so the posting log never fails on it.
- Pace stays two a day (`--per-day 2`, the tool default) while the cadence for sets of three is
  undecided (`release/facsimile/cadence.json` all null).

## Status

Nothing posted, no line confirmed, no piece sorted. `python3 tools/check.py` and
`python3 tools/ci_local.py` were run; results are in the pull request.
