# Live-piece drop guard

## Produced

- Added an enforcing comparison between the current public clone and each new Edition build.
- Added explicit, append-only withdrawal recording to the public release list update path.
- Added a non-failing `build_public.py --against` report, operator documentation, audit guidance, and regression coverage.

## Author decisions

- None. The issue explicitly leaves the release list and every withdrawal decision to the author.

## Plan / next steps

- The operator should use `--withdraw PIECE` only after the author approves a public removal.

## Status

- Implemented and verified in the repository gate.
