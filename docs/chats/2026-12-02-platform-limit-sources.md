# Platform limits: sources from Meta's documentation

Date: 2026-12-02 (America/New_York). Scheduled cloud worker run for issue #453.

## Produced

- `docs/facsimile.md`, "Platform limits" → "Sources for the limits": one row per limit constant in
  `tools/facsimile_gate.py` (`CAPTION_MAX`, `TAGS_MAX`, `PLATFORM_TAGS_MAX`, `SLIDES_MAX`, `ALT_MAX`,
  `SLIDE_SIZE`, `SLIDE_BYTES_MAX`), each with the figure in code, the figure Meta's developer
  documentation gives, the URL and the date read (2026-12-02). Sources read:
  - IG User Media reference, https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media
    (caption 2,200 characters, 30 hashtags, 20 @ tags; carousel up to 20; JPEG; 8 MB; 4:5 to 1.91:1;
    width 320 to 1440; alt text up to 1,000 characters).
  - Content Publishing guide, https://developers.facebook.com/documentation/instagram-platform/content-publishing
    (carousels limited to 20; JPEG only; 100 API-published posts per 24 hours, 50 in its carousel section).
  - The Instagram Help Center pages are script-rendered and could not be read from the session; none is cited.
- New limit: `SLIDE_BYTES_MAX = 8_000_000` (the stricter reading of "8 MB maximum"). The `size` limit now
  also fails a slide over it, and so does `facsimile_batch.py check`, which uses the same function. No
  file-size limit was enforced before.
- Kept, not loosened: hashtags 5 (API 30; five from reports of the December 2025 announcement:
  secondary source only), carousel 10 (API 20), alt text 100 (API 1,000; composer figure secondary source only).
- `tests/test_facsimile_limits.py`: the 8,000,000-byte edge, a test that every `*_MAX` / `*_MIN` / `*_SIZE`
  constant in `facsimile_gate` has a row whose figure matches the code, and a test that
  `facsimile_post.ALT_MAX` matches the gate.

## Author decisions

None stated in this session.

## Plan / next steps

Suggestions (Claude), not decisions: re-read the Help Center pages from a browser when one is at hand,
and add them to the table if they give a figure for hashtags or alt text in the composer.

## Status

Issue #453 is closed by this record's pull request. `python3 tools/check.py` and `python3 tools/ci_local.py`
were run; results are in the pull request.
