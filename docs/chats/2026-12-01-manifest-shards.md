# Sharded content manifest (JHW #241)

Cloud worker session for issue #241: stop `MANIFEST.sha256` from making every pull request conflict.

## Produced

- `tools/check.py`: the single `MANIFEST.sha256` is replaced by `manifest/<path>.sha256`, one
  `sha256sum` line per file in `site/` and `studio/`. `--write` rewrites only changed shards,
  deletes stale shards, stray files and empty folders, and removes a legacy `MANIFEST.sha256`.
  The check still reports `CHANGED`, `GONE` and `NEW`, and adds `MALFORMED`, `MISFILED`,
  `STRAY` and `LEGACY`, so the sharded layout cannot be used to slip an entry past it.
  `verify_images_manifest` reads the shards through the same reader.
- `manifest/`: 673 shards whose concatenation is byte-identical to the retired `MANIFEST.sha256`.
- `tests/test_manifest_shards.py`: layout, one-change-one-shard, idempotent `--write`, every
  failure kind, a `sha256sum -c` round trip, and two real git merges in a scratch repository
  (independent neighbouring changes merge cleanly; the same file changed on both sides still
  conflicts in both content and shard).
- Updated for the new layout: `tests/test_check_manifest.py`, `tests/test_image_tiers.py`,
  `tests/e2e_witness/validators.py`, `tests/e2e_witness/cli_adapters.py`.
- Docs: `docs/manifest.md` (layout, strictness table, procedure), `CLAUDE.md` Checks, `README.md`,
  `docs/image-tiers.md`, a docstring in `tools/check_sharpness_jhw39.py`.

## Author decisions

None stated in this session. The issue text (#241) set the requirement: remove the collision,
keep `python3 tools/check.py` exactly as strict, document the procedure, add tests.

## Plan / next steps

- Suggestion: open pull requests that still edit `MANIFEST.sha256` will show a modify/delete
  conflict; resolve with `git rm MANIFEST.sha256` and `python3 tools/check.py --write`
  (written in `docs/manifest.md`).
- Suggestion: a comment in `site/sw.js` still names `MANIFEST.sha256`; it was left alone because
  `site/` is content and the issue did not ask for a content change.
- Suggestion: `docs/chats/README.md` rows are another shared hot spot for parallel pull requests.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` compared against main in the pull request.
