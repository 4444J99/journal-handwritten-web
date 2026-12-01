# Public-content guard

Date: 2026-12-01 (America/New_York). Cloud worker run for issue #299. Follows PR #215 (the audit)
and #231 (its fixes).

## Produced

- `tools/public_guard.py`: the public-content audit as a gate on what a change adds. It reads the
  files added or changed since the base (merge-base with `origin/main` by default, or `--base`),
  the lines each adds and the commit messages since the base, and fails on six rules:
  `image-metadata`, `raw-photo`, `private-export`, `local-path`, `unreleased-text`, `personal-name`.
  Each failure is `<file>:<line>: <rule>: <what>`, sorted, and never quotes what it found.
- It uses the repository's existing lists and code: `facsimile_gate.jpeg_metadata_segments` for
  JPEG metadata, `match_witnesses.FORBIDDEN_PUBLIC_KEYS` for private export fields,
  `match_witnesses.INTAKE_FILES` (new constant naming the intake files the tool already read) for
  raw intake files, `release/public.json` and `release/facsimile/posted.json` for release state,
  the flagged pages in `studio/data/review.json`, the lines of `source/canonical.json`, and the
  Studio's credit field in `studio/notes.html` for the author's recorded credit.
- `tools/ci_local.py` runs it as the `public-guard` suite (after `check`).
- Tests: `tests/test_public_guard.py`, a synthetic git repository per test: one fixture per rule,
  a clean pass, commit messages, untracked files, moved lines, determinism and exit codes.
- Docs: `docs/facsimile.md` (rule table), README gate section.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: test fixtures that need a path, an e-mail address or a name should assemble it at run
  time, as `tests/test_public_guard.py` does; two existing fixtures (`tests/test_deposit.py`,
  `tests/test_witnesses.py`) would be reported if their lines were edited.

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` result in the pull request.
