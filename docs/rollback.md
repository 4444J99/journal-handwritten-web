# Public site rollback drill

Technical runbook for issue #696: verifying that earlier `v*` release tags can be rebuilt locally and how to prepare an earlier build for recovery.

## Automated drill

`tools/rollback_drill.py` checks every release tag matching `v*` (or the last `N` tags in version order) without pushing, deploying, or fetching:

```
python3 tools/rollback_drill.py
python3 tools/rollback_drill.py --last N
python3 tools/rollback_drill.py --json
```

Each tag's own scripts inherit only `PATH`, `HOME`, `TMPDIR`, `LANG`, `LC_ALL`, `LC_CTYPE`, `VERSFORMS_FONT_PYTHON` and `SYSTEMROOT` from your shell. This is not a sandbox: their network access is not blocked, and they can read files your account can read.

Supported flags:

- `--last N`: check only the last `N` tags matching `v*` (default: all).
- `--root PATH`: git repository root (default: this repository).
- `--python PATH`: Python interpreter used to run each tag's own scripts.
- `--timeout SECS`: per-step timeout in seconds (default: `300`).
- `--json`: emit machine-readable JSON instead of plain text.

For each tag, the drill:

1. Checks the tag out into a temporary detached git worktree.
2. Reads `release/public.json` at that tag to see how many pieces were declared.
3. Runs that tag's own `tools/build_public.py` inside the worktree.
4. Verifies the output is non-empty (`index.html` exists and is non-empty, and when `release/public.json` declares pieces, `data/j.json` exists and holds pieces).
5. Runs that tag's own `tools/public_guard.py --base HEAD` over the worktree including the built output.
6. Computes the built file count, byte total, and deterministic SHA-256 content digest.
7. Removes the temporary worktree and prunes worktree metadata, even if any step fails.

Exit codes: `0` when all checked tags pass, `1` when any checked tag fails or no `v*` tags exist, `2` when the repository or runtime cannot be inspected, and `64` for invalid arguments.

## Manual rebuild from a release tag

To rebuild a specific earlier tag by hand for inspection or recovery:

1. List release tags in version order:

   ```
   git tag -l "v*" --sort=v:refname
   ```

2. Check out the chosen tag in a detached worktree:

   ```
   git worktree add --detach WORKTREE TAG
   ```

3. Run that tag's own public builder inside the worktree:

   ```
   (cd WORKTREE && python3 tools/build_public.py _rollback_build)
   ```

   If the embedded handwriting font needs renaming, ensure `VERSFORMS_FONT_PYTHON` points to a Python environment that has `fontTools` and `brotli` installed before running `tools/build_public.py`.

4. Verify the rebuilt output inside the worktree before copying it anywhere:

   ```
   (cd WORKTREE && python3 tools/public_guard.py --root . --base HEAD)
   ```

5. When done inspecting or copying `_rollback_build`, remove the temporary worktree from the main checkout:

   ```
   git worktree remove --force WORKTREE
   ```

## What to compare the rebuilt output against

- **File count and SHA-256 digest:** compare the manual build's file list and SHA-256 digest against the output of `python3 tools/rollback_drill.py --last N` for the target tag.
- **Released pieces:** confirm `release/public.json` at the tag matches the piece IDs present in `_rollback_build/data/j.json`.
- **Against a live clone:** pass `--against DIR` (pointing to a local clone of `4444J99/versforms`) to `tools/build_public.py` to check which currently live pieces would differ or be dropped relative to that tag.
- **Pre-launch baseline tags:** the earliest repository tags (`v2026.10.27` and `v2026.11.05`) were cut before `tools/build_public.py` and `tools/public_guard.py` existed in the repository, so the drill reports those tags as missing those tools. Release tags created after those tools landed carry both and rebuild end to end.

## What only the author can do

Everything above runs locally and read-only against git history. The following steps are never automated by this repository's tooling and require the author directly:

- Deciding whether to roll back a published release or modify `release/public.json`.
- Committing and pushing rebuilt files to `4444J99/versforms` (see [ecosystem.md](ecosystem.md)).
- Reverting, re-promoting, or redeploying on Cloudflare Pages, or changing anything in the live Cloudflare account.

Tests: `tests/test_rollback_drill.py`. Tool list: [tools.md](tools.md).
