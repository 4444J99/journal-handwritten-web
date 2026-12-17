# Daily facsimile release: operator page

Technical document. It contains no editorial content. Issue #257.

One page for whoever runs the daily facsimile release. The reference for every command and file
named here is [`docs/facsimile.md`](facsimile.md); the author's decisions behind it are in
[`docs/decisions.md`](decisions.md) and issue #207 (release means the facsimile, on a lighter
gate, in notebook order from `diary1`, one to two a day).

Nothing here posts anything. The tools build packages and record what the author says was
posted; the post itself is made by the author. No step changes `release/public.json` or
`exports/`, confirms or corrects a line, or sorts a piece.

## The one command

```
python3 studio-cf/export_db.py --from-json D1_DUMP.json --out EXPORT_DIR   # a current Studio export
python3 tools/release_day.py --preflight --db EXPORT_DIR --out-root POSTS # step 0: all prerequisites, no writes
python3 tools/release_day.py --db EXPORT_DIR --out-root POSTS              # dry run: what would change
python3 tools/release_day.py --db EXPORT_DIR --out-root POSTS --write --record   # do it; then the printed git add
```

`tools/release_day.py [--today D] [--per-day N] --db EXPORT [--out-root POSTS] [--write]` (issue
#415) runs the steps below in their order, so none is skipped or done out of turn:

1. the posted sweep (`facsimile_post.py posted --out-root POSTS`);
2. the queue for today (`queue --start D --per-day N --count 16 --db EXPORT --out-root POSTS
   --json POSTS/queue-D.json`). Without `--db` the gate cannot pass: the step is not run,
   nothing is slated, and the run exits 2;
3. when step 1 changed `posted.json`: `build_edition.py`, `search_index.py` (the reader's search
   index of posted cards) and `notebook_map.py`, `--check` then `--write`. Otherwise all three are
   only checked, and a stale one is reported as failing;
   After a run that changed `posted.json`, also run `python3 tools/launch_status.py --write` (the
   launch status page, `docs/launch-status.md`, shows days since the last post and the gate compares it).
4. the posting log check (`facsimile_post.py check --out-root POSTS --per-day N`);
5. the hand-off batch check (`facsimile_batch.py check`) for each `POSTS/batch-*` folder;
6. the queue runway (`queue_runway.py`, see [Runway](#runway)): how many days of ready posts are
   left. It needs `--db`, is report only, and a LOW runway does not change the exit code.

It is a dry run by default: nothing in the repository or under `POSTS` is written. The sweep runs
on a scratch copy of `posted.json`, the queue builds into a scratch copy of `POSTS`, and the
edition, search index and map are built into scratch folders and compared with the files on disk; each step
prints what it would change. With `--write` the steps that write files do so, and the run ends
with the exact `git add` list (preceded by `python3 tools/check.py --write && python3
tools/check.py` when a file under `site/` changed). It never commits. Steps 4 and 5 are read-only
and in a dry run read the folders as they are before the run.

`--per-day` is 1, 2 or 3 (default 2; anything else exits 64); `--today` defaults to the date in
America/New_York; `--out-root` defaults to `release/posts/`. The run ends with a summary. Example output: the `held` line and the `(held)` runway note show a flagged
page for which the Studio records a hold; under the author's standing ruling
(`release/facsimile/rulings.json`) no page is held otherwise.

```
summary
  recorded       1
    vf-NNNN  PAGE  YYYY-MM-DD
  slated today   2
    vf-NNNN  PAGE  POSTS/YYYY-MM-DD/vf-NNNN
  held           N
    vf-NNNN  PAGE  flagged page, held until the author rules on it
  runway         N ready, A/B/C days at 1/2/3 a day (pace P: D); first block vf-NNNN PAGE after M ready (held)
  failing        0
  check.py --write  needed (files under site/ changed)
```

Exit 0 when every step passed, 2 when one failed or the run had no export, 64 on a usage error.

### The summary as JSON (`--json`)

`--json PATH` (issue #521) also writes the printed summary as JSON, so the unattended worker decides
from data and not from the text block: whether to commit `release/facsimile/posted.json` (the
`git_add` list is the printed `git add` list, in order) and whether to notify the owner (`failing`
is not empty, or `exit_code` is not 0). Fields: `recorded` (`id`, `page`, `date`), `slated_today`
(`id`, `page`, `dir`), `held` (`id`, `page`, `reason`), `failing` (`step`, `message`; the printed
line is `step: message`), `runway` (the printed runway line, or null without `--db`),
`check_py_write_needed`, `git_add`, `exit_code`, and `day`, `pace` and `write`. The schema is
`schemas/release-day-summary.schema.json`. `PATH` `-` writes the JSON to stdout and sends the printed
text to stderr; otherwise the printed output is byte for byte what it is without `--json`.
`exit_code` is 0 (every step passed) or 2 (a step failed, or no export so nothing was slated). A
usage error (a bad pace or day, a `--json` folder that does not exist) exits 64 before the run and
writes no JSON. If the folder exists but the file cannot be written, the run has already finished
(with `--write`, its files are written) and the run exits 64 afterwards, so 64 does not prove nothing
changed: check `git status`. The file carries ids, pages, dates,
paths and messages only, no poem text.
Like the steps it runs, it posts nothing, edits no package, and never changes
`release/public.json` or `exports/` or confirms a line. Tests: `tests/test_release_day.py`.

### The day's session record (`--record`)

`--record` (issue #501) also writes the run's session record, `docs/chats/D-release-day-run.md`,
in the format of the other records (Produced, Author decisions, Plan / next steps, Status), and
its row in the table of `docs/chats/README.md` (newest first), and adds both to the `git add`
list. Without `--write` it prints the record and the row instead. What it says comes from the
run's summary only: ids, pages, dates, repository paths and folders named under `POSTS`; no local
path, no poem text, and a held page's reason by kind (a copied passage's source is not named).
"Author decisions" always reads "None stated in this session": the tool states nothing on the
author's behalf; if the author said something during the run, the operator adds it by hand.

- A rerun on the same day rewrites that one record and its one row, never a second; a rerun with
  the same result writes nothing (same bytes, no new modification time).
- A later run the same day keeps what an earlier one recorded (pages and files, in the record's
  `carried` comment line): the second run finds nothing new in the posted sweep, but its record
  and its `git add` list still name the page and `posted.json`.
- Lines the operator adds by hand (a Studio export, an audit result) go between
  `<!-- operator lines -->` and `<!-- /operator lines -->` inside Produced; a rerun keeps them.
- A record for the day that `--record` did not write (it lacks the tool's marker line) is left as
  it is, row included, and the run says so.
- A `docs/chats/README.md` with no table refuses the record and fails the run (exit 2).

## The daily run, step by step (reference)

What `tools/release_day.py` runs, for doing a single step by hand or reading what it does:

```
# 0. Verify the clean checkout, posting record, next package, platform limits, runway and free output folder
python3 tools/release_day.py --preflight --db EXPORT_DIR --out-root POSTS
#    A current Studio export is needed for the facsimile gate
python3 studio-cf/export_db.py --from-json D1_DUMP.json --out EXPORT_DIR

# 1. Record what went up since the last run
python3 tools/facsimile_post.py posted --out-root POSTS                    # sweep POSTED markers
python3 tools/facsimile_post.py posted --page diary1 --date 2026-12-01     # or: the author's word
#    optional: keep the caption exactly as it went up, then see which live captions are out of date
python3 tools/facsimile_post.py posted --page diary1 --date 2026-12-01 --caption-file AS_POSTED.txt
python3 tools/facsimile_post.py drift --db EXPORT_DIR                     # report only; nothing is rebuilt

# 2. Rebuild the queue from today
python3 tools/facsimile_post.py queue --start TODAY --per-day 2 --count 16 \
    --db EXPORT_DIR --out-root POSTS --json POSTS/queue-TODAY.json

# 3. Every run: check the edition cards, the search index and the notebook map, and refresh any that is
#    stale (after step 1 changed release/facsimile/posted.json, they are). set -e stops at a refused build.
set -e
python3 tools/build_edition.py --check || python3 tools/build_edition.py --write
python3 tools/search_index.py --check || python3 tools/search_index.py --write
python3 tools/notebook_map.py --check || python3 tools/notebook_map.py --write
python3 tools/check.py --write
python3 tools/check.py
git add release/facsimile/posted.json site/edition site/data/search.json docs/notebooks manifest && git commit
```

The edition's hidden catalogue card takes `entered` and `rev.date` from `posted.json`, so recording
a page that is in an edition changes that edition page (`docs/edition.md`). When `--check` exits 0
nothing under `site/` changed and `check.py --write` leaves the shards as they are.

The [notebook map](notebooks/README.md) (`docs/notebooks/`) lists every page of the notebook in
notebook order with its pieces, flags, gate result, package and release state; its `released`
column reads `posted.json`, so it changes with step 1 as well. See "The notebook map" below.

`POSTS` defaults to `release/posts/` (git-ignored). A folder outside the repository works the
same way; use the same `--out-root` for `posted` and `queue`. `TODAY` is the date in
America/New_York, written `YYYY-MM-DD`. `--per-day` is 1, 2 or 3 (the author's pace; 3 is one set of three, #253; anything else
is refused with exit 64).

## Where today's packages are

`POSTS/<date>/vf-NNNN/`, one folder per slated page. The first `--per-day` lines that `queue`
prints are today's (example output; the two `skip` lines show pages for which the Studio records a
hold, `diary2` as `quoted-diary2` = `hold` and `diary4a` as `vis-diary4a` = `private`):

```
2026-12-01  vf-0001  diary1  POSTS/2026-12-01/vf-0001
skip  vf-0002  diary2  copied passage, held until the author clears it (SOURCE)
skip  vf-0007  diary4a  flagged page, held until the author rules on it
retired  POSTS/2026-11-30/vf-0001 -> POSTS/_superseded/2026-12-01/2026-11-30/vf-0001
```

`--json` writes the same as `slots`, `skipped`, `posted` and `retired`. Each folder holds the
one slide `vf-NNNN_01.jpg` (the full page on mid grey, 1080 x 1350; #253), `caption.txt` (opening
line, card, five tags), `alt.txt`, `tags.txt`, `card.json`,
`gate.txt`, `limits.txt` and `manifest.json`. `vf-NNNN` is the page's permanent id (`site/data/ids.json`).

Before handing a package over, open `gate.txt`: four lines, all `PASS`; and `limits.txt`: seven
lines, all `PASS` (Instagram's limits: 1080 x 1350 slides, never above the scan's true size,
caption at most 2,200 characters, at most 5 hashtags and 10 slides, alt text of at most 100
characters for every slide, no file metadata; see `docs/facsimile.md`, "Platform limits"). `queue` only slates passing pages, but a
package built by hand with `page` may fail; `page` exits 2 then and prints each failing limit as
`limits FAIL  <check>: <detail>`. To re-check a package already built:
`python3 tools/facsimile_post.py limits POSTS/<date>/vf-NNNN`. A failing limit means the build or
its inputs changed: rebuild; never edit a package file by hand.

## The four lighter-gate checks

Implemented in `tools/facsimile_gate.py`; the report line reads
`N name PASS|FAIL  detail`. A failing page is skipped by `queue` (its folder stays, with the
failing `gate.txt`) and the next page in notebook order takes its slot.

| # | Check | A FAIL means | What clears it |
|---|---|---|---|
| 1 | `exposure` | `no Studio export given (--db)`: the run had no export. `whole two-page spread`: the page's scan is a spread, not a page crop, so the facing page would show. `identical to another page's scan`: the scan file is byte-identical to another page's. `withheld in the Studio sort`: a piece on the page is in Reserve, Archive or an unreadable pool. | Re-run with `--db`. A spread or duplicate scan is a source-data fault: report it, do not edit the image. A Studio sort is the author's; do not change it. |
| 2 | `people` | `the author marked this page private`: Studio decision `vis-<page>` is `private`. `a visibility-flagged page with no 'public' decision`: the page is flagged in `studio/data/review.json`, and neither a Studio choice nor the standing ruling (`release/facsimile/rulings.json`) gives `public`: the Studio records another choice for the page or its spread card, or there is no rulings file. A record check, not a visual one. | Only the author: the Studio decision `vis-<page>` = `public`. |
| 3 | `metadata` | A slide carries Exif/XMP (APP1), ICC (APP2), IPTC (APP13), another APPn segment or a comment, or is not a readable JPEG. The tool writes none, so a FAIL means a file was changed after the build or the build environment differs. | Rebuild the package; never post the failing file. |
| 4 | `caption` | `caption is not the card text` (the caption was edited, or `card.json`/`tags.txt` changed after the build); `'written' is not a year range or an estimate` or `'written.basis' is missing` (a set value in `release/facsimile/set-C.json`); more than five tags; `#versforms`; a URL; over 2,200 characters. | Rebuild. A `written` or tag problem is in `set-C.json`, which records the author's set values; report it rather than editing it. |

A package already built can be re-checked without rebuilding: `python3 tools/public_audit.py
--db EXPORT_DIR --posts POSTS --out OUTSIDE_REPO/public-audit.txt` compares every file with its
`manifest.json`, the card with its schema, and requires four `PASS` lines in `gate.txt` and every limit `PASS` in `limits.txt`
(exit 2 on findings). `_superseded/` is skipped.

## The posting record is checked

`release/facsimile/posted.json` is the only record of what has been posted publicly (issue #557;
schema `docs/schemas/posted-v1.schema.json`). `tools/release_day.py` validates it before step 1 and
again on what the sweep would leave; on any finding it prints each one to stderr, exits 64 and (with
`--write`) puts the file back as it was. `python3 tools/check.py` runs the same validation in the
`posting-log` check. Refused: text that is not JSON, a duplicate key (a page entered twice), an
unknown top-level key, a page not in the notebook order, a day that is not a real date or is after
today (a piece not yet released), changes out of sequence, the same change written twice, and a
malformed fingerprint. Every reader of the file refuses a corrupt or duplicate-key file instead of reading part of it.
A day after today (the real New York date, whatever `--today` says, so a rehearsal with a past `--today` still refuses a piece not yet released) is refused by the daily run, the check and the `POSTED` sweep (a marker dated after today is not recorded). A refused run changes nothing: fix the file (`git diff release/facsimile/posted.json`) and run again.

## Recording a post

A page counts as posted when `release/facsimile/posted.json` names it, or when its package folder
holds a file named `POSTED`. Either is enough for `queue` to move past it.

Use `posted_ranges` for a confirmed historical posting whose exact day is unknown. Each entry has
inclusive `start` and `end` days. The queue skips these pages, and the posting log records each
range without occupying a dated slot. If an exact day is later confirmed within the range, record
it with `posted --page P --date D`.

- After posting, create `POSTS/<date>/vf-NNNN/POSTED`, ideally containing the posting date as
  `YYYY-MM-DD`. Without that text the file's own date (America/New_York) is used.
- `posted --out-root POSTS` copies every marker (including those in `_superseded/`) into
  `posted.json`. `posted --page P --date D` records one page on the author's word or the date its
  post shows on the public feed (author's rule, 2026-12-15); the page must be in the notebook order and the date a real `YYYY-MM-DD`.
- Existing entries are never overwritten. A wrong posting date is corrected with
  `redate --page P --was D0 --date D`, on the author's word only; it appends a dated record and
  leaves the entry as it was (`docs/facsimile.md`, "Withdrawing, re-posting and correcting a date").
- The sweep also keeps each marked package's caption (sha256 and card fields). For a post recorded
  on the author's word, `--caption-file` keeps the caption the author supplies, exactly as it went
  up; never reconstruct one. `drift` then lists, per posted page, the card fields that changed since
  (or `no as-posted caption recorded`). It changes nothing; whether to edit a live caption is the
  author's call (`docs/facsimile.md`, "What went up, and drift since").
- `posted.json` is the record that survives the container; package folders do not. Commit it
  after every run that added to it (`tools/check.py` before committing).

## How the queue advances

`queue` walks `source/canonical.json` `order.pages` from the start and, for each page:

1. posted (in `posted.json` or a `POSTED` marker): passed over;
2. visibility-flagged in `studio/data/review.json` and without a `public` decision: skipped,
   `held until the author rules on it`;
3. holding a copied passage (`[[quoted passage: SOURCE; ..]]` in its transcription) and without a
   `quoted-<page>` decision of `post` (#409): skipped,
   `copied passage, held until the author clears it (SOURCE · ...)`;
4. otherwise built for the current day; a failing gate is skipped with the failing checks;
5. a passing page takes the next slot; after `--per-day` slots the day moves on.

The author's standing ruling (`release/facsimile/rulings.json`) gives `public` and `post` for every
such page, with or without `--db`, wherever the export records no choice. A choice the Studio records
for a page, including on its spread card `vis-<page>-spread`, wins, so steps 2 and 3 hold only such
pages (or every flagged and copied-passage page if the rulings file is absent).

It stops after `--count` slots. Nothing posted means nothing moves: the same pages are slated again
from the new `--start`, so the schedule slips a day at a time. The unposted folders the new run no
longer slates (an earlier date for the same page, or past the new count) move intact to
`POSTS/_superseded/<start>/`, so each page has one dated folder. A folder holding `POSTED`, one
for a page in `posted.json`, or one the tool did not build is never moved; an existing archive
is never overwritten (a repeat becomes `vf-NNNN-2`).

## Runway

How many days of posts are left before the queue stalls (issue #520). The daily run can reach a
blocked page without anyone seeing it coming; the runway shows that days ahead.

```
python3 tools/queue_runway.py --db EXPORT --per-day N [--warn-days D] [--out-root POSTS] [--json]
```

It walks the notebook order over every page not yet posted, as `queue` does, but over all of them
rather than the next `--count`. A page is ready when it is not held, its package builds, and the
lighter gate and the platform limits pass; otherwise it is blocked, with its reason: a flagged page or
a copied passage held by a Studio record (`held`), a failing gate check (`gate`), a missing Studio
verification (`verification`, the exposure check), failing platform limits (`limits`) or a refused
build (`refused`). Packages are built in a scratch folder that is removed afterwards: nothing in the
repository or under `POSTS` is written, and no cadence is decided (cadence is "Left open" 7 in
[`decisions.md`](decisions.md)).

It prints:

- `ready`: the count of ready pages, and `days covered` at 1, 2 and 3 a day (a short last day counts);
- `before block`: how many ready pages come before the first blocked page in notebook order, and the
  days they cover, and `first block`: that page with its reason;
- `blocked`: every blocked page with its reason (ids, pages and reasons only, no poem text);
- `runway`: `ok`, or `LOW` when the days left at `--per-day` (1 to 3) are below `--warn-days`
  (default 5).

`--json` prints the same as one JSON document (`ready`, `days`, `ready_before_first_block`,
`first_block`, `blocked`, `low`, ...). Exit 0 normally, 3 when LOW, 64 on a usage error (a bad pace,
day or threshold, or no `--db`: without the export the lighter gate cannot pass). `release_day.py`
prints the same count as step 6 and as the `runway` line of its summary, at the default threshold.
Tests: `tests/test_queue_runway.py`.

### Daily runway alert

`.github/workflows/queue-runway.yml` runs the report every day at 10:37 UTC with a two-page daily
pace and the default five-day warning threshold. GitHub runners cannot read the private, current
Studio database or the operator's `POSTS` folder. The workflow is pinned to the partial snapshot
`exports/studio-db-delta-2026-11-14` together with the committed posting record. That snapshot has
only the changed decisions, release and version documents described in its README; it is not a
complete or live Studio backup. This is a committed-state alert, not a claim about uncommitted
Studio changes. The workflow test fails when a newer committed `studio-db` or `studio-db-delta`
export exists, requiring the pin and this description to be reviewed together.

When the result is LOW, the workflow opens or updates the single issue `Posting runway low`; its
body contains only counts, days, ids, pages and gate reasons. An OK result closes that issue. If
the committed export is missing or cannot be read, an existing alert reports `cannot assess`, but
that state does not open a new low-runway issue. The workflow succeeds, so a known alert shows the
loss of assessment without presenting a failed calculation as a low runway. A later OK assessment
closes it. Tests exercise LOW and missing-input command results through the public-safe body builder,
as well as the OK formatter, in `tests/test_queue_runway_workflow.py`.

The same workflow also runs `tools/posting_gap.py`. It reads only
`release/facsimile/posted.json` and compares the newest recorded posting date with the current
America/New_York date. The committed threshold is
`release/facsimile/posting-gap-days.txt` (currently 3 whole days). A gap alerts only when it is
greater than that number, so a post three days ago remains within a three-day threshold. With no
recorded post, or after the threshold is exceeded, the workflow opens or updates the one issue
named `Posting gap`; a newly recorded post that brings the gap within the threshold closes it.
This is report-only: the workflow neither posts nor edits `posted.json`. Fixed-date offline
coverage, including the recovery lifecycle, is in `tests/test_posting_gap.py`.

## After a gap

When `Posting gap` is open, or any days passed without a post, print the plan after the posted sweep
(`facsimile_post.py posted --out-root POSTS`, step 1 below) and before the rest of the daily run (issue
#759). A `POSTED` marker not yet swept into `posted.json` takes its page out of the queue but does not
count toward the gap, so an early plan overstates it. The plan posts nothing, builds into a scratch folder only and never writes
`release/facsimile/posted.json` or `release/public.json`:

```
python3 tools/catch_up.py --db EXPORT_DIR --out-root POSTS [--per-day N] [--days D] [--today D] [--json]
python3 tools/release_day.py --catch-up --db EXPORT_DIR --out-root POSTS [--json PATH]   # the same plan
```

It reads `posted.json` and the gap threshold (`posting-gap-days.txt`, as `tools/posting_gap.py` does) and
prints, in notebook order:

- the gap: the newest recorded post, the whole days since it, GAP or OK against the threshold, and the days
  missed (after the newest post, before today);
- the packages ready that pass the lighter gate and the platform limits, placed one to two a day (`--per-day`,
  default 2; the author's rule, #207) over the next `--days` days (default 7). A post already recorded
  today takes one of today's places;
- for each ready package two commands from this page: the one that builds it (`facsimile_post.py page`)
  and the one that records it (`facsimile_post.py posted`), to be run only after the author says it went up,
  with the day it went up. The plan runs neither;
- every package held, with its reason: a flagged page or a copied passage held by a Studio record, a failing gate check or
  platform limit, a missing Studio verification, a refused build, or (at `--per-day 3`) a set of three
  not finished (counting the day's posts already recorded, so a set begun today is finished by today's
  remaining places or held whole), which waits until the set can be completed;
- whether the runway is exhausted: fewer ready packages than places in the window.

The record is required: a missing or malformed `posted.json`, or a newest post later than `--today`, is
refused (exit 64) rather than guessed. Dates are America/New_York calendar dates. The output is a function
of its inputs, so a rerun is identical; it names ids, pages, dates and reasons only. Tests:
`tests/test_catch_up.py`.

## Holding or skipping a page

There is no hold list or skip flag in the tool. A page leaves the queue only by one of the
records the gate reads, all of them the author's:

| To | Record | Effect |
|---|---|---|
| Hold one page | Studio decision `vis-<page>` = `private` | `people` fails; `queue` skips it every run until the decision changes |
| Release a flagged page the Studio holds | Studio decision `vis-<page>` = `public` | `people` passes; the page is slated in its notebook place |
| Hold a page holding a copied passage | Studio decision `quoted-<page>` = `hold` (Decisions → "Pages with copied passages") | `queue` skips it until the decision changes |
| Release a page holding a copied passage that the Studio holds | Studio decision `quoted-<page>` = `post` (same place) | the hold lifts; the page is slated in its notebook place (read with `--db`) |
| Hold a page because of a piece on it | The piece's Studio sort (Reserve or Archive) | `exposure` fails |
| Mark a page done out of order | `posted --page P --date D` | Passed over; only when the author did post it |
| Record that the author took a posted page down | `withdraw --page P --date D [--reason TEXT]` | Stays passed over; it leaves the reader's facsimile index and the search index; the reason is the author's words or none |
| Record that the author put it up again | `repost --page P --date D` | Passed over as posted; the re-post takes a place on day D |

The author ruled (2026-12-01, confirmed 2026-12-14) that the 32 flagged pages are posted
(`release/facsimile/rulings.json`). Whether any is removed from the public repository is still open
(issue #207). `tools/flagged_review.py sheet` builds
the review sheet, and `tools/flagged_review.py apply CHOICES.json --db EXPORT`
turns his saved choices into a Studio import pack and a removal plan, as a dry run unless
`--write` (see `docs/facsimile.md`, "Carrying the choices into the Studio"). Do not record a page
as posted to skip it: `posted.json` is a record of what was posted. Every change above appears
in the next export and takes effect on the next `queue` run.

The same ruling covers the pages holding copied passages: each is posted unless the Studio records
another choice for it (before the ruling they were held for his review: 2026-10-26, #253).
`python3 tools/facsimile_post.py quoted --db EXPORT` lists them
in notebook order with the sources named (never the copied words), whether each is also flagged, and
his decision. A choice for one page is his act in the Studio.

## Rebuilding after the card or look changes

Packages are deterministic: the same inputs, `--date` and Pillow version give the same bytes.
When the card (`tools/card_fields.py`, `facsimile_post.build_card` and `CARD_FIELDS`,
`release/facsimile/set-C.json`, `weather-cache.json`, `source/chronology.json`) or the look
(treatment 9 constants in `tools/facsimile_post.py`, `tools/fonts/`) changes:

1. Land the change on `main` with its tests (`tests/test_facsimile_post.py`,
   `tests/test_card_fields.py`) and the gate below.
2. Run `posted --out-root POSTS` first, so every post made so far is protected.
3. Rebuild the queue in place:

   ```
   python3 tools/facsimile_post.py queue --rebuild-queue --db EXPORT_DIR --out-root POSTS --json POSTS/rebuild.json
   ```

   Every unposted package at `POSTS/<date>/vf-NNNN/` is rebuilt in its own folder, with the page and
   date its `manifest.json` names. Output lines: `rebuilt  <date>  <id>  <page>  gate pass|fail
   <dir>`; `posted, untouched  <page>  <dir>`; `left  <dir>  <reason>` for a folder whose manifest
   names no known page and date. `_superseded/` is not touched.
4. If any line says `gate fail`, the change made a slated page fail: run `queue --start TODAY`
   (same `--db`, `--out-root`) so the failing page is skipped and the slots re-filled, and find out
   why before the next post.
5. Run `public_audit.py --posts POSTS` to confirm every package matches its manifest and schema.
6. A look or card change also changes the card beneath each edition page:
   `build_edition.py --check`, then `--write` and `check.py --write` if it differs.

A posted package is never rebuilt, cleaned or moved, so it keeps the card and look it went out
with. To check one after the fact, build it again with `page P --date D --db EXPORT_DIR --out
NEW_DIR` (a new folder) and compare it byte for byte with the original.

## The notebook map

[`docs/notebooks/`](notebooks/README.md): an index and one page per notebook (today one, set `C`),
each page of the notebook in notebook order with its permanent id, the pieces on it, its
visibility flags, the lighter-gate result as far as the repository knows it, whether it has a
facsimile package and whether it is released. Built by one command from the repository's own
records; no poem text, no new images (a released page links the reader's own small scan).

```
python3 tools/notebook_map.py                          # counts per notebook
python3 tools/notebook_map.py --write                  # rewrite docs/notebooks/
python3 tools/notebook_map.py --check                  # exit 1 when docs/notebooks/ is stale
python3 tools/notebook_map.py --out DIR --posts POSTS  # a local copy that reads the built packages
```

The committed map's `gate` column holds the record checks that need no Studio export and no
package (`exposure` from the scan and the reader's pools, `people` from the flag list and the standing
ruling; the reader's facsimile index applies no ruling); `package` is `yes` for the pages in
`site/data/cards.json`. The `--posts` copy instead reads each page's newest dated package folder:
its four-line `gate.txt` and its date, and a `POSTED` marker not yet recorded. It must be written
outside `docs/notebooks/` (exit 64 otherwise), since package folders are local state.
`tools/check.py` fails (`notebook map:` line) when the committed map is stale; run `--write`
after any change to the records it reads (the order, flags, pools, posted list or release list).
Tests: `tests/test_notebook_map.py`.

## The other tracks

| Track | Tool | Gate | Relation to the daily facsimile |
|---|---|---|---|
| Typeset edition | `tools/build_edition.py` (`site/edition/`), `docs/edition.md` | Every line author-reviewed and current, no unresolved marks, reader pool `series` or unsorted | Separate. Line verification and copyright filing gate the edition, never a facsimile. |
| Posting a poem to the public site | `tools/post_poem.py`, `docs/posting.md` | Per-line verified gate, Studio release sort, `release/public.json` | Separate; it opens a pull request on the public repository and never merges. |
| Reel options | `tools/media_options.py`, `docs/media-options.md` | None: option sheets, nothing chosen | Rendered outside the repository; never holds a facsimile post. |
| Audio and MIDI | `tools/poem_audio.py`, `docs/audio/poem-audio.md` | None: options from the page's measurements | Built from measurements only; never holds a facsimile post. |

For an Edition post, keep the public clone available to `post_poem.py`: immediately before it
replaces `site/`, the live-piece drop guard compares the clone's current `site/data/j.json` with
the new build. Exit 2 names any live piece that would disappear. Stop and leave the release list
to the author; use `--withdraw PIECE` only when the author has explicitly approved that removal.
`python3 tools/build_public.py OUT_DIR --against PUBLIC_CLONE` is the non-failing preview report.

The facsimile queue reads none of their outputs. Of these tools only `build_edition.py` reads
`posted.json` (for the card dates under each edition page; see step 3 of the daily run); the
notebook map reads it too (its `released` column).

## The profile text

The account's Name, Bio and Links are the author's to write (#253). Before he pastes them,
`python3 tools/profile_check.py` checks `release/profile/profile.json` (made from
`release/profile/profile.template.json`) against Instagram's limits and the public-content guard; it
never writes or suggests wording. See [`docs/profile.md`](profile.md).

## Backing up and restoring the Studio

Everything the author has entered in the Studio is in one dated file: line verifications and
corrections (`reviews`), sort decisions (`decisions`, `release`, `batches`, `rconfig`), versions,
notes, contributions, artifacts, publish records, parts and composites. Photos kept in R2 are not
documents and are not in the file. The tool is `studio-cf/backup.py` (issue #317); it never talks
to Cloudflare and never overwrites a file or directory.

```
# Back up: download the Studio's documents, then write versforms-studio-backup-YYYY-MM-DD.json
wrangler d1 execute studio-documents-prod --remote --json \
    --command "SELECT collection, id, data FROM vf_docs ORDER BY collection, id" > D1_DUMP.json
python3 studio-cf/backup.py export --from-json D1_DUMP.json --out-dir BACKUPS

# Restore: check the file, then restore it exactly
python3 studio-cf/backup.py restore BACKUPS/versforms-studio-backup-YYYY-MM-DD.json --check
python3 studio-cf/backup.py restore BACKUPS/versforms-studio-backup-YYYY-MM-DD.json --out EXPORT_DIR
python3 studio-cf/backup.py restore BACKUPS/versforms-studio-backup-YYYY-MM-DD.json --sql-out restore.sql --remote
```

- `export` also reads a per-document export (`--dir EXPORT_DIR`) or a local D1 simulation
  (`--local PERSIST_DIR`). The date is today in America/New_York unless `--date` is given; the
  same documents and date always give the same bytes. `BACKUPS` should be outside the repository:
  the file holds unreleased text.
- `restore --out` writes the per-document layout `export_db.py` writes, byte for byte, so the
  result is also a Studio export for `--db EXPORT_DIR` in the daily run. `--sql-out` writes the
  import SQL (`studio-cf/import_export.py`'s statements) and `--remote` prints the command for
  the database whose identity was checked (`--env preview` names the preview database) without
  running it; `--local PERSIST_DIR` loads a local simulation. A database restore is exact: the SQL
  aborts as one transaction, changing nothing, when the target holds any document the backup does
  not, so restore into an empty database or one holding only the backup's own documents.
- A restore refuses, with a message saying which and writing nothing:
  a file from a **different identity** (another D1 database than the `DB` binding in
  `studio-cf/wrangler.toml`; `--env preview` selects the preview database), and a **damaged**
  file (cut short, not JSON, edited after export so the checksum no longer matches, counts that
  disagree, or a document the Studio would refuse).
- Tests: `studio-cf/tests/test_backup.py` (round trip of a realistic dataset, determinism,
  identity and damage refusals; a local D1 round trip when `wrangler` is installed).

## Checking the live site after a deploy

The unattended version is documented in [`live-check-schedule.md`](live-check-schedule.md). Its
`PUBLIC_SITE_URL` repository variable defaults to `https://versforms.pages.dev` when unset.

`tools/live_check.mjs` (#413) opens the public site in headless Chromium and confirms the released
work is what it shows:

```
node tools/live_check.mjs --url https://versforms.pages.dev --json-out OUTSIDE_REPO/live-check.json
```

It waits for the reader to be ready, reads the site's own `data/j.json`, and reports for each
released piece how many of its lines the reader built and can draw, compared by count and line id
(`<page>/<block>/<line>`), never by text. The ids come from the reader's read-only
`window.__jc.lines()` hook (ids and flags only). A line with neither a scan box nor readable text
has nothing to draw and is counted as `blank`, not as missing. It also reports line images the
reader failed to load, HTTP errors, failed requests, console errors and exceptions, the `noindex`
robots tag (and any `X-Robots-Tag` header), and whether the title is exactly `versforms`. A 404 for
a file the reader does without and the public build leaves out on purpose (`data/pools.json`,
`data/redirects.json`, `data/translations.json`, the notes, dates and witnesses layers,
`read-progress.mjs`) is listed as an optional file, not counted as an error.

| Exit | Meaning |
|---|---|
| 0 | every released piece's lines render; no errors; `noindex` present; title `versforms` |
| 1 | the site answered but something is missing or wrong; the findings list says what |
| 2 | the site could not be reached (DNS, connection, or a proxy refusing the host, reported as a network refusal and not as a fault of the site), or no browser could be started |

The browser is `--chrome PATH`, else `$CHROME_BIN`, else `/opt/pw-browsers/chromium`. Behind an
egress proxy the browser uses `HTTPS_PROXY`. An older engine without the `lines()` hook (the one live on
2026-12-01) is compared by the total number of line items it built, shown as `count only`. It only reads the site; nothing is posted or changed. The offline test
(`tests/live-check.test.mjs`) builds a fixture release with `tools/build_public.py`, serves it on
127.0.0.1 and runs the check against it.

## Backing up the scans

`tools/scan_backup.py` checks that a copy of the scans (an external disk, a cloud-synced folder,
an archive) holds every original page scan and spread with identical bytes, and records which
labelled copies have verified clean and when. It copies nothing. See
[`docs/scan-backup.md`](scan-backup.md).

```
python3 tools/scan_backup.py verify COPY_DIR --label "archive disk"
python3 tools/scan_backup.py record --label "archive disk" --date TODAY
python3 tools/scan_backup.py status
```

## Gate for changes to this lane

`python3 tools/check.py` and `python3 tools/ci_local.py`; after a content change under `site/`
or `studio/`, `python3 tools/check.py --write` to refresh the manifest shards
(`docs/manifest.md`).

## Hand-off batch

To hand a set to a posting agent: `python3 tools/facsimile_batch.py write --out-root POSTS --db EXPORT`,
then `python3 tools/facsimile_batch.py check POSTS/batch-<day> --db EXPORT`. A page holding a copied
passage that is held is never taken, and `check` fails a row that holds one. Without `--db` only the
standing ruling is read. The batch carries posting times only
once the author has stated a cadence and it is recorded in `release/facsimile/cadence.json` (with
the issue or comment where they said it); until then every value there is null and `time` stays
null. `python3 tools/facsimile_batch.py cadence` says which. See `docs/facsimile.md`, "Hand-off batch".

## Cadence options

The posting cadence is the author's to state. To show the options for the current queue (none
chosen): `python3 tools/cadence_options.py --out DIR`. See `docs/facsimile.md`, "Cadence options".
The sheet never writes `release/facsimile/cadence.json`; that records the cadence the author states.
