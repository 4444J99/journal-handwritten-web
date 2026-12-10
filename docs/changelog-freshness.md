# Changelog freshness (issue #586)

Every merge to main adds a subject that `CHANGELOG.md` cannot hold yet. Before this change the pull-request
check compared the changelog with the moving tip of `origin/main`, so each merge turned open branches
red (release-gate, webkit, phone-viewports, speed-budget, studio-cf) though they never touched the file.

## The two parts

1. **Pull requests are judged at their branch point.** `python3 tools/changelog.py --check --merge-base`
   reads main's history only up to the commit the branch was cut from. In a pull-request checkout (a
   merge commit) that is the merge base of main and the branch side (`HEAD^2`); on main itself it is the
   tip. `tools/ci_local.py` passes `--merge-base`, with the existing `--lag 5` tolerance. A branch cut from
   main that adds no changelog line passes after main moves on. A branch whose changelog lacks a
   subject that was already on main when it was cut still fails: run `python3 tools/changelog.py --write`.
2. **A post-merge workflow keeps main current.** `.github/workflows/changelog.yml` runs on every push to
   main (and by hand). When `--check --lag 5` fails on main, it runs `--write` on a branch
   `changelog/regenerate` and opens a pull request (never a push to main). When at most 5 subjects are
   missing it does nothing, so merging its own pull request does not start another one.
   If GitHub refuses to open the pull request (HTTP 403: the repository setting *Allow GitHub Actions to
   create and approve pull requests* is off, issue #640) the workflow pushes the branch, writes a warning and
   a job summary, and ends green; someone then opens the pull request from `changelog/regenerate` by hand,
   or the owner turns the setting on. Until then main's own changelog check fails once more than 5 subjects
   are missing.

## A behind changelog is a warning (issue #784)

`CHANGELOG.md` is generated from git history, so a file that is behind loses nothing. `tools/ci_local.py`
therefore treats a `--check` run whose only problems are `missing:` subjects as a visible warning
("CHANGELOG.md is behind main by N subject(s)"), not a failure. An altered hand-written section (from
`## v2026.11.05` on) still fails the gate. The workflow keeps pushing `changelog/regenerate`. This replaces the
failing rule from #552 for the generated block; the reviewer decides on it.

## Tests

`tests/test_changelog.py` builds fixture histories: a branch cut before main moves (red against the tip,
green with `--merge-base`), a pull-request merge checkout, a branch that really misses a subject, the
check on main itself, `ci_local` passing the flag, and the workflow's shape.
