# Edition post safety: refuse a silent live-piece drop

## Produced

- `tools/build_public.py --no-drop-against DIR` refuses (exit 3) when the new build would drop a live piece unless `--allow-remove PIECE_ID` names it; `--against` still only reports.
- `tools/post_poem.py` treats a live-piece drop as a hard stop (exit 3); `--allow-remove` is the same as `--withdraw`. `--force` does not authorize a removal.
- Tests: `tests/test_public_no_drop.py`; `LivePieceDropGuardTests` updated for exit 3. Docs: `docs/posting.md`.
- Closes workforce #720. Does not change `release/public.json` or `release/facsimile/posted.json`.

## Author decisions

None stated in this session.

## Plan / next steps

- Seeding `release/public.json` with the already-live `p001` stays the author's; this guard stops the next Edition post from wiping it meanwhile.
- Use `--withdraw` / `--allow-remove` only after the author approves a public removal.

## Status

Implemented; awaiting merge.
