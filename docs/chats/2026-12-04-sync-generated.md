# One command after a merge or rebase: sync_generated (JHW #519)

Cloud worker session. Issue #519 asked for a tool that regenerates the generated files workers kept conflicting on.

## Produced

- `tools/sync_generated.py`: after `git merge origin/main` or a rebase it removes a returned `MANIFEST.sha256`,
  unions the rows of `docs/chats/README.md` (both sides kept, exact duplicates dropped, newest date first then slug),
  runs `tools/tools_index.py --write`, `tools/changelog.py --write`, `tools/asks.py build` (committed snapshot only,
  skipped without one) and `tools/check.py --write`, then `tools/check.py`. Regenerated paths that were unmerged are
  staged; nothing is committed. A conflict marker anywhere else is reported as `file:line`, nothing is written, exit 1.
- `tests/test_sync_generated.py`: a scratch git repository where two branches each add a chat row, a tool header and a
  manifest shard; the merge conflicts, the script ends with `check.py` clean and no markers; a content conflict is
  reported and nothing is written; the script never commits and writes only generated paths; unit tests for the union
  and the marker scan; a test that `.gitattributes` explains each merge choice.
- `.gitattributes`: comments giving the reason each generated file does not use `merge=union`, and `linguist-generated`
  for `manifest/`, `docs/tools.md` and `docs/asks.md`.
- `TEST_INFRA.md`: section "After a merge or rebase". `docs/tools.md` and the manifest shards regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if workers still lose time to `docs/chats/README.md`, move the row list to one file per record (the index
  generated), as the manifest already is; the table is the one remaining hand-merged file.

## Status

Built and tested; gate passes.
