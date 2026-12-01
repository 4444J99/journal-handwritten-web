# Press packet readiness check (#43)

Date: 2026-12-01 (America/New_York). Scheduled cloud-worker run on issue #43
(2026-10-31 exchange 04, press versus journal publication). Technical work only.

## Produced

- `tools/press_readiness.py`: checks a private press packet (`versforms.press-packet.v1`)
  against the criteria, asset intake and author-copy slots of
  `docs/audience/release-and-press.md`. Reports missing or unsourced author copy, a missing
  public URL or release receipt, incomplete asset rows (optionally verifying SHA-256), and each
  outlet held against the target criteria. Prints the posted-facsimile count as a fact only.
  Never writes copy; always `may_contact: false`.
- `release/press/press-packet.template.json` (empty template, committed);
  `release/press/press-packet.json` is git-ignored.
- `tests/test_press_readiness.py` (13 tests). Section "Checking the packet" added to
  `docs/audience/release-and-press.md`.

## Author decisions

None stated in this session. From the 2026-10-31 record: he wants press and critical attention
for the project and sees the collection as a living organism (already in `docs/decisions.md`).

## Plan / next steps

- Author: write the project description, bio and contact route in his own words and fill the
  packet; choose outlets and their priority.
- Suggestion: pitching at poem 10 or 25 stays a suggestion; the tool does not schedule anything.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py`: see the pull request.
