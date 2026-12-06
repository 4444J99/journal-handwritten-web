# Press packet validation

## Produced

- Expanded `tools/press_readiness.py` to validate the packet structure, author-copy limits,
  placeholder markers, URL fields and the author-only `ai_drafted` declaration.
- Added empty, half-filled and complete packet fixtures and coverage for text and JSON output.
- Documented what the command reports at each filling stage.

## Author decisions

- The author must write the packet description in his own words; the tool must not generate,
  suggest or fill wording.

## Plan / next steps

- The author can copy the template to the ignored packet path and fill it when ready.

## Status

Complete. The checker remains read-only and outreach remains disabled.
