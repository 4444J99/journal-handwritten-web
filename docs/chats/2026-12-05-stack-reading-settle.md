# Stack-reading settle reporting (JHW #579)

## Produced

- Replaced the stack-reading verifier's inline polling loop with a behavior-tested settle helper.
- The verifier now records opening and restoration arrangement timeouts in the probe result, and the stack-reading verdict fails with those details instead of silently sampling an unsettled camera.
- Added tests proving that polling waits for a later settled sample, stops immediately once settled, reports exhaustion, and includes recorded timeout details in the verdict.

## Author decisions

None stated in this session.

## Plan / next steps

None.

## Status

Complete. The focused Node tests and `tools/check.py` pass. The full local gate was also run; its Python suite hit the 900-second runner timeout and Node 24.15.0 aborted in seven unrelated reader test files with an internal runtime assertion.
