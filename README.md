# journal-handwritten-web

Public source of record for **versforms**, its reader, review studio and release tools.
This repository is intentionally public on GitHub. Its safety comes from custody boundaries:
device-level macOS capture lives only in the private `4444J99/tool-notes-docs-capture`, raw
personal Photos/Notes exports stay outside every git working tree under
`/Volumes/Archive4T/Media/intake/versforms-witnesses/`, and only public-safe metadata enters
here through `tools/match_witnesses.py` (no raw note text, raw OCR text, private titles/folders
or local paths). The published site lives in the separate `4444J99/versforms` repository. The
earlier working-name discussion is retained in the dated plan; the current identity is
`vers.forms` / `versforms`. This does not establish account or domain ownership.

This is not ETCETER4. Scans originate from `4444J99/etceter4` (commit `dfcbf0f`,
`img/photos/diary/`), recorded in `site/data/j.json` → `prov`.

## Corpus lanes and the Grand Chronology

The physical notebook is one lane in a growing, unbounded corpus. Piece identities are not
a fixed `001..100` slot list:

- `C` — the notebook: the handwritten journal pages (`diary1`…`diary63a`).
- `N` — standalone original-era Apple Notes drafts.
- `P` — photographic witnesses with no matched handwritten page.
- Further lanes can be added without renumbering existing pieces.

These are lane letters. The genesis sigla `C` (Codex) and `S` (Supplementum) of the variorum
coordinates are a second system that also uses `C`; [docs/sigla.md](docs/sigla.md) sets the two
side by side, with the open question on `N` ("Left open" 12).

`source/chronology.json` is the **Grand Chronology** across all lanes: `physical_codex_order`
keeps the unbroken notebook sequence and `amalgamated_chronological_order` interleaves confirmed
witnesses from every lane. It is written by `tools/build_chronology.py` from
`source/witness_links.json` (written by `tools/match_witnesses.py`); neither file has been
generated in this repository yet. Curated arrangements and editions — including any 100-poem selection
or an Instagram Round 1 schedule — are downstream projections of that chronology, not identities
baked into the corpus. `digitized_at` is scan provenance only and never a composition-date
bound. Candidate links stay `pending_review` until the author confirms them.

The witness register (`source/witnesses.json`, [docs/witnesses.md](docs/witnesses.md)) records each
scan, photo, note or notebook that dates a piece, and `tools/witnesses.py chronology` states each
piece's earliest and latest possible date with the witnesses that set them.

`tools/date_range.py` turns all the evidence the repository holds (the set estimate, chronology
windows, confirmed witnesses) into one range per piece and version, `site/data/dates.json`, with
the evidence for each bound and explicit open ends. The card, the caption and the reader read
that one value, and `date_range.py report` lists pieces whose shown date disagrees
([docs/dates.md](docs/dates.md)).

## Current state — facsimile launch, November 30, 2026

