# Open pull request blocker report

`python3 tools/pr_blockers.py --repo OWNER/REPO` reads open pull requests through GitHub's REST
API and emits Markdown. For each pull request it reports draft and WIP state, GitHub's merge state,
failed and pending check names, the cross-vendor review gate, and the age in whole UTC days of the
head commit. It does not merge, close, label, review, or otherwise change a pull request.

The review gate accepts an approval only when it names the current head commit and comes from a
login other than the pull request author. A `codex/` branch requires a reviewer login containing
`claude`; a `claude/` branch requires one containing `codex`. The latest current-head review from
each reviewer controls, and any current request for changes blocks the gate. Other branches use the
same-head, non-author rule without a vendor-name restriction.

The daily and manually dispatchable `pr-blockers.yml` workflow writes the report as one bot comment
on the existing open issue whose title is exactly **Open pull request blockers**. It edits that
comment on later runs and removes duplicate marked bot comments. It deliberately fails rather than
create an issue when the pinned issue is missing. The workflow has read-only repository, pull
request and check permissions; only issue comments are writable.

For an offline reproduction, save REST responses as a JSON object keyed by the paths requested by
the tool and pass `--fixture FILE --now ISO_TIME`. This is the same fixture interface used by the
tests, so output does not depend on the network or wall clock.
