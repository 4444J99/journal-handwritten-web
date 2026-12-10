# Repository integrity check (`tools/check.py`)

`tools/check.py` runs the repository's integrity, manifest, data, coordinate, map, prosody, pronunciation, and index checks.

## Usage

```
python3 tools/check.py                       # full run (mandatory gate before commit)
python3 tools/check.py --write               # rewrite manifest/ shards from the current tree
python3 tools/check.py --list                # list check names and declared inputs
python3 tools/check.py --only NAME[,NAME]    # run only the named check(s)
python3 tools/check.py --timings             # print elapsed seconds per check, slowest first
python3 tools/check.py --changed             # run checks whose inputs changed since merge base
python3 tools/check.py --changed --base REF  # compare against REF's merge base instead of origin/main
```

The default run (`python3 tools/check.py` with no flags) always executes every check in order and remains the mandatory gate before committing. See [manifest.md](manifest.md) for the sharded `manifest/` layout and `--write` procedure.

The `node-tests` browser job also runs `tests/offline-reader.test.mjs`: Chromium loads the reader, waits for service-worker control, goes offline, and reloads the first page at desktop and 390 px phone sizes. Its mutation case proves that removing `index.html` from `sw.js`'s precache is rejected.

## Selection, timings, and `--changed` (JHW #502)

- `--list` prints each check's name and its declared input patterns, then exits `0`.
- `--only NAME[,NAME]` runs only the selected check(s) in canonical order; the flag may also be repeated (`--only references --only checksums`). Unknown check names exit `2`.
- `--timings` prints a summary after the checks showing each executed check's elapsed seconds sorted slowest first, followed by the total time.
- `--changed` compares `git diff --name-only --no-renames` against the merge base (`origin/main`, else `main`, else `HEAD`) plus untracked non-ignored files, and runs every check whose declared inputs intersect those changed paths (plus all checks if `tools/check.py` itself changed). If git or a merge base is unavailable, it fails safe and runs all checks.
- Every run first checks `docs/plan.md`, `claude/plan.md`, and `docs/chats/README.md` for unresolved merge markers.

## Checks and declared inputs

| Check | Declared inputs |
|---|---|
| `references` | `site/`, `studio/` |
| `checksums` | `site/`, `studio/`, `manifest/`, `MANIFEST.sha256` |
| `image-tiers` | `images-manifest.json`, `images/`, `site/img/p/`, `manifest/` |
| `crop-tier` | `images-crops.json`, `site/img/p/`, `site/img/crop/` |
| `size-tier` | `images-sizes.json`, `site/data/j.json`, `site/img/p/`, `site/img/p480/`, `site/img/p800/` |
| `silent-launches` | `*.py`, `*.js`, `*.mjs`, `*.cjs`, `*.ts` |
| `third-party` | `release/third-party.json`, `docs/third-party.md`, `tools/third_party.py` |
| `lint` | `tools/`, `tests/`, `studio/`, `studio-cf/`, `site/*.js`, `site/*.mjs`, `site/*.cjs` |
| `workflow-audit` | `.github/workflows/`, `tools/workflow_audit.py`, `tools/workflow_audit_allow.json` |
| `variorum-coordinates` | `source/canonical.json`, `tools/variorum_ast.py`, `tools/validate_coord.py` |
| `translations` | `source/canonical.json`, `site/data/j.json`, `source/translations/`, `site/data/translations.json`, `tools/translations.py` |
| `discourse` | `source/canonical.json`, `source/discourse/`, `site/discourse/`, `site/index.html`, `site/edition/`, `tools/discourse.py` |
| `witnesses` | `source/witnesses.json`, `site/data/witnesses.json`, `site/data/j.json`, `tools/witnesses.py` |
| `corrections` | `source/corrections/`, `source/canonical.json`, `source/prosody/`, `source/witnesses.json`, `source/chronology.json`, `site/data/`, `site/edition/`, `site/img/`, `studio/data/review.json`, `release/facsimile/`, `release/public.json`, and its `tools/` modules |
| `date-ranges` | `site/data/dates.json`, `site/data/j.json`, `release/facsimile/set-C.json`, `source/chronology.json`, `source/witnesses.json`, `tools/date_range.py`, `tools/card_fields.py`, `tools/witnesses.py` |
| `uncertain-readings` | `source/canonical.json`, `studio/data/review.json`, `site/data/j.json`, `tools/uncertain_readings.py` |
| `notebook-map` | `docs/notebooks/`, `release/facsimile/`, `release/public.json`, `source/canonical.json`, `studio/data/review.json`, `site/data/ids.json`, `site/data/pools.json`, `site/data/cards.json`, `site/img/p/`, `site/img/m/`, and its `tools/` modules |
| `posting-log` | `release/facsimile/posted.json`, `release/posts/`, `source/canonical.json`, `tools/posting_log.py`, `tools/release_list.py` |
| `cadence` | `release/facsimile/cadence.json`, `tools/facsimile_batch.py` |
| `reader-judgements` | `release/facsimile/reader-judgements.json`, `schemas/reader-judgements.schema.json`, `source/canonical.json`, `tools/reader_judgements.py`, `tools/card_fields.py` |
| `prosody` | `source/canonical.json`, `source/prosody/`, `tools/prosody.py` |
| `pronunciation` | `source/canonical.json`, `audio_build/pronunciation/`, `tools/pronunciation.py`, `tools/prosody.py` |
| `committee` | `docs/committee/`, `schemas/operator-profile.v1.schema.json`, `tools/committee.py` |
| `tools-index` | `tools/`, `docs/` |
| `test-inventory` | `tools/`, `tests/` |
| `secret-scan` | `*` (every file; it reads the tracked files whatever changed) |
| `profile` | `release/profile/`, `README.md`, `source/canonical.json`, `site/data/j.json`, `studio/data/review.json`, `release/public.json`, `release/facsimile/posted.json`, and its `tools/` modules |

