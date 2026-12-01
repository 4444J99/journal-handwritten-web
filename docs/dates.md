# Date ranges

Issue #284. One range of writing for every piece and every version, computed from the evidence
the repository holds, never narrower than that evidence supports. The card, the caption and the
reader all read this one computed value.

| Part | Path |
|---|---|
| Computation, check, report | `tools/date_range.py` |
| The computed value (generated) | `site/data/dates.json` |
| Card and caption | `tools/card_fields.py` `date_estimate` (record), `tools/facsimile_post.py` (rows, caption) |
| Reader | `site/dates-layer.mjs`, wired in `site/index.html` (the **Dates** button in the Versions menu) |
| Tests | `tests/test_date_range.py`, `tests/dates-layer.test.mjs`, `tests/test_card_fields.py` |

```
python3 tools/date_range.py build [--write]    # site/data/dates.json (dry run without --write)
python3 tools/date_range.py show [--piece P]   # ranges with the evidence that sets each bound
python3 tools/date_range.py report [--strict]  # pieces whose currently shown date disagrees
```

`python3 tools/check.py` fails while `site/data/dates.json` is missing or out of step with its
evidence. After any change to the evidence: `build --write`, then
`python3 tools/build_edition.py --write` (the reader's card rows), then `python3 tools/check.py --write`.

## Evidence

Per version (a version sits on one or more notebook pages):

| Source | Where | Bounds |
|---|---|---|
| Set estimate | `release/facsimile/set-C.json` `time.written`, a spread's `written` override where one is given | both ends, for every page of the notebook |
| Chronology window | `source/chronology.json`: a `photo_anchored` or `interpolated` window for the piece on that page (`card_fields.chronology_windows`). Notebook order and dated neighbouring pages count here: an interpolated window names the photos either side | both ends |
| Witness | confirmed records in `source/witnesses.json` (`tools/witnesses.py`). A date the author wrote or stated is a witness whose `captured.source` is `inscription` or `author` | `predates`: earliest; `shows`: latest |

On each page the set estimate and the chronology windows narrow one another (largest start,
smallest end). A version on several pages runs from the earliest of its pages' starts to the
latest of their ends. Witnesses of the version, or of the piece as a whole, then narrow that.
Witness times are taken to the day, which never narrows a bound.

A piece's range is that of its first writing: the earliest of its versions' earliest dates and
the earliest of their latest dates (the piece existed once any version did), narrowed by
witnesses of the piece as a whole. If any version's start is open, the piece's start is open.

A page's range (the card) runs from the earliest start to the latest end of the versions on it.
A page that carries no reader piece (its writing is listed only in the Studio's review list) keeps
its own set estimate.

Considered and never used as a bound (listed in the file's `excluded`):

- the scan time and the spreads' file times, and scan witnesses (Two-Clock Rule, docs/decisions.md 2026-11-25);
- the scan device, which carries no date of writing;
- folder and file names, which carry no date (private folder names are kept out of the repository);
- notebook order on its own: versions of one piece sit on pages far apart in the notebook
  (`site/data/j.json` groups), so order counts only through a dated window in `source/chronology.json`;
- witnesses the author has not confirmed.

## The file

```json
{
 "format": "versforms-dates", "formatVersion": 1, "generator": "date-range/1",
 "excluded": [{"source": "scan time", "reason": "..."}],
 "pieces": [{
  "pieceId": "p001",
  "earliest": {"date": "2014-01-01", "rule": "...", "evidence": [
    {"source": "set", "ref": "release/facsimile/set-C.json time.written", "value": "2014/2015 est.", "basis": null}]},
  "latest": {"date": "2015-12-31", "rule": "...", "evidence": ["..."]},
  "state": "range", "span_days": 730, "unconfirmed": 0,
  "versions": [{"versionId": "p001-diary1-0", "pages": ["diary1"], "earliest": {}, "latest": {}, "state": "range", "span_days": 730}]
 }],
 "pages": [{"pageId": "diary1", "earliest": {}, "latest": {}, "state": "range", "span_days": 730, "pieces": ["p001"]}]
}
```

| Field | Values |
|---|---|
| `date` | `YYYY-MM-DD`, or `null`: open, no evidence sets this end |
| `evidence` | every item that sets the bound (ties list all); empty exactly when `date` is `null` |
| `evidence[].source` | `set`, `chronology`, `witness` |
| `evidence[].ref` | the file and key, `<piece> <page>` for a window, or the witness id |
| `evidence[].value` | the estimate text, the window `start..end`, or the witness's captured value |
| `evidence[].basis` | the set's `written.basis`; the window's basis and anchors; the witness's kind and relation |
| `state` | `day` (both ends equal), `range`, `open` (an end is `null`), `conflict` (earliest after latest: some evidence is wrong; nothing is resolved by code) |
| `span_days` | days from earliest to latest inclusive, or `null` when open or in conflict |
| `unconfirmed` | the piece's witness records still `pending_review` |
| `pages[]` | every notebook page in reader order with its range (what the card shows) and the pieces on it |

The same inputs give the same bytes; nothing reads the clock.

## Where it is shown

- **Card and caption.** The card's `time` rows `earliest`, `earliest.basis`, `latest`,
  `latest.basis`, `precision` come from the page's entry in `pages` (`date_range.page_range`, `card_fields.date_estimate`); `precision`
  is the state. An open end is shown as `null`. The caption is the card as text.
- **Reader.** In the Versions menu a **Dates** button appears when the piece in view has an entry.
  Tapping it opens a table: the piece, then each version, with Earliest, Earliest from, Latest,
  Latest from and State. An open end reads `Open`. The labels are plain field names; no text is written about the piece.
- The public build (`tools/build_public.py`) does not copy `site/data/dates.json`; released pages
  carry their dates on the card (`data/cards.json`).

## Disagreements

`report` lists every place a date is shown that does not match the computed value:

- `site/data/cards.json`: a page's `earliest`, `latest` or `precision` row differs from the page's range;
- `release/posts/<date>/vf-NNNN/card.json` (local packages): the same, for each package;
- `site/data/j.json` a version's own date `d` (the reader's version label) outside the version's range;
- `time.written <version>`: the evidence conflicts with the set's written estimate.

Each line names the piece, where the date is shown, the shown value and the computed one.
`--strict` exits 1 when there is any. The report reads only; correcting a shown date or the
evidence is the author's decision.
