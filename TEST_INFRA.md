# E2E Test Infrastructure — Target CLI Contracts

This file records the external contracts that `tests/e2e_witness/` assumes of the
three integrated repositories. The suite is opaque-box: it never imports target
source code. All target interaction goes through subprocess CLIs, isolated temporary
JHW sandboxes, and isolated external-custody intake directories.

## Execution modes

- `--self-check` (or no target env vars): reference CLI stubs in
  `tests/e2e_witness/stubs.py` plus the real corpus (`site/data/j.json`,
  `source/canonical.json`) and real `tools/check.py`.
- `--tndc-dir <path> --jhw-dir <path>` (or both `E2E_TNDC_DIR` and `E2E_JHW_DIR`):
  strict real-target mode. Setting only one target env var raises
  `TargetContractError` at discovery/config time; there is no silent stub fallback.
- `unittest discover -s tests/e2e_witness -p "test_*.py"` uses the same
  `TargetConfig.from_env()` parser as the standalone runner.

## Fail-closed live-provider rule

In real-target mode, any call that supplies `E2E_STUB_*` or `TNDC_SIMULATE_*` runs
inside an ephemeral `tndc_provider_shim()` context (`tests/e2e_witness/tndc_shims.py`).
The shim writes synthetic provider modules and a fake `osascript` into a
`TemporaryDirectory`, prepends them to the child's `PYTHONPATH`/`PATH`, and redirects
hardcoded `/usr/bin/osascript` calls. With no fixture file the shim exits non-zero;
it never opens a live Photos or Notes store. Tests `T1-F01-*`, `T1-F07-*`, and
`--ocr-only` tests without `E2E_STUB_OCR_TEXT_MAP` stay unshimmed and exercise the
target's real dependencies.

## Target CLI & manifest contracts (Final Milestone alignment)

### M1 — `tool-notes-docs-capture`

- Witness subcommand (`witness` / `harvest`, discovered from `--help`, or
  `--tndc-subcmd` / `E2E_TNDC_SUBCMD`), git-tree override flag
  (`--allow-git-dir-for-tests`, discovered from help, or
  `--tndc-git-override-flag` / `E2E_TNDC_GIT_OVERRIDE_FLAG`).
- Stage 0 preflight: `<subcmd> preflight --json`. Must return a JSON object and no
  private note bodies. Reference-stub keys: `photos_access`, `notes_access`,
  `photos_albums`, `notes_folders`. Real-target keys may instead be `ready`,
  `environment`, `photos`, `notes`. Permission denial must exit non-zero with
  `Full Disk Access` / `Automation` guidance and no Python traceback.
- Stage 1 witness flags: `--out-dir` (default external custody
  `/Volumes/Archive4T/Media/intake/versforms-witnesses`), `--photos-album`
  (repeatable), `--notes-folder` (repeatable), `--max-year`, `--download-missing`,
  `--dry-run`, `--allow-git-dir-for-tests`, `--ocr`, `--ocr-only`.
- Artifacts: `<out-dir>/photo_witnesses.json`, `ios_notes.json`, `ocr_cache.json`,
  mode `0600` inside a `0700` directory; no private keys in public artifacts.
- Existing CLI: `--version`, `--state-dir`, `--output-dir`, `status`,
  `capture notes --dry-run`.

### M2 — `tools/match_witnesses.py`

- Flags: `--intake-dir`, `--j-json`, `--out` (default
  `<sandbox>/source/witness_links.json`), optional `--ocr-cmd` supporting an
  `{intake_dir}` placeholder.
- Missing OCR cache must be a handled error (`ocr`/`cache`/`missing`) or a valid
  artifact — never an unhandled `Traceback (most recent call last):`.

### M3 — `tools/build_chronology.py`

- Flags: `--links`, `--j-json`, `--canonical`, `--out`, `--digitized-at`
  (default `2015-09`).
- Two-Clock invariant: changing `--digitized-at` must not change any piece's
  `chronology` object. `date_basis: "undated"` when there are zero confirmed photo
  anchors.

### M3 — `tools/export_round1_projection.py` (Round 1 alignment)

- Flags: `--chronology`, `--j-json`, `--out-dir`, `--piece` (repeatable),
  `--surface`, `--override-image`, `--no-crop`, `--allow-spread-crop`, `--strict`.
- `--surface <page_id>` selects the source scan `site/img/p/<page_id>.jpg` shared
  by all pieces on that page. With `--override-image <path>`, the named local JPEG
  is used for that export instead; these two flags align on the same `surface_id`
  recorded in `projection_manifest.json`.
- `--no-crop` blocks a co-tenanted export; `--allow-spread-crop` is required for
  spread-exposed surfaces. Without either, co-tenanted exports use
  `CorpusIndex.piece_block_bbox()` (8px pad) and set `isolated_crop: true`.
