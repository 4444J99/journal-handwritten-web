# Scheduled Studio export workflow (JHW #497)

Cloud worker session. Issue #497: build the weekly Studio database export as a GitHub Actions workflow.

## Produced

- `.github/workflows/studio-export.yml`: weekly cron and manual dispatch; `permissions: contents: read`;
  Cloudflare credentials read from the repository secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`
  (environment only, never echoed); D1 dump, `export_db.py --from-json`, `backup.py export --dir`, restore
  verification (`restore --check`, `restore --out`, `diff -r`), upload as a private workflow artifact with
  7-day retention; nothing committed. With a secret missing, the job exits 0 with a notice naming it.
- `docs/studio-export-schedule.md`: secret names, how to add them, where the artifact lands, how to restore.
- `tests/test_studio_export_workflow.py`: parses the workflow (cron, permissions, no secret in a `run:`,
  artifact not committed, secret gate) and runs the pipeline on a placeholder dump, including a damaged
  backup being refused.

## Author decisions

None stated in this session.

## Plan / next steps

- [author] Add the two repository secrets (suggestion: a token limited to D1 Read) to start the schedule.

## Status

Built and tested; inert until the secrets are added.