## Lint (`tools/lint.py`, JHW #641)

`python3 tools/lint.py` (or `check.py --only lint`) uses only the standard library. For every `tools/**/*.py`, `tests/**/*.py` and `studio*/**/*.py` it reports `syntax`, `unused-import`, `undefined-name`, `duplicate-def` (top-level, `@overload` excepted) and `bare-except` (not when the handler re-raises). Imports in a `try` that catches `ImportError` and lines marked `# noqa` / `# noqa: F401` count as declared, and `__init__.py` is not checked for unused imports. Every `.mjs`/`.js`/`.cjs` under `tools/`, `tests/`, `site/`, `studio/`, `studio-cf/` goes through `node --check` (`js-syntax`); without `node` the run prints a note and skips them.

Exceptions go in `tools/lint_allow.txt`, one per line, `path | rule | subject | reason` (`subject` is the name, or `*`); the reason is required, and an entry that no longer matches anything is reported as `stale-allow`.

## GitHub Actions workflow audit (`tools/workflow_audit.py`, JHW #755)

`python3 tools/workflow_audit.py` checks every `.github/workflows/*.yml` and `*.yaml`. Each job must receive an
explicit permissions mapping, either at workflow or job scope; broad permission presets and an
unneeded write grant fails. Any write scope (`contents`, `issues`, `statuses`, `id-token`, ...) must be
visible in the job's own steps, or be named in `tools/workflow_audit_allow.json` as
`permission:<file>:<job>:<scope>` with a reason (for example, a repository helper script uses it).
A `pull_request_target` workflow may not check out the pull request's head (`head.*`, `head_ref`,
`refs/pull/...`, `merge_commit_sha`, or `gh pr checkout` / `git fetch pull/...` in a `run` step);
base-side references such as `base.sha` are allowed. Container actions (`docker://`) need an
`@sha256` digest or an allow-list entry. First-party `actions/*` references use a major tag and every other action is
pinned to a 40-character commit SHA, unless its exact reference and a reason appear in
`tools/workflow_audit_allow.json`. Unused allow-list entries fail so exceptions cannot linger.

The audit also rejects a secret expression embedded in a `run` command and rejects secret-backed
environment variables that are echoed or supplied as process arguments. Secrets may instead be
passed through a step's `env` mapping for a tool to read from its environment. The audit runs as
the `workflow-audit` check in `tools/check.py`.

## Gate timing budgets (`tools/gate_timing.py`, JHW #760)

