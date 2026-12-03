# Scheduled public-site live check

`.github/workflows/live-check.yml` runs the read-only public-site check every day at 10:17 UTC and
on manual dispatch. GitHub Actions cron times are approximate: a busy runner queue can start the job
later. The workflow installs its own Chromium copy, runs `tools/live_check.mjs`, and retains
`report.json` as the `live-check-report` workflow artifact.

## Public URL

Set the repository Actions variable `PUBLIC_SITE_URL` to the complete public reader URL. When the
variable is absent or empty, the documented default is `https://versforms.pages.dev`. This is a
repository variable, not a secret; the workflow needs no site credential and only reads the site.

## Results and issue handling

| Exit | Scheduled action |
|---|---|
| 0 | The released work is showing and the other live checks pass. Upload the report and finish successfully. |
| 1 | The site answered, but the released work or another checked property is wrong. Open `Live check failing`, or add the report summary to the already-open issue with that exact title. |
| 2 | The site or browser could not be reached or started. Wait ten minutes and retry once. If the retry also exits 2, open or update the same issue, explicitly describing an unreachable site rather than a site fault. |

If an exit-2 retry reaches the site, its result replaces the first result: exit 0 passes, while exit
1 is reported as a reached-site mismatch. Issue bodies contain only the check's technical findings
and counts, never line text. The workflow has only `contents: read` and `issues: write` permissions.
