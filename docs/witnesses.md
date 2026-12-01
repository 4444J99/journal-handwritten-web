# Witness model

Issue #268. The structure for every dated source that shows a piece existed: notebook scans,
Photos, iOS Notes and later notebooks (#199, #207: "multiple sources"; witnesses date earlier
writing; the author confirms each link). This is the structure only: the register is empty and
no private data is in the repository.

| Part | Path |
|---|---|
| Record schema | `schemas/witness-record.schema.json` |
| Register (source of record) | `source/witnesses.json` |
| Validation, chronology, sidecar build | `tools/witnesses.py` |
| Reader sidecar (generated) | `site/data/witnesses.json` |
| Reader layer | `site/witnesses-layer.mjs`, wired in `site/index.html` |
| Tests (fixtures only) | `tests/test_witnesses.py`, `tests/witnesses-layer.test.mjs` |

## A record

```json
{
  "id": "wit-photo-0001",
  "kind": "photo",
  "captured": {"value": "2015-03-14", "precision": "day", "source": "metadata"},
  "device": "phone model",
  "place": {"city": "city name", "country": "country name"},
  "link": {"pieceId": "p001", "versionId": null, "relation": "shows"},
  "status": "pending_review"
}
```

| Field | Values |
|---|---|
| `id` | `wit-` then lowercase words and digits joined by `-`; unique in the register |
| `kind` | `scan`, `photo`, `note`, `notebook` |
| `captured.precision` | `year` (`2015`), `month` (`2015-03`), `day` (`2015-03-14`), `time` (`2015-03-14T10:22[:05][Z\|±HH:MM]`), `unknown` (value `null`) |
| `captured.source` | `metadata` (the file's or app's own timestamp), `inscription` (a date written on the surface), `author` (stated by the author); `null` when unknown |
| `device` | device model, or `null` |
| `place` | `null`, or any of `city`, `region`, `country`: city level at most, no digits |
| `link.pieceId` / `link.versionId` | a piece in `site/data/j.json`; a version of it, or `null` for the piece as a whole |
| `link.relation` | `shows`: the witness shows the text. `predates`: the witness shows the surface before the text was on it |
| `status` | `pending_review`, `confirmed`, `rejected` |
| `decision` | `{"by": "author", "on": "YYYY-MM-DD"}`, present exactly when the status is `confirmed` or `rejected` |

Every key above except `decision` must be present, with `null` where a value is unknown; a
missing key is refused, not read as `null`. No other key is accepted anywhere in a record. Text, titles, folders, file names, local paths,
URLs, e-mail addresses, street addresses and coordinates have no field, and `device` and `place`
refuse values that look like any of them.

## Confirmation

Only the author confirms or rejects a witness, by editing its `status` and `decision` in
`source/witnesses.json`. No tool sets or changes either field; `template` always produces a
`pending_review` record, and a test fails if code in `tools/witnesses.py` or
`site/witnesses-layer.mjs` assigns a status. Only `confirmed` records are used by the chronology
and only they reach the reader sidecar.

## Chronology: order and bounds

`python3 tools/witnesses.py chronology [--piece P]` prints, for each piece with a witness:

- `witnesses`: the confirmed witnesses in order: by the start of the captured interval, then its
  end, then kind (scan, photo, note, notebook), then id; undated witnesses last. Each shows
  `from`/`to` (its interval) and whether it `bounds` the date.
- `earliest`: the earliest possible date. It is the largest interval start among confirmed
  witnesses that `predate` the piece as a whole (`versionId` null): the text was not yet on the
  surface then.
- `latest`: the latest possible date. It is the smallest interval end among confirmed witnesses
  that `show` the piece or any of its versions: the text existed by then.
- Each bound gives `date`, a `rule` line and its `evidence`, naming every witness that sets it
  (ties list all of them). With no such witness the date is `null` and the rule says so.
- `consistent`: `false` when the earliest bound falls after the latest one, which means some
  confirmed witness is wrong.
- `versions`: the same bounds per version. Only witnesses linked to that version show it; a
  witness that predates the version, or the whole piece, bounds its start.
- `unconfirmed`: how many records for the piece are still `pending_review`.

Intervals follow precision: `2015-03` runs from 2015-03-01 00:00:00 to 2015-03-31 23:59:59.
Times compare as recorded wall-clock time; an offset is kept in the record but not applied.

Two-Clock Rule (docs/decisions.md, 2026-11-25): a scan's date is when the page was digitized,
never a bound on when it was written. Scan witnesses are listed in order but never set a bound.

## Reader view

In the reader's Versions menu, a **Witnesses** button appears only when the piece in view has a
confirmed witness. Tapping it opens a table of those witnesses in order with the columns Date,
Source, Relation, Version, Device, Place. With no confirmed witness there is no button and no
view. The sidecar is not copied by `tools/build_public.py`: whether device and place appear
publicly is still an open author question (docs/decisions.md, open question 8).

## Procedure

1. `python3 tools/witnesses.py template --kind photo --piece p001 [--version V] [--relation predates]`
   prints a blank pending record; fill in the id, date, device and place, and add it to
   `source/witnesses.json`.
2. `python3 tools/witnesses.py validate` checks every record and every link against
   `site/data/j.json`.
3. After the author confirms records: `python3 tools/witnesses.py build --write`, then
   `python3 tools/check.py --write`.
4. `python3 tools/check.py` fails while the register is invalid (including a register that is
   not a JSON object, such as `null`) or the sidecar is out of step.
