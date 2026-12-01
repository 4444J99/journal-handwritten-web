# Palette options: refuse a malformed card_set.options (JHW #288)

Cloud worker session for issue #288 (from the fleet review of #266).

## Produced

- `tools/facsimile_post.py` `load_palette`: a `card_set.options` that is missing or not an object
  is refused (`palette: card_set.options is not an object`) instead of raising AttributeError; an
  empty `background` or `frame` option list is refused, since the palette contract
  (`docs/facsimile.md`, Colour system) has the default listed among its alternatives. The
  default-is-listed check now applies unconditionally.
- `tests/test_facsimile_post.py` `PaletteOptions`: non-object options (list, string, number,
  null, missing), empty and missing option lists, and the repository palette still loading.
- `docs/facsimile.md`: the rule stated in the Colour system section.

## Author decisions

None stated in this session. The issue text (#288) set the requirement.

## Plan / next steps

None.

## Status

`python3 tools/check.py` OK; `tools/ci_local.py` result in the pull request. The repository
palette and every slide are unchanged.
