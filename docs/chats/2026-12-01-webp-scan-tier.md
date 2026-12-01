# WebP scan tier for the public build

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #29 (the 2026-10-27
repository build record).

## Produced

- `tools/scan_tier.py`: writes a WebP copy of every scan in a built site at
  `img/w/<sha16>.webp` (named by the hash of its bytes, kept only when smaller than its JPEG) and the
  map `data/scans.json`; `verify` checks names, sizes, orphans and missing files.
- `tools/build_public.py` runs it on every non-empty build when Pillow supports WebP (`--webp`
  requires it, `--no-webp` skips it) and adds an immutable cache rule for `/img/w/*` to `_headers`.
  The JPEGs are unchanged and remain the fallback.
- `site/index.html`: `scanURL()` routes every scan URL (canvas tiles and atlases through `absURL()`,
  page, spread, plate and crop images) through the map, used only when the browser decodes WebP.
  `site/data/scans.json` is the empty map, so the repository's own reader loads JPEGs as before.
- `tests/test_scan_tier.py` (14 tests), `docs/scan-tier.md`, README and `docs/posting.md` lines;
  manifest regenerated.
- Headless check: a three-piece public build loaded its atlases as WebP with no JPEG scan
  requests; the repository reader loaded JPEGs with no console errors. Sample: 14 scans,
  1,458,975 → 1,021,792 bytes.

## Author decisions

None stated in this session. The 2026-10-27 record's only author decision ("Not yet" on going live)
was replaced by the 2026-11-05 live site (`docs/decisions.md`, Site).

## Plan / next steps

- Suggestion: an AVIF tier, if wanted, fits the same map (`type`, format version).
- Open for the author (from #29): whether the first sessions' build folders exist on his machine;
  a fresh studio database export needs his Cloudflare access (`docs/studio-collections-inventory.md`).

## Status

- `python3 tools/check.py` OK; `python3 tools/ci_local.py` run before merge.
