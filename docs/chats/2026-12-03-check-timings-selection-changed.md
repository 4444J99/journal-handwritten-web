# check.py: per-step timing, selection, and changed-file fast path

Date: 2026-12-03 (America/New_York). Queue worker session; issue #502.

## Produced

- `tools/check.py`: structured the 22 repository checks into `CHECKS` with declared input patterns (`CheckSpec`), keeping the default full run byte-for-byte unchanged as the commit gate, and added `--list`, `--only NAME[,NAME]`, `--timings` (slowest first), and `--changed` (with optional `--base REF`, comparing `git diff --name-only --no-renames` against the merge base plus untracked files, failing safe to all checks outside git).
- `docs/check.md` and a link from `docs/manifest.md` documenting the flags and declared inputs.
- `docs/tools.md`: refreshed via `python3 tools/tools_index.py --write`.
- `tests/test_check_cli.py`: 19 tests covering default-run parity on the real repository and a clean/failing fixture, `--list`, `--only`, invalid flag handling, `--timings` ordering, `--changed` git fixtures (including unstaged/untracked changes, merge markers, `tools/check.py` global trigger, `--base`, and non-git fallback), and a real-repo `Path.open` soundness check verifying every check only reads declared inputs.

## Author decisions

None stated in this session.

## Plan / next steps

- Open the pull request for #502, awaiting review before merge.

## Status

`python3 tools/check.py`, `python3 tools/check.py --timings`, `python3 tools/check.py --changed`, `python3 tools/public_guard.py`, and the check/manifest/README/tools-index test suites passed locally.
