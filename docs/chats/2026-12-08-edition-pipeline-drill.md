# Chat record: edition-pipeline-drill

Date: 2026-12-08 (America/New_York).

## Produced

- `tools/edition_pipeline_drill.py` (workforce #738): an offline drill that builds a synthetic repository, releases one piece, then two, tries a rebuild that drops a piece against the no-drop guard (refused unless named with `--allow-remove`), checks the Coordinates module and that no private text ships, runs the six public-build auditors over each build, and injects seven regressions that each auditor must catch. `--json` gives a deterministic report.
- `build_public.no_drop_verdict()`: the `--no-drop-against` decision pulled out of `main()` so the drill and the command share one rule; behaviour unchanged.
- `tests/test_edition_pipeline_drill.py`, `docs/edition.md` pointer, `docs/tools.md` regenerated, `tools/py-test-weights.json` updated.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: none beyond cross-vendor review of the PR.

## Status

Pull request open for review.
