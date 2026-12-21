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
`chatgpt-codex-connector[bot]`. CodeRabbit's latest review of the head is also shown on its own line
(and satisfies the gate only for `codex/` branches).

Both gates call the same functions in `tools/review_gate.py` (#842), so they cannot disagree. The rules
are strict and fail closed:

- **Marker grammar.** Every line of a comment from an allowed account that contains `-review-state:`
  is a state, in any context. It must be exactly `<!-- codex|claude-review-state:v1 {JSON} -->` (or the
  bare form without both delimiters), starting in column 0, with a 40-character lowercase hex `commit_sha`.
  Any other such line (quoted, indented, fenced, truncated, prose that mentions the token) is a
  *malformed* state: it never clears and never disappears, it holds the gate until a newer clear state of
  that vendor. More than one state of a vendor in a comment, a duplicate JSON key, or a marker shown as a
  code sample is malformed too. A well-formed state for another SHA is stale and ignored. Marker-shaped
  text from accounts that may not post states is ignored.
- **Order** is the comment's `created_at`, then its integer `id` (CodeRabbit: `submitted_at`, `id`), never
  list position or edit time. A state comment or head review of CodeRabbit without a parseable timestamp
  and an integer id, or two with the same timestamp and id, holds the gate.
- **Coverage.** The newest state per vendor decides for that vendor. Across sources, a vendor state or
  CodeRabbit review of the head that is the newest of its source, is not clear and is not older than some
  clear review holds the gate (a CodeRabbit review counts as clear only when it is `APPROVED`).
  CodeRabbit's approval also covers a commit only while no vendor other than the commit's own has a newest
  head state that is not clear, whichever came first.
- **Commit inventory.** The pull request's `commits` count must be an integer equal to the number of
  fetched commits, SHAs unique, the last one the head. Every author needs a string name and email (the
  associated account may be null, but a login that is present must be a string); the branch default
  vendor applies only to a present identity with no vendor signal. An empty or unnamed head branch, or a
  head that is not a full SHA, holds.
- **Labels and titles.** `do-not-merge`, `diagnostic` and `wip` are matched ignoring case, spaces,
  hyphens and underscores (`do not merge` is `do-not-merge`).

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
| `failure` | the review of the head has unresolved findings (or CodeRabbit requested changes on a `codex/` branch), a marker is malformed or cannot be ordered, a review is newer than a clear one and not clear, the pull request is marked `do-not-merge`, `diagnostic` or `WIP`, or its head cannot be read |

`--status-json` prints `{"context", "description", "sha", "state", "verdict"}` and exits 0 unless the
input cannot be read; the decision itself is the one `review_gate.py` already makes.
