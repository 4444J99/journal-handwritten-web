# Public site headers (#674)

`site/_headers` is the template for the `_headers` file of the public Cloudflare Pages site. `tools/public_headers.py`
fills it from the built `index.html` and `tools/build_public.py` writes the result beside it (the blank shell gets it too).

| Path | Header | Why |
| --- | --- | --- |
| every path | `X-Robots-Tag: noindex` | unchanged, see [noindex.md](noindex.md) |
| every path | `Content-Security-Policy` | own files only; `data:` and `blob:` for the reader's embedded fonts, scans and workers; inline scripts only by sha256 hash, so an added or injected script is refused; `frame-ancestors 'none'` |
| every path | `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY` | |
| `/sw.js`, `/data/j.json` | `Cache-Control: no-cache` | the worker and the reader data are revalidated, never served stale |
| `/fonts/*` | `Cache-Control: public, max-age=31536000, immutable` | the font changes with a worker version bump |
| `/img/w/*` | same, only when the scan tier was built | content-hashed names; atlases and page images under other `img/` folders keep their names across builds, so they are not cached as immutable |

Inline styles stay allowed (`style-src 'unsafe-inline'`): the reader positions its pages with style attributes.

Check: `node tools/verify_public_headers.mjs [--site DIR]` serves the site with these headers, loads the reader in
headless Chromium at desktop and 390 px, and fails on any policy violation. Tests: `tests/public-headers.test.mjs`
(including a mutation with an inline handler that must be reported) and `tests/test_public_headers.py`.
