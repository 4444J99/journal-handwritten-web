# Chat record: image-metadata-audit

Date: 2026-12-07 (America/New_York).

## Produced

- `tools/image_metadata_audit.py`: audits every JPEG, WebP and PNG of a public build for Exif/GPS, XMP, ICC, IPTC, comment and text segments (JPEG marker table reused from `tools/facsimile_gate.py`).
- `tests/test_image_metadata_audit.py` with synthetic Pillow images for each format and segment kind, plus a real run over a fixture release (`tests/fixtures/image-audit-release.json`).
- `image-metadata` suite in `tools/ci_local.py` and a job in `.github/workflows/suites.yml`; section in `docs/check.md`; `docs/tools.md` regenerated.
- Added the missing `test_html_lint` weight so `py_test_weights.py --check` passes.

## Author decisions

None stated in this session.

## Plan / next steps

- Issue #692, taken by a cloud worker; review by the other vendor before merge.

## Status

Ready for review.
