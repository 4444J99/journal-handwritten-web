# Scheduled Studio export

Ledger asks #29 and #71: export the Studio review database regularly. The workflow
`.github/workflows/studio-export.yml` takes the D1 dump every Monday (06:17 UTC) and on manual
dispatch (Actions > studio-export > Run workflow).

## What it does

1. Checks that both repository secrets exist. If either is missing the job ends successfully with a
   notice naming the missing secret(s); nothing else runs. Merging the workflow changes nothing until
   the secrets are added.
2. Runs `wrangler d1 execute studio-documents-prod --remote --json` for `vf_docs` (the same read-only
   query as `docs/release-daily.md`, "Backing up and restoring the Studio").
3. `studio-cf/export_db.py --from-json DUMP --out EXPORT`: the per-document export.
4. `studio-cf/backup.py export --dir EXPORT`: the dated, checksummed backup file.
5. The restore verification: `backup.py restore FILE --check`, then `backup.py restore FILE --out RESTORED`
   and `diff -r EXPORT RESTORED` (the restored layout must equal the export byte for byte). Any failure
   fails the job.
6. Uploads the export and the backup file as the workflow artifact `studio-export`, retention 7 days.
   Nothing is committed; the export holds unreleased text and the Studio data is private.

The workflow has `permissions: contents: read`. Secrets reach steps only as environment variables and
are never printed.

## Secrets

Repository settings > Secrets and variables > Actions > New repository secret:

| Name | Value |
|---|---|
| `CLOUDFLARE_ACCOUNT_ID` | the Cloudflare account that owns the D1 database `studio-documents-prod` |
| `CLOUDFLARE_API_TOKEN` | an API token limited to that account with `D1: Read` (Account > D1 > Read) and nothing else |

Adding them is the owner's step.

## Where the artifact lands

Actions > the studio-export run > Artifacts > `studio-export` (a zip: `export/COLLECTION/DOCID.json`,
`export/README.md` and `versforms-studio-backup-DATE.json`). It is deleted after 7 days; download it
to a folder outside the repository if it should be kept.

## Restore

```
python3 studio-cf/backup.py restore versforms-studio-backup-DATE.json --check
python3 studio-cf/backup.py restore versforms-studio-backup-DATE.json --sql-out restore.sql --remote
```

`--remote` prints the `wrangler d1 execute` command; it is never run by the tool. The SQL aborts,
changing nothing, if the target database holds a document the backup lacks. Details:
`docs/release-daily.md`, "Backing up and restoring the Studio".