Every `tools/check.py` step and every `tools/ci_local.py` suite is timed and compared with `tools/gate-time-budget.json`. The file has three sections: `checks` (one entry per check.py step), `suites` (one per ci_local suite; every `py-tests` shard shares the single `suites.py-tests` entry, so changing it changes the ceiling for all six shards) and `py_shards` (the heaviest of the six py-tests shards, from the measured weights in `tools/py-test-weights.json`, so the 900 s runner limit of #585 and #626 is watched). Each step entry has `budget_s`, a deliberately generous ceiling, and `measured_s`, the last measured time (null when never measured).

- A step over its budget fails and names the step, the seconds it took and its budget. A step at exactly its budget passes.
- A step with no entry fails, naming the step. A full `check.py` run also fails on an entry for a step that no longer exists.
- `python3 tools/check.py --timings` prints the existing table and then the ten steps that use the largest share of their budget.
- `python3 tools/ci_local.py --timings` prints each suite's seconds and share of its budget after the receipt.
- `python3 tools/check.py --write-timings` (author-run, after a normal run) refreshes `measured_s` for steps that already have an entry. It never changes a `budget_s` and never adds an entry.
- `python3 tools/gate_timing.py --check` validates the file and that its entries match the real check.py steps and ci_local suites; `--weights` checks the heaviest shard against `py_shards.budget_s`.

To raise a budget, edit `budget_s` by hand and give the reason in the pull request that does it (what grew, and why a faster step is not the fix); add a new step's entry the same way. Budgets sit at roughly ten times the measured time so a slow runner does not turn the gate red; lower one deliberately when a step has become much faster. `tests/test_gate_timing.py` covers under, at and over budget with a fake clock, a step missing from the file, and the committed file itself.

## Skipped-test budget (`tools/skip_budget.py`, JHW #647)

`python3 tools/skip_budget.py` runs verbose Python unittest discovery, lists every skipped test and
its reason, and compares the number of chargeable skips with `tools/skip-budget.json`. CI installs
ffmpeg before the Python shards, so media coverage cannot disappear behind a missing-ffmpeg skip.
The sharded jobs save their verbose output and the final `skip-budget` job checks all shards together.

The committed `budget` is a ceiling. A run with fewer skips passes but never edits or silently lowers
that number. Lower it deliberately after confirming the removed skips stay gone. To accommodate a
temporary new skip, either raise `budget` deliberately, or add its exact stable reason to
`allowed_reasons`; listed reasons are still printed but do not consume the ceiling. Every change to
either field should explain why in review. Inspect saved output with
`python3 tools/skip_budget.py --input PATH` (give several files, or repeat `--input`, to combine shards).

The budget is 54: the chargeable skips counted in the six CI shards, mostly tests that need `scipy` or
`pronouncing`, which CI does not install. Those two are deliberately not exempted, so that
non-coverage stays counted; installing them would let the budget be lowered.

## Fresh-clone build (`tools/fresh_build_check.py`, JHW #678)

The public site must build for anyone, not only on the author's machine. `python3 tools/fresh_build_check.py` clones `HEAD` (or `--ref`) into a temporary directory, runs `tools/build_public.py` there twice, and runs it once from the working tree. It then compares the three outputs by file list and sha256 sum and fails (exit 1) on:

- a file only the working-tree build has or whose bytes differ: the build reads an untracked or uncommitted file;
- a difference between the two clone builds: a timestamp, an ordering or a random value in the output;
- the absolute path of the clone, the working tree or the temporary directory inside the clone build's output.

Exit 2 means it could not run (not a git repository, clone or build failed). Options: `--root`, `--ref`, `--build SCRIPT` (called as `SCRIPT OUT_DIR`, from the repository root), `--release FILE`, `--keep`. It writes nothing to the repository. It runs as the `fresh-build` suite of `tools/ci_local.py` and as its own job in `.github/workflows/suites.yml`; `tests/test_fresh_build_check.py` covers it on a small fixture repository.

## Tool and test inventory (`tools/test_inventory.py`, JHW #680)

`python3 tools/test_inventory.py` prints, once, how many scripts in `tools/` have a test and which have none (`--list` shows each tool with its tests, `--json` the same as data). A test covers a tool when a file under `tests/` imports the module or names its path or exact file name (a `tools/` path, or the file name in quotes); a bare word in a comment does not. `tests/test_tool_coverage.py` is the older check that counts any mention and is not counted here.

`check.py` (check `test-inventory`, also `python3 tools/test_inventory.py --check`) fails when a tool has no covering test and no entry in `tools/test-inventory-allow.json` (tool name to reason), when an entry is for a tool that is now covered or no longer exists, and when a reason is empty. The list therefore only shrinks. The remaining entries are scripts that drive a live browser or read private input.

## Public image metadata audit (`tools/image_metadata_audit.py`, JHW #692)

The source scans come from phone photographs, so the images the public site ships must not carry location, device or software data by accident. `python3 tools/image_metadata_audit.py BUILD_DIR` reads every `.jpg`, `.jpeg`, `.webp` and `.png` under a built site (image tiers, `share/*.png`, icons) and fails (exit 1) when one carries:

- JPEG: an APP1 (Exif/XMP), APP2 (ICC), APP13 (IPTC/Photoshop), other APPn or COM segment, anywhere in the stream (header, between scans, before EOI). The marker table is `METADATA_MARKERS` in `tools/facsimile_gate.py`, imported, not copied;
- WebP: an `EXIF`, `XMP ` or `ICCP` chunk, or the matching VP8X flag;
- PNG: a `tEXt`, `iTXt`, `zTXt`, `eXIf` or `iCCP` chunk;
- bytes that are not the format the extension says, or are cut short.

A build with no images also fails, since it would prove nothing. **What a clean run does and does not show.** Exit 0 means no accidental reference of the kinds above is present. It is not a proof against deliberately obfuscated ones: the tool reads each format with a small parser, and a spelling the parser does not model (a JavaScript lexing ambiguity, a rarely used URL form) may escape it. Backslash and tab URL spellings, CSS escapes and `:placeholder` header patterns are modelled. Gaps found in review were closed with tests; new ones should be closed the same way. Feed and sitemap addresses are never covered by the allow list. `--base-url` applies only to a prebuilt directory, since the fixture build writes its feed at the default origin.

Exit 2 means it could not run. `--fixture` builds `tests/fixtures/image-audit-release.json` with `tools/build_public.py` into a temporary directory and audits that; it runs as the `image-metadata` suite of `tools/ci_local.py` and as its own job in `.github/workflows/suites.yml`. The deliberate text of the card (location, device and folder names, `docs/decisions.md`) is in the page records and is not touched. `tests/test_image_metadata_audit.py` builds synthetic images with Pillow for each format and segment kind, plus a clean image of each.

## Same-origin audit (`tools/origin_audit.py`, JHW #698)

`tools/build_public.py` promises a noindex, self-contained site, and the launch runs with no spend or accounts, so no page may send a reader's visit to a third party. `python3 tools/origin_audit.py BUILD_DIR` reads the HTML, CSS, JavaScript (`.js`, `.mjs`, `sw.js`, inline scripts), web manifest, `feed.xml` and `sitemap.xml` of a built site and fails (exit 1) on any reference to another origin:

- HTML `src`, `href`, `srcset`, `poster`, `action`, `formaction`, `data`, `xlink:href` and a meta refresh URL, inline `<style>` and `<script>` bodies and `style` attributes;
- CSS `url()` and `@import`;
- JavaScript strings and templates holding an absolute or protocol-relative URL (`http`, `https`, `ws`, `wss`, `ftp`), which covers `fetch`, `XMLHttpRequest`, `WebSocket`, `importScripts`, `sendBeacon`, `import()` and static imports; comments are skipped;
- any string of the manifest, and any address in the feed and sitemap.

The site's own origin (`BASE_URL` in `tools/feeds.py`, or `--base-url`) is never another origin; XML and SVG namespace identifiers (`NAMESPACE_URIS` in the tool) are names, not addresses, and are exempt only where they are used as names: an `xmlns` declaration, the first argument of a `*NS` DOM call, or a script constant holding exactly that identifier; as a `src`, `fetch` target or any other value they are findings. `javascript:` URLs, event-handler bodies, import maps, speculation rules and `iframe srcdoc` are read as script or pages of their own. An outbound link the author put there on purpose goes in `tools/origin-audit-allow.json` as `{file, url, reason}`: it matches that exact file and URL, an entry that nothing in the build uses is a finding, and `ceiling` is the most entries the list may hold, so it can only shrink (raising it is a visible edit in review). `check.py` (check `origin-audit-allow`) validates the file. The list is empty today.

Each built HTML page must also have `<meta charset>` as the first element of `<head>`, `<html lang>`, a non-empty `<title>`, a viewport meta, the `noindex` robots meta, and no inline event handler (`onclick=...`) when the Content-Security-Policy in the build's `_headers` does not allow inline scripts. The policy is read from `_headers`; a build without one, or whose policy names another origin, is a finding.

Exit 2 means it could not run. `--fixture` builds `tests/fixtures/image-audit-release.json` and audits that; it runs as the `origin-audit` suite of `tools/ci_local.py` and as its own job in `.github/workflows/suites.yml`. `tests/test_origin_audit.py` plants each kind of external reference and each missing basic in a synthetic site, and audits a real fixture build.

## Third-party notices (`tools/third_party.py`, JHW #693)

`check.py --only third-party` reads `release/third-party.json` and fails when an entry lacks a name, version, source, SPDX-shaped licence (or the word `unknown`), kind, attribution flag or paths, or when `docs/third-party.md` is stale (`python3 tools/third_party.py --write`). `python3 tools/third_party.py` goes further: it builds the public site into a temp directory (the release lists `release/third-party-release.json` and `release/public.json`), hashes every shipped file, and fails on a file that is neither first-party nor registered (`undeclared`), matched twice (`ambiguous`), or a registered entry that ships nothing (`stale`). The new test module `tests/test_third_party.py` runs the same audit on the real build and on a fixture site. Licences that are not known are recorded as `unknown` and listed under "Waiting on the author"; the author's own work is not given a licence. `THIRD_PARTY_NOTICES.txt` is copied into the site root by `tools/build_public.py` only when an entry requires attribution.

## Feed and sitemap validation (`tools/feed_validate.py`, JHW #694)

`python3 tools/feed_validate.py BUILD_DIR` checks the built `feed.xml` and `sitemap.xml` against the Atom (RFC 4287, RFC 3339 dates) and sitemaps.org rules, offline, and that every sitemap address opens a built page and no entry names an unreleased piece. `--fixture` builds `tests/fixtures/image-audit-release.json` twice, validates one and compares the ids of both; it is the `feed-validate` suite of `tools/ci_local.py` and its own job in `.github/workflows/suites.yml`. The rules are listed in [feeds.md](feeds.md), "Validation".

## Asset graph of the public build (`tools/asset_graph_check.py`, JHW #691)

`tools/build_public.py` states "Nothing else leaves this repository". `python3 tools/asset_graph_check.py BUILD_DIR` walks a built site and reports two things separately: **dangling references** (a broken page on the live site) and **orphans** (something published that nothing asked for). Offline use depends on the service worker's precache list being exact ([performance.md](performance.md)).

References are read from HTML (`src`, `href`, every `srcset` candidate, `poster`, `data-src`, meta content paths, inline `<style>`, `style=""` and `<script>`), CSS (`url()`, `@import`), JavaScript (string and template literals; a template with `${...}` holes or a literal ending in `/` references every file it matches), JSON (`manifest.webmanifest`, `data/*.json`), `feed.xml` and `sitemap.xml` (links and locs under the site origin), and the `PRECACHE` and `PRECACHE_OPTIONAL` lists of `sw.js`. A directory address opens its `index.html`. Other origins belong to the same-origin audit.

- **Dangling** fails. Two kinds are compared with the source site (`site/`) instead, because the build leaves a file out on purpose and the code copes with its absence: an entry of `PRECACHE_OPTIONAL` and a JavaScript literal. They fail only when `site/` lacks the file too, so a typo still fails. A JavaScript string that is not an address of the site (`image/webp`, a bare name, a package-internal path) is not read as one.
- **Orphan** (not reachable by references from `index.html` or an allow-listed file, so files that only reference each other count) fails unless the file is on `tools/asset_graph_allow.json`, the short list (glob and reason) of files reached by the host or by an address rather than a reference: `404.html`, `_headers`, `feed.xml`, `sitemap.xml`, `links/index.html`, `share/*/index.html`.
- **Stale allow-list entry** fails: an entry that nothing in the builds needs. `--fixture` judges the list across both builds; for one directory pass `--stale`.

`--fixture` builds the empty release (`release/public.json`) and `tests/fixtures/image-audit-release.json` into temporary directories and checks both; where the font venv is missing (the build exits 3, "the embedded font was not renamed") references under `fonts/` are not checked and the run says so. It is the `asset-graph` check of `tools/check.py` (declared inputs: the site, the release lists, the build and feed tools, the allow list). Exit 0 clean, 1 findings, 2 could not run. `tests/test_asset_graph_check.py` builds a small synthetic site with one fault at a time (dangling image, orphan, bad precache entry, `srcset` with several candidates, CSS `url()`, a stale allow-list entry) and runs both real builds.

## Secret and private-path scan (`tools/secret_scan.py`, JHW #756)

The repository is public by design and "safety comes from custody separation" ([plan.md](plan.md), 2026-11-25). `python3 tools/secret_scan.py` (check `secret-scan` of `tools/check.py`) reads every tracked text file (`git ls-files`; binary files and files over 8 MB are skipped) and fails when a line matches a rule:

| Rule | Fires on |
|---|---|
| `github-token` | `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_` and `github_pat_` tokens |
| `anthropic-key`, `openai-key` | `sk-ant-...` and `sk-...` / `sk-proj-...` API keys |
| `aws-access-key`, `aws-secret-key` | `AKIA`/`ASIA` key ids, and an `aws_secret_access_key` assignment |
| `cloudflare-token` | a Cloudflare API token or key assigned to a `cloudflare_*`/`cf_*` token or key name |
| `bearer-token` | `Bearer` followed by a literal token (not a `${...}` or `<...>` placeholder) |
| `private-key` | a PEM or OpenSSH private-key header |
| `env-assignment` | `NAME_KEY=value` style lines for a name ending in `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, `PASSWD` or `CREDENTIAL(S)` with a literal value (placeholders, `$VAR`, calls and plain identifiers are not literals) |
| `env-file` | a tracked `.env` or `.env.*` file (`.example`, `.sample`, `.template` and `.dist` are templates) |
| `cloudflare-id` | an `account_id`, `zone_id` or D1 `database_id` assignment holding a 32-hex or UUID id |
| `email` | an email address |
| `private-path` | an absolute path into the Archive4T volume, or a path inside the private `tool-notes-docs-capture` repository (its name alone is fine) |

Not findings, by rule: an address at a reserved domain (`.test`, `.invalid`, `.example`, `.localhost`, `example.com`, `.net`, `.org`), which cannot be a real mailbox; `git@github.com` in a remote URL; an `env-assignment` whose value is a placeholder or a plain lowercase identifier.

**Output never prints a match.** Each finding is one line, `SECRET-SCAN rule  path:line`, so a finding in a CI log is not a second leak. The scan runs offline and writes nothing.

**Allow list.** `tools/secret_scan_allow.json` is `{"ceiling": N, "entries": [...]}`; an entry is `{file, rule, match, reason}`. `file` is a path, a glob or a list of them; `match` is a substring of the matched text, required for `private-path` and `email` so an entry pins the exact path or domain accepted (only paths and domains go in `match`, never a secret); `reason` is required. An entry nothing uses is a finding (`stale allow-list entry`), and `ceiling` is the most entries the list may hold, so it can only shrink. The file itself is not scanned. Today it holds the documents that describe the custody areas, the operator defaults that name them, the Cloudflare ids `studio-cf/wrangler.toml` binds, and a few third-party or synthetic addresses.

**A change in review.** `check.py` scans the whole tree of the pull request's head, so a credential added anywhere in the change fails the gate. `python3 tools/secret_scan.py --diff origin/main` scans only the lines the change adds since the merge base with that ref (committed or in the working tree); it needs the full history (`fetch-depth: 0` in a CI checkout). Exit 0 clean, 1 findings, 2 could not run (not a git checkout, no merge base, a broken allow list). `tests/test_secret_scan.py` proves each rule fires on a synthetic sample assembled at run time, that no match is printed, the allow-list rules, `--diff`, and that the repository scans clean.

## Dependency audit (`tools/dependency_audit.py`, JHW #757)

Not part of `tools/check.py` (it needs the network); `.github/workflows/dependency-audit.yml` runs it weekly (Monday) and on demand, with `contents: read` and `issues: write` only. `python3 tools/dependency_audit.py [--root DIR] [--osv-response FILE] [--json FILE]` reads `requirements.txt`, `studio-cf/requirements-build.txt`, `package.json` and `package-lock.json` files, and the `python-version` and `node-version` each workflow sets. It reports (1) a package version with an advisory in the OSV database (batch API; a `==` pin is checked as pinned, a range at its lowest allowed version, a lockfile entry as locked), (2) workflows that set different Python or different Node versions, and (3) a pin in `studio-cf/requirements-build.txt` that `requirements.txt` does not allow (#584). `--osv-response FILE` reads a recorded response instead of the network.

Exit codes: 0 nothing found; 2 findings; 3 cannot assess (OSV unreachable or its answer unreadable; never reported as clean). `tools/dependency_audit_issue.py --report report.json --status N --repo OWNER/NAME [--dry-run]` keeps one open issue titled `Dependency audit findings`: opened or updated on 2, closed with a comment on 0, and on 3 updated or opened with a cannot-assess text but never closed. Tests: `tests/test_dependency_audit.py`.
