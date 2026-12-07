# Scan custody: inventory and backup verification

Technical document. It contains no editorial content. Issue #424.

The scans are the work: every facsimile post is a page scan (#199, #207). The mentor review (#71)
suggested backing them up three ways; that suggestion is listed as Open in `docs/asks.md` and the
author has not ruled on it. This page covers the tool that measures copies the author makes. It
does not decide where copies live or how many there should be, copies nothing and talks to no
network service.

Tool: `tools/scan_backup.py` (standard library only). Tests: `tests/test_scan_backup.py`.

## What counts as an original

| Kind | Location | Count (2026-12-01) |
|---|---|---|
| Page scans | `site/img/p/` | 123 |
| 2015 two-page spreads | `site/img/s/` | 6 |

Together 129 files, 24,502,056 bytes. Every other image tier is **derived** and can be rebuilt:
`site/img/i`, `m`, `p480`, `p800`, `crop`, `h` (Hand↔Font plates), `a` (line atlases),
`studio/img/thumbs` and `images/cleaned` (748 files). Each derived entry names the page scan it
comes from; the line atlases are assembled from many pages and name none.

## The inventory

`source/scan-inventory.json` lists every original and every derived file with its byte size,
SHA-256 and its asset id from `source/canonical.json` `assets` (null for tiers canonical does not
list). The originals' bytes and sizes must agree with `canonical.json`; a disagreement is printed as a
`problem:` line and the command exits 1.

```
python3 tools/scan_backup.py inventory            # rewrite after a scan is added or replaced
python3 tools/scan_backup.py inventory --check    # exit 1 when the committed file is stale
```

The `--check` runs in the gate (`tests/test_scan_backup.py`, py-tests suite of
`tools/ci_local.py`), so a change to a scan that does not also update the inventory fails.
Commit the inventory with the scan.

## Verifying a copy

Point `verify` at the folder that holds a copy: an external disk, a cloud-synced folder, an
extracted archive. The layout inside does not matter.

```
python3 tools/scan_backup.py verify COPY_DIR --label "archive disk"
python3 tools/scan_backup.py verify COPY_DIR --json      # the same report as JSON
```

Every file under `COPY_DIR` is hashed (hidden folders, `.DS_Store` and `._` files are skipped;
symbolic links are not followed) and matched to the inventory by SHA-256, never by name alone:

- **present**: an original's bytes are there under its own name.
- **renamed**: the bytes are there under another name. This passes.
- **changed**: a file sits at an original's name (or path tail, such as `p/diary1.jpg`) but its
  bytes differ. This fails.
- **missing**: neither the bytes nor the name are there. This fails.
- **derived**: counted, never failing; the derived tiers can be rebuilt from the originals.
- **extra**: files matching nothing in the inventory, listed for the operator to look at.

Exit 0 means every original is present with identical bytes (`clean`); exit 1 means at least one
original is missing or changed; exit 2 is bad input. With `--label`, a clean run prints the
`record` command to run next.

A copy of the repository's `site/` folder is a valid copy; so is a flat folder of the 129
originals under any names.

## Recording a clean copy

```
python3 tools/scan_backup.py record --label "archive disk" --date 2026-12-01
python3 tools/scan_backup.py status
```

`record` appends `{label, date}` to `source/scan-backups.json`. Only labels and dates are stored:
a label that looks like a path (a slash or backslash, a drive letter, `~`, or anything
`tools/public_guard.py` reads as a local path) is refused with exit 2 and nothing is written,
because the repository is public. Labels are 1 to 64 letters, digits, spaces or `. _ - ( ) +`.
Dates are `YYYY-MM-DD` and not in the future (America/New_York). Recording the same label and
date twice changes nothing.

`status` prints how many distinct labelled copies have verified clean and when each was last
verified, newest first. Commit `source/scan-backups.json` after a `record`.

`record` takes the operator's word that `verify` came back clean; run `verify` first.

## Restore drill for the private archive bundle

`tools/archive_bundle.py` preserves the scans together with the page-to-scan map and the rest of
the private archive. A successful build is not by itself a restore test. Run the drill to build a
bundle in a temporary directory, copy it into a second clean directory, and verify the restored
copy:

```
python3 tools/restore_drill.py
```

The drill checks every manifest checksum, loads `journal.json`, resolves every scan named by every
page, and checks each referenced scan against the SHA-256 in the page map. It also requires the
bundle's `README.txt` to state those same restore steps in the same order. Success reports the
total number of files and bytes restored. Both temporary directories are removed afterward.

An existing private bundle can be exercised without rebuilding it:

```
python3 tools/restore_drill.py --bundle PRIVATE_BUNDLE
```

A path that is not a directory exits 2 (bad input); a bundle that fails to restore exits 1. A bundle built
before the restore-steps heading existed fails with "does not contain the restore-steps heading", so
rebuild older private bundles with `tools/archive_bundle.py` before checking them.

This mode never writes to `PRIVATE_BUNDLE`; it only reads it and writes the disposable restored
copy. Keep the bundle outside the public repository. A restore failure changes neither the bundle
nor any backup record, and the tool makes no decision about the number or location of backups.
