# The 404 page

Issue #675. `tools/build_public.py` writes `404.html` into every public build, including the empty-release
build. Cloudflare Pages answers an address with no file behind it with that page and status 404.

- Shows no words: paper, and one arrow (an SVG labelled `versforms` for screen readers) linking to `/`, the reader.
- `noindex` meta tag; `_headers` covers it through `/*` (noindex, framing, content-security policy). It has no script, so it adds no hash.
- Not precached: `site/sw.js` does not list it.
- Short links (`/pNNN/`, `/links/`, `/id/`) are real files and never reach it ([short-links.md](short-links.md)); `404.html` is reserved so no short link can take the name.

Tests: `tests/test_not_found_page.py`.
