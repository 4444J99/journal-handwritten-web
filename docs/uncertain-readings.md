# Uncertain and illegible readings

Issue #280. One marking for a reading the transcription cannot settle, checked by
`python3 tools/check.py` and named the same way wherever it is shown.

## The marking

Inline, in the line's own text:

| Form | Meaning |
|---|---|
| `[[?]]` | illegible: something is written here that cannot be read |
| `[[? reading]]` | uncertain reading: the reading given is the best one, but not certain |

Rules: exactly one space after the `?` of an uncertain reading; the reading is not empty and has
no space at either end; an uncertain reading may hold struck or inserted text but never another
`[[?`; `[[?]]` may sit inside struck or inserted text.

Short form inside revision marks: `[[struck: ?]]` and `[[ins: ?]]` mean an illegible struck or
inserted passage, the same as `[[struck: [[?]]]]` and `[[ins: [[?]]]]`, and count as illegible.
The machine transcription wrote it that way on about 50 lines; writing it out in full would
rewrite those readings and make their reviews stale (see below), so the short form stays valid.

This is the form the docs and tools already used: the Studio editor's buttons and help line
(`[[?]] illegible · [[? x]] uncertain`), the edition's refusal of unresolved marks
(`docs/edition.md`), the search index's exclusion of unsettled lines (`docs/search.md`), and the
reader's and coordinates' parsers. Every mark in the repository's texts already used it.

## What was found

A survey of every place the repository records an uncertain or illegible reading (2026-12-01):

| Where | What | Count (`[[?]]` / `[[? x]]`) |
|---|---|---|
| `source/canonical.json` line readings | inline `[[?]]` / `[[? x]]` | 88 / 73 occurrences in the file (machine and reader texts of each line) |
| `studio/data/review.json` lines | inline | 45 / 35 |
| `site/data/j.json` blocks | inline | 43 / 32 |
| `studio/data/poem-records.json` | inline, copied from review lines | 43 / 34 |
| per-page `u` notes (`j.json` `u`, `review.json` `uncertain`, canonical `uncertainty`) | prose beside the text naming a word and what its letters resemble | 312 notes on 109 pages |
| `[[struck: ?]]` / `[[ins: ?]]` in `studio/data/review.json` | short form of an illegible struck or inserted passage | 51 (about 50 lines; 6 of them have canonical reviews) |
| other conventions (`[?]`, `[illegible]`, `[unclear]`, `[[illegible`, `[[?x]]`, `[[ ?]]`) | none | 0 |

What differed was how the marking was read and named:

- The Studio read `[[?x]]` (no space) as an uncertain reading; the reader and coordinates read it as
  plain text. Now both read only `[[? x]]`, and the check refuses `[[?x]]`.
- The reader gave the illegible gap a name for assistive technology (`illegible`) but not the
  uncertain reading; the coordinates view the same. Both now name it `uncertain reading`.
- `[[struck: ?]]` and `[[ins: ?]]` were an illegible gap in the Studio but a struck or inserted
  question mark in the reader, the coordinates view and the edition, and the counts missed them.
  All now treat them as illegible (found in review of #297).
- The edition called an uncertain reading "a guessed reading"; it is now "an uncertain reading".
- Neither editor refused a malformed mark. The Review tab and the Verify tab now refuse to save
  one (`Write [[?]] for illegible, [[? reading]] for uncertain — not saved`).

## How each surface shows it

| Surface | Illegible `[[?]]` | Uncertain `[[? reading]]` |
|---|---|---|
| Reader (`site/index.html`) | dotted gap, named `illegible` | the reading with a dotted underline, named `uncertain reading` |
| Coordinates (`site/reader-coords.js`) | dotted gap, named `illegible` | dotted underline; the word's label ends `uncertain reading` |
| Studio (`studio/index.html`) | dotted gap, titled `illegible` | dotted underline, titled `uncertain reading` |
| Typeset edition (`tools/build_edition.py`) | the line is not printed: "an illegible mark" | the line is not printed: "an uncertain reading" |
| Search (`tools/search_index.py`) | the line is not indexed | the line is not indexed |
| Catalogue card, caption, alt text (`tools/facsimile_post.py`) | never shown: they carry metadata and counts only, no line of the poem | the same |

The edition and search print only settled readings, so a mark keeps a line out until the author
resolves it. The card's `state.open` field counts the page's `u` notes, as before
(`docs/facsimile.md`); the author declined a READINGS line with an uncertain count on the card
(docs/decisions.md, 2026-11-29), so the card gains no field.

## The `u` notes are not converted

The `u` notes are machine-written review notes beside the text, not a marking in it. Only 5 of the
312 name a word that is already inside an inline mark. Converting the rest into inline marks would
rewrite the machine reading of about 300 lines. Every author review of those lines would then
become stale (gate ii compares a review's `original` with the current reading), and every source
fingerprint would change. That is a change to the readings themselves, which a worker must not
make on the author's behalf. The notes stay where they are: in the Studio beside each page, as
the card's `open` count, and out of every public build.

## Counts

- `python3 tools/uncertain_readings.py report [--json] [--pieces p001,p002]`: per piece, the
  uncertain and illegible readings in the text it reads now (a current correction, else the
  machine reading), and how many of its lines hold one. A line shared by two versions counts once.
- `tools/release_readiness.mjs` shows the same counts per piece from a database export
  (`uncertain U illegible I`; docs/release-readiness.md).

## Check

`python3 tools/check.py` (step `uncertain readings`) and `python3 tools/uncertain_readings.py check`
scan the canonical readings (machine and reader texts), the canonical current corrections, the
Studio's lines and the reader's blocks and accepted readings. A problem names where it is
(`source/canonical.json line diary1-0-0: ...`), never the text.

The grammar lives in `tools/uncertain_readings.py` and, for the Studio and the readiness report, in
`studio/verify-flow.mjs`; `tests/fixtures/uncertain-readings.json` holds the cases both must
agree on.
