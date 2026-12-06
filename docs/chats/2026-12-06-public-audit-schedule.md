# Scheduled public audit (JHW #642)

Worker session. Issue #642 asked for a daily run of `tools/public_audit.py` on the live site with one current issue.

## Produced

- `tools/public_audit.py --json FILE`: the result as JSON (exit, url, counts, findings; ids and counts only); also written on an unreadable-input stop.
- `tools/public_audit_issue.py`: decides open / update / close for the issue `Public audit findings` (checker failures are reported as such and never close it); GitHub calls through `gh api`, with `--dry-run`.
- `.github/workflows/public-audit.yml`: daily cron plus `workflow_dispatch`, exports the Studio database on the runner (skips with a notice when the Cloudflare secrets are missing), runs the audit with one retry after ten minutes, uploads the report only, read-only except issues.
- `docs/public-audit-schedule.md`; `tests/test_public_audit_issue.py` and `tests/test_public_audit_workflow.py`; `docs/tools.md` regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: after the first scheduled run, confirm the secrets are set and the issue behaves as documented.

## Status

Implemented and gated. No presentation interface or corpus content changed.
