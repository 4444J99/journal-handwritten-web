# Facsimile posts

Technical document. It contains no editorial content.

The author decided on 2026-11-29 (issue #207, "Author decisions") that release means the
**facsimile**: the scanned notebook page posted as an Instagram carousel with its catalogue
card, on a **lighter gate**, in notebook order from `diary1`, one to two a day. Line-by-line
verification and copyright filing gate the later typeset **Edition** (`tools/post_poem.py`,
`docs/posting.md`); they do not hold a facsimile. Reserve is dropped.

The page-by-page state of the notebook (pieces, flags, gate, package, release) is the
[notebook map](notebooks/README.md), built by `tools/notebook_map.py` (see
[`docs/release-daily.md`](release-daily.md), "The notebook map").

**Launch format (#253, 2026-11-30 / 12-01).** Page 1 went up on 2026-11-30 as one image with the
catalogue card as its caption, and the author decided: one image per page (no halves, no card
slides), flat mid grey `rgb(128,128,128)` with a soft natural shadow (style 6, not treatment 9),
metadata in the caption only, five tags derived from the record, `piece` provisional and not shown,
`related` only where he confirmed the link, counts of his own text only. The package below follows
that; treatment 9 and the colour system remain for the option tools only.

## Commands

```
python3 tools/facsimile_post.py page diary1 --date 2026-11-30 [--db EXPORT] [--out DIR]
python3 tools/facsimile_post.py queue --start 2026-11-30 --per-day 2 --count 16 [--db EXPORT] [--out-root DIR] [--json FILE]
python3 tools/facsimile_post.py queue --rebuild-queue [--db EXPORT] [--out-root DIR] [--json FILE]
python3 tools/facsimile_post.py limits DIR
python3 tools/release_day.py [--today D] [--per-day N] --db EXPORT [--out-root DIR] [--write] [--record]
```

`tools/release_day.py` (#415) runs the operator's whole daily run in order (posted sweep, queue,
edition and notebook-map refresh, posting-log check, batch check), dry by default; see
[`docs/release-daily.md`](release-daily.md), "The one command".

`page` builds one package and exits 2 when the page fails the lighter gate or a platform limit
(below; each failing limit is printed to stderr as `limits FAIL  <check>: <detail>`). `queue` walks the
notebook order (`source/canonical.json` `order.pages`), skips pages already posted, skips the
visibility-flagged pages and copied-passage pages that are held (only where the Studio records a choice
other than the standing ruling's: see "Pages with copied passages" and "Flagged pages") and any page that fails the
gate, and slates the rest `--per-day` (1, 2, or 3 for one set of three; #253 "release in sets of
three", cadence undecided) per day from `--start`. `--db` is a Studio
export (`studio-cf/export_db.py`) and is required for a passing gate: with it the gate reads the Studio sort and the
author's `vis-<page>` decisions, and the card's `confirmed` count comes from the live reviews.

Packages go to `release/posts/<date>/vf-NNNN/` by default (git-ignored: they are rebuilt, never
committed). A page counts as posted when `release/facsimile/posted.json` names it or its package
folder holds a file named `POSTED`.

After a post, record it in the release list the queue reads:

    python3 tools/facsimile_post.py posted --out-root DIR                     # sweep POSTED markers
    python3 tools/facsimile_post.py posted --page diary1 --date 2026-12-01    # the author's word

A marker's date is its own text when that is `YYYY-MM-DD`, else the day the file was made
(America/New_York). Existing entries are never overwritten; commit the changed `posted.json`.

Until something is posted the schedule slips a day at a time. Each `queue` run moves the
unposted packages it no longer slates (an earlier date for the same page, or past the new
count) to `<out-root>/_superseded/<start>/`, intact, so every page has one dated folder. A
folder holding `POSTED`, or one the tool did not build, is never moved. A folder whose page
is already in `posted.json` stays when it is dated on or before that page's first posting
day, or when it is the folder recorded under `packages.<page>.dir`. A later rebuild of a
posted page (no `POSTED` marker, not the recorded folder, manifest date after the first
posting day) is moved with the other stale folders; the posting log reports that case as
`rebuilt:` until the move. Page ids passed with no posting days keep every such folder. An
existing archive is never overwritten (a repeat is `vf-NNNN-2`). A `POSTED` marker in a
retired folder still counts, for both `queue` and `posted`.

After a change to this tool or its inputs, `queue --rebuild-queue` rebuilds every queued package
that is not yet posted, in place, with the page and date its own `manifest.json` names (pass the
same `--db`). A posted package (a `POSTED` file in its folder, or its page in `posted.json`) is
never touched: not rebuilt, cleaned or moved. The archive under `_superseded/` is not the queue
and is left alone; a folder whose manifest names no known page and date is reported and left.
Rebuilding with unchanged inputs gives identical bytes.

After the author corrects a line, `python3 tools/corrections.py apply --db EXPORT` rebuilds the
unposted packages on that page whose caption, alt text or card changed, and `corrections.py report`
names any posted one that now differs ([corrections.md](corrections.md)).

## Withdrawing, re-posting and correcting a date (`tools/release_list.py`, issue #293)

    python3 tools/facsimile_post.py withdraw --page diary1 --date 2026-12-04 [--reason TEXT]
    python3 tools/facsimile_post.py repost   --page diary1 --date 2026-12-09
    python3 tools/facsimile_post.py redate   --page diary1 --was 2026-12-09 --date 2026-12-08
    python3 tools/facsimile_post.py history  [--page diary1]

Each acts on the author's word only and appends one dated record to the `changes` list of
`posted.json`; the `posted` map and every earlier change stay exactly as they were. `--recorded D`
sets the day the record is written (default today, America/New_York).

| Record | Fields | Meaning |
|---|---|---|
| `withdrawn` | `page`, `date`, `reason`, `recorded` | the page was taken down on `date`. `reason` is the author's stated reason in the author's words (`--reason`), or `null` until the author gives one; no tool fills it in. |
| `reposted` | `page`, `date`, `recorded` | a withdrawn page went up again on `date`. |
| `date-corrected` | `page`, `was`, `date`, `recorded` | the posting recorded as `was` (the first posting or a re-post) went up on `date`. A correction can itself be corrected. |

Every view of the list replays `posted` and then `changes` in order. A page's steps, after
corrections, must alternate (posted, withdrawn, re-posted, withdrawn, ...) and no step may fall
before the one above it; `changes` must be in the order they were recorded. An operation that
would break any of this is refused and nothing is written (exit 64); a list that already breaks
it takes no new operation until a reviewed commit fixes it. `history` prints each step
(`date  vf-NNNN  page  posted|withdrawn|reposted`, with `(corrected from D0)` and the reason) and
exits 2 when the list has problems.

What follows from each record:

| Reader of the list | Reads | A withdrawal | A re-post | A date correction |
|---|---|---|---|---|
| `queue`, `--rebuild-queue`, `page` | every page the list names | the page stays passed over (printed as `withdrawn ... out of the queue until a re-post is recorded`, `--json` `withdrawn`); it is never slated again on its own | passed over as posted | no change to the order |
| posting log (`report`, `dashboard`, `check`) | every step | listed on its day, takes no place; listed under Withdrawn | takes a place on its day | the place moves to the corrected day |
| edition cards and the reader's facsimile index (`build_edition.py`) | pages up now, with their current posting day | the page leaves the reader's facsimile index; its card's `entered` / `rev.date` become `null` | the card carries the re-post day | the card carries the corrected day |
| search index (`search_index.py`, `build_public.py`) | pages up now | its card fields are not indexed | indexed with the re-post day | the corrected day |
| deposit (`deposit.py`) | first publication day, corrected | stays: it was published | first day unchanged | the corrected first day |
| notebook map (`notebook_map.py`) | pages up now, and pages withdrawn | `released` reads `withdrawn D`; no thumbnail, not counted as released | `posted D` with the re-post day | `posted D` with the corrected day |
| feeds (`feeds.py`) | card rows from the public build's `data/cards.json` | the page's card rows leave the feed (the reader index drops it) | rows return | rows carry the corrected day |

The feeds list pieces from `release/public.json`, the poem release lane, not this list; only their
card rows come from it, through the reader's facsimile index. The public-content guard and
`corrections.py` treat every page the list names, withdrawn or not, as once published and never
rebuilt. After any of these
operations, rebuild what reads the list (`build_edition.py --check` / `--write`, then
`check.py --write`) and commit `posted.json` with it. Tests: `tests/test_release_list.py`.

## The posting log (`tools/posting_log.py`)

    python3 tools/facsimile_post.py report    [--out-root DIR] [--today D] [--per-day N] [--days 14] [--json FILE]
    python3 tools/facsimile_post.py dashboard [--out-root DIR] [--today D] [--per-day N] [--days 14] [--out FILE]
    python3 tools/facsimile_post.py check     [--out-root DIR] [--per-day N]

One record, three views. The record is `posted.json` plus the `POSTED` markers and the dated
package folders under `--out-root` (default `release/posts/`). `--today` defaults to today in
America/New_York; `--per-day` is the author's pace (1, 2 or 3 for one set of three, default 2), the number of places a
day has.

- `report` prints what was posted on which day (a marker not yet swept into `posted.json` is
  named), the days without a post since the first post, packages slated for a past day and not
  posted, the next `--days` days place by place (`posted`, `reposted`, `slated` or `gap`, and `OVER` when a
  day holds more than its places), the packages slated beyond the window, packages held because
  the gate failed, the count of retired packages and the check result. `--json` writes the same
  without local folder paths.
- `dashboard` writes the same as a private HTML page with a thumbnail of each package's first
  slide (embedded, so the page is one file): default `<out-root>/dashboard.html`, git-ignored,
  `noindex`, linked from nowhere. It refuses to write under `site/`, `studio/` or `studio-cf/`.
- `check` prints findings and exits 2 when there are any, 0 when there are none.
  `tools/check.py` runs the same check (`posting log:` line), so a bad `posted.json` fails the
  repository check everywhere and a slot collision or a rebuild fails it where `release/posts/`
  exists.

Findings:

- `slot:` a page live in two dated folders; or a day holding more packages than `--per-day`
  places with at least one unposted package among them. A day's places are taken by the
  packages in its folder that passed the gate, and by the posts recorded for that day. A day
  in the past where the author posted more than the pace is history, not a collision. Retired
  packages and packages that failed the gate take no place.
- `rebuilt:` a posted package whose `manifest.json` no longer matches the fingerprint
  `posted.json` keeps; a posted folder that is gone while another package for the page exists;
  a folder marked `POSTED` whose files differ from its manifest (changed, missing, or a slide it
  does not list); a new package for a page already posted (a fingerprinted page in another
  folder, a page whose posted folder is marked, or a package dated after the recorded post).
- `record:` a `posted.json` entry that is not a page in the notebook order, has no
  `YYYY-MM-DD` date, or a fingerprint that is malformed or names a page not recorded as posted;
  `change N (...)`: a withdrawal, re-post or date correction that is malformed or out of
  sequence (see above).

`posted` keeps the fingerprint: for each page it newly records, `posted.json` `packages` gets
`{"dir": "<date>/vf-NNNN", "manifest": "<sha256 of manifest.json>"}` (the marked folder, or for
the author's word the one live package for that page; none when there is no package). The
folder is relative to `--out-root`; no local path is written. Existing entries are never
overwritten.

### What went up, and drift since (issue #412)

    python3 tools/facsimile_post.py posted --page P --date D --caption-file FILE   # the caption as posted
    python3 tools/facsimile_post.py drift [--db EXPORT] [--strict] [--json FILE]

A card's values change after a post as evidence arrives (`docs/corrections.md`, photo dates, the
author's form), so `posted.json` also keeps what each caption went up with. `posted --caption-file`
(with `--page` and `--date`, the author's word only) stores under `packages.<page>.caption`:

    {"sha256": "<sha256 of the file>", "date": "D", "fields": {"object.id": "vf-0001", "time.written": "...", ...}}

`fields` holds the caption's metadata lines only (`key  value` after each `domain  <name>` line,
keyed `<domain>.<key>`): not the opening line, not the tags. A sweep (`posted --out-root DIR`)
stores the same from each marked package's `caption.txt`, with the marker's date. A page already in
`posted.json` can have its caption recorded later; a caption already recorded is never replaced,
and the `dir`/`manifest` fingerprint stays as it was. A caption file without card lines is refused.
No caption is ever filled in by a tool: a page posted before this existed, page 1 among them, has
none until the author supplies the text that went up.

`drift` reads `posted.json` and, for each page up, builds its card again in a temporary folder
(with the day the caption went up with, so `entered` and `rev.date` match) and lists the fields whose
value differs:

    vf-0001  diary1  posted 2026-11-30  no as-posted caption recorded
    vf-0002  diary2  posted 2026-12-01  1 field(s) changed
      time.written: 2014/2015 est. -> 2015 est.
    vf-0003  diary3  posted 2026-12-01  unchanged

A field on one side only shows as `(not on the caption)`. A withdrawn page is listed and not
compared. It is a report: exit 0, or 1 with `--strict` when any field differs; `--json` writes the
rows. It never rebuilds a posted package, never writes `posted.json`, and posts or edits nothing:
whether a live caption is edited is the author's decision. `check` validates the stored caption
(`record: as-posted caption for P is malformed`). Tests: `tests/test_facsimile_drift.py`.

A posted package is never rebuilt: `build()` refuses a folder holding `POSTED`, `page` refuses
a page in `posted.json` or with a marked folder under `release/posts/`, and `queue` skips both
(as before). Tests: `tests/test_posting_log.py`.

## The package

| File | What |
|---|---|
| `vf-NNNN_01.jpg` | The one slide, 1080 x 1350: the full page on flat mid grey with a soft shadow (Look, below) |
| `caption.txt` | One plain opening line, then the catalogue card as `key  value` lines, domain by domain (an optional field only where set), then the five tags |
| `alt.txt` | One line, `Slide 1: Scan of a handwritten page, <medium>, <n> lines in <n> blocks. <vf-NNNN>.` (a count of one reads `1 line`, `1 block`), from the metadata alone, at most 100 characters. A page with an entry in `release/facsimile/visual.json` (drawings or layout, never words from the page) reads `..., <n> lines in <n> blocks; <note>. <vf-NNNN>.`; the medium, then `Scan of a`, give way to the note |
| `tags.txt` | Five tags derived from the record (Tags, below) |
| `card.json` | The card record: the displayed domains, then the computed `record` (below) |
| `gate.txt` | The four-line gate report |
| `limits.txt` | The platform-limits report, one line per limit (below) |
| `manifest.json` | sha256 of every file and input, the tool and Pillow versions, `gate` and `limits` (`pass`/`fail`), and `slides`: the geometry of each slide that shows the scan; no paths outside the repository |

`vf-NNNN` is the page's permanent identifier from `site/data/ids.json` (`diary1` = `vf-0001`, `diary62a` = `vf-0121`: the numbers first given in notebook order, now frozen; a page added later takes the next free number). See `docs/contracts/permanent-ids.md`. `record.card["object.id"]` names the registry as its source.

## Look (the post, #253)

The author approved page 1 as the variant that looked most like a museum display: the full page,
contained in 900 x 1170 px (90 px margins) and never shown above its true size, centred on a
1080 x 1350 canvas of flat mid grey `rgb(128,128,128)`, over a soft natural shadow (a black copy of
the page's rectangle 10 px lower, at 45% opacity, blurred with a Gaussian radius of 18 px). No
coloured shadow, no sliver, no backdrop made from the scan. Constants: `facsimile_post.POST_*`,
`SHADOW_*`; the slide is `facsimile_post.post_slide()`.

## Caption

1. One plain opening line from the set's template (`release/facsimile/set-C.json` `caption`),
   filled from card values only: `{class}, {medium}.`, or `{form}. {class}, {medium}.` where a
   form is set. The wording is a template of metadata; the author may restate it in that file.
2. The card, domain by domain, as `key  value` lines. `form` (prosody) and `quoted` (text) appear
   only where set; every other field appears, unknowns as `null`. `piece`, `readers` and the
   `link in bio` line are gone; `syllables.total` sits under `syllables`.
3. The five tags.

### Opening-line options (`tools/caption_options.py`, #427)

```
python3 tools/caption_options.py --out OUTSIDE_REPO/caption-options [--count 3] [--date YYYY-MM-DD]
```

Renders the full `caption.txt` of page 1 (posted; for comparison) and of the next `--count` pages
the queue would build (the queue's own `before_gate` rule; the lighter gate is not run) under each
opening-line template, and writes `index.html` and `options.json` (`"chosen": null`). Nothing
writes `set-C.json`; the current choice is unchanged.

| option | template | fields |
|---|---|---|
| `current` | the set's own (`caption.opening` / `caption.opening_with_form`) | class, medium, form |
| `none` | no opening line; the card comes first | |
| `id` | `{id}` | `object.id` (permanent id) |
| `place` | `{place}` | first part of `object.locus` (`p.N`, the notebook map's `#`) |
| `written` | `{range}` | `time.earliest`–`time.latest` (from `site/data/dates.json`; one date when equal) |
| `class-written` | `{class}, {range}.` | `object.class`, the range |

Templates hold placeholders and punctuation only, never a word (the wording is the author's). The
one table is `OPTIONS` in the tool; the fields are `facsimile_post.opening_fields()`. Each caption
is shown in full with its character count against the 2,200-character limit. An option that names
a field a page has no value for is shown as unavailable for that page. To adopt one, the author
restates `caption.opening` (and `caption.opening_with_form`) in `set-C.json`; the tool never does.
`--out` inside the repository is refused except under `release/caption-options/` (git-ignored).
Tests: `tests/test_caption_options.py`.

## Tags

Five, derived from the record (`facsimile_post.tags_for`): `#manuscript #handwriting #notebook
#archive`, then `#poetry` where the author has set the page's form, else `#inkonpaper`. The lists
live in `set-C.json` `tags`. The build refuses a set that does not give five distinct tags; the
gate still fails more than five and `#versforms`; `public_audit.py` re-derives them.

## Judgement fields and confirmed links

- `release/facsimile/judgement.json` (`versforms.judgement.v1`): per page, `form` and `mode`, each
  `{"value": text, "by": "author" | "readers"}` (readers' entries also carry `count`) or absent (null). The author decided (#253) that
  judgement fields are assigned by him, by readers, or stay null; entries are written only on his
  word or from a recorded reader assignment. `card.json` `record.judgement` carries both fields;
  the caption shows `form` (with `· readers` when readers set it); only an author's form sets
  `#poetry`. Today the file is empty.
- The Studio (#410): Decisions → "Form and mode of each page" has a form field and a mode field for
  every page, free text with the author's examples offered as suggestions (form: free verse, blank
  verse, iambic, stress; mode: aphorism, romantic, expressionist, modernist). Nothing is prefilled.
  Leaving a field saves decision `form-<page>` / `mode-<page>` as `{"choice": text, "by": "author"}`;
  emptying it deletes the decision (null). The Waiting tab opens this section for "the form of each
  page" (`tools/author_waiting.py`, card `sec-form`).
- With `--db EXPORT`, `tools/facsimile_post.py` reads those decisions as `by: author` entries. For
  that page and field they take precedence over `judgement.json`; every other entry (reader
  assignments included) still comes from the file. The card's `record.judgement.<field>.provenance`
  then reads `Studio decision form-<page> (author)`. Without `--db` the output is unchanged. A
  decision whose document is not `{"choice": text, "by": "author"}` is refused; an empty choice is null.
- To commit the author's entries to the repository record:

  ```
  python3 tools/facsimile_post.py judgement --db EXPORT           # dry run: one line per change
  python3 tools/facsimile_post.py judgement --db EXPORT --write   # write release/facsimile/judgement.json
  ```

  It adds or replaces only the author's form and mode from the export, keeps every other entry and
  the file's `_doc`, and orders pages in notebook order. Nothing is removed: a field the author
  emptied in the Studio stays in the file until it is taken out by hand on the author's word.
- Readers' path (`tools/reader_judgements.py`, #421): what readers assign to a page's `form` and
  `mode` is recorded in `release/facsimile/reader-judgements.json`
  (`versforms.reader-judgements.v1`, `schemas/reader-judgements.schema.json`). Append-only, like
  `posted.json`: one numbered entry per assignment holding page, field, value, date and source
  (`instagram`, `site` or `other`) only. No commenter name, handle, comment text or link is stored,
  and the tool has no option to take one.

  ```
  python3 tools/reader_judgements.py add --page diary1 --field form --value "free verse" \
                                         --date 2026-12-01 --source instagram
  python3 tools/reader_judgements.py tally [--page diary1]   # per page and field, the count for each value
  python3 tools/reader_judgements.py apply                   # see threshold below
  python3 tools/reader_judgements.py check                   # tools/check.py runs this too
  python3 tools/reader_judgements.py vocab add --field mode --value TERM   # only on the author's word
  python3 tools/reader_judgements.py threshold set N                      # only on the author's word
  ```

  A value must be a term of the file's `vocabulary`, seeded with the author's #253 examples
  (form: free verse, blank verse, iambic, stress; mode: aphorism, romantic, expressionist,
  modernist); anything else is refused (exit 2). `threshold` is `null`: the 3 and 5 thresholds and
  the word for readers are Left open 10 in `docs/decisions.md`. While it is `null`, `apply` writes
  nothing and `judgement.json` and the card are unchanged. Once the author sets it, `apply` writes
  `{"value", "by": "readers", "count"}` into `judgement.json` for a field whose most-assigned value
  has at least `threshold` assignments and no other value as many, and only where the author has
  not set the field: a `by: author` value is never overwritten. An author's Studio decision (above)
  takes precedence over a readers' entry when the card is built with `--db`, and
  `judgement --db --write` replaces it with the author's. `check` validates the file against
  its schema, its numbering, pages, vocabulary and dates, and refuses a change that rewrote or
  removed an entry or vocabulary term of the base record (`origin/main`, else `main`; `--base REF`
  names another, `--no-base` skips the comparison). A shallow checkout with neither (the GitHub
  workflows) checks the file alone and says so; `tools/ci_local.py` runs with the full history.
- `release/facsimile/related.json` (`versforms.related.v1`): links the author confirmed. The card's
  `related` lists only those (today `diary1` and `diary62a`).
- `quoted`: the sources of the page's copied passages as transcribed (`[[quoted passage: SOURCE;
  begins ..]]`, up to the first semicolon), joined with ` · `; never the copied words.

## Hand-off batch (`tools/facsimile_batch.py`, #253)

The author asked for the whole first set prepared in one format, checkable as a batch and ready to
hand to a posting agent (Meta's Muse) to post on a schedule.

```
python3 tools/facsimile_batch.py write [--out-root POSTS] [--count N] [--out DIR] [--cadence FILE] [--db EXPORT]
python3 tools/facsimile_batch.py check DIR [--cadence FILE] [--db EXPORT]
python3 tools/facsimile_batch.py cadence [--cadence FILE]
```

`write` gathers every live package that is not posted, passed the gate and the limits, still
matches its manifest, and whose page is not held for a copied passage (see "Pages with copied
passages"), in slot order, into one folder (default `<out-root>/batch-<first day>`):
`NN_vf-NNNN.jpg` (the post's image, byte for byte), `manifest.json` and `manifest.csv` (n, set of
three, day, time, page, id, image, image sha256, caption, alt, tags, package) and `HANDOFF.md`
(technical instructions for the agent). `check` re-reads the folder from its files and exits 2 on a
changed or missing image, a wrong size or file metadata, a long caption or alt text, a tag count
other than five, tags missing from the caption, a CSV that disagrees with the JSON, a set of more
than three, or a row whose page is held for a copied passage (the standing ruling is always read; the
Studio's choices are read with `--db`). The folder is never written under `site/`, `studio/` or `studio-cf/`. Tests:
`tests/test_facsimile_batch.py`.

**Posting times (#411).** The cadence and times are the author's. They live in one record,
`release/facsimile/cadence.json` (`versforms.cadence.v1`): `start` (first posting day,
`YYYY-MM-DD`), `times` (the day's posting times in order, `HH:MM`, America/New_York), `per_set`
(posts in a set; the author releases in sets of three), `source` (the issue or comment where the
author stated the cadence) and `stated` (its date). It is written only on the author's word and
ships with every value null; a partly filled record is an error (`tools/check.py`, step
"cadence", and `facsimile_batch.py cadence`). While it is null, `time` stays null, `day` is the
package's slated day and HANDOFF.md says the author sets the times, exactly as before. Once it is
complete, `write` fills the rows from it in order, set by set and day by day: row `n` (from 1) is
set `(n-1) // per_set + 1`, on `start + (n-1) // len(times)` days, at `times[(n-1) % len(times)]`;
the manifest carries the record under `cadence` and HANDOFF.md names its source. `check` rejects a
time set while the record is null and a set, day or time that differs from the record's slot for
its row. The 09:00 / 12:00 / 15:00 schedule floated in #253 is not confirmed and is not entered.

## Season folder (`tools/facsimile_batch.py season`, #785)

A season is one folder the author can approve as a whole. It is written outside the repository.

```
python3 tools/facsimile_batch.py season --start YYYY-MM-DD --per-day N --count M --out DIR [--after SEASON_DIR]... [--out-root POSTS] [--db EXPORT]
python3 tools/facsimile_batch.py shift DIR --start YYYY-MM-DD
python3 tools/facsimile_batch.py season-check DIR
```

`season` takes the same ready, unheld, unposted packages as `write`. `posts/NN-<id>/` holds that
package's image, caption, alt text and tags, copied byte for byte. `plan.md` names each post's
date. `sheet.html` shows those files in order and loads nothing but them. `digests.json` is the
sha256 of each copied file. The tool writes no caption and no title. `shift` moves every scheduled
date onto the new start by the same number of days and rewrites only `plan.md` and `sheet.html`.
The copied files and `digests.json` stay byte for byte, including a date that is part of a caption.
`shift` refuses a plan that does not list every post once, and replaces the plan and the sheet together or not at all.

`--after SEASON_DIR` (#794, repeatable) names an earlier season that is approved but not yet posted. Every package id
in its `plan.md` is skipped, so a second season starts with the next packages instead of repeating the first. If fewer
than `--count` remain, the run refuses with `N package(s) ready after skipping K in --after; --count asked for M` (exit 2);
a folder that is not a season exits 64. Once an earlier season is posted, `--after` is no longer needed.

`season-check` (#793) reads a season folder and changes nothing. It exits 0 only when every file matches
`digests.json`, `plan.md` lists every post folder exactly once, the dates run from `start` at `per_day`,
and `sheet.html` equals a fresh render. Otherwise it prints one line per problem (a path and what is
wrong, never package text) and exits 2; a folder that is not a season exits 64. Run it before approval or posting.
`--fixtures DIR` is for tests and refuses a built package (one holding `manifest.json`, `card.json`, `gate.txt`,
`limits.txt` or `POSTED`) wherever it sits. Tests: `tests/test_facsimile_batch.py`.

## Cadence options (`tools/cadence_options.py`, #420)

The cadence and the start are the author's and undecided (`docs/decisions.md`, Left open 7). This
option sheet lays the current queue out under each option, side by side, with none chosen.

```
python3 tools/cadence_options.py --out DIR [--sets N] [--start YYYY-MM-DD] [--db EXPORT] [--out-root POSTS]
```

It writes `DIR/cadence-options.html` and `DIR/cadence-options.json`: for each option, the date and
wall-clock time (America/New_York, with its UTC offset) of each post in the next N sets of three
(default 4) with its `vf-NNNN` and page id, the day the last shown set ends, and how many days the
whole current queue would take. `--start` is day one (default: tomorrow, America/New_York); a bad
date exits 2. The options are rows of `OPTIONS` at the top of the module: A one set a day at 09:00,
12:00 and 15:00 (proposed in #253, not confirmed); B one post every three hours from 09:00 on day
one; C one set every other day at A's times; D one set a week at A's times. A row with `times` and
`every_days`, or with `every_hours` and `from`, adds an option without code changes.

The queue is decided page by page by `facsimile_post.before_gate`, the test `queue` itself uses:
notebook order, posted, withdrawn and `POSTED`-marked pages excluded, held flagged pages and held
copied-passage pages (#409) skipped. With `--db`, pages the gate's record checks hold (a
`vis-<page>` decision of `private`, a piece in Reserve or Archive) are skipped too; failures only a
build finds (identical scan file, metadata, caption, limits) show when `queue` builds. Nothing is
written to `release/facsimile/` and no cadence file is created; the output is refused under
`site/`, `studio/`, `studio-cf/` and `release/facsimile/`. Tests: `tests/test_cadence_options.py`.

## Photo witness as a second slide: options (`tools/witness_slide_options.py`, #451)

Whether a photo witness becomes a second slide where one exists is the author's and undecided
(`docs/decisions.md`, Left open 23). This option sheet shows the choices for one page with the
photos he supplies; none is chosen and nothing in the post changes. Details:
[`docs/witness-slide-options.md`](witness-slide-options.md).

```
python3 tools/witness_slide_options.py --page diary1 --photo PATH_OUTSIDE_REPO [--photo ...] --out OUTSIDE_REPO/witness-options
```

## Treatment 9 (option tools only)

No longer used for the post. From the 2026-11-29 record's v6 specification, on a square canvas: page slides have the
page itself, scaled to cover the square (never above true size), inverted, dimmed to 0.55 and
blurred (radius 6) as the backdrop (v6 enlarged the handwriting 3.2x; the author asked for no
enlargement past true size, so the backdrop is the whole page instead). Card slides: a black panel of one width for every
card (the text grid of row number, key and a 25-character value, with 60 px on each side, so the
margins are equal), its height fitted to the rows with the same 60 px above the first line box and
below the last (a line box is the font's ascent plus descent; lines 46 px apart), DejaVu Sans
Mono 29 px (vendored in `tools/fonts/` with its licence), white text, grey row numbers. A value longer than 25 characters continues on the next
line with no row number of its own (`syllables` is one numbered row); a stanza's group wider than
25 characters starts its own line and is cut after a comma, so no value crosses the right margin.
`tests/test_card_uniformity.py` (#292) renders the card for every page and for synthetic short,
missing and long cards and measures the pixels: margins, field order and numbering, line slots,
the value column, and the panel's box and centring on the slide. The page itself is the
repository scan `site/img/p/<page>.jpg` and is never scaled above its true size.

## Colour system (`release/facsimile/palette.json`, #249)

The colours are data, not code. `facsimile_post.load_palette()` reads and checks the file (every
colour `[r, g, b]` in 0..255, offsets 1..64 px, the sliver inside the shared colour, one card sliver
per domain, `card_set.options` an object whose `background` and `frame` lists are non-empty and include
the defaults) and refuses a malformed one; the package's
`manifest.json` records the file's sha256 among the inputs. The author's rules (decisions.md, Look
and Card, 2026-11-29) become two sets, each with one shared colour (`frame`) drawn as a hard offset
shadow, and a smaller `sliver` for each slide that is a subset of its set:

| Set | Slide | Shared colour | Offset | Sliver |
|---|---|---|---|---|
| page | full page | red `rgb(214,52,40)` | 14 px | none |
| page | top half (subset 1) | red | 22 px | amber `rgb(245,176,40)`, 8 px |
| page | bottom half (subset 2) | red | 22 px | pink `rgb(240,120,170)`, 8 px |
| card | card n (object, time, scan, text, prosody, planets, state) | cyan `rgb(41,203,215)` | 22 px | amber, green, blue, magenta, orange, violet, lime, 8 px |

Card slides sit on the card-set background, grey `rgb(128,128,128)`.

**Sliver rule** (`sliver_rule: by_position`): the n-th subset slide of a set, counted from 1 in slide
order, takes `slivers[(n - 1) mod len(slivers)]` (`facsimile_post.sliver_for`). `frame_spec(palette,
"page" | "card", n)` gives one slide's colour, offsets and sliver; `n = None` is the whole artifact
(the full page). Every card is a subset of the card set, so a card always has a position.

With the default palette the slides are byte-identical to those built before the palette file
existed. `facsimile_post.RED`, `CYAN`, `CARD_BG`, `HALF_SLIVERS` and `CARD_SLIVERS` remain as the
palette's defaults for `media_options.py` and `sharpness_options.py`; they are read from the file on
first use, so importing the module never needs it.

**Open choices.** The grey value and cyan as the card-set colour are the author's (decisions.md,
Left open 4). `card_set.options` lists alternatives for each; none is chosen. Render them for a page:

```
python3 tools/palette_options.py diary1 --out OUTSIDE_REPO/palette/vf-0001
```

It writes the page's card slides with the defaults, then once per alternative (each background
alternative with the default card-set colour, each colour alternative with the default background),
as 1080 x 1080 JPEGs, a labelled `sheet.jpg`, an `index.html` showing them side by side and a
`manifest.json` (`"chosen": null`). Labels carry the option name and its rgb value only. `--out` must
be outside the repository. To adopt a choice, the author's value goes into `card_set.background` or
`card_set.frame`; nothing else changes.

Tests: `tests/test_facsimile_palette.py` (the file against the decisions, refusal of malformed files,
the sliver rule, where each colour lands, the option samples and their determinism).

## Profile grid preview (`tools/grid_preview.py`, #47)

The author asked to see cover tiles side by side as a grid, to judge whether the account reads as one
recognizable look (#47). The tool mocks up the profile grid once per frame option, and chooses none
(`"chosen": null` in the manifest). The grid holds the newest posts still up (by posting day; a
withdrawn page is neither shown nor slated), up to one row of them by default, then the next pages in
notebook order, passing over recorded pages and holding flagged ones as the queue does; `--next N`
sets how many upcoming pages, and recent posts fill in when fewer are left:

```
python3 tools/grid_preview.py --out OUTSIDE_REPO/grid [--count 9] [--next N] [--start PAGE] [--pages P1,P2,...]
```

| Option | Post | Look |
|---|---|---|
| `grey-4x5` | 1080 x 1350 | flat mid grey `rgb(128,128,128)`, soft shadow (offset 0/12 px, blur 18, 45%): as page 1 was posted on 2026-11-30 (#253) |
| `grey-1x1` | 1080 x 1080 | the same look on the square |
| `treatment-9` | 1080 x 1080 | the full-page slide this tool's packages carry today |

Each grid has three columns, newest first; each tile is the centred 3:4 crop the profile grid has
shown since early 2025 (a web-sourced fact, not Instagram's documentation). The page sits inside a
90 px margin and is never drawn above its true size. The output is `index.html` (the grids, a key of
grid position, id and page, and how many pixels of each page fall outside its tile on each side),
`sheet.jpg`, `<option>/grid.jpg`, `<option>/vf-NNNN.jpg` (the full post each tile is cut from) and
`manifest.json` (its inputs include `release/facsimile/palette.json`, which colours treatment 9). `--out` must be outside the repository. Text output carries option values, ids and
page ids only; a file that would carry a line of a poem is refused (exit 64). The lighter gate is not
run here, so a page the queue would skip for a failed check can appear in the grid.

Tests: `tests/test_grid_preview.py` (the crop and shadow geometry, page selection, the build, its
determinism and refusals).

## Card layout (issue #248)

Seven domains, shown in the caption (the option tools still draw them as card slides), 5 to 12 fields a domain, one fact a line, unknowns printed as
`null`. The time, scan, prosody and planets rows are drawn from the computed record (below), so
the slide, `caption.txt` and `card.json` carry the same values; the record keeps the full form.

| Domain | Fields | From |
|---|---|---|
| `object` | `domain id source locus class medium frame.page frame.spread original fixity` | set values, measurements; `id` the permanent identifier |
| `time` | `domain written written.basis written.place earliest earliest.basis latest latest.basis precision weather entered` | set values; `earliest`, `latest`, `precision` from `record.date_estimate`; each `.basis` is the first item of that bound's evidence, shortened (`set estimate`, `chronology <piece> <basis>`), with `+N` when more items set it; `weather` from `record.weather` |
| `scan` | `domain date time zone precision basis device resolution embedded` | `record.scan` |
| `text` | `domain genre related quoted stanzas lines words characters ink.cover` | Studio item kinds, `related.json`, copied-passage sources, measurements of the own text |
| `prosody` | `domain form shape syllables syllables.total syllables.basis per.stanza metre confidence mode mean` | `form` from `judgement.json`; the rest from | `record.prosody`: shape is the kind then the lines per stanza; syllables one bracket per stanza; metre the guess (and line length when regular); mode `<n> syl · <share>% within 1`; mean `<mean> ± <spread>` |
| `planets` | `domain event sun moon moon.lit mercury venus mars jupiter saturn uranus neptune` | `record.planets`: the chart of the writing when it is dated to the day, else of the scan; each body `<sign> <degree in sign>° ±<uncertainty>°`; `moon.lit` the illuminated share |
| `state` | `domain rev rev.date confirmed open` | the Studio and the page's reader notes |

The field list stays open for the author (`docs/decisions.md`, "Left open" 4); the keys live in
`facsimile_post.CARD_FIELDS`, which `public_audit.py` and the tests hold the package to.

## Card values

Every value is metadata, a measurement or a set value in `release/facsimile/set-C.json` (the
2026-11-29 record's findings): `frame.page` from the page's crop box on its spread; `fixity` is
the first 16 hex digits of the sha256 of `site/img/p/<page>.jpg`; the scan `date` and `time` are the file time where
the record gives one (`diary1`, `diary11` spreads) and otherwise the set's file date; words,
characters, lines and syllables are read from the page's prosody file `source/prosody/<page>.json`
(`tools/prosody.py`, see `docs/prosody.md`), which uses the author's corrections where a review
holds one and counts his own text only (marks stripped, copied passages left out, #253); syllables are CMU pronouncing dictionary counts, vowel groups for a word the dictionary
lacks (the card says so: `CMU, else vowel groups`); `ink.cover` is the share of pixels darker than 120/255 in
the repository scan; `open` is the number of uncertain-reading notes. `entered` and `rev.date`
are the slated day given with `--date`, never the clock, so the same inputs give the same bytes.

## The card record (`card.json` `record`)

`card.json` carries the displayed domains and then `record`, the computed fields
(`tools/card_fields.py`, called by `build_card`; issue #222). The displayed rows above are drawn
from it (issue #248); the record keeps every value in full with its provenance. Every field is
`{"value": ..., "provenance": "..."}`; `weather` adds `reason` and `source`. Schema:
`schemas/card-record.schema.json` (`versforms.card-record.v1`); `public_audit.py` checks each
package's record against it. Deterministic: no clock, no network.

| Block | Fields | How |
|---|---|---|
| `prosody` | `lines`, `stanzas`, `stanza_shape` (lines per stanza; `uniform <name>` or `mixed`), `syllables_per_line`, `syllables_per_stanza`, `syllables_total`, `metre` | Read from `source/prosody/<page>.json` (`tools/prosody.py`, the single source; `docs/prosody.md`); nothing is counted in the card tools. Syllables: CMU pronouncing dictionary, first pronunciation, vowel groups for a word it lacks. `metre` comes from syllable counts only: `mode`, `share` of lines within one syllable of it, `mean`, `spread`, and `guess` = `regular` (share ≥ 0.75, at least 4 lines; `length` names the binary-foot line length of the mode), `irregular` (share < 0.5) or `undetermined`; `confidence` is share, 1 − share, or 0. Stress, rhyme and caesura candidates are in the prosody file. |
| `scan` | `recorded`, `date`, `clock_time`, `time_zone`, `precision`, `basis`, `device`, `archive`, `spread_pixels`, `resolution`, `embedded_metadata` | `set-C.json` `time` (with the spread's override) and `scan_provenance`, the 2026-11-29 record's findings (#207, "Scan provenance"). File times carry no time zone, so `time_zone` is `unknown`. `archive` names the zip and its folder, never the source repository (#4, below). |
| `planets` | one chart per event dated to the day: `scanned` always, `written` once the writing is known to the day (else `unknown`) | P. Schlyter, "How to compute planetary positions" (stjarnhimlen.se/comp/ppcomp.html): orbital elements of date, Kepler's equation, the main lunar, Jupiter, Saturn and Uranus perturbation terms; geocentric ecliptic longitude, tropical, equinox of date, with sign and degree in sign. A local time with no zone can mean any UTC instant from 14 h before to 12 h after it (a day: 10:00 the day before to 12:00 the day after), so the chart is computed at the middle of that window and each body's `uncertainty` is the most it moves across it. Checked against astropy every 97 days, 1990–2026: Moon within 5′, other bodies within 3′. |
| `weather` | `value`, `reason`, `source` | Only when the writing is dated to the day and `written.place` is a city-level place; then from `release/facsimile/weather-cache.json` (source named in the file: Open-Meteo Historical Weather API, ERA5 reanalysis requested explicitly with `models=era5`, CC BY 4.0). Otherwise `unknown` with the reason. |
| `date_estimate` | `earliest`, `latest`, each with `_evidence`; `span_days`, `precision` (`day`, `range`, `open`, `conflict`), `excluded` | Read from the one computed value, `site/data/dates.json` (`tools/date_range.py`, [docs/dates.md](dates.md), #284): the range of the writing on the page, from the earliest start to the latest end of the versions on it. Each version's range comes from the set's `written` value in any form the gate accepts (`2014/2015 est.` → 2014-01-01 to 2015-12-31), narrowed by any `photo_anchored` or `interpolated` window `source/chronology.json` gives the piece on that page and by confirmed witnesses (`source/witnesses.json`). An end no evidence sets is open: `unknown` in the record, `null` on the card. The scan time is never a bound (Two-Clock Rule). |
| `card` | `domain.field` for every displayed field | The provenance of each displayed value. |

**The music project's name.** This work is not the author's music project (#4). `build()` refuses a
package, before writing anything, when the caption, alt text, tags or `card.json` would carry that
project's name in any letter case, and again when a slide's bytes would (ASCII, UTF-16BE or UTF-16LE);
an earlier package in the folder is left as it was. `public_audit.py --posts` reports any package file
that carries it. The spelling is `tools/build_public.py`'s `OLD_NAME`, shared with the public build and
`post_poem.py`.

To add weather for a day (the only network use, run by hand; the coordinates of the city centre
are used for the request and are not stored):

    python3 tools/card_fields.py weather-add --date 2014-05-24 --place "City, Region, Country" --lat X --lon Y

To print a chart: `python3 tools/card_fields.py planets 2015-09-17T21:50`. Tests: `tests/test_card_fields.py`.

## Piece tag vocabulary (`tools/tag_set.py`)

Since #253 the facsimile post carries the five launch tags (Tags, above), not this set. The
vocabulary below stays as a per-piece report of what the metadata can give. Each piece's tags come from its metadata only (issue #287, following the record's proposal in #207),
through the vocabulary `release/facsimile/tags.json`. Facets are read in a fixed order:

| Facet | Value read | Source |
| --- | --- | --- |
| `form` | stanza shape, e.g. `uniform quatrain` | `source/prosody/<page>.json` `lines_per_stanza.kind` |
| `meter` | metre guess and length, e.g. `regular trimeter` | `source/prosody/<page>.json` `metre` |
| `discipline` | the piece's kind, e.g. `poem` | `studio/data/review.json` |
| `genre` | the piece's kind (a second map), e.g. `song lyric` | `studio/data/review.json` |
| `medium` | `ink on ruled paper` | `release/facsimile/set-C.json` `object.medium` |
| `notebook` | `C · notebook` | `release/facsimile/set-C.json` `object.source` |

A value with an entry in its facet's map gives that tag; a value with none gives no tag. The result is
de-duplicated, in facet order, never contains `#versforms` (or anything else in `forbidden`), and is cut
at `max` (5, Instagram's limit and the gate's). `page_tags()` gives the tags of every piece on a page; the package and the deposit
no longer use it (#253). The words are the record's proposal (`#manuscript #handwriting #poetry`); `#archive` has no
metadata facet and is not derived. Changing the vocabulary changes the reports, not the packages.

    python3 tools/tag_set.py piece p001          # one piece's tags
    python3 tools/tag_set.py page diary1         # what the page's package carries
    python3 tools/tag_set.py report [--json F]   # pieces with fewer than `min` (3) tags, and the facets that gave none
    python3 tools/tag_set.py check               # the vocabulary is valid (exit 2 when not)

Tests: `tests/test_tag_set.py`.

## The lighter gate (`tools/facsimile_gate.py`)

1. **exposure**: the slide image is this page's own crop (not a whole spread, not byte-identical to another page's scan), and no piece on the page is in Reserve, Archive or an unreadable pool in the Studio export.
   Without `--db` the exposure check fails.
2. **people**: the page is not visibility-flagged in `studio/data/review.json` unless the author's decision `vis-<page>` is `public` (from the Studio, or from his standing ruling in `release/facsimile/rulings.json` where the Studio records no choice); `private` fails. A record check, not a visual one.
3. **metadata**: every slide JPEG is parsed; Exif/XMP (APP1), ICC (APP2), IPTC (APP13), other APPn and comment segments fail it, and so does a file that is not a JPEG or whose header ends before the start of scan (no image data).
4. **caption**: byte-identical to the caption rendered from `card.json` and `tags.txt` as written to disk, `written` a year range or an estimate with a `written.basis` key, at most five tags, no `#versforms`, no URL, at most 2,200 characters.

Tests: `tests/test_facsimile_post.py` (builds `diary1` twice and compares every byte) and
`tests/test_facsimile_branches.py` (every branch of `facsimile_post.py` and `facsimile_gate.py`: each
check failing alone and all four together, in the checker and in a built package; a held page; a
posted page never rebuilt; a queue built twice and rebuilt in place, byte for byte; every command).
To measure: `.venv/bin/pip install coverage`, then
`.venv/bin/python -m coverage run --branch --include='tools/facsimile_post.py,tools/facsimile_gate.py' -m unittest tests.test_facsimile_post tests.test_facsimile_palette tests.test_facsimile_branches`
and `.venv/bin/python -m coverage report -m` (100% of statements and branches on 2026-12-01).
`page --date` and `queue --start` take a real calendar date written YYYY-MM-DD only; the date names
the package folder, which the posting log reads.

## Platform limits (`facsimile_gate.check_limits`, issue #278)

The package must post in a minute, so the build holds it to Instagram's limits and the post
format (one 1080 x 1350 image, #253) before the author opens it. These are not part of the author's four-check
gate: the gate says whether a page may go out, the limits whether the package as built can be
posted as it is. The report is `limits.txt`, `N name PASS|FAIL  detail`, one line per limit:

| # | Limit | Fails when |
|---|---|---|
| 1 | `size` | a slide is not 1080 x 1350 (read from the JPEG frame header), is not a readable JPEG, or is over 8,000,000 bytes |
| 2 | `scale` | a slide shows the scan above its true size: the drawn page is larger than the part of the scan it shows, or (where a slide has one) the backdrop's scan is larger than the scan; or a page slide has no geometry |
| 3 | `caption` | `caption.txt` is over 2,200 characters |
| 4 | `tags` | more than 5 hashtags, counted in `tags.txt` and in the caption (the larger count); five on posts and reels since December 2025, from secondary sources only (see "Sources for the limits") |
| 5 | `slides` | no slides, or more than 10 |
| 6 | `alt` | `alt.txt` lacks a non-empty `Slide N: ...` line for a slide, has one for a slide that does not exist, repeats one, is out of order, or a text is over 100 characters (the composer's limit, secondary source only; see "Sources for the limits") |
| 7 | `metadata` | a slide carries Exif/XMP, ICC, IPTC, another APPn or a comment segment (the gate's parser) |

The build records each page slide's geometry in `manifest.json` `slides`: `scan` (the scan's true
size), `source` (the part drawn: the whole page or a half), `drawn` (its size on the slide) and
`backdrop` (the scan's size in a blurred backdrop; the grey post has none, so the key is absent). `limits DIR` re-checks a built package from
its files alone, taking the scan's true size from this repository's `site/img/p/<page>.jpg`, never
from the manifest; it exits 0 when every limit passes, 2 when one fails (each named on stderr),
64 when the folder is not a package. `queue` skips a page over a limit with the reason
`platform limits failed: <check>: <detail>`; `rebuild-queue` prints `limits pass|fail`; the
posting log holds a package whose manifest says `"limits": "fail"` as it holds a gate failure;
`public_audit.py` requires a `limits.txt` with every limit `PASS` and re-checks the files.
Rebuilding the same page with the same inputs gives byte-identical files, `limits.txt` included.

### Sources for the limits (#453)

One row per limit constant in `tools/facsimile_gate.py`; `tests/test_facsimile_limits.py` fails when a
constant has no row or its figure here differs from the code. Primary sources are Meta's own
developer documentation: the IG User Media reference
(<https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media>,
"media" below) and the Content Publishing guide
(<https://developers.facebook.com/documentation/instagram-platform/content-publishing>, "publishing" below).
The Instagram Help Center pages (help.instagram.com) are rendered by script and could not be read
from the cloud session on the date below, so none is cited. Where a primary figure is looser than the code,
the code keeps its figure: nothing is loosened.

| Constant | In code | Primary source says | Source | Date read | Note |
|---|---|---|---|---|---|
| `CAPTION_MAX` | 2200 | "Maximum 2200 characters, 30 hashtags, and 20 @ tags." | media, `caption` | 2026-12-02 | Same figure. |
| `TAGS_MAX` | 5 | 30 hashtags (the `caption` line above) | media, `caption` | 2026-12-02 | Looser in the API; five on posts and reels since December 2025 (Adam Mosseri's announcement, reported by Social Media Today and Betanews, 2025-12-19): **secondary source only**. Kept at 5. |
| `PLATFORM_TAGS_MAX` | 5 | 30 hashtags (the `caption` line above) | media, `caption` | 2026-12-02 | As `TAGS_MAX`: **secondary source only** for five. Kept at 5. |
| `SLIDES_MAX` | 10 | "Carousels can have up to 20 total images, videos, or a mix of the two." / "Carousels are limited to 20 images, videos, or a mix of the two." | media; publishing | 2026-12-02 | Looser (20). Kept at 10; the post format is one image (#253). |
| `ALT_MAX` | 100 | "Alternative text, up to 1000 character, for an image." | media, `alt_text` | 2026-12-02 | Looser in the API (1,000). The composer's "about 100" is **secondary source only** (#253 findings). Kept at 100; `facsimile_post.ALT_MAX` is the same figure. |
| `SLIDE_SIZE` | 1080 x 1350 | "Must be within a 4:5 to 1.91:1 range"; "Minimum width: 320"; "Maximum width: 1440"; "Format: JPEG" | media, image specifications | 2026-12-02 | 1080 x 1350 is exactly 4:5 and inside the width range; the code is stricter (one exact size, JPEG only). |
| `SLIDE_BYTES_MAX` | 8,000,000 | "File size: 8 MB maximum." | media, image specifications | 2026-12-02 | Added by #453: no file-size limit was enforced before. 8 MB read as 8,000,000 bytes, the stricter reading. |

Also in the sources and not a constant here: the caption's 20 @ tags (the caption the build writes holds
none), and "Instagram accounts are limited to 100 API-published posts within a 24-hour moving period"
(publishing; the same page also says 50 for carousels). The author posts by hand, a few a day. `scale` and
`metadata` are this tool's own rules, not platform limits.

Tests: `tests/test_facsimile_limits.py`.

## Pages with copied passages (#409)

A page whose transcription holds a copied passage (`[[quoted passage: SOURCE; begins ..]]`) is cleared
for the queue and the hand-off batch by the author's standing ruling
(`release/facsimile/rulings.json`; 2026-12-01, confirmed 2026-12-14). It is held where the Studio
records a choice other than `post` for it: his Studio decision
`quoted-<page>`, read from the `--db` export like `vis-<page>`. He
records it in Studio → Decisions → "Pages with copied passages": one row per such page with its
thumbnail and one scan crop beside each source as transcribed. Each crop is labelled with its
canonical line id (`page-block-line`) and opens that highlighted region on the full scan when tapped
or activated with Enter or Space. When
the source line has no box, the Studio shows the full thumbnail labelled "no region" instead of
inventing geometry. The row has two choices, Post and Hold, neither preselected. A
recorded choice other than `post` holds the page. With no choice recorded, or without `--db`, the
standing ruling clears it; if the rulings file is absent, every such page without `post` is held.
Before the ruling, the author had decided (2026-10-26) that copied passages are cited by source and
opening words only and that such pages need his review before release, and #253 left them for him to
check. The ruling lifts that hold for the facsimile post.

    python3 tools/facsimile_post.py quoted [--db EXPORT] [--json FILE]

lists every page holding a copied passage in notebook order: its place, permanent id, page, whether
it is held or cleared (by the standing ruling or his Studio decision), whether it is also flagged, and
the sources as transcribed (up to the first semicolon; never the copied words). With `--json`, each
page also has `passages`, one entry per marker with `source`, the canonical `line` id (the same id the
Studio shows, kept when an empty block precedes it) and its normalized `box` from the line's canonical
`geometry.studioBox` (or `null` when that geometry is unavailable). The Studio cuts these regions in the browser from its existing full scan tier,
rather than adding derived files: that keeps the private display tied to the same line-box data and
adds no scan or crop under the public `site/` tree. The queue's skip
line reads `copied passage, held until the author clears it (SOURCE · ...)`; `page` builds a held
page by hand with a note on stderr, and the batch leaves it out; `queue --rebuild-queue` reports
`held:` beside a rebuilt package whose page is held. The notebook map's `copied` column marks these
pages. The hold is not a lighter-gate check: `gate.txt` keeps its four lines. Nothing here
clears a page. Tests: `tests/test_facsimile_quoted.py`; the Studio rows in
`tests/test_waiting_browser.mjs`.

## Flagged pages (`tools/flagged_review.py`)

`studio/data/review.json` flags 32 pages for visibility with no recorded reasons. The author ruled that
they are posted (2026-12-01, confirmed 2026-12-14; `release/facsimile/rulings.json`), so the queue holds
one only where the Studio records another choice for it or its spread card. Whether any is removed from
the public repository is still open (issue #207). This tool reports checkable facts and decides nothing.

    python3 tools/flagged_review.py report --db EXPORT [--date YYYY-MM-DD] [--pages A,B] [--json FILE]
    python3 tools/flagged_review.py sheet  --db EXPORT [--date YYYY-MM-DD] [--pages A,B] [--out FILE]
    python3 tools/flagged_review.py apply  CHOICES.json --db EXPORT [--out PACK_DIR] [--at ISO] [--write]

For each flagged page, in notebook order:

- **share**: the pieces and non-poem items written on the page (id and kind), the other pages
  each piece also appears on (and whether those are flagged), the facing page of the same spread
  and its pieces, and the flag keys naming the page or its spread (`vis-<page>`, `vis-<page>-spread`).
- **gate**: the four lighter-gate checks, from a real package built for the page into a temporary
  folder and deleted. `people` fails for a flagged page only where the Studio records a choice other
  than `public` (or the rulings file is absent); without `--db`, `exposure` fails (the Studio sort is not read).
- **files**: for `site/img/p`, `site/img/i`, `site/img/m` and `studio/img/thumbs`: pixel size,
  bytes, the first 16 hex digits of the sha256, and any Exif/XMP, ICC, IPTC, other APPn or comment
  segments; plus the image-lineage status of the archival original.
- the author's `vis-<page>` decision when the export holds one.

`sheet` writes one self-contained HTML file, by default `release/review/flagged-pages.html`
(git-ignored, `noindex`, no external requests, nothing links to it). It refuses to write under
`site/`, `studio/`, `studio-cf/`, `playground/` or `release/posts/`. One row per page: the
thumbnail (embedded), the facts, and three choices: post, withhold, remove from the public
repository. None is preselected. Marks are kept in that browser; **Save choices** downloads
`flagged-pages-choices.json` (`{"choices": {"<page>": "post" | "withhold" | "remove" | null}}`).
Acting on the choices is `apply` (below); removing files stays the author's own step.

### Carrying the choices into the Studio (`apply`)

    python3 tools/flagged_review.py apply CHOICES.json --db EXPORT [--out PACK_DIR] [--at ISO] [--write]

A dry run unless `--write` is given. It reads the saved `flagged-pages-choices.json` and:

- **validates** it: only the 32 flagged pages, only `post`, `withhold`, `remove` or `null`. An
  unknown page, a page that is not flagged, any other value, or a file without a `choices` object
  exits 2 and names the entry. A `null` page is left as it is; a flagged page missing from the
  file is listed as not in the file and left as it is.
- **Studio decisions**: the decision documents the choices imply, in the form the Studio writes
  (`{"choice", "note", "at"}`): `post` → `public`, `withhold` → `private`, `remove` → `private`
  (a page to be removed is held like a withheld one until its files are gone). One document for
  `vis-<page>` (the key the gate reads) and one for each flag key naming the page (the Studio's
  card, e.g. `vis-diary37-spread`). A key already holding that choice gets none; an existing note
  is kept. `--at` sets the timestamp (default now, UTC). With `--write` the documents go to
  `PACK_DIR/decisions/<key>.json` (default `release/review/flagged-pages-pack`, git-ignored; the
  folder must be missing or empty). Nothing is uploaded and no database is written: the author
  imports the pack with `python3 studio-cf/import_export.py PACK_DIR --dry-run`, then
  `--sql-out FILE --remote` and the printed command. `--out` is refused under `site/`, `studio/`,
  `studio-cf/`, `playground/` or `release/posts/`.
- **Removal plan**, for each page marked `remove`: every tracked file named for the page (the image
  tiers under `site/img/`, `studio/img/thumbs/`, their `manifest/` shards, playground snapshots,
  `source/prosody/<page>.json`, ...) and every tracked text file that names the page as a whole
  token (`site/data/*.json`, `images-*.json`, `source/scan-inventory.json`, `source/canonical.json`,
  `studio/data/review.json`, docs, tests, ...), with the page's spread scan and facing page, and the
  git-history fact: a file deleted now stays in every earlier commit of this public repository (and
  of the published site repository); a full removal needs a history rewrite, which is the author's
  call. The plan is printed; with `--write` it is also saved as `PACK_DIR/REMOVAL-PLAN.txt`
  (`import_export.py` passes over `.txt` files). **Nothing is ever deleted**, with or without
  `--write`.
- **Summary**: counts per choice, and the pages the queue would then release (`public`: the gate's
  `people` check passes), hold (`withhold`) or skip (`remove`). For each page marked post it names
  whatever the queue would still hold it for, read with the pack's decisions in place through the
  queue's own pre-gate check (`facsimile_post.before_gate`): that check holds a flagged page unless
  `vis-<page>` is `public`, and a page with a copied passage unless `quoted-<page>` is `post`, in both
  cases from the Studio or the standing ruling.

Exit codes for `apply`: 0 done, 2 choices file invalid, 3 inputs unreadable, 64 usage or refused
output folder.

No poem text is read into the report or the sheet. Exit codes: 0 written, 3 inputs unreadable,
64 usage. Tests: `tests/test_flagged_review.py`.

## Auditing what readers see (`tools/public_audit.py`)

A read-only check of the author's rule that nothing a reader sees is AI-written creative or
interpretive text. It never corrects a line, changes a review or release list, or prints poem
text (lines are named `page-block-line` and counted).

    python3 tools/public_audit.py --db EXPORT --url https://versforms.pages.dev --workdir OUTSIDE_REPO/live \
        --posts OUTSIDE_REPO/posts --out OUTSIDE_REPO/public-audit.txt
    python3 tools/public_audit.py --db EXPORT --site BUILT_DIR      # a build_public.py / post_poem.py build

- Site: every published line is compared with the reading the repository would publish now
  (`author`, `superseded`, `unreviewed`, `differs`, `withheld`: a quotation block must keep its
  placeholder); a version carrying its own text (typeset, composite) is reported, not compared; page reading notes must be
  absent; `prov.verified` is checked against the line results; every image `alt` in `index.html`
  must be one of the uniform templates (`Page <label>`, `Spread, page <label>`,
  `Photograph, version <n>`), and the About panel must not print an empty scans source line once
  `prov.repo`/`commit`/`path` are removed; the pieces on the site are
  compared with `release/public.json`; reader-visible strings are listed with
  `post_poem.audit_strings` for the author to judge.
- Packages: file hashes against `manifest.json`, `card.json` fields exactly
  `facsimile_post.CARD_FIELDS` then a `record` that matches `schemas/card-record.schema.json` and
  gives the provenance of every displayed field, caption = opening line + card + tags, tags = the five derived from the record
  (`facsimile_post.tags_for`), one slide, alt text = the one-line machine template filled from the card, four PASS lines in `gate.txt`, every limit PASS in
  `limits.txt` and the limits re-checked from the files. `_superseded/` is skipped.
  The card's `fixity` must be this repository's scan of the manifest's page. Other card values are
  not re-derived from the record: the audit catches edits after the build, and a package that is
  in doubt is rebuilt with `facsimile_post.py page` and compared byte for byte.

Exit codes: 0 no findings, 2 findings, 3 inputs unreadable, 64 usage. Tests: `tests/test_public_audit.py`.

## The public-content guard (`tools/public_guard.py`)

The audit above reads what a reader sees; the guard (issue #299) reads what a change adds to this
public repository, and `tools/ci_local.py` runs it as the `public-guard` suite, so a change that fails
it fails the gate.

    python3 tools/public_guard.py                 # merge-base with origin/main .. the working tree
    python3 tools/public_guard.py --base REF      # REF .. the working tree, and the commits REF..HEAD

It checks the files added or changed since the base (committed, staged, unstaged and untracked files
that are not ignored), the lines each one adds, and the commit messages since the base. A line that
already sits unchanged in the base version of the same file is not new and is not checked. Rules:

| rule | fails |
|---|---|
| `image-metadata` | an added or changed JPEG, PNG, WebP or GIF carrying metadata (JPEG segments as `facsimile_gate.jpeg_metadata_segments` names them; PNG eXIf, iCCP, tEXt, zTXt, iTXt, tIME; WebP EXIF, XMP, ICCP; GIF comment or application extensions), or one that cannot be parsed |
| `raw-photo` | a camera original: a raw, HEIC or TIFF file, or an image still named as a camera names it (IMG_1234, DSC_1234, PXL_...) |
| `private-export` | a raw intake file (`match_witnesses.INTAKE_FILES`), an hOCR or Evernote export, a notes backup envelope, or a JSON line adding a key from `match_witnesses.FORBIDDEN_PUBLIC_KEYS` (less `title`, `text`, `lines`, `keywords`, which the corpus uses as ordinary field names) |
| `local-path` | a local filesystem path (a macOS volume or home folder, a Linux home folder, a scratch workspace, a Windows user folder, a file URL); a path already present in the base tree passes |
| `unreleased-text` | a line of an unreleased piece, or of a piece on a flagged page, outside the corpus data folders (`public_guard.TEXT_HOMES`: `source/`, `site/`, `studio/`, `studio-cf/`, `exports/`, `playground/`, `proto/`, `release/packets/`, `release/posts/`) or in a commit message. Released means listed in `release/public.json` or its page in `release/facsimile/posted.json`; flagged means listed in `studio/data/review.json`. Lines come from `source/canonical.json` (machine and reader text, and the author's corrections) and are compared case- and punctuation-blind; lines under four words or twenty characters are not compared |
| `personal-name` | an e-mail address (no-reply and example.com addresses pass), the surname of the author's recorded credit (the Studio's credit field in `studio/notes.html`) outside the full credit, or an author, credit, creator, artist, copyright or owner field, or a © line, naming anyone but that credit |

Each failure is one line, `<file>:<line>: <rule>: <what>`; line 0 means the whole file and commit
messages are named `commit:<sha12>:<line>`. The guard never quotes what it found (it may be poem
text, a path or a name), and its output is sorted, so the same change gives the same bytes. A test
fixture that needs a path, an address or a name assembles it at run time (see
`tests/test_public_guard.py`) rather than writing it out. Exit codes: 0 clean, 1 findings, 3 inputs
unreadable, 64 usage. Tests: `tests/test_public_guard.py`.
