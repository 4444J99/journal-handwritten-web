# Open pull request blocker report

`python3 tools/pr_blockers.py --repo OWNER/REPO` reads open pull requests through GitHub's REST
API and emits Markdown. For each pull request it reports draft and WIP state, GitHub's merge state,
failed and pending check names, the cross-vendor review gate, CodeRabbit's approval status as a separate line, and the age in whole UTC days of the
head commit. It does not merge, close, label, review, or otherwise change a pull request.

The review gate reads the state markers reviewers post as issue comments and CodeRabbit's REST
reviews on every branch (matching the merge gate in `tools/review_gate.py`, fetched with
`per_page=100&page=N`). A `codex/` branch needs either a clear `claude-review-state:v1` for its head
commit from the repository owner or `claude[bot]`, or a latest `APPROVED` CodeRabbit review of its
head; any other branch needs a completed, clear `codex-review-state:v1` for its head from
`chatgpt-codex-connector[bot]`. CodeRabbit's latest review of the head is also shown on its own line
(its approval satisfies the gate only for `codex/` branches; its adverse reviews hold on every branch).

Both gates call the same functions in `tools/review_gate.py` (#842), so they cannot disagree. The rules
are strict and fail closed: the gate clears only on positive, fully attributed evidence. The marker
rules read only comments from the gate's authorized accounts (the owner, `claude[bot]`, the Codex
connector); other accounts are ignored.

- **CodeRabbit reply wrappers.** When CodeRabbit answers inside a review thread, GitHub records an
  extra `COMMENTED` review with an empty body. Such a review of the head is left out only when it has
  at least one inline comment, every one is a CodeRabbit reply, and each reply's thread was read in
  full, was resolved by CodeRabbit and ends with CodeRabbit's own line `Review thread resolved.` (only
  its one-line footers may follow, and no quoting element may be open around it), and when the thread
  query names the same comments for the review as the REST listing.
  Anything missing or unreadable keeps the HOLD. The inline comments (REST) and threads (one GraphQL
  query) are read only when such a review exists. It never counts as an approval.
- **Marker grammar.** Every line of a comment from an allowed account that contains `-review-state:`
  is a state, in any context. It must be exactly `<!-- codex|claude-review-state:v1 {JSON} -->` (or the
  bare form without both delimiters), starting in column 0, with a 40-character lowercase hex `commit_sha`.
  Any other such line (quoted, indented, fenced, truncated, prose that mentions the token) is a
  *malformed* state. The marker line must also stand alone at the top level: outside every code fence,
  after the start of the comment, a blank line, a closed fence or Codex's header line (so it is no list,
  quote or paragraph continuation), and in the bare form followed by a blank line. There is no HTML
  parsing: a raw `<` anywhere before the marker, outside a backtick code span or fenced code block,
  holds it, whatever tag shape follows. An opening code fence indented 1–3 spaces anywhere before
  the marker holds it too, even when closed, because it may sit in a list item that ends early. The
  one exempt line is Codex's header,
  `<!-- codex-pull-request-review-summary -->`, exactly. If an escaped backtick or a backtick left
  unpaired on its line appears before the marker, every `<` before it counts. A false hold is fixed by
  editing the comment. A comment carries at most one marker
  token of any vendor; a second one, even another vendor's, makes it malformed. A duplicate JSON key is
  malformed too. A malformed state on the head holds the gate even when a newer clear state follows; the
  recovery is to edit or delete that comment (the gate re-reads live comments on every run).
- **Payload.** Every payload, the current head's included, is validated in full before the stale check
  (a null or missing Codex `status` or completed findings value, or a null or missing Claude findings
  value, is malformed): the nested review is an object with a
  40-character lowercase hex `commit_sha`, a Codex outer `commit_sha` (when present) equals it, a Codex
  `status` is a string, and a completed review's findings value is a boolean or `"true"`/`"false"`. Only
  a fully valid state for another SHA is stale and ignored; anything else is malformed.
- **Order** is the comment's `created_at`, then its integer `id` (CodeRabbit: `submitted_at`, `id`), never
  list position or edit time. A state comment or head review of CodeRabbit without a parseable timestamp
  and an integer id, or two with the same timestamp and id, holds the gate. A CodeRabbit review that is
  not `APPROVED` and has no usable 40-hex `commit_id` holds the gate; an approval without one is ignored.
- **Coverage.** The newest state per vendor decides for that vendor. Across sources, a vendor state or
  CodeRabbit review of the head that is the newest of its source, is not clear and is not older than some
  clear review holds the gate (a CodeRabbit review counts as clear only when it is `APPROVED`).
  CodeRabbit's approval also covers a commit only while no vendor other than the commit's own has a newest
  head state that is not clear, whichever came first.
- **Commit inventory.** The pull request's `commits` count must be an integer equal to the number of
  fetched commits, every SHA 40 lowercase hex and unique, the last one the head. Every author needs a
  string name and email (the associated account may be null, but an account object that is present
  must carry a string login); the branch default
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
issue comments on pull requests, on manual dispatch, and on a schedule for all open pull requests (written as every 15
minutes; GitHub has run it about every 3 to 9 hours). A push or a label change starts no run of its own, so the status
can be hours behind the head: whoever merges runs `python3 tools/review_gate.py --fetch N` by hand at the exact head. All runs
share one queue, a status is posted only when the verdict changed, and sets a commit status named `cross-vendor-review` on the head commit,
so the owner's rule that agents check each other is visible on every pull request. Every trigger runs the workflow file and the tool from the default branch and checks out
no pull request code, so a pull request cannot edit the gate that judges it, and fork pull requests get a status too. Its permissions are contents read, pull requests read
and statuses write; it never approves or merges.

| Status | When |
|---|---|
| `success` | the gate says MERGE: a complete, clear review of the current head (Codex; for a `codex/` branch a clear Claude state or a CodeRabbit approval) |
| `pending` | a review of the current head is awaited: none yet, still running, only for an older commit, or the pull request is a draft |
| `failure` | the review of the head has unresolved findings (or CodeRabbit requested changes), a marker is malformed or cannot be ordered, a review is newer than a clear one and not clear, the pull request is marked `do-not-merge`, `diagnostic` or `WIP`, or its head cannot be read |

`--status-json` prints `{"context", "description", "sha", "state", "verdict"}` and exits 0 unless the
input cannot be read; the decision itself is the one `review_gate.py` already makes.
