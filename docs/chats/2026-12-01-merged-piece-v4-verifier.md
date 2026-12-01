# Merged piece v4: version strip labels checked, verifier in the test suite

Date: 2026-12-01 (America/New_York). Scheduled run on issue #21. Technical work only; no poem text,
review data, `release/public.json` or `site/` file was changed.

## Produced

- Found `tools/verify_site.mjs` failing on `main` at the start of the run (`.mjs` layers served
  with a wrong MIME type; toolbar checks for the bar the 2026-11-06 menu decision replaced). Other
  workers fixed both meanwhile (#334: MIME, `--no-sandbox`, zoom-cap and upright probes; #351: menu
  checks). This run's first pull request (#322) duplicated that work and was closed unmerged.
- Built here: the version strip check. The verifier opens the journal view and requires every
  chip to show the version's date, else n/N in order (1 = earliest); it was NOT-EXERCISED before.
- `CHROME_BIN` honoured by the verifier.
- `tests/test_verify_site_v4.mjs`: runs the whole verifier on `site/` (desktop and phone, light and
  dark) and requires the menu, focus-exit, buttons, zoom-cap, upright, strip-label and theme checks
  to be exercised and pass; skipped only where no Chrome is installed.
- `docs/plan.md` / `claude/plan.md`: one sentence added to the v4 verification note.

## Author decisions

None stated in this session. From the record (issue #21): he accepted all seven suggested fixes.

## Plan / next steps

- Author: confirm on a real iPhone whether the dropped Spiral click is gone (open on #21).
- Suggestion: Unfold dimming, canvas tiles, theme cross-fade frames and long-poem scrolling are
  still not measured; they need pixel or frame capture.

## Status

- Verifier on `site/`: PASS in all four cells; gate results are on the pull request.
