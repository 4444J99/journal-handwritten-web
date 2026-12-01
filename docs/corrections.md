# Corrections log

Issue #279. The author said the transcription is used with uncertain readings marked and
corrections logged as they arrive. This is the log: a dated, append-only record per piece of each
correction the author makes, a command that carries it into everything that shows the text, and a
report of what is out of date with it.

| Part | Path |
|---|---|
| Log (source of record), one file per piece | `source/corrections/<pieceId>.json` |
| Shape | `schemas/corrections-log.schema.json` |
| Validate, add, apply, report | `tools/corrections.py` |
| Gate step | `tools/check.py` (`corrections:`) |
| Tests (temporary copies only) | `tests/test_corrections.py` |

The folder ships with no entry. Only the author's own corrections enter it, and no tool proposes,
completes or ranks a reading.

## An entry

```json
{"n": 1, "date": "2026-12-01", "at": "2026-12-01T15:04:05Z", "line": "diary1-0-2",
 "was": "the reading shown before", "now": "the author's reading",
 "source": {"kind": "notebook", "ref": null}, "by": "author", "prev": null}
```

| Field | Values |
|---|---|
| `n` | position in the file, from 1, no gaps |
| `date` | the day the author made the correction, `YYYY-MM-DD` (default when adding: today, America/New_York) |
| `at` | the UTC moment it was recorded, `YYYY-MM-DDTHH:MM:SSZ`; never earlier than the entry before it |
| `line` | a line id of `source/canonical.json` in a version of the piece; transcribed; not a quotation |
| `was` | what the reading was: the reading every surface showed before (the line as transcribed, the author's earlier review, or the line's previous entry) |
| `now` | what it is now: the author's reading, one line, in the transcript markup (`[[struck: ]]`, `[[ins: ]]`) |
| `source.kind` | where it came from: `notebook` (the author re-read the page), `studio` (entered in the Studio), `message` (the author's written message), `recording` (the author reading aloud) |
| `source.ref` | `null`, or a short reference such as a chat record name or an issue number; no URL, e-mail address or local path |
| `by` | always `author` |
| `prev` | `null` for entry 1; otherwise the `sha256:` digest of the entry before it (JSON with sorted keys, no spaces) |

The file is written by `add` in a fixed layout: header keys, then one entry per line. A file in
another layout, an entry edited or removed after the fact, a gap in `n`, a broken `prev`, an
unknown key or value fails validation, and so does a log file that no longer holds an entry the
review history records as applied from it (a removed, emptied or deleted log). A line is logged under one piece only. Because `add` fills
`was` from what the line shows, a line's entries normally chain: each `was` is the `now` before it.

## Commands

```
python3 tools/corrections.py add --piece p001 --line diary1-0-2 --now-file reading.txt --source notebook
python3 tools/corrections.py apply [--db exports/<export>] [--posts release/posts] [--backup DIR]
python3 tools/corrections.py report [--db exports/<export>] [--posts release/posts] [--json FILE]
python3 tools/corrections.py validate
python3 tools/check.py --write && python3 tools/check.py
```

**add** records one correction. `was` is filled with the reading the line shows now (or with
the last logged reading not yet applied); `--was` only guards it and refuses on a mismatch. The
author's reading is given with `--now-file` (one line; a final newline is dropped) or `--now`
(shell history keeps arguments, so the file is preferred). `--ref`, `--date` and `--at` are
optional. It prints the entry number and line id, never the text.

**apply** carries every entry not yet applied into the canonical source and rebuilds:

| Surface | What changes |
|---|---|
| Canonical source, `source/canonical.json` | the line's author review: `corrected` with the entry's text, or `confirmed` when the text returns to the line as transcribed; one review-history event per entry, provenance `source/corrections/<piece>.json` and the entry's digest |
| Reader, `site/data/j.json` (and `studio/data/review.json`, `studio/data/notes-versions.json`) | rebuilt by `tools/source_foundation.py`'s data build; the reader shows `acceptedReadings` |
| Card measurements, `source/prosody/<page>.json` | rewritten for each page holding a logged line (words, characters, syllables on the card and in the caption) |
| Editions and the reader's card index, `site/edition/`, `site/data/cards.json` | rebuilt by `tools/build_edition.py`; a piece whose line now holds an unresolved mark loses its edition |
| Search, `site/data/search.json` | rebuilt by `tools/search_index.py` |
| Facsimile packages, `release/posts/` (caption, alt text, card, slides) | with `--db`: every unposted package on a page holding a logged line whose caption, alt text or card differs is rebuilt in place, from the export with the logged readings laid over it; a posted package is never rebuilt. Without `--db` packages are left as they are, so their gate keeps the Studio checks |

It writes a file only when its bytes change, and a second run changes nothing. Git history is the
backup of the canonical source; `--backup DIR` also copies it to an empty folder first. After
`apply`, run `python3 tools/check.py --write` (the manifest shards cover `site/` and `studio/`) and
commit the log with what it changed.

`apply` never overwrites a reading set elsewhere. Unapplied entries apply from the one whose `was`
is the reading shown now, through the end of the line's entries, each `was` being the `now` before
it. When the line shows something else (the reading changed outside the log, for example by a later
Studio review), `apply` leaves the line as it is and lists it as `left`; `report` and
`tools/check.py` name it. The author then either logs a further correction (`add` fills its `was`
from what is shown) or adopts the shown reading into the log: `add` with exactly the reading shown
now as `now` records an entry from the log's last reading to it. Entries that end on the reading
shown now apply without changing any text, so the log, the history and every surface agree again. Unapplied entries from before that change stay in the
log, never apply, and are listed by `report` as superseded.

**report** lists, per piece with a log, each place out of date with the log, by line id, surface
and file, never with the text: `source` (entries not applied, or changed outside the log), `reader`,
`card` (measurements or the card index), `edition`, `search`, `package` (with a package folder;
a posted one is marked "never rebuilt") and `studio-export` (with `--db`, when the export holds
another reading). Exit 1 when any piece is out of date.

`tools/check.py` runs the report without packages or an export, so a commit whose log is not
applied, or whose reader data, card measurements, card index, editions or search index do not show
the logged readings, does not pass.

## What the log does not do

- It does not mark uncertain readings (#280) or change line geometry.
- It does not change a Studio database. A Studio export that still holds the older reading is
  named by `report --db`; packages built through `apply --db` use the logged reading.
- It does not apply to quotation lines or untranscribed lines; those are refused.
