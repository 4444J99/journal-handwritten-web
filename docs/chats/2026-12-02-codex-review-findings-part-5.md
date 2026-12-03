# Codex review findings, part 5

## Produced

- Audited every Codex review finding on merged pull requests #374, #376, #380, #382, #383, #399, #404, #405, #406 and #418 against the current tree.
- Kept the later fixes already present and completed the remaining correctness, publication, measurement, parsing and safety fixes with regression tests.
- Prepared the issue #471 pull request with a finding-by-finding disposition.

## Author decisions

- Fix each finding that still applies on the current branch; otherwise explain why it does not apply.
- Do not reopen or revert the merged pull requests.
- Keep private source material and creative or interpretive machine writing out of the public repository.

## Plan / next steps

- No further implementation work is planned for this review sweep.

## Status

Complete: all findings have a current-tree disposition and their targeted regression suites pass; the full local gate is environment-limited as recorded in the pull request.
