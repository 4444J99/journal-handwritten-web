# Codex review sweep, part 2 (JHW #468)

Worker session for issue #468: checked every Codex review finding on merged pull requests #277, #289, #295, #296, #300, #302, #306, #309, #310 and #311 against the current tree.

## Produced

- Hardened witness, facsimile-package, permanent-address, correction-report, date-range, edition-readiness, feed-publication, linguistic-packet, notebook-map and public-content guard paths identified by the reviews.
- Added regression coverage for damaged slides, geometry omissions, derived and redirected addresses, HTML attribute forms, withheld numbered addresses, private-output symlinks, Indic conjuncts, transient committed disclosures, escaped local paths and usable readiness commands.
- Confirmed that current witness validation and most correction-history findings were already addressed on the merged branches; retained those existing fixes and tests.

### Review round on head dbf89c2 (cloud worker, Claude)

Codex's four findings on the PR head, each fixed with a regression test that fails on dbf89c2:

- `tools/check_site_addresses.py`: `#pNNN` now resolves like the reader's `idForNumber`/`pieceNum` over pool entries and pieces, with each entry's fallback to its pNNN id. A pool entry with no `num` (p002 in the committed data) opens again, and a number shared by an explicit `num` and a fallback is ambiguous.
- `tools/public_guard.py`, `tools/notebook_map.py`: a released piece's public version is `reader.top`, the version `post_poem.select_versions` publishes without an author decision. Before this round they used the first version. An author-decided final that is not the top lives in Studio data, outside the repository, so the guard still reports that version's text; it errs toward a finding.
- `tools/public_guard.py`: the scan of committed-then-deleted paths compares each commit with its parent, keeping the rename policy, so base text that the branch edited and then deleted is not reported.
- `tools/linguistic_packet.py`: the virama rule applies only between consonants of one script (GB9c). A word-final virama before a space or punctuation keeps its boundary.

## Author decisions

None stated in this session.

## Plan / next steps

- No author action. The pull request for #468 records the disposition of each review finding.

## Status

Implementation and regression tests complete; Codex's four findings on dbf89c2 fixed in a review round. The PR waits for a cross-vendor review of the new head before it merges.
