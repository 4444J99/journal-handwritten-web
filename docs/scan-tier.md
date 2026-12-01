# WebP scan tier (journal-handwritten-web #29)

The 2026-10-27 build record (`docs/chats/2026-10-27-repository-build-and-deployment.md`) lists a
load-time build step: a separate cached font file, WebP/AVIF scans, content-hashed names and an
offline service worker. The font file (`site/fonts/handwriting.woff2`) and the worker
(`site/sw.js`) landed in PR #181. This page covers the scans.

## What the build does

`tools/build_public.py` runs `tools/scan_tier.py` on its output after the pages, atlases and data are
written. For every JPEG under the output's `img/` (pages `p/ i/ m/`, atlases `a/`, spreads `s/`,
plates `h/`, covers `crop/`) it writes a WebP:

- **Name**: `img/w/<first 16 hex digits of the SHA-256 of the WebP bytes>.webp`. A changed scan gets a
  new name, so the file under a name never changes. `_headers` adds
  `Cache-Control: public, max-age=31536000, immutable` for `/img/w/*`.
- **Pixels**: decoded and re-encoded as they are (RGB, or greyscale for greyscale sources), lossy
  WebP quality 82, method 6. No resize, no sharpening, no colour change, no metadata.
- **Kept only when smaller** than its JPEG; otherwise the JPEG is the only copy.
- **Map**: `data/scans.json`, `{"format": "jhw-scan-tier", "version": 1, "type": "image/webp",
  "files": {"img/p/<page>.jpg": {"src": "img/w/<hash>.webp", "bytes": N, "jpg_bytes": N}}}`.

The JPEGs are never changed or removed. They are the fallback, and every other tool reads them.

The repository's own `site/data/scans.json` is the empty map, so the private reader loads JPEGs and
never requests a missing file. The build replaces it with the real map.

Measured on a build of three pieces (four pages) on 2026-12-01: 14 scans, 1,458,975 bytes of JPEG,
1,021,792 bytes of WebP (30% smaller).

## The reader

`site/index.html` loads `data/scans.json` at boot together with its other data files. If the map
names files and the browser decodes a 1-pixel WebP, `scanURL()` swaps each mapped `img/....jpg` URL
for its WebP: the canvas tiles and atlases (through `absURL()`), the page and spread images, plates,
covers and crops. With no map, an empty map or no WebP decoding, every scan loads as its JPEG, as
before. The offline service worker (`site/sw.js`) already treats everything under `img/` as a scan.

## Commands

    python3 tools/build_public.py OUT_DIR            # builds the tier when Pillow supports WebP
    python3 tools/build_public.py OUT_DIR --webp     # require it (fails without WebP support)
    python3 tools/build_public.py OUT_DIR --no-webp  # JPEG only
    python3 tools/scan_tier.py build OUT_DIR         # (re)build the tier of an existing build
    python3 tools/scan_tier.py verify OUT_DIR        # every name is its hash, nothing orphaned or missing

`tools/post_poem.py` and `tools/prepare_release_packet.py` call `build_public.build()` and get the
tier by default.

## Not done

AVIF: the record names "WebP/AVIF". Only WebP is built: every browser the reader supports decodes it,
and a single tier keeps one map and one fallback rule. The map's `type` field and format version
leave room for an AVIF tier if one is wanted later.
