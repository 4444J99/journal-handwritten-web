# Workflow requirement synchronization (JHW #584)

Worker session. Issue #584 asked to repair the two failing tests on `main` and prevent workflow
package floors from silently drifting from `requirements.txt` again.

## Produced

- `tools/sync_workflow_requirements.py`: checks the workflow package list against the required
  section of `requirements.txt`; `--write` updates that list from the source file.
- `tests/test_workflow_pins.py`: drift now reports the exact repair command, with a regression test
  that proves the synchronizer produces a passing workflow.
- `.github/workflows/suites.yml`: package floors synchronized from `requirements.txt`.
- `tools/docs_paths.py`: describes the absent historical script without naming a repository that
  has no operational seam here, restoring the ecosystem-document invariant.

## Author decisions

None stated in this session.

## Plan / next steps

None.

## Status

Implemented. `tools/check.py` and both named test modules pass. The full local gate reached its
existing 900-second Python-test cap and reported unrelated reader Node failures in this container.
