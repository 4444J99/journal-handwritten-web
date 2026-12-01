# Puzzle layer: word book cipher and answer locks (JHW #53)

Cloud worker session for issue #53 (record `2026-11-03-cipher-puzzles-and-handwriting`, exchange 02).

## Produced

- `tools/book_cipher.py`: `index`, `encode` / `decode` (keyless `page:line:word` word book cipher
  over the author-reviewed lines the reader shows, same reference form as `tools/key_sheet.py`),
  `lock` / `unlock` (AES-256-GCM under PBKDF2 of the normalised answer). Sentences, answers and the
  veto list are read from files outside the repository; the tool refuses a path inside it.
- The Key Sheet itself landed from #52 in the same day (`tools/key_sheet.py`, #333); this
  change was trimmed to not duplicate it, and the contract points to both tools.
- `site/puzzle-lock.mjs`: the browser side of the lock (WebCrypto), not loaded by any page yet.
- `docs/puzzles.md`; `docs/contracts/key-sheet-cipher.md` names the companion tool.
- Tests: `tests/test_book_cipher.py` (synthetic pages, no poem text), `tests/test_puzzle_lock.mjs`
  (opens an envelope the Python tool sealed).
- `cryptography` added to `requirements.txt` and the gate's module preflight.

## Author decisions

None stated in this session. Relevant earlier statement: he wants a game layer with things locked,
ciphered or hidden, and all clues and hidden messages written by him (docs/decisions.md,
2026-11-03, #52).

## Plan / next steps

- Author: one test sentence and the page to crop its glyphs from; the veto list of private
  strike-throughs (#53).
- Author: whether locks auto-open and when, hints, solver credit, where a puzzle surface sits in
  the reader. Auto-open, no prizes or leaderboards, no Zodiac imagery, and "puzzle" on the Release
  checklist remain Claude suggestions; none is implemented.

## Status

Tools and tests merged; no puzzle is published and no reader page loads the lock module.
