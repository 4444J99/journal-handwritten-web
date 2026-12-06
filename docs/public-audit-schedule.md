# Scheduled public audit

`.github/workflows/public-audit.yml` runs `tools/public_audit.py` against the live site every day at
10:43 UTC (a quarter hour after the live check) and on manual dispatch. It checks what a reader
sees against the author's readings and the record (see `docs/facsimile.md`, "Auditing what readers
see"). Cron times are approximate.

## What it needs

The audit compares the site with the author's reviews, so the job exports the Studio database
itself, with the same repository secrets as `studio-export.yml` (`CLOUDFLARE_API_TOKEN`,
`CLOUDFLARE_ACCOUNT_ID`). The export stays on the runner and is never uploaded; the uploaded
`public-audit-report` artifact holds only `report.json` and `audit.txt` (ids and counts, no poem
text). Without the secrets the job writes a notice and skips; it does not fail. The site URL is the
`PUBLIC_SITE_URL` repository variable (default `https://versforms.pages.dev`), as for the live check.

## Results and the one issue

`tools/public_audit_issue.py` reads `report.json` and the audit's exit status and keeps one issue,
titled exactly `Public audit findings`:

| Exit | Action |
|---|---|
| 0 | Clean. If the issue is open, comment and close it; otherwise do nothing. |
| 2 | Findings. Open the issue, or update its body and comment when the findings changed. |
| 3 or any other | The checker could not run (export failed, site unreachable after one retry in ten minutes, no readable report). The same issue says so and is not described as a site fault; it is never closed by this result. |

The workflow has only `contents: read` and `issues: write`, and finishes red for any status other
than 0.

## By hand

    python3 tools/public_audit.py --db EXPORT --url https://versforms.pages.dev --workdir OUTSIDE_REPO/live --json report.json
    python3 tools/public_audit_issue.py --report report.json --status $? --repo OWNER/NAME --dry-run

`--dry-run` prints what would be opened, updated or closed and changes nothing; without it the
helper calls `gh api` (set `GH_TOKEN`). Tests: `tests/test_public_audit_issue.py`,
`tests/test_public_audit_workflow.py`.