- Manifest `<out-dir>/projection_manifest.json` keys:
  - `schema: "versforms.round1-projection.v1"`
  - `exports[]`: `piece_id`, `surface_id`, `output_file`, `sha256`,
    `shared_surface`, `isolated_crop`, `crop_box` (`[x0,y0,x1,y1]` within page
    bounds), `dimensions` (`[w,h]`, equal to the on-disk JPEG size).
  - `blocked[]`: `piece_id`, `surface_id`, `reason`.
- For co-tenanted exports the on-disk JPEG must be strictly smaller than the page,
  must match `crop_box`/`dimensions`, and must not geometrically overlap any
  co-tenant's raw ink bounds (a <=32px margin is permitted for naturally
  interleaved pages). Metadata segments (EXIF/XMP/ICC/GPS/IFD1 thumbnail) must be
  stripped.

### Runner overrides

`--tndc-subcmd` (`E2E_TNDC_SUBCMD`), `--tndc-git-override-flag`
(`E2E_TNDC_GIT_OVERRIDE_FLAG`), `--jhw-python` (`E2E_JHW_PYTHON`). In strict
real-target mode the JHW python must be explicit, `<jhw-dir>/.venv/bin/python`, or
an already active virtualenv — never a bare system interpreter.

## Coverage

Tier 1 (70), Tier 2 (68), Tier 3 (16), Tier 4 (8), Negative Controls (7):
169 checks, zero skips.

## Suites on main and the red-main issue

`suites.yml` also runs on every push to `main` and daily at 09:17 UTC, so a red main is seen the day
it happens. Concurrency is per ref; only pull-request runs are cancelled when superseded, runs on main
always finish. The final job `report-main` runs on main (push, schedule, manual) after the suite jobs.
When any suite job failed it opens one issue titled exactly `Main is red: suites`, or edits the open
issue when there is one (no duplicates), by running `tools/suites_report.py`. The body gives, per failed job,
the names of the failing tests parsed from the job log (node `not ok` lines, pytest `FAILED` lines, unittest
`FAIL:`/`ERROR:` lines), the last 40 lines of the failing step, the commit's author login and merged pull
request number, and whether the same job failed on the previous push to main, then the run link. When a log
cannot be fetched the body says so and still links the run. Every log line passes through the tool's
`redact` (tokens, keys, URL credentials, secret-named assignments, `::add-mask::`) and the body is cut under
GitHub's limit with a note. When every suite job passed it comments and closes that issue. Only this job has
`issues: write` (and `actions: read` to fetch the job logs); the workflow and the other jobs keep
`contents: read`. `tests/test_suites_workflow.py` asserts the triggers and permissions;
`tests/test_suites_report.py` covers the parsing with fixtures in `tests/fixtures/suites_report/`.

## Pull-request suites (`.github/workflows/suites.yml`)

Pull requests run the suites of `tools/ci_local.py` as separate jobs, so a red job names
its suite. The `check` workflow (`python3 tools/check.py`) is unchanged and stays the
required check. Browser jobs also lift `kernel.apparmor_restrict_unprivileged_userns` so Chromium's sandbox starts. Jobs run on `ubuntu-24.04`, not `ubuntu-latest`: Playwright 1.57 cannot install Chromium on 26.04. Each job runs `python3 tools/ci_local.py --only <suite>` on Python 3.12 and
Node 22 with a full-history checkout (the changelog check needs the base commit).

| Job | What it runs | Extra setup |
|---|---|---|
| `py-tests` | `unittest discover` over `tests/` | pip packages from `requirements.txt` |
| `node-tests` | `node --test` over `tests/*.mjs` except the two browser suites | Chromium via Playwright, the `playwright` npm package, `CHROME_BIN` (the reader tests launch Chrome) |
| `studio-cf-py` | `unittest discover` over `studio-cf/tests/` | `wrangler` is not installed here, see below |
| `studio-cf-node` | `node --test` over `studio-cf/tests/*.test.mjs` | `npm install -g wrangler`, Chromium via Playwright, the `playwright` npm package, `CHROME_BIN` (`browser-smoke`) |
| `release-gate` | `tools/release_gate.py` | none |
| `fresh-build` | `tools/fresh_build_check.py`: the public build from a clean clone equals the working-tree build | none |
| `phone-viewports` | `tests/reader-phone-viewports.test.mjs` | Chromium via Playwright, the `playwright` npm package, `CHROME_BIN` |
| `speed-budget` | `tests/speed-budget.test.mjs` | Chromium via Playwright, the `playwright` npm package, `CHROME_BIN` |

`check`, `public-guard` and `site-addresses` are not repeated: the first is the `check`
workflow, and `tools/check.py` already covers the other two paths it shares.

Not run on the runner, and why:

- The variorum NLP stack (`spacy`, `morphseg`, `pronouncing`, `pyphen`) is not installed;
  `tools/variorum_ast.py` degrades without it, and the tests that need it skip with a
  stated reason (MorphSeg pulls a ~540 MB torch wheel). They run where `tools/bootstrap_env.py` was used.
