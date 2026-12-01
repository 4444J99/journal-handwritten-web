# Broadside: --out image paths, non-JSON release list (JHW #401)

Cloud worker session for issue #401. It fixes two findings from the review of #383 that were still
present on main.

## Produced

- `tools/broadside.py`:
  - Image paths now follow the output directory. A new `img_base(root, out)` computes the
    relative URL path from the output directory to `<root>/site/img/p/`. `build()` and
    `render()` take it as `img`, and the CLI passes it for every run.
  - For the default output, `site/broadside/`, the path is still `../img/p`, so committed
    sheets and `--check` are unchanged. Paths are never absolute.
  - An output directory with no relative path to the scans (another drive on Windows) is refused
    with exit 2 instead of a `ValueError` traceback. This came from a review finding on the PR.
  - `load_release` now refuses a release list that is not valid JSON, or is not UTF-8. It raises
    `Unbuildable` with the file name, line and column, and the CLI exits 2 with no traceback.
- `tests/test_broadside.py`:
  - Non-JSON, empty and non-UTF-8 release lists exit 2 with the message, show no traceback, and
    write no output.
  - With `--out` in two other directories, every image path is relative and resolves to the scan
    in `site/img/p/`, and `--check` against that directory matches.
  - The default directory keeps `../img/p`.
  - A path with a space is URL-encoded and still resolves.
  - A cross-drive output directory, simulated, is refused with exit 2 and no traceback.
- `docs/broadside.md` is updated for both changes.

## Author decisions

None stated in this session. The issue text (#401) set the requirement.

## Plan / next steps

None.

## Status

`python3 tools/check.py` and `python3 tools/ci_local.py` results are in the pull request. No line was
confirmed or corrected and no piece was sorted. No poem text, photo or local path was committed.
