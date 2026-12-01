# Discourse track

Issue #269. The scaffold for the "generative universe of discourse" the author asked for (#207): commentary
produced by a machine from declared critical or poetic methods, shown in its own section of the site. This
repository ships the structure **empty**: no method is declared and no commentary is committed.

## Author constraints (#207, `docs/decisions.md`)

- Generated verdicts are never put under real critics' names.
- Machine output is labelled, and the method is published.
- It lives in its own venue, never on the poem's own page.

Whether the discourse is published at all, and under what label, is still open (`docs/decisions.md`,
"Left open", item 11). The label word is one constant, `LABEL` in `tools/discourse.py`
(currently `Machine-generated`), so the author's choice is a one-line change plus a rebuild.

## Files

| Path | What it is |
|---|---|
| `source/discourse/methods.json` | Registry of declared methods. Ships with `"methods": []`. |
| `source/discourse/entries/<pieceId>/<entryId>.json` | One entry: one generated text about one piece. The folder does not exist yet. |
| `tools/discourse.py` | `validate`, `build`, `build --write`. |
| `site/discourse/index.html` | The entries, grouped by piece in canonical order. Generated. |
| `site/discourse/methods.html` | How every entry was made, then each declared method. Generated. |
| `tests/test_discourse.py` | Fixtures in temporary folders only (`py-tests` suite). |

## A method

```json
{
  "id": "lowercase-slug",
  "name": "Shown name (never a real person's name)",
  "voice": "critical | poetic",
  "description": "What the method does, written by the author or the operator",
  "derivedFrom": ["the published sources the method was derived from"],
  "declared": "YYYY-MM-DD"
}
```

`name` may not contain any string in `derivedFrom`: a method derived from a critic's work is shown under its
own name, never the critic's. Unknown fields are refused.

## An entry

```json
{
  "format": "versforms-discourse-entry",
  "formatVersion": 1,
  "id": "lowercase-slug",
  "pieceId": "p001",
  "versionId": "p001-diary1-0",
  "method": "a declared method id",
  "label": "Machine-generated",
  "prompt": "the full prompt sent to the model",
  "model": "the model identifier as the provider gave it",
  "date": "YYYY-MM-DD the text was produced",
  "status": "draft | public",
  "text": ["paragraph", "paragraph"]
}
```

`versionId` is optional; when present it must be a version of `pieceId` in `source/canonical.json`. `label`
must equal the constant exactly. There is no byline, author, critic or attribution field, and any unknown
field is refused. `text` is committed as the model returned it. Only `public` entries are built; drafts stay
in `source/`. `"fixture": true` is accepted only by the tests (`--allow-fixture`).

## The guarantees

- **No entry renders without its label and method.** The only renderer, `render_entry`, raises
  `Unrenderable` for an entry with no `label` equal to `LABEL`, no declared method, or no prompt, model,
  date or text. Each rendered entry carries the label as its first line and links to its method on the
  methods page.
- **One invalid source stops the build.** `build` writes nothing while any method or entry is invalid.
- **The label is permanent.** Every page of the section opens with a sticky band showing the label; it is
  not hidden behind a tap.
- **Off the poem's page.** The build writes only `site/discourse/`. `tools/check.py` fails if the reader
  (`site/index.html`) or an edition page (`site/edition/*.html`) references `discourse/`.
- **Current output.** `tools/check.py` fails when `site/discourse/` differs from a fresh build or holds a file
  the build does not produce. The output is deterministic (no clock).

## Adding an entry

1. Declare the method in `methods.json` (once per method).
2. Write the entry file from the generation run's record: prompt, model, date and text as produced.
3. `python3 tools/discourse.py validate`
4. `python3 tools/discourse.py build --write`
5. `python3 tools/check.py --write`, then `python3 tools/check.py`.