- WebKit-only node tests skip because only Chromium is installed.
- `studio-cf-py` tests that need a local D1 runtime or wrangler skip with their reason; the
  `studio-cf-py` job does not install wrangler (the `studio-cf-node` job does).
- Failing on the runner as of #503, not yet fixed (these two jobs are red on pull requests until someone decides):
  - `speed-budget`: "the reader and the public site stay within the speed budget" is over on `page-study`
    (reader bytes to readable 485 KB against a 466 KB limit; public bytes to readable 293 KB against 288 KB;
    public bytes total 332 KB against 312 KB). The same test passes on the author's machine, so the byte counts
    differ between the two builds; the cause is not yet traced. The budget file is the author's and was not changed.
  - `node-tests`: "the v4 site verifier passes on site/ at desktop and phone sizes, light and dark" fails on the runner
    (436 pass, 1 fail); the error text is not in the job log and was not traced.
- `tests/e2e_witness/` needs the external TNDC and JHW targets and runs in its own `--self-check` mode.

The jobs are asserted by `tests/test_suites_workflow.py`: every suite name in `ci_local.SUITES`
other than the three above appears as exactly one job.

## Shard weights

`py-tests` runs as six shards (`python3 tools/ci_local.py --only py-tests --shard K/6`), split by
`tools/py-test-weights.json`: seconds per test module, heaviest first onto the lightest shard. A module the file
does not list is given the median weight, which silently unbalances a shard. `python3 tools/py_test_weights.py --check`
fails when a `tests/test_*.py` module has no weight, when a weight names a file that is gone, or when the heaviest
shard is more than 25% above the lightest (not when that shard is one test file, which cannot be split); it prints the per-shard totals. `tests/test_py_test_weights.py` runs it on
the repository (so the gate catches an unweighted new file) and on synthetic trees. After adding or removing test
files, run `python3 tools/py_test_weights.py --measure`: it times every module one after another (the whole
suite's serial time, about a quarter of an hour or more) and rewrites the file. For one new file, adding a
rounded measured second count by hand is enough if `--check` passes.

## Keeping CI current

Dependabot checks GitHub Actions, the general Python requirements and the Studio build
requirements every week. Its updates are grouped by ecosystem and remain ordinary pull requests:
they are never auto-merged and must pass review and the local gate. `tests/test_workflow_pins.py`
checks every workflow, including scheduled workflows, so a workflow cannot use an unversioned
action or a moving `*-latest` runner. It also keeps every Playwright CLI and npm-package install
on one version and
requires `suites.yml`'s `PIP_PACKAGES` to exactly match the CI-required (non-optional) entries in
`requirements.txt`. Update the requirement and workflow together when changing those packages.

## Scheduled external-link check

`python3 tools/external_links.py` checks the unique HTTPS URLs cited by `README.md` and
`docs/**/*.md`. It tries HEAD before a GET fallback, uses a 10-second timeout, waits one second
between requests to the same host, and caches results for 24 hours in the git-ignored
`.cache/external-links.json`. `docs/external-links-ignore.json` records URLs whose sites block
automated requests; every entry requires a reason. The check is deliberately not part of
`tools/check.py`, because the repository gate does not depend on the network.

`.github/workflows/external-links.yml` runs the check weekly and on dispatch. When failures exist,
it creates or updates the single open `Documentation external links failing` issue with the `links`
label. The issue body contains only failed URLs grouped by citing file. Unit tests use a loopback
HTTP server and never contact the network.

## After a merge or rebase

Workers kept losing sessions to conflicts in files that nobody writes by hand: the manifest shards, `docs/tools.md`,
`CHANGELOG.md`, `docs/asks.md` and the row list of `docs/chats/README.md` (JHW #519). After `git merge origin/main`
or a rebase that stops on such a conflict, do not resolve them by hand:

```
python3 tools/sync_generated.py
```

It runs, in dependency order: removes the retired `MANIFEST.sha256` if a rebase brought it back; unions the rows of
`docs/chats/README.md` (both sides kept, exact duplicates dropped, newest date first then slug); `tools/tools_index.py
--write`; `tools/changelog.py --write`; `tools/asks.py build` from the committed snapshot (skipped when there is none);
`tools/check.py --write`; then `tools/check.py`. A step whose tool is not in the checkout is skipped with a line saying so.
Regenerated paths that were unmerged are staged so `git merge --continue` or `git rebase --continue` can go on. The
script never commits.

A conflict anywhere else (a poem or source data file, a tool, a doc, a hunk in the chat README that is not a table row)
is not guessed: the script prints `file:line` for each marker, writes nothing, and exits 1. Resolve those by hand, `git
add` them, and run the script again. `--no-check` skips the final `check.py`; `--root DIR` syncs another checkout.
`.gitattributes` explains why none of these files uses `merge=union`. Tested by `tests/test_sync_generated.py`, which
merges two scratch branches that each add a chat row, a tool header and a manifest shard.
