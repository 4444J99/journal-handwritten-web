# Links and stable addresses: checker for the built site

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run, issue #286.

## Produced

- `tools/check_site_addresses.py`: check over the built site (issue #286). Every internal link of `site/index.html` resolves; every stable address in the committed address list (`site/data/redirects.json`) resolves to exactly one page; no two pieces share an address (`site/data/ids.json`); every address the site has ever shipped still resolves — the committed list is the record and the check fails when one disappears. Mirrors the reader's address rules from `site/index.html`, stdlib only, deterministic output.
- `tools/ci_local.py`: runs the check as the new `site-addresses` suite of the local gate.
- `tests/test_site_addresses.py`: 12 tests (clean tree passes, shipped target missing fails, two pieces sharing an address fails, study focus out of range fails, missing file link fails, dangling fragment anchor fails, external/runtime links skipped, output deterministic).

## Author decisions

None stated in this session. The work follows issue #286; nothing beyond its scope was changed.

## Plan / next steps

None — the issue is closed by the merge.

## Status

- Issue #286 closed by PR #295, merged (squash) to `main` as `6370aea`; branch deleted.
- `python3 tools/check.py` OK; `python3 tools/ci_local.py --only site-addresses` PASS; `tests/test_site_addresses.py` 12 pass; checker output is byte-identical across runs.
- Hosted GitHub Actions checks cannot start for this repository (runners billing-blocked); merged on the local gate of record.
