# Flaky-test ledger

The scheduled `flake-ledger` workflow examines the last 100 completed `suites` workflow runs
from pull requests and `main`. A failure is recorded only when a later run of the same job on
the same commit passes. Cancelled runs and failures with no later passing rerun are not evidence
of a flake.

`tools/flake_ledger.py` reads workflow runs, their jobs, and any retained failed-job logs through
`gh api`. It recognizes the failed-test list printed by `tools/ci_local.py`, counts both the job
and any extracted test names, and creates or edits one open issue titled **Flaky tests ledger**.
The issue is left untouched when there is nothing to report. The tool does not dispatch or rerun
workflows.

Run it manually with an Actions-readable token that can write issues:

```sh
GH_TOKEN=... python3 tools/flake_ledger.py --repo OWNER/REPO --limit 100
```

The workflow has one job, a read-only token for repository contents and Actions, and only the
additional `issues: write` permission needed to maintain the ledger.

## What counts as evidence

A failed job counts when a later execution of the same job on the same commit passed. Executions are
separate runs or attempts of one run ("Re-run failed jobs"), so jobs are requested with `filter=all`.
Test names are read from raw `FAIL:`/`ERROR:` lines, `not ok N - name` lines and `failed: name` lines
(timestamp prefixes removed); the same test aggregates under one name in every form. Run listing stops
at `--limit`, and the workflow's `concurrency` group keeps two runs from creating two ledger issues.
