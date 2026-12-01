# Playground: the facsimile lane

Date: 2026-12-01 (America/New_York). Scheduled cloud worker run for issue #423.

## Produced

- `playground/build.py`: `build_facsimile()` adds a `facsimile` block to `data/core.json`, and two
  optional inputs, `--posts DIR` (built packages) and `--options DIR` (option tool outputs, one
  subfolder per tool). It reads the release list through `tools/release_list.py` (`current`,
  `withdrawn`, `first_posted`, `history`, `problems`); builds each posted or withdrawn page's package
  with `tools/facsimile_post.py` into `dist/facsimile/posts/` (or copies the live packages of
  `--posts`, with their state: posted, marked posted, queued, held); takes the notebook map rows from
  `tools/notebook_map.py`; and lists every item of `studio/data/waiting.json`. Each option sheet
  (`media_options`, `reel_audio_pairs`, `sharpness_options`, `palette_options`, `grid_preview`) is
  linked when its folder is under `--options`, else listed with the command that makes it.
- `playground/index.html`: a Facsimile room (release list, history, packages with slide, caption,
  tags, alt text, gate and limits reports, notebook map, Waiting list, option sheets). Technical labels
  only. Checked in headless Chromium at 1200 and 390 px wide: no script errors, no sideways scroll.
- `tests/test_playground_facsimile.py`: builds the playground into a temporary folder and checks
  that every page `posted.json` names and every Waiting item is listed, each posted page's package is
  built, the notebook rows follow the notebook order, and absent `--options` gives commands.
- `playground/README.md`: the new inputs.

## Author decisions

None stated in this session. The room follows the decision of 2026-11-07 (`docs/decisions.md`, Site):
everything in the project in one web app, the playground.

## Plan / next steps

- Suggestion: the Studio deployment (`studio-cf/build_dist.py`) builds the playground without
  `--posts` or `--options`, so it shows the posted pages' packages and the option commands; passing
  the operator's package and options folders there is a later choice.

## Status

- `python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request for #423.
