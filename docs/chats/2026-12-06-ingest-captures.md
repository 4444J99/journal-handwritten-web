# Capture metadata ingestion (JHW #624)

Worker session. Issue #624 asked for step 3 of the variorum architecture plan: `tools/ingest_captures.py`.

## Produced

- `tools/ingest_captures.py`: reads a folder of images (Pillow EXIF) or a JSON export, writes capture
  records to `source/captures/`; dry run by default, `--write`, idempotent, `--force` to overwrite a
  differing record, `validate` subcommand.
- `docs/schemas/capture-v1.schema.json` (new schema, additive) and `docs/captures.md`.
- `tests/test_ingest_captures.py` and the synthetic export `tests/fixtures/captures/export.json`: missing
  EXIF, duplicate files, idempotence, `--force`, GPS dropped, no file names stored, images unchanged.
- `docs/tools.md` regenerated.

## Author decisions

None stated in this session. The issue restates earlier decisions: city and device precision, never
coordinates; dates estimated with evidence kept per field.

## Plan / next steps

- Suggestion: run the tool on the real notebook photo export once the author supplies it outside the repository.
- Suggestion: bind capture records into `source/witnesses.json` only through the author's confirmation.

## Status

Implemented and gated. No presentation interface or corpus content changed; `source/captures/` is empty until a real export is ingested.
