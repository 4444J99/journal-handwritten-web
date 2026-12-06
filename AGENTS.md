# Working in this repository (for agents of any vendor)

This is the rule file for workers that are not Claude (Codex and others). `CLAUDE.md` holds the same
rules for Claude; `tests/test_agents_md.py` fails if the session-log, standing-rule and daily-release bullets of `CLAUDE.md` are missing or changed here. Read `CLAUDE.md`, this file and
`README.md` before changing anything.

This repository is the source of record for the claude.ai Project **journal-handwritten-web**.

## Every session logs itself
Before a session that touches this project ends, add or update its record in `docs/chats/`:
- One file per chat: `docs/chats/YYYY-MM-DD-<slug>.md` (date = last activity, America/New_York),
  using the same sections as the existing records: Produced, Author decisions, Plan / next steps, Status.
- Add a row to the table in `docs/chats/README.md`.
- Use `python3 tools/chat_record.py new SLUG --date YYYY-MM-DD` to create the record and sorted row;
  use `python3 tools/chat_record.py resolve` to resolve a Git conflict confined to that table.
- "Author decisions" holds only what the author stated. Claude's suggestions go under "Plan", labelled as suggestions.
- If the session changed the plan, also update `docs/plan.md` (and the Project doc `claude/plan.md`).

## Standing rules (author)
- No AI-written creative or interpretive text in any presentation. Technical writing (docs, READMEs) may be AI-written.
- Presentation interfaces show the work alone; menus and text hidden until tapped.
- This work is not ETCETER4 (his music).

## Daily facsimile release
- Operator page: `docs/release-daily.md` (commands in `docs/facsimile.md`). Commit `release/facsimile/posted.json` after a run that added to it.

## Gate commands
- `python3 tools/check.py` must pass before committing; after an intended content change, `python3 tools/check.py --write`.
- `python3 tools/ci_local.py --only py-tests` runs the Python test suite; add `--only node-tests` when node files change. `--only` repeats; the suites are listed at the top of `tools/ci_local.py`.
- Checksums are sharded: one `manifest/<path>.sha256` per file in `site/` and `studio/` (see `docs/manifest.md`). Commit the shards with the content; never hand-edit one. `MANIFEST.sha256` is retired: if a rebase brings it back, `git rm` it and run `--write`.

## Cross-vendor review
Agents check each other. Codex reviews the pull requests Claude writes; Claude reviews the pull requests
on branches that start with codex/. Nobody merges their own work on their own word: a pull request merges only after
the other vendor's review of its current head commit reports no unresolved findings. A pull request
marked do-not-merge, diagnostic or WIP is never merged.

## Decisions that are not yours
`docs/decisions.md` lists what the author has decided. Anything under its "Left open" heading is never
decided by an agent: offer options and wait.

## Where to look
- `docs/tools.md`: every tool in `tools/`, generated.
- `docs/release-daily.md`: the daily facsimile release.
- `docs/decisions.md`: the author's decisions, consolidated.
- `docs/asks.md`: what is waiting on the author.
