# Contributing a translation

One file here is one translation of one version of a poem, of one type (`literal` or `creative`),
by one translator. The full data model is in [`docs/translations.md`](../../docs/translations.md).

Only the translator writes the translated lines. Nothing in this repository writes, suggests or
completes a translation.

## Steps

1. Pick the version. Version ids look like `p001-diary1-0`. Print its lines, their coordinates
   (`L01`, `L02`, …) and its current source fingerprint:

   ```
   python3 tools/translations.py show --version p001-diary1-0
   ```

2. Make your file. This writes `source/translations/<version>/<version>.<language>.<type>.<you>.json`
   with one empty line per source line and `status` set to `draft`:

   ```
   python3 tools/translations.py template --version p001-diary1-0 \
       --language el --type literal \
       --translator-id your-slug --translator-name "Your Name" --role collaborator --write
   ```

   - `--language`: a BCP 47 tag (`el`, `ja-Jpan`, `ar`, `sr-Cyrl-RS`). Add `--direction rtl` for a
     right-to-left script.
   - `--role`: `author` for the poet's own translations, `collaborator` for anyone else.
   - `--translator-name` is the credit the reader shows.

3. Fill in each `"text"`, one translated line per entry, no line breaks inside an entry. To reuse an existing version line without copying it, remove `text` and add `"transclude": "vf-p001.2/L01"`; the target must be a permanent version id and poem-total line coordinate.

   - `literal`: keep one entry per source line, in order (you may join neighbouring source lines
     into one entry: `"source": ["L03", "L04"]`).
   - `creative`: you may merge lines (`["L01", "L02"]`), add a line with no source (`[]`), drop or
     reorder entries.

4. Check it:

   ```
   python3 tools/translations.py validate
   ```

5. When it is ready to be seen in the reader, set `"status"` to `"preview"` (this repository's reader
   only) or `"public"` (also the public site, once that version is released). Then:

   ```
   python3 tools/translations.py build --write
   python3 tools/check.py --write
   python3 tools/check.py
   ```

6. Open a pull request with your file, `site/data/translations.json` and `MANIFEST.sha256`. The
   author reviews and decides.

## If the source changed

If `validate` says your file is stale, a reading of that version changed after you translated it.
Run `show` again, check each of your lines against the current reading, and then copy the new
`sourceFingerprint` into your file.
