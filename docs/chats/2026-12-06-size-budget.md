# Repository weight budget (JHW #643)

Worker session. Issue #643 asked for a size budget for the repository inside the gate.

## Produced

- `tools/size_budget.py` and `tools/size-budget.json`: totals for `site/`, `studio/`, `site/img/` and all tracked files (5% headroom), a 1 MiB per-file cap with listed exceptions that need a reason and may not grow, the largest 20 files; `--report`, `--write [--reason]`.
- Registered as `size-budget` in `tools/check.py` (`tests/test_check_cli.py` name list updated).
- `tests/test_size_budget.py` (temporary git repository: pass, growth, new large file, listed exception, `--write`, and the real baseline); section "Repository weight budget" in `docs/performance.md`; `docs/tools.md` regenerated.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: the 1 MiB cap and 5% headroom are the worker's choice; adjust in `tools/size-budget.json` if the author wants other limits.

## Status

Implemented and gated. No presentation interface or corpus content changed.
