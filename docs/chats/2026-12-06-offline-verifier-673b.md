# Chat record: offline-verifier-673b

Date: 2026-12-06 (America/New_York).

## Produced

- Follow-up to #673 / #681: `node-tests` stayed red on #681's head (the "reader module missing from the precache" test saw the verifier pass). The network-idle wait did not help, so on that runner the failed module request is not reported as `requestfailed`. `tools/verify_offline_reader.mjs` now also counts a same-origin script URL named in a console warning or error while offline (the reader logs `piece-nav unavailable: ...` when the import fails). Checked locally with the `requestfailed` listener disabled: the mutation is still reported for both viewports.

## Author decisions

None stated in this session.

## Plan / next steps

- Suggestion: if `node-tests` is still red after this, read the full failing log for the mutation test.

## Status

Complete pending review.
