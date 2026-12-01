# Planner run: eight more workforce issues

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #419.

## Produced

Eight issues labelled `workforce`. Each gives what to build, why (quoting the record), what done looks
like, the rules that apply, and the gate (`python3 tools/check.py`, `python3 tools/ci_local.py`):

| Issue | Work | Source in the record |
|---|---|---|
| #420 | Cadence option sheet: the next sets of three under several posting rates, none chosen | `docs/decisions.md` Left open 7; #253 (09:00 / 12:00 / 15:00 proposed, "one every three hours" floated); #207 "a bunch of options" |
| #421 | Readers' judgements of form and mode: append-only, no names, applied only past the author's threshold (null) | #253 decision 11; #207 "3 witnesses ... 5 another"; Left open 10 |
| #422 | Studio Waiting list carries every "Left open" item of `docs/decisions.md` | #396; `docs/decisions.md` "Left open" |
| #423 | Playground shows the facsimile lane, its log, packages, options and the Waiting list | Decision of 2026-11-07 (the playground holds everything); `playground/build.py` release section is the 2026-11-05 packet only |
| #424 | Scan custody: inventory and backup-copy verifier | #71 suggestion "Back up the scans three ways" (`docs/asks.md`: Open) |
| #425 | CHANGELOG regenerated from merged pull requests since 2026-11-05, with a check | `CHANGELOG.md` stops at v2026.11.05 |
| #426 | README state section brought to the facsimile launch; a test for its paths and counts | README "Current engineering state — November 6, 2026" |
| #427 | Caption opening line: option samples from card values only, none chosen | #253 ledger: the opening line is a placeholder template in `set-C.json` |

Read for this run: `CLAUDE.md`, `README.md`, `docs/decisions.md`, `docs/plan.md`, `docs/asks.md`,
`docs/release-daily.md`, `docs/facsimile.md`, `playground/README.md`, the #253 ledger, every open issue, recently
closed issue titles and the last 60 merged pull requests. No poem text is in any issue.

## Author decisions

None stated in this session.

## Plan / next steps

These are Claude's suggestions, not decisions. The three most useful things only the author can do next:

1. Rule on the pages held from posting: the 32 flagged pages (`tools/flagged_review.py sheet`) and the
   22 pages with copied passages (`docs/decisions.md` Left open 6 and 23).
2. State the posting cadence and start for the sets of three (Left open 7). #420 lays out options for this,
   and #411 carries his choice into the hand-off batch.
3. Give the form of each page (Left open 5), and the caption's opening line if he wants other wording (#427 shows options).

## Status

Issue #419 is closed by this record's pull request. No code changed; `python3 tools/check.py` was run before committing.
