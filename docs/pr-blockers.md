# Open pull request blocker report

`python3 tools/pr_blockers.py --repo OWNER/REPO` reads open pull requests through GitHub's REST
API and emits Markdown. For each pull request it reports draft and WIP state, GitHub's merge state,
failed and pending check names, the cross-vendor review gate, CodeRabbit's approval status as a
separate line, and the age in whole UTC days of the
head commit. It does not merge, close, label, review, or otherwise change a pull request.

The review gate reads the state markers reviewers post as issue comments (same rules as the merge
gate, fetched across every REST page). A `codex/` branch needs a clear `claude-review-state:v1`
for its head commit from the repository owner or `claude[bot]`; any other branch needs a completed,
clear `codex-review-state:v1` for its head from `chatgpt-codex-connector[bot]`. The newest state per
vendor wins by comment creation time (with the comment id breaking ties), and quoted lines and other
accounts never count. CodeRabbit is reported from its latest review of the current head; it remains
separate from the marker-based gate so the report cannot call the overall review situation satisfied
while silently omitting it.

The daily and manually dispatchable `pr-blockers.yml` workflow writes the report as one bot comment
on the existing open issue whose title is exactly **Open pull request blockers**. It edits that
comment on later runs and removes duplicate marked bot comments. One-time setup: create and pin that issue. If it is
missing the workflow logs a warning and exits without creating one. The workflow has read-only repository, pull
request and check permissions; only issue comments are writable.

The tool paginates the open-pull list, check runs, review comments, and pull-request reviews. The
workflow also paginates both the pinned-issue lookup and its report-comment lookup, so repositories
with more than 100 open issues or results do not silently omit later entries.

For an offline reproduction, save REST responses as a JSON object keyed by the paths requested by
the tool and pass `--fixture FILE --now ISO_TIME`. This is the same fixture interface used by the
tests, so output does not depend on the network or wall clock.
