# Leak check: lines of bare marks

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run (found while gating #47).

## Produced

- `tools/post_poem.py`: `carries_words()`; the text half of `leak_check` skips an unpublished line
  that holds nothing but bare marks (`[[?]]`, `[[struck: ?]]`, `[[ins: ?]]`). Since #280 the page code
  names `[[struck: ?]]` in a comment, so such a line matched it and
  `tests/test_release_packet.py` (`test_actual_gates_exclusion_and_reproducibility`) failed on `main`
  from 5caf104 whenever the font environment was present. The structural half of the check still
  requires the unpublished block to be empty in the output; a line with any word beside its marks is
  still searched.
- Tests in `tests/test_post_poem.py`: `carries_words` cases, and a bare-mark line versus a worded line
  in a built output.

## Author decisions

None.

## Plan / next steps

None.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` run before merging.
