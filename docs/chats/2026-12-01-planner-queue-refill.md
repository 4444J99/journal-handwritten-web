# Planner run: eight new workforce issues

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #408.

## Produced

Eight issues labelled `workforce`, each with what to build, why (quoting the record), what done looks
like, the rules that apply and the gate (`python3 tools/check.py`, `python3 tools/ci_local.py`):

| Issue | Work | Source in the record |
|---|---|---|
| #409 | Hold pages with copied passages in the facsimile queue and batch until the author clears each (`quoted-<page>` Studio decision) | 2026-10-26 decision on copied passages; #253 batch held 22 such pages; `docs/decisions.md` Left open 23. The queue held only flagged pages. |
| #410 | Studio control for each page's form and mode, read by `tools/facsimile_post.py` from the export | #253 decision 11 and ledger row 11 ("the form of each page. The file is empty.") |
| #411 | Hand-off batch takes posting times from an author-stated `release/facsimile/cadence.json`, null until he states one | #253 decisions 8 and 13; ledger row 13 |
| #412 | Record each as-posted caption; `drift` reports card fields changed since | #253 open item 6 and decision 12 |
| #413 | Headless-browser live check of the public site | #253 finding: page 1 display on the live site not confirmed |
| #414 | Typeset post option samples, none chosen | #253 decision 6 and ledger row 6; #207 "a bunch of options. For everything" |
| #415 | One command for the operator's daily facsimile run | `CLAUDE.md` daily release; `docs/release-daily.md` |
| #416 | Erasure: mask dropped lines on the scan and canvas | #55 ledger ("Open: masking the erased lines on the scan image itself"); #184 follow-up |

Read for this run: `CLAUDE.md`, `README.md`, `docs/decisions.md`, `docs/plan.md`, `docs/waiting.md`,
`docs/release-daily.md`, `docs/facsimile.md`, issue #207 and #253, the ledger comments on every open
issue labelled `worked`, every open issue and the last 60 merged pull requests. `docs/asks.md` does
not exist. No poem text is in any issue.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions. The three most useful things only the author can do next:

1. Rule on the pages held from posting: the 32 flagged pages (`tools/flagged_review.py sheet`) and the
   22 pages with copied passages (`docs/decisions.md` Left open 6 and 23).
2. State the posting cadence and start for the sets of three (Left open 7), so the hand-off batch can
   carry times (#411).
3. Give the form of each page (Left open 5), which sets the fifth tag and the caption's opening line
   (#410 gives him a place to enter it).

## Status

Issue #408 closed by this record's pull request. No code changed; `python3 tools/check.py` run before
committing.
