# Chat record: external-links-classification

Date: 2026-12-08 (America/New_York).

## Produced

- Worker session for #736 (#722). `docs/facsimile.md` and one chat record now cite the canonical
  `developers.facebook.com/documentation/instagram-platform/...` URLs (both return 200).
- `tools/external_links.py`: allowlist entries take an exact `url` or a `prefix`, a non-empty reason and a
  `class` (auth_gated, bot_walled, unregistered_or_prelaunch, other); the report adds `ignored_by_class`.
- `docs/external-links-ignore.json`: private claude.ai provenance, the private-repo tree probe, the domain
  RDAP probe, undeployed versforms.pages.dev paths, and four pen.org / asymptotejournal URLs that return
  WAF 403 to scripts but 200 elsewhere. Real 404, 301 and network failures still exit 1.
- Offline tests in `tests/test_external_links.py` for classes, prefixes, validation and the repo allowlist.

## Author decisions

None stated in this session.

## Plan / next steps

- None.

## Status

Implemented and verified with the repository gates.
