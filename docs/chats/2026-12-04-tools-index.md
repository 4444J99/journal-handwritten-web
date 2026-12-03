# Generated tools index (JHW #500)

Cloud worker session. Issue #500 asked for a generated, checked index of `tools/`.

## Produced

- `tools/tools_index.py`: reads the header of each tool in `tools/` (Python docstring, or the leading
  `//` or `/* */` comment of an `.mjs`, `.cjs` or `.js` file) and writes `docs/tools.md`, one row per tool:
  purpose, usage line, originating issue, and the docs pages that mention it. `--check` fails when the
  page is stale or a tool has no header; `tools/check.py` runs it.
- `docs/tools.md`, generated; a README link to it.
- `tools/verify-release-studio.mjs` had no header; one technical comment line added.
- `tests/test_tools_index.py`: a fixture directory with one headed and one headless tool.

## Author decisions

None stated in this session.

## Plan / next steps

- None.

## Status

Implemented; `python3 tools/check.py` passes. No presentation text was touched.
