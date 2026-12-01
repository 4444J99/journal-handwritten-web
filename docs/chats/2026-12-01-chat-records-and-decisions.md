# Chat records for #198 to #207 and the author-decisions digest

Date: 2026-12-01 (America/New_York). Scheduled cloud-worker run for issue #218. Started from
branch `wip/chat-records-decisions` (one partial commit saved by a stopped local agent).

## Produced

- Records in `docs/chats/` for every open `chat` issue that had none: #198, #199, #200, #201,
  #202, #203, #204, #206, #207. Each was written from the issue body and all its comments, with
  the author's stated decisions kept apart from the assistant's suggestions, as #207 does. No
  poem text is quoted.
- `docs/decisions.md`: one dated list of every decision the author has stated across the records
  and issues, grouped by topic (Release and posting; Card and metadata; Look; Reel; Audio;
  Archive model; Copyright; Site; Studio), each line citing its issue (or its record where no
  issue exists), the latest statement winning and marked "(replaces ...)", followed by "Left
  open": what he has stated as undecided.
- `docs/plan.md` and its Project copy `claude/plan.md`: a dated section on the records and the
  digest, with the next steps they imply (suggestions unless author-directed).
- `docs/chats/README.md`: rows for the nine records and this one; a convention line pointing at
  `docs/decisions.md`.
- Corrections this run made to the partial work after checking it against the issues: the
  pronunciation line for vf-0001 is one choice for one word, not a general rule; a plan item
  (review decisions are made in the Studio's Decisions and Release tabs) was removed from the
  digest because it is not a statement of the author's.
- Every open `chat` issue (#3 to #207) was checked against `docs/chats/`: each has a record. No
  issue was closed.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: any future chat that adds or changes a decision updates `docs/decisions.md` in the
  same change as its record.

## Status

- `python3 tools/check.py` OK.
- `python3 tools/ci_local.py` (Python 3.13 venv from `tools/bootstrap_env.py`, Node 22, wrangler)
  FAIL in this cloud container: py-tests 858 run, 4 failures, 5 errors; node-tests 1 fail;
  studio-cf-node 8 fail, 27 cancelled; check, studio-cf-py and release-gate PASS. The same suites
  on an untouched `main` worktree fail on exactly the same tests (failure lists diffed, identical):
  the font tooling's macOS venv path, wrangler/browser handshakes and the gate-in-gate test. This
  change touches only Markdown under `docs/` and `claude/`. Not merged; the pull request is left
  open for a run on a machine where the gate is green.
