# Installable public site: manifest, icons, service worker

Date: 2026-12-01 (America/New_York). A scheduled cloud worker run for issue #40. The same run left a ledger on #39; nothing there was missing.

## Produced

- `tools/web_app.py`, called by `tools/build_public.py` for a non-empty release, writes three things beside `index.html`:
  - `manifest.webmanifest`: name `versforms`, `standalone`, the reader's paper colour.
  - `icons/`: 192, 512, maskable 512 and apple-touch 180. They are rendered with an even-odd fill from the author's traced crown mark, `site/ui/author-crown.svg`.
  - `sw.js`.

  It also links the manifest and icon from the page head, so the public site can be added to a home screen and opened as an app.
- `site/sw.js`: installing the worker no longer fails when the font is embedded in the page instead of served as a file (the public build embeds it).
- Tests: `tests/test_web_app.py`.

## Author decisions

None stated in this session. The work answers his long-term wish in #40 that "the website should become an app".

## Plan / next steps

- Author: confirm the crown as the home-screen icon, or name another of his marks. The icon is one constant (`MARK`) in `tools/web_app.py`.
- Suggestion: a native store app would be a separate, later step. The installable web app needs no account or spending.

## Status

- `python3 tools/check.py` OK; tests pass (`tests/test_web_app.py`, `tests/test_build_public.py`).
