# Discourse sources

Inputs for the discourse section (`site/discourse/`, issue #269). This folder holds **no commentary**
until a declared generation run adds an entry. The rules, the formats and the build are in
[`docs/discourse.md`](../../docs/discourse.md).

- `methods.json`: the declared methods. A method is added here before any entry uses it.
- `entries/<pieceId>/<entryId>.json`: one file per generated text (the folder does not exist until the first entry).

```
python3 tools/discourse.py validate
python3 tools/discourse.py build --write
python3 tools/check.py --write
```
