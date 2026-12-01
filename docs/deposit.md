# Deposit packages

Technical document (issue #270). It contains no editorial content.

The proposal the author accepted in principle (#207): Instagram announces; the citable record lives
on the site with stable identifiers, plus a free dated deposit with the Internet Archive or Zenodo.
`tools/deposit.py` prepares that deposit for each released page. **It never uploads anything** and
opens no network connection. Depositing is the author's act.

```
python3 tools/deposit.py build [--out DIR]                        # every page in release/facsimile/posted.json
python3 tools/deposit.py build --page diary1 --date 2026-12-02    # one page, dated by hand (prepared ahead)
python3 tools/deposit.py check release/deposits/2026-12-02/vf-0001  # verify a built bundle
python3 tools/deposit.py missing                                  # deposit settings not yet set
```

"Released" means listed in `release/facsimile/posted.json`, the author's record of what was posted
(`docs/facsimile.md`). Its date is the deposit's publication date and the card's `entered` and
`rev.date`. With nothing posted, `build` builds nothing. `--page` with `--date` prepares a page ahead
of its release. A page already in `posted.json` keeps its posted date: its first posting day, as corrected
(`redate`); a page withdrawn since stays, since it was published.

## The bundle

`<out>/<date>/<vf-NNNN>/`, with default out `release/deposits/` (git-ignored, rebuilt, never committed):

| File | What |
|---|---|
| `vf-NNNN.jpg` | The page scan: the repository master `site/img/p/<page>.jpg`, byte for byte (never resampled; the card's `fixity` is its hash) |
| `card.json` | The catalogue card: the displayed domains, then the computed `record` with the provenance of every field (`facsimile_post.card_record`, the same as a facsimile package's `card.json`) |
| `card.txt` | The card as `key  value` lines, domain by domain |
| `id.txt` | The permanent identifier (`site/data/ids.json`, scheme vf-1) |
| `README.txt` | What each file is, the identifier, the release date and the address `/id/vf-NNNN` |
| `zenodo.json` | Zenodo deposition metadata in the REST API's shape, `{"metadata": {...}}`: `upload_type` image, `title` `vf-NNNN, <class>`, `publication_date`, `creators`, `description` (the card as `<pre>`), `access_right` open, `license`, `keywords` (the set's tags without `#`), `version` (the card's `rev`), `related_identifiers` (the site address, `isIdenticalTo`, when `site_url` is set) |
| `internetarchive.csv` | The sheet for `ia upload --spreadsheet`: identifier `versforms-vf-NNNN`, one row per file to upload, item metadata on the first row (title, mediatype, collection, creator, date, subjects, description, licenseurl, source) |
| `manifest-sha256.txt` | `sha256  name` for every other file; `sha256sum -c manifest-sha256.txt` checks it |

Beside the folder sits `vf-NNNN.zip`, the same files under `vf-NNNN/`, in name order, with fixed
times (1980-01-01), so the zip is byte-identical across builds. Everything is deterministic: no clock,
no environment and no absolute paths.

## Settings the author states

`release/deposit/settings.json` holds `creator`, `license` (a Zenodo licence id, for example
`cc-by-4.0`), `license_url` (the same licence's URL, which the Internet Archive asks for) and
`site_url` (the address of the site, used for `/id/vf-NNNN`). All four are `null` until the author
sets them, and no tool chooses them. While a setting is unset, the metadata carries `null` (Zenodo)
or an empty cell (Internet Archive). `missing` lists the unset settings, and `check` reports each
one as a problem, so a bundle is ready to upload only when `check` prints `OK`. The same file also
holds the Zenodo `upload_type`/`image_type` and the Internet Archive `identifier_prefix`,
`mediatype` and `collection`.

## Uploading (the author)

- Zenodo: create a deposition, upload the bundle's files, and paste or PUT `zenodo.json`. Zenodo
  assigns the DOI on publication.
- Internet Archive: from the bundle folder, `ia upload --spreadsheet internetarchive.csv`.

## Tests

`tests/test_deposit.py` (py-tests suite of `tools/ci_local.py`) checks:

- the file set, and the scan byte for byte with its `fixity`
- the card equal to `build_card` for the release date
- the manifest, determinism of the files and the zip, and the zip contents and times
- unset settings left unset and reported, and filled settings reaching both metadata files
- `check` catching a changed, a stray and a missing file
- a README with no local paths that names every file
- refusals, the default build covering posted pages only, no network or upload imports, and the
  bundle folder being git-ignored
