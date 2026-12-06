# Changelog freshness (JHW #586)

Worker session. Issue #586: every merge to main made `tools/changelog.py --check` fail on open pull
requests, turning release-gate, webkit, phone-viewports, speed-budget and studio-cf red on branches that
never touched `CHANGELOG.md`.

## Produced

- `tools/changelog.py --check --merge-base`: reads main's history only up to the commit the branch was
  cut from (the merge base with `HEAD^2` in a pull-request merge checkout, else `HEAD`; the tip on main).
  `tools/ci_local.py` passes it.
- `.github/workflows/changelog.yml`: on push to main (and by hand), when `--check --lag 5` fails it
  regenerates `CHANGELOG.md` on `changelog/regenerate` and opens a pull request; it never pushes to main
  and does nothing while at most five subjects are missing.
- `docs/changelog-freshness.md` documents both parts.
- Tests in `tests/test_changelog.py` on fixture histories: a branch cut from main passes after main moves
  on; a pull-request merge checkout; a branch that really lacks an older subject still fails; main
  itself; `ci_local` passes the flag; the workflow's shape.

## Author decisions

None stated in this session. The issue said to decide in code, not by owner choice.

## Plan / next steps

- Suggestion: the regenerate pull request is opened by the workflow token, which may not trigger the
  `check` workflow on it; if branch protection requires checks, close and reopen it, or give the workflow
  a token that can trigger them.

## Status

Implemented and gated. No presentation interface or corpus content changed.
