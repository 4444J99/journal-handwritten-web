# Linguistic packet: the journal side of the roots-and-glyphs phase

The author asked that the poems later be broken down to roots and glyphs using his linguistics repositories (#12; `docs/decisions.md`, 2026-10-28). The T10 inspection of LingFrame ([`4444J99/linguistic-atomization-framework`](https://github.com/4444J99/linguistic-atomization-framework)) found that its atoms carry no source offsets. It proposed a narrow local adapter instead of coupling the repositories ([handoff](integration/t10-handoff.md#lingframe-inspected-before-coupling)). [`tools/linguistic_packet.py`](../tools/linguistic_packet.py) implements this repository's half of that adapter:

1. **export** writes an immutable input packet for one existing version. The packet holds the exact current reading (with accepted corrections when a studio export is given), the logical source fingerprint, the source commit and file hashes, the author's language and script, and the pinned processor identity.
2. **verify** accepts the processor's returned diagnostics only when every span names a line in the packet, gives code-point offsets inside that line, carries the exact source substring at those offsets, starts and ends on grapheme-cluster boundaries, and uses one of the known units. The packet must also still match the current source.

The tool never runs, installs or downloads a processor. It never normalizes or rewrites the source, and it never writes analysis into the reader, the studio or a release. A processor's atom IDs and labels stay processor-local.

## What stays with the author

- **Language and script.** `--language` and `--script` are required and have no default. For his English poems that would be `en` / `Latn`, but the tool doesn't assume it.
- **The processor commit and config.** Pin the LingFrame commit you trust and pass its config file. The file's hash goes into the packet; the file itself is not copied.
- **Running LingFrame.** The processor has to read the packet's `lines` and write the output contract below. LingFrame does not do this yet, because its atoms have no source offsets. That change belongs in the LingFrame repository.
- **What, if anything, is shown.** Nothing from a diagnostics file reaches a reader. Presenting roots or glyphs is a separate design decision, and per the standing rules any text shown comes from the poem and its measurements alone.

## Commands

```sh
python3 tools/linguistic_packet.py export <piece> <version> \
    --language en --script Latn \
    --processor-commit <40-hex commit> --config <processor config file> \
    --out <new private path>.json [--db <studio export>]

python3 tools/linguistic_packet.py verify <packet>.json <diagnostics>.json [--db <studio export>]
```

Packets contain poem text. `export` refuses any path under `site/`, `studio/`, `release/`, `releases/`, `dist/` or `public/`, and any existing file. It writes mode `0600`. Keep packets and diagnostics out of this public repository. A piece whose sort is `withheld` is refused.

## Output contract (`versforms.linguistic-diagnostic.output.v1`)

```json
{
  "contract": "versforms.linguistic-diagnostic.output.v1",
  "input": {"packetSha256": "sha256:<digest of the canonical packet>", "sourceFingerprint": "<packet value>"},
  "processor": {"repository": "4444J99/linguistic-atomization-framework", "commit": "<packet value>", "configSha256": "<packet value>"},
  "spans": [
    {"sourceLineId": "<packet line>", "start": 0, "end": 4, "text": "<exact substring>", "unit": "word",
     "atomId": "<optional, processor-local>", "parentAtomId": "<optional>", "label": "<optional, ≤200 chars>"}
  ]
}
```

- `packetSha256` is the SHA-256 of the packet serialized as canonical JSON: sorted keys, no spaces, UTF-8, non-ASCII kept as is.
- Offsets count Unicode code points, and `end` is exclusive. One span covers one line.
- Units: `grapheme`, `letter`, `syllable`, `morpheme`, `root`, `word`, `phrase`, `line`.
- Grapheme boundaries follow a conservative subset of UAX #29: CR LF, Hangul jamo, combining and spacing marks, ZWJ sequences, variation selectors, emoji modifiers, tags and regional-indicator pairs. Prepend characters are not modelled; they don't occur in Latin script.

Tests: `tests/test_linguistic_packet.py`.