The release lane the author set (recorded in [docs/decisions.md](docs/decisions.md) and issue
#207) is the facsimile lane: the tools build one package per notebook page and record what the
author says was posted. No tool posts anything, changes `release/public.json` or `exports/`,
confirms or corrects a line, or sorts a piece. `release/public.json` is still empty, so the public
build (below) carries no pieces yet.

Counts as of this state. Each is what the named command prints today, and
`tests/test_readme_paths.py` reruns every command and fails when a count here no longer matches:

| Count | Value | Command | Printed as |
|---|---:|---|---|
| notebook pages | 123 | `python3 tools/source_foundation.py validate` | `pages` |
| pieces | 126 | `python3 tools/source_foundation.py validate` | `pieces` |
| versions | 156 | `python3 tools/source_foundation.py validate` | `versions` |
| line ids | 2190 | `python3 tools/source_foundation.py validate` | `lines` |
| preserved author reviews applied | 38 | `python3 tools/source_foundation.py validate` | `reviews` |
| pages posted | 74 | `python3 tools/facsimile_post.py report` | `Posted (` |
| pages in the reader's facsimile index | 107 | `python3 tools/build_edition.py` | `facsimile pages:` |
| typeset edition pages | 1 | `python3 tools/build_edition.py` | `editions:` |

- **Posted.** `release/facsimile/posted.json` records 74 pages as posted, the first `diary1` on 2026-11-30;
  `python3 tools/facsimile_post.py history` lists every posting, withdrawal, re-post and re-date
  (`tools/release_list.py`).
- **The lighter facsimile gate.** `tools/facsimile_gate.py` runs four checks per page (no other
  piece exposed, no visibility-flagged page without a `public` decision from the author, file metadata stripped, the caption is the catalogue
  card); `tools/facsimile_post.py` builds the packages, slates the queue in notebook order and
  keeps the posting log. Reference: [docs/facsimile.md](docs/facsimile.md).
- **The daily operator page.** [docs/release-daily.md](docs/release-daily.md):
  `python3 tools/release_day.py --db EXPORT_DIR --out-root POSTS` runs the posted sweep, the
  queue, the edition and notebook-map refresh, the posting-log check and the batch check in
  order, as a dry run unless `--write` is given.
- **The hand-off batch.** `python3 tools/facsimile_batch.py write` gathers the ready packages into
  one checkable folder (images, `manifest.json`, `manifest.csv`, `HANDOFF.md`) and
  `facsimile_batch.py check DIR` verifies it. Posting times come only from
  `release/facsimile/cadence.json`, which stays null until the author states a cadence.
- **The tools index.** [docs/tools.md](docs/tools.md) lists every file in `tools/` with its purpose,
  usage, originating issue and docs page. `tools/tools_index.py --write` generates it and
  `tools/check.py` fails when it is stale or a tool has no header.
- **The edition.** `tools/build_edition.py` writes `site/edition/` (one typeset page per piece
  whose every line the author has verified) and `site/data/cards.json`, the reader's facsimile
  index ([docs/edition.md](docs/edition.md)).
- **The public build's extras** (`tools/build_public.py`, released pieces only): the printable
  broadside (`tools/broadside.py`, [docs/broadside.md](docs/broadside.md)), the Cite control's
  data (`tools/cite.py`, [docs/cite.md](docs/cite.md)), short links and the link-in-bio index
  (`tools/short_links.py`, [docs/short-links.md](docs/short-links.md)) and share cards
  (`tools/share_cards.py`, [docs/share.md](docs/share.md)).
- **Studio.** The **Verify** tab (`studio/verify-flow.mjs`, [docs/verify-flow.md](docs/verify-flow.md))
  walks the lines still to verify, one at a time, and records the same review documents as the
  Review tab. `studio-cf/backup.py` writes one dated, checksummed backup file of every collection
  and restores it exactly (operator steps in [docs/release-daily.md](docs/release-daily.md)). The
  **Waiting** tab reads `studio/data/waiting.json`, built by `tools/author_waiting.py`
  ([docs/waiting.md](docs/waiting.md)); it is read-only and marks nothing done.
- **Asks roll-up.** [docs/asks.md](docs/asks.md) lists every ask in the chat-record ledgers with
  its state, built by `python3 tools/asks.py` from the snapshot `docs/asks/ledgers.json`.
- **Notebook map.** [docs/notebooks/README.md](docs/notebooks/README.md)
  (`python3 tools/notebook_map.py --write`) shows every page with its pieces, flags, gate result,
  package and release state.

Earlier engineering record: the November 6 integration added the reconstructed canonical source
and deterministic rebuild ([source contract](docs/contracts/canonical-source.md),
[integration record](docs/chats/2026-11-06-integration-closeout.md),
[release/artifact contract](docs/integration/exact-output-and-private-artifacts.md)). Its owner
checks on the hosted studio (deployed save and reload, a second real identity, physical phone
acceptance) remain in #104.

## Running the local gate

GitHub Actions does not run for this repository, so `tools/ci_local.py` is the gate of record.
It needs Python 3.12+, Node 22+ and `wrangler` on PATH (for the studio-cf suites), plus the
Python packages in `requirements.txt` (Pillow, fonttools, brotli, Markdown, numpy, rapidfuzz).

```
python3 tools/bootstrap_env.py     # once per checkout: creates .venv and installs requirements.txt
npm install -g wrangler            # once per machine, if `wrangler` is not on PATH (studio-cf suites)
python3 tools/ci_local.py          # runs check, public-guard, site-addresses, py-tests, node-tests, phone-viewports, speed-budget, studio-cf-py, studio-cf-node, release-gate, fresh-build
```

`ci_local.py` uses `.venv/bin/python` automatically, or `--python PATH`; with required packages
missing it exits 2 and prints the setup command instead of failing deep inside a suite.

In a clean container (no author volume, no Homebrew) the gate still runs:

- The font step uses `VERSFORMS_FONT_PYTHON`. When it is unset and the author's font venv is absent,
  `ci_local.py` points it at the gate's own interpreter (which has fontTools and brotli) and says so
  in a `note:` line. Run outside the gate without a font interpreter, the font tests skip with that reason.
- Wrangler is found via `WRANGLER_BIN`, then `/opt/homebrew/bin/wrangler`, then `PATH`. Without it the
  studio-cf tests that start `wrangler pages dev` skip with the reason and the install command.
- Studio-cf scratch files go to `STUDIO_CF_SCRATCH`, else the author's archive volume when it is
  mounted, else the system temporary directory.
- WebKit and Chrome tests skip when those browsers are not installed.
- The `phone-viewports` suite (`tests/reader-phone-viewports.test.mjs`, issue #315) drives the reader in headless Chrome
  as a touch phone at 360, 390 and 430 px wide, portrait and landscape, with notch and home-bar safe areas.
  It finds Chrome via `CHROME_BIN`, then Playwright's headless shell under `~/.cache/ms-playwright` or
  `/opt/pw-browsers`, then the macOS Chrome app, and skips with that reason when none is present.

The `public-guard` suite (`tools/public_guard.py`, issue #299) fails a change that adds image files
carrying metadata, raw photos, notes or OCR exports, local filesystem paths, text of an unreleased or
flagged piece outside the corpus data folders, or a personal name outside the author's recorded credit;
each failure names the file, the line and the rule. See [docs/facsimile.md](docs/facsimile.md#the-public-content-guard-toolspublic_guardpy).

After the receipt, `ci_local.py` lists every skipped test grouped by the reason it gave, so a pass
with skips states what it did not cover.
`bootstrap_env.py --check` reports what is missing without installing anything. `.venv` is
untracked. `studio-cf/requirements-build.txt` keeps the exact pins for the approved tile build.

### Local-green record

Hosted `check` runs for this repository die in 2 to 4 seconds with zero steps (for example run 43679893533 on `00f0bfc`, run 43665976910 on `e1eaf1a`): nothing executes, so a red hosted check means only that hosted checks cannot start. It is not a code result, and a dead check is not a pass. The local gate of record is `python3 tools/ci_local.py`.

Local-green, fresh clone, Python 3.15.2 venv from `tools/bootstrap_env.py`, Node 26.13.0, `wrangler` on PATH:

| Base SHA | Result |
|---|---|
| `e1eaf1a4f97a51f8b53298aef75441bc79997075` | PASS: check OK; py-tests 407 tests, 1 skipped; node-tests 133 pass; studio-cf-py 68 tests, 1 skipped; studio-cf-node 178 pass |
| `00f0bfc7fbebe3df8ab8f068470eddd02a023f80` | one full run failed in py-tests (a subprocess killed with signal -15 in `test_source_regions`); `--only py-tests` rerun PASS (407 tests, 1 skipped); other suites PASS in the full run |

The SIGTERM failure was not reproduced on rerun; treat it as host-load interference, not a code defect.

## Corrections log

`source/corrections/<piece>.json` is the author's append-only record of corrections to the
transcription; `tools/corrections.py apply` carries it into the canonical source, the reader, the
card measurements, the editions and the search index (`apply --db EXPORT` also rebuilds unposted
facsimile packages; plain `apply` leaves packages as they are), and `report` lists what is out of
date with it. It ships empty. See [docs/corrections.md](docs/corrections.md).

## Discourse track

`tools/discourse.py` builds `site/discourse/`, a separate, permanently labelled section for
machine-generated commentary from declared methods, never on a poem's own page. It ships empty.
See [docs/discourse.md](docs/discourse.md).

## What blocks a release

`tools/release_readiness.mjs` runs the Studio's own publish gates (`studio/publish-compiler.mjs`)
offline against a database export and prints, per piece, which gates fail and the Studio step that
clears each one. See [docs/release-readiness.md](docs/release-readiness.md). It reads only.

## Running the daily facsimile release

[docs/release-daily.md](docs/release-daily.md) is the operator page: where the day's packages are,
the four lighter-gate checks and what each failure means, recording a post, how the queue
advances, holding a page, rebuilding after a card or look change, and how the edition, reel and
audio tracks sit beside it. The command reference is [docs/facsimile.md](docs/facsimile.md).
The [notebook map](docs/notebooks/README.md) (`tools/notebook_map.py --write`) shows every page in
notebook order with its pieces, flags, gate result, package and release state.

## Layout

```
site/                     the merged piece — a static site, deployable as-is
  index.html              page + code (handwriting font embedded as WOFF2)
  data/j.json             pages, line boxes, pieces, version stacks, provenance
  img/p/                  page scans, full (1600 px tall)        123
  img/i/                  page scans, mid (1200 px)               123
  img/m/                  page scans, small (600 px)              123
  img/s/                  2015 two-page spreads (recovered text)    6
  img/a/                  line atlases for the canvas (t0/t1, k0/k1)
  img/h/                  Hand↔Font plates                          3
studio/                   review studio and private workbenches (Cloudflare route below)
  index.html              page + code (v2, with the Release tab)
  data/review.json        pages, pieces, flagged-page list
  data/waiting.json       what waits on the author, baked from the ledgers by tools/author_waiting.py (docs/waiting.md)
  img/thumbs/             thumbnails                              123
                          full scans and spreads are shared from site/img/p, site/img/s
docs/plan.md              project plan, versioned copy of the Project doc
docs/phone-acceptance.md  iPhone checks: emulated (tests/reader-phone.test.mjs) and by hand on a device
claude/                   the claude.ai Project's text documents: plan.md (the Project doc), 12 research reports, 5 PDFs
tools/check.py            integrity check: every referenced file present + checksums
tools/source_foundation.py canonical source, reviews, rebuild, photo staging, backup/restore
source/canonical.json     preserved identities, raw readings, reviews and asset lineage
tools/match_witnesses.py  scores external OCR/Notes candidates into public-safe witness links
tools/build_chronology.py confirmed links + codex order -> Grand Chronology across lanes
tools/export_round1_projection.py metadata-free Round 1 JPEGs with shared-surface isolation
source/witness_links.json generated candidate links (pending_review until author confirmation)
source/chronology.json    generated Grand Chronology (confirmed witnesses only)
source/translations/      contributor translation files, one per version/language/type/translator (README inside)
tools/translations.py     validates them and builds site/data/translations.json (docs/translations.md)
source/corrections/       the author's corrections log, one append-only file per piece (docs/corrections.md)
tools/corrections.py      validates the log, applies it to every surface that shows the text, reports what is stale
tools/studio_files.py     file map for republishing the studio artifact
tools/build_public.py     builds the public site (released pieces only) for 4444J99/versforms
tools/feeds.py            feed.xml (Atom) and sitemap.xml of released pieces, written by every public build (docs/feeds.md)
tools/share_cards.py      share/<vf>/ link-preview pages and 1200x630 card images of released pieces (docs/share.md)
tools/scan_tier.py        content-hashed WebP copies of the scans in a public build, data/scans.json (docs/scan-tier.md)
tools/scan_backup.py      scan inventory (source/scan-inventory.json) and backup-copy verifier, by hash (docs/scan-backup.md)
tools/short_links.py      a short link per released piece (/p001/) and the link-in-bio index links/ (docs/short-links.md)
tools/broadside.py        printable Letter/A4 sheet of each released piece: facsimile, text, card (docs/broadside.md)
tools/cite.py             data/cite.json, what the reader's Cite control cites, for released pieces (docs/cite.md)
release/public.json       the released pieces — the only content that leaves this repository
exports/                  studio database exports, one JSON file per document (rebuild input)
docs/chats/               one plan record per Project chat
manifest/                 SHA-256 of every file in site/ and studio/, one shard per file (docs/manifest.md)
CHANGELOG.md              one entry per tagged version
AGENTS.md                 the repository rules for non-Claude workers; tests/test_agents_md.py checks it carries CLAUDE.md's session-log, standing-rule and daily-release bullets
.github/workflows/        check (every push), pages (deploy site/, manual for now)
```

Every file in `site/` and `studio/` is referenced by one of the two pages; `tools/check.py`
fails if a reference is missing or a file's checksum changed without the manifest being updated.

## Versions

- Every change is a commit; each published state of the site is a tag `vYYYY.MM.DD[.n]`
  with a CHANGELOG entry.
- Poem versions (drafts and revisions behind the newest) live in the data, not in git history:
  `site/data/j.json` → `pieces[].V`. Git history versions the whole piece; the data versions
  each poem.
- New handwritten versions and review edits arrive through the studio, are applied to the data,
  committed, and tagged.

## Run locally

```
cd site && python3 -m http.server 8000      # http://localhost:8000
python3 tools/check.py                      # integrity check
python3 tools/check.py --write              # after an intended change: refresh the manifest/ shards
```

`site/` needs any static file server; it cannot be opened from `file://` because it fetches
`data/j.json`.

## Hosting

**Public site** — the published site lives in the separate `4444J99/versforms` repository and is
deployed there by Cloudflare Pages; only pieces listed in `release/public.json` go to it (see
"Public and private" below and [docs/ecosystem.md](docs/ecosystem.md)).

**Reader in `site/`** — this repository is public, so everything in it is already readable. The
GitHub Pages workflow `.github/workflows/pages.yml` is manual-only and refuses to run without the
typed confirmation `publish-private-site-publicly`; it is not the public site. A custom domain is
added once the name is chosen (`site/CNAME` + DNS).

**Review studio, historical artifact route** — the earlier artifact (`MVognnZQrtRQ6QCMaF7341`) keeps its
reviews, decisions and release records in that artifact's database. The current
Cloudflare route is documented in `studio-cf/README.md`; export each backend's saved
state explicitly. The older artifact publishing command is retained for reference:
`python3 tools/studio_files.py` prints the `files` map (published path → repo path).
Export the database collections (`reviews`, `decisions`, `versions`, `release`, `batches`,
`rconfig`) into the repo before any change to the studio that alters their keys.

## Switching speed

`node tools/measure_switches.mjs` measures every content and arrangement switch on the canvas
(frame gaps, main-thread layouts, worker fallbacks). The same probe, `tools/switch_probe.js`, runs
on a real iPhone from Safari's Web Inspector. Commands, the latest lab numbers and the phone steps
are in [`docs/switch-stutter.md`](docs/switch-stutter.md) (issue #13).

## Load time

The repository by itself does not change load time; where and how the files are served does.
Measured 2026-10-27 by loading `site/` in a phone-sized headless browser: the first view of the
canvas downloads about 2.0 MB in 6 requests.

| Request | Size | Notes |
|---|---|---|
| `index.html` | 225 KB | includes the 40 KB font as base64, re-sent with every page change |
| `site/data/j.json` | 209 KB | fetched with `cache: "no-cache"`, so revalidated on every visit |
| canvas line atlases `k0`, `k1` | 817 + 764 KB | `site/img/a/`, needed for the first view |
| page scans | 4–430 KB each | loaded as they come into view |

Improvements available now that there is a build step (none applied yet):
font as a separate cached `.woff2`; WebP/AVIF scans (typically 25–50% smaller than these JPEGs);
content-hashed file names with long cache lifetimes so repeat visits load from cache; a service
worker for offline reading. GitHub Pages and Cloudflare Pages both serve from a CDN.

## Rebuild path

**Current replacement (November 6, 2026):** `tools/source_foundation.py` implements
the bounded reconstruction described above. Review application keeps originals
and provenance, requires a complete backup before mutation, and is idempotent.
Rebuild writes only data, leaving the accepted reader and Release-tab HTML intact.
Photo staging retains supplied bytes and marks transcription and anchors unavailable
until supplied and reviewed. Source backup and independent restore include every
export collection, including immutable history. See
[verification receipts](docs/verification/t02-source/README.md).

### Historical recovery inventory — November 5, 2026

**Status (checked 2026-11-05): the scripts that turn reviewed data back into published pages
are not in this repository and were not found on the author's machine.** The order below is the
documented one (`docs/plan.md`, "Rebuild order"). It cannot be run from the repository, with a
`--dry-run` or otherwise, until those folders are supplied. They are not recreated here; see
"Not in this repository yet".

| # | Step | Script | Reads | Writes | In repo |
|---|---|---|---|---|---|
| 1 | Back up, then apply the studio's reviews to the transcripts | `review_build/apply_reviews.py` (backs up first, `--dry-run`) | export of `reviews`, `decisions`, `versions`, `release`, `batches`, `rconfig` | transcripts and `archive/data/journal.json` | no |
| 2 | Build the studio data and page | `review_build/build_data.py`, then `review_build/assemble.py` | updated archive | `studio/data/review.json`, `studio/index.html` | no |
| 3 | Build the merged piece | `app_build/build.py`, then `app_build/assemble.py` | updated archive | `site/` (`index.html`, `data/j.json`, images) | no |
| 4 | Check and publish | `python3 tools/check.py` (`--write` after an intended change); `tools/studio_files.py` (studio artifact files map); `tools/build_public.py` (public site) | the repository | the `manifest/` shards; the public build | yes |

New handwritten versions enter before step 1: `app_build/ingest_version.py PHOTO --piece PIECE_ID`
(or `--piece new`) straightens the photo, cleans it and finds line boxes, staged as
needs-transcription; then a transcription; then `--text-file`; then the rebuild. The copyright
deposit generator is `release/copyright/make_deposit.py` (up to 10 piece ids; it refuses
unverified pieces, or gives them a scan-only copy with `--allow-unverified`), rebuilt on 2026-12-01
([docs/copyright-deposit.md](docs/copyright-deposit.md)). `ingest_version.py` is not in the repository;
`tools/source_foundation.py ingest-photo` covers new-version photos.

Constraints any rebuild must keep:

- **The merged piece starts from `site/index.html`** (v4, 2026-10-28 interaction fixes), not from
  the older generator template, which lacks them. Verified 2026-11-05: `site/index.html` is
  byte-identical to artifact `1Pcbgrvp7BqfmcYhzZLEss` version `1793184934-ad80` (230,100 bytes,
  sha256 beginning `7c3e2862`). A step 3 that regenerates `site/index.html` from the old template
  drops v4.
- **The studio starts from `studio/index.html`** (the Release-tab page, version 2 of artifact
  `MVognnZQrtRQ6QCMaF7341`), not from the older `review/index.html`.

Export format (the input to step 1): one JSON file per document at `COLLECTION/DOCID.json`;
empty collections have no folder. The first export is `exports/studio-db-2026-11-05/` (38
reviews; the other five collections empty) and its own `README.md`. Back up the export
directory and every file a script rewrites before running an apply; never apply against the only
copy.

Where the missing folders were looked for on 2026-11-05: by folder name (`app_build`,
`review_build`) and by file name (`ingest_version.py`, `apply_reviews.py`, `make_deposit.py`,
`assemble.py`, `build_data.py`, `ingest_fillin.py`, `pieces.json`, `journal.json`) across the
working drive, Desktop, Documents, Downloads and iCloud Drive. None were found. The Google Drive
and OneDrive folders under `~/Library/CloudStorage` could not be read by the searching agent.
When copies are supplied, add them under `archive/`, `font/` and `tools/` and update this
section: mark each script as in the repository and record a `--dry-run` that was actually run.
`ingest_fillin.py` has since been rebuilt as `tools/fillin_font.py` (photographs of the filled-in
`claude/fillin_sheet.pdf` to a separate test font; [docs/font-fillin.md](docs/font-fillin.md)).

## Not in this repository yet

The first build sessions' working folders — transcripts, `archive/` (journal.json, pieces.json,
manifest of originals), `font/` (OTF/WOFF2 sources, fill-in sheet), and the build/ingest scripts
(`app_build/`, `review_build/`, the original `release/copyright/make_deposit.py`) — were not preserved in
retrievable form. This repository was seeded from the published outputs of the two artifacts on
2026-10-27. If copies exist on the author's machine they belong in `archive/`, `font/`
and `tools/`; otherwise the tooling is rebuilt here against `site/data/j.json`.

Rebuilt so far:

- **Archive bundle** — `python3 tools/archive_bundle.py build` writes the bundle to the
  git-ignored `archive-bundle/` folder from `source/canonical.json`, `studio/data/review.json` and
  the page images: one plain-text and one Markdown file per page, the whole notebook in one file of
  each, `journal.json` (pages, blocks and lines in notebook order; every piece with its draft group),
  `flagged.json` (the 32 visibility-flagged pages), copies of the page images and the 2015 spreads,
  and `MANIFEST.sha256`. Author corrections from the studio replace the transcribed text and are
  marked; the writing recovered from the spreads on the 8 cut-off pages is marked as such.
  `python3 tools/archive_bundle.py verify` checks a bundle against its manifest. The bundle carries
  unpublished line text: it is never written under a published folder and is not committed. The
  SHA-256 of the 2015 originals cannot be recomputed here: those files are not in this repository;
  the manifest covers the preserved page images instead.

## Rights

All poems, journal pages, handwriting and the handwriting font: © Anthony James Padavano.
All rights reserved. No license is granted for reuse, redistribution or model training.
Quoted reading notes in the journal belong to their authors and are recorded by source only.

## Public and private

This repository is **public by design**. Privacy is enforced by separation, not by hiding the
repository:

- **`4444J99/tool-notes-docs-capture`** (private) is the only place with device-level capture:
  Photos via `osxphotos`, Notes via `osascript -l JavaScript` against `Application("Notes")`
  (skipping password-protected notes), and OCR via the native Vision framework. None of that
  code, or any raw Photos/Notes dump, is in this repository.
- **`/Volumes/Archive4T/Media/intake/versforms-witnesses/`** (outside every git repository)
  holds unmodified photo originals, `photo_witnesses.json`, `ios_notes.json`, `ocr_cache.json`
  and verbose review reports.
- **`source/witness_links.json` and `source/chronology.json`** in this repository contain only
  public-safe metadata: witness IDs/UUIDs, SHA-256 digests, timestamps, camera model, scores,
  statuses and piece IDs. Raw note text, raw OCR text, private titles/folders and `local_path`
  never cross into them.

Every related `4444J99` repository and its actual seam with this one (wired, contract or none) is in
[docs/ecosystem.md](docs/ecosystem.md). Of the repositories above, `4444J99/versforms` (out) and
`4444J99/tool-notes-docs-capture` (in, private) are wired; `4444J99/linguistic-atomization-framework`
has a contract here (`tools/linguistic_packet.py`) and no wired side yet.

The published site lives in **`4444J99/versforms`** and is deployed by Cloudflare Pages. Only
pieces listed in `release/public.json` go there:

```
python3 tools/build_public.py ../versforms/site     # then commit and push versforms
```

The same build writes `feed.xml` (Atom) and `sitemap.xml` listing the released pieces with their
reader addresses, release dates and catalogue cards ([docs/feeds.md](docs/feeds.md)), a short
link per released piece (`/p001/`, opening it in the reader) and `links/`, one page listing the
released pieces newest first for the account's profile link ([docs/short-links.md](docs/short-links.md)).
It also writes `share/<vf>/index.html` and `share/<vf>.png` for each released piece. These are
Open Graph and Twitter tags and a 1200 x 630 image of the piece's catalogue card, so a pasted share
address unfurls ([docs/share.md](docs/share.md)).
It writes `data/cite.json` as well. The reader's Cite control reads it to give a copyable
reference (prose and BibLaTeX) for a released version, or for a line or sub-word span of one
([docs/cite.md](docs/cite.md)).

The build copies only the pages those pieces sit on, a fresh atlas holding only those pages,
and data for those pieces. Other pieces' text on a shared page is withheld, but the page scan
shows the whole page; the build lists such pages. With an empty list the public site is blank
paper.
