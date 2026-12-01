# Corrections log

The author's corrections to the transcription, one append-only file per piece:
`<pieceId>.json` (issue #279). This folder holds **no entry** until the author makes a correction;
only the author's own corrections are recorded here, and no tool proposes one. The format, the
rules and the commands are in [`docs/corrections.md`](../../docs/corrections.md).

```
python3 tools/corrections.py add --piece P --line L --now-file F --source notebook
python3 tools/corrections.py apply
python3 tools/corrections.py report
python3 tools/check.py --write && python3 tools/check.py
```
