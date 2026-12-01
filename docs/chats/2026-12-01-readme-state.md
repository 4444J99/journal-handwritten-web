# README: current state as of the facsimile launch

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #426.

## Produced

- `README.md`: the "Current engineering state — November 6, 2026" section is replaced by
  "Current state — facsimile launch, November 30, 2026": page 1 posted, the lighter facsimile
  gate, the daily operator page (`tools/release_day.py`), the hand-off batch
  (`tools/facsimile_batch.py`), the edition, the public build's broadside, cite, short links and
  share cards, the Studio's Verify tab, backup and Waiting tab, the asks roll-up and the notebook
  map. A count table names the command that prints each count (pages, pieces, versions, line ids,
  reviews, posted pages, facsimile-index pages, edition pages). The November 6 record is kept as
  links. Author decisions are referred to `docs/decisions.md` only.
- Smaller README corrections found by the new test: the rebuild table's step 4 writes the
  `manifest/` shards (not the retired `MANIFEST.sha256`); `source/chronology.json` and
  `source/witness_links.json` are described as not generated yet (neither exists in git); the
  load-time table names `site/data/j.json` and `site/img/a/`; the gate's suite list includes
  `release-gate`. The custody, safety and lane text at the top is unchanged in meaning.
- `tests/test_readme_paths.py` (in the `py-tests` suite): every repository path in backticks or
  link targets, and every Layout entry, exists (folder file counts in the Layout are checked);
  paths named on purpose but absent are listed with a reason and must stay out of git; every
  count in the state table equals what its command prints.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: when a count changes (a page posted, a piece verified), update the README table in
  the same pull request; the test names the row that drifted.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` run before merge (skipped suites listed
  in the pull request).
