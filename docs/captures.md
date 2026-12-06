# Capture records

`tools/ingest_captures.py` turns photo capture metadata into one record per distinct image file and
binds each record to a notebook page id. It is step 3 of the plan in
`docs/chats/2026-11-28-variorum-architecture-review.md`. Shape: `docs/schemas/capture-v1.schema.json`
(readable companion; the executable validator is `validate_record` in the tool). Records live in
`source/captures/`, one JSON file per capture, named after the record id.

## Use

```
python3 tools/ingest_captures.py --folder DIR [--pages-map map.json]    # dry run
python3 tools/ingest_captures.py --export export.json --write
python3 tools/ingest_captures.py --folder DIR --write --force
python3 tools/ingest_captures.py validate
```

- Input is either a folder of images (EXIF read with Pillow; `exifread` is not used) or a JSON export:
  `{"captures": [{"file", "page", "sha256", "bytes", "width", "height", "exif": {...}, "city"}]}`.
  `tests/fixtures/captures/export.json` is a synthetic example.
- The page id is the file stem unless `--pages-map` (file name to page id) or the export's `page` says
  otherwise (an export entry without a `page` key uses its `file` stem; `"page": null` makes it unbound). Page ids are checked against `source/scan-inventory.json`; `--any-page` skips that check.
- Dry run unless `--write`. Image bytes are read to fingerprint them and read their EXIF; they are never
  modified, copied or stored.
- Idempotent: a record identical to the one on disk is left alone. A record that differs is refused unless
  `--force`.
- Identical file content under several names yields one record. Their metadata is merged whatever the
  order (gaps filled); conflicting values, or the same content bound to two pages, are an error.

## What a record holds

Fingerprint (`sha256` of the file bytes) and id (`capture:` plus its first 16 hex digits), byte count, page
id, pixel dimensions, device make and model, an allow-listed set of EXIF fields, optional city, the date
evidence, and a sorted list of uncertainties (`no-capture-date`, `no-device`, `no-dimensions`,
`unbound-page`, `date-fields-disagree`, `image-unreadable`). An image Pillow cannot decode (for example HEIC, which has no decoder here) is flagged `image-unreadable`; give such files through a JSON export instead. Missing EXIF is recorded as an uncertainty, not guessed.

## Dates and evidence

Each date field found (`DateTimeOriginal`, `DateTimeDigitized`, `DateTime`) is kept in `evidence` with its
source; `captured` is the best one, or `unknown` with a null value. File modification times are never read.
A capture date is when the photo was taken. It does not bound when the text was written (Two-Clock Rule,
`docs/dates.md`), and nothing here confirms a witness: `source/witnesses.json` stays the author's.

## Privacy

GPS coordinates are never stored. When the input carries them (EXIF GPS block, or `gps`, `latitude`,
`longitude` keys in an export) they are discarded and the record notes `"dropped": ["gps"]`. Place is a
city name only, and only when the export states one. Device precision is make and model. Records hold no
file names, paths or text from the pages.
