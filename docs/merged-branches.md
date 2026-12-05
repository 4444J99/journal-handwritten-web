# Merged remote branches

`tools/branches.py` produces a read-only cleanup report for remote branches. It never deletes a
branch. The report includes branches with a merged pull request and branches whose locally known
tip is already an ancestor of `main`, together with the pull-request number when one is available,
age in whole days, reason, and an operator deletion command.

## Before the report

Refresh the remote-tracking refs so the ancestry result describes the remote as it is now:

```sh
git fetch --prune origin
```

The default report uses GitHub's REST API through authenticated `gh api` calls and supplements it
with local ancestry information only when the local and API tip SHAs match. A pull request counts
only when its head is the named branch in this repository and it merged into the selected main
branch in this repository:

```sh
python3 tools/branches.py
```

For an offline report based only on the fetched remote-tracking refs:

```sh
python3 tools/branches.py --local
```

The local report has no pull-request numbers because it does not query GitHub. Use another remote
or main branch with `--remote NAME --main NAME`.

## Machine-readable report

```sh
python3 tools/branches.py --json > /tmp/merged-branches.json
```

The JSON array contains `branch`, `pr` (number or null), `age_days`, `reason`, and
`delete_command`. Age starts at the merge time for a merged pull request and at the tip commit time
for an ancestry-only result.

## Delete only after review

Read the report and confirm every branch with collaborators. The final section prints one command
per candidate, for example `git push origin --delete refs/heads/BRANCH`. Fully qualifying the ref
keeps a same-named tag from making the command ambiguous. The tool does not execute those
commands. Copy only commands the operator has approved, run them separately, and then fetch again
to confirm the result.
