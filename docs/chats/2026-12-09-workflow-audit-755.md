# Chat record: workflow-audit-755

Date: 2026-12-09 (America/New_York).

## Produced

- Added the workflow security audit, its reasoned exception file, and regression fixtures for all four rules.
- Wired the audit into the repository check and documented its contract.
- Declared least-privilege permissions on the check workflow; the flake-ledger, live-check and public-audit workflows keep their existing top-level permissions, which the audit accepts.
- Review fixes: PyYAML in the check and pages workflows, workflow-level `env` in the secret checks, reusable-workflow `uses` validated, compound and indexed `secrets` expressions detected, `github.head_ref` and the `repository` input rejected for `pull_request_target` checkouts, `.yaml` workflows discovered; each has a test.
- Round-3 fixes: head-side-only PR reference match (base refs allowed, #767), `refs/pull/`, `merge_commit_sha` and shell `gh pr checkout` / `git fetch pull/` rejected, `docker://` references need a digest or allow-list entry, assignment-prefixed commands inspected, YAML 1.1 boolean keys no longer crash, and docs state rule 1 covers `contents` only.
- Round-6 fixes (#770 / #773): preserve substring (`${VAR:offset}`, `${VAR:offset:len}`) and `@` parameter expansions while keeping `${VAR:+"$OTHER"}` literal/non-secret alternate words unflagged, inspect command substitutions inside presence tests (`$(...)`, backticks, `<(...)`), and propagate secret provenance across assignment statements and flag command substitutions on assignment RHS.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggested next step: review and merge after the repository gates pass.

## Status

Issue #755 implemented; gates passed and pull request prepared for review.
