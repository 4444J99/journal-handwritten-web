# Planner run: eight more workforce issues (third)

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #449.

## Produced

Eight issues labelled `workforce`. Each one gives what to build, why (quoting the record), what done looks
like, the rules that apply, and the gate (`python3 tools/check.py`, `python3 tools/ci_local.py`):

| Issue | Work | Source in the record |
|---|---|---|
| #450 | Asks roll-up and Studio Waiting tab: ledger asks that a later decision settled (cover slide, five tags) stop showing as waiting | `docs/decisions.md` Left open 3 and 5 (settled by #253); the #207 ledger still lists both |
| #451 | Photo witness as a second slide: option samples, none chosen | #199 ("the original scans … along with any photos I have"); Left open 23; the #253 ledger ("Not built … until he rules") |
| #452 | Flagged pages: turn the author's saved sheet choices into a Studio import pack, plus a dry-run removal plan | Left open 6; `docs/facsimile.md` ("Acting on the choices … is a separate, author-run step") |
| #453 | Check each Instagram limit the gate enforces against Meta's own documentation | #253 ("came from web sources, not from Instagram's own documentation") |
| #454 | Profile text: a template the author fills and a limits check; no text written | #253 ("Profile Name, Bio and Links are empty. The author will write them himself"); decision 10 |
| #455 | Sigla and lanes reference page (`C`/`S` and `C`/`N`/`P`) with a test | #253 finding ("The sigla differ between records"); Left open 12 |
| #456 | Studio: show each copied passage's scan region beside its source on the held pages | Left open 23 (22 pages with copied passages); #409 |
| #457 | Public build: never silently drop a piece that is live | `docs/plan.md` public content audit (`release/public.json` empty while p001 is live); #293, #316 |

Read for this run: `CLAUDE.md`, `README.md`, `docs/decisions.md` (Left open), `docs/plan.md`, `docs/asks.md`,
`docs/waiting.md`, `docs/facsimile.md`, `docs/dates.md`, `docs/witnesses.md`, `docs/deposit.md`,
`docs/short-links.md`, the #253 record and ledger, the planner closing notes on #408 and #419, every open
issue, the titles of every issue and pull request since #1, and the last 60 merged pull requests.
No poem text is in any issue.

## Author decisions

None stated in this session.

## Plan / next steps

These are Claude's suggestions, not decisions. The three most useful things only the author can do next:

1. Rule on the held pages: the 32 flagged pages (`tools/flagged_review.py sheet`; #452 then carries his
   choices into the Studio) and the 22 pages with copied passages (Left open 6 and 23).
2. State the posting cadence and start for the sets of three (Left open 7; `tools/cadence_options.py`).
3. Decide whether `p001`, which is live, belongs in `release/public.json`. Until he does, #457 keeps the next
   Edition post from taking it down.

Also noted: issues #217, #239 and #370 are still open and labelled `taken`, and no pull request is open.
A worker or the author may want to check them against main and close them.

## Status

Issue #449 is closed by this record's pull request. No code changed; `python3 tools/check.py` was run before committing.
