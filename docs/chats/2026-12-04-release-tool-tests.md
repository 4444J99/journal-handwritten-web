# Tests for the release-path tools (JHW #525)

Cloud worker session. Issue #525 asked for real tests of the gate and release tools that had none.

## Produced

- `tests/test_studio_files.py`: the republish file map holds every path the studio requests, every repo path exists, no extras, no duplicates, sorted and stable; synthetic input covers spreads, thumbs and a page missing a field.
- `tests/test_release_gate.py`: every result and exit status of `tools/release_gate.py` (both SKIPs, prepare failure, readiness crash, unreadable JSON, bad schedule, each record/gate mismatch, `--require`, `--pieces`, `--json`), with the subprocess steps replaced by a fake.
- `tests/test_audience_release.py` and `tests/fixtures/audience_release/`: eligible, template, unsupported schema, unbound manifest, changed selection, media outside the cleared output, missing clearance, and the CLI exit codes (0, 3, 2).
- `tests/test_check_site_addresses.py` and `tests/fixtures/site_addresses/`: a fixture site that passes and one broken variant per problem kind, plus the real repository.
- `tests/test_tool_coverage.py`: fails when a script in `tools/` is named by no test, with an explicit `NO_TEST_YET` map (name, reason) that can only shrink.
- No tool behaviour changed; no test exposed a bug.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: each `NO_TEST_YET` entry is removed as its tool gains a test.

## Status

Implemented; `python3 tools/check.py` passes. No presentation text was touched.
