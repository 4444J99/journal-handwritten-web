# Shard py-tests (JHW #585)

Worker session. Issue #585: the `py-tests` job stopped at the 900 s suite limit, so the suites workflow
was red whatever the diff.

## Produced

- `tools/ci_local.py --shard K/N`: runs the K-th of N slices of `tests/test_*.py`. The split is
  deterministic (heaviest module first onto the lightest shard), balanced by measured seconds in
  `tools/py-test-weights.json`; a module with no entry weighs the median, so a new test file needs no
  re-measure. Without `--shard` the suite is the same single `unittest discover` run as before.
- `.github/workflows/suites.yml`: `py-tests` is a six-way matrix (`py-tests (K/6)`), `PY_SHARDS = 6`.
- `tests/test_py_shards.py`: the union of the shards equals full discovery, each module exactly once;
  the split is deterministic and balanced; a bad `--shard` is refused; the workflow matrix matches
  `PY_SHARDS`.
- Measured per-module times on a 4-core machine (total about 570 s of module time, the largest module
  about 240 s); with six shards each carries roughly 100 to 240 s of that.

- Follow-up after the merge of #594 (Codex P1): `py_modules` now follows `unittest discover`, so the
  nested package `tests/e2e_witness` is in a shard; a test loads every shard by name and compares the
  test ids with `unittest discover`.
- `tests/test_check_manifest.py`: the merge-marker test failed on main (its scratch repository lacked
  `tools/plan_sync.py`); the py-tests timeout had hidden it. Fixed.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if a required status check is named `py-tests`, point it at the six `py-tests (K/6)` jobs.
- Suggestion: re-measure `tools/py-test-weights.json` when one shard becomes much slower than the rest.

## Status

Implemented and gated. No presentation interface or corpus content changed.
