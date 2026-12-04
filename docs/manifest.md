# The content manifest (`manifest/`)

`tools/check.py` checksums every file under `site/` and `studio/`. The checksums live in
`manifest/`, one shard per content file:

```
manifest/site/data/j.json.sha256      ->  <64 lowercase hex>  site/data/j.json
manifest/site/img/p/diary1.jpg.sha256 ->  <64 lowercase hex>  site/img/p/diary1.jpg
```

Each shard is exactly one `sha256sum` line ending in a newline, and the path inside it must be
the path its own location names.

## Why shards (JHW #241)

Until December 2026 every checksum sat in one sorted file, `MANIFEST.sha256`. Any change to a
content file rewrote one of its lines, so two pull requests that touched neighbouring files
(`site/data/j.json` and `site/data/notes.json`, or two new files in the same folder) edited
adjacent lines of the same file and conflicted with each other, even when their content changes
were independent. GitHub cannot resolve that with a custom merge driver, so every open pull
request had to be rebased and re-written after each merge.

With one shard per file, a content change touches exactly one shard. Two pull requests collide
in `manifest/` only where they already collide in `site/` or `studio/`: the same content file
changed on both sides. `tests/test_manifest_shards.py` merges two such branches in a scratch
repository to prove both halves of that.

## Strictness

The check is as strict as the single file was, plus the ways a sharded layout could be gamed:

| Output | Meaning |
|---|---|
| `CHANGED  <path>` | content differs from its shard's digest |
| `GONE     <path>` | a shard exists for a content file that no longer exists |
| `NEW      <path>` | a content file has no shard (including a deleted shard) |
| `MALFORMED manifest/<shard>` | not exactly one `<64 hex>  <path>\n` line |
| `MISFILED manifest/<shard>` | the shard names a different path than its location |
| `STRAY    manifest/<file>` | a file in `manifest/` that is not a `.sha256` shard |
| `LEGACY   MANIFEST.sha256` | the retired single file has come back (for example from an old branch) |

Each of these is one problem and makes the check exit 1. As before, a tree with no manifest at
all prints `no manifest/ yet (run --write)` instead of checking checksums.

## Procedure

- After an intended change under `site/` or `studio/`: `python3 tools/check.py --write`, review
  the shard diff (one shard per content file you changed), commit content and shards together.
- `--write` rewrites only shards whose line changed, deletes shards for files that are gone and
  any stray file in `manifest/`, removes empty folders, and deletes a legacy `MANIFEST.sha256`.
- Rebasing a branch that still edits `MANIFEST.sha256` onto a main that has shards gives a
  modify/delete conflict on that file: `git rm MANIFEST.sha256`, run `python3 tools/check.py --write`,
  and continue.
- If two branches changed the same content file, resolve the content conflict first, then run
  `--write`; never hand-edit a shard to settle a conflict.
- The shards can also be verified without Python:
  `find manifest -name '*.sha256' -exec cat {} + | sha256sum -c --quiet`.

See [check.md](check.md) for `tools/check.py` check selection (`--list`, `--only`), `--timings`, and `--changed`.
