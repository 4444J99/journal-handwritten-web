# Open pull request blocker report

`python3 tools/pr_blockers.py --repo OWNER/REPO` reads open pull requests through GitHub's REST
API and emits Markdown. For each pull request it reports draft and WIP state, GitHub's merge state,
failed and pending check names, the cross-vendor review gate, CodeRabbit's approval status as a separate line, and the age in whole UTC days of the
head commit. It does not merge, close, label, review, or otherwise change a pull request.

The review gate reads the state markers reviewers post as issue comments and, for `codex/`
branches, CodeRabbit's REST reviews (matching the merge gate in `tools/review_gate.py`, fetched with
`per_page=100&page=N`). A `codex/` branch needs either a clear `claude-review-state:v1` for its head
commit from the repository owner or `claude[bot]`, or a latest `APPROVED` CodeRabbit review of its
head; any other branch needs a completed, clear `codex-review-state:v1` for its head from
`chatgpt-codex-connector[bot]`. The newest state per vendor wins by comment creation time (id breaks
ties), quoted lines and other accounts never count, and CodeRabbit's latest review of the head is
also shown on its own line (and satisfies the gate only for `codex/` branches).

The daily and manually dispatchable `pr-blockers.yml` workflow writes the report as one bot comment
on the existing open issue whose title is exactly **Open pull request blockers**. It edits that
comment on later runs and removes duplicate marked bot comments. One-time setup: create and pin that issue. If it is
missing the workflow logs a warning and exits without creating one. The workflow has read-only repository, pull
request and check permissions; only issue comments are writable.

For an offline reproduction, save REST responses as a JSON object keyed by the paths requested by
the tool and pass `--fixture FILE --now ISO_TIME`. This is the same fixture interface used by the
tests, so output does not depend on the network or wall clock.

## The `cross-vendor-review` commit status

`.github/workflows/review-gate.yml` runs `python3 tools/review_gate.py --fetch N --status-json` on
`pull_request_target` events (opened, synchronize, reopened, ready for review, converted to draft,
labeled, unlabeled, edited), on issue comments on pull requests, and every 15 minutes for all open pull
requests (so a CodeRabbit approval is picked up; all runs share one queue and a status is posted only when the verdict changed), and sets a commit status named `cross-vendor-review` on the head commit,
so the owner's rule that agents check each other is visible on every pull request. Every trigger runs the workflow file and the tool from the default branch and checks out
no pull request code, so a pull request cannot edit the gate that judges it, and fork pull requests get a status too. Its permissions are contents read, pull requests read
and statuses write; it never approves or merges.

| Status | When |
|---|---|
| `success` | the gate says MERGE: a complete, clear review of the current head (Codex; for a `codex/` branch a clear Claude state or a CodeRabbit approval) |
| `pending` | a review of the current head is awaited: none yet, still running, only for an older commit, or the pull request is a draft |
| `failure` | the review of the head has unresolved findings (or CodeRabbit requested changes on a `codex/` branch), the pull request is marked `do-not-merge`, `diagnostic` or `WIP`, or its head cannot be read |

`--status-json` prints `{"context", "description", "sha", "state", "verdict"}` and exits 0 unless the
input cannot be read; the decision itself is the one `review_gate.py` already makes.
