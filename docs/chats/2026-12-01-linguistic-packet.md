# Linguistic packet: journal side of the roots-and-glyphs adapter

Date: 2026-12-01 (America/New_York). A scheduled cloud worker run for issue #12. The same run left a ledger on #3; nothing in #3 was buildable.

## Produced

- `tools/linguistic_packet.py`:
  - `export` writes a private, immutable input packet for one existing version: the exact current reading, the source fingerprint, the commit and file hashes, the author-selected language and script, and the pinned processor commit and config hash.
  - `verify` accepts processor diagnostics only when each span is the exact source substring at its code-point offsets, sits on grapheme-cluster boundaries, uses a known unit, and the packet still matches the current source.
- Docs: `docs/linguistic-packet.md`. The handoff (`docs/integration/t10-handoff.md`) and both plan files now point to it.
- Tests: `tests/test_linguistic_packet.py`.

## Author decisions

None stated in this session. The work answers his request in #12 to break the language down to roots and glyphs using his linguistics repositories.

## Plan / next steps

- Author: choose the language and script. Pin a LingFrame commit, then change LingFrame (in its own repository) so it reads a packet and returns the output contract with source offsets.
- Author: decide whether roots or glyphs are ever shown, and how. Nothing from a diagnostics file reaches the reader.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request.
